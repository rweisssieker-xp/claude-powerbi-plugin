---
name: powerbi-causal-counterfactual-forecasting
description: "Adds causal and counterfactual reasoning to Power BI sales forecasts (working days, holidays, delivery, price, lifecycle, stockouts, campaigns, customer behavior) with best/base/worst cases and driver impact. Use when someone asks \"why did the forecast change\", \"what if delivery slips\", \"Was-wäre-wenn\", \"Treiber der Umsatzlücke\", or \"counterfactual scenarios\"."
disable-model-invocation: true
---

# Power BI Causal Counterfactual Forecasting

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-causal-counterfactual-forecasting/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the user asks why a forecast changes, what causes a revenue gap, or what would happen under alternative assumptions.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" counterfactual --detail "<forecast>/ai-forecast-detail.csv" --output-directory "<out>"
   ```
   Without `--scenarios` the engine runs six standard drivers: backlog conversion +10pp, delivery slips one month, demand follows prior year, demand -10%, price +3%, exclude low-confidence segments. For the user's own what-if, pass a JSON list: `[{"name": "USA delivery slip", "driver_type": "operations", "delivery_slip_months": 1, "filter": {"customer": "B - USA"}}]` (keys: `backlog_conversion_delta`, `demand_pct`, `price_pct`, `delivery_slip_months`, `demand_from_history`, `exclude_confidence`, `filter` by customer/product/month/segment/confidence).
3. **Read the outputs.** `counterfactual.csv` has one row per driver and month with `base_value`, `counterfactual_value`, `revenue_impact`, `driver_type`, `actionability` and `confidence` = `hypothesis`. A delivery slip moves revenue between months; only what slips past the horizon is lost. The JSON summary ranks drivers by total impact.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Feature families

- calendar: working days, holidays, month length, fiscal periods
- order flow: order age, requested delivery, planned delivery, status, backlog value
- customer behavior: recency, frequency, average order value, churn or reactivation signals
- product lifecycle: new product, mature product, discontinued product, replacement product
- operations: supply constraints, delivery delay, stockout indicators
- commercial: price change, discounting, campaign, sales initiative, budget/roll assumptions

## Method (what the engine computes; add the judgement)

1. Separate correlation from actionable cause. Do not claim causality without a plausible mechanism and supporting time sequence.
2. Build counterfactuals:
   - if backlog conversion improves
   - if delivery slips
   - if customer demand follows prior year
   - if budget pressure is ignored
   - if low-confidence segments are excluded
3. Quantify sensitivity:
   - revenue impact
   - probability
   - confidence
   - affected customer/product/month
4. Explain the causal story in one sentence per material driver.

## Required outputs

- `forecast_month`
- `driver`
- `driver_type`
- `base_value`
- `counterfactual_value`
- `revenue_impact`
- `confidence`
- `evidence`
- `actionability`

## Guardrails

- Mark drivers as `hypothesis` when the data only supports association.
- Avoid overfitting small customer/product segments.
- Use backtests to prove that adding a driver improves WAPE or bias before making it a default weight.
