# CI with Dagger and GitHub Actions

Run `mise run ci` to execute the repository checks and 60-seed gentle smoke check
in containers. GitHub Actions runs this same command for every pull request,
every push to `main`, merge-group events, and manual workflow runs. No Dagger Cloud account or token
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

Local mise tasks create or start `tara-dungeon-dagger-v0.21.12`, a dedicated
project engine with a persistent named cache volume. They select the active
systemd-resolved default DNS route, including the VPN's resolver, instead of the
host-only DNS stub. No host Docker, VPN, firewall, or system DNS settings change.
The engine is privileged, as required by this Dagger setup; it publishes no host
ports. GitHub Actions uses Dagger's standard engine on its disposable runner.

If the VPN/DNS route changes, wait for active jobs to finish, then run:

```sh
mise run ci:engine-reset
mise run ci
```

Reset recreates only the labeled project engine and preserves its named cache
volume. It refuses to replace an unrelated container. A stopped matching engine
starts automatically. If resolver discovery cannot select a reachable address,
set `TARA_DAGGER_DNS` to your active container-reachable resolver (comma-separated
IP addresses). Do not use a public resolver to bypass a VPN DNS failure. An
unavailable VPN default resolver blocks execution instead of falling back.

## Local push gate

Run `mise run setup` or `mise run hooks-install` in every checkout. hk installs
both pre-commit and pre-push hooks locally. Pre-commit runs the native checks;
pre-push reads Git's full ref-update payload and runs `mise run ci` from an
isolated detached worktree for every distinct changed commit tip. Deleted refs
are skipped. Multiple pushed branches and annotated tags are resolved to their
commits. A failed check, unavailable Docker engine, or interruption blocks the
push. The hook removes only its own temporary worktrees, without changing,
staging, or stashing the user's files. A dirty local fix cannot mask a failure in
the committed snapshot.

These are trusted repository commands, not a sandbox: the gate executes the
pushed commit's configuration with local developer permissions. Review incoming
changes before enabling hooks. Hooks can be bypassed or absent, so GitHub must
enforce the merge boundary separately. Agents must run local CI and investigate
failures rather than skip the hook. See the [tool catalog](validation-tools.md).

## What runs

| Stage | Command inside the container | Failure condition |
| --- | --- | --- |
| Setup | `mise run ci:setup` | Locked dependencies cannot be installed |
| Quality | `mise run check` | Lock, lint, format, type, module, or test check fails |
| Gentle smoke | `mise run smoke -- --count 60 --difficulty gentle` | Exception or resource/inventory invariant fails |
| Chromium viewer | `mise run test-browser` | Viewer journey assertion or browser/server failure |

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
model API calls. PR triggers include all base branches to support stacked PRs.
Merge-group triggers support a future merge queue; no queue is enabled here.

The reviewed policy at `.github/main-ruleset.json` requires the GitHub Actions
`Quality and gentle smoke` check, an up-to-date branch, one approving review
(including approval of the latest push), and resolved review threads. It
dismisses stale approvals and blocks deletion and force pushes to `main`, with
no configured bypass actors. An administrator can apply or update it by name:

```sh
mise run github:protect-main
```

The authenticated user currently lacks repository administration. GitHub also
returns HTTP 403 asking for GitHub Pro or a public repository when rulesets are
read. The policy is **not active**. An owner must resolve plan/access requirements
and run the task, then verify the resulting active rule in GitHub. No visibility
or billing changes are performed by this task. API fields follow
[GitHub's ruleset documentation](https://docs.github.com/en/rest/repos/rules#create-a-repository-ruleset).

Use stacked PRs: the CI PR targets `main`; the test-improvement PR targets the CI
branch. Review and merge the base first, then retarget and synchronize the child
PR. Do not merge the stack without the requested review.

## Verification status

- Native validation covers 100 non-browser cases, lock checks, Ruff,
  ty, and the separate Dagger module type check.
- Dagger CLI: installed with mise; `dagger version` reports 0.21.12.
- Native browser journeys: both passed; see [test layers](testing.md).
- The test-layer container run, including Chromium and artifact export,
  [passed](https://github.com/vervial/tara-dungeon/actions/runs/44767755210).
- The complete security-layer run at `1aafb03`, including full-history scanning,
  all 67 non-browser cases, Chromium, and evidence upload,
  [passed](https://github.com/vervial/tara-dungeon/actions/runs/44768812998).
- At security-layer commit `1bf2c73`, local full CI passed in 151.78 seconds;
  the identical repeat passed in 6.16 seconds with `TaraCi.all CACHED`.
- The new project engine was created with the active VPN resolver; a nested
  container resolved `proxy.golang.org` without manual engine file edits.
- Real Git/hk integration tests pass for committed snapshots despite dirty
  working files, a broken pushed branch different from HEAD, multiple ref tips
  after a deletion, inherited relative Git index paths, and temporary-worktree cleanup. DNS tests reject invalid or
  unavailable VPN resolvers and refuse to restart active engines after DNS changes.
- The gate-layer working tree passed all 99 non-browser tests, 60 gentle seeds,
  and both Chromium journeys locally. Two unchanged runs passed in 53.16 and
  7.31 seconds; the latter explicitly reported `TaraCi.all CACHED`. These timings
  describe the development snapshot on this machine, not a GitHub runner.
- Recreating the project engine selected the active VPN DNS and retained the
  same named `/var/lib/dagger` cache volume. It did not change the default engine
  or host DNS configuration.
- Gate-layer GitHub status: inspect the latest stacked PR's Checks tab. Local
  results above do not establish a remote pass.
- Container source/dependency invalidation experiments: not yet recorded.
- First GitHub Actions run: exposed an Alpine/glibc Python bootstrap mismatch.
  The container now uses Debian/glibc; the replacement base-PR run
  [passed](https://github.com/vervial/tara-dungeon/actions/runs/44766276206).
- Post-merge run and required branch checks: pending review and merge.
