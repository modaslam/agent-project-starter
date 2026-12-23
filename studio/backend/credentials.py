"""Write-only provider credentials for the trusted local workspace."""

import hmac
import os
import re
import tempfile
from pathlib import Path
from typing import Literal

from runtime.environment import STUDIO_KEY_OVERRIDES, environment

from .management import ManagementError, bounded
from .models import CredentialEdit, Providers, ProviderStatus

Provider = Literal["openai", "claude"]
# Studio hides saved keys wherever they appear in text, so a short word cannot be one.
MIN_KEY_LENGTH = 16
KEYS: dict[Provider, str] = {"openai": "OPENAI_API_KEY", "claude": "ANTHROPIC_API_KEY"}


def read_file(path: Path) -> bytes | None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ManagementError("Invalid .env file; review it locally", 409)
    return bounded(path) if path.exists() else None


def revision(raw: bytes | None, token: str) -> str:
    return hmac.digest(
        token.encode(), b"missing" if raw is None else b"file\0" + raw, "sha256"
    ).hex()


def inventory(root: Path, token: str) -> Providers:
    raw = read_file(root / ".env")
    local = environment(root, exported={})
    rows = [
        ProviderStatus(provider="demo", source="not_required", configured=True, saved_locally=False)
    ]
    for provider, key in KEYS.items():
        use_project_key = STUDIO_KEY_OVERRIDES[key] in local
        exported = key in os.environ and not use_project_key
        rows.append(
            ProviderStatus(
                provider=provider,
                source="exported" if exported else "dotenv" if key in local else "missing",
                configured=bool(os.environ[key] if exported else local.get(key)),
                saved_locally=key in local,
                use_project_key=use_project_key,
            )
        )
    return Providers(revision=revision(raw, token), providers=rows)


def update(root: Path, provider: Provider, edit: CredentialEdit, token: str) -> Providers:
    path = root / ".env"
    raw = read_file(path)
    local = environment(root, exported={})  # Fail closed on malformed/duplicate assignments.
    if not hmac.compare_digest(revision(raw, token), edit.revision):
        raise ManagementError("Credentials changed; refresh before saving", 409)
    key = KEYS[provider]
    marker = STUDIO_KEY_OVERRIDES[key]
    value = edit.credential.get_secret_value() if edit.credential is not None else None
    # Restrict to ordinary opaque API key characters; no quoting, interpolation or newlines.
    if value is not None and not re.fullmatch(r"[A-Za-z0-9_.-]{1,4096}", value):
        raise ManagementError("Enter a valid API key without spaces or quotes")
    if value is not None and len(value) < MIN_KEY_LENGTH:
        raise ManagementError("This API key is too short; paste the full key from the provider")
    if edit.use_environment and value is not None:
        raise ManagementError("Choose either the environment key or a project key")
    original = (raw or b"").decode("utf-8-sig")
    lines = original.splitlines(keepends=True)
    replaced = marker if edit.use_environment else f"(?:{key}|{marker})"
    pattern = re.compile(rf"^\s*(?:export\s+)?{replaced}\s*=")
    retained = [line for line in lines if not pattern.match(line)]
    content = "".join(retained)
    assignments = []
    if value is not None:
        assignments.append(f"{key}={value}")
    if not edit.use_environment and (key in os.environ or marker in local):
        assignments.append(f"{marker}=1")
    if assignments:
        newline = "\r\n" if "\r\n" in original else "\n"
        if content and not content.endswith(("\n", "\r")):
            content += newline
        content += newline.join(assignments) + newline
    encoded = (
        b"\xef\xbb\xbf" if raw and raw.startswith(b"\xef\xbb\xbf") else b""
    ) + content.encode()
    if len(encoded) > 65536:
        raise ManagementError("Project .env exceeds size limit", 409)
    if raw == encoded or (raw is None and not encoded):
        return inventory(root, token)
    fd, name = tempfile.mkstemp(prefix=".env.studio-", dir=root)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(encoded)
            file.flush()
            os.fsync(file.fileno())
        temporary.chmod(0o600)
        if read_file(path) != raw:
            raise ManagementError("Credentials changed; refresh before saving", 409)
        if raw is None:
            os.link(temporary, path)  # Never overwrite a concurrently created file.
        else:
            os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return inventory(root, token)
