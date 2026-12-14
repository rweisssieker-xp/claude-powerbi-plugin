---
name: powerbi-constraint-aware-planning
description: "Constrains Power BI revenue plans by delivery, capacity, stock, supply, margin, cash, payment terms, customer credit, and sales resources, showing unconstrained versus constrained values. Use when someone asks for a \"realistic plan given capacity\", \"Engpässe in der Planung\", \"constrained forecast\", or \"machbarer Plan\"."
disable-model-invocation: true
---

# Power BI Constraint-Aware Planning

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-constraint-aware-planning/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when autonomous planning must respect operational limits.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" constraints --detail "<forecast>/ai-forecast-detail.csv" --constraints "<constraints.json>" --output-directory "<out>"
   ```
   Write the constraints the user names into a JSON list first, one object each: `{"name": "Werk Juni", "type": "capacity", "dimension": "month", "key": "Jun 2026", "max_revenue": 50000, "resolution": "Sonderschicht"}`. `type` is one of delivery, inventory, capacity, commercial, customer, sales; `dimension` is total, month, customer, product or segment (`customer|product`); `month` optionally narrows a customer or product limit to one month. Show the user the JSON before running.
3. **Read the outputs.** `constraints.csv` lists every customer/product/month the constraints cut, with `unconstrained_forecast`, `constrained_forecast`, `revenue_blocked`, `constraint_type`, `constraint_severity`, `evidence` and `recommended_resolution`. The JSON summary has the month totals (`byMonth`), the binding constraints and `unknownConstraintClasses`: report those as `unknown`, never as no risk.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Constraint classes

- delivery: planned date, requested date, delay, shipment risk
- inventory: stockout, substitute availability, item lifecycle
- capacity: production, picking, shipping, service bottlenecks
- commercial: margin, discount, price change, payment terms
- customer: block status, churn risk, buying cadence, credit risk
- sales: owner capacity, account priority, campaign timing

## Method (what the engine computes; add the judgement)

1. Start from an unconstrained forecast or target scenario.
2. Apply constraints as filters or down-weighting factors.
3. Produce both unconstrained and constrained values.
4. Explain every material reduction.
5. Mark missing constraints as `unknown`, not as zero risk.

## Required outputs

- `forecast_month`
- `customer`
- `product`
- `unconstrained_forecast`
- `constrained_forecast`
- `constraint_type`
- `constraint_severity`
- `revenue_blocked`
- `evidence`
- `recommended_resolution`

## Guardrails

- Never assume demand can convert when delivery or credit constraints contradict it.
- Keep constraint assumptions auditable and separate from statistical demand.
