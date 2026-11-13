"""Validated configuration: defaults < JSON file < AGENT_* environment < CLI."""

import json
import math
import os
from pathlib import Path

DEFAULTS = dict(
    provider='demo',
    model=None,
    service='payment-api',
    skill=None,
    instructions_file='runtime/agent.md',
    max_output_tokens=2048,
    request_timeout=30.0,
    log_backend='none',
    log_level='INFO',
    log_file='.agent-state/logs/agent.jsonl',
    log_max_bytes=1048576,
    log_backup_count=3,
    metrics_backend='none',
    metrics_file='.agent-state/metrics/agent.prom',
    store='none',
    database='.agent-state/state.sqlite3',
    project=None,
    user=None,
    agent=None,
    session=None,
    ttl_seconds=86400,
    max_rounds=3,
    max_calls=8,
    deadline=90.0,
    max_context_bytes=262144,
    enable_memory=False,
    recover_read_only=False,
    resume=False,
    action='run',
    fact_id=None,
    fact=None,
    source=None,
    memory_ids=[],
)

INTS = {
    'ttl_seconds',
    'max_rounds',
    'max_calls',
    'max_context_bytes',
    'max_output_tokens',
    'log_max_bytes',
    'log_backup_count',
}

BOOLS = {
    'enable_memory',
    'recover_read_only',
    'resume',
}


def settings(path=None, overrides=None, environ=None):
    result = {
        **DEFAULTS,
        'memory_ids': [],
    }

    # Apply JSON configuration.
    if path:
        file_config = json.loads(
            Path(path).read_text(encoding='utf-8')
        )
        if (
            not isinstance(file_config, dict)
            or set(file_config) - set(DEFAULTS)
        ):
            raise ValueError(
                'Unknown configuration fields or non-object config'
            )
        result.update(file_config)

    # Apply environment configuration.
    env = os.environ if environ is None else environ

    for key in DEFAULTS:
        name = 'AGENT_' + key.upper()
        if name not in env:
            continue

        raw_value = env[name]

        if key in BOOLS:
            if raw_value.lower() not in ('true', 'false'):
                raise ValueError(f'{name} must be true or false')
            result[key] = raw_value.lower() == 'true'
        elif key in INTS:
            result[key] = int(raw_value)
        elif key in ('deadline', 'request_timeout'):
            result[key] = float(raw_value)
        elif key == 'memory_ids':
            result[key] = json.loads(raw_value)
        else:
            result[key] = raw_value

    # Apply CLI configuration.
    for key, override_value in (overrides or {}).items():
        if key not in DEFAULTS:
            raise ValueError('Unknown CLI configuration field')
        result[key] = override_value

    # Validate integer settings. Booleans must not count as integers.
    for key in INTS:
        minimum = 0 if key in ('max_rounds', 'max_calls') else 1
        integer_value = result[key]

        if (
            not isinstance(integer_value, int)
            or isinstance(integer_value, bool)
        ):
            raise ValueError(f'Invalid {key}')

        if integer_value < minimum:
            raise ValueError(f'Invalid {key}')

    # Validate positive, finite numeric settings.
    for key in ('deadline', 'request_timeout'):
        numeric_value = result[key]

        if (
            not isinstance(numeric_value, (int, float))
            or isinstance(numeric_value, bool)
        ):
            raise ValueError(f'Invalid {key}')

        if not math.isfinite(numeric_value) or numeric_value <= 0:
            raise ValueError(f'Invalid {key}')

    # Validate boolean settings.
    for key in BOOLS:
        boolean_value = result[key]
        if not isinstance(boolean_value, bool):
            raise ValueError(f'{key} must be boolean')

    # Remaining scalar settings accept nonempty strings or None.
    string_keys = (
        set(DEFAULTS)
        - INTS
        - BOOLS
        - {'deadline', 'request_timeout', 'memory_ids'}
    )

    for key in string_keys:
        string_value = result[key]
        if string_value is not None:
            if (
                not isinstance(string_value, str)
                or not string_value.strip()
            ):
                raise ValueError(f'Invalid {key}')

    memory_ids = result['memory_ids']
    if not isinstance(memory_ids, list) or not all(
        isinstance(item, str) and item.strip()
        for item in memory_ids
    ):
        raise ValueError('memory_ids must be a list of strings')

    # Validate telemetry options and required paths.
    if (
        result['log_backend'] not in ('none', 'console', 'jsonl', 'both')
        or result['log_level'] not in (
            'DEBUG',
            'INFO',
            'WARNING',
            'ERROR',
            'CRITICAL',
        )
        or result['metrics_backend'] not in (
            'none',
            'prometheus_textfile',
        )
    ):
        raise ValueError('Invalid telemetry backend or level')

    if (
        result['log_backend'] in ('jsonl', 'both')
        and not result['log_file']
    ):
        raise ValueError('File logging requires log_file')

    if (
        result['metrics_backend'] == 'prometheus_textfile'
        and not result['metrics_file']
    ):
        raise ValueError('Metrics export requires metrics_file')

    # Validate provider, storage, and operation choices.
    if (
        result['provider'] not in ('demo', 'openai', 'claude')
        or result['store'] not in ('none', 'memory', 'sqlite')
    ):
        raise ValueError('Unknown provider or storage backend')

    if result['action'] not in (
        'run',
        'inspect',
        'delete',
        'purge',
        'remember',
        'forget',
        'memories',
    ):
        raise ValueError('Unknown action')

    if result['store'] == 'none' and (
        result['resume']
        or result['action'] != 'run'
        or memory_ids
    ):
        raise ValueError('This operation requires a storage backend')

    return result