# StudioMeyer Memory

Connect Dify agents and workflows to a hosted knowledge graph for long-term facts, relationships, decisions, learnings and conversation context.

## Setup and connection

The configured minimum Dify version is 1.21.1, the current stable release at packaging. Earlier versions have not been evaluated.

1. Install **StudioMeyer Memory** from the Dify Marketplace when listed, or import the `.difypkg` from the [GitHub release](https://github.com/studiomeyer-io/studiomeyer-dify-plugins/releases).
2. Sign in to the [Memory portal](https://studiomeyer.io/en/portal/memory#memory-key) and create a Memory API key (prefix `nex_`).
3. In Dify's Tools settings, select StudioMeyer Memory and enter the key in the **Memory API key** secret field. Credential validation initializes the connection and lists available tools.
4. Allow outbound HTTPS to `memory.studiomeyer.io`. The fixed MCP endpoint is `https://memory.studiomeyer.io/mcp-base`. The plugin uses Streamable HTTP and Bearer authentication.

## Usage

Start with `nex_guide` and set **Topic** to `quickstart` or `writing`. Add the required tools to an agent or workflow. Try `nex_search` with **Query** set to `project decisions`.

All ten core tools are available. Each accepts an optional **Arguments** field containing a JSON object passed to the corresponding MCP tool. The following convenience fields are optional. They override the corresponding JSON keys when supplied.

| Tool | Convenience fields |
| --- | --- |
| `nex_search` | `query`, `secondQuery` |
| `nex_entity_open` | `name` |
| `nex_entity_observe` | Arguments |
| `nex_entity_relate` | Arguments |
| `nex_entity_replace` | Arguments |
| `nex_decide` | `action` |
| `nex_learn` | Arguments |
| `nex_guide` | `topic` |
| `nex_session_start` | `focus`, `project` |
| `nex_session_end` | Arguments |

Use the server guide for exact argument names, required fields and write semantics. The authenticated MCP schemas were unavailable during development, so the plugin does not assume additional required fields. For example, `{"topic":"writing"}` in Arguments calls the same guide as the Topic field.

For a multi-step conversation, provide the same conversation identifier in Arguments wherever the guide specifies it. The HTTP session is initialized for each invocation. Results include a human-readable text message and the complete MCP result as JSON. Write tools can persist or supersede knowledge. Use only a key with appropriate permissions. Rate limits and transient service failures are retried up to three attempts for safe reads. Non-idempotent writes are only retried for HTTP 429; after ambiguous failures, check the service state before resubmitting.

## Privacy and support

Queries and write content are sent to StudioMeyer. See [PRIVACY.md](PRIVACY.md). Source repository: https://github.com/studiomeyer-io/studiomeyer-dify-plugins. For service documentation, see [StudioMeyer Memory](https://github.com/studiomeyer-io/studiomeyer-memory). Contact: hello@studiomeyer.io.
