---
name: powerbi-forecast-trust-market
description: "Designs and evaluates forecast trust scoring across AI, sales, finance, and management: override tracking, calibration, model-vs-human accuracy, and bias by source. Use when someone asks for \"forecast trust\", \"Override-Qualität\", \"wer forecastet besser\", or \"human vs model accuracy\"."
disable-model-invocation: true
---

# Power BI Forecast Trust Market

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-forecast-trust-market/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the user wants the forecast to learn from human judgment, overrides, and organizational accuracy over time.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Override history.** This skill needs past forecasts with their actuals, not a new forecast. Ask for the override export or build it from forecast versions and actuals.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" trust --overrides "<overrides.csv>" --output-directory "<out>"
   ```
   The overrides file has one row per forecast and source after actuals arrived: `source` (or `role`), `forecast`, `actual`, and where available `ai_forecast`, `roll_forecast`, `confidence` (0-1 or %), `reason_code`, `segment`, `forecast_month`. If the user only has the pieces, build this file first and show the mapping. `--tolerance 0.1` sets the hit-rate band.
3. **Read the outputs.** `trust.csv` has per source `wape`, `bias`, `hit_rate`, `lift_vs_ai` and `lift_vs_roll` (positive = better than that baseline), `directional_accuracy_vs_ai`, `confidence_calibration_error`, `material_overrides_without_reason`, `trust_score`, `calibration` and `weight_next_cycle`.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Concept

Every forecast can receive confidence signals from AI, Sales, Finance, Supply Chain, and Management. Later actuals determine which source was calibrated and which source was biased.

## Method (what the engine computes; add the judgement)

1. For each forecast version, capture:
   - AI forecast
   - roll forecast
   - budget
   - human override
   - confidence percentage
   - reason code
   - owner or role
   - timestamp
2. After actuals arrive, calculate:
   - absolute error
   - bias
   - directional accuracy
   - calibration error
   - trust score by role, segment, customer, product, and horizon
3. Feed the trust score back into the next forecast cycle:
   - high-trust human input can challenge model output
   - low-trust input remains visible but gets lower weight
   - biased sources trigger review rather than automatic blending

## Suggested tables

- `AI_Forecast_Version`
- `AI_Forecast_Override`
- `AI_Forecast_Actuals`
- `AI_Forecast_TrustScore`

## Required metrics

- WAPE
- bias
- hit rate within tolerance
- override lift versus AI baseline
- override lift versus roll forecast
- confidence calibration

## Guardrails

- Do not turn trust scores into personal blame. Frame them as calibration by source and context.
- Preserve the original AI forecast and human override separately.
- Require reason codes for overrides that materially change the forecast.
