#!/usr/bin/env python3
"""Notifier installer — the human-action notifier, activated with one command, run until it stops asking.

    python3 scripts/pipeline_notifier_setup.py run --dry-run    # read it first
    python3 scripts/pipeline_notifier_setup.py run              # a person's: changes, never loads

    python3 scripts/pipeline_notifier_setup.py check            # a program's: rows, asks nothing
    <answers> | python3 scripts/pipeline_notifier_setup.py apply   # a program's, after the consent

Same contract as the Stage E installer (scripts/pipeline_stage_e_setup.py), whose exit codes,
step outcomes, runner, ledger shape, placeholder list and plist shape it imports rather than
copies: one command, run repeatedly, idempotent. When it reaches something only a person can
do it stops, prints a numbered CHECKPOINT CARD, and exits 10. Do that one thing and run the
same command again: it checks your work and carries on.

WHAT IT BUILDS, AS THE DISPATCHER'S ROLE ACCOUNT, BESIDE AN EXISTING STAGE E INSTALL

    <ENV_FILE>          one line added or replaced: <CHAT_TOKEN_ENV>=xoxb-…, mode 600.
                        Every other line in the file is kept, one holding a NUL byte
                        included; a store that lost the tracker key's line fails.
    <NOTIFIER_CONFIG>   the notifier's JSON config, mode 600. Env var NAMES and ids only.
    /Library/LaunchDaemons/<JOB_LABEL>.plist
                        one system LaunchDaemon running `pipeline_notify_local.py run
                        --config <NOTIFIER_CONFIG>` every INTERVAL_SECONDS. Loading it is the
                        moment real pings start. `run` never loads it: that is card CK-N3.
                        `apply` loads it itself, after the consent, when its first pass would
                        send at most its ceiling of messages (KIT-850). While the job is off
                        its label is DISABLED, so a restart cannot start it.

It needs Stage E first: the role account, its clone of this kit, and its env file holding the
tracker key. It creates none of them.

THE STEPS, IN ORDER — each reports exactly one outcome from the Stage E vocabulary

    preflight    the conf, the role account's home, the notifier's own --selftest run from
                 THIS checkout, and the notifier in the role account's clone: every file the
                 job runs, byte for byte this checkout's (sha256, read as that account). The
                 clone's HEAD may differ; the files the notifier runs may not
    slack-app    CK-N1: a Slack app for the notifier alone, and a PRIVATE channel. With
                 DM_USER_IDS set there is neither (KIT-296): pages go to each person's
                 direct message through the tech lead's Slack app, and this row passes with a note
    credentials  the Slack token in the role account's env file — its shape measured in that
                 account's shell, its value never read into this process. With WRITER=yes
                 (KIT-297), the writer's token by name only: the Slack bridge installer's
                 writer-token step writes it, and this installer never asks for it
    labels       agent:blocked and agent:needs-human resolved by exact name, every team key
                 resolved, and `self` — for the planning marks' author (EXECUTOR_ACTOR_IDS)
                 and the heartbeat monitor's (MONITOR_ACTOR_IDS, KIT-156), the bounce
                 driver's (BOUNCE_ACTOR_IDS, KIT-225) and the finding job's
                 (FINDING_ACTOR_IDS, KIT-243)
    config       the notifier's config, composed and passed through the notifier's OWN
                 loader before anything is written. The writer's keys are composed only with
                 WRITER=yes, so a conf without it composes the same config as before
    job          the LaunchDaemon plist, installed and not loaded — and never over another
                 job's plist, whatever JOB_LABEL says. Written while the job is off, its label
                 is disabled in the same step, so a restart cannot start it (KIT-850)
    dry-run      the notifier run once as the role account with --dry-run, through the job's
                 own shell command, so the env-file sourcing is exercised
    enable       CK-N3: under `run`, you load it. Under `apply`, a job never on before is
                 switched on here when the rehearsal's count of messages is at or below the
                 ceiling, and left off and disabled above it; a job that was on and is not
                 loaded now was paused by a person, and is never switched back on. Loaded,
                 this measures three things, not one — that launchd has it, that what launchd
                 holds is THIS plist, and that the loaded job's own passes are getting through
    first-ping   CK-N4: one throwaway escalation watched end to end
    handover     what is on, what is off, and what is not proven — each with a ticket id.
                 The daemon-health page is measured at BOTH ends: this notifier's config, and
                 the heartbeat monitor's, which is READ as the role account and never
                 written — the Stage E installer owns that file whole. So is the
                 ready-to-merge page (KIT-225), against the bounce driver's config. It
                 also says who a page that needs a person @mentions (KIT-281)

SUBCOMMANDS

    run                 do everything possible; stop at the first card
    run --dry-run       the same pass with apply OFF: measures, names what would change,
                        changes nothing, and asks for nothing
    status              replays the ledger from disk. It probes nothing
    verify              re-measures EVERY step, never stops early, changes nothing, writes
                        nothing (not even the ledger), asks for no credential, and never raises
    card <CK-id>        print a checkpoint card, at any time, with or without a conf. Without
                        one that loaded, it shows the example values and its header says why:
                        not found, or found and rejected, with the first problem.
                        `card CK-N5` is printed ONLY this way — no step raises it, nothing is
                        signed on it: is the job alive, and how to pause and resume it
    attest <A-id> --initials YOUR-INITIALS --note "..."
                        record something no computer can check. YOUR-INITIALS is a placeholder
                        and is refused as typed
    check               for a program (KIT-850): every step measured as `apply` would see it,
                        nothing changed or recorded, and NOTHING ASKED — no password, no token,
                        no initials, no terminal needed. Without a live administrator session
                        its root rows say NOT MEASURED. Prints ONE JSON document of rows on
                        stdout; every human word goes to stderr
    apply               for a program, after the person's consent (KIT-850): one answers
                        document on stdin, through a PIPE — never a terminal, a file or an
                        argument — `{"schema": "notifier-answers/1", "consent": "yes"}`, and
                        optionally the chat token as "token". Anything but consent "yes" changes
                        and records nothing and exits 10. It asks nothing, the Mac password
                        included: the caller holds the administrator session first. It stops at
                        the first step only a person can clear and names its card without
                        printing it. Prints the same JSON document as `check`
    --selftest          offline battery; every transport stubbed

  THE FIRST-PASS CEILING (KIT-850). `pipeline-parts.json` gives this installer's part a ceiling:
  the most messages a first pass may send with nobody reading the number first. `apply` counts
  the rehearsal's WOULD SEND lines in the same pass. At or below the ceiling it enables and loads
  the job, then waits one whole pass for the job's own first heartbeat. Above it — or with a
  rehearsal that declined something, or no ceiling it can read — the job stays installed,
  disabled and off, and the row (and the JSON's `left_off`) says why in one line.

  The commands they print for you to run next — a card's lines, a key hand-off, a remedy, the
  command to run again — name this file as you reached it and repeat the --conf and --state
  you gave.

EXIT CODES — the Stage E installer's own numbers (contract §13)

    0   DONE / ALREADY-DONE
    1   FAILED — a step ran and failed; the failure is named
    2   USAGE or CONFIG — nothing was attempted
    3   REFUSED — an agent environment asked for a mutating action
    4   UNKNOWN — a step could not measure itself. Not a pass and not a failure: it blocks
    5   NO ADMINISTRATOR ACCESS — `sudo` absent or declined, so nothing was attempted
    10  BLOCKED-ON-HUMAN — a card is printed (or, for `verify` and a dry run, work is
        outstanding)

THE AGENT-ENVIRONMENT POLICY — the Stage E installer's, stated here in full

  The markers are `pipeline_dispatch_local.AGENT_ENV_MARKERS`, IMPORTED, never copied, and a
  marker set to the empty string counts as set.

  * REFUSED under a model, with no override flag: `run` without --dry-run, `apply`, and
    `attest`. A session that installs its own supervision — or signs a person's sign-off — is
    the thing the refusal exists to prevent. The refusal happens before the conf is read, and
    for `apply` before its standard input is read.
  * ALLOWED under a model: `run --dry-run`, `check`, `verify`, `status`, `card`.
  * Under a model NOTHING IS ACQUIRED OR ASKED FOR: no administrator password, no credential
    prompt.
  * Under a model NOTHING NEEDING THE ROLE ACCOUNT OR ROOT IS ATTEMPTED. Every such measurement
    is reported NOT MEASURED — an UNKNOWN row, exit 4, naming what was not looked at and why —
    never DONE and never FAILED.
  * Under a model NO TRACKER REQUEST IS MADE, with any key. The Stage E installer learned this
    the hard way: a model-run `verify` once read the owner's key and made eight authenticated
    requests with it.
  * Under a model NOTHING IS WRITTEN, the ledger included. An agent's measurement is mostly
    NOT MEASURED rows by construction; recording it would make `status` report an installed
    machine as unmeasured.
  * TAMPER-EVIDENT, NOT TAMPER-PROOF. The markers are environment variables and a session's
    shell can unset its own. That stops the accident and makes the deliberate act visible; it
    is not a boundary. The boundaries are the self-protected PreToolUse hook and the role
    account's file permissions.

WHAT IT NEVER DOES

  It never merges, approves or enables auto-merge. It never writes a label, moves a ticket,
  creates a ticket or posts a comment: its tracker transport sends read queries only, to one
  fixed HTTPS endpoint, and refuses a redirect, which would carry the key wherever it named.
  It never creates a label — a missing one is a failure naming the setup that creates it.
  `run` never loads the job; only `apply` does, in one function, after the consent. It never
  switches a paused job back on. It never reads the Slack token out of the env file: the
  token's length and shape are judged inside the role account's shell, which prints a verdict.
  A token typed at the hidden prompt, or carried in `apply`'s answers, goes to that shell on
  stdin, never argv, and is never printed or recorded. `--selftest` asserts all of this
  against this file's own source.

THE LEDGER

  `~/.notifier-setup/state.json` under YOUR home (directory 700, file 600): step outcomes, the
  ids the labels step resolved, and your sign-offs. Never a credential. `run`, `apply` and a
  person's `run --dry-run` record into it; `verify`, `check`, an `apply` without consent and
  anything under a model record nothing. `status` replays it in a fresh process.

TWO SIGN-OFFS ARE BOUND TO WHAT THEY SIGNED

  A-PRIVATE-CHANNEL records the channel id in the conf when it was signed; change the channel
  and CK-N1 comes back. A-FIRST-PING records the config the job ran under; change the config
  and CK-N4 comes back. A sign-off that outlives the thing it vouched for vouches for nothing.
  With DM_USER_IDS set there is no channel, so A-PRIVATE-CHANNEL is neither asked for nor
  accepted.
"""
import argparse
import atexit
import getpass
import hashlib
import json
import os
import plistlib
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape as _xml_escape

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# The refusal markers are the local dispatcher's. A copied tuple is a tuple that drifts, and a
# detector that drifts stops detecting — so a failed import is fatal on purpose.
from pipeline_dispatch_local import AGENT_ENV_MARKERS  # noqa: E402
# One exit-code table, one outcome vocabulary, one runner, one ledger shape, one placeholder
# list and one plist shape: the Stage E installer's.
import pipeline_stage_e_setup as se  # noqa: E402
# The notifier itself — its loader validates the composed config before anything is written,
# and its own redaction and shape scan run over everything this file prints or records.
import pipeline_heartbeat_monitor as hbm  # noqa: E402  (KIT-330: a beat aged in awake time)
import pipeline_notify_local as notify  # noqa: E402
# The writer's own rules and defaults (KIT-297): the model name it accepts, and the default
# names this conf starts from. Imported after the notifier, which it imports at its top.
import pipeline_voice as voice  # noqa: E402

SCHEMA = "notifier-setup/1"
DEFAULT_STATE_HOME = "~/.notifier-setup"
DEFAULT_CONF = "notifier.conf"
LINEAR_API = se.LINEAR_API

EX_OK, EX_FAILED, EX_USAGE, EX_REFUSED, EX_UNKNOWN, EX_NOPRIV, EX_BLOCKED = (
    se.EX_OK, se.EX_FAILED, se.EX_USAGE, se.EX_REFUSED, se.EX_UNKNOWN, se.EX_NOPRIV,
    se.EX_BLOCKED)
DONE, ALREADY_DONE, BLOCKED, FAILED, UNKNOWN, SKIPPED, WOULD_CHANGE = (
    se.DONE, se.ALREADY_DONE, se.BLOCKED, se.FAILED, se.UNKNOWN, se.SKIPPED, se.WOULD_CHANGE)
SetupError, Blocked, Unknown, Refusal, NoPrivilege = (
    se.SetupError, se.Blocked, se.Unknown, se.Refusal, se.NoPrivilege)
say, warn = se.say, se.warn

NOTIFIER_SCRIPT = "pipeline_notify_local.py"
# The two lifecycle labels the notifier applies, read out of its own marks table.
LABEL_KEYS = tuple(sorted({m["label"] for m in notify.MARKS.values() if m["label"]}))
EXECUTOR_SELF = "self"
# MONITOR_ACTOR_IDS=off: the daemon-health page is left OFF, by name (KIT-156).
MONITOR_OFF = "off"
# The heartbeat monitor's config, where the Stage E installer's `heartbeat-monitor` step writes
# it, in the SAME role account's home. This installer reads it for the handover and never
# writes it: that step compares the file whole and rewrites it, so anything written here would
# be reverted on its next run.
MONITOR_CONFIG_PATH = "~/.stage-e/" + se.MONITOR_CONFIG
MONITOR_WATCH_JOB = se.NOTIFIER_WATCH_JOB
# The monitor's own defaults for the two keys the handover reads when the file omits them.
MONITOR_DEFAULT_KEY_ENV = "STAGE_E_LINEAR_API_KEY"
MONITOR_DEFAULT_STATE_DIR = "~/.stage-e/state"
# The bounce driver's config, where the Stage E installer's `config` step writes it, in the same
# home. Read for the ready-to-merge handover line (KIT-225), never written, for the same reason.
# The driver's own default for its key's name, and the poller's spelling of that key, which the
# driver also reads. The selftest pins all three against the driver.
BOUNCE_CONFIG_PATH = "~/.stage-e/config.json"
BOUNCE_DEFAULT_KEY_ENV = "LINEAR_OWNER_API_KEY"
BOUNCE_KEY_ENV_ALIAS = "linear_key_env"
# The finding job's config, as the Stage E installer writes it, and the key it falls back to.
FINDING_CONFIG_PATH = "~/.stage-e/finding/poller.json"
FINDING_DEFAULT_KEY_ENV = "STAGE_E_LINEAR_API_KEY"
# The name the dispatcher's own Slack lane reads out of the dispatcher's environment — which is
# copied into every session. The notifier's token may never live under it (owner, 2026-09-17).
DISPATCHER_CHAT_TOKEN_ENV = "SLACK_BOT_TOKEN"
# The name the Slack bridge's installer stores its own token under (its SLACK_TOKEN_ENV
# default). With DM_USER_IDS set the pages go through the bridge's app, so CHAT_TOKEN_ENV
# names this (KIT-296). The selftest pins it against the bridge installer.
BRIDGE_CHAT_TOKEN_ENV = "BRIDGE_SLACK_BOT_TOKEN"
TOKEN_PREFIX = "xoxb-"
TOKEN_MIN_LEN = 20
_TOKEN_RE = re.compile(r"^xoxb-[A-Za-z0-9-]+$")
# The notifier's exit vocabulary, read from the notifier: 0 ran, 3 ran and declined something.
DRY_RUN_OK = (notify.EXIT_OK, notify.EXIT_DECLINED)
LOG_NAME = "notifier.log"
A_PRIVATE = "A-PRIVATE-CHANNEL"
A_FIRST_PING = "A-FIRST-PING"
NOTE_CONFIG = "config_sha256"
NOTE_DRY_RUN = "dry_run"
# KIT-850: set once the job has been on — switched on by `apply`, or seen loaded and passing.
# A job that was on and is not loaded now was paused by a person, and `apply` leaves it so.
NOTE_SWITCHED_ON = "switched_on"

# --------------------------------------------------------------------------- #
# KIT-850: the two commands a program calls. `check` measures and asks nothing; `apply` takes
# its answers through a pipe, after the person's consent, and asks nothing either. Both print
# one JSON document on stdout, and every human word on stderr.
# --------------------------------------------------------------------------- #
MACHINE_COMMANDS = ("check", "apply")
ROWS_SCHEMA = "notifier-setup-rows/1"
ANSWERS_SCHEMA = "notifier-answers/1"
ANSWERS_KEYS = frozenset(("schema", "consent", "token"))
ANSWERS_MAX_BYTES = 64 * 1024
# The one list of parts, where this installer's first-pass ceiling is declared. Read from this
# checkout, beside the code it was reviewed with; a caller cannot pass another number in.
PARTS_LIST = os.path.join(os.path.dirname(HERE), "pipeline-parts.json")
# How often `apply` looks for the loaded job's first heartbeat, and for how long: one whole pass
# (RUN_TIMEOUT_SECONDS) and a minute more. The battery's pause does nothing, so it walks the
# same polls without the wait.
FIRST_PASS_POLL_SECONDS = 5
FIRST_PASS_SLACK_SECONDS = 60


def first_pass_ceiling(path=None, installer=None):
    """(ceiling, None), or (None, why). The ceiling of the one part whose installer is this file:
    the most messages the job's first pass may send and still be switched on with no question.
    An unreadable list, no such part, two of them, or a ceiling that is not a whole number is no
    ceiling — and no ceiling is never "no limit": `apply` then leaves the job off. Another
    installer names its own file as `installer` (the health watch's, KIT-869)."""
    path = path or PARTS_LIST
    name = os.path.basename(installer or __file__)
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as exc:
        return None, "the parts list %s could not be read (%s)" % (path, type(exc).__name__)
    parts = doc.get("parts") if isinstance(doc, dict) else None
    mine = [p for p in (parts if isinstance(parts, list) else []) if isinstance(p, dict)
            and os.path.basename(str(p.get("installer") or "")) == name]
    if len(mine) != 1:
        return None, ("the parts list names %d part(s) whose installer is %s, not one"
                      % (len(mine), name))
    ceiling = mine[0].get("ceiling")
    if not (isinstance(ceiling, int) and not isinstance(ceiling, bool) and ceiling >= 0):
        return None, "its part %r has the ceiling %r, not a whole number" % (mine[0].get("id"), ceiling)
    return ceiling, None


def read_answers(stream=None, schema=ANSWERS_SCHEMA, keys=ANSWERS_KEYS, person="run"):
    """(answers, None), or (None, why) — `apply`'s answers, from the program that called it.

    THROUGH A PIPE, AND ONLY A PIPE. A terminal would make `apply` a question. A file on standard
    input is a file a session could have written: the plant this whole design refuses. An
    argument is visible to every process on the machine, and a token among the answers would be
    too. So standard input must be a pipe, read once, to its end, and at most ANSWERS_MAX_BYTES.

    One JSON object: `schema` is ANSWERS_SCHEMA, `consent` a string, and `token`, when present,
    a string. Any other key is refused, so a misspelt answer is never silently ignored. No reason
    given here ever quotes what was read: a token may be in it. Another installer passes its own
    `schema`, its `keys` and the command a `person` types instead (the health watch's, KIT-869)."""
    stream = sys.stdin if stream is None else stream
    try:
        mode = os.fstat(stream.fileno()).st_mode
    except (OSError, ValueError, AttributeError):
        return None, "standard input could not be looked at, so no answers were read"
    if not stat.S_ISFIFO(mode):
        kind = ("a terminal" if os.isatty(stream.fileno()) else
                "a file" if stat.S_ISREG(mode) else "not a pipe")
        return None, ("standard input is %s. `apply` takes its answers through a pipe from the "
                      "program that calls it, never from a terminal, a file or an argument. A "
                      "person runs `%s` instead" % (kind, person))
    try:
        raw = stream.read(ANSWERS_MAX_BYTES + 1)
    except (OSError, ValueError, UnicodeDecodeError):
        return None, "standard input could not be read as text"
    if len(raw) > ANSWERS_MAX_BYTES:
        return None, "the answers are longer than %d bytes" % ANSWERS_MAX_BYTES
    try:
        answers = json.loads(raw)
    except ValueError:
        return None, "the answers are not one JSON document"
    if not isinstance(answers, dict):
        return None, "the answers are not a JSON object"
    unknown = sorted(k if re.match(r"^[a-z_]{1,20}$", k) else "(a key that is not a plain name)"
                     for k in answers if k not in keys)
    if unknown:
        return None, "the answers carry a key `apply` does not take: %s" % ", ".join(unknown)
    if answers.get("schema") != schema:
        return None, "the answers are not a %s document" % schema
    if not isinstance(answers.get("consent"), str):
        return None, "the answers carry no consent"
    if "token" in answers and not isinstance(answers["token"], str):
        return None, "the answers' token is not a string"
    return answers, None


# --------------------------------------------------------------------------- #
# What the job execs: the notifier, and every script in this kit it imports when it RUNS,
# transitively. Preflight checks the role account's clone carries all of them.
#
# DERIVED, NEVER LISTED. A hard-coded tuple is a tuple that goes stale the moment the notifier
# grows a lazy import — and stale in the direction that matters: preflight would pass a clone
# missing a script the notifier needs, and the drift check that was meant to catch that would
# instead turn CI red on a merge that did nothing wrong. So the list is read from the sources
# themselves, here, the same way the notifier's own imports resolve at run time.
#
# The GUARANTEE this keeps is the one the old check existed for: what preflight demands of the
# clone is exactly what the notifier imports when it runs, with nothing missed and nothing
# invented. What it no longer does is fail when that set CHANGES, because a change is not a
# defect; the selftest instead proves the derivation tracks a new import and never silently
# collapses to nothing.
# --------------------------------------------------------------------------- #
def _module_imports(path, skip_functions):
    """Every kit script imported by `path`. `skip_functions=None` means module level only;
    otherwise every function body counts except the named ones."""
    import ast
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    found = set()

    def take(node):
        if isinstance(node, ast.Import):
            found.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])

    if skip_functions is None:
        for child in tree.body:
            take(child)
    else:
        def walk(node, skipped):
            for child in ast.iter_child_nodes(node):
                now = skipped or (isinstance(child, ast.FunctionDef)
                                  and child.name in skip_functions)
                if not now:
                    take(child)
                walk(child, now)
        walk(tree, False)
    return set(m + ".py" for m in found if os.path.exists(os.path.join(HERE, m + ".py")))


# A battery's imports are not the job's: the notifier's `--selftest` reaches for modules a real
# pass never touches, and demanding them of the clone would block an install for nothing.
NOTIFIER_SELFTEST_FUNCTIONS = ("selftest", "_selftest_body", "_relay_selftest",
                               "_writer_selftest")
# What the notifier cannot run without, whatever any walk says: itself, and the shared secret
# scrub it consults on every outbound body. A derivation that returned less than this would be
# a derivation that had stopped working.
REQUIRED_FLOOR = (NOTIFIER_SCRIPT, "pipeline_review_local.py")


def runtime_closure(root=NOTIFIER_SCRIPT):
    """The kit scripts the notifier imports when it runs, transitively, as a sorted tuple.

    Unreadable sources fall back to the floor rather than to nothing: a preflight that demands
    no script at all would report a clone with nothing in it as complete."""
    try:
        closure, todo = {root}, list(_module_imports(os.path.join(HERE, root),
                                                     NOTIFIER_SELFTEST_FUNCTIONS))
        while todo:
            name = todo.pop()
            if name in closure:
                continue
            closure.add(name)
            todo.extend(_module_imports(os.path.join(HERE, name), None))
    except (OSError, SyntaxError, ValueError) as exc:             # noqa: BLE001
        warn("could not read the notifier's imports (%s) — preflight will check only %s"
             % (exc, ", ".join(REQUIRED_FLOOR)))
        return tuple(sorted(REQUIRED_FLOOR))
    return tuple(sorted(closure | set(REQUIRED_FLOOR)))


REQUIRED_SCRIPTS = runtime_closure()


# --------------------------------------------------------------------------- #
# The conf — parsed, never sourced, every error at once
# --------------------------------------------------------------------------- #
CONF_REQUIRED = ("ROLE_ACCOUNT", "ROLE_KIT_CLONE", "TEAM_KEYS", "TICKET_URL_TEMPLATE",
                 "CHAT_CHANNEL_ID", "EXECUTOR_ACTOR_IDS", "JOB_LABEL")
CONF_DEFAULTS = {
    "CHAT_TOKEN_ENV": "NOTIFIER_SLACK_BOT_TOKEN",
    "LINEAR_KEY_ENV": "STAGE_E_LINEAR_API_KEY",
    "ENV_FILE": "~/.stage-e/env",
    "NOTIFIER_CONFIG": "~/.stage-e/notifier.json",
    "STATE_DIR": "~/.stage-e/state",
    "INTERVAL_SECONDS": "300",
    "MAX_EVENTS_PER_PASS": "25",
    "CATCHUP_GAP_MINUTES": "60",          # KIT-935: an older last good pass makes ONE catch-up message
    "CHAT_CAP_MAX": "20",                 # KIT-936: the runaway stop on messages to one chat
    "CHAT_CAP_WINDOW_MINUTES": "10",
    "LOOKBACK_COMMENTS": "20",
    "RUN_TIMEOUT_SECONDS": "240",
    "CHAT_API_BASE": "https://slack.com/api",
    "DISPATCHER_ENV_FILE": "",
    "DISPATCHER_STATE_ROOT": "",
    # Who may author the heartbeat monitor's two daemon-health marks (KIT-156). `self` is the
    # tracker key's own user, which is the monitor's author when the two use one key — the
    # handover checks that they do. `off` composes no ids, and the notifier then pages on
    # those marks from nobody and says so on every pass.
    "MONITOR_ACTOR_IDS": "self",
    # Who may author the bounce driver's ready-to-merge mark (KIT-225). The driver writes it
    # under the Stage E key, so `self` is its author on a one-key deployment. `off` composes
    # no ids, and the notifier then pages on that mark from nobody and says so every pass.
    "BOUNCE_ACTOR_IDS": "self",
    # Who may author the finding job's finding-filed mark (KIT-243). The job writes it under
    # the Stage E key too, so `self` is its author on a one-key deployment.
    "FINDING_ACTOR_IDS": "self",
    # KIT-336: the review poller's state directory, whose outcome records page a review that
    # couldn't run or left files unread. Stage E's own default. `off` composes no key, and the
    # notifier then says `review records: OFF` on every pass.
    "REVIEW_STATE_DIR": "~/.stage-e/state",
    # KIT-350: the status job's file, whose open pull requests and ended sessions page what only
    # GitHub sees. The status job's own default. `off` composes no key, and the notifier then
    # says `status file: OFF` on every pass.
    "STATUS_FILE": "~/.stage-e/status/pipeline-status.json",
    # KIT-555: the acceptance poller's ledger, whose verdicts page the result of a plan's
    # acceptance check, and the look tool's record folder, where it keeps the screenshots a page
    # sends (with PAGE_IMAGES=yes). The acceptance check's own defaults. `off` composes no key,
    # and the notifier then says `acceptance pages: OFF`, or sends no screenshot, every pass.
    "ACCEPTANCE_LEDGER": "~/.stage-e/state/acceptance-ledger.json",
    "LOOK_RECORD_DIR": "~/.stage-e/look-records",
    # KIT-224: record each agent:blocked ping for the Slack bridge, which answers a member's
    # reply under it in the session's own thread. The notifier's own relay stays off.
    "BRIDGE_PINGS": "no",
    # KIT-177: the notifier's own reply relay, for a channel (not direct messages): the owner's
    # threaded reply to an agent:blocked ping becomes one comment in the session's thread. Off by
    # default, and then no relay key is composed. On, it needs the owner's Slack member id and
    # the dispatcher's agent user id, and the Slack app needs the groups:history scope.
    "REPLY_RELAY": "no",
    # KIT-920: where the relay sends an answer for a team whose runner lane is on. The runner's
    # store, and each team key's project key in the runner's settings, as `KIT=app,TOD=todo`. Both
    # empty composes no key, and every answer goes to the session's thread as before. Whether a
    # project's answers go to the runner is the runner's own `lanes.fix` for it, never set here.
    "RUNNER_STORE_DIR": "",
    "RUNNER_PROJECTS": "",
    "OWNER_CHAT_USER_ID": "",
    "DISPATCHER_AGENT_USER_ID": "",
    # KIT-281: the Slack member ids @mentioned on every page that asks a person to do
    # something. Empty mentions nobody and composes no key, so the config stays as it was.
    "MENTION_CHAT_USER_IDS": "",
    # KIT-283: the member ids of the dispatcher's chat bot (the tech lead), and of any other
    # bot no page may @mention. A mention list naming one is refused: every page that needs
    # a person would wake it, a paid model turn each time. Composes nothing.
    "CHAT_BOT_USER_IDS": "",
    # KIT-296: Slack member ids whose direct messages every page goes to, through the Slack
    # bridge's app, in place of CHAT_CHANNEL_ID. Empty keeps the channel and composes no key,
    # so the config stays as it was.
    "DM_USER_IDS": "",
    # KIT-338: end a planning-failed page in those direct messages with the line that asks
    # for a replan. Only for a Slack bridge that acts (its ACT=yes): one that only records
    # would answer that nothing moves. `no` composes no key, and the page points at the
    # ticket instead.
    "REPLAN_IN_DM": "no",
    "PAGE_IMAGES": "no",
    # KIT-297: a model with no tools writes each page's words when it is sent. `no` composes
    # no writer key, so the config stays as it was. Its token is the Slack bridge
    # installer's to write (its writer-token step), into the env file both jobs share; this
    # installer checks only that the name is there.
    "WRITER": "no",
    "WRITER_BIN": "",
    "WRITER_MODEL": voice.DEFAULTS["writer_model"],
    "WRITER_TOKEN_ENV": voice.DEFAULTS["writer_token_env"],
    # The folder that holds the jobs' `node`, first on the job's PATH (the Stage E installer's
    # NODE_DIR_KEY rule, used here and never copied). Empty: the PATH is as it was.
    "NODE_BIN_DIR": "",
}
CONF_KEYS = set(CONF_REQUIRED) | set(CONF_DEFAULTS)
# Left invalid on purpose so an unedited copy of the example cannot run.
CONF_UNEDITED = {"CHAT_CHANNEL_ID": "C0123456789",
                 "TICKET_URL_TEMPLATE": "https://linear.app/example-org/issue/{id}"}
# What a card shows when no conf is loaded: the example file's own values.
CARD_EXAMPLE = dict(CONF_DEFAULTS, ROLE_ACCOUNT="_exdispatch", ROLE_KIT_CLONE="~/.stage-e/kit",
                    TEAM_KEYS="KIT", TICKET_URL_TEMPLATE=CONF_UNEDITED["TICKET_URL_TEMPLATE"],
                    CHAT_CHANNEL_ID=CONF_UNEDITED["CHAT_CHANNEL_ID"], EXECUTOR_ACTOR_IDS="self",
                    JOB_LABEL="com.example.notifier")
ENV_NAME_KEYS = ("CHAT_TOKEN_ENV", "LINEAR_KEY_ENV", "WRITER_TOKEN_ENV")
PATH_KEYS = ("ROLE_KIT_CLONE", "ENV_FILE", "NOTIFIER_CONFIG", "STATE_DIR")
OPTIONAL_PATH_KEYS = ("DISPATCHER_ENV_FILE", "DISPATCHER_STATE_ROOT")
NUMERIC_KEYS = ("INTERVAL_SECONDS", "MAX_EVENTS_PER_PASS", "LOOKBACK_COMMENTS",
                "RUN_TIMEOUT_SECONDS", "CATCHUP_GAP_MINUTES", "CHAT_CAP_MAX",
                "CHAT_CAP_WINDOW_MINUTES")

_CONF_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_UPPER_SNAKE = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*$")
# A path this file will put inside double quotes in a shell command and inside a plist: `~/…`
# or absolute, and no character either reader gives a meaning to.
_PATH_RE = re.compile(r"^(?:~/|/)[A-Za-z0-9._/ -]*$")
_CHANNEL_RE = re.compile(r"^[CG][A-Z0-9]{8,}$")
_ACTOR_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")
# Path comparisons made before the role account's home is known expand `~` to this.
ROLE_HOME_SENTINEL = "/__role_home__"


def split_list(value):
    return se.split_list(value)


def runner_lane_from_conf(conf):
    """({} or the notifier's `runner_lane` object, problems) from RUNNER_STORE_DIR and
    RUNNER_PROJECTS (KIT-920), judged by the notifier's own rule so the two can never disagree.
    Both empty is {} and no problem; one without the other is a problem."""
    store = (conf.get("RUNNER_STORE_DIR") or "").strip()
    pairs = split_list(conf.get("RUNNER_PROJECTS"))
    if not store and not pairs:
        return {}, []
    projects = {}
    for pair in pairs:
        team, sep, project = pair.partition("=")
        if not sep or team in projects:
            return {}, ["RUNNER_PROJECTS entries are TEAM=project, each team once, got %r" % pair]
        projects[team] = project
    if not store or not projects:
        return {}, ["RUNNER_STORE_DIR and RUNNER_PROJECTS go together: set both or neither"]
    return notify.runner_lane_setting({"store_dir": store, "projects": projects})


def credential_shape(value):
    """True when a conf value carries a credential shape. Checked per token, so a label like
    `com.example.task-notifier` is not refused for containing `sk-`, and a long path segment
    is not refused as a blob."""
    for tok in re.split(r"[\s,:/@=]+", value or ""):
        if tok.startswith(se._CRED_PREFIXES):
            return True
    return any(se._BLOB_RE.match(t) for t in re.split(r"[\s,]+", value or "") if "/" not in t)


def parse_conf(text, source=DEFAULT_CONF):
    """(values, errors). Every bad line is reported, not the first."""
    values, seen, errors = {}, {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            errors.append("%s:%d: not KEY=value: %r" % (source, n, raw[:60]))
            continue
        key, val = (part.strip() for part in line.split("=", 1))
        if not _CONF_KEY_RE.match(key):
            errors.append("%s:%d: %r is not a KEY (upper-case, digits, underscore)"
                          % (source, n, key[:40]))
            continue
        if key in seen:
            errors.append("%s:%d: duplicate key %s, first set at line %d — last-wins would hide "
                          "the effective value" % (source, n, key, seen[key]))
            continue
        if key not in CONF_KEYS:
            errors.append("%s:%d: unknown key %s (see notifier.conf.example)" % (source, n, key))
            continue
        if credential_shape(val):
            errors.append("%s:%d: %s carries a CREDENTIAL SHAPE. No key in this file ever holds "
                          "one: the Slack token is typed at a hidden prompt and written to the "
                          "role account's env file. (The value is not shown.)" % (source, n, key))
            continue
        seen[key] = n
        values[key] = val
    return values, errors


def resolve_path(value, home):
    """A conf path as the role account sees it: `~/x` under `home`, anything else as written.

    REALPATH, NOT NORMPATH, and the Stage E installer's `credential_home_problem` does the same.
    `/var` is a symlink to `/private/var` on macOS, so two spellings of ONE file compare unequal
    under a lexical normalise — and the rules below, which exist to refuse writing a credential
    into the dispatcher's own file, would pass it."""
    if value.startswith("~/"):
        value = home.rstrip("/") + "/" + value[2:]
    return os.path.realpath(value)


def _under(child, parent):
    return child == parent or child.startswith(parent.rstrip("/") + "/")


def path_problems(conf, home, skip=()):
    """The path rules, against one home. Called at conf time with a sentinel home, and again in
    preflight with the real one: `~/x` against an absolute path can only be compared once the
    role account's home is known. A key named in `skip` is malformed and already reported, so
    no rule compares against it — and every rule that does not need it still runs."""
    p = dict((k, resolve_path(conf[k], home)) for k in PATH_KEYS if k not in skip)
    out = []
    if "ENV_FILE" in p and p.get("ENV_FILE") == p.get("NOTIFIER_CONFIG"):
        out.append("ENV_FILE and NOTIFIER_CONFIG are the same file (%s) — writing the config "
                   "would destroy the credentials" % conf["ENV_FILE"])
    for key in ("ENV_FILE", "NOTIFIER_CONFIG", "STATE_DIR"):
        if key in p and "ROLE_KIT_CLONE" in p and _under(p[key], p["ROLE_KIT_CLONE"]):
            out.append("%s (%s) is inside ROLE_KIT_CLONE (%s), a git working tree: a pull or a "
                       "clean can take it, and the notifier refuses a state dir inside a worktree"
                       % (key, conf[key], conf["ROLE_KIT_CLONE"]))
    denv = conf.get("DISPATCHER_ENV_FILE") or ""
    if denv and "DISPATCHER_ENV_FILE" not in skip and resolve_path(denv, home) == p.get("ENV_FILE"):
        out.append("ENV_FILE (%s) is the dispatcher's own env file (DISPATCHER_ENV_FILE). That "
                   "file is copied unscrubbed into every session, so a token in it is a token "
                   "every session holds" % conf["ENV_FILE"])
    root = conf.get("DISPATCHER_STATE_ROOT") or ""
    if root and "DISPATCHER_STATE_ROOT" not in skip:
        r = resolve_path(root, home)
        for key in PATH_KEYS:
            if key in p and _under(p[key], r):
                out.append("%s (%s) is under DISPATCHER_STATE_ROOT (%s), where what a session can "
                           "read is unmeasured" % (key, conf[key], root))
    return out


def validate_conf(values, invoking_user=None):
    """Every bad value in ONE pass."""
    conf = dict(CONF_DEFAULTS)
    conf.update(values)
    errors = []
    # KIT-296: direct messages in place of the channel, through the tech lead's Slack app. The
    # token is then the tech lead's, so the channel-mode default name, which every copy of the
    # example spells out, stands for the bridge's name here.
    dms = split_list(conf.get("DM_USER_IDS"))
    if dms and conf.get("CHAT_TOKEN_ENV") == CONF_DEFAULTS["CHAT_TOKEN_ENV"]:
        conf["CHAT_TOKEN_ENV"] = BRIDGE_CHAT_TOKEN_ENV
    if dms:
        conf.setdefault("CHAT_CHANNEL_ID", "")
    for key in CONF_REQUIRED:
        if key == "CHAT_CHANNEL_ID" and dms:
            continue
        if not conf.get(key):
            errors.append("%s is required and is missing or empty" % key)
    for key, placeholder in CONF_UNEDITED.items():
        if conf.get(key) == placeholder:
            errors.append("%s is still the example value %r — this conf has not been edited"
                          % (key, placeholder))

    account = conf.get("ROLE_ACCOUNT") or ""
    if account:
        if not se._ACCOUNT_RE.match(account):
            errors.append("ROLE_ACCOUNT %r is not a local account name" % account)
        elif account == "root":
            errors.append("ROLE_ACCOUNT is root. The notifier runs as the dispatcher's role "
                          "account, never as root")
        elif invoking_user and account == invoking_user:
            errors.append("ROLE_ACCOUNT %r is YOU, the account running this installer. The "
                          "notifier runs as the dispatcher's role account, beside the Stage E "
                          "daemons, so it survives a reboot with nobody logged in and its token "
                          "lives under a home your own sessions do not run in" % account)

    label = conf.get("JOB_LABEL") or ""
    if label and not se._RDNS_RE.match(label):
        errors.append("JOB_LABEL %r is not a reverse-DNS launchd label" % label)

    teams = split_list(conf.get("TEAM_KEYS"))
    if conf.get("TEAM_KEYS") and not teams:
        errors.append("TEAM_KEYS names no team key")
    for team in teams:
        if not se._TEAM_KEY_RE.match(team):
            errors.append("TEAM_KEYS entry %r is not a team key (1-5 upper-case letters or "
                          "digits)" % team)
    if len(set(teams)) != len(teams):
        errors.append("TEAM_KEYS repeats a key — one pass would read that team twice")

    url = conf.get("TICKET_URL_TEMPLATE") or ""
    if url:
        if "{id}" not in url:
            errors.append("TICKET_URL_TEMPLATE must contain {id} (got %r)" % url)
        if not url.startswith("https://"):
            errors.append("TICKET_URL_TEMPLATE must be an https URL (got %r)" % url)

    channel = conf.get("CHAT_CHANNEL_ID") or ""
    if channel and dms:
        errors.append("CHAT_CHANNEL_ID and DM_USER_IDS are both set. With DM_USER_IDS, every page "
                      "goes to those people's direct messages, so a channel as well would post "
                      "each page twice. Leave CHAT_CHANNEL_ID empty")
    elif channel and not _CHANNEL_RE.match(channel):
        errors.append("CHAT_CHANNEL_ID %r is not a Slack channel id (C… or G…, upper-case "
                      "letters and digits)" % channel)
    # The notifier's own member-id rule, imported, as for the mentions below.
    for member in dms:
        if not notify.MENTION_USER_RE.match(member):
            errors.append("DM_USER_IDS entry %r is not a Slack member id: U or W, then capitals "
                          "and digits. In Slack, open the person's profile, then ⋮, then Copy "
                          "member ID" % member)
    if len(set(dms)) != len(dms):
        errors.append("DM_USER_IDS repeats an id — that person would get every page twice")

    actors = split_list(conf.get("EXECUTOR_ACTOR_IDS"))
    if conf.get("EXECUTOR_ACTOR_IDS") and not actors:
        errors.append("EXECUTOR_ACTOR_IDS names nobody")
    for actor in actors:
        if actor != EXECUTOR_SELF and not _ACTOR_RE.match(actor):
            errors.append("EXECUTOR_ACTOR_IDS entry %r is neither `self` nor a tracker actor id"
                          % actor)
    if len(set(actors)) != len(actors):
        errors.append("EXECUTOR_ACTOR_IDS repeats an entry")

    monitors = split_list(conf.get("MONITOR_ACTOR_IDS"))
    if not monitors:
        errors.append("MONITOR_ACTOR_IDS is empty. Say who may write the heartbeat monitor's "
                      "daemon-health marks: `self` (the default), tracker actor ids, or `off` to "
                      "leave that page OFF by name")
    elif MONITOR_OFF in monitors and len(monitors) > 1:
        errors.append("MONITOR_ACTOR_IDS mixes `off` with an author (%s): `off` stands alone"
                      % ", ".join(monitors))
    for actor in monitors:
        if actor not in (EXECUTOR_SELF, MONITOR_OFF) and not _ACTOR_RE.match(actor):
            errors.append("MONITOR_ACTOR_IDS entry %r is neither `self`, `off` nor a tracker "
                          "actor id" % actor)
    if len(set(monitors)) != len(monitors):
        errors.append("MONITOR_ACTOR_IDS repeats an entry")

    bouncers = split_list(conf.get("BOUNCE_ACTOR_IDS"))
    if not bouncers:
        errors.append("BOUNCE_ACTOR_IDS is empty. Say who may write the bounce driver's "
                      "ready-to-merge mark: `self` (the default), tracker actor ids, or `off` to "
                      "leave that page OFF by name")
    elif MONITOR_OFF in bouncers and len(bouncers) > 1:
        errors.append("BOUNCE_ACTOR_IDS mixes `off` with an author (%s): `off` stands alone"
                      % ", ".join(bouncers))
    for actor in bouncers:
        if actor not in (EXECUTOR_SELF, MONITOR_OFF) and not _ACTOR_RE.match(actor):
            errors.append("BOUNCE_ACTOR_IDS entry %r is neither `self`, `off` nor a tracker "
                          "actor id" % actor)
    if len(set(bouncers)) != len(bouncers):
        errors.append("BOUNCE_ACTOR_IDS repeats an entry")

    finders = split_list(conf.get("FINDING_ACTOR_IDS"))
    if not finders:
        errors.append("FINDING_ACTOR_IDS is empty. Say who may write the finding job's "
                      "finding-filed mark: `self` (the default), tracker actor ids, or `off` to "
                      "leave that page OFF by name")
    elif MONITOR_OFF in finders and len(finders) > 1:
        errors.append("FINDING_ACTOR_IDS mixes `off` with an author (%s): `off` stands alone"
                      % ", ".join(finders))
    for actor in finders:
        if actor not in (EXECUTOR_SELF, MONITOR_OFF) and not _ACTOR_RE.match(actor):
            errors.append("FINDING_ACTOR_IDS entry %r is neither `self`, `off` nor a tracker "
                          "actor id" % actor)
    if len(set(finders)) != len(finders):
        errors.append("FINDING_ACTOR_IDS repeats an entry")
    reviews = (conf.get("REVIEW_STATE_DIR") or "").strip()
    if reviews and reviews != MONITOR_OFF and not reviews.startswith(("/", "~/")):
        errors.append("REVIEW_STATE_DIR must be the review poller's state directory, a full "
                      "path or one under ~/, or `off`, got %r (KIT-336)" % reviews)
    status = (conf.get("STATUS_FILE") or "").strip()
    if status and status != MONITOR_OFF and not status.startswith(("/", "~/")):
        errors.append("STATUS_FILE must be the status job's file, a full path or one under ~/, "
                      "or `off`, got %r (KIT-350)" % status)
    for key, what in (("ACCEPTANCE_LEDGER", "the acceptance poller's ledger"),
                      ("LOOK_RECORD_DIR", "the look tool's record folder")):
        value = (conf.get(key) or "").strip()
        if value and value != MONITOR_OFF and not value.startswith(("/", "~/")):
            errors.append("%s must be %s, a full path or one under ~/, or `off`, got %r "
                          "(KIT-555)" % (key, what, value))
    if conf.get("BRIDGE_PINGS", "no") not in ("yes", "no"):
        errors.append("BRIDGE_PINGS must be yes or no, got %r" % conf.get("BRIDGE_PINGS"))
    if conf.get("REPLY_RELAY", "no") not in ("yes", "no"):
        errors.append("REPLY_RELAY must be yes or no, got %r" % conf.get("REPLY_RELAY"))
    elif conf.get("REPLY_RELAY") == "yes":
        owner = (conf.get("OWNER_CHAT_USER_ID") or "").strip()
        if not notify.OWNER_CHAT_USER_RE.match(owner):
            errors.append("REPLY_RELAY=yes needs OWNER_CHAT_USER_ID: the one chat user whose "
                          "replies are relayed, a Slack member id like U0123456789, got %r "
                          "(KIT-177)" % owner)
        if not (conf.get("DISPATCHER_AGENT_USER_ID") or "").strip():
            errors.append("REPLY_RELAY=yes needs DISPATCHER_AGENT_USER_ID: the dispatcher's "
                          "agent user id, whose session thread a relayed reply lands in "
                          "(KIT-177)")
        if conf.get("BRIDGE_PINGS") == "yes":
            errors.append("REPLY_RELAY=yes and BRIDGE_PINGS=yes are both on: two jobs would "
                          "answer the same ping. The tech lead replaces the relay: turn "
                          "REPLY_RELAY off")
        if split_list(conf.get("DM_USER_IDS")):
            errors.append("REPLY_RELAY=yes and DM_USER_IDS are both set: the relay reads a "
                          "channel's threads, and pages in direct messages have none. Turn "
                          "REPLY_RELAY off")
    lane_doc, lane_bad = runner_lane_from_conf(conf)
    if lane_bad:
        errors.append("RUNNER_STORE_DIR and RUNNER_PROJECTS are not usable: %s (KIT-920)"
                      % "; ".join(lane_bad))
    elif lane_doc and conf.get("REPLY_RELAY") != "yes":
        errors.append("RUNNER_STORE_DIR and RUNNER_PROJECTS need REPLY_RELAY=yes: they only "
                      "change where a relayed answer goes (KIT-920)")
    if conf.get("PAGE_IMAGES", "no") not in ("yes", "no"):
        errors.append("PAGE_IMAGES must be yes or no, got %r" % conf.get("PAGE_IMAGES"))
    if conf.get("REPLAN_IN_DM", "no") not in ("yes", "no"):
        errors.append("REPLAN_IN_DM must be yes or no, got %r" % conf.get("REPLAN_IN_DM"))
    elif conf.get("REPLAN_IN_DM") == "yes" and not split_list(conf.get("DM_USER_IDS")):
        errors.append("REPLAN_IN_DM=yes needs DM_USER_IDS: the replan line goes only in direct "
                      "messages, where the tech lead reads it")
    # The notifier's own member-id rule, imported: each id goes inside `<@…>` in a page.
    mentions = split_list(conf.get("MENTION_CHAT_USER_IDS"))
    for member in mentions:
        if not notify.MENTION_USER_RE.match(member):
            errors.append("MENTION_CHAT_USER_IDS entry %r is not a Slack member id: U or W, then "
                          "capitals and digits. In Slack, open the person's profile, then ⋮, "
                          "then Copy member ID" % member)
    if len(set(mentions)) != len(mentions):
        errors.append("MENTION_CHAT_USER_IDS repeats an id — that person would be mentioned "
                      "twice on every page")
    # KIT-283: a chat bot in the mention list is woken by every page, and nothing would say.
    # Only the owner knows its id, so it is named here, never guessed.
    bots = split_list(conf.get("CHAT_BOT_USER_IDS"))
    for member in bots:
        if not notify.MENTION_USER_RE.match(member):
            errors.append("CHAT_BOT_USER_IDS entry %r is not a Slack member id: U or W, then "
                          "capitals and digits. It is the chat bot's member ID, the same value "
                          "as CHAT_BOT_USER_ID in bridge.conf" % member)
    for member in mentions:
        if member in bots:
            errors.append("MENTION_CHAT_USER_IDS names %s, which CHAT_BOT_USER_IDS lists as a "
                          "chat bot. Every page that needs a person would wake it, and each "
                          "wake is a paid model turn. Take %s out of MENTION_CHAT_USER_IDS"
                          % (member, member))
    # Every page goes into each DM_USER_IDS member's direct messages, so a chat bot there is
    # handed every page too (Stage E's review).
    for member in split_list(conf.get("DM_USER_IDS")):
        if member in bots:
            errors.append("DM_USER_IDS names %s, which CHAT_BOT_USER_IDS lists as a chat bot. "
                          "Every page would go into its direct messages, where it could wake "
                          "it, a paid model turn each time. Take %s out of DM_USER_IDS"
                          % (member, member))

    for key in ENV_NAME_KEYS:
        if not _UPPER_SNAKE.match(conf.get(key) or ""):
            errors.append("%s must be the NAME of an environment variable in UPPER_SNAKE — "
                          "letters, digits, single underscores — never a value (got %r)"
                          % (key, conf.get(key)))
    if conf.get("CHAT_TOKEN_ENV") == DISPATCHER_CHAT_TOKEN_ENV:
        errors.append(
            "CHAT_TOKEN_ENV may not be %s. That is the name the dispatcher's own Slack lane "
            "reads from the dispatcher's environment, which is copied into every session. The "
            "notifier uses a SEPARATE Slack app with its own token (owner decision, 2026-09-17), "
            "so a chat token leaked from a session cannot post a ping that looks like the "
            "notifier's — and one name read by both lanes would make them one value by "
            "construction. Keep the default, NOTIFIER_SLACK_BOT_TOKEN. WHICH token you paste "
            "is still yours to get right: nothing here compares it with the dispatcher's, and "
            "card CK-N1 is where you sign that the notifier has its own app"
            % DISPATCHER_CHAT_TOKEN_ENV)
    if conf.get("CHAT_TOKEN_ENV") and conf.get("CHAT_TOKEN_ENV") == conf.get("LINEAR_KEY_ENV"):
        errors.append("CHAT_TOKEN_ENV and LINEAR_KEY_ENV name the same variable — one of the two "
                      "credentials would overwrite the other")

    # KIT-297: the writer. Off by default, and then none of these keys reach the config.
    writer = conf.get("WRITER", "no")
    if writer not in ("yes", "no"):
        errors.append("WRITER must be yes or no, got %r" % writer)
    writer_bin = conf.get("WRITER_BIN") or ""
    if writer == "yes" and not writer_bin:
        errors.append("WRITER_BIN is required when WRITER=yes: the claude CLI's full path, as the "
                      "role account runs it. A LaunchDaemon's PATH is short, so a bare name is "
                      "not enough")
    elif writer_bin and (not writer_bin.startswith("/") or not _PATH_RE.match(writer_bin)
                         or "/../" in writer_bin + "/"):
        errors.append("WRITER_BIN must be an absolute path, of letters, digits, `.`, `_`, `-`, "
                      "`/` and spaces, with no `..` (got %r)" % writer_bin)
    # The writer's own rule for a model name, imported, so the two never disagree.
    if voice.settings({"writer_model": conf.get("WRITER_MODEL")})[1]:
        errors.append("WRITER_MODEL %r is not a model alias or name like %s"
                      % (conf.get("WRITER_MODEL"), voice.DEFAULTS["writer_model"]))
    for key in ("CHAT_TOKEN_ENV", "LINEAR_KEY_ENV"):
        if conf.get("WRITER_TOKEN_ENV") and conf.get("WRITER_TOKEN_ENV") == conf.get(key):
            errors.append("WRITER_TOKEN_ENV and %s name the same variable — one of the two "
                          "credentials would overwrite the other, and the writer would send "
                          "that one to the model provider" % key)

    if not (conf.get("CHAT_API_BASE") or "").startswith("https://"):
        errors.append("CHAT_API_BASE must be an https URL (got %r)" % conf.get("CHAT_API_BASE"))

    malformed = []
    for key in PATH_KEYS + OPTIONAL_PATH_KEYS:
        value = conf.get(key) or ""
        if not value and key in OPTIONAL_PATH_KEYS:
            continue
        if not _PATH_RE.match(value) or "/../" in value + "/" or value.rstrip("/") in ("", "~"):
            malformed.append(key)
            errors.append("%s must be `~/…` (the role account's home) or an absolute path, of "
                          "letters, digits, `.`, `_`, `-`, `/` and spaces, with no `..` (got %r)"
                          % (key, value))

    ints = {}
    for key in NUMERIC_KEYS:
        value = conf.get(key) or ""
        # `isascii()` first: `str.isdigit()` is true for '²' and '③', which `int()` then
        # refuses — and a ValueError here would end the pass with a traceback instead of
        # reporting this key beside every other bad one.
        if not (value.isascii() and value.isdigit()) or int(value) <= 0:
            errors.append("%s must be a positive integer, in ASCII digits (got %r)" % (key, value))
        else:
            ints[key] = int(value)
    if len(ints) == len(NUMERIC_KEYS) and ints["RUN_TIMEOUT_SECONDS"] >= ints["INTERVAL_SECONDS"]:
        errors.append("RUN_TIMEOUT_SECONDS (%d) must be shorter than INTERVAL_SECONDS (%d) — a "
                      "pass allowed the whole interval leaves no gap between passes"
                      % (ints["RUN_TIMEOUT_SECONDS"], ints["INTERVAL_SECONDS"]))
    # KIT-297 review: the notifier's own rule, so its loader never refuses what this composed.
    least = notify.least_run_timeout(voice.DEFAULTS["writer_timeout_seconds"])
    if writer == "yes" and "RUN_TIMEOUT_SECONDS" in ints and ints["RUN_TIMEOUT_SECONDS"] < least:
        errors.append("RUN_TIMEOUT_SECONDS (%d) is too short for the writer: with WRITER=yes a "
                      "pass needs at least %d seconds, so it can read the board, write a page and "
                      "still send it" % (ints["RUN_TIMEOUT_SECONDS"], least))

    # THE CLONE STAGE E MOVES, AND NO OTHER (KIT-280). This installer never moves the clone.
    # The Stage E installer's `code` step moves only its own, stopping this job around the
    # move, so a job on any other clone would run the code it was installed with for good.
    clone = conf.get("ROLE_KIT_CLONE") or ""
    if clone and "ROLE_KIT_CLONE" not in malformed and clone.rstrip("/") != se.ROLE_KIT_CLONE_PATH:
        errors.append("ROLE_KIT_CLONE is %r, not Stage E's clone, %s. Nothing moves any other "
                      "clone, so a merged fix would never reach this job. Set it to %s"
                      % (clone, se.ROLE_KIT_CLONE_PATH, se.ROLE_KIT_CLONE_PATH))

    errors.extend(path_problems(conf, ROLE_HOME_SENTINEL, skip=malformed))
    errors.extend(se.node_dir_errors(conf))
    return conf, errors


def invoking_user():
    import pwd
    return pwd.getpwuid(os.getuid()).pw_name


def key_hand_off(name, command="run"):
    """How to hand this ONE command the tracker key, and no other process ever.

    NOT `export`. An exported key lives for the whole shell, and every process started from
    that shell afterwards inherits it — a `claude` session among them, whose every Bash call
    would then hold the owner's tracker key. This installer's own docstring cites that exact
    incident. A per-command environment costs one more line and ends when the command does."""
    return ("hand it to that one command, and nothing else — `read -rs` does not echo it, and\n"
            "the variable is NOT exported, so no later process inherits it:\n"
            "    read -rs %s\n"
            "    %s=\"$%s\" python3 %s %s\n"
            "    unset %s" % (name, name, name, _self_path(), command, name))


def load_conf(path, user=None):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        raise SetupError("could not read %s: %s\n  cp notifier.conf.example notifier.conf && "
                         "chmod 600 notifier.conf" % (path, exc))
    values, errors = parse_conf(text, os.path.basename(path))
    conf, more = validate_conf(values, user)
    conf["__source__"] = path
    return conf, errors + more


# --------------------------------------------------------------------------- #
# Rendering — the shell command and the plist, both from the conf alone
# --------------------------------------------------------------------------- #
def sh_path(value):
    """A conf path as /bin/sh reads it inside double quotes. `~/x` becomes `$HOME/x`, resolved
    when the job runs, in the role account's home. Paths are validated to carry no character
    double quotes give a meaning to."""
    return "$HOME/" + value[2:] if value.startswith("~/") else value


def _q(value):
    return '"%s"' % sh_path(value)


def exec_prefix(conf):
    """How every Stage E daemon's command starts (`DAEMON_EXEC`): the env file sourced with
    `set -a`, then Apple's interpreter by full path. With the default ENV_FILE this is
    byte-identical to the Stage E installer's constant, and the selftest pins that."""
    return 'set -a; . %s; set +a; exec /usr/bin/python3 ' % _q(conf["ENV_FILE"])


def job_command(conf):
    """The job's whole shell command. The dry-run step runs exactly this, plus `--dry-run`."""
    script = conf["ROLE_KIT_CLONE"].rstrip("/") + "/scripts/" + NOTIFIER_SCRIPT
    return exec_prefix(conf) + "%s run --config %s" % (_q(script), _q(conf["NOTIFIER_CONFIG"]))


def plist_path(conf):
    return se._dispatcher_plist(conf["JOB_LABEL"])


def log_path(conf, home):
    """The daemon's log, beside its config. RESOLVE FIRST, then take the directory: a config at
    `~/notifier.json` has the bare `~` for a directory, which resolves to nothing and would put
    a literal `~/notifier.log` in the plist — a relative path launchd never expands, so both
    streams would go nowhere and a crashing pass would leave no trace."""
    return os.path.dirname(resolve_path(conf["NOTIFIER_CONFIG"].rstrip("/"), home)) + "/" + LOG_NAME


def log_file(conf):
    """The same log as the role account's own shell spells it, `~` kept for its `$HOME` to
    expand: what card CK-N5 prints. `log_path` is that file resolved for the plist, which
    launchd reads and which expands nothing; the selftest holds the two to one file."""
    return os.path.dirname(conf["NOTIFIER_CONFIG"].rstrip("/")).rstrip("/") + "/" + LOG_NAME


def render_plist(conf, home):
    """The Stage E installer's own PLIST template, filled in. launchd expands nothing, so the
    home and the log are absolute; `$HOME` inside the command is /bin/sh's, at run time."""
    return se.PLIST.format(
        label=_xml_escape(conf["JOB_LABEL"]), account=_xml_escape(conf["ROLE_ACCOUNT"]),
        home=_xml_escape(home), path=_xml_escape(se.daemon_path(conf)),
        command=_xml_escape(job_command(conf)), interval=int(conf["INTERVAL_SECONDS"]),
        log=_xml_escape(log_path(conf, home)))


def review_dir(conf):
    """The review poller's state directory the notifier reads, or "" while it is off
    (KIT-336)."""
    reviews = (conf.get("REVIEW_STATE_DIR") or "").strip()
    return "" if reviews in ("", MONITOR_OFF) else reviews


def status_path(conf):
    """The status job's file the notifier reads, or "" while it is off (KIT-350)."""
    status = (conf.get("STATUS_FILE") or "").strip()
    return "" if status in ("", MONITOR_OFF) else status


def acceptance_path(conf, key):
    """The acceptance poller's ledger (ACCEPTANCE_LEDGER) or the look tool's record folder
    (LOOK_RECORD_DIR) the notifier reads, or "" while it is off (KIT-555)."""
    value = (conf.get(key) or "").strip()
    return "" if value in ("", MONITOR_OFF) else value


def compose_config(conf, label_ids, actor_ids, monitor_ids=(), bounce_ids=(),
                   finding_ids=()):
    """The notifier's config, from the conf and the resolved ids. `~` stays literal: the notifier
    expands it when it runs, as the role account.

    `monitor_actor_ids` is composed only when there is one: the notifier reads the key's absence
    as the daemon-health page OFF, which is what MONITOR_ACTOR_IDS=off asks for."""
    doc = {
        "state_dir": conf["STATE_DIR"],
        "linear_key_env": conf["LINEAR_KEY_ENV"],
        "chat_token_env": conf["CHAT_TOKEN_ENV"],
        "chat_channel_id": conf["CHAT_CHANNEL_ID"],
        "chat_api_base": conf["CHAT_API_BASE"],
        "team_keys": split_list(conf["TEAM_KEYS"]),
        "ticket_url_template": conf["TICKET_URL_TEMPLATE"],
        "label_ids": dict((k, label_ids[k]) for k in LABEL_KEYS if label_ids.get(k)),
        "executor_actor_ids": list(actor_ids),
        "max_events_per_pass": int(conf["MAX_EVENTS_PER_PASS"]),
        "catchup_gap_minutes": int(conf["CATCHUP_GAP_MINUTES"]),
        "chat_cap_max": int(conf["CHAT_CAP_MAX"]),
        "chat_cap_window_minutes": int(conf["CHAT_CAP_WINDOW_MINUTES"]),
        "lookback_comments": int(conf["LOOKBACK_COMMENTS"]),
        "run_timeout_seconds": int(conf["RUN_TIMEOUT_SECONDS"]),
    }
    if monitor_ids:
        doc["monitor_actor_ids"] = list(monitor_ids)
    if bounce_ids:
        doc["bounce_actor_ids"] = list(bounce_ids)
    if finding_ids:
        doc["finding_actor_ids"] = list(finding_ids)
    # …and the review poller's records (KIT-336), unless REVIEW_STATE_DIR=off.
    if review_dir(conf):
        doc["review_state_dir"] = review_dir(conf)
    # …and the status job's file (KIT-350), unless STATUS_FILE=off.
    if status_path(conf):
        doc["status_file"] = status_path(conf)
    # …and the acceptance poller's ledger and the look tool's screenshots (KIT-555), unless off.
    if acceptance_path(conf, "ACCEPTANCE_LEDGER"):
        doc["acceptance_ledger"] = acceptance_path(conf, "ACCEPTANCE_LEDGER")
    if acceptance_path(conf, "LOOK_RECORD_DIR"):
        doc["look_record_dir"] = acceptance_path(conf, "LOOK_RECORD_DIR")
    # Composed only when on, so a config written before the key existed stays byte-identical
    # and an older clone is never handed a key it does not know.
    if conf.get("BRIDGE_PINGS") == "yes":
        doc["bridge_pings"] = True
    # …and for the reply relay (KIT-177): its three keys, only when it is on, so a re-run keeps
    # a relay the owner turned on instead of rewriting the file without it.
    if conf.get("REPLY_RELAY") == "yes":
        doc.update(reply_relay=True, owner_chat_user_id=conf["OWNER_CHAT_USER_ID"].strip(),
                   dispatcher_agent_user_id=conf["DISPATCHER_AGENT_USER_ID"].strip())
    # …and where a runner-lane project's answers go (KIT-920), only when both keys are set.
    lane_doc, _lane_bad = runner_lane_from_conf(conf)
    if lane_doc and conf.get("REPLY_RELAY") == "yes":
        doc["runner_lane"] = {"store_dir": lane_doc["store_dir"], "projects": lane_doc["projects"]}
    # The same rule for the @mentions (KIT-281): composed only when someone is named.
    mentions = split_list(conf.get("MENTION_CHAT_USER_IDS"))
    if mentions:
        doc["mention_chat_user_ids"] = mentions
    # …and for the direct messages (KIT-296), which take the channel's place: no channel is
    # composed beside them, and the notifier's own loader refuses the two together.
    dms = split_list(conf.get("DM_USER_IDS"))
    if dms:
        doc["dm_user_ids"] = dms
        doc.pop("chat_channel_id")
    # …and for the replan line in those messages (KIT-338), only when it is asked for.
    if conf.get("REPLAN_IN_DM") == "yes":
        doc["replan_in_dm"] = True
    # …and for screenshots in a page's thread (KIT-568), only when they are asked for.
    if conf.get("PAGE_IMAGES") == "yes":
        doc["page_images"] = True
    # …and for the writer (KIT-297): with WRITER=no not one of its keys is composed.
    if conf.get("WRITER") == "yes":
        doc.update(writer=True, writer_bin=conf["WRITER_BIN"], writer_model=conf["WRITER_MODEL"],
                   writer_token_env=conf["WRITER_TOKEN_ENV"])
    return doc


def validate_composed(doc, role_home):
    """The bytes to write — or SetupError, before anything is written.

    The judge is the notifier's OWN loader (`load_config_from`), not a second opinion kept here:
    a composition it would refuse is a failure now, not a daemon that exits 2 every interval.
    `~` is resolved against the role account's home for the loader's worktree check, because
    that is where the daemon resolves it. This validates against THIS checkout's notifier; the
    dry-run step then proves the file against the role account's clone."""
    body = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    probe = json.loads(body)
    with tempfile.TemporaryDirectory(prefix="notifier-setup-") as tmp:
        home = role_home or os.path.join(tmp, "role-home")
        for key in ("state_dir", "review_state_dir", "status_file", "acceptance_ledger",
                    "look_record_dir"):
            if str(probe.get(key, "")).startswith("~/"):
                probe[key] = os.path.join(home, probe[key][2:])
        try:
            notify.load_config_from(probe, tmp)
        except notify.NotifierError as exc:
            raise SetupError("the notifier's own loader REFUSES this composition, so nothing was "
                             "written:\n  %s" % str(exc).replace("\n", "\n  "))
    return body


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# Scrubbing — everything printed or recorded passes through here
# --------------------------------------------------------------------------- #
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def scrub(text, held=()):
    """Any credential VALUE this process holds is replaced, by the notifier's own `redact`; then
    any line still carrying a credential SHAPE, by the notifier's own scan, is withheld whole.
    The second half matters because the Slack token is never held here: if a component echoes
    it, only its shape can catch it. A scan that cannot run withholds everything it was given.

    CONTROL CHARACTERS GO FIRST. Some of what passes through here is session-writable — a
    ticket title reaches this terminal by way of the notifier's dry run — and an escape
    sequence in one can erase or forge the lines printed after it, a FAILED row included."""
    out = _CONTROL.sub("?", notify.redact(text or "", [h for h in held if h]))
    lines = []
    for line in out.split("\n"):
        try:
            hits = notify.secret_hits(line)
        except Exception:                                         # noqa: BLE001
            return "(output withheld: the shared secret scan could not run)"
        lines.append("(a line was withheld here: it carries a %s shape)" % ", ".join(hits)
                     if hits else line)
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# The tracker — read queries only, one endpoint, no redirect
# --------------------------------------------------------------------------- #
class TrackerError(SetupError):
    def __init__(self, message, rejected=False):
        SetupError.__init__(self, message)
        self.rejected = rejected


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise TrackerError("the tracker answered with a redirect (HTTP %d), which this program "
                           "never follows: a redirect would carry the key to whatever address "
                           "it named" % code)


class TrackerReader(object):
    """Two questions, asked of one fixed HTTPS endpoint, and nothing else.

    Every document goes through `_ask`, which refuses anything that is not a `query`, so there is
    no call site here that could write. The key is in one request header and nowhere else."""

    _ENDPOINT = LINEAR_API
    _EXTRA_HANDLERS = ()
    Q_VIEWER = "query NotifierSetupViewer { viewer { id } }"
    Q_LABELS = ("query NotifierSetupLabelByName($name: String!) { issueLabels(filter: "
                "{ name: { eq: $name } }, first: 50) { nodes { id name team { id key } } } }")
    Q_TEAM = ("query NotifierSetupTeamByKey($key: String!) { teams(filter: "
              "{ key: { eq: $key } }, first: 10) { nodes { id key name } } }")

    def __init__(self, key):
        handlers = [_RefuseRedirect()] + [h() for h in self._EXTRA_HANDLERS]
        self._opener = urllib.request.build_opener(*handlers)
        self._auth = ("Bearer " + key) if key.startswith("lin_oauth_") else key

    def _ask(self, document, variables=None):
        if not re.match(r"^\s*query\s", document):
            raise TrackerError("refusing to send a document that is not a read query")
        body = json.dumps({"query": document, "variables": variables or {}}).encode("utf-8")
        req = urllib.request.Request(self._ENDPOINT, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", self._auth)
        try:
            with self._opener.open(req, timeout=30) as resp:
                raw = resp.read()
        except TrackerError:
            raise
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400:
                raise TrackerError("the tracker answered with a redirect (HTTP %d), which this "
                                   "program never follows" % exc.code)
            try:
                text = exc.read().decode("utf-8", "replace")
            except Exception:                                     # noqa: BLE001
                text = ""
            if exc.code in (401, 403) or "authenticat" in text.lower():
                raise TrackerError("the tracker refused the key (HTTP %d)" % exc.code,
                                   rejected=True)
            raise TrackerError("the tracker answered HTTP %d" % exc.code)
        except (urllib.error.URLError, OSError) as exc:
            raise TrackerError("the tracker was unreachable (%s)"
                               % str(getattr(exc, "reason", exc))[:120])
        try:
            doc = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise TrackerError("the tracker's answer was not JSON")
        if isinstance(doc, dict) and doc.get("errors"):
            msgs = "; ".join(str(e.get("message", "?"))[:120] for e in doc["errors"][:3]
                             if isinstance(e, dict))
            raise TrackerError("the tracker returned errors: %s" % msgs,
                               rejected="authenticat" in msgs.lower())
        data = doc.get("data") if isinstance(doc, dict) else None
        if not isinstance(data, dict):
            raise TrackerError("the tracker's answer carried no data object")
        return data

    def viewer_id(self):
        """The id of the user the key belongs to — what `self` means in EXECUTOR_ACTOR_IDS."""
        data = self._ask(self.Q_VIEWER)
        return str(((data.get("viewer") or {}).get("id")) or "")

    def labels_named(self, name):
        """Every label the tracker returns for this exact name, with its team key or None."""
        data = self._ask(self.Q_LABELS, {"name": name})
        nodes = ((data.get("issueLabels") or {}).get("nodes")) or []
        return [{"id": n.get("id"), "name": n.get("name"),
                 "team": ((n.get("team") or {}).get("key")) or None}
                for n in nodes if isinstance(n, dict)]

    def team_named(self, key):
        """The team with this exact key, or None. A team key is a filter, not a lookup: the
        notifier's own scan of a key that matches nothing comes back empty and reads as a quiet
        day, so a typo has to be caught here, where it is still a question."""
        data = self._ask(self.Q_TEAM, {"key": key})
        nodes = ((data.get("teams") or {}).get("nodes")) or []
        for node in nodes:
            if isinstance(node, dict) and node.get("key") == key:
                return {"id": node.get("id"), "key": node.get("key"), "name": node.get("name")}
        return None


# --------------------------------------------------------------------------- #
# The ledger
# --------------------------------------------------------------------------- #
class State(se.State):
    """The Stage E ledger shape, under its own schema, saved at directory 700 / file 600."""

    def __init__(self, root):
        se.State.__init__(self, root)
        self.data["schema"] = SCHEMA

    def save(self):
        try:
            os.makedirs(self.root, mode=0o700, exist_ok=True)
            if os.path.realpath(self.root) != os.path.realpath(os.path.expanduser("~")):
                os.chmod(self.root, 0o700)
            tmp = self.path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, indent=2, sort_keys=True)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
            return True
        except OSError as exc:
            warn("could not write the ledger %s: %s — `status` will not show this" % (self.path, exc))
            return False

    def notes(self):
        return self.data.setdefault("notes", {})


# --------------------------------------------------------------------------- #
# Cards and sign-offs
# --------------------------------------------------------------------------- #
INITIALS_PLACEHOLDER = se.INITIALS_PLACEHOLDER

CARDS = {
    "CK-N1": {
        "title": "Create the notifier's own Slack app and a PRIVATE channel",
        "why": ("The notifier posts as one bot into one channel, and both are yours to create: a "
                "Slack app is made in Slack's UI, and nothing this installer can reach sees whether "
                "a channel is private. Private, because on the free plan channel membership is the "
                "only access control there is: anyone who can join the channel reads every ping. "
                "A SEPARATE app, because the dispatcher's own Slack lane reads its token as "
                "SLACK_BOT_TOKEN from the dispatcher's environment, which is copied into every "
                "session. If the notifier shared that app, a token leaked from a session could "
                "post a ping that looks exactly like the notifier's. Two apps, two tokens, and a "
                "different variable name keep them apart."),
        "do": ["1. Slack API site -> Your apps -> Create New App -> From scratch. Name it for the",
               "   notifier alone. Do not reuse the dispatcher's app.",
               "2. OAuth & Permissions -> Bot Token Scopes -> ${RELAY_SCOPE}",
               "3. Install to Workspace. Keep the Bot User OAuth Token (xoxb-...) for the",
               "   credentials step, which asks for it at a hidden prompt. Paste it nowhere else.",
               "4. In Slack, create a channel and make it Private.",
               "5. In that channel:  /invite @<the app's name>",
               "6. Channel details -> copy the channel ID (C...) into notifier.conf:",
               "       CHAT_CHANNEL_ID=${CHAT_CHANNEL_ID}",
               "7. From a SECOND Slack account in the same workspace, search for the channel.",
               "   Good: it does not appear, and it cannot be joined.",
               "8. Sign it off, then run the installer again:",
               "       python3 ${SELF} attest A-PRIVATE-CHANNEL${FLAGS} \\",
               "         --initials " + INITIALS_PLACEHOLDER + " --note \"private; a second "
               "account could not join\"",
               "   (YOUR initials, 2-4 letters. The placeholder is refused as typed.)",
               "   The sign-off records this channel id. Change the channel and this card",
               "   comes back.",
               "",
               "DIRECT MESSAGES INSTEAD (KIT-296): set DM_USER_IDS in notifier.conf to your",
               "Slack member id, and skip every step above. Pages then go to your direct",
               "messages through the tech lead's Slack app, which its card CK-B1 makes. That",
               "app needs chat:write and im:write. Leave CHAT_CHANNEL_ID empty. The token is",
               "then the tech lead's, " + BRIDGE_CHAT_TOKEN_ENV + ", unless CHAT_TOKEN_ENV names",
               "another. There is nothing to sign: the slack-app step passes on its own.",
               "Set the tech lead's own DM_USER_IDS to the same ids (KIT-295 or later). Before",
               "you archive the old channel, take it out of CHANNEL_IDS in bridge.conf."],
        "good": "a private channel holding you and the notifier's bot, invisible to a second account",
        "attest": A_PRIVATE,
    },
    "CK-N2": {
        "title": "Paste the notifier's Slack token at a terminal",
        "why": ("A credential is typed by a person at a hidden prompt, and goes straight to the role "
                "account's shell on stdin, which writes it into that account's env file at mode 600. "
                "It is never an argument (argv is visible to every process), never a file in this "
                "repository, and never echoed. That needs a terminal, and this run has none."),
        "do": ["Run the installer again from a real terminal:",
               "    python3 ${SELF} run${FLAGS}",
               "It asks for ${CHAT_TOKEN_ENV} by name and shows back only its length.",
               "",
               "Or add the one line by hand, as the role account:",
               "    sudo -u ${ROLE_ACCOUNT} -H /bin/sh -c 'cd / && umask 077 && vi ${ENV_FILE}'",
               "    ${CHAT_TOKEN_ENV}=xoxb-...",
               "Never in the dispatcher's env file, which is copied unscrubbed into every",
               "session. Never under the dispatcher's state root.",
               "",
               "THE WRITER (KIT-297), only with WRITER=yes: its token, ${WRITER_TOKEN_ENV},",
               "is not asked for here. The tech lead installer's writer-token step writes",
               "it into the same env file, for both jobs:",
               "    python3 scripts/pipeline_bridge_setup.py writer-token",
               "This installer checks only that its name is in the file."],
        "good": "the credentials row says the token is set, mode 600, owned by the role account",
        "attest": None,
    },
    "CK-N3": {
        "title": "Load the notifier job",
        "why": ("Loading is the moment real pings start and real labels land on real tickets. The "
                "dry run above is what you read first; turning it on is yours. `run` measures "
                "whether the job is loaded and never loads it. In Automatic, the one command's "
                "`apply` loads it itself when its first pass would send at most its ceiling of "
                "messages (KIT-850). This card is for a job left off above that, a job you "
                "paused, and Manual."),
        "do": ["Read the dry-run row above. Then load the job. The enable line comes first: it",
               "does nothing to a job that was never disabled. A job this installer left off,",
               "and one paused with `disable` (card CK-N5), will not load without it, not even",
               "after a restart.",
               "    sudo launchctl enable system/${JOB_LABEL}",
               "    sudo launchctl bootstrap system ${PLIST}",
               "If it was already loaded and the plist changed, unload it FIRST — launchd keeps",
               "what it was given until it is told again, and the installer compares the two on",
               "every run, so this card comes back until you do. Wait a few seconds between",
               "them: a load straight after an unload can answer `Input/output error`; wait and",
               "run the load again. The same error can also mean a job paused with",
               "`disable`, and waiting never clears that one: the enable line does.",
               "    sudo launchctl bootout system/${JOB_LABEL}",
               "    sudo launchctl enable system/${JOB_LABEL}",
               "    sudo launchctl bootstrap system ${PLIST}",
               "Check it, then run the installer again — the job takes its first pass at load,",
               "so give it a moment:",
               "    sudo launchctl print system/${JOB_LABEL}",
               "    python3 ${SELF} run${FLAGS}"],
        "good": ("`sudo launchctl print system/${JOB_LABEL}` shows this plist's own command, and "
                 "the job's next pass writes a heartbeat"),
        "attest": None,
    },
    "CK-N4": {
        "title": "Watch one throwaway escalation become a ping",
        "why": ("Every row above measured one part. Only a real mark on a real ticket proves the "
                "parts work together: the token posts to the channel, the link opens the ticket, "
                "and the label lands. Only a person can look at the channel."),
        "do": ["1. Create a throwaway ticket on a scanned team (TEAM_KEYS: ${TEAM_KEYS}).",
               "2. Post a comment on it whose FIRST line is exactly:",
               "       <!-- pipeline-escalation: agent:blocked -->",
               "   Anything may follow on the lines below it.",
               "3. Wait one interval (${INTERVAL_SECONDS} s), and a little more.",
               "4. In the private channel: ONE ping naming that ticket. Open its link.",
               "   It must open that ticket. (With DM_USER_IDS set, look in your direct",
               "   messages instead: one ping for each id named there.)",
               "5. On the ticket: the agent:blocked label is there.",
               "6. Remove the label, then cancel the ticket.",
               "Nothing arrived? Open the comment. If the tracker's editor stored `<!--` as",
               "`&lt;!--`, the notifier was right not to page: a neutralised mark never pages.",
               "docs/NOTIFIER-OPERATOR.md says how to post the comment another way.",
               "",
               "Do not use a planning mark for this test. The four planning marks are accepted",
               "only from the executor's author id (EXECUTOR_ACTOR_IDS), so this test cannot",
               "exercise them. The first real planning run is their test.",
               "",
               "Then sign it off:",
               "    python3 ${SELF} attest A-FIRST-PING${FLAGS} \\",
               "      --initials " + INITIALS_PLACEHOLDER + " --note \"<ticket id>: pinged, link "
               "opened, label landed\"",
               "(YOUR initials, 2-4 letters. The placeholder is refused as typed.)",
               "The sign-off records the config the job ran under. Change the config and",
               "this card comes back."],
        "good": "one ping in the private channel, its link opens the ticket, and the label landed",
        "attest": A_FIRST_PING,
    },
    # KIT-568: raised by the credentials row when PAGE_IMAGES=yes and Slack says the token lacks
    # files:write. Nothing is signed on it: the row asks Slack again on the next run.
    "CK-N6": {
        "title": "Give the Slack app files:write, for screenshots in pages",
        "why": ("PAGE_IMAGES=yes lets a page carry screenshots in its thread. Slack takes a file "
                "only from an app with the files:write scope, and only you can add a scope to an "
                "app. Without it, each page still goes, and its thread says the screenshots "
                "could not be sent."),
        "do": ["1. In Slack's app settings, open ${SCOPE_APP}.",
               "   Under OAuth & Permissions, Bot Token Scopes, add files:write.",
               "   Keep every scope it already has.",
               "2. Reinstall the app to the workspace, as Slack asks at the top of that page.",
               "3. Run the installer again. Its credentials row asks Slack which scopes the",
               "   token holds:",
               "    python3 ${SELF} run${FLAGS}",
               "Or leave screenshots off: set PAGE_IMAGES=no in notifier.conf, and run it again."],
        "good": "the credentials row says files:write is granted",
        "attest": None,
    },
    # Printed only by `card CK-N5`. No step raises it and nothing is signed on it: it is the
    # set of commands for looking at a loaded job yourself, and for stopping and starting it.
    "CK-N5": {
        "title": "Is the notifier alive, and how to pause it",
        "why": ("A notifier that stops says nothing: no ping is exactly what a quiet week looks "
                "like. `verify` reads its heartbeat, but only when a person runs it. These are "
                "the commands to look for yourself, and to stop and start the job. No step waits "
                "on this card and nothing is signed on it: it is printed when you ask for it."),
        "do": ["1. Its last pass, and the log's last lines, read as the role account:",
               "    sudo -u ${ROLE_ACCOUNT} -H /bin/sh -c 'cd / && cat ${HEARTBEAT}; echo; tail -20 ${LOG}'",
               "   Good: `dry` is false, `exit` is 0, and `at` is under ${STALE_SECONDS} s old and",
               "   not in the future. `dry` true is a rehearsal — the installer's dry-run step,",
               "   or a dry run typed by hand — and not a pass of the loaded job: it says nothing",
               "   about whether the job is alive. Read it again after one interval (${INTERVAL_SECONDS} s).",
               "   Older than ${STALE_SECONDS} s is NOT RUNNING: the line `verify` draws, two intervals",
               "   plus the longest a pass may take plus two minutes",
               "   (2 x ${INTERVAL_SECONDS} + ${RUN_TIMEOUT_SECONDS} + 120 s). An `at` in the future says nothing",
               "   either: a clock that moved back, or a stamp the job did not write.",
               "   `exit` 3 with `capped` equal to `declined`: the per-pass cap held events",
               "   back, and they go on the next pass. Any other non-zero `exit`: its",
               "   `summary` says why.",
               "2. Every step re-measured, changing nothing:",
               "    python3 ${SELF} verify${FLAGS}",
               "3. What launchd holds, and the job's last exit:",
               "    sudo launchctl print system/${JOB_LABEL}",
               "4. Whether the role account's clone runs this checkout's notifier, file by file",
               "   (the comparison `verify` makes in its preflight row):",
               "    ( cd ${CHECKOUT_SCRIPTS} && shasum -a 256 ${REQUIRED_SCRIPTS} ) \\",
               "      | sudo -u ${ROLE_ACCOUNT} -H /bin/sh -c 'cd ${CLONE_SCRIPTS} && shasum -a 256 -c -'",
               "   Good: every line ends `OK`. A `FAILED` line is a file the two do not share:",
               "   pull this checkout, or let the Stage E installer's `run` move the clone.",
               "",
               "PAUSE: unload it.",
               "    sudo launchctl bootout system/${JOB_LABEL}",
               "Paused looks like this:",
               "  - `sudo launchctl print system/${JOB_LABEL}` answers",
               "    `Could not find service`;",
               "  - a later `run` does not load it again, and nor does `apply`: a job",
               "    that was on is never switched back on by this installer;",
               "  - `verify` reports the `enable` step BLOCKED on CK-N3, so it cannot say",
               "    `No drift` until you resume;",
               "  - if your Stage E install watches the notifier (NOTIFIER_JOB_LABEL in",
               "    stage-e.conf): its heartbeat monitor reports the paused notifier as",
               "    stopped once two of its passes have gone by, and that comment pings",
               "    when you resume. A Stage E run made during the pause leaves it",
               "    unwatched and says so in a note; after you resume, run the Stage E",
               "    installer again so the monitor watches it again.",
               "A bootout lasts until the machine restarts: at boot, launchd loads every",
               "plist in /Library/LaunchDaemons again, this one included. To keep it paused",
               "through a restart, disable it as well:",
               "    sudo launchctl disable system/${JOB_LABEL}",
               "",
               "RESUME: CK-N3's two lines. The enable line does nothing to a job you never",
               "disabled, and one you did will not load without it:",
               "    sudo launchctl enable system/${JOB_LABEL}",
               "    sudo launchctl bootstrap system ${PLIST}",
               "Then, once it has had a pass:",
               "    python3 ${SELF} verify${FLAGS}"],
        "good": ("a heartbeat with `dry` false and exit 0, under ${STALE_SECONDS} s old and not in "
                 "the future, and every clone file OK"),
        "attest": None,
    },
}

ATTESTATIONS = {
    A_PRIVATE: "the notifier has its own Slack app, and its channel is private: a second account "
               "could not find or join it (CK-N1)",
    A_FIRST_PING: "one throwaway agent:blocked mark became one ping whose link opened the ticket, "
                  "and the label landed (CK-N4)",
}

NEVER = [
    "Never merge a pull request, and never approve one.",
    "Never apply or remove a protected label, and never move a ticket to ready.",
    "Never put the notifier's token in the dispatcher's env file, or under its state root.",
    "Never reword a command a guard blocked. Say that it blocked you, and stop.",
]


def _card_values(conf, flags=""):
    values = dict(CARD_EXAMPLE if conf is None else conf)
    values["PLIST"] = plist_path(values)
    # CK-N5's values are DERIVED, never conf keys of their own: the heartbeat `enable` reads,
    # the log the plist names, the files preflight compares, and the threshold `enable` uses.
    values["HEARTBEAT"] = _q(heartbeat_file(values))
    values["LOG"] = _q(log_file(values))
    values["CLONE_SCRIPTS"] = _q(values["ROLE_KIT_CLONE"].rstrip("/") + "/scripts")
    values["REQUIRED_SCRIPTS"] = " ".join(REQUIRED_SCRIPTS)
    values["STALE_SECONDS"] = str(stale_after_seconds(values))
    # Where the person stands does not decide what a card's commands run: this installer as it
    # was reached, with the options it was given, and the checkout preflight compares (HERE,
    # by full path) — not `./scripts` in whatever directory the card is pasted in.
    values["SELF"] = _self_path()
    # KIT-177: with the reply relay on, the app also reads the channel's threads.
    # KIT-568: the app that needs files:write is the one whose token the notifier posts with.
    values["SCOPE_APP"] = ("the tech lead's Slack app (its card CK-B1)" if split_list(values.get("DM_USER_IDS"))
                           else "the notifier's own app (card CK-N1)")
    values["RELAY_SCOPE"] = ("add chat:write and groups:history (REPLY_RELAY=yes reads the "
                             "channel's threads). Only those two."
                             if values.get("REPLY_RELAY") == "yes"
                             else "add chat:write. Only that one.")
    values["FLAGS"] = flags
    values["CHECKOUT_SCRIPTS"] = shlex.quote(HERE)
    return values


def _fill(line, values):
    for key, val in values.items():
        if isinstance(val, str):
            line = line.replace("${%s}" % key, val)
    return line


def print_card(cid, conf=None, problem=None, flags=""):
    """`problem` is why the conf is not in use. A conf that loaded and was REJECTED is not an
    absent one: the header says which, so the example values below are never read as yours."""
    card = CARDS.get(cid)
    if not card:
        raise SetupError("no such checkpoint card: %r (have %s)" % (cid, ", ".join(sorted(CARDS))))
    values = _card_values(conf, flags)
    say("")
    say("=" * 74)
    say(" %s — %s" % (cid, card["title"]))
    say("=" * 74)
    if conf is None and problem:
        for line in se._wrap("(your conf did NOT load — %s. The values below are the EXAMPLE "
                             "ones, not yours: `verify` lists every problem.)" % problem):
            say(" " + line)
    elif conf is None:
        say(" (no notifier.conf loaded: the values below are the example ones)")
    say("")
    say("WHY THIS IS YOURS")
    for line in se._wrap(card["why"]):
        say("  " + line)
    say("")
    say("WHAT TO DO")
    for line in card["do"]:
        say("  " + _fill(line, values))
    say("")
    say("GOOD: %s" % _fill(card["good"], values))
    if card["attest"]:
        say("SIGN-OFF: %s — %s" % (card["attest"], ATTESTATIONS[card["attest"]]))
    say("")
    say("NEVER")
    for line in NEVER:
        say("  " + line)
    say("")


# --------------------------------------------------------------------------- #
# Agent environment, and administrator access
# --------------------------------------------------------------------------- #
def agent_markers(env=None):
    """Presence, not truthiness: a marker set to the empty string is set."""
    env = os.environ if env is None else env
    return [m for m in AGENT_ENV_MARKERS if m in env]


def _self_path():
    try:
        return os.path.relpath(os.path.abspath(__file__), os.getcwd())
    except ValueError:
        return os.path.abspath(__file__)


def invocation_flags(conf_path, state_home):
    """The options this run was given, as every command it prints must repeat them: ` --conf X`
    and ` --state Y`, each only when it is not the default. A printed command that dropped them
    would run against notifier.conf and the default ledger — a key hand-off among them, which a
    person pastes with the tracker key in hand (KIT-187)."""
    flags = ""
    if conf_path != DEFAULT_CONF:
        flags += " --conf " + shlex.quote(conf_path)
    if state_home != DEFAULT_STATE_HOME:
        flags += " --state " + shlex.quote(state_home)
    return flags


def invoke(sub, flags=""):
    """This installer's command line, as a person types it from where they stand now."""
    return "python3 %s %s%s" % (_self_path(), sub, flags)


def refuse_if_agent(action, env=None):
    found = agent_markers(env)
    if not found:
        return None
    raise Refusal(
        "REFUSED: %s is a mutating action and this is an agent environment (%s set).\n"
        "  A session that installs its own supervision, or signs a person's sign-off, is the\n"
        "  thing this refusal exists to prevent. There is no override flag. (Scrubbing these\n"
        "  variables is not an override either: it is the deliberate act this refusal makes\n"
        "  visible.)\n"
        "  A PERSON runs this, in a terminal:  python3 %s %s\n"
        "  Read-only meanwhile:  verify | status | card <CK-id> | run --dry-run"
        % (action, ", ".join(found), _self_path(), action))


def _sudo_validate():
    try:
        return subprocess.run(["sudo", "-v"]).returncode
    except FileNotFoundError:
        return 127


def _sudo_refresh():
    try:
        return subprocess.run(["sudo", "-n", "-v"], capture_output=True).returncode
    except FileNotFoundError:
        return 127


class SudoOnce(object):
    """Administrator access, asked for ONCE, with the reason on the line above the prompt, and
    kept fresh by a daemon thread (`sudo -n -v`, which can never prompt) until this process
    exits. The Stage E installer's shape, with this installer's own words."""

    def __init__(self, validate=None, refresh=None, interval=60, probe=None):
        self._validate = validate or (lambda: _sudo_validate())
        self._refresh = refresh or _sudo_refresh
        # Is a password already live in this terminal? `sudo -n -v` can never prompt.
        # A session given a stand-in password (a selftest) never probes the real sudo.
        self._probe = probe or (_sudo_refresh if validate is None else (lambda: 1))
        self._interval = interval
        self.acquisitions = 0
        self.held = False
        self._stop = None

    def _live(self):
        # Only an exit 0 is live. A password needed, no sudo, or a probe that failed to
        # look is today's banner and prompt.
        try:
            return self._probe() == 0
        except Exception:
            return False

    def acquire(self, why, resume):
        if self.held:
            return True
        if self._live():
            # ALREADY LIVE — an earlier step of the same run asked a moment ago, in this
            # terminal. Held and kept fresh, with no second banner claiming to ask again.
            self._hold()
            return True
        self.acquisitions += 1
        say("")
        say("-" * 74)
        say("ADMINISTRATOR PASSWORD — asked for ONCE, here, and not again this run.")
        say("-" * 74)
        say("This command reads the machine as the role account (sudo -u) and asks launchd")
        say("about the job as root. Asked as it went, it would interrupt you mid-run —")
        say("including right after the hidden prompt for the Slack token, where two password")
        say("boxes in a row look alike. Nothing has been changed yet.")
        say("")
        say("WHY IT IS NEEDED: %s" % why)
        rc = self._validate()
        if rc != 0:
            raise NoPrivilege(
                "NO ADMINISTRATOR ACCESS — nothing was attempted, and nothing was changed.\n"
                "  %s\n"
                "  Fix that and run the same command again:\n"
                "      python3 %s %s"
                % ("`sudo` is not on this machine." if rc == 127 else
                   "`sudo` refused (exit %d): no password, a wrong one, or not an administrator."
                   % rc, _self_path(), resume))
        self._hold()
        return True

    def hold_if_live(self):
        """True — held, and kept fresh — when an administrator session is already live in this
        terminal; False when none is. NEVER ASKS: `check` and `apply` ask nothing, the Mac
        password included, so they come here and never to `acquire` (KIT-850)."""
        if self.held:
            return True
        if self._live():
            self._hold()
            return True
        return False

    def _hold(self):
        self.held = True
        self._stop = threading.Event()
        thread = threading.Thread(target=self._keepalive, name="sudo-keepalive")
        thread.daemon = True
        thread.start()
        atexit.register(self.release)
        return True

    def _keepalive(self):
        while not self._stop.wait(self._interval):
            if self._refresh() != 0:
                return

    def release(self):
        if self._stop is not None:
            self._stop.set()


PRIVILEGED_COMMANDS = ("run", "verify")


def acquire_privilege(ctx, command, dry_run):
    if command not in PRIVILEGED_COMMANDS or ctx.agent:
        return False
    if command == "verify":
        why = "`verify` re-measures the notifier as the %s role account and as root. It changes nothing."
    elif dry_run:
        why = "`run --dry-run` measures the notifier as the %s role account and as root. It changes nothing."
    else:
        why = ("`run` writes the token and the config as the %s role account, and installs one "
               "system LaunchDaemon. It never loads it.")
    ctx.sudo.acquire(why % ctx.account, command + (" --dry-run" if dry_run else "") + ctx.flags)
    return True


# --------------------------------------------------------------------------- #
# The context every step is handed
# --------------------------------------------------------------------------- #
class Ctx(object):
    def __init__(self, conf, runner, state, env=None, tty=False, transport_factory=None,
                 token_reader=None, sudo=None):
        self.conf = conf
        self.runner = runner
        self.state = state
        self.env = os.environ if env is None else env
        self.agent = agent_markers(self.env)
        self.tty = bool(tty) and not self.agent
        self.transport_factory = transport_factory or TrackerReader
        self.token_reader = token_reader or (lambda prompt: getpass.getpass(prompt))
        self.sudo = sudo or SudoOnce()
        self.may_prompt = True
        self.record = not self.agent
        self.role_home = None
        self.ids = json.loads(json.dumps(state.data.get("ids") or {}))
        self.notes_out = {}
        self.held = []
        self.composed = None
        self.config_current = False
        self.job_current = False
        self.plist_changed = False
        self.loaded = None
        self.loaded_interval = None
        # True once THIS process has run the rehearsal, so `enable` can say whose dry heartbeat
        # it is looking at rather than leaving the operator to guess.
        self.rehearsed = False
        self.clock = time.time
        # KIT-330: the awake clock and the boot time, which a beat is aged in awake time by. They
        # are hooks so a selftest can say how long the machine slept.
        self.awake_clock = hbm._awake_clock
        self.boot_wall = hbm._boot_wall
        # The --conf and --state this run was given (`invocation_flags`), repeated by every
        # command it prints. `main` sets them; empty means the defaults.
        self.flags = ""
        # The command the operator typed, so a printed remedy repeats THAT one: a key hand-off
        # that says `run` to someone reading a dry run would have them change the machine.
        self.command = "run"
        # This checkout's scripts, which preflight holds the role account's clone to.
        self.checkout_scripts = HERE
        # KIT-850. `auto` is `check` and `apply`: the enable step may switch a job on, and a
        # person step is named, never printed as a card. `answer_token` is the chat token from
        # `apply`'s answers, held for scrubbing like a typed one. `ceiling` is the first-pass
        # ceiling from the parts list (None with `ceiling_why`). `first_pass` is (messages,
        # exit) from a rehearsal run in THIS pass. `left_off` is the one line saying why a job
        # stays off. `no_sudo_why` says why `check` holds no administrator session: every row
        # that needs one is then NOT MEASURED. `row_cards` is each blocked row's card.
        self.auto = False
        self.answer_token = None
        self.ceiling, self.ceiling_why = None, "not read on this pass"
        self.first_pass = None
        self.left_off = None
        self.no_sudo_why = None
        self.row_cards = {}

    @property
    def account(self):
        return self.conf["ROLE_ACCOUNT"]

    @property
    def cannot_sudo(self):
        """Nothing that needs `sudo` is attempted: under a model, or in a `check` that holds no
        administrator session and never asks for one."""
        return bool(self.agent) or bool(self.no_sudo_why)

    def scrub(self, text):
        return scrub(text, self.held)

    def not_measured(self, what):
        if not self.agent and self.no_sudo_why:
            return Unknown(
                "NOT MEASURED — %s needs `sudo`, and %s." % (what, self.no_sudo_why),
                "hold an administrator session in this terminal first (`sudo -v`), then run the "
                "same command again")
        return Unknown(
            "NOT MEASURED — this is an agent environment (%s set), and %s needs `sudo`, which "
            "nothing here runs under a model. A person running the same command measures it."
            % (", ".join(self.agent), what),
            "run the same command in your own terminal")

    def as_role(self, script, what, stdin=None, why=None, secret_stdin=False, timeout=300):
        if self.cannot_sudo:
            raise self.not_measured(what)
        return self.runner.as_role(self.account, script, stdin=stdin, why=why, timeout=timeout,
                                   secret_stdin=secret_stdin)

    def as_root(self, argv, what, why=None):
        if self.cannot_sudo:
            raise self.not_measured(what)
        return self.runner.as_root(argv, why=why)


def _last_line(text):
    lines = [l.strip() for l in (text or "").strip().splitlines() if l.strip()]
    return lines[-1] if lines else "(no output)"


# --------------------------------------------------------------------------- #
# Steps. Each returns (ok, detail, notes) or raises Blocked / Unknown / SetupError.
# ok=True is ALREADY-DONE; ok=False is DONE under `run` and WOULD-CHANGE otherwise.
# --------------------------------------------------------------------------- #
# The clone's copy of each script the job runs, hashed in the role account's shell: one line
# per script, `sha256 <digest> <name>`, `missing <name>`, `unreadable <name>`, or `nohash
# <name>` when no digest came back. That last one is its own word so a missing tool reads as
# NOT MEASURED, never as a mismatch. BSD `shasum` or GNU `sha256sum`, branched on `uname`
# like the `stat` calls below, because the selftest runs this text through /bin/sh where CI
# runs. It reads code, never a credential.
CLONE_HASH_SH = (
    'c=@DIR@; case "$(uname)" in Darwin) h="shasum -a 256";; *) h=sha256sum;; esac; '
    'for s in @FILES@; do f="$c/$s"; '
    'if [ ! -f "$f" ]; then echo "missing $s"; '
    'elif [ ! -r "$f" ]; then echo "unreadable $s"; '
    'else d=$($h < "$f" 2>/dev/null | cut -c1-64); '
    'if [ ${#d} -eq 64 ]; then echo "sha256 $d $s"; else echo "nohash $s"; fi; fi; done')
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def parse_clone_hashes(text):
    """{script: (verdict, digest or None)} from CLONE_HASH_SH's lines. A line of any other
    shape is ignored, so a script it names nothing about stays unmeasured."""
    found = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "sha256" and _SHA256_RE.match(parts[1]):
            found[parts[2]] = ("sha256", parts[1])
        elif len(parts) == 2 and parts[0] in ("missing", "unreadable", "nohash"):
            found[parts[1]] = (parts[0], None)
    return found


def checkout_hashes(root):
    """{script: sha256 hex, or None when it cannot be read} for REQUIRED_SCRIPTS under `root`,
    this checkout's `scripts/` directory."""
    out = {}
    for name in REQUIRED_SCRIPTS:
        try:
            with open(os.path.join(root, name), "rb") as fh:
                out[name] = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            out[name] = None
    return out


def step_preflight(ctx, apply_it):
    conf, r = ctx.conf, ctx.runner
    problems, measured, unmeasured, notes = [], ["conf valid"], [], []

    home = r.read(["dscl", ".", "-read", "/Users/" + ctx.account, "NFSHomeDirectory"])
    if home.ok and "NFSHomeDirectory:" in home.out:
        value = home.out.split("NFSHomeDirectory:", 1)[1].strip().splitlines()[0].strip()
        if value.startswith("/") and value != "/" and _PATH_RE.match(value):
            ctx.role_home = value
            measured.append("role home %s" % value)
            problems.extend(path_problems(conf, value))
        else:
            problems.append("the directory service names %r as %s's home, which this installer "
                            "will not put in a plist" % (value, ctx.account))
    else:
        problems.append("the role account %r does not resolve (`dscl . -read /Users/%s`). This "
                        "installer creates no account: install the dispatcher and Stage E first"
                        % (ctx.account, ctx.account))

    selftest_run = r.read([sys.executable, os.path.join(HERE, NOTIFIER_SCRIPT), "--selftest"],
                          timeout=300)
    last = _last_line((selftest_run.out or "") + "\n" + (selftest_run.err or ""))
    if selftest_run.ok:
        measured.append("the notifier's own selftest passed from this checkout (%s)" % last[:60])
    else:
        problems.append("the notifier's own selftest FAILED from this checkout (exit %d): %s — "
                        "the job would run code that does not pass its own battery"
                        % (selftest_run.rc, last[:160]))

    for key, rule in (("DISPATCHER_ENV_FILE", "ENV_FILE is not the dispatcher's own env file"),
                      ("DISPATCHER_STATE_ROOT", "no notifier path is under the dispatcher's "
                                                "state root")):
        if not conf.get(key):
            notes.append("%s is empty, so the rule '%s' was NOT checked against a path. Set it in "
                         "notifier.conf to have it checked." % (key, rule))

    clone = conf["ROLE_KIT_CLONE"].rstrip("/")
    if ctx.cannot_sudo:
        unmeasured.append("whether %s/scripts carries %s, byte for byte as this checkout does, and "
                          "whether %s can run /usr/bin/python3 — both need `sudo -u %s`"
                          % (clone, ", ".join(REQUIRED_SCRIPTS), ctx.account, ctx.account))
    else:
        res = r.as_role(ctx.account, CLONE_HASH_SH.replace("@DIR@", _q(clone + "/scripts"))
                        .replace("@FILES@", " ".join(REQUIRED_SCRIPTS)))
        if not res.ok:
            unmeasured.append("the clone could not be read as %s (exit %d): %s"
                              % (ctx.account, res.rc, (res.err or res.out).strip()[:160]))
        else:
            theirs = parse_clone_hashes(res.out)
            mine = checkout_hashes(ctx.checkout_scripts)
            verdict = dict((s, (theirs.get(s) or ("nohash", None))) for s in REQUIRED_SCRIPTS)
            missing = [s for s in REQUIRED_SCRIPTS if verdict[s][0] == "missing"]
            unreadable = [s for s in REQUIRED_SCRIPTS if verdict[s][0] == "unreadable"]
            unhashed = [s for s in REQUIRED_SCRIPTS if verdict[s][0] == "nohash"]
            unread_here = [s for s in REQUIRED_SCRIPTS if not mine.get(s)]
            differ = [s for s in REQUIRED_SCRIPTS if verdict[s][0] == "sha256" and mine.get(s)
                      and verdict[s][1] != mine[s]]
            if missing:
                problems.append("the role account's clone at %s lacks scripts/%s. The change that "
                                "ships the notifier is not in that clone yet: merge it, then let "
                                "the Stage E installer's `run` move the clone (its `code` step)"
                                % (clone, ", scripts/".join(missing)))
            if unreadable:
                problems.append("the role account's clone at %s holds scripts/%s, which %s cannot "
                                "read — and the job runs as that account"
                                % (clone, ", scripts/".join(unreadable), ctx.account))
            # PRESENCE IS NOT ENOUGH. The selftest above ran from THIS checkout; a clone that is
            # behind it, or ahead, runs code that battery never passed. Only the files the job
            # runs are compared, so a merge that touches none of them never blocks.
            if differ:
                problems.append("the role account's clone at %s holds a different scripts/%s from "
                                "this checkout's (sha256, read as %s). The notifier's selftest "
                                "passed HERE, so the job would run code it never passed. Bring "
                                "the two level: this checkout at the commit you mean to run, and "
                                "the clone moved by the Stage E installer's `run` (its `code` "
                                "step). Only the %d files the notifier runs are compared"
                                % (clone, ", scripts/".join(differ), ctx.account,
                                   len(REQUIRED_SCRIPTS)))
            if unhashed or unread_here:
                unmeasured.append("could not hash %s, so whether the clone runs this checkout's "
                                  "notifier is NOT MEASURED"
                                  % "; ".join(filter(None, (
                                      "scripts/%s in the clone as %s (no digest from `shasum` or "
                                      "`sha256sum`)" % (", scripts/".join(unhashed), ctx.account)
                                      if unhashed else "",
                                      "scripts/%s in this checkout" % ", scripts/".join(unread_here)
                                      if unread_here else ""))))
            if not (missing or unreadable or differ or unhashed or unread_here):
                measured.append("the clone's %d notifier files are byte for byte this checkout's "
                                "(sha256, read as %s)" % (len(REQUIRED_SCRIPTS), ctx.account))
        py = r.as_role(ctx.account, "/usr/bin/python3 -V")
        if not py.ok:
            problems.append("%s cannot run /usr/bin/python3 (exit %d): %s — the job's command uses "
                            "Apple's interpreter by full path"
                            % (ctx.account, py.rc, (py.err or py.out).strip()[:160]))

    # A row that fails or cannot measure still says what it DID measure, and what it did not
    # check: the notes would otherwise die with the exception.
    if problems:
        raise SetupError("preflight found %d problem(s) — all of them, in one pass:\n%s%s\n"
                         "  MEASURED: %s%s"
                         % (len(problems), "\n".join("  - " + p for p in problems),
                            "".join("\n  NOT MEASURED: " + u for u in unmeasured),
                            "; ".join(measured), "".join("\n  NOT CHECKED: " + n for n in notes)))
    if unmeasured:
        raise Unknown("measured: %s. NOT MEASURED%s: %s.%s"
                      % ("; ".join(measured),
                         " (agent environment: %s set)" % ", ".join(ctx.agent) if ctx.agent else
                         " (%s)" % ctx.no_sudo_why if ctx.no_sudo_why else "",
                         "; ".join(unmeasured), "".join(" NOT CHECKED: " + n for n in notes)),
                      "a person runs the same command in their own terminal")
    return True, "; ".join(measured), notes


def step_slack_app(ctx, apply_it):
    dms = split_list(ctx.conf.get("DM_USER_IDS"))
    if dms:
        # KIT-296: no app and no channel of the notifier's own to sign for. The pages go
        # through the tech lead's Slack app, to each person's direct message, so CK-N1's
        # private-channel sign-off does not apply.
        notes = ["Pages go to the direct messages of %s, through the tech lead's Slack app. The "
                 "tech lead's card CK-B1 makes that app, and it needs chat:write and im:write. "
                 "There is no channel, so there is no private-channel sign-off. Set the "
                 "tech lead's own DM_USER_IDS to the same ids (KIT-295 or later). The notifier's "
                 "own app can be retired. Archive the old channel only once CHANNEL_IDS in "
                 "bridge.conf no longer lists it." % ", ".join(dms)]
        if ctx.conf["CHAT_TOKEN_ENV"] != BRIDGE_CHAT_TOKEN_ENV:
            notes.append("CHAT_TOKEN_ENV is %s, not the tech lead's own %s. The pages go through "
                         "the tech lead's app, so this should name the tech lead's token. Leave it "
                         "only if your tech lead stores its token under that name."
                         % (ctx.conf["CHAT_TOKEN_ENV"], BRIDGE_CHAT_TOKEN_ENV))
        return True, ("DM mode: pages go through the tech lead's Slack app (its card CK-B1); no "
                      "channel to sign for"), notes
    rec = (ctx.state.data.get("attestations") or {}).get(A_PRIVATE)
    if not rec:
        raise Blocked("CK-N1")
    relay_notes = []
    if ctx.conf.get("REPLY_RELAY") == "yes":
        relay_notes = ["REPLY_RELAY=yes: this app also needs the groups:history scope, to read "
                       "the private channel's threads. Add it under OAuth & Permissions, then "
                       "reinstall the app to the workspace (KIT-177)"]
    if rec.get("channel_id") != ctx.conf["CHAT_CHANNEL_ID"]:
        raise Blocked("CK-N1", "the private-channel sign-off names channel %s and the conf now "
                               "names %s — check the channel you mean and sign again"
                      % (rec.get("channel_id"), ctx.conf["CHAT_CHANNEL_ID"]))
    return True, ("signed %s by %s: a separate app, and channel %s is private"
                  % (str(rec.get("at"))[:10], rec.get("initials"), rec.get("channel_id"))), relay_notes


# The env file, judged INSIDE the role account's shell. It prints a verdict per name — ok,
# short, wrong-shape or absent — and never a value, so no credential reaches this process, its
# stdout or a transcript. `stat` is branched on `uname` (BSD `-f`, GNU `-c`), as in the Stage E
# installer, because the selftest runs this exact text through /bin/sh where CI runs.
CRED_PROBE_SH = (
    'f=@ENV@; [ -f "$f" ] || exit 9; '
    'case "$(uname)" in '
    'Darwin) m=$(stat -f %Lp "$f"); o=$(stat -f %Su "$f");; '
    '*) m=$(stat -c %a "$f"); o=$(stat -c %U "$f");; esac; '
    'chat=absent; key=absent; writer=absent; '
    'while IFS= read -r line || [ -n "$line" ]; do '
    'line=${line#export }; k=${line%%=*}; v=${line#*=}; '
    '[ "$k" = "$line" ] && continue; '
    'case "$k" in '
    '@CHAT@) case "$v" in xoxb-*) if [ ${#v} -ge @MIN@ ]; then chat=ok; else chat=short; fi;; '
    '*) chat=wrong-shape;; esac;; '
    '@KEY@) if [ ${#v} -ge @MIN@ ]; then key=ok; else key=short; fi;; '
    '@WRITER@'
    'esac; done < "$f"; '
    'printf "mode=%s owner=%s chat=%s key=%s writer=%s\\n" "$m" "$o" "$chat" "$key" "$writer"'
)

# The token, written by the role account's shell from STDIN. Every other line of the file is
# kept; every line for this name is replaced by one. `printf` and `read` are shell builtins, so
# the value is never in any process's argv. Exit 6 is a value the shell itself refused, 7 is no
# value on stdin, 5 is a file it could not write — or a DIRECTORY at the file's path, which `mv`
# would otherwise fill and call a success.
#
# The file is SHARED with the Stage E installer's two credentials, so keeping every other line
# is the contract, and the Stage E installer's own writer keeps it the same way (KIT-171).
# `-a` because one NUL byte makes grep print "Binary file … matches" in place of every line and
# exit 0: that sentence, then the token, would become the whole file.
CRED_WRITE_SH = (
    'umask 077; f=@ENV@; d=$(dirname "$f"); '
    '[ -d "$d" ] || mkdir -p -m 700 "$d" || exit 5; [ -d "$f" ] && exit 5; '
    'IFS= read -r v || [ -n "$v" ] || exit 7; '
    'case "$v" in xoxb-*) ;; *) exit 6;; esac; [ ${#v} -ge @MIN@ ] || exit 6; '
    't="$f.notifier-setup.$$"; '
    '( if [ -f "$f" ]; then grep -a -v -E "^(export[[:space:]]+)?@CHAT@=" "$f"; '
    '[ $? -le 1 ] || exit 5; fi; printf "%s=%s\\n" "@CHAT@" "$v" ) > "$t" '
    '|| { rm -f "$t"; exit 5; }; '
    'chmod 600 "$t" && mv -f "$t" "$f" || { rm -f "$t"; exit 5; }'
)


def _cred_script(template, conf):
    # KIT-297: with WRITER=yes the probe also says whether the writer's token is in the file.
    # By NAME only: its arm never touches the value, which this installer does not judge.
    writer_arm = ("%s) writer=set;; " % conf["WRITER_TOKEN_ENV"]
                  if conf.get("WRITER") == "yes" else "")
    return (template.replace("@ENV@", _q(conf["ENV_FILE"]))
            .replace("@CHAT@", conf["CHAT_TOKEN_ENV"])
            .replace("@KEY@", conf["LINEAR_KEY_ENV"])
            .replace("@WRITER@", writer_arm)
            .replace("@MIN@", str(TOKEN_MIN_LEN)))


def parse_cred_probe(text):
    for line in (text or "").splitlines():
        if line.startswith("mode="):
            return dict(p.split("=", 1) for p in line.split() if "=" in p)
    return None


_VERDICT = {"absent": "is not in the file", "short": "is under %d characters" % TOKEN_MIN_LEN,
            "wrong-shape": "does not start %s — a bot token does; a user token would post as a "
                           "person" % TOKEN_PREFIX}


def _probe_credentials(ctx):
    conf = ctx.conf
    res = ctx.as_role(_cred_script(CRED_PROBE_SH, conf),
                      what="reading %s (names, lengths and shapes — never a value)"
                           % conf["ENV_FILE"])
    if res.rc == 9:
        return {"mode": "", "owner": "", "chat": "absent", "key": "absent", "exists": False}
    if not res.ok:
        raise Unknown("the env file %s could not be read as %s (exit %d): %s"
                      % (conf["ENV_FILE"], ctx.account, res.rc,
                         ctx.scrub((res.err or res.out).strip())[:200]),
                      "fix that and run the same command again. Nothing was written: an "
                      "unreadable env file is not an absent one.")
    facts = parse_cred_probe(res.out)
    if not facts:
        raise Unknown("the env-file probe printed no verdict", "run the same command again")
    facts["exists"] = True
    return facts


# KIT-568: with PAGE_IMAGES=yes the chat token must hold files:write. Slack's auth.test needs no
# scope and names the token's scopes in its `x-oauth-scopes` header. The role account's shell
# reads the token from the env file and hands it to curl on STDIN (`-K -`), so it is in no
# process's argv and never reaches this process: only the header's scope list is printed.
SCOPE_PROBE_SH = (
    'f=@ENV@; t=; while IFS= read -r line || [ -n "$line" ]; do line=${line#export }; '
    'case "$line" in @CHAT@=*) t=${line#*=};; esac; done < "$f"; '
    '[ -n "$t" ] || { echo "scopes-probe=no-token"; exit 0; }; '
    'h=$(printf \'header = "Authorization: Bearer %s"\\n\' "$t" '
    '| curl -sS -m 20 -o /dev/null -D - -K - @BASE@/auth.test 2>/dev/null) '
    '|| { echo "scopes-probe=unreachable"; exit 0; }; '
    'printf "%s\\n" "$h" | tr -d "\\r" '
    '| sed -n "s/^[Xx]-[Oo][Aa][Uu][Tt][Hh]-[Ss][Cc][Oo][Pp][Ee][Ss]: */scopes=/p" | head -1; '
    'echo "scopes-probe=done"'
)


def page_images_scope(ctx):
    """The note for a granted files:write. Blocked on CK-N6 when Slack says the token lacks it;
    Unknown when Slack could not be asked or named no scopes: never read as granted."""
    conf = ctx.conf
    script = (SCOPE_PROBE_SH.replace("@ENV@", _q(conf["ENV_FILE"]))
              .replace("@CHAT@", conf["CHAT_TOKEN_ENV"])
              .replace("@BASE@", _q(conf["CHAT_API_BASE"].rstrip("/"))))
    res = ctx.as_role(script, what="asking Slack's auth.test which scopes %s holds (no value printed)"
                                    % conf["CHAT_TOKEN_ENV"])
    lines = (res.out or "").splitlines() if res.ok else []
    probe = next((l.split("=", 1)[1] for l in lines if l.startswith("scopes-probe=")), None)
    scopes = next((l.split("=", 1)[1] for l in lines if l.startswith("scopes=")), None)
    if probe != "done":
        raise Unknown("PAGE_IMAGES=yes, and Slack could not be asked which scopes %s holds (%s)"
                      % (conf["CHAT_TOKEN_ENV"], probe or "the probe did not finish"),
                      "run the same command again where the role account can reach Slack")
    if scopes is None:
        raise Unknown("PAGE_IMAGES=yes, and Slack's answer named no scopes for %s: the token may "
                      "not be the app's bot token" % conf["CHAT_TOKEN_ENV"],
                      "check the token, then run the same command again")
    held = sorted(set(x.strip() for x in scopes.split(",") if x.strip()))
    if "files:write" not in held:
        raise Blocked("CK-N6", "Slack says %s holds %s, and not files:write"
                      % (conf["CHAT_TOKEN_ENV"], ", ".join(held) or "no scopes"))
    return "PAGE_IMAGES=yes: Slack says %s holds files:write, so pages can carry screenshots" \
        % conf["CHAT_TOKEN_ENV"]


def step_credentials(ctx, apply_it):
    conf = ctx.conf
    chat_env, key_env = conf["CHAT_TOKEN_ENV"], conf["LINEAR_KEY_ENV"]
    facts = _probe_credentials(ctx)
    if facts.get("key") != "ok":
        raise SetupError(
            "%s %s %s. The tracker key belongs to the Stage E installer, which writes that file: "
            "run `python3 scripts/pipeline_stage_e_setup.py run` first. This installer never asks "
            "for it and never writes it."
            % (key_env, "is not in" if facts.get("key") == "absent" else "is too short in",
               conf["ENV_FILE"] if facts["exists"] else conf["ENV_FILE"] + " (there is no such file)"))
    if facts.get("owner") != ctx.account:
        raise SetupError("%s is owned by %r, not %r. A chmod does not fix an owner, and rewriting "
                         "someone else's credential file is not this installer's to do"
                         % (conf["ENV_FILE"], facts.get("owner"), ctx.account))
    # KIT-297: with the writer on, its token must be in the same file. The Slack bridge's
    # installer writes it there, for both jobs; this one never asks for it and never writes
    # it. It is judged by its NAME alone: its value is never read, not even in that account's
    # shell.
    notes = []
    if conf.get("WRITER") == "yes":
        if facts.get("writer") != "set":
            raise SetupError(
                "WRITER=yes, but %s is not in %s. The writer's token is the tech lead "
                "installer's to write, for both jobs, which share that file. Run its "
                "writer-token step, `python3 scripts/pipeline_bridge_setup.py writer-token`, "
                "then run this again. This installer never asks for it and never writes it."
                % (conf["WRITER_TOKEN_ENV"], conf["ENV_FILE"] if facts["exists"]
                   else conf["ENV_FILE"] + " (there is no such file)"))
        notes.append("%s, the writer's token, is in %s by name. The tech lead installer wrote it; "
                     "its value was not read." % (conf["WRITER_TOKEN_ENV"], conf["ENV_FILE"]))
    if facts.get("chat") == "ok":
        if conf.get("PAGE_IMAGES") == "yes":
            notes.append(page_images_scope(ctx))
        if ctx.answer_token is not None:
            # Parity with the hidden prompt, which asks only for a token that is missing: a
            # usable one is never replaced by an answer. Said, so the answer is not silently lost.
            notes.append("the answers carried a %s, and %s already holds a usable one, so it was "
                         "not written. Nothing here replaces a working token."
                         % (chat_env, conf["ENV_FILE"]))
        if facts.get("mode") == "600":
            return True, ("%s: mode 600, owned by %s; %s and %s both set — shapes judged in that "
                          "account's shell, no value read" % (conf["ENV_FILE"], ctx.account,
                                                              chat_env, key_env)), notes
        if not apply_it:
            return False, "%s is mode %s, want 600" % (conf["ENV_FILE"], facts.get("mode")), notes
        res = ctx.as_role("chmod 600 %s" % _q(conf["ENV_FILE"]), what="tightening the env file",
                          why="tighten %s to mode 600" % conf["ENV_FILE"])
        if not res.ok:
            raise SetupError("could not tighten %s to mode 600 (exit %d): %s"
                             % (conf["ENV_FILE"], res.rc, (res.err or "").strip()[:200]))
        return False, "%s re-tightened to mode 600" % conf["ENV_FILE"], notes

    verdict = _VERDICT.get(facts.get("chat"), "is not usable")
    if not apply_it:
        if ctx.auto:
            # `check` speaks for `apply`, which asks nothing: the token comes in its answers or
            # it is a person's. The one command passes none today, so this is a card, not work.
            raise Blocked("CK-N2", "%s %s. `apply` writes it only when its answers carry it; "
                                   "otherwise it is yours" % (chat_env, verdict))
        return False, ("%s %s — `run` would ask for it at a hidden prompt and write it, mode 600"
                       % (chat_env, verdict)), notes
    if ctx.auto:
        # KIT-850: from the answers on standard input, never a prompt. Already held for
        # scrubbing since the answers were read, so an echo of it anywhere is withheld.
        if ctx.answer_token is None:
            raise Blocked("CK-N2", "%s %s, and `apply`'s answers carried no token"
                          % (chat_env, verdict))
        val = ctx.answer_token.strip()
        say("")
        say("  %s %s. The token in the answers goes to the role account's shell on stdin," % (chat_env, verdict))
        say("  which writes it into %s at mode 600 and keeps every other line." % conf["ENV_FILE"])
        say("  Nothing is echoed or kept here.")
    else:
        if not (ctx.tty and ctx.may_prompt):
            raise Blocked("CK-N2", "%s %s, and this run has no terminal to ask at" % (chat_env, verdict))

        say("")
        say("  %s %s. It goes to the role account's shell on stdin, which writes it into" % (chat_env, verdict))
        say("  %s at mode 600 and keeps every other line. Never into the dispatcher's own env" % conf["ENV_FILE"])
        say("  file, which is copied unscrubbed into every session; never under the dispatcher's")
        say("  state root, where session readability is unmeasured. Nothing is echoed or kept here.")
        # KIT-296: in DM mode the token is the Slack bridge app's, which the pages go through.
        whose = ("the tech lead's Slack app's bot token" if split_list(conf.get("DM_USER_IDS"))
                 else "the notifier's OWN bot token")
        val = (ctx.token_reader("  paste %s — %s, xoxb-... (hidden): " % (chat_env, whose))
               or "").strip()
    say("  %s: %d chars, %s" % (chat_env, len(val), "starts %s" % TOKEN_PREFIX
                                if val.startswith(TOKEN_PREFIX) else "does NOT start %s" % TOKEN_PREFIX))
    if len(val) < TOKEN_MIN_LEN or not _TOKEN_RE.match(val):
        raise SetupError("%s is %d characters and %s. Nothing was written. (The value is not shown.)"
                         % (chat_env, len(val), "is not an xoxb- bot token of letters, digits and "
                                                "dashes" if len(val) >= TOKEN_MIN_LEN else "too short"))
    ctx.held.append(val)
    res = ctx.as_role(_cred_script(CRED_WRITE_SH, conf), what="writing the token",
                      stdin=val + "\n", secret_stdin=True,
                      why="write %s into %s (mode 600), replacing any line for that name"
                          % (chat_env, conf["ENV_FILE"]))
    del val
    if res.skipped:
        return False, "would write %s into %s" % (chat_env, conf["ENV_FILE"]), notes
    if not res.ok:
        raise SetupError("could not write %s into %s as %s (exit %d: %s). The file was not replaced."
                         % (chat_env, conf["ENV_FILE"], ctx.account, res.rc,
                            {5: "the file could not be written", 6: "the shell refused the value",
                             7: "no value arrived on stdin"}.get(res.rc, "see above")))
    again = _probe_credentials(ctx)
    if again.get("chat") != "ok" or again.get("mode") != "600":
        raise SetupError("%s was written, and reading it back as %s says %s, mode %s"
                         % (chat_env, ctx.account, again.get("chat"), again.get("mode")))
    # The one line this store must keep that the probe can see: a write that lost the tracker
    # key lost the Stage E installer's lines with it, and is not "every other line kept".
    if again.get("key") != "ok":
        raise SetupError("%s was written, and reading %s back as %s: %s %s. The store did not "
                         "keep the file's other lines; the Stage E installer's `run` stores that "
                         "key again"
                         % (chat_env, conf["ENV_FILE"], ctx.account, key_env,
                            _VERDICT.get(again.get("key"), "not usable")))
    return False, "%s written into %s, mode 600; every other line kept" % (chat_env, conf["ENV_FILE"]), notes


def step_labels(ctx, apply_it):
    conf = ctx.conf
    actors_conf = split_list(conf["EXECUTOR_ACTOR_IDS"])
    monitors_conf = split_list(conf.get("MONITOR_ACTOR_IDS", EXECUTOR_SELF))
    monitors_off = monitors_conf == [MONITOR_OFF]
    if monitors_off:
        monitors_conf = []
    bouncers_conf = split_list(conf.get("BOUNCE_ACTOR_IDS", EXECUTOR_SELF))
    bouncers_off = bouncers_conf == [MONITOR_OFF]
    if bouncers_off:
        bouncers_conf = []
    finders_conf = split_list(conf.get("FINDING_ACTOR_IDS", EXECUTOR_SELF))
    finders_off = finders_conf == [MONITOR_OFF]
    if finders_off:
        finders_conf = []
    wants_self = (EXECUTOR_SELF in actors_conf or EXECUTOR_SELF in monitors_conf
                  or EXECUTOR_SELF in bouncers_conf or EXECUTOR_SELF in finders_conf)
    if ctx.agent:
        raise Unknown(
            "NOT MEASURED — agent environment (%s set): no tracker request is made from a model's "
            "process, with any key, so %s%s were not resolved.%s"
            % (", ".join(ctx.agent), " and ".join(LABEL_KEYS),
               " and `self` (%s)" % ", ".join(
                   k for k, v in (("EXECUTOR_ACTOR_IDS", actors_conf),
                                  ("MONITOR_ACTOR_IDS", monitors_conf),
                                  ("BOUNCE_ACTOR_IDS", bouncers_conf),
                                  ("FINDING_ACTOR_IDS", finders_conf)) if EXECUTOR_SELF in v)
               if wants_self else "",
               " Ids an earlier run recorded are kept, unchecked." if ctx.ids.get("label_ids") else ""),
            "a person runs the same command with $%s in the environment of that ONE command"
            % conf["LINEAR_KEY_ENV"])
    name = conf["LINEAR_KEY_ENV"]
    key = (ctx.env.get(name) or "").strip()
    if not key:
        raise Unknown(
            "NOT MEASURED — $%s is not set in your shell. This step reads the tracker key from YOUR "
            "environment, for this one command; it never reads the role account's file." % name,
            key_hand_off(name, ctx.command))
    ctx.held.append(key)
    api = ctx.transport_factory(key)
    try:
        viewer = api.viewer_id() if wants_self else ""
        found = dict((label, api.labels_named(label)) for label in LABEL_KEYS)
        teams = dict((team, api.team_named(team)) for team in split_list(conf["TEAM_KEYS"]))
    except TrackerError as exc:
        if exc.rejected:
            raise SetupError("the tracker refused the key in $%s (%s). Nothing was resolved. (The "
                             "value is not shown.)" % (name, ctx.scrub(str(exc))))
        raise Unknown("could not ask the tracker: %s" % ctx.scrub(str(exc)),
                      "run the same command again when the tracker can be reached")

    problems, label_ids = [], {}
    for label in LABEL_KEYS:
        exact = [n for n in found[label] if n.get("name") == label]
        workspace = [n for n in exact if not n.get("team")]
        if len(workspace) == 1 and workspace[0].get("id"):
            label_ids[label] = str(workspace[0]["id"])
        elif len(workspace) > 1:
            problems.append("%d workspace labels are named %s; the notifier needs exactly one id"
                            % (len(workspace), label))
        elif exact:
            problems.append("%s exists only as a TEAM label (%s). The pipeline contract wants it "
                            "workspace-scoped (§6), and a team label cannot land on another team's "
                            "ticket; `/setup-board` reports it as a rescope"
                            % (label, ", ".join(sorted(str(n.get("team")) for n in exact))))
        else:
            problems.append("%s does not exist in this workspace. `/setup-board` creates it (the "
                            "pipeline contract's §6 labels); this installer never creates a label"
                            % label)
    # EVERY TEAM KEY IS RESOLVED, because the notifier cannot tell a team that does not exist
    # from a team with nothing to say. Its scan filters `team.key eq <KEY>`, so `TDO` for `TOD`
    # answers with an empty list, every pass, for ever — exit 0, "nothing to do", no ping. The
    # only moment that typo is still visible is here, while a person is watching.
    missing_teams = [k for k in split_list(conf["TEAM_KEYS"]) if not teams.get(k)]
    if missing_teams:
        problems.append("TEAM_KEYS names %s, which this workspace has no team for. The notifier "
                        "would scan %s every pass, find nothing, and report 'nothing to do' — a "
                        "typo reads exactly like a quiet week"
                        % (", ".join(missing_teams), "it" if len(missing_teams) == 1 else "them"))
    def resolve(key, entries):
        out = []
        for actor in entries:
            value = viewer if actor == EXECUTOR_SELF else actor
            if not value:
                problems.append("%s=self, and the tracker named no user for the key" % key)
            elif value not in out:
                out.append(value)
        return out

    actors = resolve("EXECUTOR_ACTOR_IDS", actors_conf)
    # The heartbeat monitor's author, resolved exactly as the executor's is (KIT-156). Whether
    # `self` really IS the monitor's author — the same key — is the handover's to measure.
    monitors = resolve("MONITOR_ACTOR_IDS", monitors_conf)
    # The bounce driver's author, resolved the same way (KIT-225).
    bouncers = resolve("BOUNCE_ACTOR_IDS", bouncers_conf)
    # The finding job's author, resolved the same way (KIT-243).
    finders = resolve("FINDING_ACTOR_IDS", finders_conf)
    if problems:
        raise SetupError("the labels step found %d problem(s):\n%s"
                         % (len(problems), "\n".join("  - " + p for p in problems)))
    before = ctx.ids.get("label_ids") or {}
    changed = [k for k in LABEL_KEYS if before.get(k) and before.get(k) != label_ids[k]]
    ctx.ids = {"label_ids": label_ids, "executor_actor_ids": actors,
               "monitor_actor_ids": monitors, "bounce_actor_ids": bouncers,
               "finding_actor_ids": finders,
               "team_ids": dict((k, str(v.get("id"))) for k, v in sorted(teams.items()) if v)}
    detail = ("%s resolved by exact name at workspace scope (%s); %d executor author id(s)%s; "
              "%d team key(s) resolved (%s); %s"
              % (" and ".join(LABEL_KEYS),
                 ", ".join("%s…" % label_ids[k][:8] for k in LABEL_KEYS), len(actors),
                 ", `self` looked up" if wants_self else "", len(teams),
                 ", ".join(sorted(teams)),
                 "MONITOR_ACTOR_IDS=off" if monitors_off
                 else "%d heartbeat-monitor author id(s)" % len(monitors)))
    detail += ("; BOUNCE_ACTOR_IDS=off" if bouncers_off
               else "; %d bounce-driver author id(s)" % len(bouncers))
    detail += ("; FINDING_ACTOR_IDS=off" if finders_off
               else "; %d finding-job author id(s)" % len(finders))
    if changed:
        detail += "; CHANGED since the ledger: %s" % ", ".join(changed)
    notes = []
    if monitors_off:
        notes.append("MONITOR_ACTOR_IDS=off: the notifier's config names no heartbeat-monitor "
                     "author, so it pages on the daemon-health marks from nobody and says "
                     "`daemon-health marks: OFF` on every pass. A stopped Stage E daemon then "
                     "pages nobody here (KIT-156).")
    if bouncers_off:
        notes.append("BOUNCE_ACTOR_IDS=off: the notifier's config names no bounce-driver author, "
                     "so it pages on the ready-to-merge mark from nobody and says "
                     "`ready-to-merge marks: OFF` on every pass (KIT-225). A spent fix budget "
                     "still pages, but in the general needs-a-person words, and every pass says "
                     "`fixes-spent marks: OFF` (KIT-282).")
    if finders_off:
        notes.append("FINDING_ACTOR_IDS=off: the notifier's config names no finding-job author, "
                     "so it pages on the finding-filed mark from nobody and says "
                     "`finding-filed marks: OFF` on every pass (KIT-243).")
    return True, detail, notes


CONFIG_READ_SH = ('f=@F@; [ -f "$f" ] || exit 9; case "$(uname)" in '
                  'Darwin) m=$(stat -f %Lp "$f");; *) m=$(stat -c %a "$f");; esac; '
                  'printf "mode=%s\\n" "$m"; cat "$f"')
CONFIG_WRITE_SH = ('umask 077; f=@F@; d=$(dirname "$f"); [ -d "$d" ] || mkdir -p -m 700 "$d" || exit 5; '
                   't="$f.notifier-setup.$$"; '
                   '{ cat > "$t" && chmod 600 "$t" && mv -f "$t" "$f"; } || { rm -f "$t"; exit 5; }')


def _read_config_file(ctx):
    """(content, mode) — content None when the file is absent."""
    res = ctx.as_role(CONFIG_READ_SH.replace("@F@", _q(ctx.conf["NOTIFIER_CONFIG"])),
                      what="reading %s to compare it byte for byte" % ctx.conf["NOTIFIER_CONFIG"])
    if res.rc == 9:
        return None, ""
    if not res.ok:
        raise Unknown("%s could not be read as %s (exit %d): %s"
                      % (ctx.conf["NOTIFIER_CONFIG"], ctx.account, res.rc,
                         ctx.scrub((res.err or "").strip())[:160]),
                      "fix that and run the same command again")
    first, _sep, rest = res.out.partition("\n")
    return rest, first.split("=", 1)[1] if first.startswith("mode=") else ""


# Which config keys the notifier in the ROLE ACCOUNT'S CLONE knows, asked of its own source:
# every key the notifier accepts is spelled as a quoted literal in its config table.
CLONE_KEYS_SH = ('f=@F@; [ -f "$f" ] || exit 9; for k in @KEYS@; do '
                 'grep -q "\\"$k\\"" "$f" || echo "missing $k"; done; exit 0')
_CONFIG_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def clone_lacks_keys(ctx, doc):
    """The keys of `doc` the clone's notifier does not know, or [].

    THE CONFIG IS JUDGED BY THIS CHECKOUT'S LOADER, AND RUN BY THE CLONE'S. A key this checkout
    composes and an older clone does not know is refused by the loaded job's loader, so every
    pass exits 2 and no ping goes out — and the dry-run step would say so only after the file
    was written. So the clone is asked first. `monitor_actor_ids` (KIT-156) is the first key
    this can happen to; the check is by the composition, not by a list."""
    keys = sorted(k for k in doc if _CONFIG_KEY_RE.match(k))
    script = ctx.conf["ROLE_KIT_CLONE"].rstrip("/") + "/scripts/" + NOTIFIER_SCRIPT
    res = ctx.as_role(CLONE_KEYS_SH.replace("@F@", _q(script)).replace("@KEYS@", " ".join(keys)),
                      what="asking the clone's notifier which config keys it knows")
    if res.rc == 9:
        raise Unknown("the role account's clone carries no %s, so which config keys it knows could "
                      "not be asked" % script, "clear the preflight row first")
    if not res.ok:
        raise Unknown("the clone's notifier could not be read as %s (exit %d): %s"
                      % (ctx.account, res.rc, ctx.scrub((res.err or "").strip())[:160]),
                      "run the same command again")
    return [l.split(" ", 1)[1] for l in res.out.splitlines() if l.startswith("missing ")]


def monitor_ids_unresolved(conf, ids):
    """Why the ledger's monitor author ids cannot be composed for this conf, or "".

    THE LEDGER IS WHAT THE LAST LABELS STEP RESOLVED, and `verify` never asks for the key, so
    its labels row keeps the ledger's ids unchecked. A ledger from before KIT-156 has no
    monitor ids at all; composing from it would drop `monitor_actor_ids`, reproduce the old
    file byte for byte, and call the page's own end current while the notifier pages on the
    health marks from nobody. `off` needs no lookup, so it is never unresolved; and a named id
    the ledger does not hold is a conf that moved since the labels step."""
    monitors = split_list(conf.get("MONITOR_ACTOR_IDS", EXECUTOR_SELF))
    if monitors == [MONITOR_OFF]:
        return ""
    have = ids.get("monitor_actor_ids") or []
    if not have:
        return "the heartbeat-monitor author ids (MONITOR_ACTOR_IDS)"
    named = [m for m in monitors if m != EXECUTOR_SELF and m not in have]
    if named:
        return "the heartbeat-monitor author ids (MONITOR_ACTOR_IDS now names %s)" % ", ".join(named)
    return ""


def bounce_ids_unresolved(conf, ids):
    """Why the ledger's bounce-driver author ids cannot be composed for this conf, or "" —
    the same rule as the monitor's, for the ready-to-merge mark (KIT-225). A ledger from
    before it has none, so the config waits on the labels step instead of dropping the key."""
    bouncers = split_list(conf.get("BOUNCE_ACTOR_IDS", EXECUTOR_SELF))
    if bouncers == [MONITOR_OFF]:
        return ""
    have = ids.get("bounce_actor_ids") or []
    if not have:
        return "the bounce-driver author ids (BOUNCE_ACTOR_IDS)"
    named = [m for m in bouncers if m != EXECUTOR_SELF and m not in have]
    if named:
        return "the bounce-driver author ids (BOUNCE_ACTOR_IDS now names %s)" % ", ".join(named)
    return ""


def finding_ids_unresolved(conf, ids):
    """Why the ledger's finding-job author ids cannot be composed for this conf, or "" — the
    same rule again, for the finding-filed mark (KIT-243)."""
    finders = split_list(conf.get("FINDING_ACTOR_IDS", EXECUTOR_SELF))
    if finders == [MONITOR_OFF]:
        return ""
    have = ids.get("finding_actor_ids") or []
    if not have:
        return "the finding-job author ids (FINDING_ACTOR_IDS)"
    named = [m for m in finders if m != EXECUTOR_SELF and m not in have]
    if named:
        return "the finding-job author ids (FINDING_ACTOR_IDS now names %s)" % ", ".join(named)
    return ""


def step_config(ctx, apply_it):
    conf = ctx.conf
    label_ids = ctx.ids.get("label_ids") or {}
    actors = ctx.ids.get("executor_actor_ids") or []
    missing = [k for k in LABEL_KEYS if not label_ids.get(k)] + ([] if actors else ["the executor ids"])
    for unresolved in (monitor_ids_unresolved(conf, ctx.ids),
                       bounce_ids_unresolved(conf, ctx.ids),
                       finding_ids_unresolved(conf, ctx.ids)):
        if unresolved:
            missing.append(unresolved)
    if missing:
        what = "waits on the labels step: %s not resolved yet" % ", ".join(missing)
        if apply_it:
            raise Unknown(what, "clear the labels row first")
        return False, what, []
    # `off` composes no monitor ids whatever the ledger holds: it needs no lookup, and a ledger
    # from a run when it was on would otherwise keep paging while the conf says off.
    monitor_ids = ([] if split_list(conf.get("MONITOR_ACTOR_IDS", EXECUTOR_SELF)) == [MONITOR_OFF]
                   else ctx.ids.get("monitor_actor_ids") or [])
    bounce_ids = ([] if split_list(conf.get("BOUNCE_ACTOR_IDS", EXECUTOR_SELF)) == [MONITOR_OFF]
                  else ctx.ids.get("bounce_actor_ids") or [])
    finding_ids = ([] if split_list(conf.get("FINDING_ACTOR_IDS", EXECUTOR_SELF)) == [MONITOR_OFF]
                   else ctx.ids.get("finding_actor_ids") or [])
    body = validate_composed(compose_config(conf, label_ids, actors, monitor_ids, bounce_ids,
                                            finding_ids),
                             ctx.role_home)
    unknown_keys = clone_lacks_keys(ctx, json.loads(body))
    if unknown_keys:
        raise SetupError(
            "the notifier in the role account's clone (%s) does not know %s, which this checkout "
            "composes. Written, that config would be refused by the loaded job's own loader on "
            "every pass — exit 2, and no ping. Nothing was written. Move the clone first: the "
            "Stage E installer's `run` does it (its `code` step). Then run this again."
            % (conf["ROLE_KIT_CLONE"], ", ".join(unknown_keys)))
    sha = _sha(body)
    ctx.composed = {"body": body, "sha256": sha}
    have, mode = _read_config_file(ctx)
    if have == body and mode == "600":
        ctx.config_current = True
        ctx.notes_out[NOTE_CONFIG] = sha
        return True, ("%s is current (sha256 %s…), mode 600, and the notifier's own loader accepts "
                      "it" % (conf["NOTIFIER_CONFIG"], sha[:12])), []
    why = "absent" if have is None else ("differs" if have != body else "mode %s, want 600" % mode)
    if not apply_it:
        return False, ("would write %s (%s); the composition passes the notifier's own loader"
                       % (conf["NOTIFIER_CONFIG"], why)), []
    res = ctx.as_role(CONFIG_WRITE_SH.replace("@F@", _q(conf["NOTIFIER_CONFIG"])),
                      what="writing the notifier's config", stdin=body,
                      why="write the notifier's config %s (mode 600)" % conf["NOTIFIER_CONFIG"])
    if res.skipped:
        return False, "would write %s" % conf["NOTIFIER_CONFIG"], []
    if not res.ok:
        raise SetupError("could not write %s as %s (exit %d): %s"
                         % (conf["NOTIFIER_CONFIG"], ctx.account, res.rc,
                            (res.err or "").strip()[:200]))
    have, mode = _read_config_file(ctx)
    if have != body or mode != "600":
        raise SetupError("%s was written, and reading it back as %s does not match (mode %s)"
                         % (conf["NOTIFIER_CONFIG"], ctx.account, mode))
    ctx.config_current = True
    ctx.notes_out[NOTE_CONFIG] = sha
    return False, "wrote %s (%s; sha256 %s…, mode 600)" % (conf["NOTIFIER_CONFIG"], why, sha[:12]), []


def foreign_plist(body):
    """What is in this plist if it is not a notifier's, or None. Said in the words of the file
    itself — its label and what it runs — so a refusal names the thing it refused to destroy."""
    if body is None:
        return None
    try:
        doc = plistlib.loads(body.encode("utf-8"))
    except Exception:                                             # noqa: BLE001
        return "it does not parse as a plist at all"
    argv = doc.get("ProgramArguments") or []
    text = " ".join(str(a) for a in argv) if isinstance(argv, list) else str(argv)
    if NOTIFIER_SCRIPT in text:
        return None
    # Name WHAT IT RUNS, not the first N characters: every daemon of this shape opens with the
    # same `set -a; . …; exec …` boilerplate, so a truncated head describes nothing.
    runs = [os.path.basename(m) for m in re.findall(r"[\w./-]+\.(?:py|js|rb|sh)\b", text)]
    program = str(doc.get("Program") or "").strip()
    return ("label %r, running %s — nothing in it names %s"
            % (doc.get("Label"),
               ", ".join(dict.fromkeys(runs)) or program or "something this cannot read",
               NOTIFIER_SCRIPT))


def step_job(ctx, apply_it):
    conf = ctx.conf
    if not ctx.role_home:
        what = "waits on preflight: the role account's home is not known, and the plist names it"
        if apply_it:
            raise Unknown(what, "clear the preflight row first")
        return False, what, []
    body = render_plist(conf, ctx.role_home)
    try:
        plistlib.loads(body.encode("utf-8"))
    except Exception as exc:                                      # noqa: BLE001
        raise SetupError("the plist this installer rendered does not parse (%s); nothing was "
                         "installed" % exc)
    path = plist_path(conf)
    # A LaunchDaemon plist is root:wheel 644, so reading it needs no sudo — which is also why
    # this row is measurable under a model.
    exists = ctx.runner.read(["test", "-e", path])
    have = None
    if exists.ok:
        got = ctx.runner.read(["cat", path])
        if not got.ok:
            raise Unknown("%s exists and could not be read (exit %d)" % (path, got.rc),
                          "fix its permissions (root:wheel 644) and run the same command again")
        have = got.out
    elif exists.rc != 1:
        raise Unknown("could not tell whether %s exists (exit %d)" % (path, exists.rc),
                      "run the same command again")
    if have == body:
        ctx.job_current = True
        return True, ("%s is installed and current; the enable step says whether it is on"
                      % path), []
    # WHOSE PLIST IS THIS? `install` as root would replace whatever is there, and JOB_LABEL is
    # free-typed: one wrong label and the file replaced is the dispatcher's own, or a Stage E
    # daemon's — destroyed with no backup, and CK-N3 would then walk the operator through
    # unloading the victim. Only a plist that runs the notifier may be replaced.
    foreign = foreign_plist(have)
    if foreign:
        raise SetupError(
            "%s already exists and it is NOT the notifier's: %s.\n"
            "  Replacing it would destroy that job's definition — this installer will not, and "
            "it keeps no backup of it.\n"
            "  JOB_LABEL is yours to choose: pick a label nothing else on this machine uses, or "
            "remove that file yourself if you are certain it is stale." % (path, foreign))
    why = "absent" if have is None else "differs"
    if not apply_it:
        return False, "would install %s (%s), not loaded" % (path, why), []
    if ctx.cannot_sudo:
        raise ctx.not_measured("installing %s" % path)
    se._install_plist(ctx.runner, conf["JOB_LABEL"], body)
    got = ctx.runner.read(["cat", path])
    if not got.ok or got.out != body:
        raise SetupError("%s was installed, and reading it back does not match" % path)
    ctx.job_current = True
    ctx.plist_changed = True
    # KIT-850: launchd loads every plist in /Library/LaunchDaemons at boot. A job file written
    # while the job is off is disabled in this same step, so no restart starts what nobody
    # switched on. A loaded job is on, and is left as it is: the enable step reloads it.
    if job_loaded(ctx)[0]:
        return False, ("installed %s (%s), root:wheel 644. The job is loaded: the enable step "
                       "compares what launchd holds with it" % (path, why)), []
    if not job_disabled(ctx):
        disable_job(ctx)
    return False, ("installed %s (%s), root:wheel 644 — NOT loaded, and disabled, so a restart "
                   "does not start it (CK-N3)" % (path, why)), []


def heartbeat_file(conf):
    return notify.heartbeat_path({"state_dir": conf["STATE_DIR"]})


def read_heartbeat(ctx):
    """(doc, why_not) — `why_not` is "absent" for no file, anything else for could-not-read."""
    res = ctx.as_role('f=%s; [ -f "$f" ] || exit 9; cat "$f"' % _q(heartbeat_file(ctx.conf)),
                      what="reading the notifier's heartbeat")
    if res.rc == 9:
        return None, "absent"
    if not res.ok:
        return None, "unreadable as %s (exit %d)" % (ctx.account, res.rc)
    try:
        doc = json.loads(res.out)
    except ValueError:
        return None, "not JSON"
    if not isinstance(doc, dict) or doc.get("schema") != notify.HEARTBEAT_SCHEMA:
        return None, "not a %s document" % notify.HEARTBEAT_SCHEMA
    return doc, None


def step_dry_run(ctx, apply_it):
    """The notifier, once, as the role account, through the job's own command plus `--dry-run`.
    Exit 0 or 3 is done; 1, 2 or 4 is a failure carrying the notifier's own words, scrubbed.

    A rehearsal that already passed against this exact config and command is not repeated: the
    ledger says so, and repeating it would overwrite a loaded job's real heartbeat with a
    rehearsal's. `verify` and a dry run never run it at all.

    THIS ROW IS ABOUT THE REHEARSAL, AND ONLY THAT. Judging the loaded job's own passes belongs
    to `enable`, which is the step that knows whether there IS a loaded job: a heartbeat says
    nothing without that, and reading one here let a real pass that could not deliver a single
    ping be graded with the rehearsal's accept-set and called done."""
    conf = ctx.conf
    command = job_command(conf) + " --dry-run"
    if not (ctx.config_current and ctx.job_current):
        waits = [n for n, ok in (("config", ctx.config_current), ("job", ctx.job_current)) if not ok]
        what = ("waits on %s: the dry run runs the job's own command against the files they write"
                % " and ".join(waits))
        if apply_it:
            raise Unknown(what, "clear those rows first")
        return False, what, []
    bind = {"config_sha256": ctx.composed["sha256"], "command_sha256": _sha(command)}
    note = (ctx.state.data.get("notes") or {}).get(NOTE_DRY_RUN) or {}
    if all(note.get(k) == v for k, v in bind.items()) and note.get("exit") in DRY_RUN_OK:
        return True, ("the rehearsal passed as %s at %s (exit %s), against this config and this "
                      "command; `enable` reads what the loaded job has done since"
                      % (ctx.account, str(note.get("at"))[:16], note.get("exit"))), []
    if not apply_it:
        return False, "would run the notifier once as %s: %s" % (ctx.account, command), []
    lines, rc = rehearse(ctx)
    ctx.notes_out[NOTE_DRY_RUN] = dict(bind, exit=rc, at=se.now_iso())
    return False, ("the notifier's dry run exited %d as %s: %s"
                   % (rc, ctx.account, (lines[-1] if lines else "(no output)")[:120])), []


def rehearse(ctx):
    """The notifier once, as the role account, through the job's own command plus `--dry-run`:
    (its lines, scrubbed; its exit). Exit 0 or 3 ran; 1, 2 or 4 raises, with the notifier's own
    words. It also counts the messages the first real pass would send — one WOULD SEND line each
    — into `ctx.first_pass`, the number the first-pass ceiling is held to (KIT-850)."""
    conf = ctx.conf
    command = job_command(conf) + " --dry-run"
    res = ctx.as_role(command, what="running the notifier's dry run",
                      timeout=int(conf["RUN_TIMEOUT_SECONDS"]) + 60)
    ctx.rehearsed = True
    lines = ctx.scrub(((res.out or "") + (res.err or "")).strip()).splitlines()
    say("")
    say("  -- the notifier's dry run, as %s (exit %d) --" % (ctx.account, res.rc))
    # The first real pass pages whatever this rehearsal says it would (KIT-186), so every
    # WOULD SEND is printed, never cut off by the tail below, with its ticket id.
    would = [l for l in lines if l.startswith("WOULD SEND")]
    say("  the first real pass would page %d event(s)%s" % (
        len(would), ": " + ", ".join(sorted({l.split()[2] for l in would if len(l.split()) > 2}))
        if would else ". Read nothing into that until you have seen the lines below"))
    for line in lines[-14:]:
        say("    " + line[:200])
    if res.rc in DRY_RUN_OK:
        if res.rc == notify.EXIT_DECLINED:
            say("  Exit 3 is a DECLINE the notifier names in its summary above: a page that")
            say("  still carries a credential shape, or events over the per-pass cap. It ran;")
            say("  read them.")
        ctx.first_pass = (len(would), res.rc)
        return lines, res.rc
    raise SetupError("the notifier's dry run FAILED (exit %d) as %s. Its own words:\n%s"
                     % (res.rc, ctx.account,
                        "\n".join("  " + l[:200] for l in lines[-8:]) or "  (it printed nothing)"))


def loaded_job(text):
    """What launchd says it is running for this label: {"arguments": [...], "interval": int|None},
    or None when the print gives neither. `launchctl print` lists the arguments one per line
    inside `arguments = { … }` and, for an interval job, `run interval = N seconds`."""
    lines = (text or "").splitlines()
    arguments, interval, collecting = None, None, False
    for line in lines:
        stripped = line.strip()
        if collecting:
            if stripped == "}":
                collecting = False
                continue
            arguments.append(stripped)
            continue
        if stripped.startswith("arguments = {"):
            arguments, collecting = [], True
        elif stripped.startswith("run interval ="):
            digits = re.search(r"(\d+)", stripped)
            interval = int(digits.group(1)) if digits else None
    if arguments is None and interval is None:
        return None
    return {"arguments": arguments, "interval": interval}


def stale_after_seconds(conf):
    """Older than this, a loaded job's heartbeat means NOT RUNNING: two intervals, plus the
    longest one pass may legitimately take, plus two minutes. The conflict waker's installer
    dates its own heartbeats the same way."""
    return 2 * int(conf["INTERVAL_SECONDS"]) + int(conf["RUN_TIMEOUT_SECONDS"]) + 120


# How far ahead of this machine's clock a heartbeat's stamp may be and still count: ordinary
# skew. Further ahead is not a fresh pass, it is a stamp that says nothing (`enable`).
CLOCK_SKEW_SECONDS = 120


def _is_count(value):
    """A heartbeat count: an int, and not a JSON `true`, which Python counts as the int 1."""
    return isinstance(value, int) and not isinstance(value, bool)


def _beat_epoch(beat):
    stamp = str((beat or {}).get("at") or "")
    try:
        when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.timestamp()


def heartbeat_age(ctx, beat):
    """Seconds since the heartbeat was written, or None when its stamp cannot be read."""
    when = _beat_epoch(beat)
    return None if when is None else ctx.clock() - when


def sleep_words(age, awake):
    """What to say after an age that was told in awake time (KIT-330): the awake time, and a
    sleep named where the clock says much more than the machine was awake."""
    if awake is None:
        return ""
    if age is not None and age - awake >= 60:
        return (" in awake time (%d s by the clock: the Mac slept for %d min of that)"
                % (int(age), int((age - awake) // 60)))
    return " in awake time"


def heartbeat_awake_age(ctx, beat):
    """AWAKE seconds since the notifier's beat, or None (KIT-330). launchd's interval counts no
    time asleep, so right after the Mac wakes a working job's beat is old by the clock and on
    time by its schedule. The beat carries the awake clock the job read beside `at`; with it the
    beat is aged here the way the monitor ages every other job's. None for a beat with no clock
    (an older notifier's), which is then judged by the clock, as before."""
    when = _beat_epoch(beat)
    if when is None:
        return None
    return hbm.beat_awake_age(when, when, (beat or {}).get("awake_clock"), ctx.clock(),
                              ctx.awake_clock(), ctx.boot_wall())


def job_loaded(ctx):
    """(loaded, launchd's own words) for the job's label. Raises Unknown when launchd could not
    be asked: a print that failed is never "not loaded"."""
    label = ctx.conf["JOB_LABEL"]
    res = ctx.as_root(["launchctl", "print", "system/" + label],
                      what="asking launchd what it is running for system/%s" % label)
    text = (res.out or "") + (res.err or "")
    if res.ok:
        return True, text
    if res.rc == 113 or "Could not find service" in text:
        return False, text
    raise Unknown("could not ask launchd about system/%s (exit %d): %s"
                  % (label, res.rc, text.strip()[:160]), "run the same command again")


# How `launchctl print-disabled system` lists a label it keeps disabled: `=> disabled` on recent
# macOS, `=> true` on older ones. The Stage E installer reads it the same way.
_DISABLED_LINE = r'"%s"\s*=>\s*(disabled|true)\b'


def job_disabled(ctx):
    """True when launchd keeps the label disabled, so a restart does not start the job; False
    when a restart would load its plist. Raises Unknown when launchd could not be asked."""
    label = ctx.conf["JOB_LABEL"]
    res = ctx.as_root(["launchctl", "print-disabled", "system"],
                      what="asking launchd whether a restart starts system/%s" % label)
    if not res.ok:
        raise Unknown("could not ask launchd whether a restart starts system/%s (exit %d): %s"
                      % (label, res.rc, ((res.err or res.out) or "").strip()[:160]),
                      "run the same command again")
    return bool(re.search(_DISABLED_LINE % re.escape(label), res.out or ""))


def disable_job(ctx):
    """Disable the label, so the plist on disk cannot start at the next boot while the job is
    off, and ask launchd again: a disable that does not show is a failure, never a pass."""
    label = ctx.conf["JOB_LABEL"]
    res = ctx.as_root(["launchctl", "disable", "system/" + label],
                      what="disabling system/%s" % label,
                      why="disable system/%s, so a restart does not start it while it is off" % label)
    if res.skipped:
        return
    if not res.ok:
        raise SetupError("could not disable system/%s (exit %d): %s. Its plist is installed and "
                         "the job is off, and a restart would start it."
                         % (label, res.rc, ((res.err or res.out) or "").strip()[:160]))
    if not job_disabled(ctx):
        raise SetupError("system/%s was disabled, and launchd does not list it as disabled: a "
                         "restart would start it" % label)


def _bootstrap(ctx, label, plist):
    """'' once launchd holds the job, else what launchd said. `Input/output error` is what a
    domain still letting an older job go answers, so that one is tried again, with the Stage E
    installer's numbers; any other answer is a fact about the plist or the domain. "launchctl
    accepted it" is not "it is loaded", so the domain is asked."""
    said = ""
    for attempt in range(1, se.BOOTSTRAP_ATTEMPTS + 1):
        if attempt > 1:
            se._pause(se.BOOTSTRAP_RETRY_SECONDS)
        boot = ctx.runner.as_root(["launchctl", "bootstrap", "system", plist],
                                  why="load system/%s from %s" % (label, plist))
        if boot.skipped or se._service_in_domain(ctx.runner, label):
            return ""
        said = ((boot.err or boot.out).strip() or "launchctl accepted the load, and launchd "
                "does not hold the job")[:160]
        if not se._EIO.search(said):
            break
    return said


def load_job(ctx, reload_it=False):
    """THE ONE PLACE THIS INSTALLER LOADS ITS JOB (KIT-850). Reached only under `apply`, which
    the calling program runs after the person's consent: `run` never comes here, and card CK-N3
    stays the person's there. Enable first — a label disabled while the job was off will not load
    without it — then load. A reload unloads the older job and waits for launchd to let it go.
    A load that does not take is disabled again: off stays off, through a restart too."""
    r, label, plist = ctx.runner, ctx.conf["JOB_LABEL"], plist_path(ctx.conf)
    if not ctx.auto:
        raise SetupError("BUG: only `apply` loads the job, and this is not `apply`")
    if ctx.cannot_sudo:
        raise ctx.not_measured("loading system/%s" % label)
    if reload_it:
        out = ctx.as_root(["launchctl", "bootout", "system/" + label],
                          what="unloading system/%s" % label,
                          why="unload system/%s, which holds an older command, before loading "
                              "this plist" % label)
        if not out.ok and not out.skipped:
            raise SetupError("could not unload system/%s to load the new plist (exit %d): %s"
                             % (label, out.rc, ((out.err or out.out) or "").strip()[:160]))
        if not out.skipped:
            gone, waited = se._wait_until_gone(r, label, se._exit_timeout(r, plist)
                                               + se.EXIT_TIMEOUT_HEADROOM)
            if not gone:
                raise SetupError("system/%s was unloaded, and launchd still held it after %d s, "
                                 "so it was not loaded again. Run the one command again."
                                 % (label, waited))
    en = ctx.as_root(["launchctl", "enable", "system/" + label], what="enabling system/%s" % label,
                     why="enable system/%s, so launchd loads it now and at every restart" % label)
    if not en.ok and not en.skipped:
        raise SetupError("could not enable system/%s (exit %d): %s"
                         % (label, en.rc, ((en.err or en.out) or "").strip()[:160]))
    said = _bootstrap(ctx, label, plist)
    if said:
        disable_job(ctx)
        raise SetupError("launchd would not load system/%s: %s. It is disabled again, so a "
                         "restart does not start it either." % (label, said))
    ctx.loaded = True


def was_on(ctx):
    """True when the ledger says this job has been on: `apply` switched it on, a run saw it
    loaded and passing, or a person signed the first ping it sent. A job that was on and is not
    loaded now was paused by a person (card CK-N5), and nothing here switches it back on."""
    data = ctx.state.data
    if (data.get("notes") or {}).get(NOTE_SWITCHED_ON):
        return True
    if (data.get("attestations") or {}).get(A_FIRST_PING):
        return True
    return ((data.get("steps") or {}).get("enable") or {}).get("outcome") in (ALREADY_DONE, DONE)


def await_first_pass(ctx, loaded_at):
    """The beat of the first pass the job finished after it was loaded, or None. RunAtLoad starts
    a pass at once and the job writes its beat when a pass ENDS, so the wait is one whole pass and
    a minute more, polled. A beat older than the load, or a rehearsal's, says nothing here."""
    limit = int(ctx.conf["RUN_TIMEOUT_SECONDS"]) + FIRST_PASS_SLACK_SECONDS
    polls = max(1, limit // FIRST_PASS_POLL_SECONDS + 1)
    for n in range(polls):
        beat, _why = read_heartbeat(ctx)
        when = _beat_epoch(beat) if beat else None
        if beat and not beat.get("dry") and when is not None and when >= int(loaded_at) - 1:
            return beat
        if n < polls - 1:
            se._pause(FIRST_PASS_POLL_SECONDS)
    return None


def passes_after_load(ctx, what, loaded_at):
    """After `apply` loaded the job: its own first pass, waited for and judged like any other.
    A pass that has not finished in time is NOT MEASURED, never "on and working"."""
    label, conf = ctx.conf["JOB_LABEL"], ctx.conf
    limit = int(conf["RUN_TIMEOUT_SECONDS"]) + FIRST_PASS_SLACK_SECONDS
    say("")
    say("  %s." % what)
    say("  waiting for its first pass, which starts at load: up to %d s" % limit)
    if await_first_pass(ctx, loaded_at) is None:
        raise Unknown("%s; launchd holds it, and no pass of it finished within %d s, so whether "
                      "its passes get through is NOT MEASURED" % (what, limit),
                      "read its log and heartbeat, then run the one command again:\n    %s"
                      % invoke("card CK-N5", ctx.flags))
    loaded, text = job_loaded(ctx)
    running = loaded_job(text) if loaded else None
    if running is None:
        raise Unknown("%s; and launchd's own print does not show it loaded with its arguments "
                      "or interval" % what, "read it yourself:\n    sudo launchctl print system/%s"
                      % label)
    _ok, detail, notes = judge_passes(ctx, label, running)
    return False, "%s. %s" % (what, detail), notes


def job_off(ctx, apply_it):
    """The job is not loaded. Paused by a person: left as it is. Never on: the part is off, and
    its job file must not start at the next boot — under `run` it is disabled and the card is the
    person's; under `apply` the first-pass ceiling decides."""
    label = ctx.conf["JOB_LABEL"]
    if was_on(ctx):
        # A pause is the person's (card CK-N5): a bootout alone, or kept through a restart with
        # `disable`. launchd's print answers the same for both, and nothing here changes either.
        raise Blocked("CK-N3", "system/%s is not loaded, and it was on before: a person paused "
                               "it (card CK-N5). A job paused with `disable` reads the same. "
                               "%sCK-N3 enables it, then loads it"
                      % (label, "`apply` never switches a paused job back on. " if ctx.auto else ""))
    disabled = job_disabled(ctx)
    if ctx.auto:
        return first_switch_on(ctx, apply_it, disabled)
    if not disabled and apply_it:
        disable_job(ctx)
        disabled = True
    raise Blocked("CK-N3", "system/%s is not loaded; `run` never loads it. %s"
                  % (label, "It is disabled, so a restart does not start it: CK-N3 enables it, "
                            "then loads it" if disabled else
                     "It is NOT disabled, so a restart would start it: `run` disables it"))


def first_switch_on(ctx, apply_it, disabled):
    """A job never on before, under `check` or `apply` (KIT-850). `check` says what `apply` would
    do. `apply` disables it first, so a restart never starts it while this pass decides, then
    counts what its first pass would send, from a rehearsal run in THIS pass. At or below the
    ceiling it switches the job on and waits for its first pass. Above it, or with no ceiling it
    can read, or with a rehearsal that declined something, the job stays installed, disabled and
    off, and `left_off` says why in one line."""
    label, ceiling = ctx.conf["JOB_LABEL"], ctx.ceiling
    if not apply_it:
        if ceiling is None:
            raise Unknown("its first-pass ceiling could not be read (%s), so `apply` would leave "
                          "it off" % ctx.ceiling_why,
                          "fix pipeline-parts.json in this checkout, then run the same command again")
        return False, ("would switch it on if its first pass sends at most %d message%s, its "
                       "ceiling, and leave it off above that%s"
                       % (ceiling, "" if ceiling == 1 else "s",
                          "" if disabled else ". It is NOT disabled, so a restart would start it: "
                          "`apply` disables it first")), []
    if not disabled:
        disable_job(ctx)
    if ceiling is None:
        ctx.left_off = "left off: its first-pass ceiling could not be read"
        raise Unknown("%s (%s). It is installed and disabled, so a restart does not start it"
                      % (ctx.left_off, ctx.ceiling_why),
                      "fix pipeline-parts.json in this checkout, then run the one command again")
    if ctx.first_pass is None:
        rehearse(ctx)
    count, rc = ctx.first_pass
    if rc != notify.EXIT_OK:
        ctx.left_off = ("left off: its rehearsal declined something (exit %d), so how many "
                        "messages its first pass would send is not known" % rc)
    elif count > ceiling:
        ctx.left_off = ("left off: its first pass would send %d message%s, above its ceiling of %d"
                        % (count, "" if count == 1 else "s", ceiling))
    if ctx.left_off:
        raise Blocked("CK-N3", "%s. It is installed and disabled, so a restart does not start it. "
                               "Read the rehearsal's lines above; card CK-N3 switches it on "
                               "yourself" % ctx.left_off)
    loaded_at = ctx.clock()
    load_job(ctx)
    ctx.notes_out[NOTE_SWITCHED_ON] = {"at": se.now_iso(), "by": "apply", "first_pass": count,
                                       "ceiling": ceiling}
    return passes_after_load(ctx, "switched it on: its first pass would send %d message%s, at or "
                                  "below its ceiling of %d" % (count, "" if count == 1 else "s",
                                                               ceiling), loaded_at)


def step_enable(ctx, apply_it):
    """Loaded, running THIS plist, and getting through its passes — three questions, not one.

    `launchctl print` is asked what it is actually running, because a plist on disk is not what
    launchd holds: change the conf while the job is loaded and the file moves on while the
    running job does not. A flag that lived only in this process said so once and forgot by the
    next run, which then called the stale job settled.

    Then the heartbeat, which only means something here: a loaded job that has finished no real
    pass, whose last pass is older than a pass may take, or whose last real pass could not
    deliver what it found, is NOT a working job — and each of those is a different sentence.

    KIT-850: not loaded is `job_off`. Under `apply`, a job never on is switched on against the
    first-pass ceiling, and a loaded job holding an older plist is reloaded; under `run` both
    stay card CK-N3, the person's."""
    conf, label = ctx.conf, ctx.conf["JOB_LABEL"]
    loaded, text = job_loaded(ctx)
    ctx.loaded = loaded
    if not loaded:
        return job_off(ctx, apply_it)

    # WHAT IS LOADED, not what is on disk.
    want = plistlib.loads(render_plist(conf, ctx.role_home).encode("utf-8")) if ctx.role_home else {}
    running = loaded_job(text)
    if running is None:
        raise Unknown(
            "system/%s is loaded, and launchd's own print named neither its arguments nor its "
            "run interval, so whether it is running THIS plist could not be measured. A loaded "
            "job and a current plist are different facts." % label,
            "read it yourself and compare it with %s:\n    sudo launchctl print system/%s"
            % (plist_path(conf), label))
    stale_words = None
    if want and running["arguments"] and running["arguments"] != [str(a) for a in
                                                                 want.get("ProgramArguments") or []]:
        stale_words = ("system/%s is loaded and running a DIFFERENT command from the plist "
                       "on disk — launchd keeps what it was given until it is told again" % label)
    elif want and running["interval"] is not None and running["interval"] != int(
            conf["INTERVAL_SECONDS"]):
        stale_words = ("system/%s is loaded with a %s s interval and the plist on disk says "
                       "%s s — launchd keeps what it was given"
                       % (label, running["interval"], conf["INTERVAL_SECONDS"]))
    if stale_words:
        if not ctx.auto:
            raise Blocked("CK-N3", stale_words + ". Unload it, then load it")
        if not apply_it:
            return False, "would reload it: %s" % stale_words, []
        loaded_at = ctx.clock()
        load_job(ctx, reload_it=True)
        return passes_after_load(ctx, "reloaded it, because %s" % stale_words, loaded_at)
    return judge_passes(ctx, label, running)


def judge_passes(ctx, label, running):
    """THE LOADED JOB'S OWN PASSES, from its heartbeat: (True, detail, notes), or a raise naming
    which of the ways a loaded job can be not working this is."""
    conf = ctx.conf
    beat, why_not = read_heartbeat(ctx)
    if beat is None:
        if why_not == "absent":
            raise Unknown(
                "system/%s is loaded and has written NO heartbeat, so no pass of it has ever "
                "finished. The plist runs it at load, so this is not a job waiting for its first "
                "interval." % label,
                "read %s as %s — a pass that cannot start writes nothing to its heartbeat\n"
                "the commands, filled in:  %s"
                % (log_path(conf, ctx.role_home or "~"), ctx.account,
                   invoke("card CK-N5", ctx.flags)))
        raise Unknown("system/%s is loaded and its heartbeat is %s" % (label, why_not),
                      "run the same command again")
    age = heartbeat_age(ctx, beat)
    awake = heartbeat_awake_age(ctx, beat)
    judged = age if awake is None else awake
    how = sleep_words(age, awake)
    stale = stale_after_seconds(conf)
    if beat.get("dry"):
        raise Unknown(
            "system/%s is loaded, and the latest heartbeat is a REHEARSAL (%s), not a pass of the "
            "loaded job%s. Nothing here has seen that job complete a pass."
            % (label, str(beat.get("at"))[:16],
               " — this run's own, a moment ago" if ctx.rehearsed else ""),
            "wait one interval (%s s) for its next pass, then:\n    %s"
            % (conf["INTERVAL_SECONDS"], invoke("verify", ctx.flags)))
    if age is None:
        raise Unknown("system/%s is loaded and its heartbeat carries no readable time (%r)"
                      % (label, str(beat.get("at"))[:40]), "run the same command again")
    if age < -CLOCK_SKEW_SECONDS:
        # `age > stale` alone is one-sided: a stamp from the future is "fresh" forever, so one
        # heartbeat dated ahead would keep a job that never runs again reading as done.
        raise Unknown(
            "system/%s is loaded and its heartbeat is dated %d s IN THE FUTURE (%s): a clock that "
            "moved back, or a stamp the job did not write. It says nothing about whether the job "
            "runs now" % (label, int(-age), str(beat.get("at"))[:40]),
            "wait one interval (%s s): a running job's next pass writes the time as this "
            "machine's clock has it. Still ahead after that? Read the heartbeat and the log "
            "yourself:\n    %s" % (conf["INTERVAL_SECONDS"], invoke("card CK-N5", ctx.flags)))
    if judged > stale:
        raise Unknown(
            "system/%s is loaded and NOT RUNNING: its last pass was %d s ago%s, past the %d s a "
            "pass may take" % (label, int(judged), how, stale),
            "read %s as %s, and `sudo launchctl print system/%s` for its last exit\n"
            "the commands, filled in:  %s"
            % (log_path(conf, ctx.role_home or "~"), ctx.account, label,
               invoke("card CK-N5", ctx.flags)))
    exit_code = beat.get("exit")
    if exit_code == notify.EXIT_DECLINED:
        # A REAL pass's exit 3 is not the rehearsal's. The rehearsal cannot post, so its
        # declines are withheld titles and the per-pass cap; a real pass declines when the chat
        # refused the ping or the label did not apply — an escalation nobody was told about.
        # Reading the two the same way is how a revoked token reads as "no drift".
        #
        # ONE EXCEPTION IN THE WORDS, NONE IN THE GRADE: when the heartbeat says every decline
        # was the per-pass cap (`capped`, KIT-187), the found events are waiting for the next
        # pass and nothing failed to land, so saying "a ping or a label did not land" would
        # send the operator after a token that is fine. It stays FAILED: pings a person is
        # owed did not go out this pass. A heartbeat with no `capped` — an older notifier's —
        # keeps the old words, because it cannot say which it was.
        capped, declined = beat.get("capped"), beat.get("declined")
        if _is_count(capped) and capped > 0 and _is_count(declined) and declined == capped:
            raise SetupError(
                "system/%s ran %d s ago and exited 3: %d %s over the per-pass cap %s not sent "
                "this pass; %s on the next. Nothing else was declined: %s\n"
                "  Still a failure: a person is owed those pings and this pass did not send "
                "them. If it repeats, more is waiting than MAX_EVENTS_PER_PASS (%s) lets out "
                "in one pass."
                % ((label, int(age), capped)
                   + (("event", "was", "it goes") if capped == 1 else ("events", "were", "they go"))
                   + (ctx.scrub(str(beat.get("summary")))[:400], conf["MAX_EVENTS_PER_PASS"])))
        raise SetupError(
            "system/%s ran %s ago and DECLINED what it found (exit 3): %s\n"
            "  On a real pass that means a ping or a label did not land — a revoked token, a bot "
            "removed from the channel, a label id that no longer resolves. The escalation is "
            "waiting and nobody has been told."
            % (label, "%d s" % int(age), ctx.scrub(str(beat.get("summary")))[:400]))
    if exit_code != notify.EXIT_OK:
        raise SetupError("system/%s ran %s ago and exited %s: %s"
                         % (label, "%d s" % int(age), exit_code,
                            ctx.scrub(str(beat.get("summary")))[:400]))
    ctx.loaded_interval = running["interval"]
    if not (ctx.state.data.get("notes") or {}).get(NOTE_SWITCHED_ON):
        # KIT-850: seen on, and passing. Recorded once, so a later unload reads as a person's
        # pause, which `apply` leaves alone, and never as a job that was never switched on.
        ctx.notes_out.setdefault(NOTE_SWITCHED_ON, {"at": se.now_iso(), "by": "seen loaded"})
    return True, ("system/%s is loaded, running this plist's command%s; its last real pass was %d s "
                  "ago%s and exited 0 (%s)"
                  % (label, " every %s s" % running["interval"] if running["interval"] else "",
                     int(judged), how, ctx.scrub(str(beat.get("summary")))[:80])), []


def step_first_ping(ctx, apply_it):
    rec = (ctx.state.data.get("attestations") or {}).get(A_FIRST_PING)
    if not rec:
        raise Blocked("CK-N4")
    sha = (ctx.composed or {}).get("sha256")
    if not sha:
        raise Unknown("the config step did not compose the notifier's config on this pass, so the "
                      "first-ping sign-off cannot be matched to it. A match an earlier pass made "
                      "says nothing about this one.", "clear the config row, then run again")
    if rec.get("config_sha256") != sha:
        raise Blocked("CK-N4", "the config changed since the first ping was watched (signed under "
                               "%s…, the config is now %s…) — watch one again and sign again"
                      % (str(rec.get("config_sha256"))[:12], sha[:12]))
    return True, ("one throwaway escalation was watched end to end (signed %s by %s), under the "
                  "config the job runs" % (str(rec.get("at"))[:10], rec.get("initials"))), []


MONITOR_READ_SH = 'f=@F@; [ -f "$f" ] || exit 9; cat "$f"'


def read_monitor_config(ctx):
    """The heartbeat monitor's config as the role account holds it: (doc, None), or (None, why).
    READ ONLY — see MONITOR_CONFIG_PATH. Under a model this raises Unknown, like every other
    role-account read: what it would have said is not guessed."""
    return read_role_json(ctx, MONITOR_CONFIG_PATH, "the heartbeat monitor's config")


def read_role_json(ctx, path, what):
    """One JSON object the role account holds, read the same way: (doc, None), or (None, why)."""
    res = ctx.as_role(MONITOR_READ_SH.replace("@F@", _q(path)), what="reading %s %s" % (what, path))
    if res.rc == 9:
        return None, "absent"
    if not res.ok:
        return None, "unreadable as %s (exit %d): %s" % (
            ctx.account, res.rc, ctx.scrub((res.err or "").strip())[:120])
    try:
        doc = json.loads(res.out)
    except ValueError:
        return None, "not JSON"
    return (doc, None) if isinstance(doc, dict) else (None, "not a JSON object")


def monitor_running(ctx, doc):
    """Whether the heartbeat monitor whose config is `doc` is running, by ITS OWN heartbeat,
    read as the role account: (True, how), (False, why) or (None, why).

    THE CONFIG IS NOT THE MONITOR. `HEARTBEAT_MONITOR_TICKET=off` unloads the monitor and
    leaves its config behind — deliberately, because under `off` a person may run the monitor
    by hand from that very file — and so does a Stage E run that stopped before loading it.
    Read alone, the file says ON with nothing running. So:

      True   a real pass, recent, with a good result;
      False  no heartbeat at all, or one older than two of its intervals plus one pass and
             two minutes — the line the Stage E installer calls NOT RUNNING;
      None   what cannot be told: an unreadable or unjudgeable file, a config naming no
             interval, a last beat that was a rehearsal, or a last pass that ended badly.

    For up to that limit after a monitor stops, its last heartbeat is still fresh, so this
    reads it as running for that long: said in docs/NOTIFIER-OPERATOR.md."""
    sdir = str(doc.get("monitor_state_dir") or doc.get("state_dir") or MONITOR_DEFAULT_STATE_DIR)
    path = sdir.rstrip("/") + "/" + os.path.basename(se.MONITOR_HEARTBEAT)
    interval = doc.get("run_interval_seconds")
    timeout = doc.get("run_timeout_seconds", se.MONITOR_RUN_TIMEOUT_SECONDS)
    if not all(isinstance(v, int) and not isinstance(v, bool) and v > 0
               for v in (interval, timeout)):
        return None, ("its config names no usable run_interval_seconds or run_timeout_seconds, "
                      "so how old its heartbeat may get is not known")
    try:
        res = ctx.as_role(MONITOR_READ_SH.replace("@F@", _q(path)),
                          what="reading the heartbeat monitor's own heartbeat %s" % path)
    except Unknown as exc:
        return None, exc.what
    if res.rc == 9:
        return False, "it has written no heartbeat at %s" % path
    if not res.ok:
        return None, "its heartbeat %s could not be read as %s (exit %d): %s" % (
            path, ctx.account, res.rc, ctx.scrub((res.err or "").strip())[:120])
    try:
        beat = json.loads(res.out)
    except ValueError:
        return None, "its heartbeat %s is not JSON" % path
    if not isinstance(beat, dict) or beat.get("schema") != se.MONITOR_HEARTBEAT_SCHEMA:
        return None, "its heartbeat %s carries a schema this installer does not know" % path
    stamp = se._heartbeat_epoch(beat)
    if stamp is None:
        return None, "its heartbeat %s carries no time that can be read" % path
    age = int(ctx.clock() - stamp)
    awake = monitor_awake_age(ctx, path, stamp)
    judged = age if awake is None else int(awake)
    how = sleep_words(age, awake)
    limit = se.MONITOR_STALE_MULTIPLIER * interval + timeout + 120
    if judged > limit:
        return False, ("its last heartbeat at %s is %d s old%s, past the %d s two of its passes "
                       "may take" % (path, judged, how, limit))
    if beat.get("dry_run"):
        return None, ("its last heartbeat at %s is a rehearsal (--dry-run), which says nothing "
                      "about a loaded job" % path)
    if beat.get("result") not in se.MONITOR_GOOD_RESULTS:
        return None, "its last pass, %d s ago, ended `%s`" % (age, beat.get("result"))
    return True, "its last pass was %d s ago%s" % (judged, how)


def monitor_awake_age(ctx, heartbeat_path, stamp):
    """AWAKE seconds since the heartbeat monitor's beat at `stamp`, from the marks its passes
    record in its own state beside the heartbeat (KIT-330, as KIT-300 did for the Stage E step),
    or None when the state, its marks or the clock cannot be read: the caller then judges by the
    clock, as before."""
    state_path = os.path.join(os.path.dirname(heartbeat_path), "monitor-state.json")
    try:
        res = ctx.as_role(MONITOR_READ_SH.replace("@F@", _q(state_path)),
                          what="reading the heartbeat monitor's awake marks %s" % state_path)
    except Unknown:
        return None
    if not res.ok:
        return None
    try:
        state = json.loads(res.out)
    except ValueError:
        return None
    marks = state.get("awake_marks") if isinstance(state, dict) else None
    if not isinstance(marks, list):
        return None
    try:
        return hbm.awake_age(stamp, ctx.clock(), ctx.awake_clock(), marks, ctx.boot_wall())
    except (TypeError, ValueError):
        return None


def notifier_end(ctx, monitors):
    """This notifier's end of the daemon-health page: (True, ids), (False, why) or (None, why).

    THIS END IS THE FILE THE JOB READS, NOT THE CONF. The job reads its config on every pass,
    so what it pages on is what that file names. When the `config` row composed this pass and
    found the file identical, the composition IS the file. Otherwise the file is read as the
    role account: a pass that composed nothing (the labels row NOT MEASURED, say) over a file
    an older installer wrote is a notifier that pages on the health marks from nobody — and
    reading ON off the conf's default there is exactly the lie this replaces."""
    conf = ctx.conf
    named = [m for m in monitors if m != EXECUTOR_SELF]
    remedy = ("Run this installer's `run` with $%s set in your shell: its labels step resolves "
              "MONITOR_ACTOR_IDS and its config step writes them" % conf["LINEAR_KEY_ENV"])
    if ctx.config_current and ctx.composed:
        ids = json.loads(ctx.composed["body"]).get("monitor_actor_ids") or []
    else:
        try:
            have, _mode = _read_config_file(ctx)
        except Unknown as exc:
            return None, ("the notifier's config %s was not composed on this pass and could not "
                          "be read: %s (KIT-156)" % (conf["NOTIFIER_CONFIG"], exc.what))
        if have is None:
            return False, ("the notifier's config %s is absent, so no notifier job pages on "
                           "anything. %s (KIT-156)" % (conf["NOTIFIER_CONFIG"], remedy))
        try:
            installed = json.loads(have)
        except ValueError:
            installed = None
        if not isinstance(installed, dict):
            return None, "the notifier's config %s is not a JSON object (KIT-156)" \
                % conf["NOTIFIER_CONFIG"]
        ids = installed.get("monitor_actor_ids") or []
        if ids:
            return None, ("the notifier's config %s names monitor author id(s), and it is not the "
                          "config this pass composed (see the `config` row), so whether they are "
                          "the monitor's author is not proven on this pass (KIT-156)"
                          % conf["NOTIFIER_CONFIG"])
    if not ids:
        return False, ("the notifier's config %s carries no monitor_actor_ids, so the job pages on "
                       "the heartbeat monitor's marks from nobody and says `daemon-health marks: "
                       "OFF` on every pass. %s (KIT-156)" % (conf["NOTIFIER_CONFIG"], remedy))
    missing = [m for m in named if m not in ids]
    if missing:
        return None, ("MONITOR_ACTOR_IDS names %s, which the notifier's config %s does not hold. "
                      "%s (KIT-156)" % (", ".join(missing), conf["NOTIFIER_CONFIG"], remedy))
    return True, ids


def daemon_health_lines(ctx):
    """(on, off, unproven) for the heartbeat monitor's page through this notifier (KIT-156).

    Both ends are measured, because either can be wrong while the other looks fine. The
    monitor's end is its own config, read as the role account: which ticket it comments on
    (a team TEAM_KEYS does not scan is a comment the notifier never reads) and with which key
    (`self` is the notifier key's user, which is the monitor's author only when the two keys
    are one) — and its own heartbeat, because a config is not a running monitor
    (`monitor_running`). This end is the config the notifier job reads (`notifier_end`), not
    the conf. Whether the monitor watches THIS notifier is a separate line: a page can work
    while nothing watches the job that sends it."""
    conf = ctx.conf
    on, off, unproven = [], [], []
    monitors = split_list(conf.get("MONITOR_ACTOR_IDS", EXECUTOR_SELF))
    try:
        doc, why_not = read_monitor_config(ctx)
    except Unknown as exc:
        what = ("the daemon-health page, and whether the heartbeat monitor watches this "
                "notifier: not measured on this pass — %s (KIT-156)" % exc.what)
        if monitors == [MONITOR_OFF]:
            off.append("the daemon-health page: MONITOR_ACTOR_IDS=off, so this notifier pages on "
                       "the heartbeat monitor's marks from nobody (KIT-156)")
            what = ("whether the heartbeat monitor watches this notifier: not measured on this "
                    "pass — %s (KIT-156)" % exc.what)
        unproven.append(what)
        return on, off, unproven

    # Whether a monitor RUNS on this config: both lines below rest on it.
    running, how = monitor_running(ctx, doc) if doc is not None else (None, "")
    if monitors == [MONITOR_OFF]:
        off.append("the daemon-health page: MONITOR_ACTOR_IDS=off, so this notifier pages on the "
                   "heartbeat monitor's marks from nobody and says `daemon-health marks: OFF` on "
                   "every pass. A stopped Stage E daemon pages nobody here (KIT-156)")
    elif doc is None:
        off.append("the daemon-health page: the heartbeat monitor's config %s is %s as %s, so "
                   "nothing writes the marks this notifier would page on. The Stage E installer's "
                   "`heartbeat-monitor` step installs the monitor (KIT-156)"
                   % (MONITOR_CONFIG_PATH, why_not, ctx.account))
    else:
        ticket = str(doc.get("notify_ticket_id") or "").strip()
        team = ticket.split("-", 1)[0] if "-" in ticket else ""
        teams = split_list(conf["TEAM_KEYS"])
        key_env = str(doc.get("linear_key_env") or MONITOR_DEFAULT_KEY_ENV)
        named = [m for m in monitors if m != EXECUTOR_SELF]
        if not ticket:
            off.append("the daemon-health page: the heartbeat monitor's config names no ticket "
                       "(`notify_ticket_id` is empty), so it writes no mark. The Stage E "
                       "installer never writes that: it names one from HEARTBEAT_MONITOR_TICKET, "
                       "and under `off` it unloads the monitor instead (KIT-156)")
        elif team not in teams:
            off.append("the daemon-health page: the heartbeat monitor comments on %s, and "
                       "TEAM_KEYS (%s) does not scan team %s, so this notifier never reads those "
                       "comments. Add %s to TEAM_KEYS and run this installer again (KIT-156)"
                       % (ticket, ", ".join(teams), team or "?", team or "that team"))
        elif not named and key_env != conf["LINEAR_KEY_ENV"]:
            off.append("the daemon-health page: MONITOR_ACTOR_IDS=self is the user of "
                       "$%s, and the heartbeat monitor comments with $%s — another key, so "
                       "its marks would be skipped as another author's. Name the monitor's "
                       "author id in MONITOR_ACTOR_IDS, or give both jobs one key (KIT-156)"
                       % (conf["LINEAR_KEY_ENV"], key_env))
        elif running is False:
            off.append("the daemon-health page: the heartbeat monitor's config names %s, and the "
                       "monitor is not running — %s. Nothing writes the marks this notifier pages "
                       "on. The Stage E installer's `heartbeat-monitor` step loads it; "
                       "HEARTBEAT_MONITOR_TICKET=off unloads it and leaves this config behind "
                       "(KIT-156)" % (ticket, how))
        elif running is None:
            unproven.append("the daemon-health page: the heartbeat monitor's config names %s, "
                            "and whether the monitor runs is not proven on this pass — %s "
                            "(KIT-156)" % (ticket, how))
        else:
            end, end_why = notifier_end(ctx, monitors)
            if end is False:
                off.append("the daemon-health page: " + end_why)
            elif end is None:
                unproven.append("the daemon-health page: " + end_why)
            else:
                on.append("the daemon-health page: the heartbeat monitor's comments on %s carry "
                          "a mark this notifier pings on — an incident and a recovery, one ping "
                          "each, no label — accepted only from %s (KIT-156)"
                          % (ticket, "the user of $%s, which the monitor comments with" % key_env
                             if not named else "the id(s) MONITOR_ACTOR_IDS names%s"
                             % (" and the user of $%s" % conf["LINEAR_KEY_ENV"]
                                if EXECUTOR_SELF in monitors else "")))
                unproven.append("that only the heartbeat monitor writes the daemon-health mark: "
                                "anything holding $%s can — the other Stage E daemons, a person, "
                                "and a session handed that key. The mark applies no label, so a "
                                "forged one costs a ping (KIT-156)" % key_env)

    if doc is not None:
        watched = [str(j) for j in doc.get("watch") or [] if isinstance(j, str)]
        if MONITOR_WATCH_JOB not in watched:
            off.append("the heartbeat monitor does not watch this notifier's heartbeat. Set "
                       "NOTIFIER_JOB_LABEL=%s in stage-e.conf and run the Stage E installer: its "
                       "`heartbeat-monitor` step measures this job and watches it (KIT-156)"
                       % conf["JOB_LABEL"])
        elif running is False:
            off.append("nothing watches this notifier's heartbeat: the heartbeat monitor's config "
                       "names it in `watch`, and the monitor is not running — %s (KIT-156)" % how)
        elif running is None:
            unproven.append("whether the heartbeat monitor watches this notifier: its config names "
                            "it in `watch`, and whether the monitor runs is not proven on this "
                            "pass — %s (KIT-156)" % how)
        else:
            home = ctx.role_home or ROLE_HOME_SENTINEL
            reads = str(doc.get("notifier_state_dir") or doc.get("state_dir")
                        or MONITOR_DEFAULT_STATE_DIR)
            every = (ctx.loaded_interval or int(conf["INTERVAL_SECONDS"]))
            gap = every + int(conf["RUN_TIMEOUT_SECONDS"])
            allowed = (doc.get("intervals") or {}).get(MONITOR_WATCH_JOB)
            if resolve_path(reads, home) != resolve_path(conf["STATE_DIR"], home) or allowed != gap:
                off.append("the heartbeat monitor watches this notifier from an old measurement: "
                           "it reads its heartbeat in %s and allows %s s between passes, and this "
                           "notifier writes it in %s every %d + %s s = %d s. Run the Stage E "
                           "installer: its `heartbeat-monitor` step measures it again (KIT-156)"
                           % (reads, allowed, conf["STATE_DIR"], every,
                              conf["RUN_TIMEOUT_SECONDS"], gap))
            else:
                on.append("the heartbeat monitor watches this notifier's heartbeat in %s, "
                          "allowing %d s between passes (KIT-156)" % (conf["STATE_DIR"], gap))
    # Said every time, whatever the rest measured.
    unproven.append("a dead notifier cannot page about itself: the heartbeat monitor's comment "
                    "still lands on its ticket and says it pinged nobody, and only an off-box "
                    "check would reach you (KIT-45)")
    return on, off, unproven


def ready_to_merge_lines(ctx):
    """(on, off, unproven) for the bounce driver's ready-to-merge page (KIT-225), on the pattern
    of daemon_health_lines. The driver's end is its own config, read as the role account: which
    teams its comments land in, and which key it comments with. `self` in BOUNCE_ACTOR_IDS is
    the user of THIS notifier's key, so it is the driver's author only when the two keys are
    one. When they differ, every real mark is skipped as another author's while the notifier
    still says `ready-to-merge marks: ON`. This end is the config this pass composed."""
    conf = ctx.conf
    on, off, unproven = [], [], []
    bouncers = split_list(conf.get("BOUNCE_ACTOR_IDS", EXECUTOR_SELF))
    if bouncers == [MONITOR_OFF]:
        off.append("the ready-to-merge page: BOUNCE_ACTOR_IDS=off, so this notifier pages on the "
                   "bounce driver's ready-to-merge mark from nobody and says `ready-to-merge "
                   "marks: OFF` on every pass (KIT-225). Its spent-budget page still comes, in "
                   "the general needs-a-person words (KIT-282)")
        return on, off, unproven
    try:
        doc, why_not = read_role_json(ctx, BOUNCE_CONFIG_PATH, "the bounce driver's config")
    except Unknown as exc:
        unproven.append("the ready-to-merge page: not measured on this pass — %s (KIT-225)"
                        % exc.what)
        return on, off, unproven
    named = [m for m in bouncers if m != EXECUTOR_SELF]
    if doc is None:
        off.append("the ready-to-merge page: the bounce driver's config %s is %s as %s, so nothing "
                   "here can tell who writes the mark. The Stage E installer's `config` step "
                   "writes it (KIT-225)" % (BOUNCE_CONFIG_PATH, why_not, ctx.account))
        return on, off, unproven
    key_env = str(doc.get("linear_api_key_env") or doc.get(BOUNCE_KEY_ENV_ALIAS)
                  or BOUNCE_DEFAULT_KEY_ENV)
    teams = [t.upper() for t in split_list(conf["TEAM_KEYS"])]
    driver_teams = doc.get("team_keys") if isinstance(doc.get("team_keys"), list) else []
    unscanned = [str(t) for t in driver_teams if str(t).upper() not in teams]
    composed = (json.loads(ctx.composed["body"]).get("bounce_actor_ids") or []
                if ctx.config_current and ctx.composed else None)
    if unscanned:
        off.append("the ready-to-merge page: the bounce driver comments on tickets in %s, and "
                   "TEAM_KEYS (%s) does not scan %s, so this notifier never reads those comments. "
                   "Add %s to TEAM_KEYS and run this installer again (KIT-225)"
                   % (", ".join(unscanned), ", ".join(teams),
                      "it" if len(unscanned) == 1 else "them", ", ".join(unscanned)))
    elif not named and key_env != conf["LINEAR_KEY_ENV"]:
        off.append("the ready-to-merge page: BOUNCE_ACTOR_IDS=self is the user of $%s, and the "
                   "bounce driver comments with $%s, another key. Every real ready-to-merge mark "
                   "is then skipped as another author's, while the notifier's summary still says "
                   "`ready-to-merge marks: ON`. Name the bounce driver's author id in "
                   "BOUNCE_ACTOR_IDS, or give both jobs one key (KIT-225)"
                   % (conf["LINEAR_KEY_ENV"], key_env))
    elif composed is None:
        unproven.append("the ready-to-merge page: the notifier's config %s is not the one this "
                        "pass composed (see the `config` row), so whether the job pages on the "
                        "mark is not proven on this pass (KIT-225)" % conf["NOTIFIER_CONFIG"])
    elif not composed or [m for m in named if m not in composed]:
        unproven.append("the ready-to-merge page: the notifier's config %s does not hold every id "
                        "BOUNCE_ACTOR_IDS names (%s). Run this installer's `run` with $%s set in "
                        "your shell (KIT-225)" % (conf["NOTIFIER_CONFIG"],
                                                 ", ".join(bouncers), conf["LINEAR_KEY_ENV"]))
    else:
        on.append("the ready-to-merge page: the bounce driver's comments carry a mark this "
                  "notifier pings on, one ping with the pull request's link, no label, accepted "
                  "only from %s (KIT-225)"
                  % ("the user of $%s, which the bounce driver comments with" % key_env
                     if not named else "the id(s) BOUNCE_ACTOR_IDS names%s"
                     % (" and the user of $%s" % conf["LINEAR_KEY_ENV"]
                        if EXECUTOR_SELF in bouncers else "")))
        unproven.append("that only the bounce driver writes the ready-to-merge mark: anything "
                        "holding $%s can. The mark applies no label, but a forged one asks you "
                        "to merge a pull request Stage E may never have concluded. Before you "
                        "merge on that page, read Stage E's review and the checks on the pull "
                        "request itself, which no tracker key can write. The ticket's move to "
                        "the needs-approval lane is a weaker sign: that key can move a ticket "
                        "too (KIT-225, KIT-263)" % key_env)
    return on, off, unproven


def finding_filed_lines(ctx):
    """(on, off, unproven) for the finding job's finding-filed page (KIT-243), on the pattern
    of ready_to_merge_lines. The job's end is its own config, read as the role account: the
    teams it files into, and the key it comments with."""
    conf = ctx.conf
    on, off, unproven = [], [], []
    finders = split_list(conf.get("FINDING_ACTOR_IDS", EXECUTOR_SELF))
    if finders == [MONITOR_OFF]:
        off.append("the finding-filed page: FINDING_ACTOR_IDS=off, so this notifier pages on the "
                   "finding job's mark from nobody and says `finding-filed marks: OFF` on every "
                   "pass (KIT-243)")
        return on, off, unproven
    try:
        doc, why_not = read_role_json(ctx, FINDING_CONFIG_PATH, "the finding job's config")
    except Unknown as exc:
        unproven.append("the finding-filed page: not measured on this pass — %s (KIT-243)"
                        % exc.what)
        return on, off, unproven
    named = [m for m in finders if m != EXECUTOR_SELF]
    if doc is None:
        off.append("the finding-filed page: the finding job's config %s is %s as %s, so nothing "
                   "here can tell who writes the mark. The Stage E installer's `config` step "
                   "writes it (KIT-243)" % (FINDING_CONFIG_PATH, why_not, ctx.account))
        return on, off, unproven
    key_env = str(doc.get("linear_key_env") or FINDING_DEFAULT_KEY_ENV)
    teams = [t.upper() for t in split_list(conf["TEAM_KEYS"])]
    job_teams = doc.get("teams") if isinstance(doc.get("teams"), list) else []
    unscanned = [str(t) for t in job_teams if str(t).upper() not in teams]
    composed = (json.loads(ctx.composed["body"]).get("finding_actor_ids") or []
                if ctx.config_current and ctx.composed else None)
    if unscanned:
        off.append("the finding-filed page: the finding job files into %s, and TEAM_KEYS (%s) "
                   "does not scan %s, so this notifier never reads those marks. Add %s to "
                   "TEAM_KEYS and run this installer again (KIT-243)"
                   % (", ".join(unscanned), ", ".join(teams),
                      "it" if len(unscanned) == 1 else "them", ", ".join(unscanned)))
    elif not named and key_env != conf["LINEAR_KEY_ENV"]:
        off.append("the finding-filed page: FINDING_ACTOR_IDS=self is the user of $%s, and the "
                   "finding job comments with $%s, another key. Every real finding-filed mark is "
                   "then skipped as another author's, while the notifier's summary still says "
                   "`finding-filed marks: ON`. Name the finding job's author id in "
                   "FINDING_ACTOR_IDS, or give both jobs one key (KIT-243)"
                   % (conf["LINEAR_KEY_ENV"], key_env))
    elif composed is None:
        unproven.append("the finding-filed page: the notifier's config %s is not the one this "
                        "pass composed (see the `config` row), so whether the job pages on the "
                        "mark is not proven on this pass (KIT-243)" % conf["NOTIFIER_CONFIG"])
    elif not composed or [m for m in named if m not in composed]:
        unproven.append("the finding-filed page: the notifier's config %s does not hold every id "
                        "FINDING_ACTOR_IDS names (%s). Run this installer's `run` with $%s set in "
                        "your shell (KIT-243)" % (conf["NOTIFIER_CONFIG"],
                                                 ", ".join(finders), conf["LINEAR_KEY_ENV"]))
    else:
        on.append("the finding-filed page: each finding the job files carries a mark this "
                  "notifier pings on, once per finding, with its link and no label (KIT-243)")
        unproven.append("that only the finding job writes the finding-filed mark: anything "
                        "holding $%s can. The mark applies no label, so a forged one costs a "
                        "ping that links a ticket (KIT-243)" % key_env)
    return on, off, unproven


def mention_lines(ctx):
    """(on, off, unproven) for who a page that needs a person @mentions (KIT-281).

    THIS END IS THE FILE THE JOB READS, as in notifier_end. When the `config` row composed
    this pass and found the file identical, the composition is the file. Otherwise an empty
    conf proves nothing: a file an earlier `run` wrote still @mentions the ids it holds, so
    that file is read as the role account before anything is called OFF."""
    conf = ctx.conf
    named = split_list(conf.get("MENTION_CHAT_USER_IDS"))
    if not named:
        if not (ctx.config_current and ctx.composed):
            try:
                have, _mode = _read_config_file(ctx)
            except Unknown as exc:
                return [], [], ["mentions: MENTION_CHAT_USER_IDS is empty, but the notifier's "
                                "config %s was not composed on this pass and could not be "
                                "read, so whether its pages still @mention anyone is not "
                                "proven: %s (KIT-281)" % (conf["NOTIFIER_CONFIG"], exc.what)]
            remedy = ("Run this installer's `run` with $%s set in your shell to rewrite it"
                      % conf["LINEAR_KEY_ENV"])
            try:
                installed = json.loads(have) if have is not None else {}
            except ValueError:
                installed = None
            if not isinstance(installed, dict):
                return [], [], ["mentions: MENTION_CHAT_USER_IDS is empty, but the notifier's "
                                "config %s is not a JSON object, so who its pages @mention is "
                                "not proven. %s (KIT-281)" % (conf["NOTIFIER_CONFIG"], remedy)]
            left = installed.get("mention_chat_user_ids")
            if left:
                return [], [], ["mentions: MENTION_CHAT_USER_IDS is empty, but the notifier's "
                                "config %s still @mentions %s on every page that needs a "
                                "person. %s (KIT-281)"
                                % (conf["NOTIFIER_CONFIG"],
                                   ", ".join(map(str, left)) if isinstance(left, list)
                                   else repr(left), remedy)]
        return [], ["mentions: MENTION_CHAT_USER_IDS is empty, so no page @mentions anyone. "
                    "Whether a page reaches your phone then depends on your Slack settings "
                    "for the channel (KIT-281)"], []
    composed = (json.loads(ctx.composed["body"]).get("mention_chat_user_ids")
                if ctx.config_current and ctx.composed else None)
    if composed != named:
        return [], [], ["mentions: the notifier's config %s is not the one this pass composed "
                        "(see the `config` row), so whether its pages @mention %s is not "
                        "proven on this pass (KIT-281)"
                        % (conf["NOTIFIER_CONFIG"], ", ".join(named))]
    on = ["mentions: every page that needs a person opens by @mentioning %s (KIT-281)"
          % ", ".join(named)]
    unproven = ["that each id MENTION_CHAT_USER_IDS names is a person in the channel: only its "
                "shape is checked, and a bot CHAT_BOT_USER_IDS does not list could be woken by "
                "every page (KIT-281)"]
    bots = split_list(conf.get("CHAT_BOT_USER_IDS"))
    if bots:
        on.append("mentions: none of them is a chat bot CHAT_BOT_USER_IDS names (%s), so no "
                  "mention wakes the tech lead (KIT-283)" % ", ".join(bots))
    else:
        unproven.append("that no id MENTION_CHAT_USER_IDS names is the tech lead's chat bot: "
                        "CHAT_BOT_USER_IDS is empty, so none was checked. A bot named there is "
                        "woken by every page, a paid model turn each time. Set "
                        "CHAT_BOT_USER_IDS to the chat bot's member ID, the same value as "
                        "CHAT_BOT_USER_ID in bridge.conf (KIT-283)")
    return on, [], unproven


def review_records_lines(ctx):
    """(on, off, unproven) for the pages read from the review poller's records (KIT-336). As in
    mention_lines, the end is the file the job reads: this pass's composition when the `config`
    row found the file identical to it, and otherwise the file, read as the role account."""
    conf, want = ctx.conf, review_dir(ctx.conf)
    if ctx.config_current and ctx.composed:
        installed = json.loads(ctx.composed["body"])
    else:
        try:
            have, _mode = _read_config_file(ctx)
        except Unknown as exc:
            return [], [], ["the review pages: the notifier's config %s was not composed on this "
                            "pass and could not be read, so whether it reads the review "
                            "poller's records is not proven: %s (KIT-336)"
                            % (conf["NOTIFIER_CONFIG"], exc.what)]
        try:
            installed = json.loads(have) if have is not None else {}
        except ValueError:
            installed = None
    if not isinstance(installed, dict) or (installed.get("review_state_dir") or "") != want:
        return [], [], ["the review pages: the notifier's config %s is not the one this conf "
                        "asks for (REVIEW_STATE_DIR=%s). Run this installer's `run` to write it "
                        "(KIT-336)" % (conf["NOTIFIER_CONFIG"], want or MONITOR_OFF)]
    if not want:
        return [], ["the review pages: REVIEW_STATE_DIR=off, so a review that couldn't run, or "
                    "left files unread, pages nobody, and every pass says `review records: "
                    "OFF` (KIT-336)"], []
    return (["the review pages: a review that couldn't run, or left files unread, pages from "
             "the review poller's records in %s (KIT-336)" % want], [],
            ["that the review poller writes its records in %s: while that directory is "
             "missing, every pass says so and declines (KIT-336)" % want])


def status_file_lines(ctx):
    """(on, off, unproven) for the pages read from the status job's file (KIT-350), judged
    on the file the job reads, as review_records_lines judges the review pages."""
    conf, want = ctx.conf, status_path(ctx.conf)
    if ctx.config_current and ctx.composed:
        installed = json.loads(ctx.composed["body"])
    else:
        try:
            have, _mode = _read_config_file(ctx)
        except Unknown as exc:
            return [], [], ["the status pages: the notifier's config %s was not composed on this "
                            "pass and could not be read, so whether it reads the status job's "
                            "file is not proven: %s (KIT-350)"
                            % (conf["NOTIFIER_CONFIG"], exc.what)]
        try:
            installed = json.loads(have) if have is not None else {}
        except ValueError:
            installed = None
    if not isinstance(installed, dict) or (installed.get("status_file") or "") != want:
        return [], [], ["the status pages: the notifier's config %s is not the one this conf "
                        "asks for (STATUS_FILE=%s). Run this installer's `run` to write it "
                        "(KIT-350)" % (conf["NOTIFIER_CONFIG"], want or MONITOR_OFF)]
    if not want:
        return [], ["the status pages: STATUS_FILE=off, so a conflict the fix gave up on, a pull "
                    "request red only with the others, and a session that ended with nothing "
                    "page nobody, and every pass says `status file: OFF` (KIT-350)"], []
    return (["the status pages: a conflict the fix gave up on, a pull request red only with "
             "the others, and a session that ended with nothing page from the status job's "
             "file %s (KIT-350)" % want], [],
            ["that the status job writes its file at %s: while it is missing, every pass says "
             "so and declines (KIT-350)" % want])


def acceptance_lines(ctx):
    """(on, off, unproven) for the acceptance check's page (KIT-555), judged on the file the job
    reads, as review_records_lines judges the review pages: the ledger it pages from, and where
    it finds the screenshots a page sends."""
    conf = ctx.conf
    ledger = acceptance_path(conf, "ACCEPTANCE_LEDGER")
    looks = acceptance_path(conf, "LOOK_RECORD_DIR")
    if ctx.config_current and ctx.composed:
        installed = json.loads(ctx.composed["body"])
    else:
        try:
            have, _mode = _read_config_file(ctx)
        except Unknown as exc:
            return [], [], ["the acceptance page: the notifier's config %s was not composed on "
                            "this pass and could not be read, so whether it reads the acceptance "
                            "poller's ledger is not proven: %s (KIT-555)"
                            % (conf["NOTIFIER_CONFIG"], exc.what)]
        try:
            installed = json.loads(have) if have is not None else {}
        except ValueError:
            installed = None
    if (not isinstance(installed, dict) or (installed.get("acceptance_ledger") or "") != ledger
            or (installed.get("look_record_dir") or "") != looks):
        return [], [], ["the acceptance page: the notifier's config %s is not the one this conf "
                        "asks for (ACCEPTANCE_LEDGER=%s, LOOK_RECORD_DIR=%s). Run this "
                        "installer's `run` to write it (KIT-555)"
                        % (conf["NOTIFIER_CONFIG"], ledger or MONITOR_OFF, looks or MONITOR_OFF)]
    if not ledger:
        return [], ["the acceptance page: ACCEPTANCE_LEDGER=off, so a plan's acceptance check "
                    "pages nobody, and every pass says `acceptance pages: OFF` (KIT-555)"], []
    on = ["the acceptance page: each plan's acceptance check pages its result, from the "
          "acceptance poller's ledger %s (KIT-555)" % ledger]
    off, unproven = [], ["that the acceptance poller writes its ledger at %s: until its first "
                         "check, every pass says there is no ledger yet (KIT-555)" % ledger]
    if not looks or conf.get("PAGE_IMAGES") != "yes":
        off.append("the acceptance page's screenshots: %s, so each page goes without them and "
                   "says so. Set LOOK_RECORD_DIR and PAGE_IMAGES=yes to send them (KIT-555)"
                   % ("LOOK_RECORD_DIR=off" if not looks else "PAGE_IMAGES=no"))
    else:
        on.append("the acceptance page's screenshots: up to four from %s, in the page's thread "
                  "(KIT-555)" % looks)
        unproven.append("that the look tool keeps its screenshots in %s: one a page cannot read "
                        "is said in its thread (KIT-555)" % looks)
    return on, off, unproven


DM_BOTS_UNCHECKED = ("that no DM_USER_IDS member is the tech lead's chat bot: CHAT_BOT_USER_IDS is "
                     "empty, so none was checked, and every page goes into each member's direct "
                     "messages. Set CHAT_BOT_USER_IDS to the chat bot's member ID, the same value "
                     "as CHAT_BOT_USER_ID in bridge.conf (KIT-283)")

# The same, while the job's file DMs nobody yet: the list goes in at the next `run`
# (review of KIT-283).
DM_BOTS_UNCHECKED_NEXT_RUN = (
    "that no DM_USER_IDS member is the tech lead's chat bot: CHAT_BOT_USER_IDS is empty, so "
    "none was checked. The job pages no one's direct messages yet; once `run` writes the "
    "conf's list, every page goes into each member's. Set CHAT_BOT_USER_IDS to the chat "
    "bot's member ID, the same value as CHAT_BOT_USER_ID in bridge.conf (KIT-283)")


def dm_bot_lines(ctx):
    """(on, off, unproven) for whether a DM_USER_IDS member is the tech lead's chat bot
    (KIT-283): every page goes into each member's direct messages, so the handover says
    whether that list was checked, mentions or none (delta review of KIT-283).

    THIS END IS THE FILE THE JOB READS, as in mention_lines: the conf is proof only when the
    `config` row composed this pass and found the file identical. Otherwise a file an
    earlier `run` wrote still sends every page to the ids it holds, so it is read as the role
    account before anything is called ON (final delta review of KIT-283)."""
    conf = ctx.conf
    dms = split_list(conf.get("DM_USER_IDS"))
    current = bool(ctx.config_current and ctx.composed)
    if not current:
        try:
            have, _mode = _read_config_file(ctx)
        except Unknown as exc:
            return [], [], ["DMs: the notifier's config %s was not composed on this pass and "
                            "could not be read, so whose direct messages its pages go into is "
                            "not proven: %s (KIT-283)" % (conf["NOTIFIER_CONFIG"], exc.what)]
        try:
            installed = json.loads(have) if have is not None else {}
        except ValueError:
            installed = None
        if not isinstance(installed, dict):
            return [], [], ["DMs: the notifier's config %s is not a JSON object, so whose "
                            "direct messages its pages go into is not proven. Run this "
                            "installer's `run` with $%s set in your shell to rewrite it "
                            "(KIT-283)" % (conf["NOTIFIER_CONFIG"], conf["LINEAR_KEY_ENV"])]
        left = installed.get("dm_user_ids")
        if not left:
            # The job DMs nobody yet. The conf's list goes in at the next `run`, so it is
            # judged as the conf names it: unchecked while CHAT_BOT_USER_IDS is empty, and
            # refused by the conf when it names a bot (final review of KIT-283).
            unchecked = dms and not split_list(conf.get("CHAT_BOT_USER_IDS"))
            return [], [], [DM_BOTS_UNCHECKED_NEXT_RUN] if unchecked else []
        held = [str(x) for x in left] if isinstance(left, list) else [repr(left)]
        woken = [x for x in held if x in split_list(conf.get("CHAT_BOT_USER_IDS"))]
        return [], [], ["DMs: the notifier's config %s is not the one this pass composed (see "
                        "the `config` row), and it sends every page into the direct messages "
                        "of %s, %s. Run this installer's `run` with $%s set in your shell to "
                        "rewrite it (KIT-283)"
                        % (conf["NOTIFIER_CONFIG"], ", ".join(held),
                           "including %s, a chat bot CHAT_BOT_USER_IDS names: every page wakes "
                           "it" % ", ".join(woken) if woken else
                           "so whether one of them is the tech lead's chat bot is not proven "
                           "on this pass", conf["LINEAR_KEY_ENV"])]
    if not dms:
        return [], [], []
    bots = split_list(conf.get("CHAT_BOT_USER_IDS"))
    if bots:
        return (["DMs: no DM_USER_IDS member is a chat bot CHAT_BOT_USER_IDS names (%s), so no "
                 "page goes into the tech lead's direct messages (KIT-283)" % ", ".join(bots)],
                [], [])
    return [], [], [DM_BOTS_UNCHECKED]


def job_recipients(ctx):
    """(dms, channel, why, doc): who the JOB pages, from the file it reads (KIT-397): the direct
    messages of `dms`, or `channel` when it has none. The conf is proof only when the `config`
    row composed this pass and found the file identical; otherwise the file is read as the role
    account. `dms` is None, with `why`, when it cannot be read: a handover that cannot read it
    never says who is paged."""
    if ctx.config_current and ctx.composed:
        doc = json.loads(ctx.composed["body"])
    else:
        try:
            have, _mode = _read_config_file(ctx)
        except Unknown as exc:
            return None, None, ("the notifier's config %s was not composed on this pass and "
                                "could not be read: %s" % (ctx.conf["NOTIFIER_CONFIG"],
                                                           exc.what)), {}
        if have is None:
            return None, None, ("the notifier's config %s does not exist yet, so the job has "
                                "no recipient" % ctx.conf["NOTIFIER_CONFIG"]), {}
        try:
            doc = json.loads(have)
        except ValueError:
            doc = None
        if not isinstance(doc, dict):
            return None, None, ("the notifier's config %s is not a JSON object"
                                % ctx.conf["NOTIFIER_CONFIG"]), {}
    ids = doc.get("dm_user_ids") or []
    channel = str(doc.get("chat_channel_id") or "")
    if not isinstance(ids, list):
        return None, None, "the notifier's config names its direct-message recipients badly", {}
    if not ids and not channel:
        return None, None, ("the notifier's config names neither direct messages nor a "
                            "channel"), {}
    return [str(x) for x in ids], channel, "", doc


def handover_lines(ctx):
    conf = ctx.conf
    # The interval launchd reported, never the conf's: the conf says what the file asks for,
    # and the two differ exactly when it matters.
    dms = split_list(conf.get("DM_USER_IDS"))
    # KIT-397: and who is paged is what the job's file says, which only `run` rewrites.
    file_dms, file_channel, why_not, file_doc = job_recipients(ctx)
    if file_dms is None:
        target = "someone not proven (see NOT PROVEN below)"
    elif file_dms:
        target = "the direct messages of %s" % ", ".join(file_dms)
    else:
        target = "channel %s" % (file_channel or conf["CHAT_CHANNEL_ID"])
    loaded = {True: "LOADED — one pass every %s s as %s, paging %s"
                    % (ctx.loaded_interval if ctx.loaded_interval else "%s (from the plist; launchd "
                       "did not say)" % conf["INTERVAL_SECONDS"], ctx.account, target),
              False: "NOT loaded (card CK-N3)"}.get(ctx.loaded, "not measured on this pass")
    on = ["the notifier job system/%s: %s (KIT-116)" % (conf["JOB_LABEL"], loaded),
          "its only tracker write: %s, added on the marks that name them (KIT-116)"
          % " and ".join(LABEL_KEYS)]
    if file_dms:
        on.append("pages: by direct message to %s, through the tech lead's Slack app. Each post "
                  "is recorded in notifier-dm-posts.json for the tech lead (KIT-296)"
                  % ", ".join(file_dms))
    replan_off = []
    if file_dms and file_doc.get("replan_in_dm") is True:
        on.append("replan line: a planning page in those messages ends with the `replan` "
                  "request to send, for the tech lead to act on (KIT-338, KIT-321)")
    elif file_dms:
        replan_off = ["replan line: a planning page in direct messages points at the ticket. "
                      "Set REPLAN_IN_DM=yes once the tech lead acts (ACT=yes) (KIT-338, "
                      "KIT-321)"]
    if conf.get("REPLY_RELAY") == "yes":
        on.append("replies: the reply relay is ON. A reply from %s under an agent:blocked ping "
                  "in the channel is passed to that session's own thread (KIT-177)"
                  % conf["OWNER_CHAT_USER_ID"])
        off = []
    elif conf.get("BRIDGE_PINGS") == "yes":
        on.append("replies: the notifier's own relay stays off. It records each agent:blocked "
                  "ping for the tech lead, which passes a member's reply under it to the "
                  "session's own thread (KIT-224)")
        off = []
    else:
        off = ["replies: no component reads the channel, so a reply there reaches nobody; "
               "answer in the tracker (KIT-118). The tech lead can answer them once "
               "BRIDGE_PINGS=yes (KIT-224)"]
    off += replan_off
    unproven = ["what a session can reach with the dispatcher's own Slack token, and the "
                "copy-it-out residual no fence closes (KIT-157)"]
    if file_dms is None:
        unproven.insert(0, "who the job pages: %s (KIT-397)" % why_not)
    elif sorted(file_dms) != sorted(dms):
        unproven.insert(0, "who the job pages: its config pages %s, but the conf's DM_USER_IDS "
                           "names %s. The conf's list takes effect when this installer's `run` "
                           "rewrites the file (KIT-397)"
                        % (", ".join(file_dms) or "the channel", ", ".join(dms) or "no one"))
    h_on, h_off, h_unproven = daemon_health_lines(ctx)
    r_on, r_off, r_unproven = ready_to_merge_lines(ctx)
    f_on, f_off, f_unproven = finding_filed_lines(ctx)
    m_on, m_off, m_unproven = mention_lines(ctx)
    d_on, d_off, d_unproven = dm_bot_lines(ctx)
    v_on, v_off, v_unproven = review_records_lines(ctx)
    s_on, s_off, s_unproven = status_file_lines(ctx)
    a_on, a_off, a_unproven = acceptance_lines(ctx)
    return (on + h_on + r_on + f_on + v_on + s_on + a_on + m_on + d_on,
            h_off + r_off + f_off + v_off + s_off + a_off + m_off + d_off + off,
            h_unproven + r_unproven + f_unproven + v_unproven + s_unproven + a_unproven
            + m_unproven + d_unproven + unproven)


def step_handover(ctx, apply_it):
    on, off, unproven = handover_lines(ctx)
    notes = (["ON: " + l for l in on] + ["OFF: " + l for l in off]
             + ["NOT PROVEN: " + l for l in unproven])
    # `verify` reaches this row on every pass, so this is where the health card is named. The
    # command is its own line: `_print_rows` prints a command line whole, never wrapped.
    notes.append("CHECK IT YOURSELF with card CK-N5: is it alive, and how to pause and resume "
                 "it, filled in from your conf:\n%s" % invoke("card CK-N5", ctx.flags))
    return True, "%d on, %d off, %d not proven — each named below" % (
        len(on), len(off), len(unproven)), notes


STEPS = (
    ("preflight", "the conf, the role account, the clone and the notifier's selftest", step_preflight),
    ("slack-app", "a separate Slack app and a private channel (CK-N1)", step_slack_app),
    ("credentials", "the Slack token in the role account's env file", step_credentials),
    ("labels", "the two lifecycle label ids, and `self`", step_labels),
    ("config", "the notifier's config, accepted by its own loader", step_config),
    ("job", "the LaunchDaemon plist, installed; disabled while the job is off", step_job),
    ("dry-run", "the notifier once, as the role account, with --dry-run", step_dry_run),
    ("enable", "the job loaded — by you (CK-N3), or by `apply` under its ceiling", step_enable),
    ("first-ping", "one throwaway escalation, watched (CK-N4)", step_first_ping),
    ("handover", "what is on, off, and not proven", step_handover),
)

_SEVERITY = (FAILED, UNKNOWN, BLOCKED, WOULD_CHANGE, DONE, ALREADY_DONE, SKIPPED)
_EXIT = {FAILED: EX_FAILED, UNKNOWN: EX_UNKNOWN, BLOCKED: EX_BLOCKED, WOULD_CHANGE: EX_BLOCKED,
         DONE: EX_OK, ALREADY_DONE: EX_OK, SKIPPED: EX_OK}


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def _record(ctx, sid, outcome, detail, card=None):
    ctx.state.data.setdefault("steps", {})[sid] = {
        "outcome": outcome, "detail": detail[:400], "card": card, "at": se.now_iso()}


def _finish(ctx, command):
    if not ctx.record:
        return
    ctx.state.data["ids"] = ctx.ids
    ctx.state.notes().update(ctx.notes_out)
    ctx.state.data["recorded_by"] = {"command": command, "at": se.now_iso()}
    ctx.state.save()


def _print_rows(rows, notes=()):
    say("")
    say("-- steps --")
    for sid, outcome, detail in rows:
        say("  %-12s %-17s %s" % (sid, outcome, detail.splitlines()[0][:110] if detail else ""))
    for sid, note in notes:
        say("")
        say("  note from `%s`:" % sid)
        # Each line of a note is its own paragraph. A command line is printed whole: wrapped,
        # `python3` ended one line and its path began the next, so a paste ran a bare
        # interpreter and then a file that is not executable.
        for para in note.split("\n"):
            for line in ([para.strip()] if para.strip().startswith(("python3 ", "sudo "))
                         else se._wrap(para)):
                say("    " + line)


def run_steps(ctx, apply_it, keep_going=False, resume="run", steps=None):
    """(exit_code, rows). `run` stops at the first row a person must clear; a dry run and `verify`
    keep going. An exception no step anticipated is a FAILED row, never a traceback."""
    rows, deferred, row_notes = [], [], []
    for sid, _title, fn in (steps or STEPS):
        try:
            ok, detail, notes = fn(ctx, apply_it)
            detail = ctx.scrub(detail)
            row_notes.extend((sid, ctx.scrub(str(n))) for n in (notes or ()))
        except Blocked as exc:
            extra = ctx.scrub(exc.extra) if exc.extra else CARDS[exc.card_id]["title"]
            rows.append((sid, BLOCKED, extra))
            ctx.row_cards[sid] = exc.card_id
            _record(ctx, sid, BLOCKED, extra, exc.card_id)
            if keep_going:
                deferred.append(("card", exc.card_id, sid))
                continue
            _finish(ctx, resume)
            _print_rows(rows, row_notes)
            if ctx.auto:
                # KIT-850: `apply` asks nothing and prints no card to sign mid-run. The card is
                # named, here and in its rows, for the end of the run, where the caller lists it.
                say("")
                say("Step `%s` waits on you: card %s, %s. Nothing was asked. Read the card with:"
                    % (sid, exc.card_id, CARDS[exc.card_id]["title"]))
                say("    " + invoke("card %s" % exc.card_id, ctx.flags))
                return EX_BLOCKED, rows
            print_card(exc.card_id, ctx.conf, flags=ctx.flags)
            say("Do that, then run the same command again — it checks your work and carries on:")
            say("    " + invoke(resume, ctx.flags))
            return EX_BLOCKED, rows
        except Unknown as exc:
            what = ctx.scrub(exc.what)
            safe = Unknown(what, ctx.scrub(exc.remedy))
            rows.append((sid, UNKNOWN, what))
            _record(ctx, sid, UNKNOWN, what)
            if keep_going:
                deferred.append(("unknown", safe, sid))
                continue
            _finish(ctx, resume)
            _print_rows(rows, row_notes)
            se._print_unknown(sid, safe)
            return EX_UNKNOWN, rows
        except Exception as exc:                                  # noqa: BLE001
            if isinstance(exc, (SetupError, Refusal)):
                message = ctx.scrub(str(exc))
            else:
                message = ctx.scrub("unexpected %s: %s" % (type(exc).__name__, exc))
            rows.append((sid, FAILED, message.splitlines()[0] if message else ""))
            _record(ctx, sid, FAILED, message)
            if keep_going:
                deferred.append(("failed", message, sid))
                continue
            _finish(ctx, resume)
            _print_rows(rows, row_notes)
            say("")
            say("FAILED at step `%s`:" % sid)
            for line in message.splitlines():
                say("  " + line)
            return EX_FAILED, rows
        outcome = ALREADY_DONE if ok else (DONE if apply_it else WOULD_CHANGE)
        rows.append((sid, outcome, detail))
        _record(ctx, sid, outcome, detail)
    _finish(ctx, resume)
    _print_rows(rows, row_notes)
    for kind, payload, sid in deferred:
        say("")
        if kind == "card":
            say("  step `%s` waits on checkpoint %s — read it with:" % (sid, payload))
            say("      " + invoke("card %s" % payload, ctx.flags))
        elif kind == "unknown":
            se._print_unknown(sid, payload)
        else:
            say("FAILED at step `%s`:" % sid)
            for line in payload.splitlines():
                say("  " + line)
    worst = next((s for s in _SEVERITY if any(o == s for _sid, o, _d in rows)), ALREADY_DONE)
    return _EXIT[worst], rows


def _banner(ctx, title):
    conf = ctx.conf
    say(title)
    say("  conf          %s" % conf.get("__source__", DEFAULT_CONF))
    say("  role account  %s" % ctx.account)
    say("  job           system/%s (%s) — %s" % (
        conf["JOB_LABEL"], plist_path(conf),
        "loaded by `apply` only at or below its first-pass ceiling (%s)"
        % (ctx.ceiling if ctx.ceiling is not None else "not read: " + ctx.ceiling_why)
        if ctx.auto else "never loaded by `run`"))
    dms = split_list(conf.get("DM_USER_IDS"))
    if dms:
        say("  pages to      the direct messages of %s at %s, through the tech lead's Slack app"
            % (", ".join(dms), conf["CHAT_API_BASE"]))
    else:
        say("  channel       %s at %s" % (conf["CHAT_CHANNEL_ID"], conf["CHAT_API_BASE"]))
    say("  token         $%s, in %s as %s" % (conf["CHAT_TOKEN_ENV"], conf["ENV_FILE"], ctx.account))
    say("  tracker key   $%s from THIS command's environment, for the labels step only"
        % conf["LINEAR_KEY_ENV"])
    if ctx.agent:
        say("  AGENT ENVIRONMENT (%s set): nothing is asked for, nothing needing sudo is" % ", ".join(ctx.agent))
        say("  attempted, no tracker request is made, and nothing is recorded. Those rows say")
        say("  NOT MEASURED. A person's shell measures them.")
    say("  utc           %s" % se.now_iso())


def cmd_run(ctx, dry_run):
    if not dry_run:
        refuse_if_agent("run", ctx.env)
    ctx.command = ("run --dry-run" if dry_run else "run") + ctx.flags
    if dry_run:
        ctx.may_prompt = False
    _banner(ctx, "Notifier installer — %s" % ("DRY RUN: nothing will be changed" if dry_run
                                             else "the only command that changes anything"))
    code, rows = run_steps(ctx, apply_it=not dry_run, keep_going=dry_run,
                           resume="run --dry-run" if dry_run else "run")
    if dry_run:
        say("")
        if ctx.runner.writes:
            say("BUG: a dry run recorded %d write(s); that is a defect in this file."
                % len(ctx.runner.writes))
            return EX_FAILED
        would = [s for s, o, _d in rows if o == WOULD_CHANGE]
        unmeasured = [s for s, o, _d in rows if o == UNKNOWN]
        failed = [s for s, o, _d in rows if o == FAILED]
        blocked = [s for s, o, _d in rows if o == BLOCKED]
        say("DRY RUN: nothing was changed — not as the role account, not in launchd, not in the tracker.")
        say("%d of %d step(s) would change something%s." % (len(would), len(STEPS),
                                                          " (%s)" % ", ".join(would) if would else ""))
        if blocked:
            say("%d step(s) wait on a person (%s) — each names its card." % (len(blocked), ", ".join(blocked)))
        if unmeasured:
            say("%d step(s) could NOT be measured (%s) — each row says why; not measured is not "
                "passed." % (len(unmeasured), ", ".join(unmeasured)))
        if failed:
            say("%d step(s) FAILED (%s) — the reasons are printed above." % (len(failed), ", ".join(failed)))
        if not ctx.record:
            say("Nothing was recorded: an agent environment writes no ledger.")
        say("Nothing here asked for a credential. Run the same command again after clearing a row:")
        say("    " + invoke("run --dry-run", ctx.flags))
        return code
    if code == EX_OK:
        say("")
        say("DONE — every step holds. Nothing merged, nothing approved, no label applied by this installer.")
    return code


def cmd_verify(ctx):
    """Re-measures EVERY step, never stops early, changes nothing, records nothing, and never
    raises: an escaped exception becomes exit 1 with its name, not a traceback."""
    try:
        ctx.command = "verify" + ctx.flags
        ctx.may_prompt = False
        ctx.record = False
        ctx.runner.dry_run = True
        _banner(ctx, "Notifier verify — read-only. Nothing is changed or recorded, and no credential "
                     "is asked for.")
        code, rows = run_steps(ctx, apply_it=False, keep_going=True, resume="run")
        say("")
        if ctx.runner.writes:
            say("BUG: verify recorded %d write(s); that is a defect in this file." % len(ctx.runner.writes))
            return EX_FAILED
        if code == EX_OK:
            say("No drift: every step still measures as done.")
        else:
            counts = {}
            for _sid, outcome, _d in rows:
                counts[outcome] = counts.get(outcome, 0) + 1
            say("Outstanding: " + ", ".join("%d %s" % (n, o) for o, n in sorted(counts.items())
                                            if o not in (DONE, ALREADY_DONE, SKIPPED)))
            say("The one command that moves it forward:  " + invoke("run", ctx.flags))
        return code
    except Exception as exc:                                      # noqa: BLE001
        say("BUG: verify raised %s: %s" % (type(exc).__name__, scrub(str(exc), ctx.held)))
        return EX_FAILED


def cmd_check(ctx):
    """KIT-850. Every step measured as `apply` would see it — the enable row says whether
    `apply` would switch the job on — with nothing changed, recorded or asked. (code, rows), and
    it never raises: an escaped exception is exit 1 with its name."""
    rows = []
    try:
        ctx.command = "check" + ctx.flags
        ctx.auto = True
        ctx.may_prompt = False
        ctx.tty = False
        ctx.record = False
        ctx.runner.dry_run = True
        _banner(ctx, "Notifier check — for a program. Nothing is changed, recorded or asked; the "
                     "rows go to standard output as one JSON document.")
        if ctx.no_sudo_why:
            say("  NO ADMINISTRATOR SESSION: %s. Every row that needs one says NOT MEASURED."
                % ctx.no_sudo_why)
        code, rows = run_steps(ctx, apply_it=False, keep_going=True, resume="check")
        if ctx.runner.writes:
            say("BUG: check recorded %d write(s); that is a defect in this file." % len(ctx.runner.writes))
            return EX_FAILED, rows
        return code, rows
    except Exception as exc:                                      # noqa: BLE001
        say("BUG: check raised %s: %s" % (type(exc).__name__, scrub(str(exc), ctx.held)))
        return EX_FAILED, rows


def cmd_apply(ctx):
    """KIT-850. The person's consent was read by the caller, and `main` held it before coming
    here. Every step applied in order, asking nothing; the first a person must clear stops it,
    named by its card. (code, rows)."""
    refuse_if_agent("apply", ctx.env)
    ctx.command = "apply" + ctx.flags
    ctx.auto = True
    ctx.may_prompt = False
    ctx.tty = False
    _banner(ctx, "Notifier apply — the answers came through a pipe, after your consent. It asks "
                 "nothing.")
    code, rows = run_steps(ctx, apply_it=True, keep_going=False, resume="apply")
    if code == EX_OK:
        say("")
        say("DONE — every step holds. Nothing merged, nothing approved, no label applied by this "
            "installer.")
    return code, rows


def rows_document(command, code, rows=(), ctx=None, why=None, schema=ROWS_SCHEMA):
    """The one JSON document `check` and `apply` print on stdout, whatever their exit. Each row is
    a step, its outcome word, its detail (scrubbed, as printed) and, when blocked, its card. No
    credential is in it: every detail passed the same scrub as every printed line. Another
    installer passes its own `schema`, and a `ctx` with the same four fields (KIT-869)."""
    cards = ctx.row_cards if ctx is not None else {}
    return {
        "schema": schema, "command": command, "exit": code,
        "rows": [{"step": sid, "outcome": outcome, "detail": (detail or "")[:400],
                  "card": cards.get(sid) if outcome == BLOCKED else None}
                 for sid, outcome, detail in rows],
        "ceiling": ctx.ceiling if ctx is not None else None,
        "first_pass": ctx.first_pass[0] if ctx is not None and ctx.first_pass else None,
        "left_off": ctx.left_off if ctx is not None else None,
        "why": why,
    }


def machine_command(args, stdin=None, make=None):
    """`check` and `apply`. Every human word goes to stderr and stdout carries ONE JSON document,
    on every exit past argument parsing — a refusal and a usage error included — so the program
    reading it never has to tell prose from rows. Returns the exit code. `make` builds the
    context (`make_ctx`); the battery hands in one over its fake machine."""
    real_out = sys.stdout
    sys.stdout = sys.stderr
    box = {"ctx": None, "held": []}
    code, rows, why = EX_FAILED, [], None
    try:
        code, rows, why = _machine(args, stdin, box, make or make_ctx)
    except Exception as exc:                                      # noqa: BLE001
        why = "unexpected %s" % type(exc).__name__
        say("BUG: %s raised %s: %s" % (args.command, type(exc).__name__,
                                       scrub(str(exc), box["held"])))
        code = EX_FAILED
    finally:
        sys.stdout = real_out
    doc = rows_document(args.command, code, rows, box["ctx"],
                        scrub(why, box["held"]) if why else None)
    real_out.write(json.dumps(doc, sort_keys=True) + "\n")
    real_out.flush()
    return code


def _machine(args, stdin, box, make):
    """(code, rows, why). The order is the contract: the root refusal, then the agent refusal
    (`apply`), then standard input and its consent (`apply`), then the conf — so a session is
    refused before it learns anything, and a "no" touches nothing. `box` carries the context and
    the values held for scrubbing back to `machine_command`, whatever happens here."""
    import pipeline_root_guard as _rg   # KIT-693: the one refusal every installer shares
    _root = _rg.refusal()
    if _root:
        say(_root)
        return EX_REFUSED, [], "refused: run as root"
    if args.command == "apply":
        try:
            refuse_if_agent("apply")
        except Refusal as exc:
            say(str(exc))
            return EX_REFUSED, [], "refused: an agent environment"
    if args.dry_run:
        # `check` is already the dry run of `apply`; an `apply` that only pretends would report
        # a load that never happened. Neither takes --dry-run.
        say("FAILED: %s takes no --dry-run: `check` is the read-only one. Nothing was done."
            % args.command)
        return EX_USAGE, [], "%s takes no --dry-run" % args.command
    answers = None
    if args.command == "apply":
        answers, why = read_answers(stdin)
        if answers is None:
            say("FAILED: %s. Nothing was changed." % why)
            return EX_USAGE, [], why
        if answers.get("token") is not None:
            # Held before anything else runs, so an echo of it anywhere is withheld by value.
            box["held"].append(answers["token"])
        if answers.get("consent") != "yes":
            # A "no", or anything that is not a yes, is never recorded as done: nothing is
            # attempted, nothing is written, not even the ledger, and the exit says waiting.
            say("NO CONSENT: the answers do not say yes, so nothing was changed or recorded.")
            return EX_BLOCKED, [], "no consent: the answers do not say yes"
    try:
        conf, errors = load_conf(args.conf, invoking_user())
    except SetupError as exc:
        say("FAILED: " + str(exc))
        return EX_USAGE, [], str(exc).splitlines()[0][:200]
    if errors:
        say("Your conf has %d problem(s). Every one of them, in one pass:" % len(errors))
        for e in errors:
            say("  - " + e)
        return EX_USAGE, [], "%d problem(s) in the conf, the first: %s" % (len(errors), errors[0])
    ctx = make(args, conf, State(args.state))
    ctx.held.extend(box["held"])
    box["ctx"], box["held"] = ctx, ctx.held
    ctx.ceiling, ctx.ceiling_why = first_pass_ceiling()
    if answers is not None and answers.get("token") is not None:
        ctx.answer_token = answers["token"]
    if ctx.agent:
        ctx.no_sudo_why = None          # the agent's own NOT MEASURED words say why
    elif not ctx.sudo.hold_if_live():
        if args.command == "apply":
            say("NO ADMINISTRATOR SESSION — nothing was attempted, and nothing was changed.\n"
                "  `apply` asks nothing, the Mac password included. The program that calls it\n"
                "  holds the administrator session first (`sudo -v`), then pipes the answers in.")
            return EX_NOPRIV, [], "no administrator session, and `apply` never asks for one"
        ctx.no_sudo_why = ("no administrator session is live in this terminal, and `check` never "
                           "asks for the password")
    try:
        if args.command == "check":
            code, rows = cmd_check(ctx)
        else:
            code, rows = cmd_apply(ctx)
    except Refusal as exc:
        say(str(exc))
        return EX_REFUSED, [], "refused: an agent environment"
    return code, rows, None


def cmd_status(state, flags=""):
    """Replays the ledger. It probes nothing. `flags` are the --conf and --state it was given,
    repeated in the commands it prints."""
    say("")
    say("=" * 74)
    say(" Notifier install status        %s" % se.now_iso())
    say("=" * 74)
    if not os.path.exists(state.path):
        say("")
        say("No ledger at %s: no `run` or `run --dry-run` has recorded anything here." % state.path)
    rec = state.data.get("recorded_by") or {}
    if rec:
        say("  last recorded by `%s` at %s. `verify` re-measures and records nothing."
            % (rec.get("command"), rec.get("at")))
    say("")
    say("-- recorded steps --")
    blocking = []
    for sid, title, _fn in STEPS:
        row = (state.data.get("steps") or {}).get(sid) or {}
        outcome = row.get("outcome") or "not run"
        say("  %-12s %-17s %s" % (sid, outcome, str(row.get("detail") or title)[:100]))
        if outcome not in (DONE, ALREADY_DONE, SKIPPED):
            blocking.append((sid, outcome, row))
    say("")
    say("-- sign-offs --")
    for aid, what in sorted(ATTESTATIONS.items()):
        signed = (state.data.get("attestations") or {}).get(aid)
        if signed:
            bound = signed.get("channel_id") or ("config %s…" % str(signed.get("config_sha256"))[:12])
            say("  %-18s signed %s by %s, for %s" % (aid, str(signed.get("at"))[:10],
                                                     signed.get("initials"), bound))
        else:
            say("  %-18s NOT SIGNED — %s" % (aid, what))
    ids = state.data.get("ids") or {}
    if ids.get("label_ids"):
        say("")
        say("-- resolved ids --")
        for key, value in sorted((ids.get("label_ids") or {}).items()):
            say("  %-18s %s…" % (key, str(value)[:8]))
        say("  %-18s %d" % ("executor ids", len(ids.get("executor_actor_ids") or [])))
        say("  %-18s %d" % ("monitor ids", len(ids.get("monitor_actor_ids") or [])))
    say("")
    if not blocking:
        say("Every recorded step holds. Re-measure against the live machine with:")
        say("    " + invoke("verify", flags))
        return EX_OK
    sid, outcome, row = blocking[0]
    say("%s at `%s`." % ({BLOCKED: "BLOCKED ON A PERSON", FAILED: "FAILED", UNKNOWN: "COULD NOT MEASURE",
                          WOULD_CHANGE: "WORK OUTSTANDING"}.get(outcome, "NOT RUN"), sid))
    if outcome == BLOCKED and row.get("card") in CARDS:
        say("  %s" % CARDS[row["card"]]["title"])
        say("")
        say("THE ONE COMMAND THAT CLEARS IT:")
        say("    " + invoke("card %s" % row["card"], flags))
    else:
        for line in se._wrap(str(row.get("detail") or "nothing recorded yet")):
            say("  " + line)
        say("")
        say("THE ONE COMMAND THAT MOVES IT:")
        say("    " + invoke("run", flags))
    worst = next((s for s in _SEVERITY if any(o == s for _s, o, _r in blocking)), WOULD_CHANGE)
    return _EXIT.get(worst, EX_BLOCKED)


def cmd_attest(state, aid, initials, note, conf=None, conf_problem=None, env=None):
    """HUMAN ONLY. A session supplying its own sign-off is the agent producing a person's signal."""
    refuse_if_agent("attest", env)
    if aid not in ATTESTATIONS:
        raise SetupError("no such sign-off: %r (have %s)" % (aid, ", ".join(sorted(ATTESTATIONS))))
    initials = (initials or "").strip()
    if initials.lower() in se.INITIALS_PLACEHOLDERS:
        raise SetupError("--initials %r is the placeholder this file prints, not a person. Sign with "
                         "YOUR OWN 2-4 letters." % initials)
    if not re.match(r"^[A-Za-z]{2,4}$", initials):
        raise SetupError("--initials wants 2-4 letters, your own (got %r)" % initials)
    note = (note or "").strip()
    if not note:
        raise SetupError("%s needs a --note saying what you saw: %s. A sign-off with nothing in it "
                         "records a click, not a look." % (aid, ATTESTATIONS[aid]))
    bound = {}
    if aid == A_PRIVATE:
        if conf is None:
            raise SetupError("%s records the channel id in your conf, and the conf did not load: %s"
                             % (aid, conf_problem or "fix it and sign again"))
        if split_list(conf.get("DM_USER_IDS")):
            raise SetupError("%s signs a private channel, and your conf pages direct messages "
                             "instead (DM_USER_IDS). There is no channel to sign, so I recorded "
                             "nothing." % aid)
        bound["channel_id"] = conf["CHAT_CHANNEL_ID"]
    if aid == A_FIRST_PING:
        sha = (state.data.get("notes") or {}).get(NOTE_CONFIG)
        if not sha:
            raise SetupError("%s records the config the job ran under, and no config is recorded yet. "
                             "Run the installer until the config step holds, watch the ping (card "
                             "CK-N4), then sign." % aid)
        bound["config_sha256"] = sha
    state.attest(aid, initials.lower(), note, **bound)
    if not state.save():
        raise SetupError("the sign-off was NOT recorded: the ledger could not be written")
    say("recorded: %s  %s  %s  %s" % (aid, initials.lower(), se.now_iso(), note))
    say("  (%s)" % ATTESTATIONS[aid])
    if bound.get("channel_id"):
        say("  for channel %s — change the channel and this sign-off stops counting" % bound["channel_id"])
    if bound.get("config_sha256"):
        say("  under config %s… — change the config and this sign-off stops counting"
            % bound["config_sha256"][:12])
    return EX_OK


# --------------------------------------------------------------------------- #
# --selftest — offline, every transport stubbed
# --------------------------------------------------------------------------- #
def selftest():
    """The battery owns its environment: agent markers are scrubbed for the run and restored after,
    so CI and a session get the same verdict. Every case that needs a marker sets one itself."""
    saved = dict(os.environ)
    for marker in AGENT_ENV_MARKERS:
        os.environ.pop(marker, None)
    try:
        return _selftest_body()
    finally:
        os.environ.clear()
        os.environ.update(saved)


def _selftest_body():
    import contextlib
    import io
    import shutil

    checks = []

    def ok(name, cond, detail=""):
        checks.append((bool(cond), name, detail))

    def quiet(fn):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            value = fn()
        return value, out.getvalue() + err.getvalue()

    person = "selftest-person"
    # Built at runtime, never as source literals: the pre-commit scan and the PreToolUse hook read
    # this file's text, and a fixture that looks like a credential would block its own commit.
    token = "xo" + "xb-" + "4242424242-SELFTESTNOTAREALTOKEN"
    key = "lin_" + "api_" + "SELFTESTKEYNOTREAL0123456789abcdef"
    gh = "gh" + "p_" + "SELFTESTGHTOKENNOTREAL0123456789abcd"
    good_text = ("ROLE_ACCOUNT=_exnotify\nROLE_KIT_CLONE=~/.stage-e/kit\nTEAM_KEYS=KIT,TOD\n"
                 "TICKET_URL_TEMPLATE=https://linear.app/synthetic-org/issue/{id}\n"
                 "CHAT_CHANNEL_ID=C0SYNTHETIC1\nEXECUTOR_ACTOR_IDS=self\n"
                 "JOB_LABEL=com.example.notifier\n")

    def good_conf(extra="", text=None):
        values, errors = parse_conf((text or good_text) + extra)
        conf, more = validate_conf(values, person)
        assert not errors + more, errors + more
        conf["__source__"] = "notifier.conf"
        return conf

    # ── 1. every conf error in ONE pass, and a first-error-wins mutant turns it red ──────
    bad = ("ROLE_ACCOUNT=%s\nROLE_ACCOUNT=twice\nROLE_KIT_CLONE=relative/kit\nTEAM_KEYS=kit,KIT\n"
           "TICKET_URL_TEMPLATE=http://x/no-placeholder\nCHAT_CHANNEL_ID=C0123456789\n"
           "EXECUTOR_ACTOR_IDS=a b\nMONITOR_ACTOR_IDS=c d\nJOB_LABEL=nodots\n"
           "CHAT_TOKEN_ENV=SLACK_BOT_TOKEN\n"
           "LINEAR_KEY_ENV=lower_case\nINTERVAL_SECONDS=0\nMAX_EVENTS_PER_PASS=many\n"
           "NOT_A_KEY=1\nno equals sign\nENV_FILE=~/d/env\nDISPATCHER_ENV_FILE=~/d/env\n"
           "STATE_DIR=~/dispatch/state\nDISPATCHER_STATE_ROOT=~/dispatch\n" % person)
    values, errs = parse_conf(bad)
    _conf, more = validate_conf(values, person)
    allerr = errs + more
    fragments = ["duplicate key", "not KEY=value", "unknown key NOT_A_KEY", "is YOU",
                 "ROLE_KIT_CLONE", "TEAM_KEYS entry 'kit'", "must contain {id}", "https URL",
                 "has not been edited", "EXECUTOR_ACTOR_IDS entry", "MONITOR_ACTOR_IDS entry",
                 "JOB_LABEL",
                 "CHAT_TOKEN_ENV may not be SLACK_BOT_TOKEN", "LINEAR_KEY_ENV must be the NAME",
                 "INTERVAL_SECONDS must be a positive integer", "MAX_EVENTS_PER_PASS",
                 "the dispatcher's own env file", "under DISPATCHER_STATE_ROOT"]

    def all_reported(errors):
        return [f for f in fragments if not any(f in e for e in errors)]

    ok("conf: every error is reported in one pass", not all_reported(allerr),
       "missing %s in:\n%s" % (all_reported(allerr), "\n".join(allerr)))
    ok("conf: a first-error-wins mutant turns the all-at-once check red",
       all_reported(allerr[:1]), "the check would pass a validator that stops at the first error")

    # ── 2. each refusal, alone, with its plain reason ───────────────────────────────────
    def refused(extra, fragment, user=person):
        values, errors = parse_conf(good_text + extra)
        return any(fragment in e for e in errors + validate_conf(values, user)[1])

    ok("refuse: ROLE_ACCOUNT equal to the invoking user",
       refused("", "is YOU", user="_exnotify"))
    reason = [e for e in validate_conf(parse_conf(good_text.replace(
        "JOB_LABEL", "CHAT_TOKEN_ENV=SLACK_BOT_TOKEN\nJOB_LABEL"))[0], person)[1]
        if "SLACK_BOT_TOKEN" in e]
    ok("refuse: CHAT_TOKEN_ENV=SLACK_BOT_TOKEN, saying why (two apps, copied into every session)",
       reason and "SEPARATE Slack app" in reason[0] and "copied into every session" in reason[0],
       repr(reason))
    ok("refuse: an env-var-name key that is not UPPER_SNAKE",
       refused("CHAT_TOKEN_ENV=Notifier_Token\n", "UPPER_SNAKE")
       and refused("LINEAR_KEY_ENV=A__B\n", "UPPER_SNAKE"))
    ok("refuse: ENV_FILE equal to DISPATCHER_ENV_FILE",
       refused("DISPATCHER_ENV_FILE=~/.stage-e/env\n", "the dispatcher's own env file"))
    # KIT-280: the job runs from Stage E's clone, the one clone anything moves.
    clone_errs = [e for e in validate_conf(parse_conf(good_text.replace(
        "ROLE_KIT_CLONE=~/.stage-e/kit", "ROLE_KIT_CLONE=~/kit"))[0], person)[1]
        if "ROLE_KIT_CLONE" in e]
    malformed_errs = [e for e in validate_conf(parse_conf(good_text.replace(
        "ROLE_KIT_CLONE=~/.stage-e/kit", "ROLE_KIT_CLONE=relative/kit"))[0], person)[1]
        if "ROLE_KIT_CLONE" in e]
    ok("refuse: a ROLE_KIT_CLONE that is not Stage E's clone, saying why (KIT-280)",
       len(clone_errs) == 1 and "not Stage E's clone" in clone_errs[0]
       and "never reach this job" in clone_errs[0] and len(malformed_errs) == 1
       and validate_conf(parse_conf(good_text.replace(
           "ROLE_KIT_CLONE=~/.stage-e/kit", "ROLE_KIT_CLONE=~/.stage-e/kit/"))[0], person)[1] == [],
       "%r; a malformed one: %r" % (clone_errs, malformed_errs))
    ok("refuse: a notifier path under DISPATCHER_STATE_ROOT",
       refused("DISPATCHER_STATE_ROOT=~/.stage-e\n", "under DISPATCHER_STATE_ROOT"))
    ok("refuse: non-positive and non-integer numbers",
       refused("LOOKBACK_COMMENTS=-3\n", "LOOKBACK_COMMENTS must be a positive integer")
       and refused("RUN_TIMEOUT_SECONDS=2.5\n", "RUN_TIMEOUT_SECONDS must be a positive integer"))
    ok("refuse: a credential value in the conf, by key name only",
       refused("CHAT_TOKEN_ENV=%s\n" % token, "CREDENTIAL SHAPE")
       and not any(token in e for e in parse_conf(good_text + "CHAT_TOKEN_ENV=%s\n" % token)[1]))
    ok("refuse: MONITOR_ACTOR_IDS left empty, naming `self` and `off`",
       refused("MONITOR_ACTOR_IDS=\n", "MONITOR_ACTOR_IDS is empty"))
    ok("refuse: MONITOR_ACTOR_IDS mixing `off` with an id",
       refused("MONITOR_ACTOR_IDS=off,self\n", "`off` stands alone"))
    ok("refuse: MONITOR_ACTOR_IDS repeating an entry",
       refused("MONITOR_ACTOR_IDS=self,self\n", "MONITOR_ACTOR_IDS repeats an entry"))
    ok("refuse: BOUNCE_ACTOR_IDS left empty, naming `self` and `off`",
       refused("BOUNCE_ACTOR_IDS=\n", "BOUNCE_ACTOR_IDS is empty"))
    ok("refuse: BOUNCE_ACTOR_IDS mixing `off` with an id",
       refused("BOUNCE_ACTOR_IDS=off,self\n", "BOUNCE_ACTOR_IDS mixes `off`"))
    ok("refuse: BOUNCE_ACTOR_IDS repeating an entry",
       refused("BOUNCE_ACTOR_IDS=self,self\n", "BOUNCE_ACTOR_IDS repeats an entry"))
    ok("refuse: BRIDGE_PINGS that is neither yes nor no",
       refused("BRIDGE_PINGS=maybe\n", "BRIDGE_PINGS must be yes or no"))
    _bp_on = compose_config(good_conf("BRIDGE_PINGS=yes\n"), {}, ["a-1"])
    _bp_off = compose_config(good_conf(""), {}, ["a-1"])
    ok("config: BRIDGE_PINGS=yes composes bridge_pings, and the default composes no such key "
       "(KIT-224)", _bp_on.get("bridge_pings") is True and "bridge_pings" not in _bp_off,
       (_bp_on, _bp_off))
    # KIT-177: the reply relay is the conf's to turn on, so a re-run keeps a relay an owner
    # enabled. Off by default, and then no relay key is composed.
    _relay = "REPLY_RELAY=yes\nOWNER_CHAT_USER_ID=U0SYNTH0001\nDISPATCHER_AGENT_USER_ID=agent-uuid-1\n"
    _rl_on = compose_config(good_conf(_relay), {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"}, ["a-1"])
    _rl_json = json.loads(validate_composed(_rl_on, None))
    ok("conf: REPLY_RELAY=yes composes the relay's three keys, and the notifier's own loader "
       "accepts them (KIT-177)",
       (_rl_json.get("reply_relay"), _rl_json.get("owner_chat_user_id"),
        _rl_json.get("dispatcher_agent_user_id")) == (True, "U0SYNTH0001", "agent-uuid-1"),
       _rl_json)
    ok("conf: the default composes no relay key, so a config from before stays as it was "
       "(KIT-177)", CONF_DEFAULTS.get("REPLY_RELAY") == "no"
       and not any(k in _bp_off for k in ("reply_relay", "owner_chat_user_id",
                                          "dispatcher_agent_user_id")), _bp_off)
    ok("refuse: REPLY_RELAY that is neither yes nor no (KIT-177)",
       refused("REPLY_RELAY=maybe\n", "REPLY_RELAY must be yes or no"))
    _card_on = quiet(lambda: print_card("CK-N1", good_conf(_relay)))[1]
    _card_off = quiet(lambda: print_card("CK-N1", good_conf("")))[1]
    ok("card: CK-N1 names groups:history beside chat:write when the relay is on, and only "
       "chat:write when it is off (KIT-177)",
       "chat:write and groups:history" in _card_on and "Only that one" not in _card_on
       and "add chat:write. Only that one." in _card_off and "groups:history" not in _card_off,
       (_card_on[:600], _card_off[:600]))
    _again = compose_config(good_conf(_relay), {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                            ["a-1"])
    ok("config: a re-run composes the same bytes with the relay on, so it is ALREADY_DONE and "
       "never rewrites the file without it (KIT-177)",
       validate_composed(_again, None) == validate_composed(_rl_on, None)
       and json.loads(validate_composed(_again, None)).get("reply_relay") is True)
    ok("refuse: REPLY_RELAY=yes with no owner or no dispatcher agent, naming each (KIT-177)",
       refused("REPLY_RELAY=yes\nDISPATCHER_AGENT_USER_ID=a\n", "OWNER_CHAT_USER_ID")
       and refused("REPLY_RELAY=yes\nOWNER_CHAT_USER_ID=U0SYNTH0001\n",
                   "DISPATCHER_AGENT_USER_ID"))
    # KIT-920: the runner lane's two keys, composed only together, only with the relay on.
    _rn = _relay + "RUNNER_STORE_DIR=/var/runner/store\nRUNNER_PROJECTS=KIT=app,TOD=todo\n"
    _rn_json = json.loads(validate_composed(compose_config(
        good_conf(_rn), {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"}, ["a-1"]), None))
    ok("conf: RUNNER_STORE_DIR and RUNNER_PROJECTS compose the notifier's runner_lane, and its own "
       "loader accepts it; the default composes none (KIT-920)",
       _rn_json.get("runner_lane", {}).get("projects") == {"KIT": "app", "TOD": "todo"}
       and _rn_json["runner_lane"]["store_dir"].endswith("/var/runner/store")
       and "runner_lane" not in _rl_json, _rn_json.get("runner_lane"))
    ok("refuse: the runner lane's keys without the relay, one without the other, a bad pair or "
       "a relative store (KIT-920)",
       refused("RUNNER_STORE_DIR=/s\nRUNNER_PROJECTS=KIT=app\n", "need REPLY_RELAY=yes")
       and refused(_relay + "RUNNER_STORE_DIR=/s\n", "go together")
       and refused(_relay + "RUNNER_PROJECTS=KIT=app\n", "go together")
       and refused(_relay + "RUNNER_STORE_DIR=/s\nRUNNER_PROJECTS=KIT\n", "TEAM=project")
       and refused(_relay + "RUNNER_STORE_DIR=s\nRUNNER_PROJECTS=KIT=app\n", "store_dir"))
    ok("refuse: an OWNER_CHAT_USER_ID that is not a chat user id (KIT-177)",
       refused(_relay.replace("U0SYNTH0001", "bob"), "OWNER_CHAT_USER_ID"))
    ok("refuse: REPLY_RELAY beside BRIDGE_PINGS or DM_USER_IDS, which the notifier refuses "
       "too (KIT-177)",
       refused(_relay + "BRIDGE_PINGS=yes\n", "REPLY_RELAY=yes and BRIDGE_PINGS=yes")
       and refused(_relay + "DM_USER_IDS=U0SYNTH0002\n", "REPLY_RELAY=yes and DM_USER_IDS"))
    # KIT-281: who a page that asks something of a person @mentions. Empty by default, and
    # then the composed config is byte for byte what it was before the key existed.
    ok("conf: MENTION_CHAT_USER_IDS defaults to empty, and empty composes no key (KIT-281)",
       CONF_DEFAULTS.get("MENTION_CHAT_USER_IDS") == ""
       and "mention_chat_user_ids" not in _bp_off,
       (CONF_DEFAULTS.get("MENTION_CHAT_USER_IDS"), _bp_off))
    # Written out of sorted order, so "in order" means the order the owner wrote.
    _mv, _me = parse_conf(good_text + "MENTION_CHAT_USER_IDS=W0SYNTH0002, U0SYNTH0001\n")
    _mc, _mm = validate_conf(_mv, person)
    _m_doc = compose_config(_mc, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                            ["a-1"])
    ok("conf: MENTION_CHAT_USER_IDS names member ids, which compose in order (KIT-281)",
       _me + _mm == [] and _m_doc.get("mention_chat_user_ids") == ["W0SYNTH0002", "U0SYNTH0001"],
       (_me + _mm, _m_doc))
    try:
        _m_body = validate_composed(_m_doc, None)
        ok("config: a composition with mentions passes the notifier's own loader (KIT-281)",
           json.loads(_m_body).get("mention_chat_user_ids") == ["W0SYNTH0002", "U0SYNTH0001"],
           _m_body)
    except SetupError as exc:
        ok("config: a composition with mentions passes the notifier's own loader (KIT-281)",
           False, str(exc))
    ok("refuse: a MENTION_CHAT_USER_IDS entry that is not a Slack member id",
       refused("MENTION_CHAT_USER_IDS=@someone\n", "MENTION_CHAT_USER_IDS entry")
       and refused("MENTION_CHAT_USER_IDS=u0synth0001\n", "MENTION_CHAT_USER_IDS entry")
       and refused("MENTION_CHAT_USER_IDS=U0SYNTH0001 W0SYNTH0002\n",
                   "MENTION_CHAT_USER_IDS entry"))
    ok("refuse: a MENTION_CHAT_USER_IDS entry that is a channel id or a bot id",
       refused("MENTION_CHAT_USER_IDS=C0SYNTH0001\n", "MENTION_CHAT_USER_IDS entry")
       and refused("MENTION_CHAT_USER_IDS=B0SYNTH0001\n", "MENTION_CHAT_USER_IDS entry"))
    ok("refuse: MENTION_CHAT_USER_IDS repeating an id",
       refused("MENTION_CHAT_USER_IDS=U0SYNTH0001,U0SYNTH0001\n",
               "MENTION_CHAT_USER_IDS repeats an id"))
    # KIT-283: the chat bot is never @mentioned. Its ids compose nothing.
    _cb_doc = compose_config(good_conf("CHAT_BOT_USER_IDS=U0SYNTHBOT1\n"), {}, ["a-1"])
    ok("conf: CHAT_BOT_USER_IDS defaults to empty and composes nothing (KIT-283)",
       CONF_DEFAULTS.get("CHAT_BOT_USER_IDS") == "" and _cb_doc == _bp_off,
       (CONF_DEFAULTS.get("CHAT_BOT_USER_IDS"), _cb_doc))
    ok("refuse: a MENTION_CHAT_USER_IDS that names a chat bot, naming the id and the cost "
       "(KIT-283)",
       refused("MENTION_CHAT_USER_IDS=U0SYNTH0001,U0SYNTHBOT1\nCHAT_BOT_USER_IDS=U0SYNTHBOT1\n",
               "MENTION_CHAT_USER_IDS names U0SYNTHBOT1, which CHAT_BOT_USER_IDS lists as a "
               "chat bot")
       and refused("MENTION_CHAT_USER_IDS=U0SYNTHBOT1\nCHAT_BOT_USER_IDS=W0SYNTHBOT2,"
                   "U0SYNTHBOT1\n", "a paid model turn"))
    ok("refuse: a DM_USER_IDS that names a chat bot: every page would go into its DMs "
       "(KIT-283, Stage E's review)",
       refused("DM_USER_IDS=U0SYNTH0001,U0SYNTHBOT1\nCHAT_BOT_USER_IDS=U0SYNTHBOT1\n",
               "DM_USER_IDS names U0SYNTHBOT1, which CHAT_BOT_USER_IDS lists as a chat bot"))
    ok("refuse: a CHAT_BOT_USER_IDS entry that is not a Slack member id (KIT-283)",
       refused("CHAT_BOT_USER_IDS=@tech-lead\n", "CHAT_BOT_USER_IDS entry")
       and refused("CHAT_BOT_USER_IDS=B0SYNTHBOT1\n", "CHAT_BOT_USER_IDS entry"))
    _cbv, _cbe = parse_conf(good_text + "MENTION_CHAT_USER_IDS=U0SYNTH0001\n"
                            "CHAT_BOT_USER_IDS=U0SYNTHBOT1\n")
    _cbc, _cbm = validate_conf(_cbv, person)
    ok("conf: a mention list and a chat-bot list that share no id are accepted, and the "
       "mentions compose as before (KIT-283)",
       _cbe + _cbm == [] and compose_config(_cbc, {}, ["a-1"]).get("mention_chat_user_ids")
       == ["U0SYNTH0001"], _cbe + _cbm)
    # KIT-296: pages to direct messages, through the tech lead's Slack app. No case here asserts,
    # so a refusal is data and a missing name is a named failure, never a stopped battery.
    _dm_text = good_text.replace("CHAT_CHANNEL_ID=C0SYNTHETIC1\n", "")

    def dm_conf(extra, text=None):
        values, errors = parse_conf((_dm_text if text is None else text) + extra)
        conf, more = validate_conf(values, person)
        return conf, errors + more

    def dm_case(name, fn):
        try:
            cond, detail = fn()
        except Exception as exc:                                  # noqa: BLE001
            cond, detail = False, "raised %r" % (exc,)
        ok(name, cond, detail)

    dm_case("conf: DM_USER_IDS defaults to empty, and empty composes no dm_user_ids and keeps "
            "the channel (KIT-296)",
            lambda: (CONF_DEFAULTS.get("DM_USER_IDS") == "" and "dm_user_ids" not in _bp_off
                     and _bp_off.get("chat_channel_id") == "C0SYNTHETIC1",
                     (CONF_DEFAULTS.get("DM_USER_IDS"), _bp_off)))

    def _dm_composed():
        got = []
        for text in (_dm_text, _dm_text + "CHAT_CHANNEL_ID=\n"):
            conf, errors = dm_conf("DM_USER_IDS=W0SYNTH0002, U0SYNTH0001\n", text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            body = json.loads(validate_composed(doc, None))
            got.append((errors, body.get("dm_user_ids"), "chat_channel_id" in body,
                        body.get("chat_token_env")))
        want = ([], ["W0SYNTH0002", "U0SYNTH0001"], False, "BRIDGE_SLACK_BOT_TOKEN")
        return got == [want, want], got
    dm_case("conf: DM_USER_IDS with no channel validates, composes dm_user_ids in order and no "
            "chat_channel_id, names the bridge's token, and passes the notifier's own loader "
            "(KIT-296)", _dm_composed)

    def _replan_composed():
        got = []
        for extra in ("", "REPLAN_IN_DM=no\n", "REPLAN_IN_DM=yes\n"):
            conf, errors = dm_conf("DM_USER_IDS=U0SYNTH0001\n" + extra, _dm_text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            got.append((errors, json.loads(validate_composed(doc, None)).get("replan_in_dm")))
        return got == [([], None), ([], None), ([], True)], got
    dm_case("conf: REPLAN_IN_DM=yes composes replan_in_dm for the notifier's own loader, and no "
            "or unset composes no key, so a config from before it stays as it was (KIT-338)",
            _replan_composed)

    def dm_refused(extra, fragment, text=None):
        errors = dm_conf(extra, text)[1]
        return any(fragment in e for e in errors), errors

    def _review_composed():
        got = []
        for extra in ("", "REVIEW_STATE_DIR=off\n", "REVIEW_STATE_DIR=/var/stage-e/state\n"):
            conf, errors = dm_conf(extra, good_text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            got.append((errors, json.loads(validate_composed(doc, None)).get("review_state_dir")))
        return got == [([], "~/.stage-e/state"), ([], None), ([], "/var/stage-e/state")], got
    dm_case("conf: REVIEW_STATE_DIR composes review_state_dir for the notifier's own loader, "
            "Stage E's own by default, and `off` composes no key (KIT-336)", _review_composed)

    def _review_role_home():
        # `~/` is the role account's home, as the daemon expands it: a role home inside a
        # git worktree is refused, wherever this installer runs from.
        with tempfile.TemporaryDirectory(prefix="review-home-") as tree:
            os.makedirs(os.path.join(tree, ".git"))
            conf, _errors = dm_conf("", good_text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            doc["state_dir"] = "/var/notifier-state"
            try:
                validate_composed(doc, os.path.join(tree, "home"))
            except SetupError as exc:
                return "'review_state_dir'" in str(exc), str(exc)
            return False, "accepted"
    dm_case("conf: a review_state_dir under ~/ is judged in the role account's home (KIT-336)",
            _review_role_home)

    dm_case("refuse: a REVIEW_STATE_DIR that is not a full path, one under ~/, or off (KIT-336)",
            lambda: dm_refused("REVIEW_STATE_DIR=state\n", "REVIEW_STATE_DIR must be",
                               good_text))

    def _status_composed():
        got = []
        for extra in ("", "STATUS_FILE=off\n", "STATUS_FILE=/var/stage-e/status.json\n"):
            conf, errors = dm_conf(extra, good_text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            got.append((errors, json.loads(validate_composed(doc, None)).get("status_file")))
        return got == [([], "~/.stage-e/status/pipeline-status.json"), ([], None),
                       ([], "/var/stage-e/status.json")], got
    dm_case("conf: STATUS_FILE composes status_file for the notifier's own loader, the status "
            "job's own by default, and `off` composes no key (KIT-350)", _status_composed)

    def _status_role_home():
        with tempfile.TemporaryDirectory(prefix="status-home-") as tree:
            os.makedirs(os.path.join(tree, ".git"))
            conf, _errors = dm_conf("REVIEW_STATE_DIR=off\n", good_text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            doc["state_dir"] = "/var/notifier-state"
            try:
                validate_composed(doc, os.path.join(tree, "home"))
            except SetupError as exc:
                return "'status_file'" in str(exc), str(exc)
            return False, "accepted"
    dm_case("conf: a status_file under ~/ is judged in the role account's home (KIT-350)",
            _status_role_home)

    dm_case("refuse: a STATUS_FILE that is not a full path, one under ~/, or off (KIT-350)",
            lambda: dm_refused("STATUS_FILE=status.json\n", "STATUS_FILE must be", good_text))

    def _acceptance_composed():
        got = []
        for extra in ("", "ACCEPTANCE_LEDGER=off\nLOOK_RECORD_DIR=off\n",
                      "ACCEPTANCE_LEDGER=/var/acc/ledger.json\nLOOK_RECORD_DIR=/var/look\n"):
            conf, errors = dm_conf(extra, good_text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            loaded = json.loads(validate_composed(doc, None))
            got.append((errors, loaded.get("acceptance_ledger"), loaded.get("look_record_dir")))
        return got == [([], "~/.stage-e/state/acceptance-ledger.json", "~/.stage-e/look-records"),
                       ([], None, None), ([], "/var/acc/ledger.json", "/var/look")], got
    dm_case("conf: ACCEPTANCE_LEDGER and LOOK_RECORD_DIR compose for the notifier's own loader, "
            "the acceptance check's own by default, and `off` composes no key (KIT-555)",
            _acceptance_composed)

    def _acceptance_role_home():
        with tempfile.TemporaryDirectory(prefix="acceptance-home-") as tree:
            os.makedirs(os.path.join(tree, ".git"))
            conf, _errors = dm_conf("REVIEW_STATE_DIR=off\nSTATUS_FILE=off\n", good_text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            doc["state_dir"] = "/var/notifier-state"
            try:
                validate_composed(doc, os.path.join(tree, "home"))
            except SetupError as exc:
                return "'acceptance_ledger'" in str(exc) and "'look_record_dir'" in str(exc), str(exc)
            return False, "accepted"
    dm_case("conf: an acceptance_ledger and a look_record_dir under ~/ are judged in the role "
            "account's home (KIT-555)", _acceptance_role_home)

    dm_case("refuse: an ACCEPTANCE_LEDGER or a LOOK_RECORD_DIR that is not a full path, one "
            "under ~/, or off, each named (KIT-555)",
            lambda: (lambda e: (any("ACCEPTANCE_LEDGER must be" in x for x in e)
                                and any("LOOK_RECORD_DIR must be" in x for x in e), e))(
                dm_conf("ACCEPTANCE_LEDGER=ledger.json\nLOOK_RECORD_DIR=look\n", good_text)[1]))

    dm_case("refuse: REPLAN_IN_DM that is neither yes nor no (KIT-338)",
            lambda: dm_refused("DM_USER_IDS=U0SYNTH0001\nREPLAN_IN_DM=true\n",
                               "REPLAN_IN_DM must be yes or no", _dm_text))
    dm_case("refuse: REPLAN_IN_DM=yes with no DM_USER_IDS, where no bridge reads a reply "
            "(KIT-338)",
            lambda: dm_refused("REPLAN_IN_DM=yes\n", "REPLAN_IN_DM=yes needs DM_USER_IDS",
                               good_text))

    dm_case("refuse: DM_USER_IDS beside CHAT_CHANNEL_ID, since each page would post twice "
            "(KIT-296)",
            lambda: dm_refused("DM_USER_IDS=U0SYNTH0001\n",
                               "CHAT_CHANNEL_ID and DM_USER_IDS are both set", good_text))

    def _dm_bad_ids():
        got = [dm_refused("DM_USER_IDS=%s\n" % v, "DM_USER_IDS entry")
               for v in ("@someone", "C0SYNTH0001", "u0synth0001", "U0SYNTH0001 W0SYNTH0002")]
        return all(g[0] for g in got), got
    dm_case("refuse: a DM_USER_IDS entry that is not a Slack member id (KIT-296)", _dm_bad_ids)
    dm_case("refuse: DM_USER_IDS repeating an id (KIT-296)",
            lambda: dm_refused("DM_USER_IDS=U0SYNTH0001,U0SYNTH0001\n",
                               "DM_USER_IDS repeats an id"))

    def _dm_token_names():
        kept, kept_errors = dm_conf("DM_USER_IDS=U0SYNTH0001\nCHAT_TOKEN_ENV=MY_BRIDGE_TOKEN\n")
        dispatcher = dm_refused("DM_USER_IDS=U0SYNTH0001\nCHAT_TOKEN_ENV=SLACK_BOT_TOKEN\n",
                                "may not be SLACK_BOT_TOKEN")
        return (kept_errors == [] and kept.get("CHAT_TOKEN_ENV") == "MY_BRIDGE_TOKEN"
                and dispatcher[0]), (kept_errors, kept.get("CHAT_TOKEN_ENV"), dispatcher)
    dm_case("conf: in DM mode another CHAT_TOKEN_ENV is kept, not refused, and SLACK_BOT_TOKEN "
            "is still refused (KIT-296)", _dm_token_names)

    def _dm_bridge_name():
        import pipeline_bridge_setup as _bs
        return (BRIDGE_CHAT_TOKEN_ENV == _bs.CONF_KEYS["SLACK_TOKEN_ENV"][0],
                (BRIDGE_CHAT_TOKEN_ENV, _bs.CONF_KEYS["SLACK_TOKEN_ENV"][0]))
    dm_case("conf: the DM-mode token name is the bridge installer's own default (KIT-296)",
            _dm_bridge_name)

    # KIT-297: the writer. Off by default, and then the composed config is byte for byte what it
    # was. Like the DM cases, none asserts: a refusal is data, a missing name a named failure.
    w_bin = "/opt/homebrew/bin/claude"

    def w_conf(extra, text=None):
        values, errors = parse_conf((good_text if text is None else text) + extra)
        conf, more = validate_conf(values, person)
        return conf, errors + more

    def w_refused(extra, fragment, text=None):
        errors = w_conf(extra, text)[1]
        return any(fragment in e for e in errors), errors

    def _w_defaults():
        quiet_doc = compose_config(good_conf("WRITER=no\nWRITER_MODEL=sonnet\n"), {}, ["a-1"])
        got = dict((k, CONF_DEFAULTS.get(k)) for k in ("WRITER", "WRITER_BIN", "WRITER_MODEL",
                                                      "WRITER_TOKEN_ENV"))
        return (got == {"WRITER": "no", "WRITER_BIN": "", "WRITER_MODEL": "haiku",
                        "WRITER_TOKEN_ENV": "CLAUDE_WRITER_OAUTH_TOKEN"}
                and not any(k.startswith("writer") for k in _bp_off)
                and quiet_doc == _bp_off), (got, sorted(quiet_doc))
    dm_case("conf: WRITER defaults to no, and no composes not one writer key, whatever the other "
            "WRITER_ keys say, so the config is what it was (KIT-297)", _w_defaults)

    def _w_composed():
        got = []
        for text in (good_text, _dm_text):
            conf, errors = w_conf("WRITER=yes\nWRITER_BIN=%s\n" % w_bin
                                  + ("DM_USER_IDS=U0SYNTH0001\n" if text == _dm_text else ""),
                                  text)
            doc = compose_config(conf, {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                                 ["a-1"])
            body = json.loads(validate_composed(doc, None))
            got.append((errors, dict((k, v) for k, v in body.items() if k.startswith("writer"))))
        want = ([], {"writer": True, "writer_bin": w_bin, "writer_model": "haiku",
                     "writer_token_env": "CLAUDE_WRITER_OAUTH_TOKEN"})
        return got == [want, want], got
    dm_case("conf: WRITER=yes composes writer, writer_bin, writer_model and writer_token_env, in "
            "a channel or in DMs, and the notifier's own loader accepts them (KIT-297)",
            _w_composed)

    def _w_refusals():
        got = [w_refused("WRITER=maybe\n", "WRITER must be yes or no"),
               w_refused("WRITER=yes\n", "WRITER_BIN is required when WRITER=yes"),
               w_refused("WRITER=yes\nWRITER_BIN=claude\n", "WRITER_BIN must be an absolute path"),
               w_refused("WRITER=yes\nWRITER_BIN=~/.local/bin/claude\n",
                         "WRITER_BIN must be an absolute path"),
               w_refused("WRITER_BIN=/opt/../bin/claude\n", "WRITER_BIN must be an absolute path"),
               w_refused("WRITER_MODEL=haiku; rm\n", "WRITER_MODEL 'haiku; rm' is not a model"),
               w_refused("WRITER_TOKEN_ENV=claude_token\n", "WRITER_TOKEN_ENV must be the NAME"),
               w_refused("WRITER_TOKEN_ENV=STAGE_E_LINEAR_API_KEY\n",
                         "WRITER_TOKEN_ENV and LINEAR_KEY_ENV name the same variable"),
               w_refused("WRITER_TOKEN_ENV=NOTIFIER_SLACK_BOT_TOKEN\n",
                         "WRITER_TOKEN_ENV and CHAT_TOKEN_ENV name the same variable"),
               w_refused("DM_USER_IDS=U0SYNTH0001\nWRITER_TOKEN_ENV=BRIDGE_SLACK_BOT_TOKEN\n",
                         "WRITER_TOKEN_ENV and CHAT_TOKEN_ENV name the same variable", _dm_text)]
        return all(g[0] for g in got), [g for g in got if not g[0]]
    dm_case("refuse: WRITER other than yes or no, WRITER=yes with no WRITER_BIN, a WRITER_BIN "
            "that is not absolute, a bad WRITER_MODEL, and a WRITER_TOKEN_ENV that is no name "
            "or is another credential's (KIT-297)", _w_refusals)

    def _w_short_pass():
        short = w_refused("WRITER=yes\nWRITER_BIN=%s\nRUN_TIMEOUT_SECONDS=179\n" % w_bin,
                          "RUN_TIMEOUT_SECONDS (179) is too short for the writer: with "
                          "WRITER=yes a pass needs at least 180 seconds")
        fits = w_conf("WRITER=yes\nWRITER_BIN=%s\nRUN_TIMEOUT_SECONDS=180\n" % w_bin)
        doc = compose_config(fits[0], {"agent:blocked": "lbl-1", "agent:needs-human": "lbl-2"},
                             ["a-1"])
        loads = json.loads(validate_composed(doc, None))["run_timeout_seconds"] == 180
        off = w_conf("RUN_TIMEOUT_SECONDS=60\n")[1]
        return short[0] and fits[1] == [] and loads and off == [], (short, fits[1], off)
    dm_case("refuse: with WRITER=yes, a RUN_TIMEOUT_SECONDS too short for the writer, by the "
            "notifier's own rule, so its loader never refuses what this composes; WRITER=no "
            "keeps any pass length (KIT-297 review)", _w_short_pass)

    def _w_closure():
        # The notifier's own code, its battery left out: a key spelled only in a test, or a
        # module only a test imports, must not pass for the job's.
        with open(os.path.join(HERE, NOTIFIER_SCRIPT), encoding="utf-8") as fh:
            head, _sep, rest = fh.read().partition("\ndef selftest():")
        code = head + rest.partition("\ndef load_config_from")[2]
        unspelled = [k for k in ("writer", "writer_bin", "writer_model", "writer_token_env")
                     if '"%s"' % k not in code or k not in notify.CONFIG_KEYS]
        return ("pipeline_voice.py" in REQUIRED_SCRIPTS
                and "_writer_selftest" in NOTIFIER_SELFTEST_FUNCTIONS
                and unspelled == []), (REQUIRED_SCRIPTS, unspelled)
    dm_case("config: the clone must carry pipeline_voice.py, which the notifier imports when the "
            "writer is on, and every writer key composed is one its config table spells "
            "(KIT-297)", _w_closure)

    def _w_card():
        _res, text = quiet(lambda: print_card("CK-N2", good_conf("WRITER=yes\nWRITER_BIN=%s\n"
                                                                  % w_bin)))
        return ("THE WRITER (KIT-297)" in text and "CLAUDE_WRITER_OAUTH_TOKEN" in text
                and "pipeline_bridge_setup.py writer-token" in text
                and "${WRITER_TOKEN_ENV}" not in text), text[-700:]
    dm_case("card: CK-N2 says the writer's token is the bridge installer's writer-token step's "
            "to write, by its name (KIT-297)", _w_card)
    ok("refuse: a BOUNCE_ACTOR_IDS entry that is no id",
       refused("BOUNCE_ACTOR_IDS=not an id!\n", "BOUNCE_ACTOR_IDS entry"))
    ok("refuse: FINDING_ACTOR_IDS left empty, naming `self` and `off`",
       refused("FINDING_ACTOR_IDS=\n", "FINDING_ACTOR_IDS is empty"))
    ok("refuse: FINDING_ACTOR_IDS mixing `off` with an id",
       refused("FINDING_ACTOR_IDS=off,self\n", "FINDING_ACTOR_IDS mixes `off`"))
    ok("refuse: FINDING_ACTOR_IDS repeating an entry",
       refused("FINDING_ACTOR_IDS=self,self\n", "FINDING_ACTOR_IDS repeats an entry"))
    ok("refuse: a FINDING_ACTOR_IDS entry that is no id",
       refused("FINDING_ACTOR_IDS=not an id!\n", "FINDING_ACTOR_IDS entry"))
    _off_values, _off_errors = parse_conf(good_text + "MONITOR_ACTOR_IDS=off\n")
    ok("conf: MONITOR_ACTOR_IDS=off is accepted, by name",
       _off_errors == [] and validate_conf(_off_values, person)[1] == []
       and _off_values.get("MONITOR_ACTOR_IDS") == "off", _off_errors)
    ok("conf: a label containing `sk-` is not a credential",
       not credential_shape("com.example.task-notifier"))
    ok("conf: the good conf validates", validate_conf(parse_conf(good_text)[0], person)[1] == [])

    example = os.path.join(os.path.dirname(HERE), "notifier.conf.example")
    try:
        with open(example, encoding="utf-8") as fh:
            ex_values, ex_errors = parse_conf(fh.read())
        ex_more = validate_conf(ex_values, person)[1]
        ok("conf: the committed example names every key, and only its placeholders are refused",
           not ex_errors and set(ex_values) == CONF_KEYS and len(ex_more) == 2
           and all("not been edited" in e for e in ex_more)
           and all(ex_values[k] == CARD_EXAMPLE[k] for k in ex_values),
           "parse %s; keys %s; validation %s" % (ex_errors, sorted(CONF_KEYS ^ set(ex_values)), ex_more))
    except OSError as exc:
        ok("conf: the committed example is readable", False, str(exc))

    # ── a fake machine: real /bin/sh as the "role account", launchd and dscl scripted ────
    fake_notifier = (
        # The config keys the real notifier knows, spelled the way its config table spells
        # them: the config step asks the clone's notifier source for exactly these.
        "# config keys: " + " ".join('"%s"' % k for k in sorted(notify.CONFIG_KEYS)) + "\n"
        "import json, os, sys\n"
        "home = os.environ['HOME']\n"
        "tok = os.environ.get('NOTIFIER_SLACK_BOT_TOKEN', '')\n"
        "cfg = sys.argv[sys.argv.index('--config') + 1]\n"
        "p = os.path.join(home, '.fake-exit')\n"
        "code = int(open(p).read().strip()) if os.path.exists(p) else 0\n"
        "print('fake notifier: token sourced, %d chars; config %s; dry %s' % (len(tok), "
        "'found' if os.path.exists(cfg) else 'MISSING', '--dry-run' in sys.argv))\n"
        "print('a leaky transport would echo: Authorization: Bearer %s' % tok)\n"
        "state = os.path.join(home, '.stage-e', 'state')\n"
        "os.makedirs(state, exist_ok=True)\n"
        "want = os.path.join(home, '.fake-would')\n"
        "for i in range(int(open(want).read()) if os.path.exists(want) else 0):\n"
        "    print('WOULD SEND  KIT-%d  agent:blocked' % (100 + i))\n"
        "summary = 'fake pass summary, exit %d' % code\n"
        "json.dump({'schema': " + repr(notify.HEARTBEAT_SCHEMA) + ", 'at': '2026-01-01T00:00:00Z', "
        "'dry': '--dry-run' in sys.argv, 'exit': code, 'summary': summary}, "
        "open(os.path.join(state, 'notifier-heartbeat.json'), 'w'))\n"
        "print(summary)\n"
        "sys.exit(code)\n")

    real_user = invoking_user()

    class FakeMachine(se.Runner):
        """`sudo -u <role> -H /bin/sh -c …` runs the script through a REAL /bin/sh with HOME set to
        a temporary role home; launchd, dscl, plutil and `sudo install` are emulated. Files the
        battery creates are owned by whoever runs it, and a real `sudo -u` would show the role
        account there, so the probe's `owner=` field is translated — nothing else is."""

        def __init__(self, home, role, dry_run=False):
            se.Runner.__init__(self, dry_run=dry_run)
            self.home = home
            self.role = role
            self.plists = {}                  # what is on disk
            self.loaded = False
            self.loaded_body = None           # what launchd holds, which is NOT the same thing
            self.print_arguments = True
            self.selftest_rc = 0
            self.role_scripts = []
            self.sudo_argv = []
            # The role account's PATH. A case empties it to take the hashing tools away.
            self.shell_path = "/usr/bin:/bin"
            # (script, stdout) -> stdout: a case that needs the role shell to say LESS than it
            # did edits its answer here, after the real /bin/sh ran.
            self.stdout_filter = None
            # KIT-850: launchd's overrides, {label: True disabled / False enabled}; absent is a
            # label a restart loads. `run_at_load` is what the job's first pass leaves behind,
            # called when a load takes. `boot_answer` is (rc, err) a load answers instead.
            # `disabled_rc` is what `print-disabled` exits with.
            self.disabled = {}
            self.run_at_load = None
            self.boot_answer = None
            self.disabled_rc = 0

        def bootstrap(self, path):
            """What a person does at CK-N3: launchd takes a COPY of the file as it is now."""
            self.loaded_body = self.plists.get(path)
            self.loaded = True

        def _launchctl(self, argv):
            """`sudo launchctl` print-disabled, disable, enable, bootstrap and bootout, as
            launchd answers them: a disabled label will not load, whatever its plist says."""
            verb = argv[2]
            if verb == "print-disabled":
                if self.disabled_rc:
                    return se.Result(self.disabled_rc, "", "Operation not permitted")
                body = "".join('\t"%s" => %s\n' % (lab, "disabled" if off else "enabled")
                               for lab, off in sorted(self.disabled.items()))
                return se.Result(0, "disabled services = {\n%s}\n" % body)
            if verb in ("disable", "enable"):
                self.disabled[argv[3].split("/", 1)[1]] = verb == "disable"
                return se.Result(0)
            if verb == "bootout":
                self.loaded = False
                return se.Result(0)
            label = os.path.basename(argv[4])[:-len(".plist")]
            if self.boot_answer:
                return se.Result(*self.boot_answer)
            if self.disabled.get(label):
                return se.Result(5, "", "Bootstrap failed: 5: Input/output error")
            self.bootstrap(argv[4])
            if self.run_at_load:
                self.run_at_load()
            return se.Result(0)

        def _print_text(self, label):
            """`launchctl print` as macOS 26 prints it: the arguments one per line, and the run
            interval. Read off what launchd HOLDS, never off the file."""
            doc = plistlib.loads((self.loaded_body or "").encode("utf-8"))
            lines = ["system/%s = {" % label, "\tstate = not running", "\tprogram = /bin/sh"]
            if self.print_arguments:
                lines.append("\targuments = {")
                lines += ["\t\t" + str(a) for a in doc.get("ProgramArguments") or []]
                lines.append("\t}")
                lines.append("\trun interval = %d seconds" % int(doc.get("StartInterval") or 0))
            lines.append("}")
            return "\n".join(lines) + "\n"

        # `cwd` is accepted and ignored: the Stage E runner this subclasses gains it in a
        # sibling pull request, and every script here starts by standing somewhere it can read.
        # A fake whose signature is narrower than its base breaks only once both land.
        def _exec(self, argv, stdin, timeout, cwd=None, **kwargs):
            argv = list(argv)
            if argv[0] == "sudo":
                self.sudo_argv.append(argv)
            if argv[:2] == ["sudo", "-u"] and argv[3:6] == ["-H", "/bin/sh", "-c"]:
                script = argv[6].replace("/usr/bin/python3", sys.executable)
                self.role_scripts.append(argv[6])
                p = subprocess.run(["/bin/sh", "-c", script], input=stdin, capture_output=True,
                                   text=True, timeout=timeout,
                                   env={"HOME": self.home, "PATH": self.shell_path})
                out = p.stdout.replace("owner=%s " % real_user, "owner=%s " % self.role)
                if self.stdout_filter is not None:
                    out = self.stdout_filter(argv[6], out)
                return se.Result(p.returncode, out, p.stderr)
            if argv[:1] == ["dscl"]:
                return se.Result(0, "NFSHomeDirectory: %s\n" % self.home)
            if len(argv) == 3 and argv[2] == "--selftest":
                return se.Result(self.selftest_rc, "90 checks, %d failed\n" % self.selftest_rc)
            if argv[:2] == ["test", "-e"]:
                return se.Result(0 if argv[2] in self.plists else 1)
            if argv[:1] == ["cat"]:
                if argv[1] in self.plists:
                    return se.Result(0, self.plists[argv[1]])
                return se.Result(1, "", "No such file")
            if argv[:2] == ["plutil", "-lint"]:
                with open(argv[2], "rb") as fh:
                    try:
                        plistlib.load(fh)
                        return se.Result(0, "OK")
                    except Exception as exc:                      # noqa: BLE001
                        return se.Result(1, str(exc))
            if argv[:2] == ["sudo", "install"]:
                with open(argv[-2], encoding="utf-8") as fh:
                    self.plists[argv[-1]] = fh.read()
                return se.Result(0)
            if argv[:3] == ["sudo", "launchctl", "print"]:
                if not self.loaded:
                    return se.Result(113, "", "Could not find service")
                return se.Result(0, self._print_text(argv[3].split("/", 1)[-1]))
            if argv[:2] == ["sudo", "launchctl"] and argv[2] in (
                    "print-disabled", "disable", "enable", "bootstrap", "bootout"):
                return self._launchctl(argv)
            return se.Result(1, "", "FakeMachine: nothing scripted for %s" % se._fmt(argv)[:120])

    class FakeTracker(object):
        def __init__(self, labels=None, viewer="viewer-uuid-0001", reject=False, unreachable=False):
            self.labels = labels if labels is not None else [
                {"id": "11111111-aaaa-bbbb-cccc-000000000001", "name": "agent:blocked", "team": None},
                {"id": "11111111-aaaa-bbbb-cccc-000000000002", "name": "agent:needs-human", "team": None}]
            self.viewer, self.reject, self.unreachable = viewer, reject, unreachable
            self.built_with = []

        def __call__(self, key_value):
            self.built_with.append(key_value)
            return self

        def _gate(self):
            if self.reject:
                raise TrackerError("the tracker refused the key %s (HTTP 401)" % key, rejected=True)
            if self.unreachable:
                raise TrackerError("the tracker was unreachable (offline)")

        def viewer_id(self):
            self._gate()
            return self.viewer

        def labels_named(self, name):
            self._gate()
            return [dict(l) for l in self.labels if l["name"] == name]

        def team_named(self, key):
            self._gate()
            return {"id": "team-" + key, "key": key, "name": key} if key in self.teams else None

    FakeTracker.teams = ("KIT", "TOD")

    def real_pass(home, exit_code=0, dry=False, ago=30, summary="sent 1, labelled 1, declined 0",
                  **counts):
        """What the LOADED job leaves behind, which is not what the rehearsal leaves behind.
        `counts` are heartbeat fields a case needs (`declined`, `capped`); an older notifier
        wrote no `capped`, so none is written unless a case asks."""
        state = os.path.join(home, ".stage-e", "state")
        if not os.path.isdir(state):
            os.makedirs(state)
        when = datetime.fromtimestamp(time.time() - ago, timezone.utc)
        doc = {"schema": notify.HEARTBEAT_SCHEMA, "at": when.strftime("%Y-%m-%dT%H:%M:%SZ"),
               "dry": dry, "exit": exit_code, "summary": summary}
        doc.update(counts)
        with open(os.path.join(state, "notifier-heartbeat.json"), "w", encoding="utf-8") as fh:
            json.dump(doc, fh)

    def checkout_of(home):
        """THIS CHECKOUT's scripts, as preflight compares the clone with them: beside the fake
        role home, holding the same bytes the clone does, so a fresh fixture is level and a
        case that wants drift edits one side."""
        return os.path.join(os.path.dirname(home), "checkout", "scripts")

    import pipeline_heartbeat_monitor as hbm

    def monitor_beat(home, ago=30, result="ok", dry=False):
        """The heartbeat MONITOR's own heartbeat, written by its own writer, `ago` seconds old,
        where the Stage E installer's config puts it (`state_dir`, ~/.stage-e/state)."""
        sdir = os.path.join(home, ".stage-e", "state")
        os.makedirs(sdir, exist_ok=True)
        saved_now = hbm._now
        hbm._now = lambda: time.time() - ago
        try:
            hbm.write_heartbeat({"monitor_state_dir": sdir}, result=result, dry_run=dry,
                                detail="selftest")
        finally:
            hbm._now = saved_now

    def new_home(root, with_token=True, with_key=True, extra_lines=()):
        home = os.path.join(root, "role-home")
        scripts = os.path.join(home, ".stage-e", "kit", "scripts")
        os.makedirs(scripts)
        os.makedirs(checkout_of(home), exist_ok=True)
        os.chmod(os.path.join(home, ".stage-e"), 0o700)
        for name in REQUIRED_SCRIPTS:
            for where in (scripts, checkout_of(home)):
                with open(os.path.join(where, name), "w", encoding="utf-8") as fh:
                    fh.write(fake_notifier if name == NOTIFIER_SCRIPT else "# fake\n")
        lines = list(extra_lines)
        if with_key:
            lines.append("STAGE_E_LINEAR_API_KEY=" + key)
        lines.append("GH_TOKEN=" + gh)
        if with_token:
            lines.append("NOTIFIER_SLACK_BOT_TOKEN=" + token)
        env_file = os.path.join(home, ".stage-e", "env")
        with open(env_file, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        os.chmod(env_file, 0o600)
        return home

    def machine_ctx(root, conf=None, home=None, env=None, tty=False, reader=None, tracker=None,
                    dry_run=False, state=None):
        home = home or new_home(root)
        conf = conf or good_conf()
        fake = FakeMachine(home, conf["ROLE_ACCOUNT"], dry_run=dry_run)
        st = state or State(os.path.join(root, "ledger"))
        ctx = Ctx(conf, fake, st,
                  env={"STAGE_E_LINEAR_API_KEY": key} if env is None else env, tty=tty,
                  transport_factory=tracker or FakeTracker(), token_reader=reader)
        ctx.checkout_scripts = checkout_of(home)
        return ctx, fake

    def with_env(extra, fn):
        """Run fn with these variables set in the real environment, and remove them after."""
        os.environ.update(extra)
        try:
            return fn()
        finally:
            for name in extra:
                os.environ.pop(name, None)

    def rows_of(rows):
        return dict((s, o) for s, o, _d in rows)

    def snapshot(path):
        snap = {}
        for base, _dirs, files in os.walk(path):
            for name in files:
                full = os.path.join(base, name)
                info = os.stat(full)
                with open(full, "rb") as fh:
                    # Inode and mtime too: a rewrite within the same second can be byte-identical.
                    snap[full] = (fh.read(), info.st_mode & 0o777, info.st_ino, info.st_mtime_ns)
        return snap

    captured = []
    tmp_root = tempfile.mkdtemp(prefix="notifier-setup-selftest.")
    try:
        # ── 3. the install, pass by pass, through each human gate, across fresh ledgers ──
        root = os.path.join(tmp_root, "install")
        os.makedirs(root)
        ledger = os.path.join(root, "ledger")
        home = new_home(root)
        # The Stage E installer's heartbeat monitor config, already on the machine. This
        # installer READS it for the handover and must never write it: the Stage E step
        # compares that file whole and rewrites it, so anything written here would be
        # reverted on its next run (the KIT-171 defect class).
        monitor_file = os.path.join(home, ".stage-e", "monitor.json")
        with open(monitor_file, "w", encoding="utf-8") as fh:
            json.dump({"notify_ticket_id": "KIT-7", "linear_key_env": "STAGE_E_LINEAR_API_KEY",
                       "watch": ["review-poller", "bounce-driver", "finding-poller", "notifier"],
                       "intervals": {"notifier": 300 + 240}, "run_interval_seconds": 1800}, fh)
        monitor_before = snapshot(os.path.dirname(monitor_file))[monitor_file]
        # …and running: its own heartbeat is fresh, as a loaded monitor leaves it.
        monitor_beat(home)
        ctx, fake = machine_ctx(root, home=home)
        code, out = quiet(lambda: cmd_run(ctx, dry_run=False))
        captured.append(out)
        got = rows_of(run_steps_rows(ctx))
        ok("run: a fresh machine passes preflight and stops at CK-N1 with exit 10",
           code == EX_BLOCKED and got.get("preflight") == ALREADY_DONE
           and got.get("slack-app") == BLOCKED and "CK-N1" in out, "%s\n%s" % (got, out[-900:]))
        ok("ledger: written to disk at directory 700 and file 600",
           os.path.exists(os.path.join(ledger, "state.json"))
           and os.stat(ledger).st_mode & 0o777 == 0o700
           and os.stat(os.path.join(ledger, "state.json")).st_mode & 0o777 == 0o600)
        fresh = subprocess.run([sys.executable, os.path.abspath(__file__), "status", "--state", ledger],
                               capture_output=True, text=True, timeout=120)
        captured.append(fresh.stdout + fresh.stderr)
        ok("status: a FRESH PROCESS replays the ledger from disk",
           "slack-app" in fresh.stdout and BLOCKED in fresh.stdout and "card CK-N1" in fresh.stdout
           and fresh.returncode == EX_BLOCKED, fresh.stdout[-800:] + fresh.stderr[-400:])

        # a second context, from the same temporary home, signs the gate
        _v, out = quiet(lambda: cmd_attest(State(ledger), A_PRIVATE, "pq", "private; second account "
                                           "could not join", conf=good_conf(), env={}))
        captured.append(out)
        ok("attest: a sign-off in one context is on disk for the next",
           (State(ledger).data["attestations"].get(A_PRIVATE) or {}).get("channel_id") == "C0SYNTHETIC1")

        ctx, fake = machine_ctx(root, home=home, state=State(ledger))
        code, out = quiet(lambda: cmd_run(ctx, dry_run=False))
        captured.append(out)
        got = dict((s, o) for s, o, _d in run_steps_rows(ctx))
        ok("run: past the first human gate, it writes config and job, runs the dry run, stops at CK-N3",
           code == EX_BLOCKED and got.get("slack-app") == ALREADY_DONE
           and got.get("credentials") == ALREADY_DONE and got.get("config") == DONE
           and got.get("job") == DONE and got.get("dry-run") == DONE and got.get("enable") == BLOCKED,
           "%s\n%s" % (got, out[-1500:]))
        cfg_path = os.path.join(home, ".stage-e", "notifier.json")
        ok("config: written as the role account at mode 600",
           os.path.exists(cfg_path) and os.stat(cfg_path).st_mode & 0o777 == 0o600)
        dry_scripts = [s for s in fake.role_scripts if s.endswith(" --dry-run")]
        plist_file = plist_path(ctx.conf)
        plist_doc = plistlib.loads(fake.plists.get(plist_file, "").encode("utf-8") or b"<plist/>") \
            if plist_file in fake.plists else {}
        ok("dry run: the step runs the plist's OWN command, plus --dry-run",
           len(dry_scripts) == 1 and plist_doc
           and dry_scripts[0] == "cd / && " + plist_doc["ProgramArguments"][2] + " --dry-run",
           "%s | %s" % (dry_scripts, plist_doc.get("ProgramArguments")))
        ok("dry run: the env file really was sourced (the fake notifier saw the token's length)",
           "token sourced, %d chars" % len(token) in out and "config found" in out, out[-1200:])
        ok("secret: a token a component echoes is withheld by shape, never printed",
           token not in out and "withheld" in out, out[-1200:])

        # The person does CK-N3 themselves, and the loaded job then takes its own passes.
        plists = fake.plists
        ctx, fake2 = machine_ctx(root, home=home, state=State(ledger))
        fake2.plists = plists
        fake2.bootstrap(plist_file)
        code, out = quiet(lambda: cmd_run(ctx, dry_run=False))
        ok("enable: loaded, but the only heartbeat is the rehearsal's — NOT MEASURED, not done",
           code == EX_UNKNOWN and rows_of(run_steps_rows(ctx)).get("enable") == UNKNOWN
           and "REHEARSAL" in out and "wait one interval" in out, out[-900:])
        real_pass(home)
        ctx, fake2 = machine_ctx(root, home=home, state=State(ledger))
        fake2.plists = plists
        fake2.bootstrap(plist_file)
        code, out = quiet(lambda: cmd_run(ctx, dry_run=False))
        captured.append(out)
        ok("run: loaded and running, it stops at CK-N4 and does NOT re-run the rehearsal",
           code == EX_BLOCKED and "CK-N4" in out
           and rows_of(run_steps_rows(ctx)).get("enable") == ALREADY_DONE
           and not [s for s in fake2.role_scripts if s.endswith(" --dry-run")],
           "%s\n%s" % (rows_of(run_steps_rows(ctx)), out[-900:]))
        ok("never loads: no launchctl bootstrap was ever issued",
           not [a for a in fake.sudo_argv + fake2.sudo_argv if "bootstrap" in a])

        _v, out = quiet(lambda: cmd_attest(State(ledger), A_FIRST_PING, "pq", "KIT-0: pinged, link "
                                           "opened, label landed", env={}))
        captured.append(out)
        ctx, fake3 = machine_ctx(root, home=home, state=State(ledger))
        fake3.plists = plists
        fake3.bootstrap(plist_file)
        code, out = quiet(lambda: cmd_run(ctx, dry_run=False))
        captured.append(out)
        ok("run: a settled machine exits 0 and says what is on, off and not proven",
           code == EX_OK and "KIT-156" in out and "KIT-118" in out and "KIT-157" in out
           and "NOT PROVEN" in out and not fake3.writes, out[-1500:])
        ok("handover: the interval it reports is the one launchd holds, not the conf's",
           "every 300 s" in out and "LOADED" in out, out[-1200:])
        ok("handover: with both ends configured, the daemon-health page is ON — and the "
           "monitor's own config was read, never written",
           "ON: the daemon-health page" in out and "KIT-7" in out
           and snapshot(os.path.dirname(monitor_file)).get(monitor_file) == monitor_before,
           out[-1500:])
        with open(cfg_path, encoding="utf-8") as fh:
            composed_doc = json.load(fh)
        ok("config: MONITOR_ACTOR_IDS=self (the default) composes the key's own user",
           composed_doc.get("monitor_actor_ids") == ["viewer-uuid-0001"], composed_doc)

        # ── 3b. AN INSTALL FROM BEFORE KIT-156, verified without the key ───────────────
        # Its ledger has no monitor ids and its notifier.json no monitor_actor_ids, so the
        # running notifier pages on the health marks from nobody. `verify` asks for no key, so
        # the labels row is NOT MEASURED and the ledger's old ids stand. Composing from those
        # would reproduce the old file byte for byte and call it current, and the handover
        # would read ON off the conf's default. Neither may happen: the config row waits on
        # the labels step, and the handover says OFF, naming the key the file lacks. A copy of
        # the settled machine, so the sections below keep theirs.
        old_root = tempfile.mkdtemp(prefix="pre-kit156.", dir=tmp_root)
        old_home = os.path.join(old_root, "role-home")
        shutil.copytree(home, old_home, symlinks=True)
        # A fixture that keeps "this checkout" beside the role home (so a preflight can compare
        # the clone with it) needs that folder copied too, or the old install reads as a
        # checkout it cannot hash. Absent, there is nothing to copy.
        here_checkout = os.path.join(os.path.dirname(home), "checkout")
        if os.path.isdir(here_checkout):
            shutil.copytree(here_checkout, os.path.join(old_root, "checkout"), symlinks=True)
        old_ledger = os.path.join(old_root, "ledger")
        shutil.copytree(ledger, old_ledger)
        old_state = State(old_ledger)
        old_ids = dict(old_state.data.get("ids") or {})
        old_ids.pop("monitor_actor_ids", None)
        old_state.data["ids"] = old_ids
        old_body = validate_composed(compose_config(good_conf(), old_ids["label_ids"],
                                                    old_ids["executor_actor_ids"]), old_home)
        # Everything that install signed and recorded was bound to ITS config, as it would be.
        old_state.data["notes"][NOTE_CONFIG] = _sha(old_body)
        old_state.data["notes"][NOTE_DRY_RUN]["config_sha256"] = _sha(old_body)
        old_state.data["attestations"][A_FIRST_PING]["config_sha256"] = _sha(old_body)
        old_state.save()
        old_cfg = os.path.join(old_home, ".stage-e", "notifier.json")
        with open(old_cfg, "w", encoding="utf-8") as fh:
            fh.write(old_body)
        os.chmod(old_cfg, 0o600)

        def old_machine(env):
            c, f = machine_ctx(old_root, home=old_home, state=State(old_ledger), env=env)
            f.plists = dict(plists)
            f.bootstrap(plist_file)
            return c, f

        c_old, f_old = old_machine({})
        code_old, out_old = quiet(lambda: cmd_verify(c_old))
        captured.append(out_old)
        rows_old = rows_of(run_steps_rows(c_old))
        ok("verify, an install from before KIT-156, no key: the config row is NOT current — it "
           "waits on the labels step for the monitor ids",
           rows_old.get("labels") == UNKNOWN and rows_old.get("config") not in (ALREADY_DONE, DONE)
           and "heartbeat-monitor author ids" in out_old, "%s\n%s" % (rows_old, out_old[-1500:]))
        ok("…and the handover says the daemon-health page is OFF, naming the key the notifier's "
           "config lacks — never ON",
           "ON: the daemon-health page" not in out_old
           and "OFF: the daemon-health page" in out_old and "monitor_actor_ids" in out_old,
           out_old[-1500:])
        # With the key, `verify` resolves the ids: the config row names the rewrite, and until
        # `run` writes it the page is still OFF — the job reads the file, not the ledger.
        c_old2, f_old2 = old_machine({"STAGE_E_LINEAR_API_KEY": key})
        code_old2, out_old2 = quiet(lambda: cmd_verify(c_old2))
        captured.append(out_old2)
        rows_old2 = rows_of(run_steps_rows(c_old2))
        ok("verify WITH the key: the config would change, and the page stays OFF until it does",
           rows_old2.get("config") == WOULD_CHANGE and "ON: the daemon-health page" not in out_old2
           and "OFF: the daemon-health page" in out_old2 and not f_old2.writes,
           "%s\n%s" % (rows_old2, out_old2[-1500:]))
        c_old3, f_old3 = old_machine({"STAGE_E_LINEAR_API_KEY": key})
        code_old3, out_old3 = quiet(lambda: cmd_run(c_old3, dry_run=False))
        captured.append(out_old3)
        with open(old_cfg, encoding="utf-8") as fh:
            upgraded = json.load(fh)
        ok("run WITH the key writes monitor_actor_ids into the notifier's config",
           upgraded.get("monitor_actor_ids") == ["viewer-uuid-0001"]
           and rows_of(run_steps_rows(c_old3)).get("config") == DONE and code_old3 != EX_OK,
           "%s %s\n%s" % (upgraded, code_old3, out_old3[-900:]))
        # …and once the loaded job has run on it, the first-ping sign-off made on the old config
        # no longer holds: card CK-N4 comes back, as NOTIFIER-OPERATOR.md says it does.
        real_pass(old_home)
        c_old4, f_old4 = old_machine({"STAGE_E_LINEAR_API_KEY": key})
        code_old4, out_old4 = quiet(lambda: cmd_run(c_old4, dry_run=False))
        captured.append(out_old4)
        ok("…and after the job's next real pass, card CK-N4 comes back",
           code_old4 == EX_BLOCKED and rows_of(run_steps_rows(c_old4)).get("first-ping") == BLOCKED
           and "CK-N4" in out_old4, "%s\n%s" % (code_old4, out_old4[-900:]))

        def settled(**kw):
            """A machine on which every row holds: loaded, running this plist, passing."""
            c, f = machine_ctx(root, home=home, state=State(ledger), **kw)
            f.plists = plists
            f.bootstrap(plist_file)
            return c, f

        # ── 4. a loaded job that is NOT working is never a green row ────────────────────
        for name, kwargs, want, needle in (
                ("its last real pass declined every ping (exit 3)",
                 {"exit_code": 3, "summary": "sent 0, labelled 0, declined 2 | KIT-1: chat refused "
                                             "(invalid_auth)"}, FAILED, "DECLINED what it found"),
                ("its last real pass exited 1", {"exit_code": 1, "summary": "tracker unreachable"},
                 FAILED, "exited 1"),
                ("its last real pass exited 4", {"exit_code": 4, "summary": "deadline"}, FAILED,
                 "exited 4"),
                ("nothing has run since the rehearsal", {"dry": True}, UNKNOWN, "REHEARSAL"),
                ("the last pass is older than a pass may take", {"ago": 10 ** 6}, UNKNOWN,
                 "NOT RUNNING")):
            real_pass(home, **kwargs)
            c, f = settled()
            code, out = quiet(lambda: cmd_verify(c))
            captured.append(out)
            row = rows_of(run_steps_rows(c)).get("enable")
            ok("enable: %s is not done" % name,
               row == want and needle in out and "No drift" not in out
               and code in (EX_FAILED, EX_UNKNOWN) and not [s for s in f.role_scripts
                                                            if "--dry-run" in s],
               "%s %s\n%s" % (row, code, out[-700:]))
        # KIT-330: right after the Mac wakes, a working job's beat is old by the clock and on
        # time by its schedule. The beat carries the awake clock the job read beside `at`: with
        # it the beat is aged in awake time and the row says the Mac slept; one stale in awake
        # time is still NOT RUNNING; one with no clock (the loop above) is judged by the clock.
        def enable_row(awake_clock, awake_now, ago=10 ** 6):
            extra = {} if awake_clock is None else {"awake_clock": awake_clock}
            real_pass(home, ago=ago, **extra)
            c_, f_ = settled()
            c_.awake_clock, c_.boot_wall = (lambda: awake_now), (lambda: time.time() - 10 ** 8)
            code_, out_ = quiet(lambda: cmd_verify(c_))
            captured.append(out_)
            erow = [(o, d) for st, o, d in run_steps_rows(c_) if st == "enable"]
            return (erow[0][0] if erow else None), out_ + "\nROW: " + (erow[0][1] if erow else "")
        row_slept, out_slept = enable_row(50000.0, 50050.0)
        row_long, out_long = enable_row(50000.0, 50000.0 + 10 ** 6)
        row_none, out_none = enable_row(None, 50050.0)
        ok("enable: a beat old by the clock but recent in awake time is working, and the sleep "
           "is named",
           row_slept == ALREADY_DONE and "the Mac slept for" in out_slept
           and "NOT RUNNING" not in out_slept, "%s\n%s" % (row_slept, out_slept[-700:]))
        ok("enable: a beat stale in awake time is still NOT RUNNING, in awake time",
           row_long == UNKNOWN and "NOT RUNNING" in out_long and "in awake time" in out_long,
           "%s\n%s" % (row_long, out_long[-700:]))
        ok("enable: a beat with no awake clock (an older notifier's) is judged by the clock",
           row_none == UNKNOWN and "NOT RUNNING" in out_none and "in awake time" not in out_none,
           "%s\n%s" % (row_none, out_none[-700:]))
        beat_file = os.path.join(home, ".stage-e", "state", "notifier-heartbeat.json")
        os.remove(beat_file)
        c, f = settled()
        code, out = quiet(lambda: cmd_verify(c))
        captured.append(out)
        ok("enable: a loaded job that has written NO heartbeat is not done",
           rows_of(run_steps_rows(c)).get("enable") == UNKNOWN and "NO heartbeat" in out
           and "No drift" not in out, out[-700:])
        real_pass(home, exit_code=4, summary="deadline: overran RUN_TIMEOUT_SECONDS")
        hb_before = open(os.path.join(home, ".stage-e", "state",
                                      "notifier-heartbeat.json"), encoding="utf-8").read()
        c, f = settled()
        code, out = quiet(lambda: cmd_run(c, dry_run=False))
        captured.append(out)
        hb_after = open(os.path.join(home, ".stage-e", "state",
                                     "notifier-heartbeat.json"), encoding="utf-8").read()
        ok("run: a failing real pass is not answered by re-running the rehearsal over it",
           code == EX_FAILED and hb_after == hb_before and "exited 4" in out
           and not [s for s in f.role_scripts if "--dry-run" in s], "%s\n%s" % (code, out[-700:]))

        # ── 5. a loaded job running a DIFFERENT plist stays blocked, run after run ───────
        real_pass(home)
        moved = dict(good_conf())
        moved["INTERVAL_SECONDS"] = "600"
        c, f = settled(conf=moved)
        code, out = quiet(lambda: cmd_run(c, dry_run=False))
        captured.append(out)
        ok("enable: the plist changed under a loaded job — CK-N3, naming the interval",
           code == EX_BLOCKED and rows_of(run_steps_rows(c)).get("enable") == BLOCKED
           and "600 s" in out and "CK-N3" in out, out[-800:])
        c2, f2 = machine_ctx(root, home=home, state=State(ledger), conf=moved)
        f2.plists, f2.loaded_body, f2.loaded = f.plists, f.loaded_body, True
        code, out = quiet(lambda: cmd_run(c2, dry_run=False))
        captured.append(out)
        ok("enable: a SECOND run with nothing reloaded still blocks — the warning is not one-shot",
           code == EX_BLOCKED and rows_of(run_steps_rows(c2)).get("job") == ALREADY_DONE
           and rows_of(run_steps_rows(c2)).get("enable") == BLOCKED, out[-800:])
        c3, f3 = machine_ctx(root, home=home, state=State(ledger), conf=moved)
        f3.plists = f.plists
        f3.bootstrap(plist_file)
        real_pass(home)
        code, out = quiet(lambda: cmd_run(c3, dry_run=False))
        ok("enable: once the person reloads it, the row clears", code == EX_OK, out[-800:])
        # A path change keeps the interval and moves the COMMAND: the loaded job then pages
        # from the old config file, which is the damaging half of the same defect.
        elsewhere = dict(good_conf())
        elsewhere["NOTIFIER_CONFIG"] = "~/.stage-e/notifier-v2.json"
        c6, f6 = machine_ctx(root, home=home, state=State(ledger), conf=elsewhere)
        f6.plists, f6.loaded_body, f6.loaded = f3.plists, f3.loaded_body, True
        code, out = quiet(lambda: cmd_run(c6, dry_run=False))
        captured.append(out)
        ok("enable: a loaded job whose COMMAND differs blocks, even at the same interval",
           code == EX_BLOCKED and rows_of(run_steps_rows(c6)).get("enable") == BLOCKED
           and "DIFFERENT command" in out, out[-800:])
        c4, f4 = settled()
        f4.print_arguments = False
        code, out = quiet(lambda: cmd_verify(c4))
        captured.append(out)
        ok("enable: a launchd print naming neither arguments nor interval is NOT MEASURED",
           rows_of(run_steps_rows(c4)).get("enable") == UNKNOWN and "could not be measured" in out,
           out[-700:])

        # …and put the fixture back the way section 3 left it: the conf's own plist, installed,
        # loaded, with a real pass behind it.
        c5, f5 = settled()
        quiet(lambda: cmd_run(c5, dry_run=False))
        f5.bootstrap(plist_file)
        real_pass(home)
        code, out = quiet(lambda: cmd_run(c5, dry_run=False))
        ok("the fixture is settled again after the reload cases", code == EX_OK, out[-600:])

        # ── 6. verify never writes, never records, and on a settled machine exits 0 ──────
        real_pass(home)
        before_home, before_ledger = snapshot(home), snapshot(ledger)
        ctx, fake4 = settled()
        code, out = quiet(lambda: cmd_verify(ctx))
        captured.append(out)
        ok("verify: a settled machine exits 0", code == EX_OK, out[-1200:])
        ok("verify: no write, and the role home and the ledger are byte-identical after",
           not fake4.writes and snapshot(home) == before_home and snapshot(ledger) == before_ledger)
        ok("verify: the rehearsal is never re-run",
           not [s for s in fake4.role_scripts if "--dry-run" in s])

        def boom(_ctx, _apply):
            raise RuntimeError("an escaped bug\ncarrying %s" % key)

        ctx, fake5 = settled()
        broken = tuple((s, t, boom if s == "labels" else f) for s, t, f in STEPS)
        saved_steps = globals()["STEPS"]
        globals()["STEPS"] = broken
        try:
            code, out = quiet(lambda: cmd_verify(ctx))
        finally:
            globals()["STEPS"] = saved_steps
        captured.append(out)
        ok("verify: an escaped exception is a FAILED row, the pass keeps going, and it never raises",
           code == EX_FAILED and "unexpected RuntimeError" in out and "handover" in out
           and key not in out, out[-900:])
        partial = dict(good_conf())
        partial.pop("JOB_LABEL")
        ctx, _f = machine_ctx(os.path.join(root, "partial"), conf=partial)
        try:
            code, out = quiet(lambda: cmd_verify(ctx))
            ok("verify: an exception outside every step is exit 1 and a named BUG, not a traceback",
               code == EX_FAILED and "BUG: verify raised KeyError" in out, out[-400:])
        except Exception as exc:                                  # noqa: BLE001
            ok("verify: an exception outside every step is exit 1 and a named BUG, not a traceback",
               False, "it raised %r" % exc)

        # ── 5. no secret anywhere: every captured output, and the ledger file ────────────
        with open(os.path.join(ledger, "state.json"), encoding="utf-8") as fh:
            ledger_text = fh.read()
        joined = "\n".join(captured)
        ok("secret: the planted token appears in no output and nowhere in the ledger",
           token not in joined and token not in ledger_text)
        ok("secret: the planted tracker key appears in no output and nowhere in the ledger",
           key not in joined and key not in ledger_text)

        # ── 6. the typed token: stdin only, other lines kept, mode 600, CK-N2 without a tty ─
        root6 = os.path.join(tmp_root, "typed")
        os.makedirs(root6)
        home6 = new_home(root6, with_token=False,
                         extra_lines=("NOTIFIER_SLACK_BOT_TOKEN=not-a-bot-token", "OTHER_NAME=kept"))
        ctx, fake6 = machine_ctx(root6, home=home6, tty=True, reader=lambda _p: token)
        res, out = quiet(lambda: step_credentials(ctx, True))
        with open(os.path.join(home6, ".stage-e", "env"), encoding="utf-8") as fh:
            env_text = fh.read()
        ok("credentials: a typed token is written, replacing the bad line and keeping every other",
           res[0] is False and env_text.count("NOTIFIER_SLACK_BOT_TOKEN=") == 1
           and ("NOTIFIER_SLACK_BOT_TOKEN=" + token) in env_text and "OTHER_NAME=kept" in env_text
           and ("STAGE_E_LINEAR_API_KEY=" + key) in env_text
           and os.stat(os.path.join(home6, ".stage-e", "env")).st_mode & 0o777 == 0o600, env_text)
        ok("credentials: the value travelled on stdin, never argv, and was never printed",
           token not in out and all(token not in " ".join(w["argv"]) for w in fake6.writes)
           and all(w["stdin"] == "<hidden>" for w in fake6.writes), out)
        probe6 = fake6._exec(["sudo", "-u", "_exnotify", "-H", "/bin/sh", "-c",
                              "cd / && " + _cred_script(CRED_PROBE_SH, good_conf())], None, 60)
        ok("credentials: the probe's raw output carries a verdict and never the value",
           token not in probe6.out + probe6.err and (parse_cred_probe(probe6.out) or {}).get("chat") == "ok",
           probe6.out + probe6.err)

        # Inside the role account's shell the value may only meet BUILTINS: an external command
        # (`/usr/bin/printf`, `echo` from PATH on some shells, `test`) would put it in that
        # process's argv, where any process on the machine can read it.
        def value_commands(script):
            words = []
            for segment in re.split(r";|&&|\|\||\||\(|\)|\{|\}|\bthen\b|\bdo\b|\belse\b", script):
                if '"$v"' in segment or "$v " in segment:
                    parts = [w for w in segment.split() if w not in ("if", "!")]
                    words.append(parts[0] if parts else "")
            return words

        used = value_commands(CRED_PROBE_SH) + value_commands(CRED_WRITE_SH)
        ok("credentials: the value meets only shell builtins (printf, case, [), never an external command",
           used and all(w in ("printf", "case", "[") for w in used), repr(used))
        ctx, _f = machine_ctx(root6, home=new_home(os.path.join(root6, "b"), with_token=False))
        try:
            quiet(lambda: step_credentials(ctx, True))
            ok("credentials: no terminal blocks on CK-N2", False)
        except Blocked as exc:
            ok("credentials: no terminal blocks on CK-N2", exc.card_id == "CK-N2")
        ctx, f7 = machine_ctx(root6, home=new_home(os.path.join(root6, "c"), with_token=False,
                                                    with_key=False), tty=True,
                              reader=lambda _p: token)
        try:
            quiet(lambda: step_credentials(ctx, True))
            ok("credentials: a missing tracker key fails, naming Stage E, and asks nothing", False)
        except SetupError as exc:
            ok("credentials: a missing tracker key fails, naming Stage E, and asks nothing",
               "pipeline_stage_e_setup.py run" in str(exc) and not f7.writes, str(exc))

        # KIT-297: with WRITER=yes, the writer's token is checked by NAME in the same file. The
        # bridge installer writes it; this step never asks for it and never reads its value.
        wtoken = "sk-" + "ant-oat01-" + "SELFTESTWRITERNOTREAL0123456789"
        w_on = "WRITER=yes\nWRITER_BIN=/opt/homebrew/bin/claude\n"

        def _w_cred(name, with_line):
            rootw = os.path.join(tmp_root, "writer-" + name)
            asked = []
            home = new_home(rootw, extra_lines=(("CLAUDE_WRITER_OAUTH_TOKEN=" + wtoken,)
                                                if with_line else ()))
            ctx, fake = machine_ctx(rootw, conf=good_conf(w_on), home=home, tty=True,
                                    reader=lambda prompt: asked.append(prompt) or token)
            try:
                res, out = quiet(lambda: step_credentials(ctx, True))
                raised = None
            except SetupError as exc:
                res, out, raised = None, "", str(exc)
            return res, out, raised, fake, asked

        def _w_cred_present():
            res, out, raised, fake, asked = _w_cred("present", True)
            notes = res[2] if res else []
            return (raised is None and res[0] is True and not fake.writes and not asked
                    and any("CLAUDE_WRITER_OAUTH_TOKEN" in n and "by name" in n for n in notes)
                    and wtoken not in out + " ".join(notes)), (res, raised)
        dm_case("credentials: with WRITER=yes and the writer's token named in the env file, the "
                "step passes and says so, and never reads its value (KIT-297)", _w_cred_present)

        def _w_cred_absent():
            res, out, raised, fake, asked = _w_cred("absent", False)
            return (raised is not None and "CLAUDE_WRITER_OAUTH_TOKEN is not in" in raised
                    and "pipeline_bridge_setup.py writer-token" in raised
                    and not fake.writes and not asked), (raised, fake.writes, asked)
        dm_case("credentials: with WRITER=yes and the writer's token missing, the step fails, "
                "names the bridge installer's writer-token step, and asks for and writes "
                "nothing (KIT-297)", _w_cred_absent)

        def _w_probe():
            rootw = os.path.join(tmp_root, "writer-probe")
            home = new_home(rootw, extra_lines=("CLAUDE_WRITER_OAUTH_TOKEN=" + wtoken,))
            _ctx, fake = machine_ctx(rootw, conf=good_conf(w_on), home=home)
            on_script = _cred_script(CRED_PROBE_SH, good_conf(w_on))
            probe = fake._exec(["sudo", "-u", "_exnotify", "-H", "/bin/sh", "-c",
                                "cd / && " + on_script], None, 60)
            off_script = _cred_script(CRED_PROBE_SH, good_conf())
            return ((parse_cred_probe(probe.out) or {}).get("writer") == "set"
                    and wtoken not in probe.out + probe.err
                    and "CLAUDE_WRITER_OAUTH_TOKEN" not in off_script
                    and value_commands(on_script)
                    and all(w in ("printf", "case", "[") for w in value_commands(on_script))), (
                        probe.out, value_commands(on_script))
        dm_case("credentials: the probe names the writer's token only with WRITER=yes, judges it "
                "by name, and its value meets no command (KIT-297)", _w_probe)

        # ── 7. the agent environment ────────────────────────────────────────────────────
        agent_env = {"CLAUDECODE": "", "STAGE_E_LINEAR_API_KEY": key}
        code, out = quiet(lambda: with_env({"CLAUDECODE": ""}, lambda: main(
            ["run", "--conf", os.path.join(root, "absent.conf"),
             "--state", os.path.join(root, "agent-ledger")])))
        ok("agent: `run` is refused with exit 3 before the conf is read, with no override",
           code == EX_REFUSED and "REFUSED" in out and "could not read" not in out
           and not os.path.exists(os.path.join(root, "agent-ledger")), out)
        code, out = quiet(lambda: with_env({"AI_AGENT": ""}, lambda: main(
            ["attest", A_PRIVATE, "--initials", "pq", "--note", "x", "--state", ledger])))
        ok("agent: `attest` is refused with exit 3", code == EX_REFUSED and "REFUSED" in out, out)
        try:
            quiet(lambda: cmd_attest(State(ledger), A_PRIVATE, "pq", "x", conf=good_conf(),
                                     env={"AI_AGENT": ""}))
            ok("agent: `attest` is refused inside the command too", False)
        except Refusal:
            ok("agent: `attest` is refused inside the command too", True)
        root7 = os.path.join(tmp_root, "agent")
        os.makedirs(root7)
        tracker7 = FakeTracker()
        ctx, fake7 = machine_ctx(root7, env=agent_env, tracker=tracker7, dry_run=True)
        code, out = quiet(lambda: cmd_run(ctx, dry_run=True))
        got = rows_of(run_steps_rows(ctx))
        ok("agent: `run --dry-run` runs, and every sudo-needing row is NOT MEASURED (UNKNOWN), exit 4",
           code == EX_UNKNOWN and all(got.get(s) == UNKNOWN for s in
                                      ("preflight", "credentials", "labels", "enable"))
           and "NOT MEASURED" in out, "%s\n%s" % (got, out[-1500:]))
        ok("agent: no sudo is attempted, no tracker transport is built, nothing is recorded",
           not fake7.sudo_argv and not tracker7.built_with
           and not os.path.exists(os.path.join(root7, "ledger", "state.json")),
           "%s %s" % (fake7.sudo_argv, tracker7.built_with))
        code, out = quiet(lambda: with_env({"CLAUDECODE": ""}, lambda: main(["card", "CK-N1"])))
        ok("agent: `card` still prints", code == EX_OK and "CK-N1" in out, out[-400:])
        code, out = quiet(lambda: with_env({"AI_AGENT": ""}, lambda: main(
            ["status", "--state", ledger])))
        ok("agent: `status` still replays", code in (EX_OK, EX_BLOCKED) and "slack-app" in out,
           out[-400:])

        # ── 8. a dry run in a person's shell: no write, every row has its reason, recorded ──
        root8 = os.path.join(tmp_root, "person-dry")
        os.makedirs(root8)
        ctx, fake8 = machine_ctx(root8, dry_run=True)
        code, out = quiet(lambda: cmd_run(ctx, dry_run=True))
        rows8 = run_steps_rows(ctx)
        ok("dry run: exits non-zero only with a reason on every row, and writes nothing",
           code != EX_OK and not fake8.writes and all(d for _s, o, d in rows8 if o != ALREADY_DONE)
           and "DRY RUN: nothing was changed" in out, out[-1500:])
        ok("dry run: a person's dry run is recorded for `status`",
           os.path.exists(os.path.join(root8, "ledger", "state.json")))

        # ── 9. the exit code of each outcome ────────────────────────────────────────────
        def one(fn):
            return (("only", "one step", fn),)

        def raises(exc):
            def fn(_ctx, _apply):
                raise exc
            return fn

        cases = [(lambda c, a: (False, "did it", []), True, EX_OK, DONE),
                 (lambda c, a: (True, "already", []), True, EX_OK, ALREADY_DONE),
                 (lambda c, a: (False, "would", []), False, EX_BLOCKED, WOULD_CHANGE),
                 (raises(Blocked("CK-N3")), True, EX_BLOCKED, BLOCKED),
                 (raises(SetupError("broke")), True, EX_FAILED, FAILED),
                 (raises(Unknown("could not look")), True, EX_UNKNOWN, UNKNOWN)]
        for fn, apply_it, want, outcome in cases:
            ctx, _f = machine_ctx(os.path.join(tmp_root, "exit-%s" % outcome))
            (code, rows), _o = quiet(lambda: run_steps(ctx, apply_it, steps=one(fn)))
            ok("exit: %s is %d" % (outcome, want), code == want and rows[0][1] == outcome,
               "%s %s" % (code, rows))
        code, out = quiet(lambda: main(["run", "--conf", os.path.join(root, "absent.conf"),
                                        "--state", os.path.join(root, "x")]))
        ok("exit: an unreadable conf is 2", code == EX_USAGE, out)
        conf_file = os.path.join(root, "good.conf")
        with open(conf_file, "w", encoding="utf-8") as fh:
            fh.write(good_text)
        # No password live in this terminal either: a CI runner's passwordless sudo would
        # otherwise answer the real `sudo -n -v` probe and skip the refused prompt.
        saved_validate = globals()["_sudo_validate"]
        saved_refresh = globals()["_sudo_refresh"]
        globals()["_sudo_validate"] = lambda: 1
        globals()["_sudo_refresh"] = lambda: 1
        try:
            code, out = quiet(lambda: main(["verify", "--conf", conf_file, "--state",
                                            os.path.join(root, "nopriv")]))
        finally:
            globals()["_sudo_validate"] = saved_validate
            globals()["_sudo_refresh"] = saved_refresh
        ok("exit: declined administrator access is 5, with nothing attempted",
           code == EX_NOPRIV and "NO ADMINISTRATOR ACCESS" in out and "-- steps --" not in out, out[-500:])

        # ── 10. sign-offs: placeholders refused; bound to what they signed ───────────────
        st10 = State(os.path.join(tmp_root, "attest"))
        for initials, note in ((INITIALS_PLACEHOLDER, "n"), ("xx", "n"), ("pq", ""), ("p1", "n")):
            try:
                quiet(lambda: cmd_attest(st10, A_PRIVATE, initials, note, conf=good_conf(), env={}))
                ok("attest: %r / %r refused" % (initials, note), False)
            except SetupError:
                ok("attest: %r / %r refused" % (initials, note), True)
        ok("attest: nothing a card prints as initials is signable",
           all(INITIALS_PLACEHOLDER in "".join(c["do"]) for c in CARDS.values() if c["attest"])
           and INITIALS_PLACEHOLDER.lower() in se.INITIALS_PLACEHOLDERS)
        try:
            quiet(lambda: cmd_attest(st10, A_FIRST_PING, "pq", "n", env={}))
            ok("attest: A-FIRST-PING refuses before any config is recorded", False)
        except SetupError:
            ok("attest: A-FIRST-PING refuses before any config is recorded", True)
        ctx, _f = machine_ctx(os.path.join(tmp_root, "rebind"), state=State(ledger),
                              conf=good_conf().copy())
        ctx.conf["CHAT_CHANNEL_ID"] = "C0SOMEOTHER9"
        try:
            step_slack_app(ctx, True)
            ok("attest: a channel change brings CK-N1 back", False)
        except Blocked as exc:
            ok("attest: a channel change brings CK-N1 back", exc.card_id == "CK-N1" and "C0SOMEOTHER9" in exc.extra)

        # KIT-296: in DM mode there is no channel, so the slack-app step asks for no sign-off,
        # and A-PRIVATE-CHANNEL is refused rather than signed for a channel that is not there.
        def _dm_slack_app():
            dm_c, dm_errors = dm_conf("DM_USER_IDS=U0SYNTH0001\n")
            ctx_dm, _f = machine_ctx(os.path.join(tmp_root, "dm-slack-app"), conf=dm_c)
            done, detail, notes = step_slack_app(ctx_dm, True)
            ctx_o, _f = machine_ctx(os.path.join(tmp_root, "dm-slack-app-other"),
                                    conf=dict(dm_c, CHAT_TOKEN_ENV="MY_BRIDGE_TOKEN"))
            _d, _detail, other_notes = step_slack_app(ctx_o, True)
            return (dm_errors == [] and done is True and "CK-B1" in detail and len(notes) == 1
                    and "im:write" in notes[0]
                    and any("MY_BRIDGE_TOKEN" in n and BRIDGE_CHAT_TOKEN_ENV in n
                            for n in other_notes)), (dm_errors, detail, notes, other_notes)
        dm_case("slack-app: in DM mode the step passes with a note, asks for no private-channel "
                "sign-off, and warns when the token is not the bridge's (KIT-296)", _dm_slack_app)

        def _dm_attest_refused():
            dm_c, _errors = dm_conf("DM_USER_IDS=U0SYNTH0001\n")
            st_dm = State(os.path.join(tmp_root, "dm-attest"))
            try:
                quiet(lambda: cmd_attest(st_dm, A_PRIVATE, "pq", "a note", conf=dm_c, env={}))
                return False, "it was signed"
            except SetupError as exc:
                return ("no channel to sign" in str(exc)
                        and not (st_dm.data.get("attestations") or {})), str(exc)
        dm_case("attest: A-PRIVATE-CHANNEL is refused in DM mode, and nothing is recorded "
                "(KIT-296)", _dm_attest_refused)

        # ── 11. the composition: accepted by the notifier's loader; a broken one never written ─
        ids = {"agent:blocked": "id-blocked-0001", "agent:needs-human": "id-needs-0002"}
        doc = compose_config(good_conf(), ids, ["actor-0001"])
        try:
            validate_composed(doc, None)
            ok("config: the composition is accepted by the notifier's own loader", True)
        except SetupError as exc:
            ok("config: the composition is accepted by the notifier's own loader", False, str(exc))
        ok("config: it carries the conf's token NAME, never SLACK_BOT_TOKEN",
           doc["chat_token_env"] == "NOTIFIER_SLACK_BOT_TOKEN" and doc["state_dir"] == "~/.stage-e/state")
        root11 = os.path.join(tmp_root, "broken")
        os.makedirs(root11)
        ctx, fake11 = machine_ctx(root11)
        ctx.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                   "monitor_actor_ids": ["viewer-uuid-0001"],
                   "bounce_actor_ids": ["viewer-uuid-0001"],
                   "finding_actor_ids": ["viewer-uuid-0001"]}
        saved_compose = globals()["compose_config"]

        def dropping(conf, label_ids, actor_ids, *rest):
            broken_doc = saved_compose(conf, label_ids, actor_ids, *rest)
            broken_doc["label_ids"].pop("agent:needs-human")
            return broken_doc

        globals()["compose_config"] = dropping
        try:
            (code, rows), out = quiet(lambda: run_steps(ctx, True, steps=(("config", "", step_config),)))
        finally:
            globals()["compose_config"] = saved_compose
        ok("config: a composition missing a label id is refused BEFORE any write",
           rows[0][1] == FAILED and "REFUSES" in out and not fake11.writes
           and not os.path.exists(os.path.join(fake11.home, ".stage-e", "notifier.json")), out[-600:])

        # ── 11b. a clone older than this checkout: a key it does not know is never written ─
        # This checkout's loader accepts `monitor_actor_ids`; the loaded job runs the CLONE'S
        # notifier, which would refuse it on every pass (exit 2, no ping). Asked first.
        def old_clone_case(extra):
            r11 = tempfile.mkdtemp(prefix="old-clone.", dir=tmp_root)
            values, _e = parse_conf(good_text + extra)
            c11 = validate_conf(values, person)[0]
            c11["__source__"] = "notifier.conf"
            ctx_o, f_o = machine_ctx(r11, conf=c11)
            clone_notifier = os.path.join(f_o.home, ".stage-e", "kit", "scripts", NOTIFIER_SCRIPT)
            with open(clone_notifier, encoding="utf-8") as fh:
                older = fh.read().replace('"monitor_actor_ids"', '"(not known here)"')
            with open(clone_notifier, "w", encoding="utf-8") as fh:
                fh.write(older)
            ctx_o.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                         "monitor_actor_ids": [] if "off" in extra else ["viewer-uuid-0001"],
                         "bounce_actor_ids": ["viewer-uuid-0001"],
                         "finding_actor_ids": ["viewer-uuid-0001"]}
            (_c, rows_o), out_o = quiet(lambda: run_steps(ctx_o, True,
                                                          steps=(("config", "", step_config),)))
            return rows_o, out_o, f_o

        rows_o, out_o, f_o = old_clone_case("")
        refused_old = (rows_o[0][1] == FAILED and "monitor_actor_ids" in out_o
                       and "`code` step" in out_o and not f_o.writes
                       and not os.path.exists(os.path.join(f_o.home, ".stage-e", "notifier.json")))
        rows_off, out_off, f_off = old_clone_case("MONITOR_ACTOR_IDS=off\n")
        ok("config: a clone whose notifier does not know monitor_actor_ids — FAILED before any "
           "write, naming the key and the step that moves the clone; and the same clone takes a "
           "config that does not compose that key (MONITOR_ACTOR_IDS=off), so the check is by "
           "the composition, not by a list",
           refused_old and rows_off[0][1] == DONE
           and os.path.exists(os.path.join(f_off.home, ".stage-e", "notifier.json")),
           "%s\n%s\n--\n%s\n%s" % (rows_o, out_o[-500:], rows_off, out_off[-300:]))

        # KIT-296: the same rule for dm_user_ids, which only a DM-mode conf composes.
        def _dm_old_clone():
            got = []
            for text in (_dm_text + "DM_USER_IDS=U0SYNTH0001\n", good_text):
                r_d = tempfile.mkdtemp(prefix="old-clone-dm.", dir=tmp_root)
                c_d = validate_conf(parse_conf(text)[0], person)[0]
                c_d["__source__"] = "notifier.conf"
                ctx_d, f_d = machine_ctx(r_d, conf=c_d)
                clone_notifier = os.path.join(f_d.home, ".stage-e", "kit", "scripts",
                                              NOTIFIER_SCRIPT)
                with open(clone_notifier, encoding="utf-8") as fh:
                    older = fh.read().replace('"dm_user_ids"', '"(not known here)"')
                with open(clone_notifier, "w", encoding="utf-8") as fh:
                    fh.write(older)
                ctx_d.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                             "monitor_actor_ids": ["viewer-uuid-0001"],
                             "bounce_actor_ids": ["viewer-uuid-0001"],
                             "finding_actor_ids": ["viewer-uuid-0001"]}
                (_c, rows_d), out_d = quiet(lambda: run_steps(ctx_d, True,
                                                              steps=(("config", "", step_config),)))
                got.append((rows_d[0][1], "dm_user_ids" in out_d,
                            os.path.exists(os.path.join(f_d.home, ".stage-e", "notifier.json"))))
            return got == [(FAILED, True, False), (DONE, False, True)], got
        dm_case("config: a clone whose notifier does not know dm_user_ids fails a DM-mode config "
                "before any write, and takes a channel-mode one (KIT-296)", _dm_old_clone)

        # ── 12. the plist ───────────────────────────────────────────────────────────────
        conf12 = good_conf()
        pdoc = plistlib.loads(render_plist(conf12, "/private/var/_exnotify").encode("utf-8"))
        cmd = pdoc["ProgramArguments"][2]
        ok("plist: runs /bin/sh -c as the role account, every interval, logging beside the config",
           pdoc["ProgramArguments"][:2] == ["/bin/sh", "-c"] and pdoc["UserName"] == "_exnotify"
           and pdoc["StartInterval"] == 300 and pdoc["RunAtLoad"] is True
           and pdoc["EnvironmentVariables"]["HOME"] == "/private/var/_exnotify"
           and pdoc["StandardOutPath"] == "/private/var/_exnotify/.stage-e/notifier.log", repr(pdoc))
        def node_paths(value):          # this installer's own route from a conf to its job's PATH
            values, errors = parse_conf(good_text + ("" if value is None else "NODE_BIN_DIR=%s\n" % value))
            conf_n, more = validate_conf(values, person)
            path = plistlib.loads(render_plist(conf_n, "/private/var/_exnotify").encode("utf-8"))["EnvironmentVariables"]["PATH"]
            return errors + more, [path]
        for name, got, want in se.node_dir_cases(node_paths):
            ok("plist: " + name, got == want, "got %r, want %r" % (got, want))
        ok("plist: sources the env file exactly as the Stage E daemons do",
           cmd.startswith(se.DAEMON_EXEC) and exec_prefix(conf12) == se.DAEMON_EXEC, cmd)
        ok("plist: names the notifier in the clone, with its config, and no --dry-run",
           cmd.endswith('"$HOME/.stage-e/kit/scripts/pipeline_notify_local.py" run --config '
                        '"$HOME/.stage-e/notifier.json"'), cmd)
        custom = good_conf("ENV_FILE=/var/example role/env\n")
        ok("plist: an absolute ENV_FILE is sourced, quoted",
           job_command(custom).startswith('set -a; . "/var/example role/env"; set +a;'), job_command(custom))
        # A config directly in the role home leaves `~` as its directory. Resolved in the wrong
        # order that reaches the plist as a literal `~/notifier.log`, which launchd never opens.
        flat = good_conf("NOTIFIER_CONFIG=~/notifier.json\n")
        flat_doc = plistlib.loads(render_plist(flat, "/private/var/_exnotify").encode("utf-8"))
        ok("plist: a config directly in the role home still logs to an ABSOLUTE path",
           flat_doc["StandardOutPath"] == "/private/var/_exnotify/notifier.log"
           and flat_doc["StandardErrorPath"] == flat_doc["StandardOutPath"],
           flat_doc["StandardOutPath"])

        # ── 12b. a plist at that path that is NOT the notifier's is never replaced ──────
        root12 = os.path.join(tmp_root, "foreign")
        os.makedirs(root12)
        ctx12, fake12 = machine_ctx(root12)
        ctx12.role_home = fake12.home
        other = se.PLIST.format(label="com.example.notifier", account="_exnotify",
                                home="/private/var/_exdispatch", path=se.DAEMON_PATH,
                                command=se.DAEMON_EXEC + '"/x/scripts/pipeline_review_poller.py" run',
                                interval=300, log="/private/var/_exdispatch/poller.log")
        fake12.plists[plist_path(ctx12.conf)] = other
        try:
            quiet(lambda: step_job(ctx12, True))
            ok("job: another daemon's plist at that label is never overwritten", False)
        except SetupError as exc:
            ok("job: another daemon's plist at that label is never overwritten",
               "is NOT the notifier's" in str(exc) and "pipeline_review_poller" in str(exc)
               and fake12.plists[plist_path(ctx12.conf)] == other and not fake12.writes, str(exc)[:300])
        ok("job: a plist that DOES run the notifier is its own to replace",
           foreign_plist(render_plist(good_conf(), "/private/var/_exnotify")) is None
           and foreign_plist(other) is not None and foreign_plist(None) is None)

        # ── 13. the dry run: 0 and 3 done; 1, 2 and 4 failed with the notifier's words ───
        for rc in (0, 3, 1, 2, 4):
            r13 = os.path.join(tmp_root, "dry-%d" % rc)
            os.makedirs(r13)
            h13 = new_home(r13)
            with open(os.path.join(h13, ".fake-exit"), "w") as fh:
                fh.write(str(rc))
            ctx, _f = machine_ctx(r13, home=h13)
            ctx.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                       "monitor_actor_ids": ["viewer-uuid-0001"],
                       "bounce_actor_ids": ["viewer-uuid-0001"],
                       "finding_actor_ids": ["viewer-uuid-0001"]}
            steps13 =tuple((s, t, f) for s, t, f in STEPS if s in ("preflight", "config", "job", "dry-run"))
            (code, rows), out = quiet(lambda: run_steps(ctx, True, keep_going=True, steps=steps13))
            got = rows_of(rows).get("dry-run")
            want = DONE if rc in (0, 3) else FAILED
            ok("dry run: notifier exit %d is %s" % (rc, want),
               got == want and (rc in (0, 3) or "fake pass summary, exit %d" % rc in out)
               and token not in out, "%s\n%s" % (rows, out[-800:]))

        # ── 13b. KIT-186: every WOULD SEND is surfaced with its ticket id, past the tail ──
        r13b = os.path.join(tmp_root, "dry-would")
        os.makedirs(r13b)
        h13b = new_home(r13b)
        with open(os.path.join(h13b, ".fake-would"), "w") as fh:
            fh.write("20")
        ctx, _f = machine_ctx(r13b, home=h13b)
        ctx.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                   "monitor_actor_ids": ["viewer-uuid-0001"],
                   "bounce_actor_ids": ["viewer-uuid-0001"],
                   "finding_actor_ids": ["viewer-uuid-0001"]}
        steps13b = tuple((s, t, f) for s, t, f in STEPS
                         if s in ("preflight", "config", "job", "dry-run"))
        (_c13b, _rows13b), out13b = quiet(lambda: run_steps(ctx, True, keep_going=True,
                                                            steps=steps13b))
        ok("dry run: twenty events would be paged, and all twenty ids are printed, though the "
           "tail shows only the last lines (KIT-186)",
           "the first real pass would page 20 event(s)" in out13b
           and "KIT-100" in out13b.split("event(s):", 1)[-1].split("\n", 1)[0]
           and "KIT-119" in out13b.split("event(s):", 1)[-1].split("\n", 1)[0], out13b[-900:])

        # ── 14. labels: exact name, workspace scope, never created; key from YOUR shell ──
        def labels_case(tracker, env=None):
            ctx, _f = machine_ctx(os.path.join(tmp_root, "labels-%d" % len(checks)), tracker=tracker,
                                  env=env)
            try:
                return step_labels(ctx, True), ctx
            except Exception as exc:                              # noqa: BLE001
                return exc, ctx

        res, ctx14 = labels_case(FakeTracker())
        ok("labels: both resolved, and `self` is the key's own user",
           isinstance(res, tuple) and ctx14.ids["executor_actor_ids"] == ["viewer-uuid-0001"]
           and set(ctx14.ids["label_ids"]) == set(LABEL_KEYS), repr(res))
        res, _c = labels_case(FakeTracker(labels=[{"id": "x1", "name": "agent:blocked", "team": None}]))
        ok("labels: a missing label fails and names the setup that creates it, creating nothing",
           isinstance(res, SetupError) and "agent:needs-human does not exist" in str(res)
           and "/setup-board" in str(res), repr(res))
        res, _c = labels_case(FakeTracker(labels=[
            {"id": "x1", "name": "agent:blocked", "team": "KIT"},
            {"id": "x2", "name": "agent:needs-human", "team": None}]))
        ok("labels: a team-scoped label is refused", isinstance(res, SetupError)
           and "only as a TEAM label" in str(res), repr(res))
        res, _c = labels_case(FakeTracker(reject=True))
        ok("labels: a refused key is FAILED, and the key is not in the message",
           isinstance(res, SetupError) and key not in str(_c.scrub(str(res))), repr(res))
        res, _c = labels_case(FakeTracker(unreachable=True))
        ok("labels: an unreachable tracker is UNKNOWN", isinstance(res, Unknown))
        res, _c = labels_case(FakeTracker(), env={})
        ok("labels: no key in your shell is UNKNOWN, naming the export",
           isinstance(res, Unknown) and "read -rs STAGE_E_LINEAR_API_KEY" in res.remedy)

        # ── 14b. MONITOR_ACTOR_IDS: resolved like EXECUTOR_ACTOR_IDS, composed, or OFF ──
        def monitor_ids_case(extra, text=None):
            r14 = os.path.join(tmp_root, "monitor-ids-%d" % len(checks))
            os.makedirs(r14)
            values, _e = parse_conf((text or good_text) + extra)
            conf14 = validate_conf(values, person)[0]
            conf14["__source__"] = "notifier.conf"
            ctx, f14 = machine_ctx(r14, conf=conf14)
            (_code, _rows), out = quiet(lambda: run_steps(
                ctx, True, keep_going=True,
                steps=(("labels", "", step_labels), ("config", "", step_config))))
            try:
                with open(os.path.join(f14.home, ".stage-e", "notifier.json"),
                          encoding="utf-8") as fh:
                    return json.load(fh), out, ctx
            except (OSError, ValueError):
                return {}, out, ctx

        written, out14, ctx14b = monitor_ids_case("MONITOR_ACTOR_IDS=monitor-actor-0009,self\n")
        ok("labels: MONITOR_ACTOR_IDS names ids and `self`; both land in the composed config",
           written.get("monitor_actor_ids") == ["monitor-actor-0009", "viewer-uuid-0001"],
           "%s\n%s" % (written, out14[-600:]))
        # `self` is looked up for the monitor even when the executor names its id outright.
        written, out14, ctx14b = monitor_ids_case(
            "", text=good_text.replace("EXECUTOR_ACTOR_IDS=self", "EXECUTOR_ACTOR_IDS=actor-0000-explicit"))
        ok("labels: MONITOR_ACTOR_IDS=self is looked up when only the monitor asks for `self`",
           written.get("monitor_actor_ids") == ["viewer-uuid-0001"]
           and written.get("executor_actor_ids") == ["actor-0000-explicit"],
           "%s\n%s" % (written, out14[-600:]))
        written, out14, ctx14b = monitor_ids_case("MONITOR_ACTOR_IDS=off\n")
        ok("labels: MONITOR_ACTOR_IDS=off composes NO monitor_actor_ids, and says so by name",
           written and "monitor_actor_ids" not in written
           and ctx14b.ids.get("monitor_actor_ids") == [] and "MONITOR_ACTOR_IDS=off" in out14,
           "%s\n%s" % (written, out14[-600:]))

        # ── 14c. BOUNCE_ACTOR_IDS (KIT-225): the same three shapes as the monitor's ──
        written, out14, ctx14c = monitor_ids_case("BOUNCE_ACTOR_IDS=bounce-actor-0009,self\n")
        ok("labels: BOUNCE_ACTOR_IDS names ids and `self`; both land in the composed config",
           written.get("bounce_actor_ids") == ["bounce-actor-0009", "viewer-uuid-0001"],
           "%s\n%s" % (written, out14[-600:]))
        written, out14, ctx14c = monitor_ids_case("BOUNCE_ACTOR_IDS=off\n")
        ok("labels: BOUNCE_ACTOR_IDS=off composes NO bounce_actor_ids, and says so by name",
           written and "bounce_actor_ids" not in written
           and ctx14c.ids.get("bounce_actor_ids") == [] and "BOUNCE_ACTOR_IDS=off" in out14,
           "%s\n%s" % (written, out14[-600:]))
        # `self` is looked up for the bounce driver alone: the executor names its id outright and
        # the monitor is off, so BOUNCE_ACTOR_IDS is the only entry that asks for the user.
        written, out14, ctx14c = monitor_ids_case(
            "MONITOR_ACTOR_IDS=off\n",
            text=good_text.replace("EXECUTOR_ACTOR_IDS=self", "EXECUTOR_ACTOR_IDS=actor-0000-explicit"))
        ok("labels: BOUNCE_ACTOR_IDS=self is looked up when only the bounce driver asks for `self`",
           written.get("bounce_actor_ids") == ["viewer-uuid-0001"]
           and written.get("executor_actor_ids") == ["actor-0000-explicit"]
           and "monitor_actor_ids" not in written, "%s\n%s" % (written, out14[-600:]))
        written, out14, ctx14c = monitor_ids_case("")
        ok("labels: BOUNCE_ACTOR_IDS defaults to `self`, the Stage E key's user",
           written.get("bounce_actor_ids") == ["viewer-uuid-0001"],
           "%s\n%s" % (written, out14[-600:]))
        r14c = tempfile.mkdtemp(prefix="bounce-off-ledger.", dir=tmp_root)
        ctx14c, f14c = machine_ctx(r14c, conf=good_conf("BOUNCE_ACTOR_IDS=off\n"))
        ctx14c.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                      "monitor_actor_ids": ["viewer-uuid-0001"],
                      "bounce_actor_ids": ["viewer-uuid-0001"],
                      "finding_actor_ids": ["viewer-uuid-0001"]}
        (_c14c, rows14c), _o14c = quiet(lambda: run_steps(ctx14c, True,
                                                          steps=(("config", "", step_config),)))
        try:
            with open(os.path.join(f14c.home, ".stage-e", "notifier.json"), encoding="utf-8") as fh:
                written14c = json.load(fh)
        except (OSError, ValueError):
            written14c = None
        ok("config: BOUNCE_ACTOR_IDS=off composes no bounce ids, even over a ledger that holds "
           "some", rows14c[0][1] == DONE and written14c is not None
           and "bounce_actor_ids" not in written14c, (rows14c, written14c))
        for extra_b, ids_b, want_b in (
                ("BOUNCE_ACTOR_IDS=off\n", {}, ""),
                ("", {}, "BOUNCE_ACTOR_IDS"),
                ("", {"bounce_actor_ids": ["viewer-uuid-0001"]}, ""),
                ("BOUNCE_ACTOR_IDS=bounce-actor-0009\n",
                 {"bounce_actor_ids": ["viewer-uuid-0001"]}, "bounce-actor-0009")):
            got_b = bounce_ids_unresolved(good_conf(extra_b), ids_b)
            ok("config: %s against a ledger holding %s — %s"
               % (extra_b.strip() or "BOUNCE_ACTOR_IDS=self", ids_b.get("bounce_actor_ids"),
                  "waits on the labels step" if want_b else "composable"),
               (want_b in got_b and got_b) if want_b else got_b == "", got_b)

        # ── 14d. FINDING_ACTOR_IDS (KIT-243): the same three shapes again ──────────
        written, out14, ctx14d = monitor_ids_case("FINDING_ACTOR_IDS=finding-actor-0009,self\n")
        ok("labels: FINDING_ACTOR_IDS names ids and `self`; both land in the composed config",
           written.get("finding_actor_ids") == ["finding-actor-0009", "viewer-uuid-0001"],
           "%s\n%s" % (written, out14[-600:]))
        # `self` is looked up when the finding job's ids are the only ones asking for it.
        written, out14, ctx14d = monitor_ids_case(
            "MONITOR_ACTOR_IDS=off\nBOUNCE_ACTOR_IDS=off\n",
            text=good_text.replace("EXECUTOR_ACTOR_IDS=self", "EXECUTOR_ACTOR_IDS=actor-0000-explicit"))
        ok("labels: FINDING_ACTOR_IDS=self is looked up when only the finding job asks for `self`",
           written.get("finding_actor_ids") == ["viewer-uuid-0001"]
           and written.get("executor_actor_ids") == ["actor-0000-explicit"],
           "%s\n%s" % (written, out14[-600:]))
        written, out14, ctx14d = monitor_ids_case("FINDING_ACTOR_IDS=off\n")
        ok("labels: FINDING_ACTOR_IDS=off composes NO finding_actor_ids, and says so by name",
           written and "finding_actor_ids" not in written
           and ctx14d.ids.get("finding_actor_ids") == [] and "FINDING_ACTOR_IDS=off" in out14,
           "%s\n%s" % (written, out14[-600:]))
        written, out14, ctx14d = monitor_ids_case("")
        ok("labels: FINDING_ACTOR_IDS defaults to `self`, the Stage E key's user",
           written.get("finding_actor_ids") == ["viewer-uuid-0001"],
           "%s\n%s" % (written, out14[-600:]))
        r14d = tempfile.mkdtemp(prefix="finding-off-ledger.", dir=tmp_root)
        ctx14d, f14d = machine_ctx(r14d, conf=good_conf("FINDING_ACTOR_IDS=off\n"))
        ctx14d.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                      "monitor_actor_ids": ["viewer-uuid-0001"],
                      "bounce_actor_ids": ["viewer-uuid-0001"],
                      "finding_actor_ids": ["viewer-uuid-0001"]}
        (_c14d, rows14d), _o14d = quiet(lambda: run_steps(ctx14d, True,
                                                          steps=(("config", "", step_config),)))
        try:
            with open(os.path.join(f14d.home, ".stage-e", "notifier.json"), encoding="utf-8") as fh:
                written14d = json.load(fh)
        except (OSError, ValueError):
            written14d = None
        ok("config: FINDING_ACTOR_IDS=off composes no finding ids, even over a ledger that "
           "holds some", rows14d[0][1] == DONE and written14d is not None
           and "finding_actor_ids" not in written14d, (rows14d, written14d))
        r14e = tempfile.mkdtemp(prefix="finding-unresolved-ledger.", dir=tmp_root)
        ctx14e, f14e = machine_ctx(r14e, conf=good_conf(""))
        ctx14e.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                      "monitor_actor_ids": ["viewer-uuid-0001"],
                      "bounce_actor_ids": ["viewer-uuid-0001"]}
        (_c14e, rows14e), out14e = quiet(lambda: run_steps(
            ctx14e, True, steps=(("config", "", step_config),)))
        ok("config: a ledger from before KIT-243 holds no finding ids, so the config WAITS on "
           "the labels step and writes nothing (it never drops the page quietly)",
           rows14e[0][1] == UNKNOWN and "FINDING_ACTOR_IDS" in rows14e[0][2]
           and not os.path.exists(os.path.join(f14e.home, ".stage-e", "notifier.json")),
           (rows14e, out14e[-400:]))
        for extra_f, ids_f, want_f in (
                ("FINDING_ACTOR_IDS=off\n", {}, ""),
                ("", {}, "FINDING_ACTOR_IDS"),
                ("", {"finding_actor_ids": ["viewer-uuid-0001"]}, ""),
                ("FINDING_ACTOR_IDS=finding-actor-0009\n",
                 {"finding_actor_ids": ["viewer-uuid-0001"]}, "finding-actor-0009")):
            got_f = finding_ids_unresolved(good_conf(extra_f), ids_f)
            ok("config: %s against a ledger holding %s — %s"
               % (extra_f.strip() or "FINDING_ACTOR_IDS=self", ids_f.get("finding_actor_ids"),
                  "waits on the labels step" if want_f else "composable"),
               (want_f in got_f and got_f) if want_f else got_f == "", got_f)

        # ── 14b'. the ledger's monitor ids are composed only when they answer this conf ──
        # A ledger from before KIT-156 holds none; `verify` keeps the ledger's ids unchecked.
        # Composing those would reproduce the old file and call it current (see 3b). `off`
        # needs no lookup; a named id the ledger does not hold is a conf that moved since.
        for extra_x, ids_x, want_x in (
                ("MONITOR_ACTOR_IDS=off\n", {}, ""),
                ("", {}, "MONITOR_ACTOR_IDS"),
                ("", {"monitor_actor_ids": []}, "MONITOR_ACTOR_IDS"),
                ("", {"monitor_actor_ids": ["viewer-uuid-0001"]}, ""),
                ("MONITOR_ACTOR_IDS=monitor-actor-0009\n",
                 {"monitor_actor_ids": ["viewer-uuid-0001"]}, "monitor-actor-0009"),
                ("MONITOR_ACTOR_IDS=monitor-actor-0009,self\n",
                 {"monitor_actor_ids": ["monitor-actor-0009", "viewer-uuid-0001"]}, "")):
            got_x = monitor_ids_unresolved(good_conf(extra_x), ids_x)
            ok("config: %s against a ledger holding %s — %s"
               % (extra_x.strip() or "MONITOR_ACTOR_IDS=self", ids_x.get("monitor_actor_ids"),
                  "waits on the labels step" if want_x else "composable"),
               (want_x in got_x and got_x) if want_x else got_x == "", got_x)
        # `off` composes NO monitor ids whatever the ledger holds: a ledger from a pass when it
        # was on must not keep the page on under a conf that says off.
        r14o = tempfile.mkdtemp(prefix="monitor-off-ledger.", dir=tmp_root)
        c14o = good_conf("MONITOR_ACTOR_IDS=off\n")
        ctx14o, f14o = machine_ctx(r14o, conf=c14o)
        ctx14o.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                      "monitor_actor_ids": ["viewer-uuid-0001"],
                      "bounce_actor_ids": ["viewer-uuid-0001"],
                      "finding_actor_ids": ["viewer-uuid-0001"]}
        (_c14o, rows14o), out14o = quiet(lambda: run_steps(ctx14o, True,
                                                           steps=(("config", "", step_config),)))
        try:
            with open(os.path.join(f14o.home, ".stage-e", "notifier.json"), encoding="utf-8") as fh:
                written14o = json.load(fh)
        except (OSError, ValueError):
            written14o = None
        ok("config: MONITOR_ACTOR_IDS=off composes no monitor ids, even over a ledger that "
           "holds some",
           rows14o[0][1] == DONE and written14o is not None
           and "monitor_actor_ids" not in written14o, "%s\n%s" % (rows14o, out14o[-400:]))

        # ── 14c. the handover measures BOTH ends of the daemon-health page ──────────────
        mon_doc = {"notify_ticket_id": "KIT-7", "linear_key_env": "STAGE_E_LINEAR_API_KEY",
                   "watch": ["review-poller", "bounce-driver", "finding-poller", "notifier"],
                   "intervals": {"notifier": 300 + 240}, "run_interval_seconds": 1800}
        # The bounce driver's config as the Stage E installer writes it: the keys this reads.
        bounce_cfg = {"linear_api_key_env": "STAGE_E_LINEAR_API_KEY", "team_keys": ["KIT"]}
        # …and the finding job's, as the Stage E installer writes it (KIT-243).
        finding_cfg = {"linear_key_env": "STAGE_E_LINEAR_API_KEY", "teams": ["KIT"]}
        handover_writes, handover_reads = [], []

        def handover_with(monitor_doc, extra="", ids_m=("viewer-uuid-0001",), env=None,
                          beat=30, beat_result="ok", beat_dry=False, marks=None,
                          notifier_end="current",
                          bounce_doc=bounce_cfg, ids_b=("viewer-uuid-0001",),
                          finding_doc=finding_cfg, ids_f=("viewer-uuid-0001",),
                          notifier_file=None, base=None):
            """The handover's daemon-health lines over one machine. `beat` is the age of the
            MONITOR's own heartbeat in seconds (None: it has written none; "garbage": not
            JSON). `notifier_end` is this end: "current" is a config row that composed and
            matched the file, with `ids_m` as its monitor ids and `ids_b` as its bounce-driver
            ids; "pre-kit156" is a pass that composed nothing, over the file an older installer
            wrote. `bounce_doc` is the bounce driver's config (None: absent). `notifier_file`
            is what the notifier's config file holds instead: a dict merged into the
            composition, or a string written as it is (KIT-281)."""
            r = os.path.join(tmp_root, "handover-%d" % len(checks))
            os.makedirs(r)
            values, parse_errors = parse_conf((good_text if base is None else base) + extra)
            c, conf_errors = validate_conf(values, person)
            # A DM-mode case passes base=_dm_text: a conf the installer would refuse proves
            # nothing about the lines it prints (final delta review of KIT-283).
            if base is not None and (parse_errors or conf_errors):
                raise AssertionError("handover_with over a refused conf: %r"
                                     % (parse_errors + conf_errors))
            c["__source__"] = "notifier.conf"
            ctx, f = machine_ctx(r, conf=c, env=env)
            ctx.ids = {"label_ids": ids, "executor_actor_ids": ["actor-0001"],
                       "monitor_actor_ids": list(ids_m), "bounce_actor_ids": list(ids_b),
                       "finding_actor_ids": list(ids_f)}
            if notifier_end == "current":
                body_h = validate_composed(compose_config(c, ids, ["actor-0001"], list(ids_m),
                                                          list(ids_b), list(ids_f)), f.home)
                ctx.composed = {"body": body_h, "sha256": _sha(body_h)}
                ctx.config_current = True
            else:
                body_h = validate_composed(compose_config(c, ids, ["actor-0001"]), f.home)
            if isinstance(notifier_file, dict):
                body_h = json.dumps(dict(json.loads(body_h), **notifier_file))
            elif notifier_file is not None and notifier_file is not False:
                body_h = notifier_file
            if notifier_file is not False:           # False: the job's file does not exist
                with open(os.path.join(f.home, ".stage-e", "notifier.json"), "w",
                          encoding="utf-8") as fh:
                    fh.write(body_h)
            if monitor_doc is not None:
                with open(os.path.join(f.home, ".stage-e", "monitor.json"), "w",
                          encoding="utf-8") as fh:
                    fh.write(monitor_doc if isinstance(monitor_doc, str)
                             else json.dumps(monitor_doc))
            if bounce_doc is not None:
                with open(os.path.join(f.home, ".stage-e", "config.json"), "w",
                          encoding="utf-8") as fh:
                    json.dump(bounce_doc, fh)
            if finding_doc is not None:
                os.makedirs(os.path.join(f.home, ".stage-e", "finding"), exist_ok=True)
                with open(os.path.join(f.home, ".stage-e", "finding", "poller.json"), "w",
                          encoding="utf-8") as fh:
                    json.dump(finding_doc, fh)
            if beat == "garbage":
                os.makedirs(os.path.join(f.home, ".stage-e", "state"), exist_ok=True)
                with open(os.path.join(f.home, ".stage-e", "state", "monitor-heartbeat.json"),
                          "w", encoding="utf-8") as fh:
                    fh.write("{not json")
            elif beat is not None:
                monitor_beat(f.home, ago=beat, result=beat_result, dry=beat_dry)
                if marks is not None:
                    with open(os.path.join(f.home, ".stage-e", "state", "monitor-state.json"),
                              "w", encoding="utf-8") as fh:
                        json.dump({"awake_marks": marks}, fh)
            on, off, unproven = handover_lines(ctx)
            handover_writes.extend(f.writes)
            handover_reads.extend(s for s in f.role_scripts
                                  if "monitor.json" in s or "config.json" in s
                                  or "poller.json" in s)
            return " || ".join(["ON: " + l for l in on] + ["OFF: " + l for l in off]
                               + ["NOT PROVEN: " + l for l in unproven])

        text = handover_with(mon_doc)
        ok("handover: both ends configured and agreeing — the daemon-health page is ON",
           "ON: the daemon-health page" in text and "KIT-7" in text
           and "OFF: the daemon-health page" not in text, text)
        ok("handover: …and the monitor is watching this notifier's heartbeat",
           "ON: the heartbeat monitor watches this notifier" in text
           and "OFF: the heartbeat monitor" not in text, text)
        ok("handover: a dead notifier cannot page about itself, said every time (KIT-45)",
           "NOT PROVEN: " in text and "KIT-45" in text, text)
        ok("handover: …and who can really write the mark is said, by key name",
           "NOT PROVEN: that only the heartbeat monitor writes" in text
           and "$STAGE_E_LINEAR_API_KEY" in text, text)
        ok("handover: no MENTION_CHAT_USER_IDS — OFF, saying no page @mentions anyone (KIT-281)",
           "OFF: mentions: MENTION_CHAT_USER_IDS is empty" in text
           and "ON: mentions" not in text, text)
        ok("handover: the review pages ON by default, reading Stage E's own records, with the "
           "directory's writer not proven (KIT-336)",
           "ON: the review pages: a review that couldn't run" in text
           and "NOT PROVEN: that the review poller writes its records in ~/.stage-e/state"
           in text and "OFF: the review pages" not in text, text)
        text = handover_with(mon_doc, extra="REVIEW_STATE_DIR=off\n")
        ok("handover: REVIEW_STATE_DIR=off — OFF, saying what goes unpaged (KIT-336)",
           "OFF: the review pages: REVIEW_STATE_DIR=off" in text
           and "ON: the review pages" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156",
                             notifier_file={"review_state_dir": "/somewhere/else"})
        ok("handover: a config file that reads other records than the conf asks for is not "
           "proven, never ON (KIT-336)",
           "NOT PROVEN: the review pages: the notifier's config" in text
           and "ON: the review pages" not in text, text)
        text = handover_with(mon_doc)
        ok("handover: the status pages ON by default, reading the status job's own file, with "
           "its writer not proven (KIT-350)",
           "ON: the status pages: a conflict the fix gave up on" in text
           and "NOT PROVEN: that the status job writes its file at "
               "~/.stage-e/status/pipeline-status.json" in text
           and "OFF: the status pages" not in text, text)
        text = handover_with(mon_doc, extra="STATUS_FILE=off\n")
        ok("handover: STATUS_FILE=off — OFF, saying what goes unpaged (KIT-350)",
           "OFF: the status pages: STATUS_FILE=off" in text
           and "ON: the status pages" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156",
                             notifier_file={"status_file": "/somewhere/else.json"})
        ok("handover: a config file that reads another status file than the conf asks for is "
           "not proven, never ON (KIT-350)",
           "NOT PROVEN: the status pages: the notifier's config" in text
           and "ON: the status pages" not in text, text)
        text = handover_with(mon_doc)
        ok("handover: the acceptance page ON by default, from the acceptance poller's own "
           "ledger, its writer not proven, and its screenshots OFF while PAGE_IMAGES=no "
           "(KIT-555)",
           "ON: the acceptance page: each plan's acceptance check pages its result" in text
           and "NOT PROVEN: that the acceptance poller writes its ledger at "
               "~/.stage-e/state/acceptance-ledger.json" in text
           and "OFF: the acceptance page's screenshots: PAGE_IMAGES=no" in text, text)
        text = handover_with(mon_doc, extra="ACCEPTANCE_LEDGER=off\n")
        ok("handover: ACCEPTANCE_LEDGER=off — OFF, saying what goes unpaged (KIT-555)",
           "OFF: the acceptance page: ACCEPTANCE_LEDGER=off" in text
           and "ON: the acceptance page" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156",
                             notifier_file={"acceptance_ledger": "/somewhere/else.json"})
        ok("handover: a config file that reads another ledger than the conf asks for is not "
           "proven, never ON (KIT-555)",
           "NOT PROVEN: the acceptance page: the notifier's config" in text
           and "ON: the acceptance page" not in text, text)
        text = handover_with(mon_doc, extra="REPLY_RELAY=yes\nOWNER_CHAT_USER_ID=U0SYNTH0001\n"
                                            "DISPATCHER_AGENT_USER_ID=agent-uuid-1\n")
        ok("handover: the reply relay on says so, naming whose replies it passes (KIT-177)",
           "ON: replies: the reply relay is ON" in text and "U0SYNTH0001" in text
           and "OFF: replies" not in text, text)
        text = handover_with(mon_doc, extra="MENTION_CHAT_USER_IDS=U0SYNTH0001\n")
        ok("handover: mentions named and composed — ON, naming who, with the shape-only check "
           "NOT PROVEN (KIT-281)",
           "ON: mentions: every page that needs a person opens by @mentioning U0SYNTH0001"
           in text and "NOT PROVEN: that each id MENTION_CHAT_USER_IDS names" in text
           and "OFF: mentions" not in text, text)
        ok("handover: mentions named with no CHAT_BOT_USER_IDS — that none is the chat bot is "
           "NOT PROVEN, naming the key to set (KIT-283)",
           "NOT PROVEN: that no id MENTION_CHAT_USER_IDS names is the tech lead's chat bot: "
           "CHAT_BOT_USER_IDS is empty" in text
           and "is a chat bot CHAT_BOT_USER_IDS names" not in text,
           text)
        text = handover_with(mon_doc, extra="MENTION_CHAT_USER_IDS=U0SYNTH0001\n"
                                            "CHAT_BOT_USER_IDS=U0SYNTHBOT1\n")
        ok("handover: mentions named beside CHAT_BOT_USER_IDS — ON, saying none is a chat bot "
           "(KIT-283)",
           "ON: mentions: none of them is a chat bot CHAT_BOT_USER_IDS names (U0SYNTHBOT1)"
           in text and "CHAT_BOT_USER_IDS is empty" not in text
           and "ON: mentions: every page that needs a person opens by @mentioning U0SYNTH0001"
           in text, text)
        # The DM list is said on its own, mentions or none (delta review of KIT-283).
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n"
                                            "CHAT_BOT_USER_IDS=U0SYNTHBOT1\n", base=_dm_text)
        ok("handover: DM_USER_IDS beside CHAT_BOT_USER_IDS, no mentions — ON for the DMs "
           "(KIT-283)",
           "ON: DMs: no DM_USER_IDS member is a chat bot CHAT_BOT_USER_IDS names (U0SYNTHBOT1)"
           in text and "NOT PROVEN: that no DM_USER_IDS member" not in text
           and "NOT PROVEN: DMs" not in text, text)
        # The job's own file is what DMs: one an earlier `run` wrote with the bot in it is
        # never ON, whatever the conf now says (final delta review of KIT-283).
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n"
                                            "CHAT_BOT_USER_IDS=U0SYNTHBOT1\n", base=_dm_text,
                             notifier_end="pre-kit156",
                             notifier_file={"dm_user_ids": ["U0SYNTH0003", "U0SYNTHBOT1"]})
        ok("handover: the job's file still DMs the chat bot — NOT PROVEN, naming it, never ON "
           "(KIT-283)",
           "NOT PROVEN: DMs: the notifier's config" in text
           and "including U0SYNTHBOT1, a chat bot CHAT_BOT_USER_IDS names" in text
           and "ON: DMs" not in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n"
                                            "CHAT_BOT_USER_IDS=U0SYNTHBOT1\n", base=_dm_text,
                             notifier_end="pre-kit156")
        ok("handover: DMs set, but the file was not composed this pass — NOT PROVEN, never ON "
           "(KIT-283)",
           "NOT PROVEN: DMs:" in text and "of U0SYNTH0003, so whether one of them" in text
           and "ON: DMs" not in text, text)
        text = handover_with(mon_doc, extra="CHAT_BOT_USER_IDS=U0SYNTHBOT1\n",
                             notifier_end="pre-kit156",
                             notifier_file={"dm_user_ids": ["U0SYNTHBOT1"]})
        ok("handover: DM_USER_IDS emptied, but the job's file still DMs the bot — NOT PROVEN "
           "(KIT-283)",
           "NOT PROVEN: DMs:" in text and "including U0SYNTHBOT1" in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156", notifier_file="{not json")
        ok("handover: a job file that is not JSON — the DMs are NOT PROVEN too (KIT-283)",
           "NOT PROVEN: DMs: the notifier's config" in text and "is not a JSON object" in text
           and "ON: DMs" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156")
        ok("handover: a job file that DMs nobody says nothing of DMs (KIT-283)",
           "DMs:" not in text and "DM_USER_IDS" not in text, text)
        # ...but a conf whose DM list the next `run` writes is judged as the conf names it:
        # unchecked with no CHAT_BOT_USER_IDS, and quiet once the conf checks it (final
        # review of KIT-283).
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n", base=_dm_text,
                             notifier_end="pre-kit156", notifier_file={"dm_user_ids": []})
        ok("handover: the job's file DMs nobody, but the conf's DM list is unchecked — NOT "
           "PROVEN, saying no DM goes out yet (KIT-283)",
           "NOT PROVEN: that no DM_USER_IDS member is the tech lead's chat bot: "
           "CHAT_BOT_USER_IDS is empty" in text and "pages no one's direct messages yet" in text
           and "ON: DMs" not in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n"
                                            "CHAT_BOT_USER_IDS=U0SYNTHBOT1\n", base=_dm_text,
                             notifier_end="pre-kit156", notifier_file={"dm_user_ids": []})
        ok("handover: the job's file DMs nobody, and the conf checks its DM list — no DM line "
           "(KIT-283)",
           "DMs:" not in text and "that no DM_USER_IDS member" not in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n", base=_dm_text,
                             notifier_end="pre-kit156",
                             env={"STAGE_E_LINEAR_API_KEY": key, sorted(AGENT_ENV_MARKERS)[0]: "1"})
        _dm_rows = [r for r in text.split(" || ") if r.startswith("NOT PROVEN: DMs:")]
        ok("handover: under a model the job's file can't be read — the DMs are NOT PROVEN, "
           "and say why (KIT-283)",
           len(_dm_rows) == 1 and "was not composed on this pass and could not be read" in
           _dm_rows[0] and "direct messages of" not in _dm_rows[0] and "ON: DMs" not in text,
           text)
        # KIT-397: who the job PAGES is the file it reads, not the conf. When the file differs
        # from the conf's DM list, the ON line names the file's recipients and the handover says
        # the conf's list waits for `run`; unreadable, it is NOT PROVEN, never ON.
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n", base=_dm_text,
                             notifier_end="pre-kit156",
                             notifier_file={"dm_user_ids": ["U0SYNTH0009"]})
        ok("handover: the conf's DM list differs from the job's file — the pages line names the "
           "FILE's recipients, and says the conf's wait for `run` (KIT-397)",
           "ON: pages: by direct message to U0SYNTH0009" in text
           and "to U0SYNTH0003, through" not in text
           and "NOT PROVEN: who the job pages" in text and "U0SYNTH0003" in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n", base=_dm_text,
                             notifier_end="pre-kit156",
                             env={"STAGE_E_LINEAR_API_KEY": key, sorted(AGENT_ENV_MARKERS)[0]: "1"})
        ok("handover: the job's file can't be read — who it pages is NOT PROVEN, and no pages "
           "line says ON (KIT-397)",
           "NOT PROVEN: who the job pages" in text and "ON: pages:" not in text
           and "paging the direct messages of U0SYNTH0003" not in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\nREPLAN_IN_DM=yes\n",
                             base=_dm_text, notifier_end="pre-kit156",
                             notifier_file={"dm_user_ids": [], "replan_in_dm": False,
                                            "chat_channel_id": "C0SYNTHETIC1"})
        ok("handover: the replan line is judged on the job's file too — a file with no DMs and no "
           "replan switch says no such line is ON (KIT-397)",
           "ON: replan line" not in text and "NOT PROVEN: who the job pages" in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n", base=_dm_text,
                             notifier_end="pre-kit156", notifier_file=False)
        ok("handover: a job file that does not exist names no recipient, not the conf's channel "
           "or DMs (KIT-397)",
           "NOT PROVEN: who the job pages" in text and "ON: pages:" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156",
                             notifier_file={"dm_user_ids": [], "chat_channel_id": ""})
        ok("handover: a file that names neither DMs nor a channel names no recipient (KIT-397)",
           "NOT PROVEN: who the job pages" in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n", base=_dm_text)
        ok("handover: a file this pass composed and found current names the conf's recipients "
           "(KIT-397)", "ON: pages: by direct message to U0SYNTH0003" in text
           and "NOT PROVEN: who the job pages" not in text, text)
        text = handover_with(mon_doc, extra="DM_USER_IDS=U0SYNTH0003\n", base=_dm_text)
        ok("handover: DM_USER_IDS with no CHAT_BOT_USER_IDS — NOT PROVEN, naming the DM list "
           "(KIT-283)",
           "NOT PROVEN: that no DM_USER_IDS member is the tech lead's chat bot" in text
           and "ON: DMs" not in text, text)
        text = handover_with(mon_doc, extra="CHAT_BOT_USER_IDS=U0SYNTHBOT1\n")
        ok("handover: CHAT_BOT_USER_IDS alone, with no mentions — still OFF (KIT-283)",
           "OFF: mentions: MENTION_CHAT_USER_IDS is empty" in text
           and "ON: mentions" not in text and "chat bot" not in text, text)
        text = handover_with(mon_doc, extra="MENTION_CHAT_USER_IDS=U0SYNTH0001\n",
                             notifier_end="pre-kit156")
        ok("handover: mentions named, but the config was not composed this pass — NOT PROVEN, "
           "never ON (KIT-281)",
           "NOT PROVEN: mentions:" in text and "U0SYNTH0001" in text
           and "|| ON: mentions" not in text and not text.startswith("ON: mentions"), text)
        # An empty conf over a file an earlier `run` wrote with ids: the job still mentions
        # them, so the row reads the file before it says OFF (the review of KIT-281).
        text = handover_with(mon_doc, notifier_end="pre-kit156",
                             notifier_file={"mention_chat_user_ids": ["U0SYNTH0001"]})
        ok("handover: MENTION_CHAT_USER_IDS emptied, but the config file still @mentions "
           "someone — NOT PROVEN, naming who, never OFF (KIT-281)",
           "NOT PROVEN: mentions: MENTION_CHAT_USER_IDS is empty, but the notifier's config"
           in text and "still @mentions U0SYNTH0001" in text
           and "OFF: mentions" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156", notifier_file="{not json")
        _rows = [r for r in text.split(" || ") if r.startswith("NOT PROVEN: mentions:")]
        ok("handover: MENTION_CHAT_USER_IDS empty over a config file that is not JSON — NOT "
           "PROVEN, never OFF (KIT-281)",
           len(_rows) == 1 and "is not a JSON object" in _rows[0]
           and "OFF: mentions" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156")
        ok("handover: MENTION_CHAT_USER_IDS empty, not composed this pass, and the config file "
           "names nobody — OFF (KIT-281)",
           "OFF: mentions: MENTION_CHAT_USER_IDS is empty" in text
           and "NOT PROVEN: mentions" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156",
                             env={"STAGE_E_LINEAR_API_KEY": key, sorted(AGENT_ENV_MARKERS)[0]: "1"})
        _rows = [r for r in text.split(" || ") if r.startswith("NOT PROVEN: mentions:")]
        ok("handover: MENTION_CHAT_USER_IDS empty, and under a model the config file cannot be "
           "read — NOT PROVEN, never OFF (KIT-281)",
           len(_rows) == 1 and "could not be read" in _rows[0]
           and "OFF: mentions" not in text, text)
        text = handover_with(None)
        ok("handover: no heartbeat monitor config — the page is OFF, naming the file",
           "OFF: the daemon-health page" in text and "monitor.json" in text
           and "ON: the daemon-health page" not in text and "KIT-45" in text, text)
        text = handover_with("{not json")
        ok("handover: a monitor config that is not JSON — OFF, saying so, never ON",
           "OFF: the daemon-health page" in text and "not JSON" in text
           and "ON: the daemon-health page" not in text, text)
        text = handover_with(dict(mon_doc, notify_ticket_id="REV-3"))
        ok("handover: the monitor comments on a team TEAM_KEYS does not scan — OFF, by team",
           "OFF: the daemon-health page" in text and "REV" in text and "TEAM_KEYS" in text
           and "ON: the daemon-health page" not in text, text)
        text = handover_with(dict(mon_doc, notify_ticket_id=""))
        ok("handover: a monitor that comments on no ticket — OFF, naming the Stage E key",
           "OFF: the daemon-health page" in text and "HEARTBEAT_MONITOR_TICKET" in text
           and "ON: the daemon-health page" not in text, text)
        # The watch line reads a measurement the Stage E installer took. A notifier moved since
        # (another state dir, another interval) is a monitor judging the wrong file or the
        # wrong clock: it would page stale for ever, or late.
        for name, stale_doc, needles in (
                ("another state dir", dict(mon_doc, notifier_state_dir="~/.stage-e/elsewhere"),
                 ("~/.stage-e/elsewhere", "~/.stage-e/state")),
                ("another interval", dict(mon_doc, intervals={"notifier": 900}),
                 ("900 s", "540 s"))):
            text = handover_with(stale_doc)
            ok("handover: a monitor watching this notifier from an old measurement (%s) is OFF, "
               "naming both and the installer that measures again" % name,
               "OFF: the heartbeat monitor watches this notifier from an old measurement" in text
               and all(n in text for n in needles) and "Stage E installer" in text
               and "ON: the heartbeat monitor watches" not in text, text)
        ok("handover: the monitor's config was READ as the role account, and nothing was "
           "written, in any case",
           handover_reads and handover_writes == [], (handover_reads[:1], handover_writes))
        text = handover_with(dict(mon_doc, linear_key_env="OTHER_TRACKER_KEY"))
        ok("handover: `self` is another key's user than the monitor's author — OFF, naming both",
           "OFF: the daemon-health page" in text and "OTHER_TRACKER_KEY" in text
           and "STAGE_E_LINEAR_API_KEY" in text and "ON: the daemon-health page" not in text,
           text)
        text = handover_with(dict(mon_doc, linear_key_env="OTHER_TRACKER_KEY"),
                             extra="MONITOR_ACTOR_IDS=monitor-actor-0009\n",
                             ids_m=("monitor-actor-0009",))
        ok("handover: …but a named monitor id needs no key match",
           "ON: the daemon-health page" in text and "OFF: the daemon-health page" not in text,
           text)
        text = handover_with(mon_doc, extra="MONITOR_ACTOR_IDS=off\n", ids_m=())
        ok("handover: MONITOR_ACTOR_IDS=off — the page is OFF, by name",
           "OFF: the daemon-health page" in text and "MONITOR_ACTOR_IDS=off" in text, text)
        text = handover_with(dict(mon_doc, watch=["review-poller", "bounce-driver"]))
        ok("handover: a monitor that does not watch this notifier is named, with the conf key",
           "the heartbeat monitor does not watch this notifier" in text
           and "NOTIFIER_JOB_LABEL" in text, text)
        text = handover_with(mon_doc, env={"STAGE_E_LINEAR_API_KEY": key,
                                           sorted(AGENT_ENV_MARKERS)[0]: "1"})
        ok("handover: under a model the monitor's config is NOT MEASURED, never guessed",
           "NOT PROVEN: the daemon-health page" in text and "not measured" in text
           and "ON: the daemon-health page" not in text, text)

        # THE MONITOR'S CONFIG IS NOT THE MONITOR. `HEARTBEAT_MONITOR_TICKET=off` unloads it and
        # leaves its config behind, and so does a Stage E run that stopped before loading it:
        # the file alone would read ON with nothing running. Its own heartbeat is what says a
        # monitor runs — fresh, a real pass, a good result — so both ON lines rest on it.
        for name, kw in (("has written no heartbeat", {"beat": None}),
                         ("wrote its last heartbeat long ago", {"beat": 10 ** 5})):
            text = handover_with(mon_doc, **kw)
            ok("handover: a monitor config left behind by a monitor that %s — OFF, both lines, "
               "saying it is not running and naming the Stage E step" % name,
               "OFF: the daemon-health page" in text and "not running" in text
               and "heartbeat-monitor" in text
               and "ON: the daemon-health page" not in text
               and "ON: the heartbeat monitor watches" not in text
               and "OFF: nothing watches this notifier's heartbeat" in text, text)
        # KIT-330: the notifier writes the awake clock beside its beat's time, from its own copy of
        # the monitor's clock, which this pins equal to the monitor's.
        with tempfile.TemporaryDirectory() as beat_dir:
            notify.write_heartbeat({"state_dir": beat_dir}, {"exit": 0, "dry": False}, "2026-10-10T12:00:00Z")
            written = json.load(open(notify.heartbeat_path({"state_dir": beat_dir})))
        ok("the notifier writes its awake clock beside its beat's time",
           isinstance(written.get("awake_clock"), float) and written["at"] == "2026-10-10T12:00:00Z",
           written)
        ok("the notifier's awake clock is the monitor's",
           abs(notify._awake_clock() - hbm._awake_clock()) < 5, "")
        # KIT-330: launchd's interval counts no time asleep, so a monitor beat old by the clock may
        # be on time by the monitor's schedule. The monitor's own awake marks age it in awake
        # time: a sleep makes it fresh and is named, awake time that is long still reads stale,
        # and with no marks (or none usable) the clock judges it, as before.
        t_wall = time.time()
        saved_hooks = (hbm._awake_clock, hbm._boot_wall)
        hbm._awake_clock, hbm._boot_wall = (lambda: 50060.0), (lambda: t_wall - 10 ** 7)
        try:
            slept_text = handover_with(mon_doc, beat=10 ** 5, marks=[[t_wall - 10 ** 5, 50000.0]])
            ok("handover: a monitor beat old by the clock but recent in awake time is running",
               "ON: the heartbeat monitor watches this notifier" in slept_text
               and "not running" not in slept_text, slept_text)
            long_text = handover_with(mon_doc, beat=10 ** 5, marks=[[t_wall - 10 ** 5, 0.0]])
            ok("handover: a monitor beat stale in awake time is still not running",
               "OFF: the daemon-health page" in long_text and "not running" in long_text
               and "in awake time" in long_text
               and "ON: the heartbeat monitor watches" not in long_text, long_text)
            bare_text = handover_with(mon_doc, beat=10 ** 5)
            ok("handover: a monitor beat with no awake marks is judged by the clock",
               "not running" in bare_text and "in awake time" not in bare_text
               and "ON: the heartbeat monitor watches" not in bare_text, bare_text)
            junk_text = handover_with(mon_doc, beat=10 ** 5, marks=["x", [1]])
            ok("handover: a monitor beat with only unusable awake marks is bounded by the time awake "
               "since boot, as the monitor ages every beat, and is still not running here",
               "not running" in junk_text and "50060 s old in awake time" in junk_text
               and "ON: the heartbeat monitor watches" not in junk_text, junk_text)
        finally:
            hbm._awake_clock, hbm._boot_wall = saved_hooks
        # A rehearsal says nothing about a loaded job, and neither does a file that cannot be
        # judged: what cannot be told is said as such, never as ON and never as a guessed OFF.
        for name, kw in (("a heartbeat that is not JSON", {"beat": "garbage"}),
                         ("a last pass that ended `error`", {"beat_result": "error"}),
                         ("a last heartbeat that was a rehearsal", {"beat_dry": True})):
            text = handover_with(mon_doc, **kw)
            ok("handover: a monitor with %s — NOT PROVEN, never ON" % name,
               "NOT PROVEN: the daemon-health page" in text
               and "ON: the daemon-health page" not in text
               and "ON: the heartbeat monitor watches" not in text, text)

        # THIS END IS THE CONFIG THE JOB READS, not the conf. A pass that composed nothing,
        # over a file an older installer wrote, is a notifier that pages on the marks from
        # nobody — and says `daemon-health marks: OFF` every pass.
        text = handover_with(mon_doc, notifier_end="pre-kit156")
        ok("handover: the notifier's own config carries no monitor_actor_ids — OFF, naming the "
           "key and the `run` that writes it, never ON",
           "OFF: the daemon-health page" in text and "monitor_actor_ids" in text
           and "STAGE_E_LINEAR_API_KEY" in text and "ON: the daemon-health page" not in text,
           text)
        text = handover_with(mon_doc, extra="MONITOR_ACTOR_IDS=monitor-actor-0009\n",
                             ids_m=("viewer-uuid-0001",))
        ok("handover: a config composed without an id MONITOR_ACTOR_IDS names — NOT PROVEN, "
           "never ON",
           "NOT PROVEN: the daemon-health page" in text and "monitor-actor-0009" in text
           and "ON: the daemon-health page" not in text, text)

        # ── 14d. the ready-to-merge page (KIT-225): both ends, on the daemon-health pattern ──
        # `self` is the user of THIS notifier's key. The bounce driver writes the mark with the
        # key its own config names. Two keys, and every real mark is skipped as a forgery while
        # the notifier's summary still says `ready-to-merge marks: ON`.
        text = handover_with(mon_doc)
        ok("handover: one key for both jobs — the ready-to-merge page is ON, naming the key",
           "ON: the ready-to-merge page" in text and "$STAGE_E_LINEAR_API_KEY" in text
           and "OFF: the ready-to-merge page" not in text, text)
        # KIT-263. A forged ready-to-merge mark is not "a ping that links a pull request": it
        # asks a person to merge one. The line says so, and says what to read before merging:
        # the review and checks on the pull request, which no tracker key writes, and not the
        # lane alone, which that key can move.
        _forge = [ln for ln in text.replace(" || ", "\n").splitlines()
                  if "only the bounce driver writes the ready-to-merge mark" in ln]
        ok("handover: the forged-mark line says a forged page asks for a merge, and what to "
           "check on the pull request before merging",
           len(_forge) == 1 and "merge" in _forge[0].split("can.", 1)[-1]
           and "checks on the pull request" in _forge[0]
           and "needs-approval lane is a weaker sign" in _forge[0]
           and "links at most a pull request" not in _forge[0], _forge)
        other_key = dict(bounce_cfg, linear_api_key_env="OTHER_TRACKER_KEY")
        text = handover_with(mon_doc, bounce_doc=other_key)
        ok("handover: `self` is another key's user than the bounce driver's — OFF, naming both "
           "keys and the remedy, never ON",
           "OFF: the ready-to-merge page" in text and "OTHER_TRACKER_KEY" in text
           and "$STAGE_E_LINEAR_API_KEY" in text and "BOUNCE_ACTOR_IDS" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, bounce_doc=other_key, ids_b=("bounce-actor-0009",),
                             extra="BOUNCE_ACTOR_IDS=bounce-actor-0009\n")
        ok("handover: …but a named bounce-driver id needs no key match",
           "ON: the ready-to-merge page" in text and "OFF: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, bounce_doc={"linear_key_env": "STAGE_E_LINEAR_API_KEY",
                                                  "team_keys": ["KIT"]})
        ok("handover: the driver's key read under the poller's spelling too, as the driver reads it",
           "ON: the ready-to-merge page" in text and "OFF: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, bounce_doc={"team_keys": ["KIT"]})
        ok("handover: a driver config naming no key is the driver's own default — another key, OFF",
           "OFF: the ready-to-merge page" in text and "$LINEAR_OWNER_API_KEY" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, bounce_doc=dict(bounce_cfg, team_keys=["KIT", "REV"]))
        ok("handover: the driver comments in a team TEAM_KEYS does not scan — OFF, by team",
           "OFF: the ready-to-merge page" in text and "REV" in text and "TEAM_KEYS" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, bounce_doc=None)
        ok("handover: no bounce driver config — OFF, naming the file and the Stage E step",
           "OFF: the ready-to-merge page" in text and "config.json" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, extra="BOUNCE_ACTOR_IDS=off\n", ids_b=())
        ok("handover: BOUNCE_ACTOR_IDS=off — the ready-to-merge page is OFF, by name",
           "OFF: the ready-to-merge page" in text and "BOUNCE_ACTOR_IDS=off" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, notifier_end="pre-kit156")
        ok("handover: a pass that composed no config — the ready-to-merge page NOT PROVEN, never ON",
           "NOT PROVEN: the ready-to-merge page" in text and "not the one this pass composed" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, ids_b=())
        ok("handover: a composed config with no bounce-driver ids — NOT PROVEN, never ON",
           "NOT PROVEN: the ready-to-merge page" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, extra="BOUNCE_ACTOR_IDS=bounce-actor-0009\n",
                             ids_b=("viewer-uuid-0001",))
        ok("handover: a config composed without an id BOUNCE_ACTOR_IDS names — NOT PROVEN, never ON",
           "NOT PROVEN: the ready-to-merge page" in text and "bounce-actor-0009" in text
           and "ON: the ready-to-merge page" not in text, text)
        text = handover_with(mon_doc, env={"STAGE_E_LINEAR_API_KEY": key,
                                           sorted(AGENT_ENV_MARKERS)[0]: "1"})
        ok("handover: under a model the bounce driver's config is NOT MEASURED, never guessed",
           "NOT PROVEN: the ready-to-merge page" in text and "not measured" in text
           and "ON: the ready-to-merge page" not in text, text)
        ok("handover: the bounce driver's config was READ as the role account, never written",
           any("config.json" in s for s in handover_reads) and handover_writes == [],
           (handover_reads[-1:], handover_writes))
        import pipeline_bounce_local as _bounce
        ok("handover: the bounce driver's config path, default key name and key alias are the "
           "driver's own",
           (BOUNCE_CONFIG_PATH, BOUNCE_DEFAULT_KEY_ENV,
            _bounce.CONFIG_ALIASES.get(BOUNCE_KEY_ENV_ALIAS))
           == (_bounce.DEFAULT_CONFIG_PATH, _bounce.CONFIG_DEFAULTS["linear_api_key_env"],
               "linear_api_key_env"),
           (BOUNCE_CONFIG_PATH, _bounce.DEFAULT_CONFIG_PATH))

        # ── 14e. the finding-filed page (KIT-243): both ends, on the same pattern ──
        # The finding job writes its mark with the key its own config names; `self` is the
        # user of THIS notifier's key. Two keys, and every real mark is skipped as a forgery.
        text = handover_with(mon_doc)
        ok("handover: one key for both jobs — the finding-filed page is ON, naming the key",
           "ON: the finding-filed page" in text and "OFF: the finding-filed page" not in text,
           text)
        text = handover_with(mon_doc, finding_doc=dict(finding_cfg,
                                                       linear_key_env="OTHER_TRACKER_KEY"))
        ok("handover: `self` is another key's user than the finding job's — OFF, naming both "
           "keys and FINDING_ACTOR_IDS, never ON",
           "OFF: the finding-filed page" in text and "OTHER_TRACKER_KEY" in text
           and "FINDING_ACTOR_IDS" in text and "ON: the finding-filed page" not in text, text)
        text = handover_with(mon_doc, finding_doc={"teams": ["KIT"]})
        ok("handover: a finding config naming no key is the job's own default — the same key, ON",
           "ON: the finding-filed page" in text and "OFF: the finding-filed page" not in text,
           text)
        text = handover_with(mon_doc, finding_doc=dict(finding_cfg, teams=["KIT", "OPS"]))
        ok("handover: the finding job files into a team TEAM_KEYS does not scan — OFF, by team",
           "OFF: the finding-filed page" in text and "OPS" in text
           and "ON: the finding-filed page" not in text, text)
        text = handover_with(mon_doc, finding_doc=None)
        ok("handover: no finding job config — OFF, naming the file",
           "OFF: the finding-filed page" in text and "poller.json" in text
           and "ON: the finding-filed page" not in text, text)
        text = handover_with(mon_doc, extra="FINDING_ACTOR_IDS=off\n", ids_f=())
        ok("handover: FINDING_ACTOR_IDS=off — the finding-filed page is OFF, by name",
           "OFF: the finding-filed page" in text and "FINDING_ACTOR_IDS=off" in text
           and "ON: the finding-filed page" not in text, text)
        text = handover_with(mon_doc, ids_f=())
        ok("handover: a composed config with no finding-job ids — NOT PROVEN, never ON",
           "NOT PROVEN: the finding-filed page" in text
           and "ON: the finding-filed page" not in text, text)
        ok("handover: the finding job's config was READ as the role account, never written",
           any("poller.json" in s for s in handover_reads) and handover_writes == [],
           (handover_reads[-1:], handover_writes))
        import pipeline_finding_poller as _finder
        _fd = tempfile.mkdtemp(prefix="finding-default-key.", dir=tmp_root)
        with open(os.path.join(_fd, "poller.json"), "w", encoding="utf-8") as fh:
            json.dump({"teams": ["KIT"], "owner_user_id": "u", "agent_user_id": "a",
                       "state_dir": os.path.join(_fd, "state")}, fh)
        ok("handover: the finding job's config path and default key name are the job's own",
           FINDING_CONFIG_PATH == "~/.stage-e/finding/poller.json"
           and FINDING_DEFAULT_KEY_ENV
           == _finder.load_config(os.path.join(_fd, "poller.json"))["linear_key_env"],
           (FINDING_CONFIG_PATH, FINDING_DEFAULT_KEY_ENV))

        # PINNED (the KIT-178 review round, 2026-09-24): the monitor calls the notifier stale
        # LATER than this installer's own `verify` does, so `verify` is the first to go red.
        conf_d = good_conf()
        ok("the monitor's staleness line for the notifier (2 x (interval + pass)) is looser "
           "than this installer's own (2 x interval + pass + 120 s)",
           stale_after_seconds(conf_d)
           < hbm.stale_after(int(conf_d["INTERVAL_SECONDS"]) + int(conf_d["RUN_TIMEOUT_SECONDS"]),
                             se.MONITOR_STALE_MULTIPLIER),
           (stale_after_seconds(conf_d), hbm.stale_after(540, se.MONITOR_STALE_MULTIPLIER)))

        # ── 15. the real transport: real requests, and a redirect refused ────────────────
        import http.server

        class _Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                self.server.hits.append((self.path, self.headers.get("Authorization")))
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:%d/stolen" % self.server.server_address[1])
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                doc = json.loads(body.decode("utf-8"))
                if "viewer" in doc["query"]:
                    data = {"data": {"viewer": {"id": "viewer-from-server"}}}
                else:
                    data = {"data": {"issueLabels": {"nodes": [
                        {"id": "lab-1", "name": doc["variables"]["name"], "team": None}]}}}
                out_b = json.dumps(data).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out_b)))
                self.end_headers()
                self.wfile.write(out_b)

            def do_GET(self):
                self.server.hits.append((self.path, self.headers.get("Authorization")))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *_args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        server.hits = []
        thread = threading.Thread(target=server.serve_forever)
        thread.daemon = True
        thread.start()
        try:
            port = server.server_address[1]
            no_proxy = (lambda: urllib.request.ProxyHandler({}),)
            local = type("_Local", (TrackerReader,), {"_ENDPOINT": "http://127.0.0.1:%d/graphql" % port,
                                                       "_EXTRA_HANDLERS": no_proxy})
            reader = local(key)
            viewer = reader.viewer_id()
            labels = reader.labels_named("agent:blocked")
            ok("transport: viewer_id and labels_named are real requests with the key in one header",
               viewer == "viewer-from-server" and labels and labels[0]["id"] == "lab-1"
               and [h for h in server.hits if h[0] == "/graphql" and h[1] == key],
               "%s %s %s" % (viewer, labels, server.hits))
            server.hits[:] = []
            redirecting = type("_Redirect", (TrackerReader,), {
                "_ENDPOINT": "http://127.0.0.1:%d/redirect" % port, "_EXTRA_HANDLERS": no_proxy})
            try:
                redirecting(key).viewer_id()
                ok("transport: a redirect is refused and the key never reaches its target", False)
            except TrackerError as exc:
                ok("transport: a redirect is refused and the key never reaches its target",
                   "redirect" in str(exc) and not [h for h in server.hits if h[0] == "/stolen"],
                   "%s %s" % (exc, server.hits))
            try:
                reader._ask("mut" + "ation { x }")
                ok("transport: a document that is not a query is refused before sending", False)
            except TrackerError:
                ok("transport: a document that is not a query is refused before sending", True)
        finally:
            server.shutdown()
            server.server_close()
        ok("transport: the production endpoint is the one fixed HTTPS address",
           TrackerReader._ENDPOINT == "https://api.linear.app/graphql" and not TrackerReader._EXTRA_HANDLERS)

        # ── 16. what preflight demands of the clone is DERIVED, and tracks the sources ──
        import ast

        ok("required scripts: what preflight demands is DERIVED from the sources, not listed",
           REQUIRED_SCRIPTS == runtime_closure()
           and set(REQUIRED_SCRIPTS) >= {NOTIFIER_SCRIPT, "pipeline_review_local.py"}
           and all(os.path.exists(os.path.join(HERE, s)) for s in REQUIRED_SCRIPTS),
           repr(REQUIRED_SCRIPTS))
        # A LAZY IMPORT A SIBLING CHANGE ADDS MUST BE PICKED UP, and its own imports with it.
        # A hard-coded list could not, and turned a clean merge into a red check on main.
        grown = os.path.join(tmp_root, "grown")
        os.makedirs(grown)
        saved_here = globals()["HERE"]
        globals()["HERE"] = grown
        try:
            with open(os.path.join(grown, "leaf_mod.py"), "w", encoding="utf-8") as fh:
                fh.write("import json\n")
            with open(os.path.join(grown, "mid_mod.py"), "w", encoding="utf-8") as fh:
                fh.write("import leaf_mod\n")
            with open(os.path.join(grown, "root_mod.py"), "w", encoding="utf-8") as fh:
                fh.write("def f():\n    import mid_mod\n\n\ndef selftest():\n"
                         "    import never_mod\n")
            with open(os.path.join(grown, "never_mod.py"), "w", encoding="utf-8") as fh:
                fh.write("x = 1\n")
            grew = runtime_closure("root_mod.py")
            ok("required scripts: a lazy import in a run-time function is followed, "
               "transitively, and a battery-only one is not",
               set(grew) >= {"root_mod.py", "mid_mod.py", "leaf_mod.py"}
               and "never_mod.py" not in grew, repr(grew))
            with open(os.path.join(grown, "broken_mod.py"), "w", encoding="utf-8") as fh:
                fh.write("def f(:\n")
            floored, floor_out = quiet(lambda: runtime_closure("broken_mod.py"))
            ok("required scripts: a source it cannot read falls back to the floor, loudly, "
               "never to nothing",
               floored == tuple(sorted(REQUIRED_FLOOR)) and "could not read" in floor_out,
               "%s %s" % (floored, floor_out))
        finally:
            globals()["HERE"] = saved_here
        ok("drift: the notifier's labelled marks are exactly agent:blocked and agent:needs-human",
           LABEL_KEYS == ("agent:blocked", "agent:needs-human"), repr(LABEL_KEYS))
        ok("drift: the rehearsal's done codes are the notifier's 0 and 3", DRY_RUN_OK == (0, 3))

        # ── 16b. the fake runner keeps the signature its base may grow ─────────────────
        import inspect
        probe_fake = FakeMachine(os.path.join(tmp_root, "sig"), "_exnotify")
        params = inspect.signature(probe_fake._exec).parameters
        ok("selftest: the fake runner accepts a `cwd` its base class may pass, and any other "
           "keyword, so this battery survives a change to the runner it subclasses",
           "cwd" in params and any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
           and probe_fake._exec(["dscl", "."], None, 10, cwd="/").ok,
           str(params))

        # ── 16c. the guarantees a mutant could have taken quietly ──────────────────────
        acquired = []

        class _CountingSudo(object):
            held = False

            def acquire(self, why, resume):
                acquired.append(why)
                return True

        agent_ctx, _f = machine_ctx(os.path.join(tmp_root, "nosudo"),
                                    env={"CLAUDECODE": "", "STAGE_E_LINEAR_API_KEY": key})
        agent_ctx.sudo = _CountingSudo()
        person_ctx, _f2 = machine_ctx(os.path.join(tmp_root, "sudo"))
        person_ctx.sudo = _CountingSudo()
        acquire_privilege(agent_ctx, "verify", False)
        under_model = list(acquired)
        acquire_privilege(person_ctx, "verify", False)
        ok("agent: no administrator password is acquired under a model, and one is in a "
           "person's shell", under_model == [] and len(acquired) == 1, repr(acquired))

        # A password already live in this terminal (`sudo -n -v` exits 0) is held and kept
        # fresh with no banner; anything else is today's one banner and one prompt.
        live_v = []
        live = SudoOnce(validate=lambda: (live_v.append(1), 0)[1], refresh=lambda: 0,
                        probe=lambda: 0, interval=3600)
        _lv, live_out = quiet(lambda: [live.acquire("why", "run") for _ in range(3)])
        live.release()
        ok("sudo: a live password is held with no banner and no prompt, and kept fresh",
           live.held and not live_v and live.acquisitions == 0
           and "ADMINISTRATOR PASSWORD" not in live_out and live._stop is not None,
           repr((live_v, live_out)))

        def _probe_raises():
            raise OSError("probe could not look")

        for label, probe in (("needs a password", lambda: 1), ("sudo missing", lambda: 127),
                             ("probe raised", _probe_raises)):
            cold_v = []
            cold = SudoOnce(validate=lambda: (cold_v.append(1), 0)[1], refresh=lambda: 0,
                            probe=probe, interval=3600)
            _cv, cold_out = quiet(lambda: [cold.acquire("why", "run") for _ in range(3)])
            cold.release()
            ok("sudo: %s is today's one banner and one prompt" % label,
               len(cold_v) == 1 and cold.acquisitions == 1 and "ONCE" in cold_out
               and "WHY IT IS NEEDED: why" in cold_out, repr((cold_v, cold_out)))
        refused = SudoOnce(validate=lambda: 1, refresh=lambda: 0, probe=lambda: 1)
        try:
            quiet(lambda: refused.acquire("why", "run"))
            refused_ok = False
        except NoPrivilege:
            refused_ok = not refused.held
        ok("sudo: a refused password still raises NoPrivilege and holds nothing", refused_ok)
        ok("sudo: a test double for the password never reaches the real sudo probe",
           SudoOnce(validate=lambda: 0)._probe() != 0 and SudoOnce()._probe is _sudo_refresh)

        cfg_ctx, _f3 = machine_ctx(os.path.join(tmp_root, "mode644"))
        saved_probe = globals()["_probe_credentials"]
        globals()["_probe_credentials"] = lambda _c: {"mode": "644", "owner": "_exnotify",
                                                      "chat": "ok", "key": "ok", "exists": True}
        try:
            loose = step_credentials(cfg_ctx, False)
        finally:
            globals()["_probe_credentials"] = saved_probe
        ok("credentials: a token file at mode 644 is WOULD-CHANGE, never already-done",
           loose[0] is False and "mode 644, want 600" in loose[1], repr(loose))

        # The real-home path rules are load-bearing: `~/x` and an absolute spelling of the same
        # file can only be compared once the role account's home is known.
        real_home_conf = good_conf("DISPATCHER_ENV_FILE=/private/var/_exnotify/.stage-e/env\n")
        ok("paths: a rule that needs the real home passes the sentinel and fails the home",
           not path_problems(real_home_conf, ROLE_HOME_SENTINEL)
           and any("dispatcher's own env file" in p
                   for p in path_problems(real_home_conf, "/private/var/_exnotify")),
           repr(path_problems(real_home_conf, "/private/var/_exnotify")))
        # …and PREFLIGHT is what applies it: the conf-time pass cannot, so a preflight that
        # stopped calling it would let a token be written into the dispatcher's own env file.
        pf_root = os.path.join(tmp_root, "preflight-paths")
        os.makedirs(pf_root)
        pf_home = new_home(pf_root)
        pf_conf = good_conf("DISPATCHER_ENV_FILE=%s/.stage-e/env\n" % pf_home)
        pf_ctx, _f7 = machine_ctx(pf_root, home=pf_home, conf=pf_conf)
        try:
            quiet(lambda: step_preflight(pf_ctx, False))
            ok("preflight: the dispatcher-path rules are re-checked against the REAL home", False)
        except SetupError as exc:
            ok("preflight: the dispatcher-path rules are re-checked against the REAL home",
               "dispatcher's own env file" in str(exc), str(exc)[:200])
        # …and they compare the FILE, not the spelling: /var and /private/var are one tree.
        link_root = os.path.join(tmp_root, "symlink")
        os.makedirs(os.path.join(link_root, "real", ".stage-e"))
        os.symlink(os.path.join(link_root, "real"), os.path.join(link_root, "link"))
        linked = good_conf("DISPATCHER_ENV_FILE=%s/real/.stage-e/env\n" % link_root)
        ok("paths: two spellings of one file are one file (a symlinked home included)",
           any("dispatcher's own env file" in p
               for p in path_problems(linked, os.path.join(link_root, "link"))),
           repr(path_problems(linked, os.path.join(link_root, "link"))))

        first_ping_ctx, _f4 = machine_ctx(os.path.join(tmp_root, "rebind-config"))
        first_ping_ctx.state.attest(A_FIRST_PING, "pq", "n", config_sha256="a" * 64)
        first_ping_ctx.composed = {"body": "{}", "sha256": "b" * 64}
        try:
            step_first_ping(first_ping_ctx, False)
            ok("first-ping: a changed config brings CK-N4 back", False)
        except Blocked as exc:
            ok("first-ping: a changed config brings CK-N4 back",
               exc.card_id == "CK-N4" and "config changed" in exc.extra, exc.extra)

        # ── 16d. output this terminal must survive, and a key that outlives no command ──
        ok("scrub: an escape sequence in session-writable text never reaches the terminal",
           "\x1b" not in scrub("WOULD SEND KIT-9 \x1b[2K\x1b]52;c;x\x07 title")
           and "title" in scrub("WOULD SEND KIT-9 \x1b[2K title"),
           repr(scrub("WOULD SEND \x1b[2K title")))
        hand_off = key_hand_off("STAGE_E_LINEAR_API_KEY")
        ok("labels: the key is handed to ONE command, never exported into the shell",
           "export STAGE_E_LINEAR_API_KEY" not in hand_off
           and "unset STAGE_E_LINEAR_API_KEY" in hand_off
           and 'STAGE_E_LINEAR_API_KEY="$STAGE_E_LINEAR_API_KEY" python3' in hand_off, hand_off)
        no_key_ctx, _f5 = machine_ctx(os.path.join(tmp_root, "nokey"), env={})
        try:
            step_labels(no_key_ctx, False)
            ok("labels: the remedy it prints is that one", False)
        except Unknown as exc:
            ok("labels: the remedy it prints is that one",
               "export STAGE_E_LINEAR_API_KEY" not in exc.remedy and "unset" in exc.remedy,
               exc.remedy)

        # ── 16e. a conf value no int() accepts is reported, not raised ─────────────────
        for bad_number in ("²", "③"):
            values_b, errs_b = parse_conf(good_text + "INTERVAL_SECONDS=%s\n" % bad_number)
            try:
                _c, more_b = validate_conf(values_b, person)
                ok("conf: a non-ASCII digit is an error beside the others, never a traceback",
                   any("INTERVAL_SECONDS must be a positive integer" in e for e in errs_b + more_b),
                   repr(errs_b + more_b))
            except Exception as exc:                              # noqa: BLE001
                ok("conf: a non-ASCII digit is an error beside the others, never a traceback",
                   False, "%s: %s" % (type(exc).__name__, exc))
        bad_conf_path = os.path.join(tmp_root, "bad-number.conf")
        with open(bad_conf_path, "w", encoding="utf-8") as fh:
            fh.write(good_text + "INTERVAL_SECONDS=²\n")
        code, out = quiet(lambda: main(["run", "--dry-run", "--conf", bad_conf_path,
                                        "--state", os.path.join(tmp_root, "bad-number-state")]))
        ok("conf: and the command exits 2 with the report, not 1 with a traceback",
           code == EX_USAGE and "INTERVAL_SECONDS" in out, "%s\n%s" % (code, out[-400:]))

        # ── 16f. a team key the tracker does not know is a failure, not a quiet day ────
        typo = good_conf(text=good_text.replace("TEAM_KEYS=KIT,TOD", "TEAM_KEYS=KIT,TDO"))
        typo_ctx, _f6 = machine_ctx(os.path.join(tmp_root, "team-typo"), conf=typo)
        try:
            step_labels(typo_ctx, True)
            ok("labels: a TEAM_KEYS typo is refused, naming the key", False)
        except SetupError as exc:
            ok("labels: a TEAM_KEYS typo is refused, naming the key",
               "TDO" in str(exc) and "quiet week" in str(exc), str(exc)[:200])
        ok("conf: the CHAT_TOKEN_ENV refusal does not claim the two VALUES are compared",
           not any("same value" in e for e in validate_conf(
               parse_conf(good_text + "CHAT_TOKEN_ENV=SLACK_BOT_TOKEN\n")[0], person)[1]))

        # ── 16g. KIT-198: the health card, printed only when asked for ─────────────────
        def attempt(fn):
            """(value, exception) — so a case against a missing name fails by NAME."""
            try:
                return fn(), None
            except Exception as exc:                              # noqa: BLE001
                return None, exc

        health_conf = os.path.join(tmp_root, "health.conf")
        with open(health_conf, "w", encoding="utf-8") as fh:
            fh.write(good_text + "INTERVAL_SECONDS=600\nRUN_TIMEOUT_SECONDS=300\n")
        code, out = quiet(lambda: main(["card", "CK-N5", "--conf", health_conf]))
        captured.append(out)
        wanted = [
            "sudo -u _exnotify -H /bin/sh -c 'cd / && cat "
            "\"$HOME/.stage-e/state/notifier-heartbeat.json\"; echo; tail -20 \"$HOME/.stage-e/notifier.log\"'",
            # this installer as it was reached, and the --conf it was given (findings 58, 63)
            "python3 %s verify --conf %s" % (_self_path(), shlex.quote(health_conf)),
            "sudo launchctl print system/com.example.notifier",
            "sudo launchctl bootout system/com.example.notifier",
            "sudo launchctl bootstrap system /Library/LaunchDaemons/com.example.notifier.plist",
            "Could not find service",
            # 2 x 600 + 300 + 120, from THIS conf: the threshold `enable` uses, not a round number
            "1620 s"]
        ok("card CK-N5: filled from the conf — heartbeat and log as the role account, verify, "
           "launchd, pause, resume, and the stale threshold `enable` really uses",
           code == EX_OK and not [w for w in wanted if w not in out] and "${" not in out
           and "ten minutes" not in out,
           "missing %r\n%s" % ([w for w in wanted if w not in out], out[-2000:]))
        ok("card CK-N5: what paused looks like — `run` never reloads it, `verify` blocks on "
           "CK-N3 meanwhile, and a restart loads it unless it is disabled",
           "does not load it again" in out and "BLOCKED on CK-N3" in out and "restart" in out
           and "sudo launchctl disable system/com.example.notifier" in out
           and "sudo launchctl enable system/com.example.notifier" in out, out[-2000:])
        clone_check = [l for l in out.splitlines() if "shasum -a 256" in l]
        ok("card CK-N5: prints the command that compares the clone's notifier files with this "
           "checkout's, as the role account",
           len(clone_check) == 2 and all(name in clone_check[0] for name in REQUIRED_SCRIPTS)
           and "sudo -u _exnotify -H /bin/sh -c 'cd \"$HOME/.stage-e/kit/scripts\" && "
               "shasum -a 256 -c -'" in clone_check[1], repr(clone_check))
        with open(os.path.abspath(__file__), encoding="utf-8") as fh:
            own = fh.read().partition("\ndef selftest():")[0]
        ok("card CK-N5: nothing is signed on it and no step raises it",
           (CARDS.get("CK-N5") or {"attest": "missing"})["attest"] is None
           and ('Blocked("CK-' + 'N5"') not in own and "SIGN-OFF" not in out, out[-400:])
        # The paths it prints are the files the steps read, for every spelling of the conf.
        spellings = (good_conf(), good_conf("NOTIFIER_CONFIG=~/notifier.json\n"),
                     good_conf("NOTIFIER_CONFIG=/var/example role/n.json\n"
                               "STATE_DIR=/var/example role/state\n"))
        pairs, exc = attempt(lambda: [
            (resolve_path(log_file(c), "/private/var/_exnotify"),
             log_path(c, "/private/var/_exnotify"),
             _card_values(c)["HEARTBEAT"], _q(heartbeat_file(c))) for c in spellings])
        ok("card CK-N5: its log is the plist's log and its heartbeat the one `enable` reads, "
           "however the conf spells the paths",
           exc is None and all(a == b and h == g for a, b, h, g in pairs), repr(exc or pairs))
        abs_res, exc = attempt(lambda: quiet(lambda: print_card("CK-N5", spellings[2])))
        abs_out = abs_res[1] if abs_res else repr(exc)
        ok("card CK-N5: an absolute path is printed quoted, never with a `$HOME` in front",
           'cat "/var/example role/state/notifier-heartbeat.json"; echo; tail -20 '
           '"/var/example role/notifier.log"' in abs_out, abs_out[-1500:])
        real_pass(home)
        c, f = settled()
        code, out = quiet(lambda: cmd_verify(c))
        captured.append(out)
        # Notes are word-wrapped, so the note names the card in its first words, where no
        # cwd-long path in front of it can push `CK-N5` onto the next line.
        ok("handover: `verify` names card CK-N5 on a settled machine",
           code == EX_OK and "with card CK-N5" in out, out[-900:])
        # …and the command itself whole, on a line of its own: wrapped, `python3` ended one
        # line and its path began the next, so a paste ran a bare interpreter (findings 60, 69).
        ok("handover: the CK-N5 command is printed whole on one line, never wrapped",
           ("python3 %s card CK-N5" % _self_path()) in [l.strip() for l in out.splitlines()],
           out[-900:])
        c, f = settled()
        f.loaded = False
        code, out = quiet(lambda: cmd_verify(c))
        captured.append(out)
        ok("handover: …and while the job is paused, where `enable` waits on CK-N3",
           code == EX_BLOCKED and rows_of(run_steps_rows(c)).get("enable") == BLOCKED
           and "with card CK-N5" in out, out[-900:])

        # ── 16h. KIT-187a: the key hand-off repeats the command you actually ran ─────────
        ho_root = os.path.join(tmp_root, "hand-off")
        signed = State(os.path.join(ho_root, "ledger"))
        signed.attest(A_PRIVATE, "pq", "n", channel_id="C0SYNTHETIC1")
        for command, fn in (("run --dry-run", lambda c: cmd_run(c, dry_run=True)),
                            ("verify", cmd_verify),
                            ("run", lambda c: cmd_run(c, dry_run=False))):
            c, f = machine_ctx(os.path.join(ho_root, command.replace(" ", "").replace("-", "")),
                               env={}, dry_run=command != "run", state=signed)
            code, out = quiet(lambda: fn(c))
            spelled = '"$STAGE_E_LINEAR_API_KEY" python3 %s %s\n' % (_self_path(), command)
            ok("labels: with no key in your shell, the hand-off repeats `%s`" % command,
               spelled in out and rows_of(run_steps_rows(c)).get("labels") == UNKNOWN,
               "%r not in:\n%s" % (spelled, out[-900:]))

        # ── 16i. KIT-187b: preflight compares the clone's notifier with THIS checkout's ──
        drift_root = os.path.join(tmp_root, "clone-drift")
        drift_home = new_home(drift_root)
        with open(os.path.join(drift_home, ".stage-e", "kit", "scripts",
                               "pipeline_review_local.py"), "a", encoding="utf-8") as fh:
            fh.write("# a line this checkout does not have\n")
        c, f = machine_ctx(drift_root, home=drift_home)
        _v, exc = attempt(lambda: quiet(lambda: step_preflight(c, False)))
        ok("preflight: a clone holding every file, one of them different from this checkout's, "
           "FAILS — naming that file and the Stage E installer's `run`",
           isinstance(exc, SetupError) and "scripts/pipeline_review_local.py" in str(exc)
           and "scripts/gh_fallback.py" not in str(exc)
           and "Stage E installer's `run`" in str(exc)
           and "byte for byte" not in str(exc), repr(exc))
        ok("preflight: the comparison runs as the role account",
           [s for s in f.role_scripts if "sha256" in s and "$HOME/.stage-e/kit/scripts" in s],
           repr(f.role_scripts))
        ok("preflight: outside the battery, the clone is held to the scripts beside this file",
           getattr(Ctx(c.conf, f, c.state), "checkout_scripts", None)
           == os.path.dirname(os.path.abspath(__file__)))
        level_root = os.path.join(tmp_root, "clone-docs-only")
        level_home = new_home(level_root)
        for extra_file, text in (("README.md", "a doc-only merge\n"),
                                 ("scripts/unrelated_tool.py", "# not the notifier's\n")):
            with open(os.path.join(level_home, ".stage-e", "kit", extra_file), "w",
                      encoding="utf-8") as fh:
                fh.write(text)
        c, f = machine_ctx(level_root, home=level_home)
        res, exc = attempt(lambda: quiet(lambda: step_preflight(c, False)))
        ok("preflight: files the notifier does not run may differ — a doc-only merge never blocks",
           exc is None and res[0][0] is True and "byte" in res[0][1], repr(exc or res))
        if os.geteuid() != 0:                     # root reads a mode-000 file regardless
            locked_root = os.path.join(tmp_root, "clone-unreadable")
            locked_home = new_home(locked_root)
            locked = os.path.join(locked_home, ".stage-e", "kit", "scripts", "pr_conflict.py")
            os.chmod(locked, 0)
            c, f = machine_ctx(locked_root, home=locked_home)
            try:
                _v, exc = attempt(lambda: quiet(lambda: step_preflight(c, False)))
            finally:
                os.chmod(locked, 0o644)
            ok("preflight: a clone file the role account cannot read FAILS, naming it — the job "
               "could not import it either",
               isinstance(exc, SetupError) and "scripts/pr_conflict.py" in str(exc)
               and "cannot read" in str(exc), repr(exc))
        absent_root = os.path.join(tmp_root, "clone-missing-file")
        absent_home = new_home(absent_root)
        os.remove(os.path.join(absent_home, ".stage-e", "kit", "scripts", "pipeline_labels.py"))
        c, f = machine_ctx(absent_root, home=absent_home)
        _v, exc = attempt(lambda: quiet(lambda: step_preflight(c, False)))
        ok("preflight: a clone missing a file the notifier runs still FAILS, naming it",
           isinstance(exc, SetupError) and "lacks scripts/pipeline_labels.py" in str(exc)
           and "byte for byte" not in str(exc), repr(exc))
        tools_root = os.path.join(tmp_root, "clone-no-hasher")
        tools_home = new_home(tools_root)
        c, f = machine_ctx(tools_root, home=tools_home)
        f.shell_path = os.path.join(tools_root, "empty-path")
        os.makedirs(f.shell_path)
        _v, exc = attempt(lambda: quiet(lambda: step_preflight(c, False)))
        ok("preflight: a clone it could not hash is NOT MEASURED — never passed, never a mismatch",
           isinstance(exc, Unknown) and "could not hash" in exc.what
           and "differ" not in exc.what, repr(exc))

        # ── 16j. KIT-187c: a pass the cap held back is named as the cap, still FAILED ──
        cap_many = "2 events over the per-pass cap were not sent this pass; they go on the next"
        cap_one = "1 event over the per-pass cap was not sent this pass; it goes on the next"
        land_words = "a ping or a label did not land"
        for name, counts, cap_words in (
                ("only the cap held events back", {"capped": 2, "declined": 2}, cap_many),
                ("only the cap held one event back", {"capped": 1, "declined": 1}, cap_one),
                ("the cap AND a failed send", {"capped": 2, "declined": 3}, None),
                ("an older notifier's heartbeat, with no `capped`", {"declined": 2}, None),
                ("a `capped` that is not a count", {"capped": True, "declined": 1}, None),
                ("counts that name nothing", {"capped": 0, "declined": 0}, None)):
            real_pass(home, exit_code=3, summary="sent 25, labelled 25, declined %d"
                      % counts["declined"], **counts)
            c, f = settled()
            code, out = quiet(lambda: cmd_verify(c))
            captured.append(out)
            ok("enable: a real exit 3 — %s — stays FAILED, %s" % (
                name, "and names the cap" if cap_words else "and says a ping or label did not land"),
               rows_of(run_steps_rows(c)).get("enable") == FAILED and code == EX_FAILED
               and (cap_words in out if cap_words else "over the per-pass cap" not in out)
               and (land_words in out) == (not cap_words),
               out[-900:])

        # ── 16k. the rows that send a person to look for themselves name card CK-N5 ─────
        for name, prepare in (("a stale heartbeat", lambda: real_pass(home, ago=10 ** 6)),
                              ("no heartbeat at all", lambda: os.remove(beat_file))):
            prepare()
            c, f = settled()
            code, out = quiet(lambda: cmd_verify(c))
            captured.append(out)
            ok("enable: %s — the remedy names card CK-N5, filled in" % name,
               rows_of(run_steps_rows(c)).get("enable") == UNKNOWN
               and "the commands, filled in:  python3 %s card CK-N5" % _self_path() in out,
               out[-900:])
        real_pass(home)

        # ── 16l. the clone's hashes: a digest that is not one is NOT MEASURED, twice over ──
        hashed, exc = attempt(lambda: parse_clone_hashes(
            "sha256 %s a.py\nsha256 %s b.py\nsha256 c.py\nmissing d.py\nnohash e.py\n"
            "unreadable f.py\nwhatever g.py" % ("0" * 64, "short")))
        ok("clone hashes: only a 64-hex digest counts; any other line leaves the file unmeasured",
           hashed == {"a.py": ("sha256", "0" * 64), "d.py": ("missing", None),
                      "e.py": ("nohash", None), "f.py": ("unreadable", None)}, repr(exc or hashed))
        # A hashing tool that answers with something that is not a digest: the shell says
        # `nohash` itself, before the parser ever sees the line.
        liar = os.path.join(tmp_root, "lying-hasher")
        os.makedirs(liar)
        for tool in ("shasum", "sha256sum"):
            with open(os.path.join(liar, tool), "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\necho 'abc  -'\n")
            os.chmod(os.path.join(liar, tool), 0o755)
        for tool in ("uname", "cut"):
            found = shutil.which(tool)
            if found:
                os.symlink(found, os.path.join(liar, tool))
        lied, exc = attempt(lambda: subprocess.run(
            ["/bin/sh", "-c", CLONE_HASH_SH.replace("@DIR@", _q(os.path.join(home, ".stage-e",
                                                                        "kit", "scripts")))
             .replace("@FILES@", " ".join(REQUIRED_SCRIPTS))],
            capture_output=True, text=True, timeout=60, env={"PATH": liar}))
        ok("clone hashes: a tool that prints no 64-character digest reads `nohash` in the shell",
           lied is not None
           and lied.stdout.split("\n")[:-1] == ["nohash " + s for s in REQUIRED_SCRIPTS],
           repr(exc or (lied.stdout, lied.stderr)))
        gone_root = os.path.join(tmp_root, "checkout-missing-file")
        gone_home = new_home(gone_root)
        os.remove(os.path.join(checkout_of(gone_home), "gh_fallback.py"))
        c, f = machine_ctx(gone_root, home=gone_home)
        _v, exc = attempt(lambda: quiet(lambda: step_preflight(c, False)))
        # …and never ALSO claims the byte-for-byte match it could not make (finding 70, a2).
        ok("preflight: a file THIS checkout cannot read leaves the comparison NOT MEASURED",
           isinstance(exc, Unknown) and "scripts/gh_fallback.py in this checkout" in exc.what
           and "byte for byte" not in exc.what, repr(exc))

        # ── 16m. the KIT-198 review round: each finding it closes, pinned ────────────────
        me = _self_path()
        code, out5 = quiet(lambda: main(["card", "CK-N5", "--conf", health_conf]))
        captured.append(out5)
        good5 = [l for l in out5.splitlines() if l.startswith("GOOD:")]
        # A rehearsal writes the same heartbeat file, fresh and exit 0. `enable` grades it NOT
        # MEASURED; a card that read only `at` and `exit` called it alive (finding 56).
        ok("card CK-N5: its Good lines require `dry` false, as `enable` does — a rehearsal is "
           "not a pass of the loaded job",
           "Good: `dry` is false" in out5 and "rehearsal" in out5
           and good5 and "`dry` false" in good5[0], out5[-2500:])
        # A stamp from the future is fresh forever by an `under N s old` test (finding 64).
        ok("card CK-N5: …and a heartbeat dated in the future is not fresh",
           "not in the future" in out5.partition("Good: `dry`")[2].partition("2. ")[0]
           and good5 and "not in the future" in good5[0], out5[-2500:])
        # The clone check hashes the checkout preflight compares — this installer's own
        # scripts, by full path — not `./scripts` wherever the person stands (finding 63).
        clone5 = [l for l in out5.splitlines() if "shasum -a 256" in l]
        ok("card CK-N5: the clone check hashes THIS installer's checkout, by full path",
           clone5 and ("( cd %s && shasum -a 256 " % shlex.quote(HERE)) in clone5[0],
           repr(clone5))
        # …and its `verify` is this installer as reached from where the card was printed,
        # which from anywhere but the checkout root is not `scripts/…`.
        elsewhere_dir = os.path.join(tmp_root, "somewhere-else")
        os.makedirs(elsewhere_dir)
        here_before = os.getcwd()
        os.chdir(elsewhere_dir)
        try:
            far = _self_path()
            code, outx = quiet(lambda: main(["card", "CK-N5", "--conf", health_conf]))
        finally:
            os.chdir(here_before)
        ok("card CK-N5: printed from another directory, its commands run this installer by the "
           "path that reaches it from there",
           far != "scripts/pipeline_notifier_setup.py"
           and ("python3 %s verify --conf %s" % (far, shlex.quote(health_conf))) in outx,
           outx[-1800:])
        # Decision 1 of the round: a pause, seen from a Stage E install that watches the
        # notifier, and said without claiming that watch exists on every install (finding 65).
        ok("card CK-N5: a pause, if your Stage E install watches the notifier, is reported "
           "there as stopped, a Stage E run during it leaves it unwatched, and resuming "
           "ends with a Stage E run",
           "if your Stage E install watches the notifier" in out5
           and "reports the paused notifier as" in out5 and "unwatched" in out5
           and "run the Stage E" in out5 and "installer again" in out5
           and "needs no Stage E run" not in out5, out5[-2500:])

        # CK-N3 is the card `run` and `verify` send a paused job to. A job paused with
        # `disable` will not load until it is enabled, and waiting does not change that
        # (findings 57, 61, 68).
        code, out3 = quiet(lambda: main(["card", "CK-N3", "--conf", health_conf]))
        captured.append(out3)
        lines3 = [l.strip() for l in out3.splitlines()]
        loads3 = [i for i, l in enumerate(lines3) if l.startswith("sudo launchctl bootstrap ")]
        ok("card CK-N3: every load is preceded by the enable line — harmless on a job never "
           "disabled, and the only thing that loads one paused with `disable`",
           code == EX_OK and len(loads3) == 2
           and all(lines3[i - 1] == "sudo launchctl enable system/com.example.notifier"
                   for i in loads3), out3[-2000:])
        io_advice = out3.partition("Input/output error")[2].partition("launchctl bootout")[0]
        ok("card CK-N3: `Input/output error` is not only timing — a job paused with `disable` "
           "is named as its other cause, in the advice itself",
           "paused with" in io_advice and "`disable`" in io_advice, out3[-2000:])
        c, f = settled()
        f.loaded = False
        _v, exc = attempt(lambda: quiet(lambda: step_enable(c, False)))
        ok("enable: a job that is not loaded says a `disable` pause reads the same, and that "
           "CK-N3 loads either",
           isinstance(exc, Blocked) and exc.card_id == "CK-N3" and "disable" in (exc.extra or ""),
           repr(exc))

        # A heartbeat dated in the future (finding 64). A minute ahead is clock skew.
        real_pass(home, ago=-10 ** 6)
        c, f = settled()
        code, outf = quiet(lambda: cmd_verify(c))
        captured.append(outf)
        ok("enable: a heartbeat dated in the future is NOT MEASURED, never a fresh pass",
           rows_of(run_steps_rows(c)).get("enable") == UNKNOWN and "IN THE FUTURE" in outf
           and "No drift" not in outf, outf[-900:])
        real_pass(home, ago=-60)
        c, f = settled()
        code, outf = quiet(lambda: cmd_verify(c))
        ok("enable: …but a stamp a minute ahead, inside the clock-skew allowance, is a pass",
           rows_of(run_steps_rows(c)).get("enable") == ALREADY_DONE, outf[-900:])
        real_pass(home)

        # A conf that LOADED and was rejected is not an absent one (finding 58).
        rejected_conf = os.path.join(tmp_root, "rejected.conf")
        with open(rejected_conf, "w", encoding="utf-8") as fh:
            fh.write(good_text + "INTERVAL_SECONDS=30\n")
        code, outr = quiet(lambda: main(["card", "CK-N5", "--conf", rejected_conf]))
        ok("card: a conf that loaded and was rejected is named as rejected, with its problem — "
           "never 'no notifier.conf loaded' over the example values",
           "no notifier.conf loaded" not in outr and "RUN_TIMEOUT_SECONDS" in outr
           and "EXAMPLE" in outr, outr[:1200])

        # Every command it prints repeats the --conf and --state this run was given: a remedy
        # that drops them runs against notifier.conf and the default ledger (findings 58, 62).
        FL = " --conf 'alt dir/n.conf' --state /tmp/alt-state"
        flags_v, exc = attempt(lambda: (invocation_flags(DEFAULT_CONF, DEFAULT_STATE_HOME),
                                        invocation_flags("alt dir/n.conf", "/tmp/alt-state")))
        ok("flags: a non-default --conf and --state are repeated, quoted; the defaults add nothing",
           flags_v == ("", FL), repr(exc or flags_v))
        made, exc = attempt(lambda: make_ctx(
            build_parser().parse_args(["verify", "--conf", "alt dir/n.conf",
                                       "--state", "/tmp/alt-state"]),
            good_conf(), State(os.path.join(tmp_root, "made-ledger"))))
        ok("flags: the context `main` builds carries them",
           exc is None and getattr(made, "flags", None) == FL, repr(exc or made))
        c, f = settled(env={})
        c.flags = FL
        code, outv = quiet(lambda: cmd_verify(c))
        captured.append(outv)
        ok("flags: verify's key hand-off repeats them",
           '"$STAGE_E_LINEAR_API_KEY" python3 %s verify%s\n' % (me, FL) in outv, outv[-1500:])
        ok("flags: the handover's CK-N5 command repeats them",
           ("python3 %s card CK-N5%s" % (me, FL)) in [l.strip() for l in outv.splitlines()],
           outv[-1500:])
        ok("flags: verify's closing command repeats them",
           "moves it forward:  python3 %s run%s" % (me, FL) in outv, outv[-600:])
        flag_ledger = State(os.path.join(tmp_root, "flags-ledger"))
        flag_ledger.attest(A_PRIVATE, "pq", "n", channel_id="C0SYNTHETIC1")
        c, f = machine_ctx(os.path.join(tmp_root, "flags-dry"), env={}, dry_run=True,
                           state=flag_ledger)
        c.flags = FL
        code, outd = quiet(lambda: cmd_run(c, dry_run=True))
        captured.append(outd)
        ok("flags: a dry run's key hand-off repeats them",
           '"$STAGE_E_LINEAR_API_KEY" python3 %s run --dry-run%s\n' % (me, FL) in outd,
           outd[-1500:])
        ok("flags: a dry run's closing command repeats them",
           ("    python3 %s run --dry-run%s" % (me, FL)) in outd.splitlines(), outd[-600:])
        run_root = os.path.join(tmp_root, "flags-run")
        c, f = machine_ctx(run_root)
        c.flags = FL
        code, outb = quiet(lambda: cmd_run(c, dry_run=False))
        captured.append(outb)
        ok("flags: `run`'s resume line repeats them",
           code == EX_BLOCKED and ("    python3 %s run%s" % (me, FL)) in outb.splitlines(),
           outb[-900:])
        ok("flags: …and so does the sign-off command on the card it stops at",
           "python3 %s attest A-PRIVATE-CHANNEL%s" % (me, FL) in outb, outb[-1800:])
        code, outs = quiet(lambda: main(["status", "--state", os.path.join(run_root, "ledger")]))
        ok("flags: `status` repeats the --state it was given in the command it prints",
           "python3 %s card CK-N1 --state %s" % (me, shlex.quote(os.path.join(run_root, "ledger")))
           in outs, outs[-600:])
        c, f = settled()
        f.loaded = False
        c.flags = FL
        code, outp = quiet(lambda: cmd_verify(c))
        ok("flags: verify's pointer to the card a step waits on repeats them",
           ("python3 %s card CK-N3%s" % (me, FL)) in [l.strip() for l in outp.splitlines()],
           outp[-900:])
        for name, prepare, needle in (
                ("a stale heartbeat", lambda: real_pass(home, ago=10 ** 6),
                 "the commands, filled in:  python3 %s card CK-N5%s" % (me, FL)),
                ("no heartbeat at all", lambda: os.remove(beat_file),
                 "the commands, filled in:  python3 %s card CK-N5%s" % (me, FL)),
                ("a rehearsal's heartbeat", lambda: real_pass(home, dry=True),
                 "    python3 %s verify%s" % (me, FL))):
            prepare()
            c, f = settled()
            c.flags = FL
            code, outn = quiet(lambda: cmd_verify(c))
            ok("flags: the remedy for %s repeats them" % name, needle in outn, outn[-900:])
        real_pass(home)
        resumes = []

        class _ResumeSudo(object):
            held = False

            def acquire(self, why, resume):
                resumes.append(resume)
                return True

        c, f = machine_ctx(os.path.join(tmp_root, "flags-sudo"))
        c.sudo, c.flags = _ResumeSudo(), FL
        acquire_privilege(c, "run", True)
        ok("flags: the password prompt's own retry line repeats them",
           resumes == ["run --dry-run" + FL], repr(resumes))

        # The scrub in each exit-3 branch is the step's OWN, before its 400-character cut:
        # run_steps scrubs again, but a caller that did not would print a held value whole
        # (finding 70, a3 and a5). Called directly, so only the step's scrub stands.
        held_value = "held-" + "Q7" * 20
        for name, counts, words in (("the cap's words", {"capped": 2, "declined": 2},
                                     "over the per-pass cap"),
                                    ("a failed send's words", {"declined": 2}, "did not land")):
            real_pass(home, exit_code=3, summary="sent 25, labelled 25, declined 2 | "
                      + held_value, **counts)
            c, f = settled()
            c.held.append(held_value)
            _v, exc = attempt(lambda: quiet(lambda: step_enable(c, False)))
            ok("enable: %s scrub a held value out of the summary themselves" % name,
               isinstance(exc, SetupError) and held_value[:12] not in str(exc)
               and words in str(exc), scrub(repr(exc), (held_value,))[:600])
        real_pass(home)

        # The role shell said NOTHING about one file: unmeasured, never a missing file (a1).
        silent_root = os.path.join(tmp_root, "clone-silent-file")
        silent_home = new_home(silent_root)
        c, f = machine_ctx(silent_root, home=silent_home)
        f.stdout_filter = lambda script, text: (
            "".join(l for l in text.splitlines(True) if not l.rstrip("\n").endswith(" pr_conflict.py"))
            if "sha256" in script else text)
        _v, exc = attempt(lambda: quiet(lambda: step_preflight(c, False)))
        ok("preflight: a clone file the role shell said nothing about is NOT MEASURED, never "
           "a missing file",
           isinstance(exc, Unknown) and "could not hash" in exc.what
           and "pr_conflict.py" in exc.what and "lacks" not in exc.what, repr(exc))

        # The env file is shared. A line grep calls BINARY is still a line, and the notifier's
        # store keeps it, like the Stage E installer's (index 7, KIT-171's twin).
        nul_root = os.path.join(tmp_root, "typed-nul")
        os.makedirs(nul_root)
        nul_home = new_home(nul_root, with_token=False, extra_lines=("OTHER_NAME=kept",))
        env_nul = os.path.join(nul_home, ".stage-e", "env")
        with open(env_nul, "ab") as fh:
            fh.write(b"BLOB=a\x00b\n")
        c, f = machine_ctx(nul_root, home=nul_home, tty=True, reader=lambda _p: token)
        _v, exc = attempt(lambda: quiet(lambda: step_credentials(c, True)))
        with open(env_nul, "rb") as fh:
            raw_nul = fh.read()
        ok("credentials: storing the token keeps a line holding a NUL byte and every other "
           "line — grep's 'Binary file … matches' never becomes the file",
           exc is None and b"Binary file" not in raw_nul and b"\nBLOB=a\x00b\n" in raw_nul
           and ("STAGE_E_LINEAR_API_KEY=" + key).encode() in raw_nul
           and ("GH_TOKEN=" + gh).encode() in raw_nul and b"OTHER_NAME=kept\n" in raw_nul
           and raw_nul.count(b"NOTIFIER_SLACK_BOT_TOKEN=") == 1,
           scrub("%r %s" % (exc, raw_nul.decode("utf-8", "replace")), (token, key, gh))[:600])
        dir_home = os.path.join(tmp_root, "env-is-a-directory")
        os.makedirs(os.path.join(dir_home, ".stage-e", "env"))
        wrote, exc = attempt(lambda: subprocess.run(
            ["/bin/sh", "-c", _cred_script(CRED_WRITE_SH, good_conf())], input=token + "\n",
            capture_output=True, text=True, timeout=60,
            env={"HOME": dir_home, "PATH": "/usr/bin:/bin"}))
        ok("credentials: a DIRECTORY at the env file's path is refused (exit 5) and left empty — "
           "`mv` would file the token inside it and call that stored",
           wrote is not None and wrote.returncode == 5
           and os.listdir(os.path.join(dir_home, ".stage-e", "env")) == [],
           repr(exc or (wrote.returncode, os.listdir(os.path.join(dir_home, ".stage-e", "env")))))
        saved_write = globals()["CRED_WRITE_SH"]
        globals()["CRED_WRITE_SH"] = ('umask 077; f=@ENV@; IFS= read -r v || exit 7; '
                                      'printf "%s=%s\\n" "@CHAT@" "$v" > "$f"; chmod 600 "$f"')
        try:
            wipe_root = os.path.join(tmp_root, "typed-wipe")
            os.makedirs(wipe_root)
            c, f = machine_ctx(wipe_root, home=new_home(wipe_root, with_token=False), tty=True,
                               reader=lambda _p: token)
            _v, exc = attempt(lambda: quiet(lambda: step_credentials(c, True)))
        finally:
            globals()["CRED_WRITE_SH"] = saved_write
        ok("credentials: a store that lost the tracker key's line is a failure, never "
           "'every other line kept'",
           isinstance(exc, SetupError) and "STAGE_E_LINEAR_API_KEY" in str(exc)
           and "every other line kept" not in str(exc), repr(exc))

        # ── 16b. KIT-568: PAGE_IMAGES=yes asks Slack whether the token holds files:write ──────
        fakebin = os.path.join(tmp_root, "fake-curl-bin")
        os.makedirs(fakebin)
        with open(os.path.join(fakebin, "curl"), "w", encoding="utf-8") as fh:
            fh.write('#!/bin/sh\nprintf "%s\\n" "$*" > "$HOME/.curl-argv"\ncat > "$HOME/.curl-stdin"\n'
                     'a=$(cat "$HOME/.curl-answer" 2>/dev/null)\n'
                     'case "$a" in fail) exit 7;; none) printf "HTTP/1.1 200 OK\\r\\n\\r\\n";; '
                     '*) printf "HTTP/1.1 200 OK\\r\\nX-OAuth-Scopes: %s\\r\\n\\r\\n" "$a";; esac\n')
        os.chmod(os.path.join(fakebin, "curl"), 0o755)

        def scope_case(name, answer, conf_extra="PAGE_IMAGES=yes\n"):
            root = os.path.join(tmp_root, "scope-" + name)
            os.makedirs(root)
            c, f = machine_ctx(root, conf=good_conf(conf_extra))
            f.shell_path = fakebin + ":/usr/bin:/bin"
            if answer is not None:
                with open(os.path.join(f.home, ".curl-answer"), "w", encoding="utf-8") as fh:
                    fh.write(answer)
            value, exc = attempt(lambda: quiet(lambda: step_credentials(c, False)))
            seen = {}
            for part in (".curl-argv", ".curl-stdin"):
                path = os.path.join(f.home, part)
                seen[part] = open(path, encoding="utf-8").read() if os.path.exists(path) else None
            return value, exc, seen, f

        value, exc, seen, f = scope_case("off", "chat:write", conf_extra="")
        ok("page images: off (the default) asks Slack nothing and needs no files:write",
           exc is None and seen[".curl-argv"] is None
           and not any("auth.test" in s for s in f.role_scripts)
           and "files:write" not in json.dumps(value), repr((value, exc)))
        value, exc, seen, f = scope_case("granted", "chat:write,im:write,files:write")
        ok("page images: on, and Slack says files:write is held — the row passes and says so; the "
           "token went to curl on stdin, never in its argv",
           exc is None and any("holds files:write" in n for n in (value[0][2] if value else []))
           and token not in (seen[".curl-argv"] or "") and "auth.test" in (seen[".curl-argv"] or "")
           and ("Authorization: Bearer " + token) in (seen[".curl-stdin"] or ""),
           scrub(repr((value, exc, seen[".curl-argv"])), (token,)))
        value, exc, seen, f = scope_case("missing", "chat:write,im:write")
        ok("page images: on, and the token lacks files:write — blocked on CK-N6, naming what it holds",
           isinstance(exc, Blocked) and exc.card_id == "CK-N6" and "not files:write" in exc.extra
           and "chat:write, im:write" in exc.extra, repr(exc))
        for name, answer, said in (("unreachable", "fail", "could not be asked"),
                                   ("no-scopes", "none", "named no scopes")):
            value, exc, seen, f = scope_case(name, answer)
            ok("page images: on, and %s — NOT MEASURED, never read as granted" % name.replace("-", " "),
               isinstance(exc, Unknown) and said in exc.what, repr(exc))
        root = os.path.join(tmp_root, "scope-no-token")
        os.makedirs(root)
        c, f = machine_ctx(root, conf=good_conf("PAGE_IMAGES=yes\n"), home=new_home(root, with_token=False))
        f.shell_path = fakebin + ":/usr/bin:/bin"
        _v, exc = attempt(lambda: quiet(lambda: page_images_scope(c)))
        ok("page images: with no token in the env file the probe says so, and Slack is not called",
           isinstance(exc, Unknown) and "no-token" in exc.what
           and not os.path.exists(os.path.join(f.home, ".curl-argv")), repr(exc))
        composed_on = compose_config(good_conf("PAGE_IMAGES=yes\n"), {}, ["self"])
        composed_off = compose_config(good_conf(), {}, ["self"])
        ok("page images: composed as page_images: true only when PAGE_IMAGES=yes",
           composed_on.get("page_images") is True and "page_images" not in composed_off,
           repr((composed_on.get("page_images"), "page_images" in composed_off)))
        values, errs = parse_conf(good_text + "PAGE_IMAGES=maybe\n")
        ok("page images: PAGE_IMAGES must be yes or no",
           any("PAGE_IMAGES must be yes or no" in e for e in errs + validate_conf(values, person)[1]),
           repr(errs))
        n6_conf = os.path.join(tmp_root, "n6.conf")
        with open(n6_conf, "w", encoding="utf-8") as fh:
            fh.write(good_text + "PAGE_IMAGES=yes\n")
        code, out = quiet(lambda: main(["card", "CK-N6", "--conf", n6_conf]))
        ok("page images: card CK-N6 names files:write and the app to add it to, with nothing left unfilled",
           "files:write" in out and "the notifier's own app (card CK-N1)" in out and "${" not in out,
           out[:600])

        # ── 18. KIT-850: `check` and `apply` — rows for a program, answers through a pipe, the
        #        first-pass ceiling, and a job that is off cannot start at the next boot ───────
        saved_pause, saved_max = se._pause, ANSWERS_MAX_BYTES
        se._pause = lambda _seconds: None
        try:
            _kit850(locals_for_850={
                "ok": ok, "quiet": quiet, "attempt": attempt, "tmp_root": tmp_root,
                "new_home": new_home, "machine_ctx": machine_ctx, "real_pass": real_pass,
                "rows_of": rows_of, "good_conf": good_conf, "good_text": good_text,
                "token": token, "key": key, "with_env": with_env, "FakeTracker": FakeTracker})
        finally:
            se._pause = saved_pause
            globals()["ANSWERS_MAX_BYTES"] = saved_max

        # ── 17. what this file can never do, read from its own source ──────────────────
        with open(os.path.abspath(__file__), encoding="utf-8") as fh:
            source = fh.read()
        head, _sep, rest = source.partition("\ndef selftest():")
        body_only = head + "\ndef build_parser():" + rest.partition("\ndef build_parser():")[2]
        banned = ["pr " + "merge", "--app" + "rove", "APP" + "ROVE", "enable-auto-" + "merge",
                  "--au" + "to", "merge" + "PullRequest", "--add-" + "label", "--remove-" + "label",
                  "issue" + "AddLabel", "issueLabel" + "Create", "added" + "LabelIds", "label" + "Ids",
                  "issue" + "Update", "state" + "Id", "comment" + "Create", "issue" + "Create",
                  "muta" + "tion"]
        for token_ in banned:
            ok("source: never names %r" % token_, token_ not in body_only)
        tree = ast.parse(body_only)

        def loads_a_job(n):
            return isinstance(n, ast.List) and any(
                isinstance(e, ast.Constant) and e.value == "boot" + "strap" for e in n.elts)
        funcs = dict((n.name, n) for n in tree.body if isinstance(n, ast.FunctionDef))

        def callers(name):
            return sorted(f for f, node in funcs.items() for n in ast.walk(node)
                          if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                          and n.func.id == name)
        lists = [n for n in ast.walk(tree) if loads_a_job(n)]
        ok("source: ONE command list loads a job, inside `_bootstrap` (KIT-850)",
           len(lists) == 1 and "_bootstrap" in funcs
           and [n for n in ast.walk(funcs["_bootstrap"]) if loads_a_job(n)] == lists, len(lists))
        ok("source: `_bootstrap` is reached only through `load_job`, and `load_job` only from the "
           "first switch-on and the reload",
           (callers("_bootstrap"), callers("load_job")) == (["load_job"],
                                                            ["first_switch_on", "step_enable"]),
           (callers("_bootstrap"), callers("load_job")))
        queries = [v for k, v in vars(TrackerReader).items() if k.startswith("Q_")]
        ok("source: every tracker document is a read query",
           queries and all(re.match(r"^\s*query\s", q) for q in queries))
    except Exception:                                             # noqa: BLE001
        # A case that raised is a failure of this battery, and it must still print its count
        # line: a traceback in place of `N checks, M failed` is the silent shape §13 forbids.
        import traceback
        ok("the battery ran to its end without an escaped exception", False,
           scrub(traceback.format_exc()[-1500:], (token, key)))
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    failed = [c for c in checks if not c[0]]
    for passed, name, detail in checks:
        if not passed:
            sys.stderr.write("FAIL  %s\n      %s\n" % (name, str(detail)[:2000]))
    print("%d checks, %d failed" % (len(checks), len(failed)))
    return EX_OK if not failed else EX_FAILED


def _kit850(locals_for_850):
    """Section 18 of the battery (KIT-850): `check` and `apply`. Every launchd answer is the fake
    machine's, every role-account command runs through a real /bin/sh in a temporary home, and
    no real sudo or launchctl is ever called: the administrator session is a stand-in."""
    import contextlib
    import io
    g = locals_for_850
    ok, quiet, attempt, tmp_root = g["ok"], g["quiet"], g["attempt"], g["tmp_root"]
    new_home, machine_ctx, real_pass = g["new_home"], g["machine_ctx"], g["real_pass"]
    rows_of, good_conf, good_text = g["rows_of"], g["good_conf"], g["good_text"]
    token, key, with_env = g["token"], g["key"], g["with_env"]
    label = "com.example.notifier"
    root = os.path.join(tmp_root, "kit850")
    os.makedirs(root)
    # An obviously fake token that arrives on standard input, built at run time so no file holds
    # a credential shape. It must never reach stdout, stderr, the ledger or any argv.
    piped = "xo" + "xb-" + "1111111111-FAKEPIPEDTOKENNOTREAL"

    def split_quiet(fn):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            value = fn()
        return value, out.getvalue(), err.getvalue()

    def never(what):
        def boom(*_a, **_k):
            raise AssertionError("it asked for " + what)
        return boom

    def pipe_of(text):
        rfd, wfd = os.pipe()
        os.write(wfd, text.encode("utf-8"))
        os.close(wfd)
        return os.fdopen(rfd, "r", encoding="utf-8")

    def answers(**over):
        doc = {"schema": ANSWERS_SCHEMA, "consent": "yes"}
        doc.update(over)
        return json.dumps(doc)

    def place(name, would=0, rc=0, with_token=True, conf_extra=""):
        """A role home whose notifier rehearsal sends `would` messages and exits `rc`, a conf
        file, and a ledger with the private channel signed: everything up to `enable` holds."""
        base = os.path.join(root, name)
        os.makedirs(base)
        home = new_home(base, with_token=with_token)
        with open(os.path.join(home, ".fake-would"), "w", encoding="utf-8") as fh:
            fh.write(str(would))
        if rc:
            with open(os.path.join(home, ".fake-exit"), "w", encoding="utf-8") as fh:
                fh.write(str(rc))
        conf_path = os.path.join(base, "notifier.conf")
        with open(conf_path, "w", encoding="utf-8") as fh:
            fh.write(good_text + conf_extra)
        ledger = os.path.join(base, "ledger")
        quiet(lambda: cmd_attest(State(ledger), A_PRIVATE, "pq", "private; a second account "
                                 "could not join", conf=good_conf(conf_extra), env={}))
        return base, home, conf_path, ledger

    def ctx_for(base, home, conf, ledger, ceiling=5, live=True, env=None):
        c, f = machine_ctx(base, conf=conf, home=home, state=State(ledger), env=env,
                           reader=never("the token at a hidden prompt"))
        c.sudo = SudoOnce(validate=never("the Mac password"), refresh=lambda: 0,
                          probe=lambda: 0 if live else 1)
        c.ceiling = ceiling
        c.ceiling_why = None if ceiling is not None else "the parts list could not be read"
        f.run_at_load = lambda: real_pass(home, ago=0)
        return c, f

    def launchctl(f, verb):
        return [a for a in f.sudo_argv if a[:3] == ["sudo", "launchctl", verb]]

    def place_ctx(name, conf_extra="", **kw):
        ceiling = kw.pop("ceiling", 5)
        base, home, _conf, ledger = place(name, conf_extra=conf_extra, **kw)
        c, f = ctx_for(base, home, good_conf(conf_extra), ledger, ceiling=ceiling)
        return c, f, home, ledger

    # ── R4. THE CEILING: at or below it the job is switched on, above it left off ──────────
    c, f, home, ledger = place_ctx("at", would=2)
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c))
    got = rows_of(rows)
    seq = [a[2] for a in f.sudo_argv if a[:2] == ["sudo", "launchctl"]
           and a[2] in ("disable", "enable", "bootstrap")]
    ok("apply: at or below the ceiling (2 messages, ceiling 5) it enables and loads the job "
       "itself, after disabling the file it wrote, and waits for its first real pass",
       got.get("enable") == DONE and f.loaded and f.disabled.get(label) is False
       and seq == ["disable", "enable", "bootstrap"] and c.first_pass == (2, 0)
       and "switched it on" in out + err and c.left_off is None and c.sudo.acquisitions == 0,
       "%s %s %s\n%s" % (got, seq, c.first_pass, (out + err)[-1500:]))
    ok("apply: it then stops at the first-ping card, named and not printed, and asks nothing",
       code == EX_BLOCKED and got.get("first-ping") == BLOCKED and c.row_cards.get("first-ping")
       == "CK-N4" and "WHAT TO DO" not in out + err and "card CK-N4" in out + err,
       "%s %s\n%s" % (code, got, (out + err)[-900:]))
    with open(os.path.join(ledger, "state.json"), encoding="utf-8") as fh:
        led = json.load(fh)
    ok("apply: the switch-on is recorded, so a later unload reads as a pause",
       (led.get("notes") or {}).get(NOTE_SWITCHED_ON, {}).get("by") == "apply"
       and led["steps"]["enable"]["outcome"] == DONE
       and led.get("recorded_by", {}).get("command") == "apply", led.get("notes"))

    c, f, _h, _l = place_ctx("edge", would=5)
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c))
    ok("apply: exactly at the ceiling (5 of 5) is switched on — the ceiling is a most, not a less",
       rows_of(rows).get("enable") == DONE and f.loaded and launchctl(f, "bootstrap"),
       "%s\n%s" % (rows_of(rows), (out + err)[-900:]))

    c, f, _h, _l = place_ctx("above", would=7)
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c))
    doc = rows_document("apply", code, rows, c)
    enable_row = [r for r in doc["rows"] if r["step"] == "enable"]
    ok("apply: above the ceiling (7 of 5) the job is installed, left off and disabled, never "
       "loaded, and one line says why",
       code == EX_BLOCKED and enable_row and enable_row[0]["outcome"] == BLOCKED
       and enable_row[0]["card"] == "CK-N3" and not launchctl(f, "bootstrap") and not f.loaded
       and f.disabled.get(label) is True
       and doc["left_off"] == "left off: its first pass would send 7 messages, above its ceiling of 5"
       and doc["first_pass"] == 7 and doc["ceiling"] == 5,
       "%s\n%s" % (json.dumps(doc)[:900], (out + err)[-900:]))
    ok("apply: the left-off line is one line, and the row's detail starts with it",
       "\n" not in doc["left_off"] and enable_row[0]["detail"].startswith(doc["left_off"]),
       enable_row[0]["detail"] if enable_row else "")

    c, f, _h, _l = place_ctx("declined", would=1, rc=3)
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c))
    ok("apply: a rehearsal that declined something (exit 3) leaves it off: its count is not known",
       rows_of(rows).get("enable") == BLOCKED and not launchctl(f, "bootstrap")
       and "declined something" in (c.left_off or "") and f.disabled.get(label) is True,
       "%s %s" % (rows_of(rows), c.left_off))

    c, f, _h, _l = place_ctx("noceiling", would=0, ceiling=None)
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c))
    ok("apply: no ceiling it can read is never 'no limit': left off, disabled, NOT MEASURED",
       code == EX_UNKNOWN and rows_of(rows).get("enable") == UNKNOWN
       and not launchctl(f, "bootstrap") and f.disabled.get(label) is True,
       "%s %s\n%s" % (code, rows_of(rows), (out + err)[-600:]))

    # ── R1. `check`: changes nothing, records nothing, asks nothing, prints rows ────────────
    base, home, conf_path, ledger = place("check", would=2)
    made = []

    def make_for(home_, live=True, env=None, ceiling_from_list=True):
        def make(args, conf, state):
            c_, f_ = machine_ctx(os.path.dirname(home_), conf=conf, home=home_, state=state,
                                 env=env, reader=never("the token at a hidden prompt"))
            c_.sudo = SudoOnce(validate=never("the Mac password"), refresh=lambda: 0,
                               probe=lambda: 0 if live else 1)
            c_.flags = invocation_flags(args.conf, args.state)
            f_.run_at_load = lambda: real_pass(home_, ago=0)
            made.append((c_, f_))
            return c_
        return make

    def machine(argv, stdin=None, make=None):
        before = len(made)
        try:
            return split_quiet(lambda: machine_command(build_parser().parse_args(argv), stdin, make))
        finally:
            for c_, _f in made[before:]:
                c_.sudo.release()

    code, out, err = machine(["check", "--conf", conf_path, "--state", ledger],
                             make=make_for(home))
    c, f = made[-1]
    parsed, exc = attempt(lambda: json.loads(out))
    rows = dict((r["step"], r) for r in (parsed or {}).get("rows") or [])
    ok("check: stdout is ONE JSON document of rows, and every human word went to stderr",
       exc is None and out.count("\n") == 1 and parsed["schema"] == ROWS_SCHEMA
       and parsed["command"] == "check" and parsed["exit"] == code
       and [r["step"] for r in parsed["rows"]] == [s for s, _t, _f in STEPS]
       and "Notifier check" in err and "-- steps --" in err,
       "%r %s\n%s" % (exc, out[:600], err[-600:]))
    listed = first_pass_ceiling()[0]
    ok("check: a job never on says what `apply` would do — switch it on at or below the ceiling "
       "of the parts list — as work, exit 10",
       code == EX_BLOCKED and rows.get("enable", {}).get("outcome") == WOULD_CHANGE
       and isinstance(listed, int) and parsed["ceiling"] == listed
       and ("at most %d message" % listed) in rows.get("enable", {}).get("detail", ""),
       json.dumps(parsed)[:1200])
    with open(os.path.join(ledger, "state.json"), encoding="utf-8") as fh:
        steps_after = json.load(fh).get("steps") or {}
    ok("check: it changed nothing and recorded nothing — no write planned, no launchctl change, "
       "no ledger file",
       not f.writes and not [a for a in f.sudo_argv if a[:2] == ["sudo", "launchctl"]
                             and a[2] in ("disable", "enable", "bootstrap", "bootout")]
       and not os.path.exists(os.path.join(ledger, "state.json.tmp")) and steps_after == {},
       repr(f.writes)[:400])

    code, out, err = machine(["check", "--conf", conf_path, "--state", ledger],
                             make=make_for(home, live=False))
    c, f = made[-1]
    parsed, _exc = attempt(lambda: json.loads(out))
    outcomes = dict((r["step"], r["outcome"]) for r in (parsed or {}).get("rows") or [])
    ok("check: with no live administrator session it never asks for one, attempts no sudo, and "
       "its sudo rows are NOT MEASURED — exit 4, never up to date",
       code == EX_UNKNOWN and parsed and parsed["exit"] == EX_UNKNOWN and not f.sudo_argv
       and all(outcomes.get(s) == UNKNOWN for s in ("preflight", "credentials", "enable"))
       and "never asks for the password" in err,
       "%s %s %s\n%s" % (code, outcomes, f.sudo_argv[:2], err[-900:]))

    # ── R2. `apply` takes its answers through a pipe, and nothing else ───────────────────
    got_ok, why_ok = read_answers(pipe_of(answers()))
    ok("answers: a pipe carrying one answers document is read",
       why_ok is None and got_ok.get("consent") == "yes", why_ok)
    as_file = os.path.join(root, "answers.json")
    with open(as_file, "w", encoding="utf-8") as fh:
        fh.write(answers())
    with open(as_file, encoding="utf-8") as fh:
        refused_file = read_answers(fh)
    ok("answers: a FILE on standard input is refused — a session could have written it",
       refused_file[0] is None and "is a file" in (refused_file[1] or ""), refused_file)
    try:
        import pty
        master, slave = pty.openpty()
        with os.fdopen(slave, "r", encoding="utf-8") as tty_in:
            refused_tty = read_answers(tty_in)
        os.close(master)
    except (ImportError, OSError) as exc_:
        refused_tty = (None, "is a terminal (no pty here: %s)" % exc_)
    ok("answers: a TERMINAL on standard input is refused — that would make `apply` a question",
       refused_tty[0] is None and "a terminal" in (refused_tty[1] or ""), refused_tty)
    for name, text, needle in (
            ("not JSON", "consent=yes", "not one JSON document"),
            ("a list", "[]", "not a JSON object"),
            ("another schema", json.dumps({"schema": "x/1", "consent": "yes"}), "not a notifier"),
            ("an unknown key", answers(yes=True), "does not take: yes"),
            ("no consent", json.dumps({"schema": ANSWERS_SCHEMA}), "carry no consent"),
            ("a token that is no string", answers(token=5), "not a string")):
        got_bad = read_answers(pipe_of(text))
        ok("answers: %s is refused, and the reason quotes nothing it read" % name,
           got_bad[0] is None and needle in (got_bad[1] or ""), got_bad)
    globals()["ANSWERS_MAX_BYTES"] = 10
    got_big = read_answers(pipe_of(answers()))
    globals()["ANSWERS_MAX_BYTES"] = 64 * 1024
    ok("answers: more than the limit is refused", got_big[0] is None
       and "longer than" in (got_big[1] or ""), got_big)
    leaky = read_answers(pipe_of(json.dumps({"schema": ANSWERS_SCHEMA, "consent": "yes",
                                             piped: "x"})))
    ok("answers: an unknown key shaped like a token is not quoted back",
       leaky[0] is None and piped not in (leaky[1] or ""), leaky)

    # ── R3. A secret on standard input: written, and never echoed, logged or in argv ──────
    # No message waiting, so this switches on under any ceiling the parts list may say.
    base, home, conf_path, ledger = place("secret", would=0, with_token=False)
    del made[:]
    code, out, err = machine(["apply", "--conf", conf_path, "--state", ledger],
                             stdin=pipe_of(answers(token=piped)), make=make_for(home))
    c, f = made[-1]
    with open(os.path.join(home, ".stage-e", "env"), encoding="utf-8") as fh:
        env_text = fh.read()
    with open(os.path.join(ledger, "state.json"), encoding="utf-8") as fh:
        ledger_text = fh.read()
    argvs = [" ".join(a) for a in f.sudo_argv] + list(f.role_scripts) + [
        " ".join(r) for r in f.reads]
    # Every file this pass could have left anywhere — the ledger, the config, the heartbeat, a
    # log — holds no copy of it. The env file is the one place it belongs.
    kept_in = []
    for top, _dirs, names in os.walk(base):
        for name in names:
            where = os.path.join(top, name)
            if where != os.path.join(home, ".stage-e", "env"):
                with open(where, "rb") as fh:
                    if piped.encode("utf-8") in fh.read():
                        kept_in.append(where)
    parsed, _exc = attempt(lambda: json.loads(out))
    ok("secret: a token piped in with the answers is written into the role account's env file, "
       "and the install goes on to switch the job on",
       ("NOTIFIER_SLACK_BOT_TOKEN=" + piped) in env_text and parsed
       and dict((r["step"], r["outcome"]) for r in parsed["rows"]).get("credentials") == DONE
       and dict((r["step"], r["outcome"]) for r in parsed["rows"]).get("enable") == DONE,
       "%s\n%s" % (out[:900], err[-900:]))
    ok("secret: it never reaches stdout, stderr, the ledger, any other file, or any command's "
       "arguments — and a component that echoed it is withheld",
       piped not in out and piped not in err and piped not in ledger_text and not kept_in
       and not [a for a in argvs if piped in a]
       and ("\u00abredacted\u00bb" in err or "withheld" in err),
       "out %s err %s ledger %s files %s argv %s" % (
           piped in out, piped in err, piped in ledger_text, kept_in,
           [a[:80] for a in argvs if piped in a]))
    ok("secret: the runner recorded its stdin as hidden, never the value",
       [w["stdin"] for w in f.writes if "write" in w["why"] and "NOTIFIER_SLACK_BOT_TOKEN" in w["why"]]
       == ["<hidden>"], [w["why"] for w in f.writes][:6])
    ok("secret: nothing asked for it — no prompt, no Mac password — and it was said only by length",
       c.sudo.acquisitions == 0 and ("NOTIFIER_SLACK_BOT_TOKEN: %d chars" % len(piped)) in err,
       err[-600:])

    # ── R6. a "no", a refusal, and an unmeasured step are never done ──────────────────────
    base, home, conf_path, ledger = place("no", would=0)
    os.remove(os.path.join(ledger, "state.json"))
    del made[:]
    code, out, err = machine(["apply", "--conf", conf_path, "--state", ledger],
                             stdin=pipe_of(answers(consent="no")), make=make_for(home))
    parsed, _exc = attempt(lambda: json.loads(out))
    ok("no: an answer that is not yes changes nothing, records nothing, exits 10 — never done",
       code == EX_BLOCKED and not made and not os.path.exists(os.path.join(ledger, "state.json"))
       and parsed and parsed["rows"] == [] and "no consent" in (parsed["why"] or ""),
       "%s %s %s" % (code, len(made), out[:400]))
    stream = pipe_of(answers())
    code, out, err = split_quiet(lambda: with_env({"CLAUDECODE": ""}, lambda: main(
        ["apply", "--conf", conf_path, "--state", ledger], stdin=stream)))
    left = stream.read()
    stream.close()
    parsed, _exc = attempt(lambda: json.loads(out))
    ok("agent: `apply` is refused with exit 3 before its standard input or the conf is read, "
       "with the run refusal's own words, and records nothing",
       code == EX_REFUSED and left == answers() and parsed and parsed["exit"] == EX_REFUSED
       and "REFUSED" in err and "There is no override flag" in err
       and not os.path.exists(os.path.join(ledger, "state.json")),
       "%s %r %s" % (code, left[:20], err[-400:]))
    agent_env = {"CLAUDECODE": "", "STAGE_E_LINEAR_API_KEY": key}
    code, out, err = with_env({"CLAUDECODE": ""}, lambda: machine(
        ["check", "--conf", conf_path, "--state", os.path.join(base, "agent-ledger")],
        make=make_for(home, env=agent_env)))
    c, f = made[-1]
    parsed, _exc = attempt(lambda: json.loads(out))
    ok("agent: `check` is allowed under a model: it prints its rows, its sudo rows NOT MEASURED, "
       "with no sudo and no ledger",
       code == EX_UNKNOWN and parsed and parsed["exit"] == EX_UNKNOWN and not f.sudo_argv
       and "agent environment" in err
       and not os.path.exists(os.path.join(base, "agent-ledger", "state.json")),
       "%s %s\n%s" % (code, f.sudo_argv[:2], err[-500:]))
    del made[:]
    code, out, err = machine(["apply", "--conf", conf_path, "--state", ledger],
                             stdin=pipe_of(answers()), make=make_for(home, live=False))
    c, f = made[-1]
    ok("apply: with no live administrator session it asks for none and attempts nothing: exit 5",
       code == EX_NOPRIV and not f.sudo_argv and not f.writes
       and not os.path.exists(os.path.join(ledger, "state.json"))
       and "asks nothing, the Mac password included" in err, "%s\n%s" % (code, err[-500:]))
    with open(as_file, encoding="utf-8") as from_file:
        code, out, err = split_quiet(lambda: main(
            ["apply", "--conf", conf_path, "--state", ledger], stdin=from_file))
    ok("apply: answers from a file are refused with exit 2, nothing read further",
       code == EX_USAGE and "is a file" in err and not os.path.exists(
           os.path.join(ledger, "state.json")), err[-300:])
    del made[:]
    for sub in ("check", "apply"):
        code, out, err = machine([sub, "--dry-run", "--conf", conf_path, "--state", ledger],
                                 stdin=pipe_of(answers()), make=make_for(home))
        ok("%s --dry-run is refused with exit 2 before anything is built: an apply that only "
           "pretends would report a load that never happened" % sub,
           code == EX_USAGE and not made and "takes no --dry-run" in err, err[-300:])

    # ── R5. the installer loads its job itself only after the consent; off stays off ──────
    c, f, home, ledger = place_ctx("person", would=1)
    c.auto = False
    code, out = quiet(lambda: cmd_run(c, dry_run=False))
    got = rows_of(run_steps_rows(c))
    details = dict((s, d) for s, _o, d in run_steps_rows(c))
    ok("run: a person's `run` installs the job file and disables it in the same step, so a "
       "restart cannot start it — and never loads it",
       got.get("job") == DONE and f.disabled.get(label) is True and not launchctl(f, "bootstrap")
       and not launchctl(f, "enable") and got.get("enable") == BLOCKED and code == EX_BLOCKED
       and "disabled, so a restart does not start it" in details.get("job", ""),
       "%s %s\n%s" % (got, f.disabled, details.get("job")))
    # The disable is the job step's own, not the enable step's: a run that stops in between —
    # here a rehearsal that fails — still leaves a job file no restart can start.
    for sub, run_it in (("run", lambda c_: quiet(lambda: cmd_run(c_, dry_run=False))),
                        ("apply", lambda c_: quiet(lambda: cmd_apply(c_)))):
        c3, f3, _h3, _l3 = place_ctx("stops-%s" % sub, would=0, rc=1)
        run_it(c3)
        got3 = rows_of(run_steps_rows(c3))
        ok("%s: a pass that stops after the job step (a failed rehearsal) leaves the job file "
           "disabled, never loaded" % sub,
           got3.get("job") == DONE and got3.get("dry-run") == FAILED and "enable" not in got3
           and f3.disabled.get(label) is True and not launchctl(f3, "bootstrap"),
           "%s %s" % (got3, f3.disabled))
    c2, f2 = ctx_for(os.path.dirname(home), home, good_conf(), ledger)
    f2.plists = f.plists
    c2.auto = False
    code, out = quiet(lambda: cmd_verify(c2))
    ok("verify: a job file left enabled while the job is off is named: a restart would start it",
       rows_of(run_steps_rows(c2)).get("enable") == BLOCKED and not f2.writes
       and "a restart would start it" in dict((s, d) for s, _o, d in run_steps_rows(c2)).get(
           "enable", ""), out[-700:])
    c2, f2 = ctx_for(os.path.dirname(home), home, good_conf(), ledger)
    f2.plists = f.plists
    c2.auto = False
    code, out = quiet(lambda: cmd_run(c2, dry_run=False))
    ok("run: …and `run` disables it, still without loading it",
       f2.disabled.get(label) is True and not launchctl(f2, "bootstrap"), f2.sudo_argv[-3:])

    # A job that was on, and is not loaded now, was paused by a person: `apply` leaves it so.
    c, f, home, ledger = place_ctx("paused", would=0)
    split_quiet(lambda: cmd_apply(c))
    plists = f.plists
    c2, f2 = ctx_for(os.path.dirname(home), home, good_conf(), ledger)
    f2.plists = plists                       # installed, and NOT loaded: a person's bootout
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c2))
    ok("apply: a job that was on and is now unloaded is a person's pause — never switched back "
       "on, and its restart setting left as the person left it",
       rows_of(rows).get("enable") == BLOCKED and not launchctl(f2, "bootstrap")
       and not launchctl(f2, "disable") and not launchctl(f2, "enable")
       and "paused" in dict((s, d) for s, _o, d in rows).get("enable", ""),
       "%s\n%s" % (rows_of(rows), (out + err)[-700:]))
    c3, f3 = ctx_for(os.path.dirname(home), home, good_conf(), ledger)
    f3.plists = plists
    (code, rows), out, err = split_quiet(lambda: cmd_check(c3))
    ok("check: a paused job is a card for a person, never work for `apply`",
       rows_of(rows).get("enable") == BLOCKED and c3.row_cards.get("enable") == "CK-N3"
       and not f3.writes, rows_of(rows))

    # A loaded job holding an older plist: `apply` reloads it itself; `run` leaves it the card.
    c, f, home, ledger = place_ctx("reload", would=0)
    split_quiet(lambda: cmd_apply(c))
    with open(os.path.join(ledger, "state.json"), encoding="utf-8") as fh:
        first = json.load(fh)
    quiet(lambda: cmd_attest(State(ledger), A_FIRST_PING, "pq", "KIT-0: pinged, link opened, "
                             "label landed", env={}))
    c2, f2 = ctx_for(os.path.dirname(home), home, good_conf("INTERVAL_SECONDS=600\n"), ledger)
    f2.plists, f2.loaded_body, f2.loaded = f.plists, f.loaded_body, True
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c2))
    seq = [a[2] for a in f2.sudo_argv if a[:2] == ["sudo", "launchctl"]
           and a[2] in ("bootout", "disable", "enable", "bootstrap")]
    ok("apply: a loaded job holding an older plist is reloaded by the installer — unload, enable, "
       "load — and its next pass is judged, never assumed",
       rows_of(rows).get("enable") == DONE and seq == ["bootout", "enable", "bootstrap"]
       and "reloaded it" in out + err and code == EX_OK and first["steps"]["enable"]["outcome"] == DONE,
       "%s %s %s\n%s" % (code, rows_of(rows), seq, (out + err)[-900:]))

    c, f, home, ledger = place_ctx("refused-load", would=0)
    c.runner.boot_answer = (1, "", "Bootstrap failed: 1: Operation not permitted")
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c))
    ok("apply: a load launchd refuses is FAILED, and the job is disabled again — off stays off",
       code == EX_FAILED and rows_of(rows).get("enable") == FAILED and not f.loaded
       and f.disabled.get(label) is True and "disabled again" in out + err,
       "%s %s\n%s" % (code, rows_of(rows), (out + err)[-600:]))

    c, f, home, ledger = place_ctx("no-pass", would=0)
    f.run_at_load = None                     # loaded, and its first pass never finishes
    (code, rows), out, err = split_quiet(lambda: cmd_apply(c))
    ok("apply: a job loaded whose first pass never finishes is NOT MEASURED, never 'on'",
       code == EX_UNKNOWN and rows_of(rows).get("enable") == UNKNOWN and f.loaded,
       "%s %s\n%s" % (code, rows_of(rows), (out + err)[-600:]))

    ok("load: only `apply` can reach the one function that loads, whatever calls it",
       isinstance(attempt(lambda: load_job(machine_ctx(os.path.join(root, "person"),
                                                       home=home)[0]))[1], SetupError), "")

    # ── the ceiling comes from the parts list, and only from it ───────────────────────────
    real_ceiling = first_pass_ceiling()
    ok("ceiling: this checkout's parts list gives this installer's part a whole-number ceiling",
       isinstance(real_ceiling[0], int) and real_ceiling[1] is None, real_ceiling)
    parts_file = os.path.join(root, "parts.json")
    for name, doc, needle in (
            ("a null ceiling", {"parts": [{"id": "paging", "ceiling": None,
                                           "installer": "scripts/" + os.path.basename(__file__)}]},
             "not a whole number"),
            ("a true ceiling", {"parts": [{"id": "paging", "ceiling": True,
                                           "installer": "scripts/" + os.path.basename(__file__)}]},
             "not a whole number"),
            ("two parts", {"parts": [{"id": "a", "ceiling": 1, "installer": os.path.basename(__file__)},
                                     {"id": "b", "ceiling": 1, "installer": os.path.basename(__file__)}]},
             "2 part(s)"),
            ("no file", None, "could not be read")):
        if doc is None:
            if os.path.exists(parts_file):
                os.remove(parts_file)
        else:
            with open(parts_file, "w", encoding="utf-8") as fh:
                json.dump(doc, fh)
        got_c = first_pass_ceiling(parts_file)
        ok("ceiling: %s is no ceiling, never 'no limit'" % name,
           got_c[0] is None and needle in (got_c[1] or ""), got_c)

    import pipeline_root_guard as rg_
    saved_uid = rg_._uid
    rg_._uid = lambda: 0
    try:
        del made[:]
        code, out, err = machine(["apply", "--conf", conf_path, "--state", ledger],
                                 stdin=pipe_of(answers()), make=make_for(home))
    finally:
        rg_._uid = saved_uid
    parsed, _exc = attempt(lambda: json.loads(out))
    ok("root: `apply` as root is refused first, with the shared message, and still prints its "
       "one JSON document",
       code == EX_REFUSED and not made and parsed and parsed["exit"] == EX_REFUSED
       and rg_.MESSAGE in err, "%s %s" % (code, err[-300:]))


def run_steps_rows(ctx):
    """The rows the last pass recorded on this context, as (step, outcome, detail)."""
    steps = ctx.state.data.get("steps") or {}
    return [(sid, steps[sid]["outcome"], steps[sid]["detail"]) for sid, _t, _f in STEPS if sid in steps]


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def build_parser():
    p = argparse.ArgumentParser(
        prog="pipeline_notifier_setup.py",
        description="Activate the human-action notifier: one command, run until it stops asking.")
    p.add_argument("command", nargs="?", default="run",
                   choices=["run", "status", "verify", "card", "attest", "check", "apply"])
    p.add_argument("target", nargs="?", help="a CK-id for `card`, an A-id for `attest`")
    p.add_argument("--conf", default=DEFAULT_CONF)
    p.add_argument("--state", default=DEFAULT_STATE_HOME)
    p.add_argument("--dry-run", action="store_true",
                   help="measure every step and change nothing")
    p.add_argument("--initials", default="",
                   help="attest: 2-4 letters, YOUR OWN — the placeholder %s is refused"
                        % INITIALS_PLACEHOLDER)
    p.add_argument("--note", default="", help="attest: what you saw")
    p.add_argument("--selftest", action="store_true")
    return p


def make_ctx(args, conf, state):
    """The context `run`, `verify`, `check` and `apply` are handed, carrying the options this run
    was given. `check` and `apply` never prompt, so they are never given a terminal."""
    machine = args.command in MACHINE_COMMANDS
    ctx = Ctx(conf, se.Runner(dry_run=args.dry_run or args.command in ("verify", "check")), state,
              tty=not machine and sys.stdin.isatty() and sys.stdout.isatty())
    ctx.flags = invocation_flags(args.conf, args.state)
    return ctx


def main(argv=None, stdin=None):
    args = build_parser().parse_args(argv)
    if args.selftest:
        from scratch_run import contained   # KIT-450: its temp folders go when it ends
        import pipeline_root_guard as _rg   # KIT-693: the root case ends every installer's own selftest
        return contained(selftest, "notifier-setup-selftest-run-") or _rg.root_case_rc(main, ["run"])
    if args.command in MACHINE_COMMANDS:
        # KIT-850: rows for a program. Its refusals — root, then an agent for `apply` — come
        # first inside, in the same order as below, and print the same words, on stderr.
        return machine_command(args, stdin)
    import pipeline_root_guard as _rg   # KIT-693: the one refusal every installer shares
    _root = _rg.refusal()
    if _root:
        say(_root)
        return EX_REFUSED
    try:
        # BEFORE the conf is read and before the ledger is touched: a session must not get as far
        # as discovering what it would have installed.
        if args.command == "attest" or (args.command == "run" and not args.dry_run):
            refuse_if_agent(args.command)
    except Refusal as exc:
        say(str(exc))
        return EX_REFUSED
    try:
        state = State(args.state)
        flags = invocation_flags(args.conf, args.state)
        if args.command == "status":
            return cmd_status(state, flags)
        conf, errors, problem = None, [], None
        try:
            conf, errors = load_conf(args.conf, invoking_user())
        except SetupError as exc:
            if args.command not in ("card", "attest"):
                raise
            problem = str(exc).splitlines()[0]
        if errors:
            problem = "%d problem(s), the first: %s" % (len(errors), errors[0])
        if args.command == "card":
            # A conf that did not load, or loaded and was rejected, prints the example values
            # under a header that says which, and why. It stays exit 0: a card is readable
            # with or without a conf, and `verify` is where every problem is listed.
            print_card(args.target or "", conf if conf is not None and not errors else None,
                       problem=problem, flags=flags)
            return EX_OK
        if args.command == "attest":
            return cmd_attest(state, args.target or "", args.initials, args.note,
                              conf=conf if conf is not None and not errors else None,
                              conf_problem=problem)
        if errors:
            say("Your conf has %d problem(s). Every one of them, in one pass:" % len(errors))
            for e in errors:
                say("  - " + e)
            say("")
            say("Fix them all, then run the same command again.")
            return EX_USAGE
        ctx = make_ctx(args, conf, state)
        acquire_privilege(ctx, args.command, args.dry_run)
        if args.command == "verify":
            return cmd_verify(ctx)
        return cmd_run(ctx, args.dry_run)
    except Refusal as exc:
        say(str(exc))
        return EX_REFUSED
    except NoPrivilege as exc:
        say("")
        say(str(exc))
        return EX_NOPRIV
    except SetupError as exc:
        say("FAILED: " + str(exc))
        return EX_USAGE
    except KeyboardInterrupt:
        say("")
        say("interrupted — nothing further was attempted. Re-run to resume.")
        return EX_USAGE


if __name__ == "__main__":
    sys.exit(main())
