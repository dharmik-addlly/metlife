# Connecting a Deployed System

The setup lives in **Monitor > Connections > Connect live environment**. It is available before release so Operations can prepare the details. After handover approval, the user arrives on Connections for the same system.

## Demonstration

The full tour has 44 steps. Steps 34-38 cover handover, environment setup, source connections, verification, and monitoring evidence.

1. **Handover complete:** show the selected system, approved version, and Connect live environment action. Explain that the engineering team deploys the system using the handover documents.
2. **Identify the deployed environment:** enter the application URL, Production or User testing, Azure resource group, and monitoring identity. The Deployment Owner supplies these details. India is fixed for this workspace.
3. **Select the evidence sources:** enter database views, logs, metrics and traces, campaign delivery events, and sales handoff connection references. Add LangSmith for an AI-enabled system and an alert destination when required.
4. **Verify access and the first evidence:** review the system and environment. The production monitoring service must check resource access, read-only permissions, recent records and events, the first analysis, and a test alert.
5. **Review monitoring:** open System health, inspect evidence, then review a suggestion. Changes still require a human decision.

## Source Owners

| Item | Supplied By | What To Provide |
| --- | --- | --- |
| Deployed environment | Deployment Owner | Application URL, environment, resource group |
| Monitoring identity | Cloud administrator | Approved identity or connection reference with read-only access |
| Database | Data Owner | Database resource and approved reporting views |
| Logs | Operations Owner | Log workspace and application log table |
| Metrics and traces | Operations Owner | Application Insights resource receiving system events |
| Campaign events | Campaign Owner | Delivery, failure and unsubscribe connection reference |
| Sales outcomes | Business Owner | Handoff and first-contact connection reference |
| AI traces | AI engineer | LangSmith trace collection, when AI is used |
| Alerts | Operations Owner | Approved Teams or email destination reference |

## Demo Behavior

The frontend saves setup per system and validates required fields and the application URL. A sample check validates the entered configuration only. It does not contact Azure, a database, LangSmith, or an alert destination. Live checks remain pending, and displayed monitoring results remain labelled sample evidence.

Credentials belong in the approved vault. The setup accepts resource names and references, not passwords or connection strings. The application must already send its logs, metrics and traces to the selected resources.

The production backend must perform the access and freshness checks and return their results before the UI can show a verified live connection. Saving configuration or approving handover must never be treated as proof that those checks passed.
