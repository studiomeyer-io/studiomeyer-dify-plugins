"""Dify integration for the document archive tools and their live input schemas."""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from dify_plugin.errors.tool import ToolProviderCredentialValidationError
from jsonschema import Draft7Validator

from mcp_client import McpClient, McpError

ENDPOINT = "https://rag.studiomeyer.io/mcp"
SCHEMAS = json.loads(Path(__file__).with_name("input_schemas.json").read_text(encoding="utf-8"))
WRITE_TOOLS = frozenset({"save_report", "revise_report"})


def validate_credentials(credentials: dict) -> None:
    try:
        with McpClient(ENDPOINT, credentials.get("api_key")) as client:
            client.initialize()
            tools = client.list_tools()
            if not any(isinstance(tool, dict) and tool.get("name") in SCHEMAS for tool in tools):
                raise McpError("The archive service key has no access to the StudioMeyer RAG tools.")
    except McpError as error:
        raise ToolProviderCredentialValidationError(str(error)) from None


def build_arguments(name: str, parameters: dict) -> dict:
    schema = SCHEMAS[name]
    properties = schema["properties"]
    raw = parameters.get("arguments")
    try:
        arguments = json.loads(raw) if raw not in (None, "") else {}
    except (ValueError, TypeError, RecursionError):
        raise McpError("Arguments must be a valid JSON object.") from None
    if not isinstance(arguments, dict):
        raise McpError("Arguments must be a JSON object.")
    for field in arguments:
        if field not in properties:
            raise McpError("Arguments contain an unsupported field. Check the tool parameters.")
    for field, value in parameters.items():
        if field == "arguments" or value is None:
            continue
        if field not in properties:
            raise McpError("Unsupported tool parameter.")
        if value == "" and field != "content":
            continue
        arguments[field] = value
    if name in WRITE_TOOLS and arguments.get("idempotencyKey") in (None, ""):
        arguments["idempotencyKey"] = str(uuid.uuid4())
    if name == "fetch" and not (arguments.get("documentId") or arguments.get("passageId")):
        raise McpError("Fetch requires a documentId or passageId.")
    error = next(Draft7Validator(schema).iter_errors(arguments), None)
    if error is not None:
        field = error.path[0] if error.path and error.path[0] in properties else None
        if error.validator == "required":
            missing = [key for key in schema.get("required", []) if key not in arguments]
            if missing:
                raise McpError("Required arguments missing: " + ", ".join(missing) + ".")
        if field:
            raise McpError(f"Invalid argument {field}. Check its documented type and limits.")
        raise McpError("Invalid arguments. Check the documented tool parameters.")
    return arguments


def invoke(tool: Tool, name: str, parameters: dict) -> Iterator[ToolInvokeMessage]:
    arguments = build_arguments(name, parameters)
    with McpClient(ENDPOINT, tool.runtime.credentials.get("api_key")) as client:
        client.initialize()
        # Every write has an idempotency key before the first network attempt.
        result = client.call(name, arguments, retry_safe=True)
    content = result.get("content")
    texts = []
    if isinstance(content, list):
        texts = [item["text"] for item in content
                 if isinstance(item, dict) and item.get("type") == "text"
                 and isinstance(item.get("text"), str)]
    yield tool.create_text_message("\n".join(texts) or json.dumps(result, ensure_ascii=False))
    yield tool.create_json_message(result)
