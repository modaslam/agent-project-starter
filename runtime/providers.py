"""Provider wire protocols; HTTP is injectable for offline contract tests."""
from dataclasses import dataclass, field
import json
import urllib.error
import urllib.request


class ProviderError(RuntimeError):
    pass


@dataclass
class Call:
    id: str
    name: str
    arguments: object


@dataclass
class Turn:
    text: str = ''
    calls: list[Call] = field(default_factory=list)
    complete: bool = True
    usage: dict = field(default_factory=dict)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(url, headers, body, timeout):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', **headers}, method='POST')
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise ProviderError('Provider response exceeded 2 MB')
            result = json.loads(data)
            if not isinstance(result, dict):
                raise ProviderError('Invalid provider response')
            return result
    except urllib.error.HTTPError as exc:
        raise ProviderError(f'Provider HTTP {exc.code}; no automatic retry performed') from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise ProviderError('Provider transport or JSON decoding failed') from None


class OpenAIProvider:
    def __init__(self, key, model, instructions, prompt, tools, transport=post, max_output_tokens=2048):
        self.key, self.model, self.instructions = key, model, instructions
        self.history = [{'role': 'user', 'content': prompt}]
        self.tools = [{'type': 'function', 'name': t['name'], 'description': t['description'], 'parameters': t['schema'], 'strict': True} for t in tools]
        self.transport = transport
        self.max_output_tokens = max_output_tokens

    def next(self, results, timeout):
        self.history.extend({'type': 'function_call_output', 'call_id': ident, 'output': json.dumps(output)} for ident, output in results)
        response = self.transport('https://api.openai.com/v1/responses', {'Authorization': f'Bearer {self.key}'}, {'model': self.model, 'instructions': self.instructions, 'input': self.history, 'tools': self.tools, 'store': False, 'include': ['reasoning.encrypted_content'], 'max_output_tokens': self.max_output_tokens}, timeout)
        output = response.get('output', [])
        if not isinstance(output, list):
            raise ProviderError('Invalid OpenAI output')
        self.history.extend(output)  # Preserve reasoning and other output items.
        calls, texts = [], []
        for item in output:
            if item.get('type') == 'function_call':
                try:
                    arguments = json.loads(item.get('arguments', ''))
                except (ValueError, TypeError):
                    arguments = None
                calls.append(Call(item.get('call_id'), item.get('name'), arguments))
            if item.get('type') == 'message':
                texts.extend(block['text'] for block in item.get('content', []) if block.get('type') == 'output_text')
        return Turn('\n'.join(texts), calls, response.get('status') == 'completed', response.get('usage', {}))


class ClaudeProvider:
    def __init__(self, key, model, instructions, prompt, tools, transport=post, max_output_tokens=2048):
        self.key, self.model, self.instructions = key, model, instructions
        self.history = [{'role': 'user', 'content': prompt}]
        self.tools = [{'name': t['name'], 'description': t['description'], 'input_schema': t['schema']} for t in tools]
        self.transport = transport
        self.max_output_tokens = max_output_tokens

    def next(self, results, timeout):
        if results:
            self.history.append({'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': ident, 'content': json.dumps(output), 'is_error': not output['ok']} for ident, output in results]})
        response = self.transport('https://api.anthropic.com/v1/messages', {'x-api-key': self.key, 'anthropic-version': '2023-06-01'}, {'model': self.model, 'system': self.instructions, 'messages': self.history, 'tools': self.tools, 'max_tokens': self.max_output_tokens}, timeout)
        content = response.get('content', [])
        if not isinstance(content, list):
            raise ProviderError('Invalid Claude content')
        self.history.append({'role': 'assistant', 'content': content})
        calls = [Call(b.get('id'), b.get('name'), b.get('input')) for b in content if b.get('type') == 'tool_use']
        text = '\n'.join(b['text'] for b in content if b.get('type') == 'text')
        return Turn(text, calls, response.get('stop_reason') in ('end_turn', 'tool_use'), response.get('usage', {}))


class DemoProvider:
    """Deterministic protocol demo; does not simulate model intelligence."""
    def __init__(self, service):
        self.service = service
        self.history = []

    def next(self, results, timeout):
        if not results:
            return Turn(calls=[Call(f'demo-{len(self.history)+1}', 'get_service_status', {'service_name': self.service})])
        return Turn(text='Offline scripted demo: ' + json.dumps(results[0][1]))
