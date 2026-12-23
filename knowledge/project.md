# Project profile

Status: template
Owner: assign before adopting
Source: this starter repository and .github/workflows/check.yml
Last reviewed: 2026-12-23
Review trigger: adoption, runtime or harness change

## Purpose

Provide portable repository context and workflows for an AI-assisted project. It includes a local Agent Studio and a command-line runtime. No business service or production environment is configured.

## Tooling setup

Python 3.11–3.15. Create a virtual environment and install `requirements-dev.txt` with `--require-hashes`; see [setup](../docs/SETUP.md). Validation, lint/format, and type-checking tools are development-only. Quality checks also need Node.js on PATH.

## Commands

- Validate tooling/context: `.venv/bin/python scripts/project.py check`
- Generate harness copies: `.venv/bin/python scripts/project.py sync`
- Check adapter drift only: `.venv/bin/python scripts/project.py sync --check`
- Windows: replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`.

- Source quality: `.venv/bin/python scripts/quality.py`
- Studio: `.venv/bin/python -m studio.check`, after the [Studio setup](../studio/README.md#development)

## Application configuration to complete

Purpose and success metric: unconfigured.
Business/domain owner: unassigned.
Application entry point: `python -m runtime`; see [runtime setup](../runtime/README.md). Provider/model credentials remain unconfigured.
Application dependency/install commands: not configured.
Application build/test/typecheck commands: not configured.
Supported runtime and model versions: not selected.
Environments, API contracts, and allowed operations: none configured.
Data classification, retention, and observability owner: unassigned.
Release, rollback, on-call, and incident processes: not configured.

## Fixture scope

`knowledge/examples/diagnostics.json` is synthetic and may be read offline. It grants no access to a live service. Do not infer a root cause beyond its contents.
