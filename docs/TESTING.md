# Testing Model

The pyramid as actually built and run in a production build (2026-06-23 → 2026-07-03;
135+ unit tests, 11-spec golden E2E suite, smoke in CI on every PR). Sources: that
build's testing ADRs, both Playwright configs, and the e2e harness.

---

## The pyramid

| Tier | Runner | Runs where | Needs |
|---|---|---|---|
| Unit + component | Vitest + React Testing Library (jsdom) | CI (required) + local | Nothing — hooks/data mocked |
| E2E smoke | Playwright, chromium-only | CI (**non-required** at first) | Nothing — dummy env, no DB |
| Golden-path E2E | Playwright, 2 projects (desktop + mobile) | **LOCAL ONLY** | Running local backend stack |
| Server pure logic | Runtime-native tests (e.g. `deno test`) colocated in functions | CI or local | Nothing — pure functions |

**The load-bearing split: smoke-in-CI vs DB-backed-golden-local-only.**

- CI smoke boots the app with **dummy, non-JWT env** injected by the Playwright
  `webServer.env` — no `.env.local`, no database. Logged-out app renders the sign-in
  form; that proves build + server + Playwright wiring. Cheap, fast, dependency-free.
- The golden suite drives the **real local stack** (auth → RLS → render → real
  interaction). It stays out of CI *by design*: booting the containerized backend in CI
  is slow, flaky, and burns minutes — and **a DB-backed suite must never point at prod
  or any shared remote**. The golden config enforces this: it resolves credentials from
  the *running local stack* at config-load time and **fails fast** ("run `supabase
  start`") rather than ever falling back to a remote or dummy DB.
- Two **separate config files** (not one config with projects) so CI can never
  accidentally pick up the DB suite; the smoke config additionally `testIgnore`s the
  golden directory.
- New browser jobs enter CI **non-required until proven stable** — a flaky browser run
  must not wedge `main`. Promote deliberately (merge-then-require, docs/LESSONS.md).

---

## Unit/component conventions

- Colocated `*.test.ts(x)` next to source; runner `include` scoped to `src/**` so it
  never collides with e2e (Playwright) or server-runtime code (Deno).
- `globals: false` — import test APIs explicitly; strict TS then needs no ambient types.
- jest-dom matchers + RTL `cleanup()` wired once in a setup file.
- Component tests mock the data hooks; **an env-validating module that throws at import
  is a test trap** — mock above it. If a test ever needs env values, use **non-JWT
  dummies** (the PreToolUse hook blocks writing `eyJ…`-shaped strings — by design).
- Magic constants (scoring weights, thresholds, style tiers) live in pure lib functions
  **pinned by boundary tests**, so a value change is a reviewed diff, not drift.

---

## The golden-path harness (the blueprint)

Every mechanism below transfers to any stack; the Supabase specifics are examples.

**Seeded auth via a setup project (not globalSetup).**
A fixed test user is created **out-of-band, idempotently** via the backend admin API
(match ONLY the specific "already registered" signal as success — swallowing every 4xx
hides real failures). A Playwright *setup project* (guarantees the dev server is up)
then drives the **real sign-in form** and saves `storageState` to a gitignored path —
driving the real form captures whatever storage shape the auth SDK uses; no hand-rolled
token JSON.

**Deterministic reset at superuser level.**
Per-test wipe deletes the test user's rows via a direct superuser connection — it must
bypass RLS *and* any append-only grants (app-level clients structurally can't clean an
append-only table). Table list is a hardcoded constant. The auth user row stays intact
so the persisted session remains valid. Forgetting one user-scoped table surfaces as a
second-run failure — add every new table to the wipe list.

**Serialized by contract, not hope.**
One shared test user + DB state ⇒ `workers: 1`, `fullyParallel: false`, retries 0 —
and a **runtime guard in the fixture** that throws if a CLI `--workers` override sneaks
in. Locale + timezone pinned (`en-US`/UTC). A UTC-midnight straddle guard sleeps past
midnight (extending the test timeout first) so day-keyed state can't flake once in a
blue moon.

**Semantic selectors survive restyles.**
Roles + accessible names + placeholders for anything semantic; `data-testid` only for
canvas-like surfaces with no semantics; assertions on `aria-current`/`aria-pressed`
state. Keep markup semantic (one `<nav>` across layouts) so the same helpers drive
desktop and mobile. Coordinates, when unavoidable, are viewport-independent fractions.

**Mock every paid/external API — deterministically.**
AI endpoints are route-mocked per spec with canned JSON and a canned **SSE stream**
(same wire format the server emits: `data: {json}\n\n`). Three details that bit:
- Answer OPTIONS preflights in mocks, and include every header the client actually
  sends (e.g. `x-client-info`) or the preflight rejects before the POST fires.
- Register a **catch-all escape detector first** (later-registered routes win), abort +
  record anything unmocked, and end specs with `expect(escapes()).toEqual([])` — the
  zero-real-spend proof.
- Index mock payloads by call order and **clamp to the last entry** — panels refetch
  more times than specs care to enumerate.

**Exclusive resources are named, not discovered.**
The golden suite is EXCLUSIVE across parallel sessions: one fixed test user, one dev
port. Smoke and golden servers get **different fixed ports** so they never collide;
extra manual dev servers take a third port. Before running the suite, confirm no other
session is mid-run (docs/COLLABORATION.md — serialized-resources list).

**Growth rule:** every feature PR grows the golden suite alongside the feature. One
"harness-proving" spec may keep its mechanics inline and annotated; everything else
uses the shared helpers.

---

## Workflows are code, and one of their failures is silent

> The design rule this section is one instance of lives in
> `docs/PIPELINE-CONTRACT.md` §13: *absence is not failure*. This section is about a
> failure GitHub reports silently; §13 is about the components that report silently on
> their own. Same symptom — a green run that did nothing — from opposite directions.

Every other failure in this document is loud: a red job, a failing assertion, an
annotation on the diff. **`startup_failure` is not.** When GitHub cannot build a run's
job graph, the run produces *no jobs, no API annotations and no check run*. The message
exists only on the run's HTML page. A PR's checks list shows nothing wrong — the
workflow simply appears not to have run, which is indistinguishable from a workflow
whose trigger didn't match. Nobody goes looking for a check that was never supposed to
be there.

The commonest cause in this kit's shape is the caller ⇄ callee permission cap. GitHub's
rule is that *"the `GITHUB_TOKEN` permissions passed from the caller workflow can be
only downgraded (not elevated) by the called workflow"* — so a job doing
`uses: ./.github/workflows/x.yml` while holding less than `x.yml` declares does not get
a quietly-narrowed token. The run refuses to start. That is exactly how
`pipeline-review.yml` shipped: a workflow-level `contents: read` meant `actions: none`,
the callee declared `actions: read`, and every review run died before its first job.

**The rule: the caller/callee contract is checked statically, on every PR.**
`scripts/check_workflow_calls.py` reads both files and verifies the permission cap, the
required inputs, the input types and the required secrets, for every local `uses: ./…`
in `.github/workflows/` and `templates/workflows/`. It runs in the kit's **Kit checks**
job and in the app template's **Provenance scan** job, needs no credentials, and works
in a repo where the pipeline is inert. Add a call site, and the check covers it the same
day.

### Why *not* a required activation smoke test

The obvious alternative — "after bootstrap, dispatch each workflow once and assert the
run reached its first job" — was considered and **deliberately not made a requirement**:

- **It is one-shot, and the defect is not.** It proves a workflow started on the day
  someone ran it. The next permissions edit reintroduces the bug, in silence, and no
  ritual fires. The static check runs on the PR that would cause it.
- **It detects after shipping; the gate detects at review.** A smoke test's earliest
  possible signal is on a live repo with credentials, i.e. after the change has landed
  somewhere. Everything it would catch here is decidable from two YAML files.
- **A manual step that only a human on a live repo can perform will decay** — and this
  defect is itself the proof that undetected things decay. Adding a ritual whose lapse
  is as invisible as the bug is not a control.
- **It is also not free**: dispatching pipeline workflows costs real sessions and real
  tracker writes.

What *is* worth keeping is the one-time **activation check** in the bootstrap runbook —
after `git mv`-ing the workflow templates into `.github/workflows/`, open the Actions
tab once and confirm each activated workflow has a run that produced jobs. It costs a
minute, catches the residue the static check cannot see (a trigger that never matches, a
missing secret at the org level), and it is a runbook line, not a gate. **No contract
amendment**: `docs/PIPELINE-CONTRACT.md` freezes shared *formats*, and this is a check,
not a format.

**Known limit, stated rather than implied.** The check verifies each hop independently;
a chain A → B → C is not verified transitively, because B's cap is A's grant and no
single hop declares that. The kit has no such chain today.

**Asked again, and the answer held.** A later sweep found four more components reporting
success while doing nothing, and re-opened the question: would an activation smoke test
have caught the `startup_failure`? It would — and it still is not worth requiring, for
the four reasons above, none of which the new evidence touched. Worse, a smoke test is
itself a component that can pass by doing nothing: a dispatch that never fires, a
credential that never resolves, an assertion that never runs all report green. Buying
one silent failure with another is not a trade. The general rule those five instances
share — *a component that can legitimately do nothing must distinguish "nothing to do"
from "could not do it", and must say which* — is `docs/PIPELINE-CONTRACT.md` §13, and it
constrains the next workflow at the point it is written rather than after it ships.

---

## A selftest leaves nothing behind

> KIT-450. On 4 Nov 2026 the owner's Mac froze when its disk ran
> out. The kit's own selftests had left 2.8 GB of folders in TMPDIR, and TMPDIR clears only
> at a restart. Sessions run these batteries many times a day, in many worktrees at once.

A leak never shows in a battery's own output. The battery passes and a folder stays. So a
check has to look afterwards.

**The rule: a battery keeps every temp folder inside one run folder, and removes that
folder in code however it ends** — a pass, a failure, Ctrl-C, or a timeout's SIGTERM.

- Wrap the whole battery at its `--selftest` entry: `return contained(selftest,
  "<name>-selftest-run-")`, from `scripts/scratch_run.py`. Every `tempfile` call the battery
  makes, and every child it starts, lands inside the run folder, and a SIGTERM becomes a
  clean exit. Every battery in the kit that makes a temp folder runs this way.
- A `with tempfile.TemporaryDirectory()` alone is not enough. It covers a failure and
  Ctrl-C, but a SIGTERM ends Python without running it.
- Never a bare `tempfile.mkdtemp()` that the battery's last line removes. A run that fails
  or is stopped never reaches that line. The hook battery did exactly this, and a session's
  two-minute Bash timeout left thousands of its sandboxes on the owner's Mac.

**The check.** `npm run check:temp-leaks` (`scripts/check_temp_leaks.py`) runs every
`test:*` battery once, one at a time, each with its own empty TMPDIR. It fails on:

- anything left in that TMPDIR;
- a process the battery left running (the check stops it);
- a new untracked file in the checkout;
- in CI, a new entry in /tmp. On a person's machine other sessions write there, so it is
  listed, not counted.

It removes what it finds, so running it never adds to the pile. A battery past its timeout
gets Ctrl-C first, so its own `finally` runs, then SIGTERM, then SIGKILL. A battery that
fails or times out fails the check too: it has not shown that it cleans up.

**A SIGTERM is checked on its own.** `python3 scripts/check_temp_leaks.py --sigterm 1` runs
every battery again and sends each one SIGTERM one second in, with nothing gentler first,
to its whole process group. That is how a session's Bash timeout ends a run. Anything left
then fails, and so does a battery that does not end within 30 seconds of the signal. The
slowest battery (the Stage E installer's) ends in 0.1 to 0.2 s on a Mac at five signal times,
and in 0.1 s in each of five runs with ten busy loops running beside it (17 Nov 2026). That does
not reproduce the runner; on 13 Nov 2026 a busy hosted runner once took 15.1 s against the old limit of 15 (KIT-755),
so the limit is twice that worst case.
The **Temp-leak sweeps** job runs both passes, beside **Kit checks** (KIT-617), each in two shards: `check_temp_leaks.py --shard sweeps/N` runs one shard's share (KIT-945).

**On a push, only the batteries whose own script it changed.** `--changed-since REF` picks them, and a
battery with a new or changed command. It picks all of them when a sweep tool changed
(`check_temp_leaks.py`, `scratch_run.py`, `check_ci_shards.py`) or when the change cannot be read. When it
picks none it says so and passes. **Nightly temp-leak sweeps** (`nightly-sweeps.yml`) runs them all once
a night, and a leak through a shared module shows there. `check_ci_shards.py --verify` fails when that night
run loses its schedule, a shard, or runs only changed batteries. Why: in the month before 25 Dec 2026 the
sweeps went red 17 times, always together with Kit checks and never alone.

**A new selftest needs a `test:*` script in package.json.** The check runs only what
package.json lists.

---

## Job limits and what to do near one

CI's jobs each have their own `timeout-minutes`. A run that hits the limit is cancelled, and a
cancelled run reads as red CI although nothing failed. Each job should finish with at least five
minutes to spare.

On 20 Nov 2026 three jobs were at their limits: Kit checks took 14m25s of 15, Temp-leak sweeps
took 15m32s of 20, and the Python 3.9 job took 28m31s and 29m38s of 30, then was cancelled at the
limit on two PRs. Every new battery added time. KIT-945 split each into parallel shard jobs and a
fan-in job that keeps the old name (next section).

| Job | Limit | Required to merge | Before (20 Nov) | Measured now |
| --- | --- | --- | --- | --- |
| Kit checks (fan-in) | 5 minutes | yes | one job, 14m25s of 15 | under 10 seconds |
| Kit checks shard 1/3, 2/3, 3/3 | 15 minutes | through the fan-in | | 3.4 to 4.9 minutes (three runs, slowest 4.9) |
| Temp-leak sweeps (fan-in) | 5 minutes | yes, since 12 Nov 2026 | one job, 15m32s of 20 | under 15 seconds |
| Temp-leak sweeps shard 1/2, 2/2 | 20 minutes | through the fan-in | | the changed batteries only; with all of them 5.5 minutes (shard 1) and 7.8 to 8.0 minutes (shard 2), three runs |
| Nightly temp-leak sweeps shard 1/2, 2/2 | 20 minutes | no, runs at night | | the same as all of them above |
| Kit checks (newest image, not required) shard 1/2, 2/2 | 20 minutes | no, runs once a week | | one job until 25 Dec 2026, cut off at 20 minutes in three of its last six runs |
| Provenance scan | 10 minutes | yes | under a minute | under a minute |
| Kit checks (Python 3.9, the Mac's) (fan-in) | 5 minutes | no | one job, 28m31s and 29m38s of 30, then cancelled | under 15 seconds |
| Kit checks (Python 3.9, the Mac's) shard 1/2, 2/2 | 60 minutes | no | | about 40 minutes each on an Intel Mac (30 Dec 2026: 33 and 35 with one battery each cut off); 20 on an Apple-chip one |

## How the batteries are split (KIT-945)

Each of the three long jobs is several parallel shard jobs plus one **fan-in job** that keeps the
old name. Branch protection requires "Kit checks", "Provenance scan", "Hooks change guard" and
"Temp-leak sweeps" by name, so those names are the fan-in jobs. The shards are named
"... shard N/M" and are never required themselves.

| Family | Shards | Who owns the list | What fails when a battery is missing or doubled |
| --- | --- | --- | --- |
| Kit checks | `kit-checks-1` to `-3` in `ci.yml`: their steps are the list | the workflow | `scripts/check_ci_covers_tests.py`: a `test:*` battery run by no shard job, or by two, fails |
| Temp-leak sweeps | `temp-leak-sweeps-shards`, a matrix of 2 | `scripts/check_ci_shards.py` (`SWEEPS`) | `check_ci_shards.py --verify` |
| Kit checks (Python 3.9, the Mac's) | `mac-python-shards`, a matrix of 2 | `scripts/check_ci_shards.py` (`MAC`) | `check_ci_shards.py --verify` |

**A new battery** needs its `test:*` script, a step in exactly one `kit-checks-N` job (the shortest
one), and a name in exactly one list of `SWEEPS` and of `MAC` in `scripts/check_ci_shards.py`. A battery
that is in no list is a red check (`npm run test:ci-shards`), not a silent skip. The lists were
balanced on measured times; rebalance them when a shard's measured time drifts from the others.

**A fan-in job runs `if: always()` and fails unless every shard's result is `success`.** When a
needed job fails, GitHub skips the jobs that depend on it, and a skipped required check can read as
a pass. `python3 scripts/check_ci_shards.py fan-in --expect <ids>` fails on a failed, skipped, cancelled
or missing shard, and on a shard nobody listed. `check_ci_shards.py --verify` fails when a workflow's
fan-in loses its name, its `if: always()`, a shard in `needs` or in `--expect`, or when a matrix's
shard list differs from the lists. A new shard job needs a line in all of those, so it cannot be
forgotten.

**Which runs are whole.** Kit checks runs every battery on every push. The other two families run whole once
a night (`nightly-sweeps.yml`, `ci-mac-python.yml`), and on a push only the changed batteries are swept.

**Why the sweeps have their own job (KIT-617).** They ran as the last steps of Kit checks and
took about 7.5 minutes together (6.5 and 1), which put Kit checks at 12.6 to 14.4 minutes against 15. Now they
run beside the selftests, and since KIT-945 in two shards.

**The job is a required check.** The owner added it on 12 Nov 2026 (KIT-699), so a leak blocks
the merge. A job that is not required only turns the PR red. A copy of the kit adds it the same
way: the owner runs this once, after the PR that adds the job has merged and the job has
reported on that copy's main (a context that has never reported wedges every open PR):

```bash
gh api -X POST repos/braedensc/claude-project-kit/branches/main/protection/required_status_checks/contexts -f 'contexts[]=Temp-leak sweeps'
```

That adds one context and keeps the others. It assumes classic branch protection, which the
kit's `main` uses today. If the rules live in a ruleset instead, add the check there.
A session never changes branch protection.

**When a run comes within three minutes of its limit.**

1. Read the step times in the run (`gh run view <id> --json jobs`). Find the slowest steps.
2. Move work to a new job before raising a limit. A job's limit is a ceiling for one runner.
3. Raise a limit only with a comment beside it that says what was measured.
4. Never add a battery to a job that is already within three minutes of its limit.

Good: a new job beside the others, its limit set from three measured runs.
Not that: a limit raised until the cancelling stops.

---

## Which Python each job runs (KIT-653)

Every job and hook on the owner's Mac runs Apple's `/usr/bin/python3`, which is 3.9.6.
Code that is fine on a newer Python can break there, so one job runs on it once a night, and the
sweeps of a push run its changed batteries on 3.9 before the merge.

| Job | Runner | Python |
| --- | --- | --- |
| Kit checks | `ubuntu-24.04` | the runner's own, 3.12 |
| Temp-leak sweeps (changed batteries) | `ubuntu-24.04` | 3.9, from `setup-python` |
| Nightly temp-leak sweeps | `ubuntu-24.04` | the runner's own, 3.12 |
| CI on the newest image (weekly) | `ubuntu-latest` | the newest 3.x |
| Kit checks (Python 3.9, the Mac's) (nightly) | `macos-15-intel` | `/usr/bin/python3`, 3.9.x |
| Install proof (a clean Mac) | `macos-15` | `/usr/bin/python3`, 3.9.x |
| The Mac | the owner's | `/usr/bin/python3`, 3.9.6 |

The Python 3.9 job (`.github/workflows/ci-mac-python.yml`) puts a `python3` link to
`/usr/bin/python3` first on the PATH, then fails unless `python3 -V` says 3.9 and matches
`/usr/bin/python3 -V`. It is two shard jobs. Shard 1 byte-compiles every tracked `.py`; every shard then
runs its share of the batteries with `check_temp_leaks.py --shard mac/N` (the hook battery and the others,
one at a time in each shard). Shard 1 also runs the **direct checks**:
the scripts Kit checks runs bare over the real tree (runner pin, agent trigger, standard-library,
workflow calls, placeholders, session brief, schemas, delivery config, alert pages, the parts list) and the
JSON/YAML parse, through `python3 scripts/check_direct_checks.py --run`. That script holds the list.
Kit checks keeps its own named steps and runs `--verify`, which fails when its direct steps and
the list differ (`npm run test:direct-checks`).

It runs **once a night on main**, by hand (`gh workflow run ci-mac-python.yml`), and on a pull request
that changes the workflow itself. It was on every push until 25 Dec 2026: in the month before, 41 of
its 56 finished runs were red, 24 of them because GitHub had no Mac to give, and it took about 70% of CI's
machine time. Since 30 Dec 2026 it runs on an Intel Mac, because GitHub runs out of the Apple-chip ones:
half as fast, so a battery there has 30 minutes, not 15. It is **not a required context** and must not become one: a required check that never
starts on a PR holds that PR forever. If a shard nears its limit, add a shard or rebalance
the lists in `scripts/check_ci_shards.py`; do not trim batteries.

macOS minutes are free on a public repository. A private copy of the kit is billed for them at
a high rate (a multiple of the Linux rate), so check the plan before copying this workflow there.

---

## Moving the runner pin

Every workflow here runs on a pinned image (`runs-on: ubuntu-24.04`), because on 3-4 Nov 2026
GitHub moved `ubuntu-latest` to a newer image with a newer Python and every open PR went red at
once, though none had changed anything the broken tests cover (KIT-429). An image upgrade is now
a choice made in a PR:

1. Watch **CI on the newest image** (`.github/workflows/ci-newest-image.yml`). It runs the hook
   battery and every selftest on `ubuntu-latest` and the newest Python, once a week and by hand
   (`gh workflow run ci-newest-image.yml`). It is not a required check and never runs on a pull request, so it cannot mark one
   red; a failing run stays red on its own workflow, where failed-run notices reach someone.
2. When it is green on two runs, move the pin in one PR: replace `ubuntu-24.04` with
   the new image name in `.github/workflows/` and `templates/workflows/` (`grep -rn
   'ubuntu-24.04' .github templates`), and fix whatever the newer Python or tools broke. The PR's
   own Kit checks, now on the new image, are the proof.
3. `python3 scripts/check_runner_pin.py` fails any `-latest` runner outside the newest-image
   workflow, so a new workflow cannot quietly bring the problem back.

## The one command on a clean Mac (KIT-745)

The job **Install proof (a clean Mac)** (`.github/workflows/install-proof.yml`) runs
`scripts/pipeline_install.py --check` on a hosted `macos-15` machine that has never seen the kit,
with `HOME` set to a new empty folder. It runs by hand and on a pull request that touches the
install script, `pipeline_ask.py`, the parts list, its schema or the workflow itself. It is **not a
required context**, so a failure turns the PR red without blocking the merge, and it must stay that
way while it runs only on those paths: a required check that never starts on a PR touching none of
them would hold that PR forever. It holds and uses no secret.

**What it proves.**

- Each run records the image (`sw_vers`, `/usr/bin/python3 -V`, `xcode-select -p`), so the log says what "clean" meant.
- The look exits 10 (a Mac with no host has things waiting on a person), prints one line for every
  part in `pipeline-parts.json` or names it on the "No check of their own" line, reads no part
  that is not set up as "up to date", and ends with a list that names every part still waiting.
- The look changes nothing. Six places are listed with sha256 hashes before and after and must be
  identical, and `git status --porcelain --ignored` must stay empty: the empty home,
  `/Library/LaunchDaemons`, `/Library/LaunchAgents`, `/etc/claude-pipeline`, and the runner's real
  `~/Library/LaunchAgents` and `~/.claude`. The empty home covers a command that obeys `HOME`; the
  two real places cover one that reaches the real home by another route, and are where a per-user
  background job and the user-scope skills would land. The rest of a runner's real home changes by
  itself, so listing it would be noise.
- The three refusals hold: an agent marker exits 3, root exits 2, and no terminal exits 2, each
  printing only its refusal.
- Nothing the job's commands printed has a token shape. Every `run` step tees its stdout and
  stderr into one folder, and the last step scans it for GitHub, Slack, Anthropic and AWS key
  prefixes and a PEM header (the exact list is `scan_tokens` in the workflow). That is a subset of
  the repo's secret scan, applied to what the job printed; the runner's own lines (the echoed
  scripts, the checkout action's log) are not in it.
- Each check is shown to fail. The job plants a file in the empty home, in the real `~/.claude`
  and in the checkout, and a token of every shape the scan knows; and the checks that read text
  must refuse five broken copies of the look's output and a refusal with one line too many, for
  the right reason. A green run is never a check that compared nothing.

**The "Only you can do these" list.** A clean Mac never prints it: every part with a check is off,
so no waiting part's own output names a card, and the command prints that list only for a card.
The job accepts what is printed instead, one "`<name>` is waiting on you" line for each part that
waits, and requires it to name every one of them. The `host` part has no installer, but the
command looks for a host itself (the pipeline's account and its lane marker). A clean Mac has none,
so the host must read "waiting on you" and the list must open with "Build this first." and name
`docs/HOST.md`; a fifth broken copy that drops that line must be refused (KIT-756).

First measured 13 Nov 2026: macOS 15.8.2 (image `macos-15-arm64` 20261104.0514.1), `/usr/bin/python3`
3.9.6, the developer tools of Xcode 16.4, passwordless `sudo`. The job ran in 14 seconds, after
waiting 10 minutes for a macOS runner. A short macOS pool can also fail a run before any step
starts: on that day one run waited 15 minutes and ended with "The job was not acquired by Runner
of type hosted even after multiple attempts". That says nothing about the install; re-run the job.

**What it does not prove.** A host: the account, session runner and public address do not exist on
a runner. Real services: no tracker, code host or chat product, and no key for any of them. Real
passwords: it only looks, and a hosted runner's `sudo` asks for none. A person at a terminal: the
first screen, the consent page and the questions never run. And a Mac without the developer tools,
since the image has them.

**Moving its image pin.** In one PR, change `runs-on: macos-15` in `install-proof.yml` and
`runs-on: macos-15-intel` in `ci-mac-python.yml` to the same new macOS version. The nightly job stays on
an Intel image as long as GitHub runs out of Apple-chip Macs (the reason is in its workflow).
`python3 scripts/check_runner_pin.py` fails any `-latest` label. The PR's own run on the new
image is the proof: read the macOS version, `/usr/bin/python3 -V` and developer-tools lines of its
"What clean means" step, and say in the PR if any of them changed, since that Python is the one the
owner's Mac runs.
If the counts or the listings then fail, that is a finding about the image or the command; do not
loosen the check to pass.

## Standard library only

`python3 scripts/check_stdlib_only.py` reads every tracked `.py` file and fails on an import that
is neither the standard library nor a kit module it can really import (a tracked file in its own
folder, or one in a folder named in `IMPORT_PATH`; a same-named file elsewhere does not count),
naming the file, line and module. The few
exceptions are the `ALLOWED` list in the script, each with a reason; an entry matching no import
fails too. Its standard-library list is one constant, so Python 3.9 and 3.12 agree; the selftest
fails when the running Python knows a module the constant lacks (add it). `npm run
test:stdlib-only` runs the selftest, `npm run lint:stdlib-only` the real check.

## The repository has the labels and variables its workflows rely on (KIT-692)

Some workflows assume state that lives in GitHub, not in the tree: the `hooks-change` label has to
exist before a guarded PR can pass, and the alert workflows page `ALERT_PAGE_TO`. A repository
without them looks configured until the first guarded PR or the first alert.

`npm run check:repo-setup` reads the repository (GET calls through `gh api`, creating nothing)
and names each missing label and each missing page-recipient variable, with the command for you
to run. A page variable counts as missing only when the repository owner is an organization, and
then it counts as present at the repository or the organization level; for a person it says
"not required" and why, and reads no variables. Reading Actions variables needs admin rights on
the repository: without them it says COULD NOT CHECK and exits 2, never a pass. CI cannot run it
(the job's token cannot read variables), so the owner runs it after setting up a repository, a
copy of the kit included. The tables of names are at the top of `scripts/check_repo_setup.py`;
its selftest (`npm run test:repo-setup`) uses a stub GitHub and checks that each name is still
used by the file that relies on it.

Good: you run `npm run check:repo-setup` on a new copy and create what it lists.
Not: you find the missing label when the first guarded PR will not go green.

## One pass at a time (KIT-681)

The review poller, the notifier, the bounce driver and the Stage E installer take one lock for a
pass that writes anything, and the queue's starter takes it around each ledger row. The lock is
`scripts/pipeline_pass_lock.py`, one file in the job's own state folder. A second pass started
while the first runs does nothing, says "already running", and exits with the job's own declined
code (3 for the three jobs, 6 for the installer). It never waits. A dry run writes nothing, so it
takes no lock. `npm run test:pass-lock` tests the helper; each job's own selftest has its
two-at-once case.

Good: you start a pass by hand while the scheduled one runs, and it says it did nothing.
Not: both passes run and a review is posted twice.

## Installers refuse to run as root (KIT-693)

An installer run as root writes files owned by root in the owner's or the role account's folders,
and later passes cannot read or replace them. Every installer refuses at its entry, before it reads
its conf, with the one message in `scripts/pipeline_root_guard.py` and exit 3 (the installer that
already used another exit code for this keeps it). A step that needs root asks for it itself,
once, with a reason; none starts as root. `npm run test:root-guard` runs each installer as root
(the uid stubbed) from an empty folder and checks it refuses and leaves the folder empty. A new
installer calls `refusal()` and is added to the list there.

Good: you run the installer in your own terminal and it asks for your password when a step needs it.
Not: you run it with `sudo` and find root-owned files in your home later.

## Every test script has a CI step (KIT-620)

`python3 scripts/check_ci_covers_tests.py` lists each `test:*` script in `package.json` and fails,
naming it, when no step in a Kit checks job (any job but the leak sweeps) runs its command, arguments included. The sweeps run
every battery, so they would hide a missing step. A script left out on purpose goes in `ALLOWED` in
the script with a one-line reason; an entry that is covered anyway, or names no script, fails too.
`npm run test:ci-covers` runs the selftest, `npm run lint:ci-covers` the real check.

Good: you add `test:foo` and a `python3 scripts/foo.py --selftest` step in the same PR.
Not: you add `test:foo` and rely on the leak sweeps to run it.

## What CI never does

- Never runs the DB-backed suite.
- Never receives real keys for tests — dummy env only.
- Never points any test at production. Prod verification is a **deliberate, scripted
  smoke after deploy** (reachability + auth + CORS), not a test suite.

---

## Evaluating AI/prompt surfaces

If the app has prompts, they're code — test them like code. Process rules distilled
from a production eval harness and its de-rot arc:

- **Prompt changes get measured, not eyeballed:** run the eval suite against a
  git-native baseline and compare — "the output looks better" is not a review.
- **Judge rubrics enumerate FAIL conditions only, with a default-pass judge.**
  Rubrics that grade quality (score warmth, count flourishes) are flaky; rubrics
  that name concrete failure conditions are stable.
- **Pin fixture clocks.** Date-relative fixtures rot silently as real time passes.
- **Dedicated non-prod eval API key** (e.g. `EVAL_ANTHROPIC_API_KEY`), and the
  harness hard-refuses any non-local backend — an eval run must never touch prod
  data or spend against the prod key.
- **Load that key for one command, from the macOS Keychain — never export it from a
  shell profile.** Every Claude session inherits the shell's environment, so an
  exported key sits in every session, subagent and `claude -p` it starts, where a
  steered session could read it. Store it once (the `-w` with no value prompts you;
  nothing lands in shell history), then read it only for the eval run:

  ```sh
  security add-generic-password -s eval-anthropic-key -a "$USER" -w
  EVAL_ANTHROPIC_API_KEY="$(security find-generic-password -s eval-anthropic-key -w)" npm run eval
  ```

  Good: the variable is set for that one process and gone when it ends.
  Not that: `export EVAL_ANTHROPIC_API_KEY=…` in `~/.zshrc`. Open a fresh terminal and
  `env | grep -c EVAL_` prints `0`.
- **Evals rot alongside the prompts they pin:** when prompts churn, schedule a
  de-rot pass over the suite in the same arc, not "someday".
