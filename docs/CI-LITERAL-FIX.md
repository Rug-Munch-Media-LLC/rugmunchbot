# CI-LITERAL-FIX — removing host paths from a PUBLIC repo's workflow

**Status:** workflow side applied · runner side REQUIRED before merge (see §4)
**Date:** 2026-12-13 · **Repo:** rugmunchbot — **PUBLIC** (`private: false`, measured via Forgejo API)
**File:** `.forgejo/workflows/ci.yml` · **Sites:** 4 host-path lines in 3 `container.options` blocks

> **Placeholders.** This document lives in a public repo, so it names no real host path.
> `$REPOS` = the fleet repos root as configured on the runner (`container.valid_volumes`);
> `$STD` = `$REPOS/standards`; `$SCANNER` = `$REPOS/rugmunch-scanner`.
> The literal values live in the runner config, never here — see §4.

## 1 — The defect, measured not assumed

Every commit runs `scripts/pre-commit-methodology-check.sh` (canonical copy in
`standards/scripts/`). With `.forgejo/workflows/ci.yml` staged it blocked:

```
❌ FORBIDDEN PATTERN MATCH in .forgejo/workflows/ci.yml
🚫 COMMIT BLOCKED: Methodology leak detected.
```

The matching pattern is the internal-filesystem SHAPE:

```
/srv/[a-z0-9_-]+/[a-z0-9_-]+
```

The workflow carried four `--volume` arguments of that shape. The gate is **right**:
this repo is public, so a committed workflow publishes the operator host's directory
layout to every mirror (GitHub / GitLab / Radicle / Nostr). It blocks on `git commit`,
which is why it reads as "a CI bug that blocks all work in this repo".

## 2 — Why the obvious fixes do not work

**(a) Copying the sibling `STANDARDS_DIR` default.** `standards/lefthook.yml` uses
`${STANDARDS_DIR:-${FLEET_STANDARDS_ROOT:-…}}`. Two reasons it cannot be copied:

1. `standards` is a **private** repo and that file is in the checker's `EXEMPT_FILES`.
   The same default in a public repo still matches the shape and is still blocked.
2. **`container.options` is not a shell.** act_runner hands that string to docker
   verbatim — nothing expands `${VAR:-default}`, so the variable would arrive as a
   literal `-v` argument and docker would reject it.

**(b) A Forgejo Actions repo variable.** `POST /repos/{owner}/{repo}/actions/variables`
returns **405** on this instance (measured), so `${{ vars.X }}` has no value to read
either.

**(c) A re-spelling.** docker normalises `<root>/../<root>/…` to the same path, and
`.`, `//`, `./` variants all still match the regex, which only needs the first two
segments. No spelling of that host path is both gate-clean and docker-resolvable, and
disguising one would be a `HACK` under the coding canon.

**Conclusion: the path has to leave the workflow**, not be hidden inside it.

## 3 — The canon that already exists: mount at the RUNNER, name it in the job

The fleet solved this class once and wrote it down in
`fleet-infra/forgejo-runner/config.pool.template.yaml` (2026-12-11):

> Mounted read-only and exported as `CANON_DIR` **so a PUBLIC repo names a variable,
> never a host path.**

The trivy cache already ships this way, and `container.valid_volumes` already whitelists
both trees. `rugmunchbot` was the **last** repo still declaring host bind mounts per job.

## 4 — Before / after

### 4a · Workflow side (this commit)

| # | line | job | before | after |
|---|---|---|---|---|
| 1 | 38 | `changes` | `options: >-` + `--volume $STD:/workspace/RugMunchMedia/standards:ro` | block removed; comment points at the runner canon |
| 2 | 72 | `lint` | `--volume $STD:/workspace/RugMunchMedia/standards:ro` | block removed |
| 3 | 73 | `lint` | `--volume $SCANNER:/opt/rugmunch-scanner:ro` | block removed |
| 4 | 109 | `test` | `options: --volume $SCANNER:/opt/rugmunch-scanner:ro` | block removed |

No step, `run:` line or container target changed — only **which file declares the mounts**.

### 4b · Runner side — REQUIRED companion change, NOT in this repo

**Verified against live job containers, not assumed:** runners mount `$STD` at `$STD`
only, and mount no scanner path at all. So the two trees must also be bound at the
container paths the steps actually use:

- `changes` execs `/workspace/RugMunchMedia/standards/scripts/ci/changed-paths.sh`
- `lint` resolves ruff `extend = "../standards/templates/ruff-base.toml"` from CWD
  `/workspace/RugMunchMedia/rugmunchbot` → `/workspace/RugMunchMedia/standards`
- `test` runs `uv pip install /opt/rugmunch-scanner`

Required diff in `fleet-infra/forgejo-runner/config.pool.template.yaml`, then re-render
`runner-{1..4}/config.yaml` via `scripts/ci/install-runner-pool.sh`:

```diff
 options: "... -v $STD:$STD:ro
+            -v $STD:/workspace/RugMunchMedia/standards:ro
+            -v $SCANNER:/opt/rugmunch-scanner:ro
             --env CANON_DIR=$STD"
```

`valid_volumes` already allows both trees, so this adds **no new privilege**, and the
docker socket stays out of `valid_volumes`. The pool-drift gate
(`install-runner-pool.sh --check`) compares the rendered template with the live configs,
so template and live must change **together**.

**Honest status:** that half is a different repo (`fleet-infra`) plus live host config,
outside this lane's one-repo/one-commit contract, so it is **not applied here**. Until it
lands, merging this workflow change makes `lint` and `test` fail on missing mounts.
`changes` is the only one that degrades safely — it fail-opens to the full pipeline with a
`::warning::`.

## 5 — Behavioural equivalence, argument by argument

1. **Same source, same target, same `:ro`.** The two mount strings are unchanged; only
   the declaring file moves from a public repo to a runner.
2. **Every consumer path is untouched** — the three paths in §4b are the exact strings
   the steps already use.
3. **Same failure modes.** An absent mount still fails exactly where it does today:
   `changes` warns and runs the full pipeline (unchanged, fail-open by design); `lint`
   dies on the missing `../standards`; `test` dies on `/opt/rugmunch-scanner`. Nothing
   starts failing silently that used to fail loudly.
4. **No new privilege** — both trees were already whitelisted.

## 6 — Verification

```
python3 -c "import yaml; yaml.safe_load(open('.forgejo/workflows/ci.yml'))"  # parse OK, 5 jobs
yamllint -d relaxed .forgejo/workflows/ci.yml                               # no errors
grep -nE '/srv/[a-z0-9_-]+/[a-z0-9_-]+' .forgejo/workflows/ci.yml           # no match
bash standards/scripts/pre-commit-methodology-check.sh                      # staged: clean
```

## 7 — Not touched, deliberately

`nightly.yml` (3 scanner mounts) and `tia-pilot.yml` (1) carry the same defect class and
are fixed by the same runner change. They sit off the per-push path this lane was scoped
to, and they block **their own** commits, not `ci.yml`'s. Named here so the omission is a
decision, not an oversight.

## 8 — Why the doc is part of the deliverable

The workflow diff is five deleted lines that read as "the build lost its inputs" to
anyone who cannot see the runner. §4 is the pointer back, and it is also the merge
precondition. A later reader must not have to rediscover it.
