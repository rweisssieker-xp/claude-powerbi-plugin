# Skills And MCP Surface

pbi-workbench exposes 22 Claude skills backed by local Python and PowerShell scripts. It does not bundle an MCP server (see below for working with Microsoft's).

## Skill Surface

The plugin manifest points Claude to `./skills`. The current skill set is:

- `powerbi-desktop`: primary Power BI Desktop, PBIP, DAX, Power Query, Fabric read-only, release QA, governance, and safety workflow.
- `powerbi-autonomous-planning-loop`: closed-loop actuals, forecast, gap, scenario, action, tracking, and learning cycle.
- `powerbi-goal-seeking-planning`: target-back planning for budget, roll forecast, margin, and cash goals.
- `powerbi-constraint-aware-planning`: delivery, capacity, inventory, margin, cash, customer, and sales-resource feasibility checks.
- `powerbi-revenue-digital-twin`: scenario model for revenue target gaps and rescue levers.
- `powerbi-autonomous-forecast-agents`: multi-agent forecast council with dissent and arbitration.
- `powerbi-autonomous-exception-management`: planning exception detection, ownership hints, status, and closure evidence.
- `powerbi-revenue-rescue-mode`: action board for forecast gaps and revenue rescue.
- `powerbi-forecast-trust-market`: forecast trust, override quality, model-vs-human accuracy, and bias tracking.
- `powerbi-causal-counterfactual-forecasting`: causal and counterfactual forecast scenario framing.
- `powerbi-self-healing-forecast-governance`: model demotion, unsafe recommendation blocking, and safer baseline routing.
- `powerbi-planning-memory`: append-only planning memory for assumptions, actions, overrides, actuals, and learning signals.
- `powerbi-planning-readiness-score`: readiness scoring for autonomous planning.
- `powerbi-forecast-war-room`: executive gap review, ownership, action status, and confidence monitoring.

## MCP: working with Microsoft's Power BI MCP servers

pbi-workbench does not bundle an MCP server. It runs local Python and PowerShell scripts, so it works without extra installs and without signing in anywhere. It pairs well with Microsoft's official Power BI MCP servers (public preview) when you have them connected in Claude:

| | pbi-workbench | Power BI Modeling / Authoring MCP (local) | Remote Power BI MCP |
|---|---|---|---|
| Purpose | review, KPI trust, release gate, safe PBIP changes with backup and undo, report pages, forecast and planning | create and change semantic models in an open Desktop file or a Fabric workspace | query semantic models in the Power BI service in natural language |
| Install | this plugin | `npx @microsoft/powerbi-modeling-mcp` (accept Microsoft's EULA first) or the VS Code extension | `https://api.fabric.microsoft.com/v1/mcp/powerbi`, Entra sign-in |
| Writes | PBIP/TMDL/PBIR files, always with dry run, zip backup and undo | the live model | nothing (read) |

How the skills use them: when tools from one of these servers are connected, `powerbi-desktop` routes live model edits and service queries to them, and keeps using pbi-workbench for review, governance, trust scoring, release gates, report pages and planning. Before an MCP server changes a live model, the skill saves the project (PBIP) or runs a pbi-workbench review first, so there is a baseline to compare against and roll back to. Without those servers, everything in this plugin works on its own.

Links: [microsoft/powerbi-modeling-mcp](https://github.com/microsoft/powerbi-modeling-mcp), [Power BI MCP servers overview](https://learn.microsoft.com/power-bi/developer/mcp/mcp-servers-overview).

## Safety Expectations

- Skills must preserve local-first behavior unless a user explicitly supplies live read-only evidence.
- Fabric live workflows must remain GET-only and token-file based.
- No skill should imply publish, promote, refresh trigger, rebind, delete, endorsement, or hidden login behavior.
- Secrets and tokens must not be written into generated findings, docs, or review artifacts.
