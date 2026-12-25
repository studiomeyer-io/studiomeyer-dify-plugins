# StudioMeyer Dify Plugins

[English](README.md) | [Deutsch](README.de.md)

Independent MIT-licensed Dify tool plugins for StudioMeyer's hosted MCP services.

| Plugin | Purpose | Connection |
| --- | --- | --- |
| [StudioMeyer Memory](plugins/studiomeyer_memory/README.md) | Long-term knowledge graph, facts, relationships, decisions and learnings (10 tools) | `https://memory.studiomeyer.io/mcp-base` |
| [StudioMeyer RAG](plugins/studiomeyer_rag/README.md) | Document retrieval with citations, archive browsing, report creation and revisions (9 tools) | `https://rag.studiomeyer.io/mcp` |

## Installation

- **Marketplace:** In Dify, open Plugins, search for the relevant StudioMeyer plugin once it is listed, and install it. Add its tool provider and authorize it with the appropriate service key.
- **Local package:** Download the matching `.difypkg` from the [releases page](https://github.com/studiomeyer-io/studiomeyer-dify-plugins/releases), then choose **Install via Local Package** in Dify's Plugins area. Your Dify deployment must allow local package installation and trust the package according to its configured signature policy.

Both plugins require an authorized account or archive key and outbound HTTPS to their respective fixed endpoint. Memory keys are available from the [Memory portal](https://studiomeyer.io/en/portal/memory#memory-key). For archive service keys, contact hello@studiomeyer.io. See each plugin's README for parameters and usage.

## Local development

Use Python 3.12 and the dependencies declared in the plugin directories. From the repository root:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r plugins/studiomeyer_memory/requirements.txt -r plugins/studiomeyer_rag/requirements.txt pytest
python -m pytest -q
```

Tests use an in-process loopback HTTP server and synthetic credentials. Build both self-contained packages with the [official Dify plugin daemon CLI](https://github.com/langgenius/dify-plugin-daemon/releases/tag/0.6.20):

```sh
mkdir -p dist
dify-plugin-linux-amd64 plugin package plugins/studiomeyer_memory -o dist/studiomeyer_memory-0.1.0.difypkg
dify-plugin-linux-amd64 plugin package plugins/studiomeyer_rag -o dist/studiomeyer_rag-0.1.0.difypkg
```

The two MCP transport modules are identical so each package can be installed independently. Integration tests assert that they stay in sync. See the [Marketplace toolkit](https://github.com/langgenius/dify-marketplace-toolkit) for package validation.

## Privacy and license

[Memory privacy policy](plugins/studiomeyer_memory/PRIVACY.md) | [RAG privacy policy](plugins/studiomeyer_rag/PRIVACY.md) | [MIT license](LICENSE)

[StudioMeyer](https://studiomeyer.io) | hello@studiomeyer.io
