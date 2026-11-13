#!/usr/bin/env python3
"""Explicitly refresh PyYAML's version and hashes from public PyPI metadata."""
import argparse
import json
from pathlib import Path
import re
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,2}', args.version):
        parser.error('Use an explicit stable version, for example 6.0.3')
    url = f'https://pypi.org/pypi/PyYAML/{args.version}/json'
    with urllib.request.urlopen(url, timeout=30) as response:
        obj = json.load(response)
    if obj['info']['version'] != args.version:
        raise ValueError('PyPI returned a different version')
    hashes = sorted({row['digests']['sha256'] for row in obj['urls'] if not row.get('yanked')})
    if not hashes or not all(re.fullmatch('[0-9a-f]{64}', value) for value in hashes):
        raise ValueError('Expected valid published distribution hashes')
    content = '# Development tooling only. Regenerate with scripts/lock_dependencies.py.\n'
    content += f'PyYAML=={args.version}' + ''.join(' \\\n    --hash=sha256:' + value for value in hashes) + '\n'
    target = Path(__file__).resolve().parents[1]/'requirements-dev.txt'
    target.write_text(content, encoding='utf-8')
    print(f'Locked PyYAML {args.version} with {len(hashes)} distribution hashes; review before committing.')


if __name__ == '__main__':
    main()
