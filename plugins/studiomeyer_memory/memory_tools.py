"""Dify integration for the ten public Memory core tools."""

import json
from collections.abc import Iterator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

from mcp_client import McpClient, McpError

ENDPOINT = "https://memory.studiomeyer.io/mcp-base"
TOOLS = frozenset({
    "nex_decide", "nex_entity_observe", "nex_entity_open", "nex_entity_relate",
    "nex_entity_replace", "nex_guide", "nex_learn", "nex_search",
    "nex_session_end", "nex_session_start",
})
READ_TOOLS = frozenset({"nex_entity_open", "nex_guide", "nex_search"})


def validate_credentials(credentials: dict) -> None:
    try:
        with McpClient(ENDPOINT, credentials.get("api_key")) as client:
            client.initialize()
            tools = client.list_tools()
            if not any(isinstance(tool, dict) and tool.get("name") in TOOLS for tool in tools):
                raise McpError("The API key has no access to the StudioMeyer Memory tools.")
    except McpError as error:
        raise ToolProviderCredentialValidationError(str(error)) from None


def build_arguments(parameters: dict) -> dict:
    raw = parameters.get("arguments")
    try:
        arguments = json.loads(raw) if raw not in (None, "") else {}
    except (ValueError, TypeError, RecursionError):
        raise McpError("Arguments must be a valid JSON object.") from None
    if not isinstance(arguments, dict):
        raise McpError("Arguments must be a JSON object.")
    for name, value in parameters.items():
        if name != "arguments" and value is not None and value != "":
            arguments[name] = value
    return arguments


def invoke(tool: Tool, name: str, parameters: dict) -> Iterator[ToolInvokeMessage]:
    arguments = build_arguments(parameters)
    with McpClient(ENDPOINT, tool.runtime.credentials.get("api_key")) as client:
        client.initialize()
        result = client.call(name, arguments, retry_safe=name in READ_TOOLS)
    content = result.get("content")
    texts = []
    if isinstance(content, list):
        texts = [item["text"] for item in content
                 if isinstance(item, dict) and item.get("type") == "text"
                 and isinstance(item.get("text"), str)]
    yield tool.create_text_message("\n".join(texts) or json.dumps(result, ensure_ascii=False))
    yield tool.create_json_message(result)
