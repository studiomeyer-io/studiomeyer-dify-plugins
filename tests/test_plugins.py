import importlib
import json
import logging
import subprocess
import sys
import threading
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml
from dify_plugin import Tool, ToolProvider
from dify_plugin.core.utils.class_loader import load_single_subclass_from_source
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

ROOT = Path(__file__).resolve().parents[1]
MEMORY = {
    'nex_decide': {'arguments': '{"decision":"Example decision"}'},
    'nex_entity_observe': {'arguments': '{"name":"Example","observations":["Example fact"]}'},
    'nex_entity_open': {'name': 'Example'},
    'nex_entity_relate': {'arguments': '{"from":"Example","to":"Example B"}'},
    'nex_entity_replace': {'arguments': '{"old":"Example A","new":"Example B"}'},
    'nex_guide': {'topic': 'writing'},
    'nex_learn': {'arguments': '{"category":"insight","content":"Example lesson"}'},
    'nex_search': {'query': 'example', 'secondQuery': 'example 2'},
    'nex_session_end': {'arguments': '{"conversationId":"example"}'},
    'nex_session_start': {'focus': 'example', 'project': 'example'},
}
DOC_ID = '12345678-1234-4234-8234-123456789abc'
REV_ID = '87654321-4321-4321-8321-cba987654321'
RAG = {
    'search': {'query': 'example', 'limit': 3, 'mode': 'lexical', 'includeArchived': False},
    'fetch': {'documentId': DOC_ID, 'start': 0, 'maxChars': 123},
    'list_documents': {'collection': 'example', 'limit': 15, 'sourceStatus': 'active'},
    'save_report': {'title': 'Example report', 'content': 'Example report text'},
    'revise_report': {'documentId': DOC_ID, 'expectedRevision': REV_ID, 'expectedStateVersion': 1, 'content': '', 'reason': 'Example reason'},
    'status': {'documentId': DOC_ID},
    'outline': {'documentId': DOC_ID, 'revisionId': REV_ID},
    'grep': {'literal': 'example', 'limit': 2},
    'rag_guide': {'topic': 'citations', 'language': 'en'},
}


class MockMcp:
    def __init__(self):
        self.key = 'test-' + uuid.uuid4().hex
        self.requests = []
        self.failures = defaultdict(deque)
        self.sse = False
        self.session = True
        self.tool_names = list(MEMORY) + list(RAG)
        self.result = {'content': [{'type': 'text', 'text': 'Example result'}], 'structuredContent': {'data': {'example': True}}}
        self.protocol_version = '2025-03-26'
        self.rpc_error = False
        self.unmatched = False
        self.bad_json = False
        self.redirects = 0

    def handler(self):
        mock = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                method = payload['method']
                mock.requests.append((payload, dict(self.headers)))
                if mock.failures[method]:
                    status, headers = mock.failures[method].popleft()
                    self.respond(status, mock.key.encode(), headers)
                    return
                if self.headers.get('Authorization') != 'Bearer ' + mock.key:
                    self.respond(401, b'Unauthorized')
                    return
                if method != 'initialize' and mock.session and self.headers.get('Mcp-Session-Id') != 'test-session':
                    self.respond(400, b'Missing session')
                    return
                if method == 'notifications/initialized':
                    self.respond(202, b'')
                    return
                headers = {}
                if method == 'initialize':
                    result = {'protocolVersion': mock.protocol_version, 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'mock', 'version': '1'}}
                    if mock.session:
                        headers['Mcp-Session-Id'] = 'test-session'
                elif method == 'tools/list':
                    result = {'tools': [{'name': name} for name in mock.tool_names]}
                elif method == 'tools/call':
                    result = mock.result
                else:
                    self.respond(400, b'Unexpected method')
                    return
                message = {'jsonrpc': '2.0', 'id': payload['id'], 'result': result}
                if method == 'tools/call':
                    if mock.rpc_error:
                        message = {'jsonrpc': '2.0', 'id': payload['id'], 'error': {'code': -32602, 'message': mock.key}}
                    if mock.unmatched:
                        message['id'] += 100
                    if mock.bad_json:
                        self.respond(200, b'{broken', {'Content-Type': 'application/json'})
                        return
                if mock.sse:
                    # Comments, notifications, unrelated IDs, CRLF and multi-line data.
                    serialized = json.dumps(message)
                    first, rest = serialized.split(', ', 1)
                    body = (': heartbeat\r\n\r\nevent: message\r\ndata: {"jsonrpc":"2.0","method":"notifications/progress"}\r\n\r\n'
                            'data: {"jsonrpc":"2.0","id":99999,"result":{}}\r\n\r\n'
                            f'event: message\r\ndata: {first},\r\ndata: {rest}\r\n\r\n').encode()
                    headers['Content-Type'] = 'text/event-stream; charset=utf-8'
                else:
                    body = json.dumps(message).encode()
                    headers['Content-Type'] = 'application/json'
                self.respond(200, body, headers)

            def respond(self, status, body, headers=None):
                self.send_response(status)
                for name, value in (headers or {}).items():
                    self.send_header(name, value)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        return Handler


@pytest.fixture
def mock_server():
    mock = MockMcp()
    server = ThreadingHTTPServer(('127.0.0.1', 0), mock.handler())
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
    thread.start()
    mock.endpoint = f'http://127.0.0.1:{server.server_port}/mcp'
    try:
        yield mock
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.fixture
def plugin(request, monkeypatch, mock_server):
    kind = request.param
    directory = ROOT / 'plugins' / f'studiomeyer_{kind}'
    monkeypatch.syspath_prepend(str(directory))
    monkeypatch.delitem(sys.modules, 'mcp_client', raising=False)
    monkeypatch.delitem(sys.modules, f'{kind}_tools', raising=False)
    transport = importlib.import_module('mcp_client')
    integration = importlib.import_module(f'{kind}_tools')
    monkeypatch.setattr(integration, 'ENDPOINT', mock_server.endpoint)
    sleeps = []
    monkeypatch.setattr(transport.time, 'sleep', sleeps.append)
    return kind, directory, integration, transport, sleeps


def loaded_tool(plugin, name, key):
    _, directory, _, _, _ = plugin
    cls = load_single_subclass_from_source(module_name=f'test_{directory.name}_{name}', script_path=str(directory / 'tools' / f'{name}.py'), parent_type=Tool)
    return cls.from_credentials({'api_key': key})


def loaded_provider(plugin):
    _, directory, _, _, _ = plugin
    cls = load_single_subclass_from_source(module_name=f'test_{directory.name}_provider', script_path=str(directory / 'provider' / f'{directory.name}.py'), parent_type=ToolProvider)
    return cls()


def tool_requests(mock):
    return [body for body, _ in mock.requests if body['method'] == 'tools/call']


@pytest.mark.parametrize('plugin,name,params', [('memory', name, parameters) for name, parameters in MEMORY.items()] + [('rag', name, parameters) for name, parameters in RAG.items()], indirect=['plugin'])
def test_every_tool_through_sdk(plugin, mock_server, name, params):
    tool = loaded_tool(plugin, name, mock_server.key)
    messages = [message.model_dump(mode='json') for message in tool.invoke(params.copy())]
    assert [message['type'] for message in messages] == ['text', 'json']
    assert messages[0]['message']['text'] == 'Example result'
    assert messages[1]['message']['json_object'] == mock_server.result
    bodies = [body for body, _ in mock_server.requests]
    assert [body['method'] for body in bodies] == ['initialize', 'notifications/initialized', 'tools/call']
    assert 'id' not in bodies[1]
    assert bodies[2]['params']['name'] == name
    expected = json.loads(params.get('arguments', '{}'))
    expected.update({key: value for key, value in params.items() if key != 'arguments'})
    actual = bodies[2]['params']['arguments']
    if name in ('save_report', 'revise_report'):
        assert uuid.UUID(actual['idempotencyKey'])
        expected['idempotencyKey'] = actual['idempotencyKey']
    assert actual == expected
    headers = mock_server.requests[-1][1]
    assert headers['Accept'] == 'application/json, text/event-stream'
    assert headers['Authorization'] == 'Bearer ' + mock_server.key
    assert headers['Mcp-Session-Id'] == 'test-session'
    assert headers['MCP-Protocol-Version'] == '2025-03-26'
    assert headers['User-Agent'] == 'StudioMeyer-Dify-Plugin/0.1.0'


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
@pytest.mark.parametrize('sse', [False, True])
def test_provider_validation(plugin, mock_server, sse):
    mock_server.sse = sse
    provider = loaded_provider(plugin)
    assert provider.validate_credentials({'api_key': mock_server.key}) is None
    assert [body['method'] for body, _ in mock_server.requests] == ['initialize', 'notifications/initialized', 'tools/list']


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
@pytest.mark.parametrize('status', [401, 403, 429, 500, 503])
def test_provider_http_failures(plugin, mock_server, status):
    mock_server.failures['initialize'].extend([(status, {'Retry-After': '0'})] * 3)
    with pytest.raises(ToolProviderCredentialValidationError, match=f'HTTP {status}') as error:
        loaded_provider(plugin).validate_credentials({'api_key': mock_server.key})
    assert mock_server.key not in str(error.value)
    assert len(mock_server.requests) == (1 if status in (401, 403) else 3)


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
def test_provider_missing_and_wrong_scope(plugin, mock_server):
    provider = loaded_provider(plugin)
    with pytest.raises(ToolProviderCredentialValidationError, match='API key is required'):
        provider.validate_credentials({})
    mock_server.tool_names = ['unrelated']
    with pytest.raises(ToolProviderCredentialValidationError, match='no access'):
        provider.validate_credentials({'api_key': mock_server.key})


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
def test_sse_tool_call_without_session(plugin, mock_server):
    mock_server.sse = True
    mock_server.session = False
    name = 'nex_search' if plugin[0] == 'memory' else 'search'
    tool = loaded_tool(plugin, name, mock_server.key)
    assert len(list(tool.invoke({'query': 'example'}))) == 2
    assert 'Mcp-Session-Id' not in mock_server.requests[-1][1]


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
@pytest.mark.parametrize('status', [401, 403, 429, 500, 503])
def test_tool_http_failures(plugin, mock_server, status):
    mock_server.failures['tools/call'].extend([(status, {'Retry-After': '0'})] * 3)
    name = 'nex_search' if plugin[0] == 'memory' else 'search'
    with pytest.raises(plugin[3].McpError, match=f'HTTP {status}') as error:
        list(loaded_tool(plugin, name, mock_server.key).invoke({'query': 'example'}))
    assert mock_server.key not in str(error.value)
    assert len(tool_requests(mock_server)) == (1 if status in (401, 403) else 3)


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
def test_retries_observe_retry_after(plugin, mock_server):
    mock_server.failures['tools/call'].extend([(429, {'Retry-After': '2'}), (503, {})])
    name = 'nex_search' if plugin[0] == 'memory' else 'search'
    assert len(list(loaded_tool(plugin, name, mock_server.key).invoke({'query': 'example'}))) == 2
    assert plugin[4] == [2, 2]
    assert len(tool_requests(mock_server)) == 3
    mock_server.failures['tools/call'].append((429, {'Retry-After': '600'}))
    with pytest.raises(plugin[3].McpError, match='Retry-After exceeds'):
        list(loaded_tool(plugin, name, mock_server.key).invoke({'query': 'example'}))


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
def test_retry_after_date_and_invalid(plugin):
    retry_delay = plugin[3].retry_delay
    stamp = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=5), usegmt=True)
    assert 3 < retry_delay(stamp, 0) <= 5
    assert retry_delay('not-a-date', 1) == 2
    assert retry_delay('0', 0) == 0


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
@pytest.mark.parametrize('mode', ['rpc_error', 'unmatched', 'bad_json', 'is_error', 'echo', 'redirect'])
def test_transport_and_secret_safety(plugin, mock_server, caplog, mode):
    caplog.set_level(logging.DEBUG)
    name = 'nex_search' if plugin[0] == 'memory' else 'search'
    tool = loaded_tool(plugin, name, mock_server.key)
    if mode == 'is_error':
        mock_server.result = {'isError': True, 'content': [{'type': 'text', 'text': mock_server.key}]}
    elif mode == 'echo':
        mock_server.result = {'content': [{'type': 'text', 'text': mock_server.key}], 'structuredContent': {mock_server.key: [mock_server.key]}}
    elif mode == 'redirect':
        mock_server.failures['tools/call'].append((307, {'Location': mock_server.endpoint + '/redirect'}))
    else:
        setattr(mock_server, mode, True)
    if mode == 'echo':
        messages = [message.model_dump(mode='json') for message in tool.invoke({'query': 'example'})]
        assert '[redacted]' in json.dumps(messages)
        assert mock_server.key not in json.dumps(messages)
    else:
        with pytest.raises(plugin[3].McpError) as error:
            list(tool.invoke({'query': 'example'}))
        assert mock_server.key not in str(error.value)
    assert len(tool_requests(mock_server)) == 1
    assert mock_server.key not in caplog.text


@pytest.mark.parametrize('plugin', ['memory'], indirect=True)
def test_memory_no_automatic_uncertain_write_retry(plugin, mock_server):
    mock_server.failures['tools/call'].append((503, {}))
    with pytest.raises(plugin[3].McpError, match='write may have succeeded'):
        list(loaded_tool(plugin, 'nex_learn', mock_server.key).invoke(MEMORY['nex_learn']))
    assert len(tool_requests(mock_server)) == 1


@pytest.mark.parametrize('plugin', ['rag'], indirect=True)
@pytest.mark.parametrize('name', ['save_report', 'revise_report'])
def test_rag_write_reuses_idempotency_key(plugin, mock_server, name):
    mock_server.failures['tools/call'].append((503, {}))
    list(loaded_tool(plugin, name, mock_server.key).invoke(RAG[name].copy()))
    attempts = tool_requests(mock_server)
    assert len(attempts) == 2
    assert attempts[0] == attempts[1]
    assert uuid.UUID(attempts[0]['params']['arguments']['idempotencyKey'])


@pytest.mark.parametrize('plugin', ['memory', 'rag'], indirect=True)
@pytest.mark.parametrize('value', ['[]', '{bad', 'null', 'true'])
def test_argument_json_validation(plugin, value):
    integration = plugin[2]
    with pytest.raises(plugin[3].McpError, match='JSON object'):
        if plugin[0] == 'memory':
            integration.build_arguments({'arguments': value})
        else:
            integration.build_arguments('search', {'arguments': value})


@pytest.mark.parametrize('plugin', ['memory'], indirect=True)
def test_memory_preserves_generic_fields(plugin):
    args = plugin[2].build_arguments({'arguments': '{"query":"old","limit":0,"flag":false,"nested":{"x":[1]}}', 'query': 'new'})
    assert args == {'query': 'new', 'limit': 0, 'flag': False, 'nested': {'x': [1]}}


@pytest.mark.parametrize('plugin', ['rag'], indirect=True)
@pytest.mark.parametrize('name,params', [
    ('search', {}), ('search', {'query': 'x', 'limit': 21}), ('search', {'query': 'x', 'includeArchived': 'false'}),
    ('search', {'query': 'x', 'mode': 'invalid'}), ('search', {'query': 'x', 'arguments': '{"unexpected":1}'}),
    ('fetch', {}), ('fetch', {'documentId': 'invalid'}), ('fetch', {'passageId': 'abc', 'maxChars': 64001}),
    ('list_documents', {'limit': 101}), ('save_report', {'title': 'x'}), ('save_report', {'title': 'x', 'content': 'x', 'idempotencyKey': 'short'}),
    ('revise_report', {'documentId': DOC_ID, 'expectedRevision': REV_ID, 'expectedStateVersion': 0, 'content': 'x', 'reason': 'x'}),
    ('outline', {}), ('grep', {}), ('rag_guide', {'topic': 'invalid'}),
])
def test_rag_schema_validation(plugin, name, params):
    with pytest.raises(plugin[3].McpError):
        plugin[2].build_arguments(name, params)


@pytest.mark.parametrize('plugin', ['rag'], indirect=True)
def test_rag_arguments_nested_and_overrides(plugin):
    args = plugin[2].build_arguments('save_report', {'arguments': json.dumps({'title': 'old', 'metadata': {'example': [1]}, 'idempotencyKey': 'example-operation-1'}), 'title': 'new', 'content': ''})
    assert args == {'title': 'new', 'content': '', 'metadata': {'example': [1]}, 'idempotencyKey': 'example-operation-1'}


@pytest.mark.parametrize('kind,tools', [('memory', MEMORY), ('rag', RAG)])
def test_sdk_registration_and_files(kind, tools):
    directory = ROOT / 'plugins' / f'studiomeyer_{kind}'
    result = subprocess.run([sys.executable, '-c', 'import main; print("SDK registration OK")'], cwd=directory, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert 'SDK registration OK' in result.stdout
    manifest = yaml.safe_load((directory / 'manifest.yaml').read_text())
    assert manifest['author'] == 'studiomeyer'
    provider = yaml.safe_load((directory / manifest['plugins']['tools'][0]).read_text())
    assert {Path(path).stem for path in provider['tools']} == set(tools)
    for path in provider['tools']:
        config = yaml.safe_load((directory / path).read_text())
        assert config['identity']['name'] == Path(path).stem
        assert (directory / config['extra']['python']['source']).is_file()


def test_transport_copies_identical():
    assert (ROOT / 'plugins/studiomeyer_memory/mcp_client.py').read_bytes() == (ROOT / 'plugins/studiomeyer_rag/mcp_client.py').read_bytes()
