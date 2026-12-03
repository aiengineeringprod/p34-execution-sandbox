# Azure deployment (template, not verified here)

`main.bicep` sketches Container Apps (API internal, UI external), PostgreSQL Flexible Server,
a user-assigned managed identity, and a Container Apps environment.

Not done in this project:
- No `az bicep build` or what-if run, no deployment, no Key Vault wiring, no private networking.
- The API key secrets (`AUTH_KEYS`) must come from Key Vault references, not plain env values.
- The container backend is not deployable on Container Apps as configured: it needs a Docker engine,
  which this template does not provide. Only the host subprocess backend is intended for it.
- Live Azure OpenAI is not used. This project makes no model calls.

Before production: add Key Vault, private endpoints, revoke UPDATE/DELETE on `audit_events`,
a shared concurrency limiter, a dedicated sandbox host or VM with cgroups, and retention rules for
captured output.
