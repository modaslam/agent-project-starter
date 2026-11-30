# Build and publish Agent Studio

This guide is for maintainers packaging Studio from a Git checkout. To run a downloaded release, use `RELEASE_CANDIDATE.md` inside the ZIP for installation and launch instructions.

## Set up

Open PowerShell in the repository root. Use Git, Python 3.11–3.15, and Node.js 24.15 or later within the 24.x series, with npm on PATH. Check the tools with:

```powershell
git --version
python --version
node --version
npm.cmd --version
```

The release script installs the locked JavaScript dependencies in a temporary build folder. It creates a separate Python virtual environment to verify the extracted ZIP. Allow network access to the configured npm and Python package registries. See [repository setup](SETUP.md) and [Studio setup](../studio/README.md#start-locally).

GitHub CLI and repository release permissions are required for publishing. Sign in with the account that has access to the destination repository:

```powershell
gh auth login --hostname github.com --web
gh auth status --hostname github.com
```

## Build a candidate

The release number comes from `studio/frontend/package.json`. For a new version, update the package version and lockfile together, then commit that change with the release source. A published version uses a unique tag, such as `v0.8.0`.

```powershell
python scripts/release.py package
```

The default command requires a clean checkout. To package an exact committed snapshot, use `python scripts/release.py package --ref COMMIT`. The working tree can contain edits when using `--ref` because the build uses only the selected commit.

The command prints the verified ZIP path. Keep the ZIP, its `.zip.sha256` checksum, and its `.json` verification record together in `artifacts/`. The script checks the archive and launches the extracted Studio build before writing those files.

## Check and publish

Push the packaged commit to the repository’s default branch. Wait for **Check starter**, **Code quality**, and **Studio quality** to pass for that exact commit. If a workflow is blocked, rerun the original push workflow after resolving the blocker.

Set the path to the ZIP printed by the package command and the destination repository. The values below show the format:

```powershell
$candidate = 'artifacts/agent-studio-0.8.0-rc-9c412f5cad42.zip'
$repository = 'OWNER/REPOSITORY'
python scripts/release.py publish $candidate --repo $repository
```

This checks the candidate and CI status. When it reports that the candidate is ready, publish the same ZIP:

```powershell
python scripts/release.py publish $candidate --repo $repository --yes
```

The command creates the version tag at the packaged commit and uploads the ZIP and checksum to GitHub Releases. See [release verification](VERIFICATION.md#studio-release-verification) for results already recorded for Studio.
