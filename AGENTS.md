# Development

Run `make verify` before completion and `make submission` before pushing. See [architecture](ARCHITECTURE.md) and [local tickets](docs/agents/issue-tracker.md).

Before adding a tool, integration, or helper, search the repo for an existing implementation and check its callers. Reuse a suitable interface. If a new interface is needed, explain the gap and document how to call it in the relevant reference. See the [reuse-existing-tools skill](.agents/skills/reuse-existing-tools/SKILL.md) for the lookup and review workflow.

For API calls, integrations, or contract changes, start with the [API reference](docs/agents/api.md). Reuse the client methods or backend helpers it links to, and refresh the OpenAPI snapshot when the HTTP contract changes.

Use Conventional Commit messages in the form `type: summary`. Choose a type that matches the change, such as `feat`, `fix`, `docs`, `refactor`, `test`, or `chore`.
