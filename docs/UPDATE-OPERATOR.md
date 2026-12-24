# Review and update — what the pipeline needs updated, and how to update it

Added 2026-10-10 (KIT-238). The pipeline is built from parts that each move on their own:
- the dispatcher, and the Claude Code bundled inside it;
- Homebrew's Claude Code, which the conflict waker and terminal sessions use;
- the front door and the tunnel;
- `gh` and `git`;
- this kit.

Nothing used to update any of them, or say that one was behind. On the reference machine
the dispatcher was three releases behind, and its bundled Claude Code could not run the
newest model. `scripts/pipeline_update.py` is the one place that says what is behind, and
it walks you through updating it.

## What it checks, and what it does not yet

`review` is read-only. It asks for no password, so you, a session or a scheduled job can
run it at any time:

```bash
python3 scripts/pipeline_update.py review
```

One row per component. Each row is in one of these states:

| State | Meaning |
|---|---|
| `CURRENT` | installed equals the target |
| `BEHIND` | the row prints the exact line that updates it |
| `RESTART` | a running daemon's newer version is installed, but its process started before that, so it still runs the old binary. The row prints the restart line |
| `AHEAD` | installed is newer than a version you pinned |
| `UNKNOWN` | it could not be measured. **This is not current** |
| `ABSENT` | not configured, or not installed here |

The components it checks:
- **The dispatcher.** The version its own `/version` route reports, against the package
  registry's latest, or against `DISPATCHER_VERSION` if you pinned one. A dispatcher that
  does not answer is `UNKNOWN`: it may be down.
- **Homebrew casks and formulae** you list. The target is Homebrew's version including its
  packaging revision, so `2.56.0_1` is current against `2.56.0` revision 1. A formula that a
  launchd job runs (the front door, the tunnel) gets an update line that also restarts the
  job onto the new binary. When the version is current, the job's process is checked too:
  if it started before that version was installed, the row is `RESTART`. If the job is not
  running at all, the row is `UNKNOWN`. `launchctl print` and `ps` need no password.
- **The kit checkout** against its origin's default branch. On a pipeline machine, point
  it at the checkout the hooks run from (KIT-214).

**Not checked yet.** Every review prints this list, so a short table never reads as the
whole machine:
- the role account's Node;
- the Xcode command-line tools behind `/usr/bin/python3`;
- macOS (KIT-229);
- the role account's kit clones and the user-scope skills. `scripts/pipeline_install.py`
  moves those.
- each served repository's vendored contract (`/sync-kit`);
- the kit's npm dev dependencies and pinned GitHub Action versions;
- credential expiry (KIT-60, KIT-143).

Exit codes, per contract §13:
- **0:** all current.
- **10:** something is behind, or a daemon needs a restart.
- **4:** something could not be measured. This one wins over 10, because "could not
  check" must never look like "nothing to do".
- **2:** the conf is missing or wrong.

## Updating the dispatcher

A person runs this, in a terminal:

```bash
python3 scripts/pipeline_update.py update dispatcher --dry-run   # what it would do
python3 scripts/pipeline_update.py update dispatcher
```

It refuses in an agent environment. A session that stops the dispatcher that runs it is
exactly what the refusal is for. Then it works in order, and stops at the first problem:

1. **Reads the installed and target versions.** Already current means done.
2. **Pre-flight, read-only.** Every name in `DISPATCHER_FORBIDDEN_ENV` must be absent from
   the dispatcher's env file. Only names are read, never values. No token store may sit
   beside it either. Each of these changes what a newer dispatcher does at start-up. A hit
   stops here with nothing changed.
3. **Shows the plan.** It says whether a session is running, then waits for you to type
   `yes`.
4. **Keeps a rollback copy** of the installed package in the role account's home.
5. **`DISPATCHER_SENTRY=off`:** adds `CYRUS_SENTRY_DISABLED=1` to the env file, if it is absent.
6. **Stops the dispatcher**, and waits until launchd has really let go of it. Starting into a
   job launchd still holds is what returns `Bootstrap failed: 5: Input/output error`.
7. **Installs the target version** as the role account.
8. **Starts it.** It retries only that launchd error, then waits for `/version` to answer with
   the target.
9. **Records the result** in `~/.pipeline-update/ledger.jsonl`, and prints what to re-check.

**If anything fails after the stop,** a banner says what state the dispatcher is in:
stopped, running but silent, or running the wrong version. It also prints the exact
commands to start it or roll it back. It never rolls back by itself: a rollback starts
nothing, and that choice is yours.

**Re-check after every dispatcher update.** Each of these was measured against the old
version:
- `python3 scripts/pipeline_stage_e_setup.py verify`, and `card CK-7` for the reviewer's
  tool list;
- `python3 scripts/pipeline_chat_lane_setup.py verify`;
- `python3 scripts/pipeline_install.py`. A new dispatcher version invalidates the idea
  gate's probe signature, so planning stops until this re-signs it.

Then delegate one small ticket, and confirm its session's model in the dispatcher's log.

**Read the release first.** Pin `DISPATCHER_VERSION` to a version someone has compared
against the running one. The 0.2.69 → 0.2.73 comparison (KIT-235) found:
- a new tool that reads any session;
- parent sessions now resumed automatically;
- the chat lane's tracker token refreshed before every session.

None of these show up as a version number.

**If you run the chat lane, give the chat app `groups:read` before any upgrade past
0.2.73** (KIT-287): run `python3 scripts/pipeline_chat_lane_setup.py card CK-C7`.
Without it, the 0.2.74 prerelease drops every message from the chat lane's private
channel, and nothing says why. The update does not check this for you. It cannot read
the app's scopes, so its plan says this before it asks for your yes, in a dry run too,
whenever the target is past 0.2.73 (KIT-288).

Good: `BEFORE YOU SAY YES: if you run the chat lane, its Slack app needs the groups:read
scope first.` Run card CK-C7, then the update.
Not: saying yes first. The tech lead goes quiet, and nothing says why.

## Updating the rest

The review prints the line for each:
- `brew upgrade …`;
- `brew upgrade … && sudo launchctl kickstart -k system/<label>` for a running daemon;
- `python3 scripts/pipeline_install.py` for the kit.

Restarting the front door or the tunnel drops webhooks for a few seconds, and the tracker
retries them. Avoid a blanket `brew upgrade`: it restarts nothing, so a running daemon
keeps its old binary until something restarts it.

## Settings

`cp update.conf.example update.conf`. Every key is described in the example:
- the dispatcher's three keys are the same values as in `stage-e.conf`;
- every section is optional;
- no key holds a credential;
- a value with a credential's shape is refused.

## The health watch

`scripts/pipeline_watch.py` runs one pass of the checks below, by default every hour, as a
LaunchAgent under your login. It tells you when the answer **changes**: once when a problem
appears, once more when it clears. Added 2026-10-10 (KIT-236). The defect that started it,
KIT-214, broke every desktop session's guards for six days and told no one.

| Kind | Fires when |
|---|---|
| `hooks` | the Stop hook recorded, in the last 24 hours, that it could not tell which worktree a session ran in (`.claude/.stop-pr-nag/session-*__root-unresolved` in each `HOOK_CHECKOUTS` checkout). It clears 24 hours after the last such record |
| `updates` | a dispatcher row of `review` is `BEHIND`, or a Homebrew row is `BEHIND`, needs a `RESTART`, or is `UNKNOWN`. A dispatcher that cannot be measured makes `updates` `UNKNOWN`: an update stops it, and that must not clear the alert. The kit checkout is listed but never fires: it moves with every merge. A review that finds nothing wrong is reused for 20 hours; one that finds something is re-measured every pass, so a fix clears within the hour |
| `release` | a dispatcher release is newer than the version `DISPATCHER_VERSION` pins |
| `dispatcher` | the dispatcher has not answered `/version` on this machine for two passes |
| `front-door` | `PUBLIC_STATUS_URL` has not answered 200 for two passes while the internet answers |
| `disk` | free space on `/` is under `DISK_FLOOR_GB` |
| `temp` | your account's temp space holds more than `TEMP_CEILING_GB` (default 10): Claude Code's per-session scratch, `/tmp/claude-<uid>`, and your own `TMPDIR`, together. The alert names the three largest folders. A session's scratch folder is safe to remove once that session has ended, and a restart clears both. A count that cannot run, or runs past 60 seconds under the line, is `UNKNOWN`. Added 2026-11-04 (KIT-461): on 4 Nov the scratch held 49.5 GB before the disk ran out |
| `conflict-waker` | the conflict waker's heartbeat, in `CONFLICT_WAKER_STATE_DIR`, has not changed for an hour, reports `problems` or `error`, or was never written, for two passes. Empty: no waker is watched, and every pass says so. It reaches Slack only, never GitHub (KIT-339) |
| `waker-sandbox` | Claude Code no longer holds the conflict waker's fix session (KIT-829). Where `CONFLICT_WAKER_STATE_DIR` is set, one short session on the small model, started the way the waker starts one, must have a write outside its worktree refused by the sandbox and a write inside land, and, where the settings deny a named folder outside the worktree, a read of a planted fake there refused (where they deny none, it says no read was judged). It runs the waker's own `claude` and script, as its heartbeat names them. It runs after every Claude Code update and once a day, and again each pass while its last answer was not `held`. Each run costs a few cents. A failure fires at once, naming the version. A check that cannot run is `UNKNOWN`, never ok. A waker from before this names neither, so until it is updated the job's own `claude` and checkout are used, and the finding says so. Run `install` again once after this kind arrived, so the job's PATH has `claude`. It reaches Slack only, never GitHub |
| `watcher-page` | the watcher's page job's heartbeat, in `WATCHER_PAGE_HEARTBEAT_FILE`, is older than `WATCHER_PAGE_MAX_AGE_MINUTES` (default 120), unreadable, in another shape or missing, or says a page could not be sent and by which route, for two passes. Empty: it is not watched, and every pass says so. It reaches Slack only, never GitHub (KIT-549) |
| `push-connection` | the bridge's push-connection job's heartbeat, in `PUSH_HEARTBEAT_FILE` (KIT-561, only with `PUSH_MODE=yes` in bridge.conf), is older than ten minutes, unreadable, in another shape or missing, says the job is not connected to Slack, or shows nothing heard from Slack for five minutes, for two passes. Empty: it is not watched, and every pass says so. It reaches Slack only, never GitHub: the bridge's once-a-minute pass still answers a DM, only not at once |
| `queue`, `morning`, `sweep` | the queue's pass in the bridge (`QUEUE_HEARTBEAT_FILE`: `queue-heartbeat.json` in the bridge's state folder), the morning job (`MORNING_HEARTBEAT_FILE`: `morning-heartbeat.json` beside the day plan) or the sweep (`SWEEP_HEARTBEAT_FILE`: the file the sweep's own config names as `heartbeat_file`) has not written its heartbeat for the limit in `QUEUE_`, `MORNING_` or `SWEEP_HEARTBEAT_MAX_AGE_MINUTES` (default 60, 60 and 180; each 5 to 10080; raise it if you set that job's interval longer), or it is unreadable, in another shape or missing, for two passes. Empty: that job is off here, and the row says "off", not "stopped". Each reaches Slack only, never GitHub (KIT-689). **Where the settings come from (KIT-782):** you do not write the three `*_HEARTBEAT_FILE` lines. The watcher's installer copies each job's heartbeat with its read-only copier (`QUEUE_HEARTBEAT`, `MORNING_HEARTBEAT` and `SWEEP_HEARTBEAT` in `watcher.conf`: the queue's is `queue-heartbeat.json` in the bridge's state folder, the morning job's is `morning-heartbeat.json` beside its day plan, the sweep's is the `heartbeat.json` its installer puts beside `sweep.json`), and the one command, `python3 scripts/pipeline_install.py`, lists the three lines on its consent page and sets them to the copies. It keeps every other byte of `update.conf`. It reads `watcher.conf` in the kit folder (not the one in another folder you may have installed the watcher from), and it writes the lines from that file alone: run the watcher's installer first, so the copies exist, or the row says the job has not checked in until the copier runs. Run again it changes nothing; a job left out of `watcher.conf` is written as off. A copy that is missing or old is never read as healthy: the row says the job has not checked in. Good: one command, and `queue` says "checking in". Not that: you edit three paths by hand and a typo leaves a job unwatched. The file is a small copy of the job's pass, so point the conf at one this account can read. Only that the job ran is judged, not what it found |
| `writer-key` | the session writer's key (KIT-933), as the runner's own word on it says (`WRITER_KEY_STATUS_FILE`: the copy of `writer-key.json` in the runner's store). It fires when the key could not be read or renewed, answers as another user, has not answered as the session writer for three hours, or (a key the runner renews) ends within six hours. It also fires when the runner has said nothing for three hours. Two passes running, Slack only, never GitHub. The words are the runner's own fixed ones: nothing the file says is repeated but its times. **Where the setting comes from:** as for the three heartbeats, the watcher's copier copies the file (`WRITER_KEY_STATUS` in `watcher.conf`), and the one command sets this line to the copy. Empty: not watched. What a person does when it fires: docs/RUNNER.md, "The writer's key" |
| `runner-incidents` | the runner's incidents (KIT-957): each time the runner stopped a run at a limit, could not measure one, held starts at its floor or lost its writer's key, it told the incident once, in plain words, in `incidents.json` in its store (`RUNNER_INCIDENTS_FILE`: a copy of it this account can read). The kind fires once for each new incident, in the runner's own words, and the next pass is ok unless another came. The first pass raises only the incidents still open, so a long cleared history is not raised as news. A copy that could not be made, cannot be read, or is in another shape fires on the second pass and says so: it is never read as no incidents. A copy that is not there is none only where the copier says the runner has not written the file yet. Slack only, never GitHub. **Where the setting comes from:** the watcher's copier copies `incidents.json` out of the runner's store (`RUNNER_INCIDENTS` in `watcher.conf`, docs/WATCHER.md), and the one command writes `RUNNER_INCIDENTS_FILE` with the copy's path, shown first and written only after your yes. Empty: not watched. What a person does when it fires: read the incident, then see docs/RUNNER.md |
| `chat-cap` | the chat limit's trips (KIT-941): each time the cap held messages to a chat, it wrote a trip to `chat-cap-trips.json` in the bridge's state folder (`CHAT_CAP_TRIPS_FILE`: a copy of it this account can read). The kind fires once for each trip, in words that name the chat and say how many messages were held, and the next pass is ok unless another trip came. A trip file that cannot be read, or is in another shape, fires on the second pass and says so: it is never read as no trips. A copy that is not there is read as none only where the watcher's copier says, in its status beside the copy, that the cap has not written the file yet (it writes it at the first trip). A copy the copier refused or could not make, no status, or an old one is said, never read as none. Slack only, never GitHub. **Where the setting comes from:** the watcher's copier copies the file out of the bridge's state folder (`CHAT_CAP_TRIPS` in `watcher.conf`, docs/WATCHER.md), and the one command writes `CHAT_CAP_TRIPS_FILE` with the copy's path, shown first and written only after your yes (a path you typed by hand is replaced the same way, only when `watcher.conf` names the record). Empty: not watched. What a person does when it fires: look at what was sending to that chat, then see docs/BRIDGE-OPERATOR.md, "the chat limit" |
| `credentials` | a date you wrote in `CREDENTIAL_EXPIRIES` is within `CREDENTIAL_WARN_DAYS` (default 30) of today, or past. Empty: no dates are watched, and every pass says so. Upkeep like `updates`: a GitHub issue, never a Slack page (KIT-579) |
| `memory` | less than `MEMORY_FREE_FLOOR_PCT` (default 10) of memory is free, or more than `SWAP_CEILING_GB` (default 4) of swap is used, on two passes in a row, so one brief spike says nothing. Read from macOS's own `memory_pressure` and `sysctl vm.swapusage`, without sudo; a reading that cannot be taken is `UNKNOWN`. A concern, not an outage: it is listed as advisory, opens no GitHub issue and pages nobody; the stand-up says one line about it (KIT-609). The watch also keeps each day's lowest free memory and most swap, for the sprint review |
| `burn` | the weekly window's use, projected to its reset from the use so far and the time left, reaches `BURN_WEEK_PCT` (default 90), or the 5-hour window is at `BURN_FIVE_HOUR_PCT` (default 90). It reads only the usage job's file, `BURN_USAGE_FILE`; a figure it cannot read, or a file more than two hours old, is `UNKNOWN`, never zero. In the first 12 hours of a week it does not project (too little to say). Advisory like `memory` (KIT-609). Empty: not watched, and every pass says so |
| `notifier` | the notifier's heartbeat, in `NOTIFIER_HEARTBEAT_FILE`, is an hour old, unreadable, in another shape or missing, for two passes. Empty: it is not watched, and every pass says so (KIT-286) |
| `monitor` | the same, for the heartbeat monitor's own heartbeat in `MONITOR_HEARTBEAT_FILE` (KIT-286). Nothing else reads it |

**The watcher's page job (KIT-549).** Name its `page-heartbeat.json` in `WATCHER_PAGE_HEARTBEAT_FILE`, a
file your account can read, and set `WATCHER_PAGE_MAX_AGE_MINUTES` to a little more than twice the job's
interval. This kind reaches Slack only; it opens no GitHub issue.

Good: `watcher-page OK checking in, and every page went`.
Not: `WATCHER_PAGE_HEARTBEAT_FILE is not set` once the page job is installed, which means it is not
watched; or a line that names a route, such as `could not send a page by slack`, which means a page you
should have had did not reach you by that route. Run `scripts/pipeline_watcher_page.py check`.

**The credentials' dates (KIT-579).** Three credentials end after about a year and nothing warns
you: the dispatcher's subscription token, the GitHub token Stage E publishes with, and the domain
registration. No API says a token's own end date, so you write each date down once, in `update.conf`:

```
CREDENTIAL_EXPIRIES=dispatcher-token:2027-07-27,stage-e-github-token:2027-09-08,domain:2027-08-01
CREDENTIAL_WARN_DAYS=30
```

- **Names and dates only.** A name is short, lower case, letters, digits and dashes. Never paste a token
  here. A value that does not fit is refused, and the refusal does not repeat it.
- **Where each date comes from.** The dispatcher token: the mint date in the comment above it in the role
  account's `.env`, plus one year. The GitHub token: its expiry on GitHub's token settings page. The domain:
  your registrar's renewal date. The Linear key `stage-e-poller` does not expire, so it has no row.
- **The warning starts `CREDENTIAL_WARN_DAYS` ahead** (14 at least). The issue opens once, adds a comment when a
  second credential comes due, and closes when no date is inside the warning. After you rotate a credential, change its date. Copy the new `pipeline-alert.yml` into `ALERT_REPO`
  first (`credentials`, since 2026-11-10): the workflow refuses a kind it does not list.
- **What it cannot do.** It trusts the date you wrote. A token minted on another day than you wrote, or a
  date never updated, is not seen; a token revoked early is seen only when something fails.

Good: `credentials OK none expires within 30 days; the next is dispatcher-token on 2027-07-27`.
Not: `CREDENTIAL_EXPIRIES is not set` once you hold a year-long token, which means nothing is watching it.

- **List the dates.** `python3 scripts/pipeline_watch.py --conf update.conf dates` prints one row per stored key: its
  name, what it is, the date on record or `missing`, the days left, and where to read the date. It asks nothing and
  writes nothing. Exit 0 all set; 10 a date is missing or due; 4 a file could not be read.
  Good: `gh-tok  ...  2027-05-06  240  ...` and exit 0.
  Not that: a row that says `missing` for a key that ends in a year, which means nothing watches it.
- **Record new dates.** `printf 'gh-tok:2027-05-06\n' | python3 scripts/pipeline_watch.py --conf update.conf dates --apply`
  changes only the `CREDENTIAL_EXPIRIES` line, then reads the file back. Run it yourself: it refuses inside a Claude
  session. Exit 0 written; 2 a bad line (named by number), nothing written; 1 the write failed; 3 refused.
  Good: `WRITTEN: 1 date(s) in CREDENTIAL_EXPIRIES; every other line is as it was.`
  Not that: a token pasted as a line. It is refused by line number, and the text is never printed.
- **The one command asks for these.** `python3 scripts/pipeline_install.py` asks for each missing end date, lists the answers on its consent page, and writes them through `dates --apply` after you type `yes`.

**The two clerks (KIT-286).** The notifier cannot page about itself, and nothing scheduled read the
monitor's own heartbeat. So each is a kind here, and each opens a GitHub issue, since Slack is what a
dead notifier cannot reach. Each file must be one **your account can read**, and the role account's state
folder is not by default: point the key at a copy a person or a job keeps fresh. A copy that stops being
refreshed reads as a stale clerk. Copy the new `pipeline-alert.yml` into `ALERT_REPO` first: the workflow
refuses a kind it does not list.

**What `temp` cannot see.** The watch runs as you. The dispatcher's account keeps its own
scratch and its own `TMPDIR`, which your account cannot read, so they are not counted. The
disk kind still catches the total.

A single bad pass never fires a liveness kind. With no internet, `front-door` is `UNKNOWN`,
not an outage: a laptop in a background wake has no network. `UNKNOWN` never pages and never
clears an alert.

**Where it tells you.**
- **GitHub:** a changed kind dispatches `ALERT_WORKFLOW` in `ALERT_REPO`, which must be a
  **private** repo, because alert text carries machine state. That workflow
  (`templates/workflows/pipeline-alert.yml`) opens or closes one issue per kind as
  `github-actions[bot]` and @mentions `ALERT_PAGE_TO`. The watch then finds that run and
  waits for it. A run that failed is not recorded as sent, so the next pass sends again.
  The workflow refuses a kind it does not list, so when the kit adds a kind, copy the new
  template into `ALERT_REPO` (for `temp`: since 2026-11-04). Until you do, that kind still
  reaches Slack, and every pass says its GitHub send failed.
- **Slack:** each pass writes `HEALTH_STATUS_FILE`, world-readable, for the heartbeat
  monitor to read and page through the notifier. Only outage kinds page: `hooks`,
  `dispatcher`, `front-door`, `disk`, `temp`, `conflict-waker`, `waker-sandbox`, `notifier`, `monitor`.
  `conflict-waker` and `waker-sandbox` open no GitHub issue: the alert workflow knows a fixed list of
  kinds, and the monitor watches the waker for Slack because its own account cannot read your home. `updates` and `release` are upkeep. They open their
  GitHub issue but never reach Slack, so a Slack ping always means something is broken. The
  status file lists them under `advisory` (owner decision, 2026-10-27, KIT-264).
- Either one empty is OFF, and every pass says so.

The job cannot report its own death. The heartbeat monitor pages when the status file
stops changing.

**Asking the tech lead.** Every alert says where the full findings are: the status file. The
Slack tech lead runs as the dispatcher's account, which can read that file. Once the chat
lane's rules name the file (KIT-226, not merged), ask it in the channel to explain an alert.
Anything that needs `sudo`, `launchctl` or an installer it prints for you; it never runs it.

**Install it**, once, in your own terminal:

```bash
python3 scripts/pipeline_watch.py run --dry-run    # what it would say, sending nothing
python3 scripts/pipeline_watch.py install          # shows a pass that sends nothing, then asks for yes
python3 scripts/pipeline_watch.py status           # the last pass, per kind
```

**The one command checks it too** (`python3 scripts/pipeline_install.py`, step 3f) when this Mac has an `update.conf`.
Its line says whether the job is installed and current, not what a pass finds: run `pipeline_watch.py run --dry-run`
or `status` for that.

- **In Manual,** it looks, and changes nothing, at whether the job file is there, names this kit, this settings file
  and this interval, and is held by launchd. If not, it asks, then runs the `install` above, which still shows its dry
  pass and asks for its own `yes`. It looks again after, and a job it did not see loaded reads "could not be
  measured", never "updated".
- **In Automatic (KIT-869),** it runs `check`, then `apply` with your consent piped in, when a row is work. Neither
  asks anything, and neither needs your Mac password: the job is yours, in your own login.

| Command | What it is |
|---|---|
| `check` | for a program: two rows, `job` (the file names this kit, this settings file and this interval, and its `PATH` starts with `NODE_BIN_DIR` when `update.conf` sets one) and `enable` (launchd holds the job, running that command). Changes nothing, records nothing, asks nothing. Prints one JSON document on stdout; its words go to stderr |
| `apply` | for a program, after your consent: its answers come through a pipe, and it asks nothing. It writes the job file, and loads the job itself, under its ceiling. A person types `install` instead |

**`apply` reads its answers from a pipe on stdin:**

```json
{"schema": "watch-answers/1", "consent": "yes"}
```

- **A pipe only.** A terminal, a file or an argument is refused. A session could write a file, and every process can
  read an argument.
- **Anything but `"consent": "yes"`** changes nothing and exits 10.
- **It refuses** as root, and in an agent environment before it reads its stdin.

**The first-pass ceiling.** `pipeline-parts.json` gives this part a ceiling: the most alerts its first pass may raise
with nobody reading the number first. It is 3. An alert is one GitHub issue the pass would open or close, and one
Slack page when its status file would read `problem`. `apply` counts them with a pass that sends and writes nothing.

- **At or below the ceiling,** it enables and loads the job, then asks launchd whether it holds this command.
- **Above it,** the job stays installed, disabled and off. The end line says, for example,
  `left off: its first pass would raise 4 alerts, above its ceiling of 3`. Read the pass it printed, clear what you
  can, then run `install` yourself, or let the next Automatic run count again.
- **A ceiling it cannot read** also leaves the job off, and reads "could not be measured".

**A job file written while the job is off is disabled** in the same step, so your next login cannot start it.
launchd loads every file in `~/Library/LaunchAgents` at login unless its label is disabled. `install` enables the label
before it loads, so it switches on a job that `apply` left off.

**A job you stopped stays stopped.** A job that has run here before (its log, `~/.pipeline-update/watch.log`, is
there) and is not loaded now was stopped on purpose. `apply` never switches it back on, and the end line says so.
Run `install` to switch it on yourself.

`install` and `apply` refuse in an agent environment. A job file either one writes records the `brew`, `gh`,
`npm` and `git` directories your shell has now in the job's `PATH`, after `NODE_BIN_DIR` when `update.conf` sets
it (`docs/SETTINGS.md`, "The jobs' Node"). `apply` rewrites the file only when it names another kit, settings file
or interval, or its `PATH` does not start with `NODE_BIN_DIR`; it then loads the job again, because launchd keeps
the `PATH` it loaded. Re-run `install` after moving any of the tools. A "no" changes nothing: a job already loaded
keeps running.

## What is not proven

- `update dispatcher` against the live dispatcher. The battery drives a scripted launchd
  and npm; the first real run is the 0.2.69 → 0.2.73 upgrade (KIT-235).
- That `brew info`'s index is fresh. Homebrew refreshes it on its own schedule, so a
  just-released version can read as current for a while (no ticket yet).
- The health watch end to end on a real machine: a GitHub issue opened and closed by a live
  run, and the Slack page through the heartbeat monitor reading the status file (KIT-218).
- That `apply`'s launchctl calls work in a real login's domain. The battery drives a launchd
  that keeps state: disable, enable, load, reload, and a load it refuses. No live `apply` has
  run yet (KIT-869).
- That 3 is the right ceiling. It is a first choice, with no measurement behind it. A Mac with
  more problems at once leaves the health check off until you look (KIT-869).
- That a log means the job ran. launchd writes it when the job runs; a log you delete makes a
  job you stopped look like one never on, and `apply` may then switch it on (KIT-869).
- That a `front-door` probe from this machine sees what the tracker's webhooks see. Both go
  through the same public name, but the tracker connects from elsewhere (no ticket yet).
