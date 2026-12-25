# StudioMeyer RAG plugin privacy policy

The plugin sends the configured archive service key in an HTTPS Authorization header to `rag.studiomeyer.io`. It sends the MCP arguments you provide, including search queries, archive filters, document and revision identifiers, report text, metadata and revision reasons. These may contain personal or confidential data. Credential validation sends the key and an MCP handshake and tool-list request. Archive results, citations and document content are returned to Dify.

StudioMeyer RAG is hosted with Hetzner in Nuremberg, Germany (European Union). The service processes searches and stores report content and revision history when you invoke write tools. The service may retain operational logs and process data via service providers as described in StudioMeyer's privacy policy. Service access and storage are governed by the archive key's permissions and the archive's lifecycle policies.

The plugin itself does not persist credentials outside Dify's credential management, maintain a separate store of user content, or intentionally log credentials or request/response content. It has no analytics or independent third-party API integrations. Dify may store execution inputs, outputs and credentials according to your deployment's configuration and policies. Only submit data you are authorized to process.

StudioMeyer privacy policies: [English](https://studiomeyer.io/privacy) and [German](https://studiomeyer.io/datenschutz). For privacy questions contact hello@studiomeyer.io.
