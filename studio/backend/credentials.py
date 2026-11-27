"""Write-only provider credentials for the trusted local workspace."""

import hmac
import os
import re
import tempfile
from pathlib import Path
from typing import Literal

from runtime.environment import environment

from .management import ManagementError, bounded
from .models import CredentialEdit, Providers, ProviderStatus

Provider = Literal["openai", "claude"]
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
        exported = key in os.environ
        rows.append(
            ProviderStatus(
                provider=provider,
                source="exported" if exported else "dotenv" if key in local else "missing",
                configured=bool(os.environ[key] if exported else local.get(key)),
                saved_locally=key in local,
            )
        )
    return Providers(revision=revision(raw, token), providers=rows)


def update(root: Path, provider: Provider, edit: CredentialEdit, token: str) -> Providers:
    path = root / ".env"
    raw = read_file(path)
    environment(root, exported={})  # Fail closed on malformed/duplicate assignments.
    if not hmac.compare_digest(revision(raw, token), edit.revision):
        raise ManagementError("Credentials changed; refresh before saving", 409)
    key = KEYS[provider]
    if key in os.environ:
        raise ManagementError(
            "Credential is overridden by the server environment; update it locally", 409
        )
    value = edit.credential.get_secret_value() if edit.credential is not None else None
    # Restrict to ordinary opaque API key characters; no quoting, interpolation or newlines.
    if value is not None and not re.fullmatch(r"[A-Za-z0-9_.-]{1,4096}", value):
        raise ManagementError("Enter a valid API key without spaces or quotes")
    original = (raw or b"").decode("utf-8-sig")
    lines = original.splitlines(keepends=True)
    pattern = re.compile(rf"^\s*(?:export\s+)?{key}\s*=")
    retained = [line for line in lines if not pattern.match(line)]
    content = "".join(retained)
    if value is not None:
        newline = "\r\n" if "\r\n" in original else "\n"
        if content and not content.endswith(("\n", "\r")):
            content += newline
        content += f"{key}={value}{newline}"
    encoded = (
        b"\xef\xbb\xbf" if raw and raw.startswith(b"\xef\xbb\xbf") else b""
    ) + content.encode()
    if len(encoded) > 65536:
        raise ManagementError("Project .env exceeds size limit", 409)
    if raw is None and value is None:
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
