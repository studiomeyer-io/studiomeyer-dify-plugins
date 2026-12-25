# StudioMeyer Dify Plugins

[English](README.md) | [Deutsch](README.de.md)

Zwei unabhängig installierbare Dify-Tool-Plugins unter der MIT-Lizenz für die gehosteten MCP-Dienste von StudioMeyer.

| Plugin | Funktion | Verbindung |
| --- | --- | --- |
| [StudioMeyer Memory](plugins/studiomeyer_memory/README.md) | Wissensgraph als Langzeitgedächtnis für Fakten, Beziehungen, Entscheidungen und Erkenntnisse (10 Tools) | `https://memory.studiomeyer.io/mcp-base` |
| [StudioMeyer RAG](plugins/studiomeyer_rag/README.md) | Dokumentenarchiv mit Zitaten, Dokumentensuche und Berichten mit Revisionen (9 Tools) | `https://rag.studiomeyer.io/mcp` |

## Installation

- **Marketplace:** In Dify unter Plugins nach dem gewünschten StudioMeyer-Plugin suchen, sobald es gelistet ist. Installieren und mit dem passenden Dienstschlüssel autorisieren.
- **Paketimport:** Die passende `.difypkg` von der [Release-Seite](https://github.com/studiomeyer-io/studiomeyer-dify-plugins/releases) laden und in Dify unter Plugins über **Install via Local Package** importieren. Die Dify-Instanz muss den lokalen Import entsprechend ihrer Signaturrichtlinie erlauben.

Beide Plugins benötigen eine berechtigte Verbindung und ausgehendes HTTPS zum jeweiligen festen Endpunkt. Memory-Schlüssel gibt es im [Memory-Portal](https://studiomeyer.io/en/portal/memory#memory-key). Für einen Archiv-Dienstschlüssel bitte an hello@studiomeyer.io wenden. Die jeweiligen Plugin-READMEs beschreiben die Parameter und Nutzung.

## Entwicklung

Python 3.12 und die Abhängigkeiten aus den Plugin-Verzeichnissen installieren. Im Quell-Repo die Tests ausführen:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r plugins/studiomeyer_memory/requirements.txt -r plugins/studiomeyer_rag/requirements.txt pytest
python -m pytest -q
```

Pakete werden mit dem [offiziellen Dify-Plugin-Daemon](https://github.com/langgenius/dify-plugin-daemon/releases/tag/0.6.20) gebaut. Die englische README enthält die Befehle. Die Tests verwenden einen lokalen HTTP-Mock-Server und synthetische Zugangsdaten.

## Datenschutz und Lizenz

[Memory-Datenschutz](plugins/studiomeyer_memory/PRIVACY.md) | [RAG-Datenschutz](plugins/studiomeyer_rag/PRIVACY.md) | [MIT-Lizenz](LICENSE)

[StudioMeyer](https://studiomeyer.io) | hello@studiomeyer.io
