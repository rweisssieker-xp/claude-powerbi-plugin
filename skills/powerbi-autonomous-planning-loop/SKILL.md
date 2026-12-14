---
name: powerbi-autonomous-planning-loop
description: "Runs a closed-loop Power BI planning cycle: observe actuals and backlog, forecast, detect gaps, simulate scenarios, decide, act, learn, and version the run, without touching PBIX files. Use when someone asks for an \"autonomous planning loop\", \"Planungszyklus\", \"rollierende Planung automatisieren\", or \"recurring forecast control cycle\"."
disable-model-invocation: true
---

# Power BI Autonomous Planning Loop

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-autonomous-planning-loop/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the user wants planning to run as a recurring control cycle rather than a one-time forecast.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` and `ai-forecast-model-quality.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" loop --detail "<forecast>/ai-forecast-detail.csv" --quality "<forecast>/ai-forecast-model-quality.csv" --input "<rows.json>" --store "<memory folder>" --run-name 2026-06 --output-directory "<out>"
   ```
   Run the forecast step yourself first (step 2 below). `--readiness-threshold 40` sets when autonomous recommendations stop.
3. **Read the outputs.** Each run writes its own immutable folder `<out>/<run-name>/` (readiness, governance, `planning-gap-detection.csv`, counterfactual, `planning-decisions.csv`, rescue, exceptions, `planning-learning-events.csv`) and appends one line to `<out>/planning-run-log.csv`. An existing run name is refused. When readiness or governance stop the loop, the decisions are `advisory` and no rescue actions are generated.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Loop

1. **Observe**: load actuals, open backlog, forecast outputs, model quality, overrides, and action status.
2. **Forecast**: run or reuse `Invoke-PowerBIAIForecast.ps1` (live, Windows) or the Python worker described in `powerbi-forecast` (exported data).
3. **Detect**: identify gaps to budget, roll, prior year, and committed actions.
4. **Simulate**: create target, base, risk, and rescue scenarios.
5. **Decide**: classify items as trusted, challenge, rescue, de-risk, or advisory.
6. **Act**: create action records with owner hints, probability, impact, and due date.
7. **Learn**: compare outcomes to forecast and update trust, bias, and readiness signals.
8. **Repeat**: preserve a versioned run record for the next cycle.

## Required artifacts

- `planning-run-log.csv`
- `planning-gap-detection.csv`
- `planning-decisions.csv`
- `planning-learning-events.csv`

## Guardrails

- Keep every run immutable and timestamped.
- Never overwrite management numbers; store autonomous recommendations separately.
- Stop autonomous action recommendations when readiness is below threshold.
