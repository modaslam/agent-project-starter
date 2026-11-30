"""Build and publish a versioned Agent Studio release."""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts"
WORKFLOWS = ("check.yml", "quality.yml", "studio.yml")


def output(*args: str) -> str:
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


def archive(commit: str) -> bytes:
    return subprocess.check_output(["git", "archive", "--format=zip", commit], cwd=ROOT)


def version(root: Path) -> str:
    value = json.loads((root / "studio/frontend/package.json").read_text(encoding="utf-8"))[
        "version"
    ]
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("Studio requires a numeric major.minor.patch release version")
    return value


def stamp(commit: str, release: str) -> str:
    return f"agent-studio-{release}-rc-{commit[:12]}"


def smoke(root: Path, env: dict[str, str]) -> None:
    subprocess.run([sys.executable, "-m", "venv", ".venv"], cwd=root, env=env, check=True)
    python = root / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--require-hashes",
            "-r",
            "requirements-dev.txt",
            "-r",
            "studio/requirements.txt",
        ],
        cwd=root,
        env=env,
        check=True,
    )
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    with subprocess.Popen(
        [str(python), "-m", "studio.backend", "--port", str(port)], cwd=root, env=env
    ) as server:
        base = f"http://127.0.0.1:{port}"
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise ValueError("Packaged Studio exited during startup")
                try:
                    with urlopen(f"{base}/api/v1/health", timeout=2) as response:
                        if json.load(response)["status"] == "OK":
                            break
                except URLError:
                    time.sleep(0.1)
            else:
                raise ValueError("Packaged Studio did not become ready")
            with urlopen(base, timeout=5) as response:
                html = response.read().decode()
            asset = re.search(r'src="(/assets/[^"]+\.js)"', html)
            if asset is None:
                raise ValueError("Packaged Studio did not serve its frontend")
            with urlopen(base + asset[1], timeout=5) as response:
                if not response.read():
                    raise ValueError("Packaged JavaScript is empty")
            with urlopen(f"{base}/api/v1/workspace", timeout=5) as response:
                if not any(
                    row["name"] == "text-assistant" for row in json.load(response)["agents"]
                ):
                    raise ValueError("Packaged workspace did not expose the built-in agent")
        finally:
            if server.poll() is None:
                server.terminate()


def package(ref: str | None) -> None:
    if ref is None and output("git", "status", "--porcelain"):
        raise ValueError("Commit your changes or select an explicit committed --ref")
    commit = output(
        "git", "rev-parse", "--verify", "--end-of-options", f"{ref or 'HEAD'}^{{commit}}"
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("AGENT_")
        and key not in {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "PYTHONPATH", "VIRTUAL_ENV"}
    }
    env["OPENUI_TELEMETRY_DISABLED"] = "1"
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise ValueError("Install Node.js 24 and npm")
    OUTPUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT, prefix=".release-") as folder:
        temporary = Path(folder)
        source = temporary / "source"
        with ZipFile(io.BytesIO(archive(commit))) as git_zip:
            git_zip.extractall(source)
            tracked = [
                source / entry.filename for entry in git_zip.infolist() if not entry.is_dir()
            ]
        release = version(source)
        label = stamp(commit, release)
        for args in (["ci"], ["run", "build"]):
            subprocess.run(
                [npm, *args, "--prefix", "studio/frontend"], cwd=source, env=env, check=True
            )
        candidate = temporary / f"{label}.zip"
        with ZipFile(candidate, "w", ZIP_DEFLATED) as bundle:
            files = tracked + [
                path for path in (source / "studio/frontend/dist").rglob("*") if path.is_file()
            ]
            for path in sorted(files):
                relative = path.relative_to(source)
                if {".git", ".venv", ".agent-state"} & set(relative.parts) or any(
                    p.startswith(".env") and p != ".env.example" for p in relative.parts
                ):
                    raise ValueError("Release source contains local state or credential files")
                bundle.write(path, f"{label}/{relative.as_posix()}")
            bundle.writestr(
                f"{label}/RELEASE_CANDIDATE.md",
                f"""# Agent Studio {release}

Source commit: `{commit}`.

From the extracted root, create and activate a Python 3.11–3.15 virtual environment, then run:

```text
python -m pip install --require-hashes -r requirements-dev.txt -r studio/requirements.txt
python -m studio.backend
```

Open http://127.0.0.1:8765/. The built frontend is included. See studio/README.md.
""",
            )
        with ZipFile(candidate) as bundle:
            if bundle.testzip() is not None:
                raise ValueError("Packaged ZIP failed its integrity check")
            bundle.extractall(temporary / "verify")
        smoke(temporary / "verify" / label, env)
        destination = OUTPUT / candidate.name
        checksum = hashlib.sha256(candidate.read_bytes()).hexdigest()
        candidate.replace(destination)
        destination.with_suffix(".zip.sha256").write_text(
            f"{checksum}  {destination.name}\n", encoding="ascii"
        )
        destination.with_suffix(".json").write_text(
            json.dumps({"commit": commit, "version": release, "sha256": checksum}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Verified candidate: {destination}")


def publish(candidate: Path, repo: str, yes: bool) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Enter a GitHub repository as owner/repository")
    record = json.loads(candidate.with_suffix(".json").read_text(encoding="utf-8"))
    commit, release = record["commit"], record["version"]
    checksum = hashlib.sha256(candidate.read_bytes()).hexdigest()
    checksum_file = candidate.with_suffix(".zip.sha256")
    if (
        not re.fullmatch(r"[0-9a-f]{40}", commit)
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", release)
        or candidate.name != f"{stamp(commit, release)}.zip"
        or checksum != record["sha256"]
        or checksum_file.read_text(encoding="ascii").strip() != f"{checksum}  {candidate.name}"
    ):
        raise ValueError("Candidate identity or checksum mismatch")
    branch = output(
        "gh", "repo", "view", repo, "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"
    )
    for workflow in WORKFLOWS:
        runs = json.loads(
            output(
                "gh",
                "run",
                "list",
                "--repo",
                repo,
                "--commit",
                commit,
                "--branch",
                branch,
                "--workflow",
                workflow,
                "--event",
                "push",
                "--limit",
                "1",
                "--json",
                "headSha,conclusion",
            )
        )
        if not runs or runs[0] != {"headSha": commit, "conclusion": "success"}:
            raise ValueError(f"{workflow} requires a successful push run for {commit[:12]}")
    tag = f"v{release}"
    if not yes:
        print(f"CI passed. Ready to publish {tag} to {repo}. Pass --yes to publish.")
        return
    tags = output("gh", "api", f"repos/{repo}/git/matching-refs/tags/{tag}", "--jq", ".[].ref")
    if f"refs/tags/{tag}" in tags.splitlines():
        raise ValueError(f"Tag {tag} already exists. Choose a new release version.")
    subprocess.run(
        [
            "gh",
            "release",
            "create",
            tag,
            str(candidate.resolve()),
            str(checksum_file.resolve()),
            "--repo",
            repo,
            "--target",
            commit,
            "--title",
            f"Agent Studio {release}",
            "--notes",
            f"Verified Studio release built from commit {commit}.",
        ],
        cwd=ROOT,
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    pack = sub.add_parser("package")
    pack.add_argument("--ref", help="Package this committed Git ref instead of the clean checkout")
    ship = sub.add_parser("publish")
    ship.add_argument("candidate", type=Path)
    ship.add_argument("--repo", required=True, help="GitHub owner/repository")
    ship.add_argument("--yes", action="store_true", help="Create the release after verification")
    args = parser.parse_args()
    try:
        if args.command == "package":
            package(args.ref)
        else:
            publish(args.candidate, args.repo, args.yes)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Release failed: {exc}\n")


if __name__ == "__main__":
    main()
