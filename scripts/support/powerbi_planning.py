"""Planning engine for pbi-workbench.

Works on the output of powerbi_ai_forecast.py (ai-forecast-detail.csv and
ai-forecast-model-quality.csv) and turns it into planning answers that the
planning skills report: goal seeking, constraints, counterfactual scenarios,
rescue actions, exceptions, forecast trust, readiness, planning memory, the
forecast council, the war room, governance, and the closed planning loop.

Standard library only. Every command writes <command>.csv (semicolon, UTF-8
with BOM, opens in German Excel) and <command>.json to the output folder and
prints a JSON summary to stdout.
"""

import argparse
import csv
import datetime as dt
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

SCHEMA = "pbi-workbench.planning.v1"
NUMERIC = (
    "actual_sales", "open_backlog", "backlog_conversion_probability",
    "expected_backlog_revenue", "budget", "roll_forecast",
    "statistical_demand_forecast", "residual_demand_forecast", "raw_ai_forecast",
    "final_ai_forecast", "forecast_low", "forecast_high", "month_no",
    "horizon_months", "wape", "roll_wape", "bias", "ai_forecast",
)


# ---------------------------------------------------------------- input/output

def read_table(path):
    """Read a CSV (comma or semicolon, optional BOM) or a JSON list/{rows}."""
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        rows = data.get("rows", data) if isinstance(data, dict) else data
    else:
        text = path.read_text(encoding="utf-8-sig")
        first = text.splitlines()[0] if text else ""
        delim = ";" if first.count(";") >= first.count(",") else ","
        rows = list(csv.DictReader(text.splitlines(), delimiter=delim))
    out = []
    for row in rows:
        clean = {}
        for key, value in row.items():
            key = (key or "").strip()
            if key in NUMERIC or key.endswith(("_value", "_pct", "forecast", "actual")):
                clean[key] = to_float(value)
            else:
                clean[key] = value.strip() if isinstance(value, str) else value
        out.append(clean)
    return out


def to_float(value):
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(" ", "")
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return 0.0


def write_outputs(out_dir, name, rows, summary):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"{name}.csv"
    json_path = out_dir / f"{name}.json"
    fields = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or ["empty"], delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: fmt(v) for k, v in row.items()})
    payload = {"schema": SCHEMA, "command": name, "summary": summary, "rows": rows}
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = dict(summary)
    summary.update({"schema": SCHEMA, "command": name, "csvPath": str(csv_path),
                    "jsonPath": str(json_path), "rowCount": len(rows)})
    return summary


def fmt(value):
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return value


def r2(value):
    return round(float(value), 2)


def share(part, whole):
    return round(part / whole, 4) if whole else 0.0


# ----------------------------------------------------------------- aggregation

def segment_key(row):
    return (row.get("customer") or row.get("customer_hierarchy") or "",
            row.get("product") or row.get("product_line") or "")


def month_sort_key(row):
    return (int(row.get("month_no") or 0), row.get("forecast_month", ""))


def by_month(detail):
    months = {}
    for row in sorted(detail, key=month_sort_key):
        m = months.setdefault(row["forecast_month"], defaultdict(float))
        m["month_no"] = row.get("month_no", 0)
        for field in ("actual_sales", "open_backlog", "expected_backlog_revenue", "budget",
                      "roll_forecast", "final_ai_forecast", "forecast_low", "forecast_high",
                      "residual_demand_forecast", "statistical_demand_forecast"):
            m[field] += row.get(field, 0.0)
        m["rows"] += 1
        if row.get("confidence") == "low":
            m["low_confidence_rows"] += 1
    return months


def target_value(row_or_month, target, fixed=None):
    if fixed is not None:
        return fixed
    return {"budget": row_or_month.get("budget", 0.0),
            "roll": row_or_month.get("roll_forecast", 0.0)}.get(target, 0.0)


def unconverted_backlog(row):
    return max(0.0, row.get("open_backlog", 0.0) - row.get("expected_backlog_revenue", 0.0))


def load_detail(args):
    detail = read_table(args.detail)
    if not detail:
        raise SystemExit("The forecast detail file has no rows.")
    missing = [f for f in ("forecast_month", "final_ai_forecast") if f not in detail[0]]
    if missing:
        raise SystemExit("Not a forecast detail file (missing " + ", ".join(missing)
                         + "). Run powerbi_ai_forecast.py first and pass ai-forecast-detail.csv.")
    return detail


# --------------------------------------------------------------- goal seeking

def goal_seek(detail, target="budget", target_value_fixed=None, months=None):
    rows = []
    for month, m in by_month(detail).items():
        if months and month not in months:
            continue
        tgt = target_value(m, target, target_value_fixed)
        forecast = m["final_ai_forecast"]
        gap = tgt - forecast
        backlog_upside = max(0.0, m["open_backlog"] - m["expected_backlog_revenue"])
        residual = m["residual_demand_forecast"]
        from_backlog = min(max(gap, 0.0), backlog_upside)
        from_demand = max(0.0, gap - from_backlog)
        required_conversion = share(m["expected_backlog_revenue"] + from_backlog, m["open_backlog"]) \
            if m["open_backlog"] else 0.0
        demand_uplift = share(from_demand, residual) if residual else (None if from_demand else 0.0)
        low_share = share(m["low_confidence_rows"], m["rows"])
        if tgt <= 0:
            label = "not_supported_by_data"
            reason = f"no {target} value for this month"
        elif gap <= 0:
            label, reason = "achievable", "forecast already meets the target"
        elif from_demand == 0:
            label, reason = "achievable", "gap closes with backlog that is not yet expected to convert"
        else:
            uplift = "new demand with no demand forecast" if demand_uplift is None else f"{demand_uplift:.0%} more demand"
            needs = f"needs all open backlog plus {uplift}" if m["open_backlog"] > 0 else f"needs {uplift} than forecast"
            label = "stretch" if demand_uplift is not None and demand_uplift <= 0.15 else "unlikely"
            reason = needs
        if_holds = label
        if label != "not_supported_by_data" and gap > 0 and low_share > 0.5:
            label = "not_supported_by_data"
            reason = f"{low_share:.0%} of segments have low forecast confidence; if the forecast holds: {if_holds} ({reason})"
        rows.append({
            "forecast_month": month, "target_name": target if target_value_fixed is None else "fixed",
            "target_value": r2(tgt), "current_forecast": r2(forecast), "target_gap": r2(gap),
            "gap_from_backlog": r2(from_backlog), "gap_from_new_demand": r2(from_demand),
            "required_backlog_conversion": required_conversion,
            "current_backlog_conversion": share(m["expected_backlog_revenue"], m["open_backlog"]) if m["open_backlog"] else 0.0,
            "required_residual_demand": r2(residual + from_demand),
            "required_demand_uplift": demand_uplift,
            "feasibility": label, "feasibility_if_forecast_holds": if_holds,
            "low_confidence_share": low_share, "reason": reason,
        })
    total_target = sum(r["target_value"] for r in rows)
    total_forecast = sum(r["current_forecast"] for r in rows)
    drivers = segment_gaps(detail, target, months)[:5]
    summary = {
        "target": target, "totalTarget": r2(total_target), "totalForecast": r2(total_forecast),
        "totalGap": r2(total_target - total_forecast),
        "attainment": share(total_forecast, total_target),
        "feasibilityCounts": count_by(rows, "feasibility"),
        "topGapDrivers": drivers,
    }
    return rows, summary


def segment_gaps(detail, target="budget", months=None):
    gaps = defaultdict(float)
    for row in detail:
        if months and row["forecast_month"] not in months:
            continue
        gaps[segment_key(row)] += target_value(row, target) - row["final_ai_forecast"]
    ranked = sorted(gaps.items(), key=lambda kv: kv[1], reverse=True)
    return [{"customer": k[0], "product": k[1], "gap": r2(v)} for k, v in ranked if v > 0]


def count_by(rows, field):
    counts = defaultdict(int)
    for row in rows:
        counts[row[field]] += 1
    return dict(counts)




def group(rows, keyfn):
    groups = {}
    for row in sorted(rows, key=month_sort_key):
        groups.setdefault(keyfn(row), []).append(row)
    return groups


def month_end(row):
    month = int(row.get("month_no") or 0)
    year = to_year(row.get("forecast_month", ""))
    if not (1 <= month <= 12) or not year:
        return ""
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return (nxt - dt.timedelta(days=1)).isoformat()


def to_year(label):
    for part in str(label).split():
        if part.isdigit() and len(part) == 4:
            return int(part)
    return None


def months_in(detail):
    return list(group(detail, lambda r: r["forecast_month"]).keys())


def severity(amount, total, floor=None):
    s = amount / total if total else 0
    level = "critical" if s >= 0.2 else "high" if s >= 0.1 else "medium" if s >= 0.03 else "low"
    order = ("critical", "high", "medium", "low")
    if floor and order.index(level) > order.index(floor):
        return floor
    return level


SEVERITY_ORDER = ("critical", "high", "medium", "low")


# ----------------------------------------------------------------- constraints

CONSTRAINT_CLASSES = ("delivery", "inventory", "capacity", "commercial", "customer", "sales")


def apply_constraints(detail, constraints):
    """Cap revenue by constraints, scaled pro rata over the rows each one covers.

    constraint: {name, type (one of CONSTRAINT_CLASSES), dimension (total, month,
    customer, product, segment), key, month (optional), max_revenue, resolution (optional)}.
    """
    values = {id(r): r["final_ai_forecast"] for r in detail}
    reasons = defaultdict(list)
    binding = []
    for c in constraints:
        dim = c.get("dimension", "total")
        cap = to_float(c.get("max_revenue"))
        members = [r for r in detail if matches(r, dim, c.get("key"))]
        if c.get("month"):
            members = [r for r in members if r["forecast_month"] == c["month"]]
        total = sum(values[id(r)] for r in members)
        if total <= cap or total <= 0:
            continue
        factor = cap / total
        name = c.get("name") or f"{dim}:{c.get('key')}"
        for r in members:
            cut = values[id(r)] * (1 - factor)
            values[id(r)] -= cut
            reasons[id(r)].append((c, name, cut))
        binding.append({"constraint": name, "type": c.get("type", "capacity"), "dimension": dim,
                        "key": c.get("key"), "month": c.get("month"),
                        "unconstrained": r2(total), "cap": r2(cap), "cut": r2(total - cap)})
    grand = sum(r["final_ai_forecast"] for r in detail) or 1.0
    rows = []
    for r in sorted(detail, key=month_sort_key):
        if not reasons[id(r)]:
            continue
        cust, prod = segment_key(r)
        blocked = r["final_ai_forecast"] - values[id(r)]
        main = max(reasons[id(r)], key=lambda x: x[2])
        rows.append({
            "forecast_month": r["forecast_month"], "customer": cust, "product": prod,
            "unconstrained_forecast": r2(r["final_ai_forecast"]), "constrained_forecast": r2(values[id(r)]),
            "constraint_type": main[0].get("type", "capacity"),
            "constraint_severity": severity(blocked, grand / max(1, len(months_in(detail)))),
            "revenue_blocked": r2(blocked),
            "evidence": "; ".join(f"{n} (cap {r2(to_float(c.get('max_revenue')))}) cuts {r2(cut)}" for c, n, cut in reasons[id(r)]),
            "recommended_resolution": main[0].get("resolution") or default_resolution(main[0].get("type", "capacity")),
        })
    month_rows = []
    for month, members in group(detail, lambda r: r["forecast_month"]).items():
        unc = sum(r["final_ai_forecast"] for r in members)
        con = sum(values[id(r)] for r in members)
        month_rows.append({"forecast_month": month, "unconstrained_forecast": r2(unc),
                           "constrained_forecast": r2(con), "revenue_blocked": r2(unc - con)})
    given = {c.get("type", "capacity") for c in constraints}
    summary = {"constraintsChecked": len(constraints), "bindingConstraints": binding,
               "byMonth": month_rows,
               "totalUnconstrained": r2(sum(m["unconstrained_forecast"] for m in month_rows)),
               "totalConstrained": r2(sum(m["constrained_forecast"] for m in month_rows)),
               "unknownConstraintClasses": [k for k in CONSTRAINT_CLASSES if k not in given],
               "note": "Constraint classes without data are unknown, not zero risk."}
    summary["totalRevenueBlocked"] = r2(summary["totalUnconstrained"] - summary["totalConstrained"])
    return rows, summary


def default_resolution(kind):
    return {
        "delivery": "confirm delivery dates with logistics; expedite or split shipments",
        "inventory": "check stock and substitutes; release safety stock where allowed",
        "capacity": "add shift or overtime, or move volume to a month with free capacity",
        "commercial": "check margin and payment terms before pushing volume",
        "customer": "clear credit or block status with finance before booking",
        "sales": "re-prioritise accounts or add sales capacity",
    }.get(kind, "review the constraint with its owner")


def matches(row, dimension, key):
    if dimension == "total":
        return True
    if dimension == "month":
        return row["forecast_month"] == key
    if dimension == "customer":
        return key in (row.get("customer"), row.get("customer_hierarchy"))
    if dimension == "product":
        return key in (row.get("product"), row.get("product_line"))
    if dimension == "segment":
        return "|".join(segment_key(row)) == key
    if dimension == "confidence":
        return row.get("confidence") == key
    return False


# -------------------------------------------------------------- counterfactual

DEFAULT_SCENARIOS = [
    {"name": "backlog conversion +10pp", "driver_type": "order_flow", "backlog_conversion_delta": 0.10,
     "actionability": "actionable: clear delivery and admin blockers"},
    {"name": "delivery slips one month", "driver_type": "operations", "delivery_slip_months": 1,
     "actionability": "actionable: expedite at-risk orders"},
    {"name": "demand follows prior year", "driver_type": "customer_behavior", "demand_from_history": True,
     "actionability": "monitor: depends on customer behaviour"},
    {"name": "demand -10%", "driver_type": "customer_behavior", "demand_pct": -0.10,
     "actionability": "partly actionable: sales activation"},
    {"name": "price +3%", "driver_type": "commercial", "price_pct": 0.03,
     "actionability": "actionable: price decision, check volume elasticity"},
    {"name": "exclude low-confidence segments", "driver_type": "data", "exclude_confidence": "low",
     "actionability": "planning choice: what the plan rests on without weak segments"},
]


def scenario_value(row, s):
    """Forecast for one row under scenario s, as a change to the engine's final forecast.

    The base scenario (no assumptions) returns final_ai_forecast unchanged. A delivery
    slip removes this month's expected backlog revenue; the caller books it later.
    """
    if s.get("exclude_confidence") and row.get("confidence") == s["exclude_confidence"]:
        return 0.0
    value = row["final_ai_forecast"]
    prob = row["backlog_conversion_probability"]
    new_prob = min(1.0, max(0.0, prob + s.get("backlog_conversion_delta", 0.0)))
    value += row["open_backlog"] * (new_prob - prob)
    if s.get("demand_from_history"):
        floor = row["actual_sales"] + row["open_backlog"] * new_prob
        value = max(floor, row["statistical_demand_forecast"])
    value += row["residual_demand_forecast"] * s.get("demand_pct", 0.0)
    if s.get("delivery_slip_months"):
        value -= row["open_backlog"] * new_prob
    value *= 1 + s.get("price_pct", 0.0)
    return max(0.0, value)


def counterfactual(detail, scenarios=None):
    scenarios = scenarios or DEFAULT_SCENARIOS
    months = months_in(detail)
    base = {m: sum(r["final_ai_forecast"] for r in detail if r["forecast_month"] == m) for m in months}
    base_total = sum(base.values())
    rows, totals_out = [], []
    for s in scenarios:
        flt = s.get("filter", {})
        totals = defaultdict(float)
        for row in detail:
            month = row["forecast_month"]
            if not all(matches(row, dim, key) for dim, key in flt.items()):
                totals[month] += row["final_ai_forecast"]
                continue
            totals[month] += scenario_value(row, s)
            if s.get("delivery_slip_months"):
                new_prob = min(1.0, max(0.0, row["backlog_conversion_probability"]
                                        + s.get("backlog_conversion_delta", 0.0)))
                idx = months.index(month) + int(s["delivery_slip_months"])
                if idx < len(months):
                    totals[months[idx]] += row["open_backlog"] * new_prob * (1 + s.get("price_pct", 0.0))
        assumptions = {k: v for k, v in s.items() if k not in ("name", "driver_type", "actionability")}
        for month in months:
            impact = totals[month] - base[month]
            rows.append({
                "forecast_month": month, "driver": s["name"], "driver_type": s.get("driver_type", "scenario"),
                "base_value": r2(base[month]), "counterfactual_value": r2(totals[month]),
                "revenue_impact": r2(impact), "confidence": "hypothesis",
                "evidence": "engine sensitivity: " + json.dumps(assumptions, ensure_ascii=False),
                "actionability": s.get("actionability", "review"),
            })
        totals_out.append({"driver": s["name"], "total": r2(sum(totals.values())),
                           "revenueImpact": r2(sum(totals.values()) - base_total)})
    totals_out.sort(key=lambda d: abs(d["revenueImpact"]), reverse=True)
    return rows, {"baseTotal": r2(base_total), "drivers": totals_out,
                  "note": ("Every driver is a sensitivity of the forecast engine (confidence 'hypothesis'). "
                           "Call a driver causal only with a plausible mechanism, the right time order, "
                           "and a backtest that improves WAPE or bias.")}


# ----------------------------------------------------------------- rescue mode

CONFIDENCE_WEIGHT = {"high": 1.00, "medium": 0.70, "low": 0.35}
URGENCY_WEIGHT = (1.25, 1.00, 0.80)


def rescue(detail, target="budget", top=15, months=None):
    first = min((int(r.get("month_no") or 0) for r in detail), default=0)
    actions = []
    for row in detail:
        if months and row["forecast_month"] not in months:
            continue
        gap = target_value(row, target) - row["final_ai_forecast"]
        if gap <= 0:
            continue
        cust, prod = segment_key(row)
        conf = row.get("confidence") or "medium"
        offset = int(row.get("month_no") or first) - first
        urgency = URGENCY_WEIGHT[offset] if offset < len(URGENCY_WEIGHT) else 0.6
        exploratory = row.get("risk_flag") == "sparse"
        pull = min(gap, unconverted_backlog(row))
        prob_backlog = row["backlog_conversion_probability"]
        if pull > 0:
            add(actions, row, "accelerate", pull, max(prob_backlog, 0.5), conf, urgency, "pull_forward",
                f"{r2(unconverted_backlog(row))} open backlog is not yet expected to invoice",
                "clear delivery and admin blockers; confirm invoice dates with the customer", exploratory,
                "check delivery reliability before pulling orders forward")
        new = gap - pull
        if new <= 0:
            continue
        if conf == "low" or exploratory:
            add(actions, row, "de-risk", new, 1.0, conf, urgency, "plan_reduction",
                "low-confidence or sparse segment should not carry the plan",
                "move this gap out of the committed plan or validate it with sales", exploratory, "")
            continue
        add(actions, row, "validate", new, 0.5, conf, urgency, "new_demand",
            f"{r2(new)} of the gap needs new orders; sales input required",
            f"ask the account owner of {cust} for a committed order view", exploratory, "")
        recover_basis = max(0.0, row["statistical_demand_forecast"] - row["final_ai_forecast"])
        if recover_basis > 0:
            add(actions, row, "recover", min(new, recover_basis), 0.4, conf, urgency, "new_demand",
                f"segment runs {r2(recover_basis)} below its seasonal/history level",
                f"reactivate {cust} for {prod}: offer, visit or campaign", exploratory,
                "discounts to recover volume can hurt margin")
        add(actions, row, "substitute", new * 0.3, 0.25, conf, urgency, "new_demand",
            "part of the gap could move to alternative products or customers",
            f"offer substitutes for {prod}", exploratory, "substitution can shift margin mix")
    actions.sort(key=lambda a: a["impact_score"], reverse=True)
    for rank, a in enumerate(actions, 1):
        a["rank"] = rank
    ranked = actions[:top] if top else actions
    gap_total = sum(max(0.0, target_value(r, target) - r["final_ai_forecast"]) for r in detail
                    if not months or r["forecast_month"] in months)
    recoverable = [a for a in ranked if a["action_type"] != "de-risk"]
    expected = sum(a["expected_revenue_impact"] * a["probability"] for a in recoverable)
    return ranked, {
        "target": target, "gapTotal": r2(gap_total), "actionsFound": len(actions),
        "expectedRecoveryTopActions": r2(expected), "coverageOfGap": share(expected, gap_total),
        "pullForward": r2(sum(a["expected_revenue_impact"] for a in recoverable if a["revenue_source"] == "pull_forward")),
        "newDemandNeeded": r2(sum(a["expected_revenue_impact"] for a in recoverable if a["revenue_source"] == "new_demand")),
        "scoring": "impact_score = expected_revenue_impact x probability x confidence weight x urgency weight",
        "note": "Probabilities are planning defaults; replace them with your own win rates when known.",
    }


def add(actions, row, kind, impact, prob, conf, urgency, source, reason, next_action, exploratory, side_effect):
    cust, prod = segment_key(row)
    actions.append({
        "forecast_month": row["forecast_month"], "action_type": kind, "customer": cust, "product": prod,
        "expected_revenue_impact": r2(impact), "probability": round(prob, 2),
        "impact_score": r2(impact * prob * CONFIDENCE_WEIGHT.get(conf, 0.7) * urgency),
        "revenue_source": source, "deadline": month_end(row), "owner_hint": f"Account owner {cust}",
        "reason": reason, "next_action": next_action,
        "risk_flag": "exploratory" if exploratory else (row.get("risk_flag") or "normal"),
        "side_effect_warning": side_effect,
    })


# ------------------------------------------------------------------ exceptions

def exceptions(detail, quality=None, target="budget", min_share=0.02):
    total_target = sum(target_value(r, target) for r in detail) or sum(r["final_ai_forecast"] for r in detail) or 1.0
    found = {}

    def put(e):
        key = (e["forecast_month"], e["customer"], e["product"], e["exception_type"])
        if key not in found or e["revenue_impact"] > found[key]["revenue_impact"]:
            found[key] = e

    gap_type = f"{target}_gap"
    months = months_in(detail)
    horizon = f"{months[0]} - {months[-1]}" if months else ""
    month_target = {m: sum(target_value(r, target) for r in detail if r["forecast_month"] == m) for m in months}
    seg_target = defaultdict(float)
    for r in detail:
        seg_target[segment_key(r)] += target_value(r, target)
    for seg in segment_gaps(detail, target):
        own = seg_target[(seg["customer"], seg["product"])]
        if seg["gap"] / total_target >= min_share or (own and seg["gap"] / own >= 0.10):
            put({"exception_type": gap_type, "forecast_month": horizon, "customer": seg["customer"],
                 "product": seg["product"], "revenue_impact": seg["gap"], "severity": severity(seg["gap"], total_target, floor="medium"),
                 "evidence": f"segment forecast is {r2(seg['gap'])} below {target} over the horizon",
                 "owner_hint": f"Account owner {seg['customer']}",
                 "next_action": "open rescue actions for this segment (powerbi-revenue-rescue-mode)"})
    for row in detail:
        cust, prod = segment_key(row)
        gap = target_value(row, target) - row["final_ai_forecast"]
        if gap > 0 and gap / (month_target.get(row["forecast_month"]) or total_target) >= 0.05:
            put(exc(gap_type, row, gap, total_target, f"forecast {r2(row['final_ai_forecast'])} vs {target} {r2(target_value(row, target))}",
                    "open a rescue action (powerbi-revenue-rescue-mode)"))
        prob = row["backlog_conversion_probability"]
        at_risk = row["open_backlog"] * (1 - prob)
        if at_risk > 0 and prob < 0.3:
            put(exc("delivery_risk", row, at_risk, total_target,
                    f"only {prob:.0%} of {r2(row['open_backlog'])} backlog expected to invoice",
                    "escalate delivery dates with logistics"))
        elif at_risk > 0 and prob < 0.6:
            put(exc("backlog_at_risk", row, at_risk, total_target,
                    f"{r2(at_risk)} backlog at risk, conversion {prob:.0%}", "confirm delivery and invoice dates"))
        if row.get("risk_flag") == "sparse" and row["final_ai_forecast"] > 0:
            put(exc("sparse_segment", row, row["final_ai_forecast"], total_target,
                    "too little history; forecast falls back to hierarchy level",
                    "do not let this segment carry the plan; validate with sales"))
    gs_rows, _ = goal_seek(detail, target)
    for g in gs_rows:
        if g["feasibility"] in ("unlikely", "not_supported_by_data") and g["target_gap"] > 0:
            put({"exception_type": "target_infeasible", "forecast_month": g["forecast_month"],
                 "customer": "(all)", "product": "(all)", "revenue_impact": g["target_gap"],
                 "severity": severity(g["target_gap"], total_target, floor="high"),
                 "evidence": g["reason"], "owner_hint": "Head of Sales / FP&A",
                 "next_action": "decide: rescue plan or approved target change"})
    for q in quality or []:
        if q.get("risk_flag") in ("biased", "advisory_only") or q.get("wape", 0) > q.get("roll_wape", 1e9):
            put({"exception_type": "model_biased", "forecast_month": f"horizon {int(q.get('horizon_months', 0))}",
                 "customer": q.get("segment", "Total"), "product": "(all)",
                 "revenue_impact": r2(abs(q.get("ai_forecast", 0.0) - q.get("actual_sales", 0.0))),
                 "severity": "high",
                 "evidence": f"AI WAPE {q.get('wape', 0):.1%} vs roll {q.get('roll_wape', 0):.1%}, bias {q.get('bias', 0):+.1%}",
                 "owner_hint": "Forecast model owner",
                 "next_action": "use the roll forecast as baseline for this horizon (powerbi-self-healing-forecast-governance)"})
    _, gov = governance(detail, quality or [])
    for blocker in gov["dataQualityBlockers"]:
        put({"exception_type": "data_quality_blocker", "forecast_month": "(all)", "customer": "(all)",
             "product": "(all)", "revenue_impact": 0.0, "severity": "high", "evidence": blocker,
             "owner_hint": "Data owner", "next_action": "fix the data before autonomous recommendations"})
    council_rows, _ = council(detail, quality)
    for r in council_rows:
        if r["agent_name"] == "arbitrator" and r["agent_confidence"] == "low":
            put({"exception_type": "human_override_required", "forecast_month": r["forecast_month"],
                 "customer": "(all)", "product": "(all)", "revenue_impact": r2(r["dissent_spread"]),
                 "severity": "medium", "evidence": r["evidence"], "owner_hint": "Sales and finance leads",
                 "next_action": "agree a human forecast for this month and record it as an override"})
    out = sorted(found.values(), key=lambda e: (SEVERITY_ORDER.index(e["severity"]), -e["revenue_impact"]))
    for i, e in enumerate(out, 1):
        e["exception_id"] = f"EX-{i:03d}"
        e["status"] = "open"
        e["escalation"] = {"critical": "management today", "high": "head of sales this week",
                           "medium": "account owner", "low": "monitor"}[e["severity"]]
        e["closure_evidence"] = "required to close: actuals, owner response or a rule-based check"
    cols = ("exception_id", "forecast_month", "exception_type", "customer", "product", "revenue_impact",
            "severity", "owner_hint", "status", "next_action", "evidence", "escalation", "closure_evidence")
    out = [{c: e.get(c, "") for c in cols} for e in out]
    return out, {"exceptions": len(out), "bySeverity": count_by(out, "severity"),
                 "byType": count_by(out, "exception_type")}


def exc(kind, row, amount, total, evidence, next_action):
    cust, prod = segment_key(row)
    return {"exception_type": kind, "forecast_month": row["forecast_month"], "customer": cust,
            "product": prod, "revenue_impact": r2(amount), "severity": severity(amount, total),
            "evidence": evidence, "owner_hint": f"Account owner {cust}", "next_action": next_action}


# ------------------------------------------------------------------ trust market

def forecast_trust(overrides, tolerance=0.10):
    """Rows: source (or role), forecast, actual; optional ai_forecast, roll_forecast,
    confidence (0-1 or %), reason_code, segment, forecast_month."""
    groups = defaultdict(list)
    for row in overrides:
        groups[row.get("source") or row.get("role") or "unknown"].append(row)
    rows, missing_reasons = [], 0
    for source, items in groups.items():
        actual = sum(i.get("actual", 0.0) for i in items)
        fc = sum(i.get("forecast", 0.0) for i in items)
        abs_err = sum(abs(i.get("forecast", 0.0) - i.get("actual", 0.0)) for i in items)
        hits = [bool(i.get("actual")) and abs(i["forecast"] - i["actual"]) <= tolerance * abs(i["actual"]) for i in items]
        row = {"source": source, "observations": len(items), "actual": r2(actual), "forecast": r2(fc),
               "wape": share(abs_err, abs(actual)), "bias": share(fc - actual, abs(actual)),
               "hit_rate": share(sum(hits), len(items))}
        for base in ("ai_forecast", "roll_forecast"):
            if any(base in i and i.get(base) for i in items):
                base_err = sum(abs(i.get(base, 0.0) - i.get("actual", 0.0)) for i in items)
                row[f"lift_vs_{base.replace('_forecast', '')}"] = round(share(base_err - abs_err, abs(actual)), 4)
                moved = [i for i in items if i.get(base)]
                right = sum(1 for i in moved
                            if (i["forecast"] - i[base]) * (i["actual"] - i[base]) > 0 or i["forecast"] == i[base])
                row[f"directional_accuracy_vs_{base.replace('_forecast', '')}"] = share(right, len(moved))
        confs = [(conf_value(i.get("confidence")), h) for i, h in zip(items, hits) if i.get("confidence") not in (None, "", 0.0)]
        if confs:
            row["confidence_calibration_error"] = round(abs(statistics.mean(c for c, _ in confs)
                                                           - statistics.mean(1.0 if h else 0.0 for _, h in confs)), 4)
        material = [i for i in items if i.get("ai_forecast") and abs(i["forecast"] - i["ai_forecast"]) > tolerance * abs(i["ai_forecast"])]
        row["material_overrides_without_reason"] = sum(1 for i in material if not i.get("reason_code"))
        missing_reasons += row["material_overrides_without_reason"]
        rows.append(row)
    rows.sort(key=lambda r: (r["wape"], abs(r["bias"])))
    for i, r in enumerate(rows, 1):
        r["trust_rank"] = i
        r["trust_score"] = max(0, round(100 * (1 - min(1.0, r["wape"])) - 50 * min(1.0, abs(r["bias"]))))
        r["calibration"] = ("over-forecasts" if r["bias"] > 0.05 else
                            "under-forecasts" if r["bias"] < -0.05 else "calibrated")
        r["weight_next_cycle"] = ("can challenge the model" if r["trust_score"] >= 80 and r["calibration"] == "calibrated"
                                  else "review before blending" if r["calibration"] != "calibrated"
                                  else "visible, lower weight")
    return rows, {"sources": len(rows), "mostTrusted": rows[0]["source"] if rows else None,
                  "materialOverridesWithoutReason": missing_reasons,
                  "note": "Trust scores describe calibration by source and context, not individual performance."}


def conf_value(value):
    value = to_float(value)
    return value / 100.0 if value > 1 else value


# ------------------------------------------------------------------- readiness

READINESS_LEVELS = ((80, "autonomous_ready"), (60, "controlled_autonomy"), (40, "assisted"), (0, "manual_only"))


def readiness(inputs=None, detail=None, quality=None, constraints=None, overrides=None, actions=None, memory=None):
    rows_in = inputs or []
    keys = list(rows_in[0].keys()) if rows_in else []
    sales_k = next((k for k in keys if "Sales" in k), None)
    backlog_k = next((k for k in keys if "Backlog" in k), None)
    checks = []

    def add(name, score, evidence, step):
        score = int(max(0, min(100, round(score))))
        status = "ok" if score >= 80 else "partial" if score >= 40 else "missing"
        checks.append({"dimension": name, "score": score, "status": status, "evidence": evidence,
                       "blocker": "yes" if score < 40 else "", "recommended_next_step": step if score < 80 else ""})

    if rows_in:
        def ym(r):
            return (int(to_float(r.get("Dates[Calendar Year]"))), int(to_float(r.get("Dates[Calendar MonthNumber]"))))
        with_sales = [ym(r) for r in rows_in if to_float(r.get(sales_k))]
        last = max(with_sales) if with_sales else (0, 0)
        past = [r for r in rows_in if ym(r) < last]  # closed months only; future months have no sales yet
        empty = sum(1 for r in past if not to_float(r.get(sales_k)))
        history = len({ym(r) for r in past})
        add("data_completeness", 100 * (1 - share(empty, len(past))) * min(1.0, history / 24),
            f"{empty} of {len(past)} closed-month rows without sales; {history} months of history",
            "fill missing sales and provide 24 months of history")
        backlog_months = {(r.get("Dates[Calendar Year]"), r.get("Dates[Calendar MonthNumber]"))
                          for r in rows_in if backlog_k and to_float(r.get(backlog_k))}
        add("backlog_snapshot_availability", 100 * min(1.0, len(backlog_months) / 12),
            f"backlog in {len(backlog_months)} months" if backlog_k else "no backlog column",
            "store a monthly snapshot of open backlog (at least 12 months)")
        both = sum(1 for r in rows_in if backlog_k and to_float(r.get(backlog_k)) and to_float(r.get(sales_k)))
        add("order_to_invoice_matching", 100 * min(1.0, both / 12),
            f"{both} rows with both backlog and invoiced sales",
            "keep backlog and invoices on the same customer/product/month keys")
    else:
        add("data_completeness", 0, "no input rows given", "pass the forecast input with --input")
    if quality:
        tot = [q for q in quality if q.get("segment") in ("Total", "")] or quality
        better = sum(1 for q in tot if q["wape"] <= q.get("roll_wape", q["wape"]))
        add("forecast_backtest_quality", 100 * share(better, len(tot)) if tot else 0,
            ", ".join(f"h{int(q['horizon_months'])}: AI {q['wape']:.1%} vs roll {q.get('roll_wape', 0):.1%}" for q in tot),
            "improve the model until it beats the roll forecast")
        worst = max(abs(q.get("bias", 0.0)) for q in tot)
        add("bias_control", 100 * (1 - min(1.0, worst / 0.2)), f"largest bias {worst:+.1%}",
            "reduce systematic over/under forecasting below 10%")
    else:
        add("forecast_backtest_quality", 0, "no backtest", "run the forecast with --backtest")
    if detail:
        segs = {segment_key(r) for r in detail}
        sparse = {segment_key(r) for r in detail if r.get("risk_flag") == "sparse"}
        add("grain_coverage", 100 * (1 - share(len(sparse), len(segs))),
            f"{len(sparse)} of {len(segs)} segments sparse", "aggregate sparse segments or add history")
    classes = {c.get("type", "capacity") for c in constraints or []}
    add("constraint_coverage", 100 * len(classes & set(CONSTRAINT_CLASSES)) / len(CONSTRAINT_CLASSES),
        f"{len(classes)} of {len(CONSTRAINT_CLASSES)} constraint classes described",
        "describe delivery, inventory, capacity, commercial, customer and sales limits")
    add("human_override_tracking", 100 if overrides and any(o.get("actual") for o in overrides) else 50 if overrides else 0,
        f"{len(overrides or [])} override records", "record overrides with reason code and later actuals")
    add("action_tracking", 100 if actions else 0, f"{len(actions or [])} action records",
        "track rescue actions with status and outcome")
    add("planning_memory", min(100, 34 * (memory or 0)), f"{memory or 0} stored planning runs",
        "store every planning run (powerbi-planning-memory)")
    score = round(statistics.mean(c["score"] for c in checks))
    level = next(name for floor, name in READINESS_LEVELS if score >= floor)
    snapshot_ok = any(c["dimension"] == "backlog_snapshot_availability" and c["score"] >= 80 for c in checks)
    backtest_ok = any(c["dimension"] == "forecast_backtest_quality" and c["score"] > 0 for c in checks)
    if level == "autonomous_ready" and not (snapshot_ok and backtest_ok):
        level = "controlled_autonomy"
    blockers = [c["dimension"] for c in checks if c["blocker"]]
    nxt = min((c for c in checks if c["score"] < 80), key=lambda c: c["score"], default=None)
    return checks, {"readinessScore": score, "level": level, "blockers": blockers,
                    "nextBestImprovement": nxt["recommended_next_step"] if nxt else None}


# --------------------------------------------------------------------- memory

def memory_path(store):
    return Path(store) / "planning-memory.jsonl"


def memory_events(store):
    path = memory_path(store)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def memory_append(store, run_name, detail, assumptions, quality=None, source_artifact=""):
    """Append one planning run: assumptions, per-segment forecasts and quality events (append-only)."""
    store = Path(store)
    store.mkdir(parents=True, exist_ok=True)
    existing = memory_events(store)
    start = len(existing) + 1
    as_of = detail[0].get("as_of_date", "") if detail else ""
    grain = detail[0].get("grain", "") if detail else ""
    now = dt.datetime.now().isoformat(timespec="seconds")
    events = [{"event_type": "scenario_assumption", "forecast_month": "", "entity_key": k, "signal": v,
               "impact": None, "lesson": ""} for k, v in sorted(assumptions.items())]
    for r in detail:
        events.append({"event_type": "forecast_run", "forecast_month": r["forecast_month"],
                       "entity_key": "|".join(segment_key(r)), "signal": r2(r["final_ai_forecast"]),
                       "impact": r2(r["final_ai_forecast"] - r["roll_forecast"]), "lesson": "",
                       "grain": r.get("grain", grain)})
    for q in quality or []:
        events.append({"event_type": "model_quality_event", "forecast_month": f"horizon {int(q.get('horizon_months', 0))}",
                       "entity_key": q.get("segment", "Total"), "signal": q.get("wape"), "impact": q.get("bias"),
                       "lesson": "roll forecast is better than AI" if q.get("wape", 0) > q.get("roll_wape", 1e9) else ""})
    with memory_path(store).open("a", encoding="utf-8") as handle:
        for i, e in enumerate(events):
            record = {"memory_id": f"M-{start + i:06d}", "run": run_name, "recorded_at": now, "as_of_date": as_of,
                      "grain": e.pop("grain", grain), "source_artifact": source_artifact}
            record.update(e)
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"run": run_name, "events": len(events), "store": str(memory_path(store))}


def memory_learn(store, detail, tolerance=0.10):
    """Compare stored forecasts with actuals now in the detail and derive lessons."""
    events = memory_events(store)
    if not events:
        raise SystemExit(f"No planning memory at {memory_path(store)}. Append a run first.")
    actual = {(r["forecast_month"], "|".join(segment_key(r))): r["actual_sales"] for r in detail if r["actual_sales"] > 0}
    errors = defaultdict(list)
    rows = []
    for e in events:
        if e["event_type"] != "forecast_run":
            continue
        key = (e["forecast_month"], e["entity_key"])
        if key in actual and actual[key]:
            err = (e["signal"] - actual[key]) / actual[key]
            errors[e["entity_key"]].append((e["run"], e["forecast_month"], err))
    for entity, errs in sorted(errors.items()):
        mean_err = statistics.mean(x[2] for x in errs)
        lesson = ("segment is consistently optimistic" if mean_err > tolerance else
                  "segment is consistently pessimistic" if mean_err < -tolerance else "segment forecast is calibrated")
        rows.append({"event_type": "segment_lesson", "entity_key": entity, "observations": len(errs),
                     "signal": round(mean_err, 4), "lesson": lesson,
                     "evidence": "; ".join(f"{run} {m}: {err:+.0%}" for run, m, err in errs[:6])})
    runs = sorted({e["run"] for e in events})
    return rows, {"runs": len(runs), "lessons": count_by(rows, "lesson") if rows else {},
                  "note": "Lessons need closed months: a forecast is only compared once actuals exist."}


def memory_compare(store):
    events = memory_events(store)
    runs = []
    for e in events:
        if e["run"] not in runs:
            runs.append(e["run"])
    if len(runs) < 2:
        return [], {"runs": len(runs), "note": "Need two runs to compare."}
    prev, cur = runs[-2], runs[-1]

    def month_totals(run):
        totals = defaultdict(float)
        for e in events:
            if e["run"] == run and e["event_type"] == "forecast_run":
                totals[e["forecast_month"]] += e["signal"]
        return totals

    def assumptions(run):
        return {e["entity_key"]: e["signal"] for e in events if e["run"] == run and e["event_type"] == "scenario_assumption"}

    p, c = month_totals(prev), month_totals(cur)
    rows = [{"forecast_month": m, "previous_run": prev, "current_run": cur, "previous_forecast": r2(p.get(m, 0.0)),
             "current_forecast": r2(c.get(m, 0.0)), "change": r2(c.get(m, 0.0) - p.get(m, 0.0))}
            for m in sorted(set(p) | set(c), key=lambda m: (to_year(m) or 0, MONTHS.index(m.split()[0]) if m.split()[0] in MONTHS else 0))]
    pa, ca = assumptions(prev), assumptions(cur)
    changed = sorted(k for k in set(pa) | set(ca) if pa.get(k) != ca.get(k))
    return rows, {"runs": len(runs), "changedAssumptions": changed, "totalChange": r2(sum(r["change"] for r in rows))}


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# -------------------------------------------------------------------- council

def council(detail, quality=None):
    model_worse = any(q["wape"] > q.get("roll_wape", q["wape"]) for q in (quality or []))
    rows = []
    for month, m in by_month(detail).items():
        roll = m["roll_forecast"]
        agents = {
            "backlog_agent": (m["actual_sales"] + m["expected_backlog_revenue"],
                              f"actuals {r2(m['actual_sales'])} + expected backlog {r2(m['expected_backlog_revenue'])} of {r2(m['open_backlog'])} open"),
            "demand_agent": (max(m["final_ai_forecast"], m["actual_sales"] + m["expected_backlog_revenue"] + m["residual_demand_forecast"]),
                             f"history-based demand {r2(m['statistical_demand_forecast'])}, residual {r2(m['residual_demand_forecast'])}"),
            "budget_defense_agent": (m["budget"] if m["budget"] else m["final_ai_forecast"],
                                     f"budget {r2(m['budget'])}, roll {r2(roll)}"),
            "sales_skeptic_agent": (min([v for v in (roll, m["final_ai_forecast"]) if v > 0] or [0.0]),
                                    f"{int(m['low_confidence_rows'])} of {int(m['rows'])} segments low confidence; takes the lower of roll and AI"),
            "risk_agent": (m["forecast_low"], f"AI low band {r2(m['forecast_low'])}"
                           + ("; model worse than roll in backtest" if model_worse else "")),
        }
        # The backlog agent only sees ordered revenue. Where orders cover less than 80% of the
        # month it is a floor, not a forecast: show it, but keep it out of consensus and spread.
        coverage = share(agents["backlog_agent"][0], max(roll, m["final_ai_forecast"]))
        voting = {k: v for k, v in agents.items() if not (k == "backlog_agent" and coverage < 0.8)}
        values = [v for v, _ in voting.values()]
        consensus = statistics.median(values)
        spread = max(values) - min(values)
        rel = share(spread, consensus) if consensus else 0.0
        conf = "high" if rel <= 0.15 else "medium" if rel <= 0.4 else "low"
        if model_worse:
            decision = "annotate_only"
        elif conf == "high":
            decision = "replace_roll" if abs(consensus - roll) > 0.02 * max(roll, 1) else "confirm_roll"
        else:
            decision = "challenge_roll"
        for name, (value, evidence) in agents.items():
            direction = "up" if value > roll * 1.02 else "down" if value < roll * 0.98 else "hold"
            if name not in voting:
                evidence += f"; orders cover {coverage:.0%} of the month: floor only, not voting"
            rows.append({"forecast_month": month, "grain": "Total", "customer": "(all)", "product": "(all)",
                         "agent_name": name, "agent_forecast": r2(value), "direction_vs_roll": direction,
                         "agent_confidence": "" if name in voting else "floor_only", "evidence": evidence,
                         "risk_flag": "advisory_only" if model_worse else "",
                         "recommended_action": "", "arbitrated_decision": "", "dissent_spread": r2(spread)})
        dissent = max(voting, key=lambda k: abs(voting[k][0] - consensus))
        action = ("do not commit; resolve the " + dissent.replace("_", " ") + " view first" if conf == "low"
                  else "commit consensus; open rescue actions for the gap to budget" if m["budget"] and consensus < m["budget"]
                  else "commit consensus")
        rows.append({"forecast_month": month, "grain": "Total", "customer": "(all)", "product": "(all)",
                     "agent_name": "arbitrator", "agent_forecast": r2(consensus),
                     "direction_vs_roll": "up" if consensus > roll * 1.02 else "down" if consensus < roll * 0.98 else "hold",
                     "agent_confidence": conf,
                     "evidence": f"median of {len(voting)} voting agents; spread {r2(spread)} ({rel:.0%}); strongest dissent: {dissent}",
                     "risk_flag": "advisory_only" if model_worse else ("low_confidence" if conf == "low" else ""),
                     "recommended_action": action, "arbitrated_decision": decision, "dissent_spread": r2(spread)})
    arb = [r for r in rows if r["agent_name"] == "arbitrator"]
    return rows, {"months": len(arb), "lowConfidenceMonths": [r["forecast_month"] for r in arb if r["agent_confidence"] == "low"],
                  "totalConsensus": r2(sum(r["agent_forecast"] for r in arb)),
                  "decisions": count_by(arb, "arbitrated_decision"),
                  "method": "Each agent is a fixed, documented rule over the forecast detail; the arbitrator takes the median and keeps every dissent visible."}


# ------------------------------------------------------------------ governance

def governance(detail, quality, max_bias=0.10, challenge_margin=0.10):
    segs = {segment_key(r) for r in detail}
    sparse = {segment_key(r) for r in detail if r.get("risk_flag") == "sparse"}
    sparse_share = share(len(sparse), len(segs))
    blockers = []
    if sparse_share > 0.5:
        blockers.append(f"{sparse_share:.0%} of segments are sparse")
    no_snapshots = detail and not any(r["open_backlog"] > 0 for r in detail)
    rows = []
    for q in quality:
        ai, base, bias = q["wape"], q.get("roll_wape", q["wape"]), q.get("bias", 0.0)
        if blockers:
            state, action, reason = "blocked", "require data fix or human review", blockers[0]
        elif abs(bias) > max_bias:
            state, action, reason = "biased", "use roll forecast; review model", f"bias {bias:+.1%} beyond ±{max_bias:.0%}"
        elif ai > base:
            state, action, reason = "advisory_only", "annotate only; roll forecast stays primary", f"AI WAPE {ai:.1%} worse than roll {base:.1%}"
        elif ai > base * (1 - challenge_margin):
            state, action, reason = "challenge", "show AI and roll side by side", f"AI WAPE {ai:.1%} only slightly better than roll {base:.1%}"
        else:
            state, action, reason = "trusted", "use AI as primary planning input", f"AI WAPE {ai:.1%} clearly better than roll {base:.1%}"
        if no_snapshots and state == "trusted":
            state, action, reason = "needs_snapshot_data", "keep roll primary until backlog snapshots exist", "no open-backlog snapshots in the forecast input"
        rows.append({"forecast_month": "(backtest)", "horizon_months": int(q.get("horizon_months", 0)),
                     "segment": q.get("segment", "Total"), "ai_wape": q["wape"], "baseline_wape": base,
                     "bias": bias, "trust_state": state, "governance_action": action, "reason": reason})
    states = {r["trust_state"] for r in rows}
    # blocked: the data or a biased model make recommendations unsafe. human_review: the AI forecast is
    # not better than the roll forecast, so recommendations run on the roll forecast and need review.
    autonomy = ("blocked" if blockers or not rows or "biased" in states or "blocked" in states else
                "allowed" if states <= {"trusted"} else "human_review")
    return rows, {"autonomousRecommendations": autonomy, "dataQualityBlockers": blockers,
                  "trustStates": count_by(rows, "trust_state") if rows else {},
                  "safeBaseline": "ai_forecast" if autonomy == "allowed" else "roll_forecast",
                  "note": "No segment is hidden to improve apparent accuracy; hard segments stay in the scores."}


# -------------------------------------------------------------------- war room

def war_room(detail, quality=None, target="budget"):
    gs, gsum = goal_seek(detail, target)
    rescue_rows, rsum = rescue(detail, target, top=10)
    ex_rows, exsum = exceptions(detail, quality, target)
    council_rows, csum = council(detail, quality)
    gov_rows, gov = governance(detail, quality or [])
    cf_rows, cf = counterfactual(detail)
    items = []
    fix = {r["customer"] + "|" + r["product"] + "|" + r["forecast_month"]: r for r in rescue_rows}
    for e in ex_rows:
        if e["severity"] not in ("critical", "high", "medium"):
            continue
        res = fix.get(e["customer"] + "|" + e["product"] + "|" + e["forecast_month"])
        items.append({
            "forecast_month": e["forecast_month"], "issue_type": e["exception_type"], "customer": e["customer"],
            "product": e["product"], "revenue_at_risk": e["revenue_impact"],
            "recommended_action": res["next_action"] if res else e["next_action"], "owner_hint": e["owner_hint"],
            "status": "open", "due_date": res["deadline"] if res else "",
            "confidence": "low" if e["exception_type"] in ("sparse_segment", "model_biased") else "medium",
            "evidence": e["evidence"], "severity": e["severity"],
        })
    deltas = sorted(({"customer": segment_key(r)[0], "product": segment_key(r)[1], "forecast_month": r["forecast_month"],
                      "delta_vs_roll": r2(r["final_ai_forecast"] - r["roll_forecast"])} for r in detail),
                    key=lambda x: abs(x["delta_vs_roll"]), reverse=True)[:5]
    at_risk = sorted(({"customer": segment_key(r)[0], "product": segment_key(r)[1], "forecast_month": r["forecast_month"],
                       "backlog_at_risk": r2(r["open_backlog"] * (1 - r["backlog_conversion_probability"]))}
                      for r in detail if r["open_backlog"] > 0), key=lambda x: x["backlog_at_risk"], reverse=True)[:5]
    summary = {
        "headline": (f"Forecast {gsum['totalForecast']:,.0f} vs {target} {gsum['totalTarget']:,.0f}: "
                     f"gap {gsum['totalGap']:,.0f} ({gsum['attainment']:.0%} attainment)"),
        "monthStatus": [{"forecast_month": g["forecast_month"], "target": g["target_value"], "forecast": g["current_forecast"],
                         "gap": g["target_gap"], "feasibility": g["feasibility"],
                         "status": {"achievable": "green", "stretch": "amber"}.get(g["feasibility"], "red")} for g in gs],
        "topDeltasVsRoll": deltas, "backlogAtRisk": at_risk,
        "rescueBoard": rescue_rows[:5], "rescueCoverage": rsum["coverageOfGap"],
        "councilDissent": csum["lowConfidenceMonths"], "councilDecisions": csum["decisions"],
        "modelQuality": gov["trustStates"], "safeBaseline": gov["safeBaseline"],
        "scenarios": cf["drivers"], "openExceptions": exsum,
        "statusValues": ["open", "validated", "escalated", "rescued", "lost", "ignored_low_confidence"],
        "rhythm": "weekly: Monday gap review, Wednesday rescue status, Friday forecast refresh",
        "note": "AI recommendations are not committed management numbers.",
    }
    return items, summary


# ---------------------------------------------------------------- planning loop

def planning_loop(detail, quality, out_dir, store=None, target="budget", run_name=None,
                  inputs=None, readiness_threshold=40):
    out_dir = Path(out_dir)
    run_name = run_name or dt.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    run_dir = out_dir / run_name
    if run_dir.exists():
        raise SystemExit(f"Run {run_name} already exists in {out_dir}; runs are immutable. Pick a new --run-name.")
    steps = {}
    rd_rows, rd = readiness(inputs, detail, quality, memory=len({e["run"] for e in memory_events(store)}) if store else 0)
    steps["readiness"] = write_outputs(run_dir, "readiness", rd_rows, rd)
    gov_rows, gov = governance(detail, quality or [])
    steps["governance"] = write_outputs(run_dir, "governance", gov_rows, gov)
    gs_rows, gs = goal_seek(detail, target)
    steps["gap_detection"] = write_outputs(run_dir, "planning-gap-detection", gs_rows, gs)
    cf_rows, cf = counterfactual(detail)
    steps["simulation"] = write_outputs(run_dir, "counterfactual", cf_rows, cf)
    stop = rd["readinessScore"] < readiness_threshold or gov["autonomousRecommendations"] == "blocked"
    decisions = []
    for g in gs_rows:
        cls = ("advisory" if stop else "trusted" if g["feasibility"] == "achievable" and gov["safeBaseline"] == "ai_forecast"
               else "rescue" if g["feasibility"] in ("achievable", "stretch") else "de-risk" if g["feasibility"] == "unlikely"
               else "challenge")
        decisions.append({"forecast_month": g["forecast_month"], "decision_class": cls, "gap": g["target_gap"],
                          "feasibility": g["feasibility"], "baseline": gov["safeBaseline"],
                          "reason": ("autonomous recommendations stopped: readiness or governance below threshold" if stop
                                     else g["reason"])})
    steps["decisions"] = write_outputs(run_dir, "planning-decisions", decisions, {"byClass": count_by(decisions, "decision_class")})
    rs_rows, rs = rescue(detail, target) if not stop else ([], {"coverageOfGap": 0.0, "note": "stopped by readiness/governance"})
    steps["actions"] = write_outputs(run_dir, "rescue", rs_rows, rs)
    ex_rows, ex = exceptions(detail, quality, target)
    steps["exceptions"] = write_outputs(run_dir, "exceptions", ex_rows, ex)
    learning = []
    if store:
        appended = memory_append(store, run_name, detail, {"target": target, "safeBaseline": gov["safeBaseline"]},
                                 quality, str(run_dir))
        lessons, _ = memory_learn(store, detail)
        learning = [dict(l, run=run_name) for l in lessons]
        steps["memory"] = appended
    steps["learning"] = write_outputs(run_dir, "planning-learning-events", learning, {"lessons": len(learning)})
    log = [{"run": run_name, "recorded_at": dt.datetime.now().isoformat(timespec="seconds"),
            "as_of_date": detail[0].get("as_of_date", ""), "target": target,
            "readiness": rd["readinessScore"], "readiness_level": rd["level"],
            "autonomy": gov["autonomousRecommendations"], "gap": gs["totalGap"], "attainment": gs["attainment"],
            "actions": len(rs_rows), "exceptions": ex["exceptions"], "stopped": stop}]
    log_path = out_dir / "planning-run-log.csv"
    new_file = not log_path.exists()
    out_dir.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8-sig" if new_file else "utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(log[0]), delimiter=";")
        if new_file:
            writer.writeheader()
        writer.writerow({k: fmt(v) for k, v in log[0].items()})
    return {"cycle": ["observe", "forecast", "detect", "simulate", "decide", "act", "learn", "repeat"],
            "run": run_name, "runFolder": str(run_dir), "runLog": str(log_path),
            "decision": ("stop: readiness below threshold" if stop and rd["readinessScore"] < readiness_threshold else
                         "stop: fix the data or the biased model first" if stop else
                         "human review before acting" if gov["autonomousRecommendations"] == "human_review" else
                         "act on rescue board"),
            "readiness": rd["readinessScore"], "autonomy": gov["autonomousRecommendations"],
            "gap": gs["totalGap"], "attainment": gs["attainment"], "rescueCoverage": rs["coverageOfGap"],
            "exceptions": ex["exceptions"], "lessons": len(learning), "steps": steps}


# ------------------------------------------------------------------------ CLI

def load_list(path, key):
    if not path:
        return None
    p = Path(path)
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            data = data.get(key, data.get("rows", []))
        return data
    return read_table(p)


def parse_args(argv):
    p = argparse.ArgumentParser(description="pbi-workbench planning engine (runs on powerbi_ai_forecast.py output)")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, detail=True, quality=False):
        if detail:
            sp.add_argument("--detail", required=True, help="ai-forecast-detail.csv from powerbi_ai_forecast.py")
        if quality:
            sp.add_argument("--quality", help="ai-forecast-model-quality.csv")
        sp.add_argument("--output-directory", default="powerbi-planning")
        return sp

    def target(sp):
        sp.add_argument("--target", choices=["budget", "roll"], default="budget")

    g = common(sub.add_parser("goal-seek", help="what must happen to hit the target"))
    target(g)
    g.add_argument("--target-value", type=float, help="fixed target per month instead of budget/roll")
    g.add_argument("--month", action="append", help="limit to these forecast months, e.g. 'Jun 2026'")
    c = common(sub.add_parser("constraints", help="cap the plan by delivery, inventory, capacity, credit, ..."))
    c.add_argument("--constraints", required=True, help="JSON list of {name,type,dimension,key,month,max_revenue,resolution}")
    s = common(sub.add_parser("counterfactual", help="driver scenarios and sensitivities"))
    s.add_argument("--scenarios", help="JSON list of scenarios; default: the six standard drivers")
    r = common(sub.add_parser("rescue", help="ranked actions to close the gap"))
    target(r)
    r.add_argument("--top", type=int, default=15)
    e = common(sub.add_parser("exceptions", help="managed exceptions with owner and escalation"), quality=True)
    target(e)
    t = common(sub.add_parser("trust", help="forecast trust by source from override history"), detail=False)
    t.add_argument("--overrides", required=True, help="CSV/JSON: source, forecast, actual[, ai_forecast, roll_forecast, confidence, reason_code]")
    t.add_argument("--tolerance", type=float, default=0.10)
    rd = common(sub.add_parser("readiness", help="planning readiness score"), detail=False, quality=True)
    rd.add_argument("--input", help="forecast input rows.json")
    rd.add_argument("--detail")
    rd.add_argument("--constraints")
    rd.add_argument("--overrides")
    rd.add_argument("--actions")
    rd.add_argument("--store", help="planning memory folder")
    m = common(sub.add_parser("memory", help="append a run, learn lessons, or compare the last two runs"), detail=False, quality=True)
    m.add_argument("--store", required=True, help="folder for planning-memory.jsonl")
    m.add_argument("--detail")
    m.add_argument("--run-name")
    m.add_argument("--assumption", action="append", default=[], help="key=value, repeatable")
    mode = m.add_mutually_exclusive_group()
    mode.add_argument("--compare", action="store_true")
    mode.add_argument("--learn", action="store_true", help="compare stored forecasts with actuals in --detail")
    common(sub.add_parser("council", help="forecast agent council: consensus and dissent"), quality=True)
    common(sub.add_parser("governance", help="trust states; route to a safe baseline"), quality=True)
    w = common(sub.add_parser("war-room", help="executive gap, risks, rescue board, dissent"), quality=True)
    target(w)
    lp = common(sub.add_parser("loop", help="closed planning loop, one immutable run folder per cycle"), quality=True)
    target(lp)
    lp.add_argument("--input", help="forecast input rows.json (for the readiness gate)")
    lp.add_argument("--store", help="planning memory folder")
    lp.add_argument("--run-name")
    lp.add_argument("--readiness-threshold", type=int, default=40)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    out = args.output_directory
    quality = read_table(args.quality) if getattr(args, "quality", None) else None
    cmd = args.command
    if cmd == "goal-seek":
        result = write_outputs(out, "goal-seek", *goal_seek(load_detail(args), args.target, args.target_value, args.month))
    elif cmd == "constraints":
        result = write_outputs(out, "constraints", *apply_constraints(load_detail(args), load_list(args.constraints, "constraints")))
    elif cmd == "counterfactual":
        result = write_outputs(out, "counterfactual", *counterfactual(load_detail(args), load_list(args.scenarios, "scenarios")))
    elif cmd == "rescue":
        result = write_outputs(out, "rescue", *rescue(load_detail(args), args.target, args.top))
    elif cmd == "exceptions":
        result = write_outputs(out, "exceptions", *exceptions(load_detail(args), quality, args.target))
    elif cmd == "trust":
        result = write_outputs(out, "trust", *forecast_trust(read_table(args.overrides), args.tolerance))
    elif cmd == "readiness":
        runs = len({e["run"] for e in memory_events(args.store)}) if args.store else 0
        result = write_outputs(out, "readiness", *readiness(
            read_table(args.input) if args.input else None, read_table(args.detail) if args.detail else None,
            quality, load_list(args.constraints, "constraints"), read_table(args.overrides) if args.overrides else None,
            read_table(args.actions) if args.actions else None, runs))
    elif cmd == "memory":
        if args.compare:
            result = write_outputs(out, "memory-compare", *memory_compare(args.store))
        elif args.learn:
            if not args.detail:
                raise SystemExit("memory --learn needs --detail with the latest actuals.")
            result = write_outputs(out, "memory-lessons", *memory_learn(args.store, read_table(args.detail)))
        else:
            if not args.detail:
                raise SystemExit("memory needs --detail to append a run, or --compare / --learn.")
            assumptions = dict(a.split("=", 1) for a in args.assumption if "=" in a)
            result = memory_append(args.store, args.run_name or dt.datetime.now().strftime("%Y-%m-%dT%H-%M-%S"),
                                   read_table(args.detail), assumptions, quality, str(args.detail))
            result.update({"schema": SCHEMA, "command": "memory"})
    elif cmd == "council":
        result = write_outputs(out, "council", *council(load_detail(args), quality))
    elif cmd == "governance":
        if not quality:
            raise SystemExit("governance needs --quality (ai-forecast-model-quality.csv from a --backtest run).")
        result = write_outputs(out, "governance", *governance(load_detail(args), quality))
    elif cmd == "war-room":
        result = write_outputs(out, "war-room", *war_room(load_detail(args), quality, args.target))
    elif cmd == "loop":
        result = planning_loop(load_detail(args), quality or [], out, args.store, args.target, args.run_name,
                               read_table(args.input) if args.input else None, args.readiness_threshold)
        result.update({"schema": SCHEMA, "command": "loop"})
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
