# CI with Dagger and GitHub Actions

`mise run ci` runs the repository checks and a 60-seed gentle smoke check
inside containers. GitHub Actions runs the same command on every pull request,
every push to `main`, and manual runs. No Dagger Cloud account or token is
needed, and the repository does not connect to Dagger Cloud.

## Run it locally

### Solver integration check: 22 November 2026

The local `mise run check` passed 190 tests, root/solver/Dagger lock checks,
lint, formatting, and types. The added solver lock is part of the quality gate;
the solver's nested `.venv` is excluded from container inputs.

The first `mise run ci` attempt failed in `ci:setup` while mise automatically
downloaded hk 2.13.0, pkl 0.33.1, and Dagger 0.21.12. GitHub downloads timed out,
then container DNS resolution failed. Neither quality tests nor the 60-seed
smoke completed in that attempt. Cache reuse and GitHub execution were not
verified by this local attempt.

A second attempt also stopped before setup/tests: the Dagger engine could not
resolve `github.com` through container DNS server `10.255.255.1:53` while
fetching mise. No passing Dagger run or cache-reuse result is claimed for this
solver change.

### Commands

From the repository root:

```sh
mise install
mise run setup
mise exec -- dagger version
docker version
mise run ci
mise run ci
```

- Dagger is pinned to 0.21.12, the stable release that `mise use dagger@latest`
  resolved during setup. The module uses that release's `dagger.json` format,
  not the 1.0 beta workspace format.
- The Dagger Python SDK has its own locked environment under `.dagger/`.
- The solver has a separate lock under `tara_dungeon/solver/`; quality checks
  validate it alongside the root and Dagger locks. All nested `.venv` folders
  are excluded from container inputs.
- Docker's client and server must both respond before Dagger runs. If Docker
  reports "socket permission denied", fix local Docker access first;
  reinstalling Dagger will not help.
- The first run downloads images, the engine, and tools. Later runs can reuse
  the local engine's cached operations.
- `mise run ci:quality` and `mise run ci:smoke` each run one half of the
  pipeline.

## What runs

| Stage | Command inside the container | Fails when |
| --- | --- | --- |
| Setup | `mise run ci:setup` | Locked dependencies cannot be installed |
| Quality | `mise run check` | A lock, lint, format, type, module, or test check fails |
| Gentle smoke | `mise run smoke -- --count 60 --difficulty gentle` | An exception occurs or a resource or inventory invariant fails |

- Quality and smoke run at the same time.
- Quality includes six real HTTP server/client tests and four offline harness
  tests. The fake model uses no provider credentials or network calls. CI does
  not run a second HTTP suite.
- Smoke outcome counts are diagnostics, not a win-rate gate or a measure of
  model performance.
- All source checks are read-only. Formatting is a separate developer task.

### What is inside the container

- Python and uv come from `mise.toml`; dependencies come from the lock files.
- Git hook installation is deliberately left out of container setup.
- The base image is the official Python 3.13.18 slim linux/amd64 image, pinned
  by digest.
- mise 2026.11.8 is downloaded from its official release and checked against
  its SHA-256 digest.
- Local Docker and the initial GitHub runner target linux/amd64.
- Only project configuration, application source, test source, and CI module
  files are copied in. Host Git metadata, environments, secrets, caches, and
  raw episode records stay out.
- HTTP tests write to temporary workspaces and stop their servers during
  cleanup.
- Agent, dispatcher, launcher, relay, and verification scripts are included in
  lint, formatting, and type checks. `.env` files at every depth and the local
  VM cache are excluded from Dagger inputs.
- Firecracker execution and local Langfuse delivery are tested separately with
  `mise run vm:test -- --trace`; hosted CI does not assume KVM or run services.

## Check caching and failures

1. Record the commit SHA and tool versions with your timings.
2. Run the same command twice and look for cached operations in Dagger's
   progress output. A shorter run time alone does not prove cache reuse.
3. In a disposable checkout, add a lint error, then separately a failing
   assertion, and confirm each gives a nonzero exit.
4. Change application source, then separately dependency configuration, and
   see which operations run again.
5. Restore the disposable checkout afterward.

What a cache hit means:

- The same operation with the same inputs passed before, so tests may not run
  again.
- Local cache reuse does not carry over to short-lived GitHub-hosted runners.
  No shared remote cache is configured.
- The main benefit is reproducible feedback before pushing, not a promised
  speedup.

## On GitHub

The `CI` workflow:

- has read-only repository permissions,
- pins action revisions,
- times out after 20 minutes,
- cancels superseded pull request runs,
- records the source SHA in the job summary,
- does not publish packages, deploy, or call model APIs.

An administrator can require the `Quality and gentle smoke` check before
merging, after its first successful run.

Review uses stacked pull requests: the CI pull request targets `main`, and the
test-improvement pull request targets the CI branch. Review and merge the base
first, then retarget and update the child. Do not merge the stack without the
requested review.

## Verification status

| Item | Status |
|---|---|
| Native `mise run check` | Passed on Python 3.13.18: all 42 tests, lock checks, Ruff, ty, and the separate Dagger module type check |
| Dagger CLI | Installed with mise; `dagger version` reports 0.21.12 |
| Local engine run | Passed `mise run ci` on 21 November with the Python 3.13.18 image: quality and 60-seed smoke |
| Cold/warm cache comparison | Not verified for the Python 3.13.18 image |
| Container failure injection and input invalidation | Pending engine access |
| First GitHub Actions run | Exposed an Alpine/glibc Python bootstrap mismatch. The container now uses Debian/glibc; the replacement run is pending |
| Post-merge run and required branch checks | Pending review and merge |
