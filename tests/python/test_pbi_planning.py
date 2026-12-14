import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
SUPPORT = PLUGIN_ROOT / "scripts" / "support"
FORECAST = SUPPORT / "powerbi_ai_forecast.py"
PLANNING = SUPPORT / "powerbi_planning.py"
HISTORY = PLUGIN_ROOT / "examples" / "planning" / "sales-history.json"
sys.path.insert(0, str(SUPPORT))

import powerbi_planning as pl  # noqa: E402


def run(script, *args):
    out = subprocess.run([sys.executable, "-I", str(script), *map(str, args)], capture_output=True, text=True)
    if out.returncode != 0:
        raise AssertionError(out.stderr or out.stdout)
    return json.loads(out.stdout)


def read_csv(path):
    with open(path, encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


class ForecastFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "fc"
        run(FORECAST, "--input", HISTORY, "--output-directory", cls.out, "--as-of-date", "2026-05-31",
            "--forecast-year", "2026", "--start-month", "5", "--end-month", "12", "--horizon-months", "3",
            "--backtest")
        cls.detail = cls.out / "ai-forecast-detail.csv"
        cls.quality = cls.out / "ai-forecast-model-quality.csv"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()


class ForecastEngineTests(ForecastFixture):
    def test_backtest_does_not_see_future_actuals(self):
        rows = read_csv(self.out / "ai-forecast-backtest.csv")
        self.assertTrue(rows)
        for row in rows:
            as_of = row["as_of_month"].split()[0]
            self.assertNotEqual(as_of, row["forecast_month"].split()[0], "as-of month must precede the forecast month")
            self.assertNotIn(row["forecast_month"].split()[0], ("May", "Jun"), "open months must not be scored")

    def test_backtest_bias_is_small_on_a_steady_history(self):
        quality = read_csv(self.quality)
        total = [q for q in quality if q["segment"] == "Total"]
        for q in total:
            self.assertLess(abs(float(q["bias"])), 0.10, q)
            self.assertLess(float(q["wape"]), 0.10, q)

    def test_months_without_backlog_are_not_pulled_down(self):
        summary = {r["forecast_month"]: r for r in read_csv(self.out / "ai-forecast-summary.csv")}
        aug = summary["Aug 2026"]
        self.assertEqual(float(aug["open_backlog"]), 0.0)
        self.assertGreater(float(aug["final_ai_forecast"]), 0.9 * float(aug["roll_forecast"]))

    def test_backlog_is_a_floor(self):
        for row in read_csv(self.detail):
            floor = float(row["actual_sales"]) + float(row["expected_backlog_revenue"])
            self.assertGreaterEqual(float(row["raw_ai_forecast"]) + 0.01, floor, row["customer"])


class PlanningEngineTests(ForecastFixture):
    def plan(self, *args):
        return run(PLANNING, *args, "--output-directory", Path(self.tmp.name) / "plan")

    def detail_rows(self):
        return pl.read_table(self.detail)

    def test_goal_seek_decomposes_the_gap(self):
        result = self.plan("goal-seek", "--detail", self.detail, "--target", "budget")
        rows = read_csv(result["csvPath"])
        self.assertEqual(len(rows), 8)
        for row in rows:
            gap = float(row["target_gap"])
            parts = float(row["gap_from_backlog"]) + float(row["gap_from_new_demand"])
            self.assertAlmostEqual(max(gap, 0.0), parts, delta=0.05)
            self.assertIn(row["feasibility"], ("achievable", "stretch", "unlikely", "not_supported_by_data"))
        self.assertAlmostEqual(result["totalGap"], result["totalTarget"] - result["totalForecast"], delta=0.1)
        self.assertTrue(result["topGapDrivers"])

    def test_goal_seek_fixed_target(self):
        rows, summary = pl.goal_seek(self.detail_rows(), target_value_fixed=1.0)
        self.assertTrue(all(r["feasibility"] == "achievable" for r in rows))

    def test_constraints_cap_the_plan(self):
        cons = Path(self.tmp.name) / "cons.json"
        cons.write_text(json.dumps([
            {"name": "Werk Juni", "type": "capacity", "dimension": "month", "key": "Jun 2026", "max_revenue": 50000},
            {"name": "Kreditlimit USA", "type": "credit", "dimension": "customer", "key": "B - USA", "max_revenue": 1000},
        ]), encoding="utf-8")
        result = self.plan("constraints", "--detail", self.detail, "--constraints", cons)
        months = {r["forecast_month"]: r for r in result["byMonth"]}
        # June is capped at 50,000 and the US credit limit then cuts it further
        self.assertLessEqual(months["Jun 2026"]["constrained_forecast"], 50000.5)
        rows = read_csv(result["csvPath"])
        self.assertTrue(all(r["constraint_type"] and r["evidence"] and r["recommended_resolution"] for r in rows))
        self.assertIn("inventory", result["unknownConstraintClasses"])
        only_june, _ = pl.apply_constraints(self.detail_rows(), [
            {"dimension": "month", "key": "Jun 2026", "max_revenue": 50000}])
        june = sum(r["constrained_forecast"] for r in only_june if r["forecast_month"] == "Jun 2026")
        self.assertAlmostEqual(june, 50000, delta=0.5)
        self.assertEqual(len(result["bindingConstraints"]), 2)
        usa = sum(r["final_ai_forecast"] for r in self.detail_rows() if r["customer"] == "B - USA")
        self.assertGreater(usa, 1000)
        self.assertGreater(result["totalRevenueBlocked"], 0)

    def test_counterfactual_drivers(self):
        rows, summary = pl.counterfactual(self.detail_rows(), [{"name": "base"}] + pl.DEFAULT_SCENARIOS)
        drivers = {d["driver"]: d for d in summary["drivers"]}
        self.assertEqual(drivers["base"]["revenueImpact"], 0.0)
        self.assertGreater(drivers["backlog conversion +10pp"]["revenueImpact"], 0)
        self.assertLess(drivers["demand -10%"]["revenueImpact"], 0)
        self.assertTrue(all(r["confidence"] == "hypothesis" for r in rows))

    def test_delivery_slip_moves_revenue_not_destroys_it(self):
        detail = self.detail_rows()
        rows, summary = pl.counterfactual(detail, [{"name": "slip", "delivery_slip_months": 1}])
        by_month = {r["forecast_month"]: r for r in rows}
        self.assertLess(by_month["May 2026"]["revenue_impact"], 0)
        self.assertGreater(by_month["Jun 2026"]["revenue_impact"], by_month["May 2026"]["revenue_impact"])
        # revenue that slips beyond the horizon is lost to this plan, everything else only moves
        total = sum(r["revenue_impact"] for r in rows)
        dec_backlog = sum(r["open_backlog"] * r["backlog_conversion_probability"] for r in detail
                          if r["forecast_month"] == "Dec 2026")
        self.assertAlmostEqual(total, -dec_backlog, delta=1.0)

    def test_rescue_ranks_by_expected_value(self):
        result = self.plan("rescue", "--detail", self.detail, "--top", "5")
        rows = read_csv(result["csvPath"])
        values = [float(r["impact_score"]) for r in rows]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertTrue(all(r["deadline"] for r in rows))
        self.assertTrue({r["action_type"] for r in rows} <= {"accelerate", "validate", "recover", "substitute", "de-risk"})
        self.assertIn("pullForward", result)

    def test_exceptions_have_owner_and_escalation(self):
        result = self.plan("exceptions", "--detail", self.detail, "--quality", self.quality)
        rows = read_csv(result["csvPath"])
        self.assertTrue(rows)
        for row in rows:
            self.assertTrue(row["owner_hint"] and row["escalation"] and row["next_action"] and row["exception_id"].startswith("EX-"))
        keys = [(r["forecast_month"], r["customer"], r["product"], r["exception_type"]) for r in rows]
        self.assertEqual(len(keys), len(set(keys)), "exceptions must be deduplicated")

    def test_trust_ranks_sources(self):
        ov = Path(self.tmp.name) / "ov.csv"
        ov.write_text("source;forecast;actual;ai_forecast;reason_code\nAI;100;95;100;\nAI;110;112;110;\n"
                      "Sales;150;95;100;\nSales;140;100;110;promo\nFinance;98;95;100;\n", encoding="utf-8")
        result = self.plan("trust", "--overrides", ov)
        rows = {r["source"]: r for r in read_csv(result["csvPath"])}
        self.assertEqual(rows["Sales"]["calibration"], "over-forecasts")
        self.assertLess(float(rows["Sales"]["lift_vs_ai"]), 0)
        self.assertGreater(float(rows["Finance"]["lift_vs_ai"]), 0)
        self.assertEqual(result["materialOverridesWithoutReason"], 1)

    def test_readiness_names_blockers(self):
        result = self.plan("readiness", "--input", HISTORY, "--detail", self.detail, "--quality", self.quality)
        self.assertIn(result["level"], ("autonomous_ready", "controlled_autonomy", "assisted", "manual_only"))
        self.assertIn("constraint_coverage", result["blockers"])
        rows = {r["dimension"]: r for r in read_csv(result["csvPath"])}
        self.assertGreaterEqual(int(rows["data_completeness"]["score"]), 90)
        self.assertEqual(len(rows), 10)

    def test_memory_append_and_compare(self):
        store = Path(self.tmp.name) / "mem"
        run(PLANNING, "memory", "--store", store, "--detail", self.detail, "--run-name", "c1", "--assumption", "x=1")
        run(PLANNING, "memory", "--store", store, "--detail", self.detail, "--run-name", "c2", "--assumption", "x=2")
        result = self.plan("memory", "--store", store, "--compare")
        self.assertEqual(result["runs"], 2)
        self.assertEqual(result["changedAssumptions"], ["x"])
        lessons = self.plan("memory", "--store", store, "--learn", "--detail", self.detail)
        self.assertGreater(lessons["rowCount"], 0)
        ids = [json.loads(l)["memory_id"] for l in (store / "planning-memory.jsonl").read_text().splitlines()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_council_consensus_is_within_agent_range(self):
        rows, summary = pl.council(self.detail_rows(), pl.read_table(self.quality))
        for month in {r["forecast_month"] for r in rows}:
            agents = [r for r in rows if r["forecast_month"] == month and r["agent_name"] != "arbitrator"]
            arb = next(r for r in rows if r["forecast_month"] == month and r["agent_name"] == "arbitrator")
            self.assertEqual(len(agents), 5)
            values = [a["agent_forecast"] for a in agents]
            self.assertTrue(min(values) <= arb["agent_forecast"] <= max(values))
            self.assertIn(arb["arbitrated_decision"], ("replace_roll", "confirm_roll", "challenge_roll", "annotate_only"))

    def test_governance_routes_to_roll_when_model_is_worse(self):
        quality = pl.read_table(self.quality)
        rows, summary = pl.governance(self.detail_rows(), quality)
        self.assertTrue(any(q["wape"] > q["roll_wape"] for q in quality), "example: roll forecast is better")
        self.assertEqual(summary["safeBaseline"], "roll_forecast")
        self.assertTrue(all(r["trust_state"] == "advisory_only" for r in rows))
        self.assertEqual(summary["autonomousRecommendations"], "human_review", "roll is better: review, not a data stop")
        biased = [dict(q, bias=0.3) for q in quality]
        self.assertEqual(pl.governance(self.detail_rows(), biased)[1]["autonomousRecommendations"], "blocked")
        good = [dict(q, wape=q["roll_wape"] / 2, bias=0.01) for q in quality]
        rows, summary = pl.governance(self.detail_rows(), good)
        self.assertEqual(summary["autonomousRecommendations"], "allowed")

    def test_war_room_and_loop(self):
        result = self.plan("war-room", "--detail", self.detail, "--quality", self.quality)
        self.assertIn("gap", result["headline"])
        self.assertTrue(read_csv(result["csvPath"]))
        store = Path(self.tmp.name) / "loopmem"
        loop = self.plan("loop", "--detail", self.detail, "--quality", self.quality, "--input", HISTORY,
                         "--store", store, "--run-name", "cycle-1")
        self.assertIn(loop["autonomy"], ("allowed", "human_review", "blocked"))
        for step in ("readiness", "governance", "gap_detection", "simulation", "decisions", "actions",
                     "exceptions", "learning"):
            self.assertTrue(Path(loop["steps"][step]["csvPath"]).exists(), step)
        self.assertTrue(Path(loop["runLog"]).exists())
        out = subprocess.run([sys.executable, "-I", str(PLANNING), "loop", "--detail", str(self.detail),
                              "--run-name", "cycle-1", "--output-directory", str(Path(self.tmp.name) / "plan")],
                             capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0, "a run folder must never be overwritten")

    def test_rejects_wrong_input(self):
        bad = Path(self.tmp.name) / "bad.csv"
        bad.write_text("a;b\n1;2\n", encoding="utf-8")
        out = subprocess.run([sys.executable, "-I", str(PLANNING), "goal-seek", "--detail", str(bad)],
                             capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("Not a forecast detail file", out.stderr)


if __name__ == "__main__":
    unittest.main()
