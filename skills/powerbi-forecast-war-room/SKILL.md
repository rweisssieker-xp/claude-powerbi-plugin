---
name: powerbi-forecast-war-room
description: "Builds a Power BI forecast war room or control tower: executive gap summary, top deltas, backlog at risk, rescue board, owner hints, status, and confidence monitoring with a daily or weekly rhythm. Use when someone asks for a \"war room\", \"Forecast-Cockpit\", \"Control Tower\", or \"executive revenue review\"."
disable-model-invocation: true
---

# Power BI Forecast War Room

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-forecast-war-room/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the user wants a management control tower around the forecast rather than only CSV outputs.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` and `ai-forecast-model-quality.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" war-room --detail "<forecast>/ai-forecast-detail.csv" --quality "<forecast>/ai-forecast-model-quality.csv" --target budget --output-directory "<out>"
   ```
3. **Read the outputs.** `war-room.csv` is the action list (`issue_type`, `revenue_at_risk`, `recommended_action`, `owner_hint`, `status`, `due_date`, `confidence`, `evidence`). The JSON summary holds the views: `headline`, `monthStatus` (green/amber/red), `topDeltasVsRoll`, `backlogAtRisk`, `rescueBoard`, `councilDissent`, `modelQuality`, `scenarios` and `openExceptions`. Present it as the war room; offer a Dashboard artifact for a recurring view.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Operating rhythm

1. Daily or weekly refresh of forecast outputs.
2. Review month-level gap to budget, roll, and prior year.
3. Open top deltas as action items.
4. Assign owner hints by customer hierarchy, product line, sales group, or region when available.
5. Track status:
   - open
   - validated
   - escalated
   - rescued
   - lost
   - ignored due to low data confidence
6. Review model quality and override trust after actuals land.

## War room views

- executive gap summary
- top risk customers/products
- backlog at risk
- rescue action board
- agent council dissent
- trust score by source
- model quality by horizon
- counterfactual scenarios

## Required outputs

- `forecast_month`
- `issue_type`
- `customer`
- `product`
- `revenue_at_risk`
- `recommended_action`
- `owner_hint`
- `status`
- `due_date`
- `confidence`
- `evidence`

## Guardrails

- Every red item needs an action or an explicit reason to ignore.
- Do not mix unvalidated AI recommendations with committed management numbers.
- Keep action status separate from model forecast values so reporting remains auditable.
