"""Studio projection of shared Ollama metadata and standalone tests."""

import time
from collections.abc import Mapping

from runtime import ollama
from runtime.providers import Turn

from .management import ManagementError, reject_credentials
from .models import LocalModelRun, LocalModels
from .service import safe_label

MODEL_LIMIT = 200


def discover(env: Mapping[str, str]) -> LocalModels:
    installed = ollama.installed_models(time.monotonic() + 6)
    models = sorted((name for name in installed if safe_label(name, env)), key=str.casefold)
    return LocalModels(models=models[:MODEL_LIMIT], truncated=len(models) > MODEL_LIMIT)


def check(model: str, env: Mapping[str, str]) -> str:
    reject_credentials(model, env)
    return ollama.check_model(model, time.monotonic() + 9)


def run(body: LocalModelRun, env: Mapping[str, str]) -> Turn:
    if not body.prompt.strip() or "\0" in body.prompt:
        raise ManagementError("Enter a nonempty text prompt.")
    reject_credentials(body.model, env)
    reject_credentials(body.prompt, env)
    turn = ollama.chat(
        body.model,
        [{"role": "user", "content": body.prompt}],
        512,
        120,
        expected_digest=body.digest,
    )
    reject_credentials(turn.text, env)
    return turn
