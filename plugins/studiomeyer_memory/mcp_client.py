"""Streamable HTTP transport. Kept identical in both independently installable plugins."""

import json
import logging
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Iterator

import httpx

PROTOCOL_VERSION = "2025-03-26"
MAX_ATTEMPTS = 3
MAX_RETRY_AFTER = 15
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


class McpError(Exception):
    """An error safe to display in Dify."""


def retry_delay(header: str | None, attempt: int) -> float:
    fallback = 2 ** attempt
    if not header:
        return fallback
    try:
        delay = int(header) if header.isdecimal() else (
            parsedate_to_datetime(header) - datetime.now(timezone.utc)
        ).total_seconds()
    except (ValueError, TypeError, OverflowError):
        return fallback
    if delay > MAX_RETRY_AFTER:
        raise McpError("Server Retry-After exceeds 15 seconds. Please retry later.")
    return max(0, delay)


def http_error(status: int, uncertain: bool = False) -> McpError:
    descriptions = {
        401: "Invalid or missing API key. Check your Dify credentials.",
        403: "Access denied. Check the API key permissions.",
        429: "Rate limit reached. Please retry later.",
    }
    if status >= 500:
        message = "StudioMeyer service is temporarily unavailable."
        if uncertain:
            message += " The write may have succeeded. Check its state before retrying."
    else:
        message = descriptions.get(status, "Unexpected response from StudioMeyer.")
    return McpError(f"HTTP {status}: {message}")


def parse_json(data: str | bytes) -> object:
    try:
        return json.loads(data)
    except (ValueError, UnicodeError, RecursionError):
        raise McpError("Invalid MCP JSON response.") from None


def matching_message(payload: object, request_id: int) -> dict | None:
    messages = payload if isinstance(payload, list) else [payload]
    for message in messages:
        if (isinstance(message, dict) and message.get("jsonrpc") == "2.0"
                and type(message.get("id")) is int and message["id"] == request_id):
            return message
    return None


def sse_messages(lines: Iterator[str]) -> Iterator[object]:
    data = []
    size = 0
    for line in lines:
        size += len(line.encode("utf-8")) + 1
        if size > MAX_RESPONSE_BYTES:
            raise McpError("MCP response exceeded the size limit.")
        if not line:
            if data:
                yield parse_json("\n".join(data))
                data.clear()
        elif line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
    if data:
        yield parse_json("\n".join(data))


def read_message(response: httpx.Response, request_id: int) -> dict:
    media_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type == "text/event-stream":
        for payload in sse_messages(response.iter_lines()):
            message = matching_message(payload, request_id)
            if message is not None:
                return message
    elif media_type == "application/json":
        data = bytearray()
        for chunk in response.iter_bytes():
            if len(data) + len(chunk) > MAX_RESPONSE_BYTES:
                raise McpError("MCP response exceeded the size limit.")
            data.extend(chunk)
        message = matching_message(parse_json(data), request_id)
        if message is not None:
            return message
    else:
        raise McpError("Unexpected MCP response content type.")
    raise McpError("MCP response did not contain the matching JSON-RPC ID.")


def redact(value: object, key: str) -> object:
    """Prevent a remote response from echoing the configured credential."""
    if isinstance(value, str):
        return value.replace(key, "[redacted]")
    if isinstance(value, list):
        return [redact(item, key) for item in value]
    if isinstance(value, dict):
        return {redact(name, key): redact(item, key) for name, item in value.items()}
    return value


class McpClient:
    def __init__(self, endpoint: str, api_key: str):
        if not isinstance(api_key, str) or not api_key.strip():
            raise McpError("An API key is required.")
        if any(character.isspace() or not character.isascii() for character in api_key):
            raise McpError("The API key contains invalid characters.")
        self.endpoint = endpoint
        self.api_key = api_key
        self.session_id: str | None = None
        self.protocol_version: str | None = None
        self.next_id = 1
        # Never allow HTTP wire debugging to expose the Authorization header.
        for logger in ("httpx", "httpcore"):
            logging.getLogger(logger).setLevel(logging.WARNING)
        self.http = httpx.Client(
            timeout=httpx.Timeout(20.0, connect=5.0),
            follow_redirects=False,
            trust_env=False,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json, text/event-stream",
                "User-Agent": "StudioMeyer-Dify-Plugin/0.1.0",
            },
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.http.close()

    def initialize(self) -> None:
        result = self._rpc("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "StudioMeyer Dify Plugin", "version": "0.1.0"},
        })
        version = result.get("protocolVersion")
        if version != PROTOCOL_VERSION:
            raise McpError("StudioMeyer returned an unsupported MCP protocol version.")
        self.protocol_version = version
        self._rpc("notifications/initialized", notification=True)

    def list_tools(self) -> list:
        result = self._rpc("tools/list")
        tools = result.get("tools")
        if not isinstance(tools, list):
            raise McpError("Invalid MCP tool list.")
        return tools

    def call(self, name: str, arguments: dict, *, retry_safe: bool) -> dict:
        result = self._rpc("tools/call", {"name": name, "arguments": arguments}, retry_safe=retry_safe)
        if result.get("isError") is True:
            raise McpError("StudioMeyer rejected this tool call. Check the arguments and key scope.")
        return redact(result, self.api_key)

    def _rpc(self, method: str, params: dict | None = None, *,
             notification: bool = False, retry_safe: bool = True) -> dict:
        payload = {"jsonrpc": "2.0", "method": method}
        request_id = self.next_id
        self.next_id += 1
        if not notification:
            payload["id"] = request_id
        if params is not None:
            payload["params"] = params
        headers = {}
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version
        for attempt in range(MAX_ATTEMPTS):
            delay = None
            try:
                with self.http.stream("POST", self.endpoint, json=payload, headers=headers,
                                      timeout=httpx.Timeout(20.0, connect=5.0)) as response:
                    status = response.status_code
                    if not response.is_success:
                        if (status == 429 or (status >= 500 and retry_safe)) and attempt < MAX_ATTEMPTS - 1:
                            delay = retry_delay(response.headers.get("Retry-After"), attempt)
                        else:
                            raise http_error(status, uncertain=not retry_safe)
                    elif notification:
                        return {}
                    else:
                        if method == "initialize":
                            self.session_id = response.headers.get("Mcp-Session-Id")
                        message = read_message(response, request_id)
                        if "error" in message:
                            error = message["error"]
                            code = error.get("code") if isinstance(error, dict) else None
                            safe_code = str(code) if type(code) is int else "unknown"
                            raise McpError(f"MCP JSON-RPC error {safe_code}. Check the tool arguments and key scope.")
                        result = message.get("result")
                        if not isinstance(result, dict):
                            raise McpError("Invalid MCP result.")
                        return result
            except (httpx.HTTPError, ValueError, UnicodeError):
                # A failed connection may have already submitted a write.
                if attempt >= MAX_ATTEMPTS - 1 or not retry_safe:
                    message = "Network error or timeout contacting StudioMeyer."
                    if not retry_safe:
                        message += " The write may have succeeded. Check its state before retrying."
                    raise McpError(message) from None
                delay = retry_delay(None, attempt)
            if delay is not None:
                time.sleep(delay)
        raise McpError("MCP request exhausted its retries.")
