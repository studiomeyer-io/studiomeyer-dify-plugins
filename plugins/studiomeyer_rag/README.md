# StudioMeyer RAG

Connect Dify agents and workflows to a document archive for evidence retrieval, citations, revision-aware report creation and document exploration.

## Setup and connection

The configured minimum Dify version is 1.21.1, the current stable release at packaging. Earlier versions have not been evaluated.

1. Install **StudioMeyer RAG** from the Dify Marketplace when listed, or import its `.difypkg` from the [GitHub release](https://github.com/studiomeyer-io/studiomeyer-dify-plugins/releases).
2. Obtain an archive service key (prefix `rags_`) for the StudioMeyer RAG archive you are authorized to access. Contact hello@studiomeyer.io if you need access. Ensure the key has the necessary read and/or write scopes.
3. In Dify's Tools settings, select StudioMeyer RAG and enter the key in the **Archive service key** secret field. Validation initializes the MCP connection and lists available tools.
4. Allow outbound HTTPS to `rag.studiomeyer.io`. The fixed endpoint is `https://rag.studiomeyer.io/mcp`. Requests use Streamable HTTP and Bearer authentication.

## Usage

Add any of these tools to your Dify agent or workflow:

| Tool | Usage |
| --- | --- |
| `search` | Search by query, optionally filter by collection, project, language or retrieval mode. |
| `fetch` | Retrieve a search passage or document by ID, optionally at a particular revision. |
| `list_documents` | Browse documents and use the returned pagination cursor. |
| `outline` | Retrieve a document's outline. |
| `grep` | Find literal text. |
| `save_report` | Save a title and report content. |
| `revise_report` | Supply document ID, current revision ID, current state version, replacement content and reason. |
| `status` | Check a document, job or operation status. |
| `rag_guide` | Learn about the archive tools, citations and writing workflow. |

For example, set `search` Query to `onboarding`, Limit to `5`, and Mode to `hybrid`. Use the returned passage or document identifiers in `fetch`. The output contains both text and the complete MCP result as JSON, including any citations and structured data returned by the service.

The named fields come from the RAG MCP input schemas. The optional JSON **Arguments** field supports additional documented fields, including nested `metadata`, `derivedFrom` or `trackUsage` where allowed. Explicit fields override corresponding JSON keys. `save_report` and `revise_report` generate a random UUID idempotency key when omitted. Retries within one invocation reuse it. Supply the same explicit key across workflow re-runs if they represent the same operation. HTTP 429 and 5xx are retried up to three attempts; a long Retry-After is reported to the caller.

File uploads require an additional upload and completion flow. The initial version supports text reports and retrieval. Upload, archive lifecycle, related-document discovery and Memory linking tools are outside this version's supported operations.

## Privacy and support

Searches and report text are transferred to StudioMeyer. See [PRIVACY.md](PRIVACY.md). Source repository: https://github.com/studiomeyer-io/studiomeyer-dify-plugins. Contact: hello@studiomeyer.io.
