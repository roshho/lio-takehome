---
name: reuse-existing-tools
description: Find and reuse this project's capabilities when implementing or reviewing an API operation, agent tool, integration, CLI command, or shared helper.
---

# Reuse existing tools

1. Identify the operation and its inputs and outputs. Search by domain verb, route, or symbol, then read the nearest caller and its tests. For a development command, check the [Makefile](../../../Makefile) and `scripts/`. For an agent-callable capability, also check the current tool catalog.
2. For HTTP, use the [API reference](../../../docs/agents/api.md) to find the operation and its existing callers. Use the typed client in `frontend/src/lib/api/` from frontend code. Use the existing functions in `backend/app/services/` from Python when they provide the needed behavior. For scripts and integrations, look up the exact operation and schema in [OpenAPI](../../../docs/agents/openapi.json).
3. Reuse the existing entry point if it supports the caller's inputs, permissions, and error handling. Extend it when the change belongs in the shared contract and existing callers stay compatible. If a separate interface is needed, explain the capability gap and document its entry point, inputs, and invocation where callers will find it. Refresh the OpenAPI snapshot for HTTP contract changes.

When reviewing new code, check for duplicated operations and direct calls that bypass the repo's client or another shared entry point. Name the existing symbol and call site when proposing reuse. Run the applicable existing check through an affected caller and report the interface you reused or added.
