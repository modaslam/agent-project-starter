"""Bounded orchestration and an explicitly read-only local tool registry."""
import json
import math
from pathlib import Path
import time

from .providers import ProviderError

ROOT = Path(__file__).resolve().parents[1]
TOOLS = [{'name': 'get_service_status', 'description': 'Read synthetic offline diagnostic evidence for a named service; never returns live status.', 'schema': {'type': 'object', 'properties': {'service_name': {'type': 'string'}}, 'required': ['service_name'], 'additionalProperties': False}}]


def dispatch(name, arguments):
    if name != 'get_service_status':
        return {'ok': False, 'error': 'TOOL_NOT_ALLOWED'}
    if not isinstance(arguments, dict) or set(arguments) != {'service_name'} or not isinstance(arguments['service_name'], str) or not arguments['service_name'].strip():
        return {'ok': False, 'error': 'INVALID_ARGUMENTS'}
    fixture = json.loads((ROOT/'knowledge/examples/diagnostics.json').read_text(encoding='utf-8'))
    if fixture.get('synthetic') is not True:
        raise ValueError('Tool fixture must remain explicitly synthetic')
    service = fixture['services'].get(arguments['service_name'])
    if service is None:
        return {'ok': False, 'error': 'SERVICE_NOT_FOUND'}
    return {'ok': True, 'synthetic': True, 'service': arguments['service_name'], 'data': service}


def instructions(skill=None):
    # Developer-facing AGENTS.md is deliberately not used as an application prompt.
    text = (ROOT/'runtime/agent.md').read_text(encoding='utf-8')
    if skill:
        if not isinstance(skill, str) or not skill or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in skill):
            raise ValueError('Invalid skill name')
        path = ROOT/'.agents/skills'/skill/'SKILL.md'
        if not path.resolve().is_relative_to((ROOT/'.agents/skills').resolve()):
            raise ValueError('Skill must be inside canonical skills')
        text += '\n\nExplicitly selected trusted project procedure:\n' + path.read_text(encoding='utf-8')
    return text


def run(provider, max_rounds=3, max_calls=8, deadline_seconds=90, execute=dispatch):
    if type(max_rounds) is not int or max_rounds < 0 or type(max_calls) is not int or max_calls < 0 or not math.isfinite(deadline_seconds) or deadline_seconds <= 0:
        raise ValueError('Invalid runtime limits')
    deadline = time.monotonic() + deadline_seconds
    rounds, calls, seen, results, usage = 0, 0, set(), [], []
    def finish(status, text=''):
        return {'status': status, 'text': text, 'tool_rounds': rounds, 'tool_calls': calls, 'usage': usage}
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return finish('DEADLINE_EXCEEDED')
        try:
            turn = provider.next(results, min(30, remaining))
        except (ProviderError, KeyError, TypeError, AttributeError):
            return finish('PROVIDER_ERROR')
        if time.monotonic() >= deadline:
            return finish('DEADLINE_EXCEEDED')
        usage.append(turn.usage)
        if not turn.complete:
            return finish('INCOMPLETE', turn.text)
        if not turn.calls:
            return finish('COMPLETED' if turn.text.strip() else 'INCOMPLETE', turn.text)
        if rounds >= max_rounds or calls + len(turn.calls) > max_calls:
            return finish('BUDGET_EXHAUSTED')
        identifiers = [call.id for call in turn.calls]
        if any(not isinstance(i, str) or not i for i in identifiers) or len(set(identifiers)) != len(identifiers) or seen.intersection(identifiers):
            return finish('INVALID_TOOL_CALL')
        seen.update(identifiers)
        results = []
        rounds += 1
        for call in turn.calls:
            if time.monotonic() >= deadline:
                return finish('DEADLINE_EXCEEDED')
            try:
                output = execute(call.name, call.arguments)
            except (OSError, ValueError, KeyError):
                return finish('TOOL_ERROR')
            calls += 1
            results.append((call.id, output))
