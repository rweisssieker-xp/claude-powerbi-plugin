---
name: powerbi-autonomous-forecast-agents
description: "Runs a council of forecast agents (backlog, demand, budget defense, sales skeptic, risk, arbitrator) over Power BI sales forecasts and returns consensus, dissent, confidence, and recommended action. Use when someone asks for \"forecast council\", \"agent debate on the forecast\", \"Forecast-Agenten\", or \"challenge the forecast from multiple perspectives\"."
disable-model-invocation: true
---

# Power BI Autonomous Forecast Agents

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-autonomous-forecast-agents/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the user wants an agent council rather than one blended forecast. The goal is a structured debate that exposes why the forecast is high, low, risky, or trustworthy.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` and `ai-forecast-model-quality.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" council --detail "<forecast>/ai-forecast-detail.csv" --quality "<forecast>/ai-forecast-model-quality.csv" --output-directory "<out>"
   ```
3. **Read the outputs.** `council.csv` has, per month, one row per agent (backlog, demand, budget defense, sales skeptic, risk) and one `arbitrator` row with the median consensus, `dissent_spread`, `agent_confidence`, `recommended_action` and `arbitrated_decision` (`replace_roll`, `confirm_roll`, `challenge_roll`, `annotate_only`). Each agent is a fixed, documented rule; the backlog agent is marked `floor_only` and does not vote where orders cover less than 80% of the month. Add qualitative evidence per agent from the top deltas when you report.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Agent roles

- **Backlog Agent**: trusts open orders, delivery dates, status, order age, and learned conversion.
- **Demand Agent**: trusts seasonality, trend, intermittent demand, and customer/product history.
- **Budget Defense Agent**: explains the gap to budget and roll forecast.
- **Sales Skeptic Agent**: searches for optimism bias, volatile customers, sparse products, and weak evidence.
- **Risk Agent**: flags data quality, missing snapshots, memory fallback, biased backtests, delivery risk, and low-confidence matching.
- **Arbitrator Agent**: creates the final consensus, dissent, confidence, and recommended action.

## Method (what the engine computes; add the judgement)

1. Load the latest `ai-forecast-summary.csv`, `ai-forecast-detail.csv`, `ai-forecast-top-deltas.csv`, and `ai-forecast-model-quality.csv` when available.
2. Run each agent independently against the same month and grain.
3. Require every agent to provide:
   - forecast direction: up, down, or hold
   - evidence
   - confidence
   - top 3 risks
   - recommended action
4. The arbitrator produces:
   - consensus forecast
   - dissenting views
   - final risk flag
   - whether AI forecast can replace, challenge, or only annotate the roll forecast

## Output columns

- `forecast_month`
- `grain`
- `customer`
- `product`
- `agent_name`
- `agent_forecast`
- `agent_confidence`
- `evidence`
- `risk_flag`
- `recommended_action`
- `arbitrated_decision`

## Guardrails

- If model quality is worse than roll forecast, mark the result `advisory_only`.
- Do not hide dissent. Dissent is the value of the council.
- Use concrete customer/product/month evidence, not generic commentary.
