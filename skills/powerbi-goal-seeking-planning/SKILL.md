---
name: powerbi-goal-seeking-planning
description: "Reverse-plans what must happen to hit a Power BI revenue, budget, roll, margin, cash, or service target: gap decomposition, required backlog conversion, required demand uplift, and feasibility labels. Use when someone asks \"what do we need to hit budget\", \"Zielerreichung rückwärts rechnen\", \"Lücke zum Budget schließen\", or \"goal seek the target\"."
disable-model-invocation: true
---

# Power BI Goal-Seeking Planning

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-goal-seeking-planning/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the question is "What must happen to hit the target?" rather than "What will happen?"

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" goal-seek --detail "<forecast>/ai-forecast-detail.csv" --target budget --output-directory "<out>"
   ```
   Use `--target roll` for the roll forecast, `--target-value 50000` for a fixed monthly target, `--month "Jun 2026"` (repeatable) to limit months.
3. **Read the outputs.** `goal-seek.csv` has one row per month with `target_gap`, the split into `gap_from_backlog` and `gap_from_new_demand`, `required_backlog_conversion`, `required_demand_uplift`, `feasibility` and `reason`. When most segments have low confidence the label is `not_supported_by_data` and `feasibility_if_forecast_holds` shows what the numbers alone say. The JSON summary lists `topGapDrivers` (customer/product).
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Method (what the engine computes; add the judgement)

1. Select target: budget, roll forecast, prior year, management target, margin, or cash.
2. Calculate current plan gap by month.
3. Decompose the required change:
   - actual-to-date contribution
   - expected backlog conversion
   - residual demand required
   - customer/product gap drivers
4. Rank feasible levers:
   - improve conversion
   - pull forward backlog
   - recover customer demand
   - substitute product/customer demand
   - challenge the target if infeasible
5. Label target feasibility:
   - `achievable`
   - `stretch`
   - `unlikely`
   - `not_supported_by_data`

## Required outputs

- `forecast_month`
- `target_name`
- `target_value`
- `current_forecast`
- `target_gap`
- `required_backlog_conversion`
- `required_residual_demand`
- `top_required_segments`
- `feasibility`
- `explanation`

## Guardrails

- Do not treat target closure as evidence that the target is realistic.
- Separate mathematically required revenue from operationally feasible revenue.
