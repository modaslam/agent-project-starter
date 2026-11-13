"""Run from repository root with: python -m runtime --provider demo."""
import argparse
import json
import os

from .agent import TOOLS, instructions, run
from .providers import ClaudeProvider, DemoProvider, OpenAIProvider


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prompt', nargs='?', default='Report the synthetic status of payment-api.')
    parser.add_argument('--provider', choices=['demo', 'openai', 'claude'], default='demo')
    parser.add_argument('--model', default=os.getenv('AGENT_MODEL'))
    parser.add_argument('--service', default='payment-api', help='Service used by scripted demo only')
    parser.add_argument('--skill', help='Explicit canonical skill name; no automatic skill selection')
    parser.add_argument('--max-rounds', type=int, default=3)
    parser.add_argument('--max-calls', type=int, default=8)
    parser.add_argument('--deadline', type=float, default=90)
    args = parser.parse_args()
    try:
        context = instructions(args.skill)
        if args.provider == 'demo':
            provider = DemoProvider(args.service)
        else:
            variable = 'OPENAI_API_KEY' if args.provider == 'openai' else 'ANTHROPIC_API_KEY'
            key = os.getenv(variable)
            if not key or not args.model:
                parser.error(f'Set {variable} and AGENT_MODEL (or --model). Never put a key in CLI arguments.')
            provider = (OpenAIProvider if args.provider == 'openai' else ClaudeProvider)(key, args.model, context, args.prompt, TOOLS)
        result = run(provider, args.max_rounds, args.max_calls, args.deadline)
    except (OSError, ValueError):
        parser.error('Invalid configuration or unreadable context; check runtime setup and limits.')
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'COMPLETED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
