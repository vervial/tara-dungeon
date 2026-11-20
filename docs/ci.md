# CI with Dagger and GitHub Actions

Run `mise run ci` to execute the repository checks and 60-seed gentle smoke check
in containers. GitHub Actions runs this same command for every pull request,
every push to `main`, and manual workflow runs. No Dagger Cloud account or token
is required, and this repository does not configure a Cloud connection.

## Local use

Install tools and dependencies from the repository root:

```sh
mise install
mise run setup
mise exec -- dagger version
docker version
mise run ci
mise run ci
```

Dagger is pinned to 0.21.12, the stable release resolved by
`mise use dagger@latest` during setup. The module uses that release's
`dagger.json` format, not the 1.0 beta workspace format. Its Python SDK has a
separate locked environment under `.dagger/`.

Both Docker client and server must respond before running Dagger. If Docker
reports socket permission denied, resolve local Docker access before retrying;
reinstalling Dagger will not fix it. The first run downloads images, the engine,
and tools. Subsequent runs can reuse the local engine's cached operations.
`mise run ci:quality` and `mise run ci:smoke` run one branch of the pipeline.

## What runs

| Stage | Command inside the container | Failure condition |
| --- | --- | --- |
| Setup | `mise run ci:setup` | Locked dependencies cannot be installed |
| Quality | `mise run check` | Lock, lint, format, type, module, or test check fails |
| Gentle smoke | `mise run smoke -- --count 60 --difficulty gentle` | Exception or resource/inventory invariant fails |

Quality, smoke, and Chromium viewer tests run concurrently. Quality includes the six real
HTTP server/client tests, so CI does not run a duplicate HTTP suite.
Smoke outcome counts are diagnostics, not an expected win-rate gate or model
performance measure. All source checks are read-only; formatting is an explicit
developer task.

The container installs Python and uv from `mise.toml`, then uses locked
dependencies. Local Git hook installation is deliberately outside container
setup. The base is the official Python 3.14.10 slim linux/amd64 image, pinned by
digest. mise 2026.11.8 is downloaded from its official release and checked against
its SHA-256 digest. Local Docker and the initial GitHub runner target linux/amd64.

Only project configuration, application source, test source, and CI module files
are copied into the task container. Host Git metadata, environments, secrets,
caches, and raw episode records are excluded. HTTP tests write to temporary
workspaces and stop their servers during cleanup.

## Validate cache behavior and failures

Record the commit SHA and tool versions with timings. Run the same command twice
and inspect Dagger's progress output for cached operations. Do not equate a
shorter elapsed time alone with cache reuse. In a disposable checkout, introduce
a lint error and a failing assertion, separately, and confirm a nonzero exit.
Change application source and dependency configuration separately and inspect
which operations execute again. Restore the disposable checkout afterward.

A cache hit means the same operation and inputs passed previously; tests may not
execute again. Local cache reuse does not automatically carry over to ephemeral
GitHub-hosted runners. No shared remote cache is configured. Browser downloads
use a separate local engine cache. This pipeline's
first benefit is reproducible feedback before pushing, not a promised speedup.

## GitHub behavior and review

The `CI` workflow runs redacted working-tree and full-history secret checks before
Dagger. `mise run check` also runs the hk builtins in the task container. See
[secret checks and trust](security-checks.md).

The `CI` workflow uses read-only repository permissions, pinned action revisions,
a 20-minute timeout, and cancellation of superseded PR runs. It records the
source SHA in the job summary. It does not publish packages, deploy, or make
model API calls. An administrator can require `Quality and gentle smoke` before
merging after its first successful run.

Use stacked PRs: the CI PR targets `main`; the test-improvement PR targets the CI
branch. Review and merge the base first, then retarget and synchronize the child
PR. Do not merge the stack without the requested review.

## Verification status

- Native `mise run check`: passed all 67 non-browser cases, lock checks, Ruff,
  ty, and the separate Dagger module type check.
- Dagger CLI: installed with mise; `dagger version` reports 0.21.12.
- Native browser journeys: both passed; see [test layers](testing.md).
- The test-layer container run, including Chromium and artifact export,
  [passed](https://github.com/vervial/tara-dungeon/actions/runs/44767755210).
- The complete security-layer run at `1aafb03`, including full-history scanning,
  all 67 non-browser cases, Chromium, and evidence upload,
  [passed](https://github.com/vervial/tara-dungeon/actions/runs/44768812998).
- Local engine execution and cold/warm cache comparison: pending Docker socket
  access for this user.
- Container failure injection and input invalidation: pending engine access.
- First GitHub Actions run: exposed an Alpine/glibc Python bootstrap mismatch.
  The container now uses Debian/glibc; the replacement base-PR run
  [passed](https://github.com/vervial/tara-dungeon/actions/runs/44766276206).
- Post-merge run and required branch checks: pending review and merge.
