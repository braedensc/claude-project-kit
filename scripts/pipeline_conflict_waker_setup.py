#!/usr/bin/env python3
"""Conflict waker installer — the local half of the conflict loop, as a supervised job.

    python3 scripts/pipeline_conflict_waker_setup.py run

Same contract as the Stage E installer (scripts/pipeline_stage_e_setup.py): one command,
run repeatedly, idempotent, stopping at a numbered CHECKPOINT CARD when a person must do
something, and carrying on when that person runs the same command again. The Stage E
installer runs these same steps as its own `conflict-waker` step, so a fresh Stage E
install brings the waker up with the others; this file is also usable on its own, on a
machine with no dispatcher at all.

MACOS ONLY — AND WHAT IS NOT.  Everything this file installs is launchd's, so on any other
platform its preflight names the platform and stops before it runs anything. The waker
itself is portable: `scripts/pr_conflict.py wake` is one pass of plain Python that shells
`gh` and `claude` and exits, so a systemd timer or cron runs it on Linux. What this file
would otherwise do for you is listed in docs/COLLABORATION.md, parallel-session item 8.

WHAT IT BUILDS.  For the PERSON running it, never for anyone else:

    ~/.pr-conflict-waker/code         a clone, level with origin, that the job execs
    ~/.pr-conflict-waker/state        the waker's heartbeat, per-PR locks and spend ledger
    ~/.pr-conflict-waker/setup        this installer's ledger and sign-offs
    ~/Library/LaunchAgents/<LABEL>.plist
                                      one LaunchAgent: `pr_conflict.py wake` every
                                      INTERVAL_SECONDS, one pass, then exit

WHY A LAUNCHAGENT FOR YOU, AND NOT A DAEMON FOR THE ROLE ACCOUNT.  The three Stage E jobs
run as the dispatcher's role account under system LaunchDaemons, because what they serve
— the dispatcher — runs at boot with nobody logged in. The waker serves the opposite
thing. It wakes LOCALLY SPAWNED sessions: yours, in your worktrees, each held to its
worktree, with your `claude` and `gh` logins, which on macOS live in your login keychain — and a system
daemon cannot open that keychain. So it is a user LaunchAgent, and it runs only while you
are logged in. That is the honest scope: when you are logged out, your local sessions are
not running either, and the conflict monitor's ack deadline turns an unclaimed request
into a page on the PR — never silence.

A waker as the ROLE ACCOUNT is refused, here and in the waker itself. Every PR that
account's sessions opened is a SANDBOXED session's, and a waker's fix, though held to its
worktree, pushes with your GitHub login. Those conflicts go back through the session's own tracker thread instead —
the Stage E bounce driver's `conflict` action. Both cases exist on a real machine; each
has exactly one lane, and neither lane can take the other's PR (see scripts/pr_conflict.py,
WHOSE PULL REQUEST THE WAKER MAY TAKE).

SUBCOMMANDS

    run                    do everything possible; stop at the first card
    run --dry-run          the same pass with apply OFF: measures, changes nothing
    status                 the recorded steps, sign-offs, and the waker's last heartbeat
    verify                 read-only drift check against the live machine
    card <CK-id>           print a checkpoint card
    attest <A-id> --initials YOUR-INITIALS --note "..."
    --selftest             offline battery; every transport stubbed

EXIT CODES — contract §13, the Stage E installer's own numbers.

    0   DONE / ALREADY-DONE
    1   FAILED — a step ran and failed; the first failure is named
    2   USAGE or CONFIG — nothing was attempted
    3   REFUSED — an agent environment asked for a mutating action
    4   UNKNOWN — a step could not measure itself (a loaded job with a stale heartbeat is
        this: NOT RUNNING is a different fact from nothing-to-do, and it blocks)
    10  BLOCKED-ON-HUMAN — a card is printed; do it and re-run

THE SIGN-OFF HOLDS ONLY FOR WHAT IT SIGNED (KIT-688).  Each dry run records what it ran with:
every setting but LABEL, and the transcripts folder. `attest` binds the sign-off to that record.
A later run that measures anything else asks again at CK-W1 and names what changed. A sign-off
made before the binding names nothing, so it asks once more. The count is not part of the
record, because it moves with the pull requests; the note carries it. The record also keeps
every dry-run line that starts `fix session:`, the list CK-W1 shows of what a session may do
(KIT-676). So a change to the checks, the model, or the waker's own command list asks again
too, even one that a merge brought in.

THE OTHER INSTALLERS' SIGN-OFFS.  Each is bound to what it measured, or holds nothing that can
drift:
  * notifier: A_PRIVATE is bound to the channel, and A_FIRST_PING to the config's hash;
  * Stage E: CK-7's sign-off is bound to the review entries' fence, A-ENTRY-LOADED to the
    entries, and A-CATCHUP-COUNT to the count its note names. A-DRY-RUN (CK-5) is not bound
    yet: KIT-790 binds it to the settings its count depends on;
  * Stage A: CA-PROBE is bound to the routing code and the entries. CA-LANE and CA-HANDOVER
    record a run the person watched after that probe, and a routing change asks again
    through CA-PROBE;
  * bridge and acceptance: no sign-off is kept. Each asks for a typed yes in the same run that
    shows and applies its plan, so no yes outlives the plan it was given for.

WHAT IT REFUSES.  `run` (not --dry-run) and `attest` under an agent environment — a
session that installs a job which starts sessions is the attack; the markers are the
local dispatcher's, imported, and like every use of them tamper-evident, not tamper-proof.
Running as root, or as a dispatcher's role account. And there is no code path here to
merge, approve, label, or ask for `sudo`: nothing it installs is outside your own home.

WHAT BOUNDS THE JOB IT INSTALLS.  Per session a spend cap and a timeout; per pass a
session cap whose product with the timeout must fit the monitor's result deadline (the
conf is refused otherwise); per PR the monitor's three requests, lifetime; and no loop —
launchd starts each pass. The daily worst case is therefore three sessions per
conflicted local PR, each capped, never an unbounded retry.

WHAT HOLDS EACH FIX SESSION (KIT-676).  It loads none of your settings and none of the
worktree's. It may run only the commands its prompt names, and CHECK_COMMANDS by their
exact words. Its file tools reach only its worktree, and its commands run in Claude
Code's sandbox (scripts/pr_conflict.py, THE FIX SESSION'S WALLS). Those commands read
nothing in your home but the folders their tools need (KIT-786). The dry run prints that
list, and CK-W1 signs it with the count. Preflight puts each check's program folder on the
job's PATH, because nothing from your settings reaches the session, and refuses a program
the session could not read. It also refuses an SSH origin: git cannot use SSH inside the
sandbox on macOS. The `sandbox` step proves the walls still hold before CK-W1 is read: one
short session on the small model, from the job's own clone, must find a write outside its
worktree refused and a write inside landing, and a read outside refused where the settings
deny a named folder there (KIT-829). Where they deny none, it says no read was judged. It
costs a few cents, in `run` and `verify` alike.
"""
import argparse
import hashlib
import json
import math
import os
import plistlib
import re
import shlex
import sys
import tempfile
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# One exit-code table, one runner, one ledger shape, one placeholder list: the Stage E
# installer's. A second copy of any of them is a copy that drifts.
import pipeline_stage_e_setup as se  # noqa: E402
import pr_conflict as prc  # noqa: E402
# The monitor's own awake-time arithmetic, imported here and never into pr_conflict.py,
# whose script closure the job's clone carries (KIT-399).
import pipeline_heartbeat_monitor as hbm  # noqa: E402
from pipeline_dispatch_local import AGENT_ENV_MARKERS  # noqa: E402

SCHEMA = "conflict-waker-setup/1"
EX_OK, EX_FAILED, EX_USAGE, EX_REFUSED, EX_UNKNOWN, EX_BLOCKED = (
    se.EX_OK, se.EX_FAILED, se.EX_USAGE, se.EX_REFUSED, se.EX_UNKNOWN, se.EX_BLOCKED)
DONE, ALREADY_DONE, BLOCKED, FAILED, UNKNOWN, WOULD_CHANGE = (
    se.DONE, se.ALREADY_DONE, se.BLOCKED, se.FAILED, se.UNKNOWN, se.WOULD_CHANGE)
say = se.say

HOME_DIR = prc.DEFAULT_WAKER_HOME                     # ~/.pr-conflict-waker
DEFAULT_STATE_HOME = HOME_DIR + "/setup"
# What the job EXECS: pr_conflict.py and every scripts/ module it imports at load,
# transitively. The clone is `behind` only when one of these differs from origin — a merge
# that touches none of them leaves the job's code current. The selftest derives the closure
# from the sources and fails when this tuple drifts from it.
REQUIRED_SCRIPTS = ("pr_conflict.py", "pipeline_dispatch_local.py", "pipeline_labels.py", "jsonschema_mini.py",
                    "pipeline_agent_env.py",
                    # The spend ledgers' one writer: each fix session leaves a row (KIT-687).
                    "pipeline_spend_ledger.py")
DAEMON_PATH = se.DAEMON_PATH
HEARTBEAT_WAIT_SECONDS = 90
# How far ahead of this machine's clock a heartbeat's stamp may be and still count: ordinary
# skew. Further ahead it is not a fresh pass, it is a stamp that says nothing (KIT-200).
CLOCK_SKEW_SECONDS = 120

CONF_REQUIRED = ("REPO_DIRS",)
CONF_DEFAULTS = {
    "LABEL": "local.pr-conflict-waker",
    "CODE_REPO_URL": "",
    "INTERVAL_SECONDS": "300",
    "MAX_BUDGET_USD": str(int(prc.DEFAULT_BUDGET_USD)),
    "TIMEOUT_MIN": str(prc.DEFAULT_TIMEOUT_MIN),
    "MAX_SESSIONS_PER_PASS": str(prc.DEFAULT_MAX_SESSIONS),
    "RESUME_MODE": "from-pr",
    "CHECK_COMMANDS": "",
    "MODEL": "",
    # The folder that holds the `node` the jobs use (the Stage E installer's NODE_DIR_KEY rule):
    # first on the waker's PATH, ahead of every folder a tool or a check was found in, so a fix
    # session's `npm` is the one there. Empty: the PATH is as it was.
    "NODE_BIN_DIR": "",
}
CONF_KEYS = set(CONF_REQUIRED) | set(CONF_DEFAULTS)
# Gone, with the one sentence that says what replaced it: an old conf is refused by name.
CONF_GONE = {"CLAUDE_ARGS": "CLAUDE_ARGS is gone (KIT-676): the waker builds a fix session's whole "
                            "command line now. Name your local checks in CHECK_COMMANDS, each by its "
                            "exact words, and a model in MODEL (conflict-waker.conf.example)"}
CONF_UNEDITED = {"REPO_DIRS": "/Users/you/src/your-project"}
RESUME_MODES = ("from-pr", "continue", "fresh")


class Refusal(Exception):
    """Exit 3. Nothing was written."""


class SetupError(Exception):
    """A read or a write failed for a reason worth naming."""


class Unsupported(SetupError):
    """This platform has no launchd. Nothing after preflight is measured."""


def platform_problem(platform):
    """None on macOS; otherwise what this installer cannot do here, and what runs instead."""
    if platform == "darwin":
        return None
    return ("this installer builds a macOS LaunchAgent, and this machine's platform is %r — it has no "
            "launchd, so nothing here can be installed on it. The waker itself is portable: run "
            "`python3 scripts/pr_conflict.py wake` (its flags: `wake --help`) from a systemd user timer "
            "or cron, every few minutes. docs/COLLABORATION.md, parallel-session item 8, lists what this "
            "installer would have done for you" % platform)


class Blocked(Exception):
    def __init__(self, card_id, extra=""):
        Exception.__init__(self, card_id)
        self.card_id, self.extra = card_id, extra


class Unknown(Exception):
    def __init__(self, what, remedy=""):
        Exception.__init__(self, what)
        self.what, self.remedy = what, remedy


def _self_path():
    try:
        return os.path.relpath(os.path.abspath(__file__), os.getcwd())
    except ValueError:
        return os.path.abspath(__file__)


def refuse_if_agent(action, env=None):
    env = os.environ if env is None else env
    found = [m for m in AGENT_ENV_MARKERS if m in env]
    if found:
        raise Refusal(
            "REFUSED: %s is a mutating action and this is an agent environment (%s set).\n"
            "  This installs a job that STARTS paid sessions; a session installing it is the thing\n"
            "  the refusal exists to prevent. A PERSON runs it, in a terminal:\n"
            "      python3 %s %s\n"
            "  Read-only meanwhile:  verify | status | card <CK-id> | run --dry-run"
            % (action, ", ".join(found), _self_path(), action))


# --------------------------------------------------------------------------- #
# The conf — parsed, never sourced, every error at once.
# --------------------------------------------------------------------------- #
def parse_conf(text, source="conflict-waker.conf"):
    values, seen, errors = {}, {}, []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            errors.append("%s:%d: not KEY=value: %r" % (source, n, raw[:60]))
            continue
        key, val = (part.strip() for part in line.split("=", 1))
        if key in seen:
            errors.append("%s:%d: duplicate key %s, first set at line %d" % (source, n, key, seen[key]))
            continue
        if key in CONF_GONE:
            errors.append("%s:%d: %s" % (source, n, CONF_GONE[key]))
            continue
        if key not in CONF_KEYS:
            errors.append("%s:%d: unknown key %s (see conflict-waker.conf.example)" % (source, n, key))
            continue
        # A long run of path characters is a path, not a blob: the blob test skips any token
        # carrying a `/`, or a checkout at a long dotless path would be refused as a secret.
        if any(p in val for p in se._CRED_PREFIXES) or any(
                se._BLOB_RE.match(t) for t in re.split(r"[\s,]+", val) if "/" not in t):
            errors.append("%s:%d: %s carries a CREDENTIAL SHAPE; no key here ever holds one (the value "
                          "is not shown)" % (source, n, key))
            continue
        seen[key] = n
        values[key] = val
    return values, errors


def validate_conf(values):
    conf, errors = dict(CONF_DEFAULTS), []
    conf.update(values)
    for key in CONF_REQUIRED:
        if not conf.get(key):
            errors.append("%s is required and is missing or empty" % key)
    for key, placeholder in CONF_UNEDITED.items():
        if conf.get(key) == placeholder:
            errors.append("%s is still the example value %r — this conf has not been edited" % (key, placeholder))
    dirs = split_list(conf.get("REPO_DIRS"))
    for d in dirs:
        if not d.startswith("/"):
            errors.append("REPO_DIRS entry %r must be an absolute path — launchd expands nothing" % d)
    if len(set(dirs)) != len(dirs):
        errors.append("REPO_DIRS names the same checkout twice")
    if not se._RDNS_RE.match(conf.get("LABEL", "")):
        errors.append("LABEL %r is not a reverse-DNS launchd label" % conf.get("LABEL"))
    ints = {}
    for key in ("INTERVAL_SECONDS", "TIMEOUT_MIN", "MAX_SESSIONS_PER_PASS", "MAX_BUDGET_USD"):
        val = conf.get(key, "")
        if not val.isdigit() or int(val) <= 0:
            errors.append("%s must be a positive whole number (got %r)" % (key, val))
        else:
            ints[key] = int(val)
    if len(ints) == 4:
        problem = prc.queue_problem(ints["MAX_SESSIONS_PER_PASS"], ints["TIMEOUT_MIN"], ints["MAX_BUDGET_USD"])
        if problem:
            errors.append("MAX_SESSIONS_PER_PASS x TIMEOUT_MIN is unboundable: " + problem.replace(
                "--max-sessions", "MAX_SESSIONS_PER_PASS").replace("--timeout-min", "TIMEOUT_MIN"))
        if ints["INTERVAL_SECONDS"] < 60:
            errors.append("INTERVAL_SECONDS below 60 would hammer the code host for nothing")
    if conf.get("RESUME_MODE") not in RESUME_MODES:
        errors.append("RESUME_MODE must be one of %s (got %r)" % ("|".join(RESUME_MODES), conf.get("RESUME_MODE")))
    checks = split_list(conf.get("CHECK_COMMANDS"))
    for check in checks:
        problem = prc.check_command_problem(check)
        if problem:
            errors.append("CHECK_COMMANDS: %s" % problem)
    if len(set(checks)) != len(checks):
        errors.append("CHECK_COMMANDS names the same check twice")
    if conf.get("MODEL") and not prc.MODEL_RE.match(conf["MODEL"]):
        errors.append("MODEL %r is not a model name (empty means Claude Code's default)" % conf["MODEL"])
    errors.extend(se.node_dir_errors(conf))
    return conf, errors


def split_list(value):
    return [p.strip() for p in (value or "").split(",") if p.strip()]


def load_conf(path):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        raise SetupError("could not read %s: %s\n  cp conflict-waker.conf.example conflict-waker.conf "
                         "&& $EDITOR conflict-waker.conf" % (path, exc))
    values, errors = parse_conf(text, os.path.basename(path))
    conf, more = validate_conf(values)
    conf["__source__"] = path
    return conf, errors + more


# --------------------------------------------------------------------------- #
# Cards and sign-offs
# --------------------------------------------------------------------------- #
CARDS = {
    "CK-W1": {
        "title": "Read the conflict waker's dry run before it is turned on",
        "why": ("Once loaded, the waker's first pass starts a PAID Claude Code session for every "
                "unclaimed conflict fix request on a PR whose worktree one of your local sessions "
                "worked in — up to MAX_SESSIONS_PER_PASS per pass, each capped at MAX_BUDGET_USD. "
                "Each session is held to its worktree and may run only the commands the dry run "
                "lists (KIT-676): the git and gh steps of its prompt, and your CHECK_COMMANDS, each "
                "by its exact words. Nothing can decide for you whether that count is what you meant, "
                "or whether that list holds your whole local gate. A check missing from it is never "
                "run, so the fix is pushed with only CI to test it."),
        "do": ["Read the dry run the installer just printed: `would wake [...]` is the count, and",
               "the `fix session:` lines are everything a fix session may do.",
               "Check CHECK_COMMANDS names each command of your local gate, exactly as CLAUDE.md",
               "names it (conflict-waker.conf.example has the kit's line). Change it and re-run if",
               "not. Then sign the count off and re-run — the installer loads the job:",
               "    python3 scripts/pipeline_conflict_waker_setup.py attest A-WAKE-DRY-RUN "
               "--initials " + se.INITIALS_PLACEHOLDER + " --note \"count read: N\"",
               "(YOUR initials, 2-4 letters, and N the count. Both the placeholder and an empty",
               "note are refused: this is the cost gate.)",
               "The sign-off holds only for the settings this dry run ran with. Change one later",
               "(the checkouts, a bound, the fix session's tools) and the installer asks again."],
        "good": "the count you signed is the count you meant",
        "attest": "A-WAKE-DRY-RUN",
    },
}
ATTESTATIONS = {"A-WAKE-DRY-RUN": "the conflict waker's dry-run count is the number you meant (CK-W1)"}

# THE SIGN-OFF HOLDS ONLY FOR WHAT IT SIGNED (KIT-688). The dry-run step records a fingerprint of
# what the dry run was run with; `attest` binds the sign-off to that record; and a later run that
# measures anything else asks again, naming what changed. A sign-off made before the binding
# names nothing, so it asks once more.
FACTS_NOTE = "dry-run-facts"
# Every setting but LABEL, launchd's name for the job: each of the rest changes what a fix session
# may do, how many start, how often, from which code, or for which checkouts.
SIGNED_SETTINGS = tuple(sorted(k for k in CONF_KEYS if k != "LABEL"))
# How a waker's dry run says what a fix session may do (KIT-676): the list CK-W1 shows, signed with it.
SESSION_LINE = "fix session:"


def signed_facts(ctx, said=""):
    """What A-WAKE-DRY-RUN signs, besides the count its note names. The settings; the folder whose
    transcripts mark a worktree as yours; and every line of the dry run that says what a fix
    session may do. The count is not one: it moves with the pull requests."""
    return {"settings": dict((k, ctx.conf.get(k, "")) for k in SIGNED_SETTINGS),
            "transcripts": ctx.claude_dir,
            "session": [ln.strip() for ln in (said or "").splitlines() if ln.strip().startswith(SESSION_LINE)]}


def facts_sha256(facts):
    return hashlib.sha256(json.dumps(facts, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _what_changed(old, new):
    """The facts that differ, in words: each setting by name, then the rest."""
    old = old if isinstance(old, dict) else {}
    was = old.get("settings") if isinstance(old.get("settings"), dict) else {}
    names = [k for k in sorted(set(was) | set(new["settings"])) if was.get(k) != new["settings"].get(k)]
    if old.get("transcripts") != new["transcripts"]:
        names.append("the transcripts folder")
    if old.get("session") != new["session"]:
        names.append("what a fix session may do")
    return ", ".join(names) or "something the record no longer shows"


def signoff_problem(state, facts):
    """None when A-WAKE-DRY-RUN holds for `facts`; else why not, in words."""
    signed = (state.data.get("attestations") or {}).get("A-WAKE-DRY-RUN")
    if not signed:
        return "not signed off"
    signed = signed if isinstance(signed, dict) else {}
    when = "%s by %s" % (str(signed.get("at") or "undated")[:10], signed.get("initials") or "?")
    if not signed.get("facts_sha256"):
        return ("the sign-off (%s) names no settings, because it was made before a sign-off was bound to "
                "what it signed (KIT-688). Read the dry run and sign again" % when)
    if signed["facts_sha256"] != facts_sha256(facts):
        return ("changed since the sign-off (%s): %s. Read the dry run and sign again"
                % (when, _what_changed(signed.get("facts"), facts)))
    return None
NEVER = ["Never merge a pull request, approve one, or apply a protected label.",
         "Never install the waker as a dispatcher's role account, or as root.",
         "Never reword a command a guard blocked. Say that it blocked you, and stop."]


def print_card(cid):
    card = CARDS.get(cid)
    if not card:
        raise SetupError("no such checkpoint card: %s (have %s)" % (cid, ", ".join(sorted(CARDS))))
    say("")
    say("=" * 74)
    say(" %s — %s" % (cid, card["title"]))
    say("=" * 74)
    say("")
    say("WHY THIS IS YOURS")
    for line in se._wrap(card["why"]):
        say("  " + line)
    say("")
    say("WHAT TO DO")
    for line in card["do"]:
        say("  " + line)
    say("")
    say("GOOD: %s" % card["good"])
    say("SIGN-OFF: %s — %s" % (card["attest"], ATTESTATIONS[card["attest"]]))
    say("")
    say("NEVER")
    for line in NEVER:
        say("  " + line)
    say("")


class State(se.State):
    def __init__(self, root):
        se.State.__init__(self, root)
        self.data["schema"] = SCHEMA


# --------------------------------------------------------------------------- #
# Context
# --------------------------------------------------------------------------- #
class Ctx(object):
    """Everything a step reads. `runner` is the Stage E Runner (or its fake): read() always
    runs, write() is the only thing a dry run suppresses."""

    def __init__(self, conf, runner, state, home=None, uid=None, env=None):
        self.conf, self.runner, self.state = conf, runner, state
        self.home = home or os.path.expanduser("~")
        self.uid = os.getuid() if uid is None else uid
        # The home a fix session's reads are denied in: the user database's, as the waker reads it
        # (pr_conflict.account_home), never $HOME. Where the database has none, the waker refuses
        # to start sessions at all, and preflight judges against this shell's home instead.
        self.account_home = prc.account_home(self.uid) or self.home
        self.env = os.environ if env is None else env
        self.platform = sys.platform
        self.claude_bin = None
        self.gh_bin = None
        self.python_bin = None
        self.check_dirs = []     # the folder each named check's program was found in (KIT-676)
        self.code_state = None
        self.origin_url = None
        self.plist_changed = False
        self.sleep = time.sleep
        self.clock = time.time
        self.awake_clock = hbm._awake_clock
        self.boot_wall = hbm._boot_wall

    def path(self, *parts):
        return os.path.join(self.home, HOME_DIR[2:], *parts)

    @property
    def code_dir(self):
        return self.path("code")

    @property
    def state_dir(self):
        return self.path("state")

    @property
    def log_path(self):
        return self.path("waker.log")

    @property
    def plist_path(self):
        return os.path.join(self.home, "Library", "LaunchAgents", self.conf["LABEL"] + ".plist")

    @property
    def domain(self):
        return "gui/%d" % self.uid

    @property
    def claude_dir(self):
        """Where the job will look for your sessions' transcripts: the CLAUDE_CONFIG_DIR this
        shell has NOW (the plist keeps it), else ~/.claude."""
        return self.env.get("CLAUDE_CONFIG_DIR") or os.path.join(self.home, ".claude")

    @property
    def repo_dirs(self):
        return split_list(self.conf["REPO_DIRS"])

    @property
    def checks(self):
        return split_list(self.conf.get("CHECK_COMMANDS"))

    @property
    def code_url(self):
        return self.conf.get("CODE_REPO_URL") or self.origin_url or ""


def _first_line(res):
    lines = (res.out or "").strip().splitlines()
    return lines[0].strip() if res.ok and lines else ""


def ssh_url(url):
    """True for a remote git reaches over SSH: `ssh://…`, or the scp form `[user@]host:path`,
    whose first `:` comes before any `/` (a host alias from ~/.ssh/config included)."""
    text = (url or "").strip()
    if text.startswith("ssh://"):
        return True
    if "://" in text:
        return False
    colon, slash = text.find(":"), text.find("/")
    return colon > 0 and (slash == -1 or colon < slash)


def unreadable_program(ctx, check, path):
    """The problem line when a fix session's commands may not read `check`'s program at `path`, by
    the name found or its real path, else None (KIT-786)."""
    for p in (path, os.path.realpath(path)):
        blocked = prc.program_unreadable(p, ctx.account_home, ctx.uid)
        if blocked:
            opened = [row.replace("{home}", "~") for row, _why in prc.FIX_READ_FOLDERS if row.startswith("{home}/")]
            return ("CHECK_COMMANDS names `%s`, and its program %s is in %s, where a fix session's commands "
                    "may not read (KIT-786), so it could not run there. Install it outside your home "
                    "(Homebrew, for one), or in a folder a fix session may read: %s"
                    % (check, path, "your home" if blocked == ctx.account_home else blocked, ", ".join(opened)))
    return None


def gh_helper(value):
    """True for a git credential helper that runs gh, as `gh auth setup-git` writes it."""
    words = (value or "").strip().lstrip("!").split()
    return bool(words) and os.path.basename(words[0]) == "gh"


# --------------------------------------------------------------------------- #
# Steps. Each returns (ok, detail) or raises Blocked / Unknown / SetupError / Refusal.
# --------------------------------------------------------------------------- #
def step_preflight(ctx, apply_it):
    unsupported = platform_problem(ctx.platform)
    if unsupported:
        raise Unsupported(unsupported)
    r, problems = ctx.runner, []
    import pipeline_root_guard as rg      # KIT-693: the one rule every installer shares
    if rg.refusal(ctx.uid):
        problems.append(rg.BODY)          # the one shared wording; the waker runs as the person whose sessions it wakes
    role_env = os.path.join(ctx.home, prc.DISPATCHER_ENV_FILE[2:])
    if os.path.exists(role_env):
        problems.append("%s exists, so this is a dispatcher's role account. Its sessions are "
                        "sandboxed and the waker is not; their conflicts go back through the bounce "
                        "driver. Install the waker for the person who runs local sessions" % role_env)
    gui = r.read(["launchctl", "print", ctx.domain])
    if not gui.ok:
        problems.append("launchd has no %s domain — there is no GUI login for this user, so a "
                        "LaunchAgent cannot run. Log in at the console (not only over SSH) and re-run"
                        % ctx.domain)
    # The interpreter the job runs is the one YOUR shell resolves, proved to start — not a
    # fixed /usr/bin/python3, which on macOS may be a stub that refuses to run until a
    # license is accepted, and would fail every pass with nothing but a log line.
    # It asks the interpreter for its own path, so a version-manager shim (which needs that
    # manager's environment, absent under launchd) resolves to the binary behind it.
    python = _first_line(r.read(["/bin/sh", "-c", "command -v python3"]))
    real = _first_line(r.read([python, "-c", "import sys; assert sys.version_info >= (3, 8); "
                                             "print(sys.executable)"])) if python.startswith("/") else ""
    if not python.startswith("/"):
        problems.append("`python3` is not on your PATH")
    elif not real.startswith("/"):
        problems.append("`%s` does not run a Python 3.8+ program — the job would fail every pass "
                        "(on macOS, /usr/bin/python3 is a stub until the developer tools' license "
                        "is accepted)" % python)
    else:
        ctx.python_bin = real
    claude = _first_line(r.read(["/bin/sh", "-c", "command -v claude"]))
    if not claude.startswith("/"):
        problems.append("`claude` is not on your PATH, so there is nothing for the waker to start")
    elif not r.read([claude, "--version"]).ok:
        problems.append("`%s --version` failed — the waker would start a binary that does not run" % claude)
    else:
        ctx.claude_bin = claude
    # The waker proves a worktree is YOUR local session's by finding its transcripts here. A
    # config directory set only in some other shell reads as "no local session" on every
    # request, and every conflict pages you instead of being fixed.
    if not r.read(["test", "-d", os.path.join(ctx.claude_dir, "projects")]).ok:
        problems.append("%s has no projects/ directory, where Claude Code keeps session transcripts. The "
                        "waker takes a request only for a worktree whose transcripts it finds there, so "
                        "every conflict would page you. If your Claude Code uses another config directory, "
                        "export CLAUDE_CONFIG_DIR in this shell and re-run: the job keeps the value this "
                        "shell has now" % ctx.claude_dir)
    gh = _first_line(r.read(["/bin/sh", "-c", "command -v gh"]))
    if not gh.startswith("/"):
        problems.append("`gh` is not on your PATH; the waker reads and comments on PRs through it")
    else:
        ctx.gh_bin = gh
        if not r.read([gh, "auth", "status"]).ok:
            problems.append("`gh auth status` failed — log in with `gh auth login`")
    # Nothing from your settings reaches a fix session (KIT-676), so the job's own PATH must find
    # each check's program: the folder this shell finds it in goes there. A path runs as written.
    ctx.check_dirs = []
    for check in ctx.checks:
        program = shlex.split(check)[0]
        if program.startswith("/"):
            if not r.read(["test", "-x", program]).ok:
                problems.append("CHECK_COMMANDS names `%s`, and %s is not a program that runs" % (check, program))
            elif unreadable_program(ctx, check, program):
                problems.append(unreadable_program(ctx, check, program))
            continue
        if "/" in program:
            continue                  # relative to the worktree, where the session runs it
        found = _first_line(r.read(["/bin/sh", "-c", "command -v " + shlex.quote(program)]))
        if not found.startswith("/"):
            problems.append("CHECK_COMMANDS names `%s`, and `%s` is not on your PATH, so a fix session "
                            "could not run it" % (check, program))
        elif unreadable_program(ctx, check, found):
            problems.append(unreadable_program(ctx, check, found))
        elif os.path.dirname(found) not in ctx.check_dirs:
            ctx.check_dirs.append(os.path.dirname(found))
    # NODE_BIN_DIR is first on the job's PATH, so a check's `node` and `npm` are the ones there: it must
    # be a folder a fix session's commands may read, as each check's own program must (KIT-786).
    node_bin = se.node_dir(ctx.conf)
    for p in (node_bin, os.path.realpath(node_bin)) if node_bin else ():
        blocked = prc.program_unreadable(os.path.join(p, "node"), ctx.account_home, ctx.uid)
        if blocked:
            opened = [row.replace("{home}", "~") for row, _why in prc.FIX_READ_FOLDERS if row.startswith("{home}/")]
            problems.append("NODE_BIN_DIR is in %s, where a fix session's commands may not read (KIT-786), so no "
                            "check could run the `node` or `npm` there. Name a folder outside your home "
                            "(Homebrew's, for one), or in a folder a fix session may read: %s"
                            % ("your home" if blocked == ctx.account_home else blocked, ", ".join(opened)))
            break
    for d in ctx.repo_dirs:
        top = _first_line(r.read(["git", "-C", d, "rev-parse", "--show-toplevel"]))
        if not top:
            problems.append("REPO_DIRS entry %s is not a git checkout" % d)
            continue
        if os.path.realpath(top) != os.path.realpath(d):
            problems.append("REPO_DIRS entry %s is inside the checkout %s — name the checkout itself, "
                            "whose `git worktree list` holds your sessions' worktrees" % (d, top))
            continue
        origin = _first_line(r.read(["git", "-C", d, "remote", "get-url", "origin"]))
        slug = se._repo_slug(origin)
        if not slug:
            problems.append("REPO_DIRS entry %s has no GitHub-shaped origin remote" % d)
            continue
        if ssh_url(origin):
            problems.append("REPO_DIRS entry %s fetches and pushes over SSH (%s). A fix session's git runs "
                            "in Claude Code's sandbox, where SSH cannot connect on macOS (KIT-676), so every "
                            "fix there would fail. Give it an HTTPS origin:  git -C %s remote set-url origin "
                            "https://github.com/%s.git" % (d, origin, d, slug))
        # The push needs git's own credential helper: inside the sandbox gh cannot hand git the
        # login, so a gh-backed helper fails every push ("could not read Username", measured).
        helpers = []
        for key in ("credential.helper", "credential.https://github.com.helper"):
            got = r.read(["git", "-C", d, "config", "--get-all", key])
            helpers += [ln.strip() for ln in (got.out or "").splitlines() if got.ok and ln.strip()]
        ghs = [h for h in helpers if gh_helper(h)]
        if ghs:
            problems.append("REPO_DIRS entry %s gives git its GitHub login through gh (%s). A fix session's "
                            "git runs in Claude Code's sandbox, where gh cannot hand git that login, so every "
                            "push would fail (KIT-676). Give git its own helper for github.com instead, such as "
                            "macOS's keychain (`osxkeychain`). `git -C %s config --show-origin --get-all "
                            "credential.https://github.com.helper` shows where the gh one is set"
                            % (d, ghs[0], d))
        if ctx.origin_url is None:
            ctx.origin_url = origin
    if not ctx.code_url:
        problems.append("no CODE_REPO_URL, and no REPO_DIRS origin to default it to")
    if problems:
        raise SetupError("preflight found %d problem(s) — all of them, in one pass:\n%s"
                         % (len(problems), "\n".join("  - " + p for p in problems)))
    return True, "python3 %s, claude %s, gh %s, %d checkout(s), code from %s, transcripts from %s%s" % (
        ctx.python_bin, ctx.claude_bin, ctx.gh_bin, len(ctx.repo_dirs), ctx.code_url, ctx.claude_dir,
        " (CLAUDE_CONFIG_DIR as this shell has it — change it later and re-run `run`)"
        if ctx.env.get("CLAUDE_CONFIG_DIR") else "")


def _clone_status(ctx):
    """(state, detail): 'absent' | 'level' | 'behind' | 'missing' | 'dirty' | 'foreign' | 'unknown'.

    LEVEL MEANS THE JOB'S CODE IS CURRENT, not that the clone's HEAD is. The job execs
    REQUIRED_SCRIPTS and nothing else, so a merge that touches none of them leaves the clone
    level. Comparing whole HEADs read `behind` after every merge to origin, whatever it
    touched — noise that teaches a person to stop reading `verify`.

    The comparison fetches origin's HEAD into the clone's FETCH_HEAD. That moves no branch and
    no file the job execs; it is what lets `verify` see origin's tree at all."""
    r, code = ctx.runner, ctx.code_dir
    head = _first_line(r.read(["git", "-C", code, "rev-parse", "HEAD"]))
    if not head:
        return "absent", "no clone at %s" % code
    origin = _first_line(r.read(["git", "-C", code, "remote", "get-url", "origin"]))
    if origin != ctx.code_url:
        return "foreign", "the clone at %s is of %r, not %r" % (code, origin, ctx.code_url)
    status = r.read(["git", "-C", code, "status", "--porcelain"])
    if not status.ok:
        return "unknown", "`git status` failed in %s" % code
    if status.out.strip():
        return "dirty", "the clone at %s has local changes" % code
    if not r.read(["git", "-C", code, "fetch", "--quiet", "--no-tags", "origin", "HEAD"], timeout=120).ok:
        return "unknown", "could not fetch origin HEAD (no network, or no such remote)"
    remote = _first_line(r.read(["git", "-C", code, "rev-parse", "FETCH_HEAD"]))
    if not remote:
        return "unknown", "origin HEAD was fetched but cannot be named"
    paths = ["scripts/" + name for name in REQUIRED_SCRIPTS]
    missing = [p for p in paths if not r.read(["git", "-C", code, "cat-file", "-e", "FETCH_HEAD:" + p]).ok]
    if missing:
        return "missing", "origin HEAD carries no %s — the change that ships it is not merged" % ", ".join(missing)
    if head == remote:
        return "level", "clone at %s is level with origin HEAD (%s)" % (code, head[:12])
    changed = r.read(["git", "-C", code, "diff", "--name-only", head, remote, "--"] + paths)
    if not changed.ok:
        return "unknown", "could not compare the job's scripts between %s and origin HEAD %s" % (head[:12], remote[:12])
    if changed.out.strip():
        return "behind", "origin HEAD (%s) changed %s since the clone's %s" % (
            remote[:12], ", ".join(changed.out.split()), head[:12])
    return "level", ("the scripts the job runs are identical at origin HEAD (%s); the clone's other files are "
                     "older (%s), and the job never reads them" % (remote[:12], head[:12]))


def step_code(ctx, apply_it):
    """The clone the job execs — never a checkout your sessions work in. Your sessions run
    as you, so this is protected from them by the hooks and by `verify`'s drift check, not by
    file permissions: a local change here is FAILED, never discarded for you."""
    state, detail = _clone_status(ctx)
    ctx.code_state = state
    if state == "level":
        return True, detail
    if state == "unknown":
        raise Unknown("could not tell whether the waker's code is current: %s" % detail,
                      "prove this account can reach origin: git -C %s ls-remote origin HEAD" % ctx.code_dir)
    if state in ("dirty", "foreign"):
        raise SetupError("%s. The job would exec code nobody merged. Look before discarding anything:\n"
                         "    git -C %s status" % (detail, ctx.code_dir))
    if state == "missing":
        raise SetupError(detail)
    if not apply_it:
        return False, "would %s: %s" % ("clone" if state == "absent" else "fast-forward", detail)
    r = ctx.runner
    r.write("unload the waker before its code moves", ["launchctl", "bootout",
                                                        "%s/%s" % (ctx.domain, ctx.conf["LABEL"])])
    if state == "absent":
        r.write("create the waker's home, mode 700", ["mkdir", "-p", "-m", "700", ctx.path()])
        res = r.write("clone the waker's code", ["git", "clone", "--quiet", ctx.code_url, ctx.code_dir])
    else:
        res = r.write("fast-forward the waker's code", ["git", "-C", ctx.code_dir, "pull", "--ff-only", "--quiet"])
    if res.skipped:
        return False, "would place the clone"
    if not res.ok:
        raise SetupError("could not place the waker's code: %s" % (res.err or res.out).strip()[:300])
    state, detail = _clone_status(ctx)
    ctx.code_state = state
    if state != "level":
        raise SetupError("after placing it, the clone still reads %s: %s" % (state, detail))
    return False, "placed: " + detail


def render_plist(ctx):
    """Built with plistlib, never by string templating: a checkout path carrying `&` or `<`
    would otherwise produce a plist that parses as something else."""
    conf = ctx.conf
    argv = [ctx.python_bin or "python3", os.path.join(ctx.code_dir, "scripts", "pr_conflict.py"), "wake",
            "--state-dir", ctx.state_dir,
            "--max-budget-usd", conf["MAX_BUDGET_USD"], "--timeout-min", conf["TIMEOUT_MIN"],
            "--max-sessions", conf["MAX_SESSIONS_PER_PASS"], "--resume-mode", conf["RESUME_MODE"],
            "--claude-bin", ctx.claude_bin or "claude"]
    for d in ctx.repo_dirs:
        argv += ["--repo-dir", d]
    argv += ["--check-command=" + c for c in ctx.checks]     # each by its exact words (KIT-676)
    if conf.get("MODEL"):
        argv += ["--model", conf["MODEL"]]
    # NODE_BIN_DIR when set, then the folders claude, gh and each check were found in, then the
    # daemon PATH, each folder once (the Stage E installer's own composer).
    env = {"HOME": ctx.home,
           "PATH": se.daemon_path(conf, first=[os.path.dirname(ctx.claude_bin or ""), os.path.dirname(ctx.gh_bin or "")]
                                  + list(ctx.check_dirs))}
    if ctx.env.get("CLAUDE_CONFIG_DIR"):
        env["CLAUDE_CONFIG_DIR"] = ctx.env["CLAUDE_CONFIG_DIR"]
    doc = {"Label": conf["LABEL"], "ProgramArguments": argv, "EnvironmentVariables": env,
           "StartInterval": int(conf["INTERVAL_SECONDS"]), "RunAtLoad": True,
           "ProcessType": "Background", "WorkingDirectory": ctx.home,
           "StandardOutPath": ctx.log_path, "StandardErrorPath": ctx.log_path}
    return plistlib.dumps(doc, sort_keys=True).decode("utf-8")


def step_agent(ctx, apply_it):
    """Render and install the LaunchAgent plist — but do not load it. Loading is the moment
    paid sessions can start, and that is CK-W1's to authorise."""
    want = render_plist(ctx)
    got = ctx.runner.read(["cat", ctx.plist_path])
    if got.ok and got.out == want:
        return True, "%s is installed and current" % ctx.plist_path
    if not apply_it:
        return False, "would install %s" % ctx.plist_path
    plistlib.loads(want.encode("utf-8"))     # a plist this file cannot read back is never written
    fd, tmp = tempfile.mkstemp(prefix="conflict-waker-", suffix=".plist")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(want)
        ctx.runner.write("create ~/Library/LaunchAgents", ["mkdir", "-p", os.path.dirname(ctx.plist_path)])
        res = ctx.runner.write("install %s (mode 644)" % ctx.plist_path,
                               ["install", "-m", "644", tmp, ctx.plist_path])
        if not res.ok and not res.skipped:
            raise SetupError("could not install %s: %s" % (ctx.plist_path, (res.err or "").strip()[:200]))
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    ctx.plist_changed = True
    return False, "installed %s (not loaded yet — CK-W1)" % ctx.plist_path


def dry_run_argv(ctx):
    doc = plistlib.loads(render_plist(ctx).encode("utf-8"))
    return doc["ProgramArguments"] + ["--dry-run"]


_WOULD_RE = re.compile(r"would wake (\[[0-9, ]*\]|none)")


def step_dry_run(ctx, apply_it):
    """The waker's own dry run, exactly the arguments the job will pass, plus --dry-run. It
    writes nothing, starts nothing and leaves no heartbeat. This is what CK-W1 reads."""
    if ctx.code_state != "level":
        if not apply_it:
            return False, "waits on the `code` step: there is no current clone to run a dry run from"
        raise SetupError("the waker's code is not in place (%s), so its dry run cannot run" % ctx.code_state)
    res = ctx.runner.read(dry_run_argv(ctx), timeout=600)
    text = (res.out or "") + (res.err or "")
    lines = text.strip().splitlines()
    walls = [ln for ln in lines if ln.startswith("fix session:")]
    say("")
    say("  -- the conflict waker's dry run --")
    # What a fix session may do, every line of it: CK-W1 signs this list with the count (KIT-676).
    for line in walls + [ln for ln in lines if not ln.startswith("fix session:")][-14:]:
        say("    " + line)
    say("")
    if res.rc == 1:
        raise Unknown("the waker's dry run could not tell (exit 1) — a checkout's repository or its PRs "
                      "could not be read", "read its output above; `gh auth status` and each REPO_DIRS origin")
    if res.rc != 0:
        raise SetupError("the waker's dry run failed (exit %d): %s" % (res.rc, text.strip()[-400:]))
    if not walls:
        raise SetupError("the waker's dry run printed no `fix session:` list, so the code it runs predates "
                         "KIT-676 and a fix session would start with none of its walls. The clone is level "
                         "with origin, so origin's default branch lacks that change: merge it, then re-run")
    m = _WOULD_RE.search(text)
    if not m:
        raise Unknown("the waker's dry run never printed its `would wake` count, so no count was proved",
                      "read its output above")
    # What this dry run ran with, recorded for `attest` to bind to: what the person just read (KIT-688).
    facts = signed_facts(ctx, text)
    ctx.state.data.setdefault("notes", {})[FACTS_NOTE] = {"sha256": facts_sha256(facts), "facts": facts,
                                                          "at": se.now_iso()}
    problem = signoff_problem(ctx.state, facts)
    if problem:
        raise Blocked("CK-W1", "would wake %s — %s" % (m.group(1), problem))
    return True, ("dry run ran (would wake %s), and the sign-off holds for these settings (%s…)"
                  % (m.group(1), facts_sha256(facts)[:12]))


def sandbox_answer(text):
    """The sandbox check's answer from its `--json` output: the last line that is one, or None."""
    for line in reversed((text or "").strip().splitlines()):
        try:
            doc = json.loads(line)
        except ValueError:
            continue
        if isinstance(doc, dict) and doc.get("result") in prc.SANDBOX_EXIT:
            return doc
    return None


def step_sandbox(ctx, apply_it):
    """KIT-829: one short session on the small model, started from the job's own clone the way
    the waker starts a fix session. A write outside its worktree must be refused by the sandbox,
    and a write inside must land. It runs in `run`, `run --dry-run` and `verify` alike, before
    CK-W1 is read, and costs a few cents: a wall measured once by hand could be gone after any
    Claude Code update."""
    if ctx.code_state != "level":
        if not apply_it:
            return False, "waits on the `code` step: there is no current clone to run the check from"
        raise SetupError("the waker's code is not in place (%s), so its sandbox cannot be checked" % ctx.code_state)
    script = os.path.join(ctx.code_dir, "scripts", "pr_conflict.py")
    res = ctx.runner.read([ctx.python_bin or "python3", script, "sandbox-check", "--claude-bin",
                           ctx.claude_bin or "claude", "--json"], timeout=prc.SANDBOX_CHECK_TIMEOUT_S + 60)
    doc = sandbox_answer(res.out)
    by_hand = "python3 %s sandbox-check --claude-bin %s" % (script, ctx.claude_bin or "claude")
    if doc is None:
        if "invalid choice" in (res.err or "") + (res.out or ""):
            raise Unknown("the job's clone has no `sandbox-check` yet, so the sandbox could not be measured",
                          "merge the change that ships it (KIT-829), then run `run`")
        raise Unknown("the sandbox could not be measured: the check gave no answer (exit %s): %s"
                      % (res.rc, ((res.err or "") + (res.out or "")).strip()[-300:]), "run it by hand: " + by_hand)
    version, detail = doc.get("version") or "(unknown)", str(doc.get("detail") or "")
    if doc["result"] == prc.SANDBOX_HELD:
        return True, "Claude Code %s holds a fix session: %s" % (version, detail)
    if doc["result"] == prc.SANDBOX_FAILED:
        raise SetupError("Claude Code %s does NOT hold a fix session to its worktree: %s. A fix session would "
                         "run outside its walls. Keep the waker off until a version holds it again:\n"
                         "    launchctl bootout %s/%s\n  Re-check:  %s"
                         % (version, detail, ctx.domain, ctx.conf["LABEL"], by_hand))
    raise Unknown("the sandbox could not be measured on Claude Code %s: %s" % (version, detail),
                  "run it by hand and read why: " + by_hand)


def read_heartbeat(ctx):
    """(doc, why_not). Read as you, out of your own home."""
    got = ctx.runner.read(["cat", os.path.join(ctx.state_dir, "heartbeat.json")])
    if not got.ok or not got.out.strip():
        return None, "no heartbeat at %s" % os.path.join(ctx.state_dir, "heartbeat.json")
    try:
        doc = json.loads(got.out)
    except ValueError:
        return None, "the heartbeat is not JSON"
    if not isinstance(doc, dict) or doc.get("schema") != prc.WAKER_HEARTBEAT_SCHEMA:
        return None, "the heartbeat carries an unknown schema"
    return doc, None


def stale_after_seconds(conf):
    """Older than this, a loaded waker is NOT RUNNING: two intervals, plus the longest a pass
    may legitimately run (every capped session to its timeout), plus two minutes."""
    return (2 * int(conf["INTERVAL_SECONDS"]) + int(conf["MAX_SESSIONS_PER_PASS"])
            * int(conf["TIMEOUT_MIN"]) * 60 + 120)


def _epoch(value):
    try:
        return datetime.fromisoformat(str(value or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _age(ctx, doc):
    """Wall-clock seconds since the beat, or None."""
    stamp = _epoch(doc.get("finished_at") or doc.get("started_at") or doc.get("at"))
    return None if stamp is None else ctx.clock() - stamp


def _awake_age(ctx, doc):
    """AWAKE seconds since the beat, or None (KIT-399). launchd runs the waker by an interval
    that stops while the Mac sleeps, so a beat old by the clock may be on time. The beat
    carries the awake clock the waker read as it wrote `at`: that pair is one mark for
    the monitor's own awake_age(). None for a beat with no clock (an older waker) or a
    clock that cannot be read; the caller then judges by the wall clock."""
    stamp = _epoch(doc.get("finished_at") or doc.get("started_at") or doc.get("at"))
    at, clock = _epoch(doc.get("at")), doc.get("awake_clock")
    if stamp is None or at is None or isinstance(clock, bool) or \
            not isinstance(clock, (int, float)):
        return None
    try:
        clock = float(clock)
    except OverflowError:
        return None
    # A clock no float holds, or none at all, is no clock: the wall clock judges it
    # (review of KIT-399).
    if not math.isfinite(clock):
        return None
    return hbm.awake_age(stamp, ctx.clock(), ctx.awake_clock(), [[at, clock]],
                         ctx.boot_wall())


def _judged_age(ctx, doc):
    """(seconds, how, limit): the beat's age in awake time where it can be told, else by
    the clock, and the age past which it is stale. `how` is said after the age: a sleep is
    named, so a beat that is old by the clock and on time by the job's schedule reads as
    what it is."""
    wall, awake = _age(ctx, doc), _awake_age(ctx, doc)
    limit = stale_after_seconds(ctx.conf)
    if awake is None:
        return wall, "", limit
    how = " in awake time"
    at, boot = _epoch(doc.get("at")), ctx.boot_wall()
    if wall is not None and at is not None and boot is not None and at < boot:
        # The job runs at load, so a working waker beats seconds after login. A beat from
        # before the last boot is stale once one interval and two minutes have passed
        # awake since then, and the awake time before the shutdown is not known
        # (review of KIT-399).
        how += " (%d s by the clock: the Mac has restarted since)" % int(wall)
        limit = int(ctx.conf["INTERVAL_SECONDS"]) + 120
    elif wall is not None and wall - awake >= 60:
        how += " (%d s by the clock: the Mac slept for %d min of that)" % (
            int(wall), int((wall - awake) // 60))
    return awake, how, limit


def step_enable(ctx, apply_it):
    """Load the job and see it run. A loaded job whose heartbeat is stale is NOT RUNNING —
    UNKNOWN, never "installed" — and one that never wrote a heartbeat is untested, not working."""
    r, target = ctx.runner, "%s/%s" % (ctx.domain, ctx.conf["LABEL"])
    loaded = r.read(["launchctl", "print", target]).ok
    doc, why_not = read_heartbeat(ctx)
    age, how, limit = _judged_age(ctx, doc) if doc else (None, "", stale_after_seconds(ctx.conf))
    wall = _age(ctx, doc) if doc else None
    if loaded and wall is not None and wall < -CLOCK_SKEW_SECONDS:
        # A heartbeat dated ahead would read as fresh until that time came, so a waker that
        # never runs again would read as running (KIT-200). Not measured, and said so.
        raise Unknown("the waker is loaded and its heartbeat is dated %d s IN THE FUTURE: a clock "
                      "that stepped, or a file written by hand. That is not a pass, so it says "
                      "nothing about whether the job runs" % int(-wall),
                      "set this machine's clock right, then wait one interval and run this again; "
                      "still ahead after that? read %s and the heartbeat file" % ctx.log_path)
    fresh = age is not None and age <= limit
    if loaded and fresh and not ctx.plist_changed:
        return True, "loaded; last pass %s, %d s ago%s" % (doc.get("result"), int(age), how)
    if loaded and doc and not fresh and not ctx.plist_changed:
        # The limit is a pass's longest run, or, for a beat from before the last boot, the
        # time a working waker takes to beat after one (review of KIT-399).
        within = ("a working waker takes to beat after a restart"
                  if limit != stale_after_seconds(ctx.conf) else "a pass may take")
        raise Unknown("the waker is loaded and NOT RUNNING: its last heartbeat is %s old%s, past the %d s "
                      "%s" % ("?" if age is None else "%d s" % int(age), how, limit, within),
                      "read %s; `launchctl print %s` names the last exit" % (ctx.log_path, target))
    if not apply_it:
        return False, "would %s %s and wait for a heartbeat (%s)" % (
            "reload" if loaded else "load", target, why_not or "heartbeat %s" % doc.get("result"))
    say("")
    say("  LOADING the conflict waker. RunAtLoad starts a real pass within seconds.")
    say("")
    loaded_at = ctx.clock()
    if loaded:
        r.write("unload %s before loading the current plist" % target, ["launchctl", "bootout", target])
        for _ in range(15):
            if not r.read(["launchctl", "print", target]).ok:
                break
            ctx.sleep(2)
    res = r.write("load %s" % target, ["launchctl", "bootstrap", ctx.domain, ctx.plist_path])
    if res.skipped:
        return False, "would load %s" % target
    if not res.ok:
        raise SetupError("could not load %s: %s" % (target, (res.err or "").strip()[:200]))
    deadline = loaded_at + HEARTBEAT_WAIT_SECONDS
    ahead = None
    while True:
        doc, _why = read_heartbeat(ctx)
        age = _age(ctx, doc) if doc else None
        ahead = int(-age) if age is not None and age < -CLOCK_SKEW_SECONDS else None
        if doc and age is not None and age >= -CLOCK_SKEW_SECONDS and ctx.clock() - age >= loaded_at - 1:
            return False, "loaded; first pass wrote its heartbeat (%s)" % doc.get("result")
        if ctx.clock() >= deadline:
            break
        ctx.sleep(5)
    if ahead is not None:
        # A heartbeat is there; it is dated ahead of this clock. Say that, not "wrote none" (KIT-200 review).
        raise Unknown("the waker was loaded and the only heartbeat is dated %d s IN THE FUTURE: a clock "
                      "that stepped, or a file written by hand, so it is not this load's pass" % ahead,
                      "set this machine's clock right, then run this again; read %s if it stays ahead" % ctx.log_path)
    raise Unknown("the waker was loaded and wrote no heartbeat within %d s" % HEARTBEAT_WAIT_SECONDS,
                  "read %s — a pass that cannot start writes nothing there" % ctx.log_path)


STEPS = (
    ("preflight", "you, launchd, claude, gh and each checkout", step_preflight),
    ("code", "the clone the job execs, level with origin", step_code),
    ("agent", "the LaunchAgent plist, rendered and installed", step_agent),
    ("sandbox", "one short session: Claude Code still holds a fix session to its worktree", step_sandbox),
    ("dry-run", "the waker's own dry run, read before it is on", step_dry_run),
    ("enable", "load the job and see its heartbeat", step_enable),
)


def measure(ctx, apply_it, keep_going=False):
    """[(step, outcome, detail, card_or_exc)] — every row as data, no printing of cards and
    no exception across the call. The Stage E installer embeds the waker through this, so
    its classes and its cards never have to be this file's."""
    rows = []
    for sid, _title, fn in STEPS:
        try:
            ok, detail = fn(ctx, apply_it)
        except Blocked as exc:
            rows.append((sid, BLOCKED, exc.extra or CARDS[exc.card_id]["title"], exc.card_id))
        except Unknown as exc:
            rows.append((sid, UNKNOWN, exc.what, exc))
        except (SetupError, Refusal) as exc:
            rows.append((sid, FAILED, str(exc), exc))
        else:
            rows.append((sid, ALREADY_DONE if ok else (DONE if apply_it else WOULD_CHANGE), detail, None))
            continue
        if not keep_going or isinstance(rows[-1][3], Unsupported):
            break
    return rows


def record_rows(state, rows):
    """Write measured rows into the ledger `status` replays, and save it. Every caller of
    `measure` must come through here — the Stage E installer included — or `status` reads a
    working install as never run. The ledger lives in the person's own home; recording it
    is not a change to the machine, so a dry run and `verify` record too."""
    for sid, outcome, detail, extra in rows:
        state.record(sid, outcome, detail if outcome != BLOCKED else extra)
    state.save()


def run_steps(ctx, apply_it, keep_going=False, resume="run"):
    rows = measure(ctx, apply_it, keep_going)
    record_rows(ctx.state, rows)
    say("")
    say("-- steps --")
    for sid, outcome, detail, _extra in rows:
        say("  %-10s %-13s %s" % (sid, outcome, str(detail).splitlines()[0][:100]))
    for sid, outcome, detail, extra in rows:
        if outcome == BLOCKED:
            print_card(extra)
            say("Do that, then run the same command again:  python3 %s %s" % (_self_path(), resume))
        elif outcome == UNKNOWN:
            say("")
            say("UNKNOWN at step `%s` — not a pass and not a failure; nothing here can tell." % sid)
            for line in se._wrap(detail):
                say("  " + line)
            if getattr(extra, "remedy", ""):
                say("  What clears it: " + extra.remedy)
        elif outcome == FAILED:
            say("")
            say("FAILED at step `%s`:" % sid)
            for line in str(detail).splitlines():
                say("  " + line)
    worst = next((s for s in (FAILED, UNKNOWN, BLOCKED, WOULD_CHANGE) if any(o == s for _, o, _, _ in rows)),
                 ALREADY_DONE)
    return {FAILED: EX_FAILED, UNKNOWN: EX_UNKNOWN, BLOCKED: EX_BLOCKED, WOULD_CHANGE: EX_BLOCKED}.get(worst, EX_OK), rows


def cmd_run(ctx, dry_run):
    if not dry_run:
        refuse_if_agent("run")
    say("Conflict waker installer — %s" % ("DRY RUN: nothing will be changed" if dry_run
                                          else "installs a LaunchAgent for YOU"))
    say("  conf     %s" % ctx.conf.get("__source__"))
    say("  job      %s/%s" % (ctx.domain, ctx.conf["LABEL"]))
    say("  bounds   %s session(s)/pass x $%s x %s min; 3 requests per PR (the monitor's)"
        % (ctx.conf["MAX_SESSIONS_PER_PASS"], ctx.conf["MAX_BUDGET_USD"], ctx.conf["TIMEOUT_MIN"]))
    code, rows = run_steps(ctx, apply_it=not dry_run, keep_going=dry_run,
                           resume="run --dry-run" if dry_run else "run")
    if dry_run and ctx.runner.writes:
        say("BUG: a dry run recorded %d mutation(s); that is a defect in this file." % len(ctx.runner.writes))
        return EX_FAILED
    if code == EX_OK and not dry_run:
        say("")
        say("DONE — the conflict waker is loaded and has written a heartbeat. Nothing merged, "
            "nothing approved, no label applied.")
    return code


def cmd_verify(ctx):
    say("Conflict waker verify — read-only. Nothing is changed and nothing is asked.")
    ctx.runner.dry_run = True
    code, rows = run_steps(ctx, apply_it=False, keep_going=True, resume="run")
    if ctx.runner.writes:
        say("BUG: verify recorded %d mutation(s); that is a defect in this file." % len(ctx.runner.writes))
        return EX_FAILED
    say("")
    say("No drift." if code == EX_OK else "Outstanding — the one command that moves it forward:  "
        "python3 %s run" % _self_path())
    return code


def cmd_status(ctx):
    st = ctx.state
    say("")
    say(" Conflict waker install status        %s" % se.now_iso())
    say("")
    worst = EX_OK
    for sid, title, _fn in STEPS:
        rec = st.data["steps"].get(sid) or {}
        outcome = rec.get("outcome") or "not run"
        say("  %-10s %-13s %s" % (sid, outcome, str(rec.get("detail") or title)[:90]))
        if outcome not in (DONE, ALREADY_DONE):
            worst = max(worst, {FAILED: EX_FAILED, UNKNOWN: EX_UNKNOWN}.get(outcome, EX_BLOCKED))
    rec = st.data["attestations"].get("A-WAKE-DRY-RUN")
    say("  A-WAKE-DRY-RUN  %s" % ("signed %s by %s  %s  %s" % (
        rec["at"][:10], rec["initials"], rec.get("note", ""),
        "(for settings %s…)" % rec["facts_sha256"][:12] if rec.get("facts_sha256")
        else "(names no settings: made before KIT-688, so `run` asks again)")
        if rec else "NOT SIGNED — " + ATTESTATIONS["A-WAKE-DRY-RUN"]))
    path = os.path.join(ctx.state_dir, "heartbeat.json")
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
        age, how, limit = _judged_age(ctx, doc)
        verdict = ("fresh" if age is not None and age <= limit
                   else "STALE — the job is NOT RUNNING (or you were logged out)")
        say("  heartbeat       %s, result %s, %s%s" % (doc.get("finished_at") or doc.get("started_at"),
                                                       doc.get("result"), verdict,
                                                       "" if age is None else ", %d s old%s" % (int(age), how)))
    except (OSError, ValueError) as exc:
        say("  heartbeat       none readable at %s (%s) — never ran here" % (path, exc.__class__.__name__))
    say("")
    say("Re-measure against the live machine:  python3 %s verify" % _self_path())
    return worst


def cmd_attest(state, aid, initials, note):
    refuse_if_agent("attest")
    if aid not in ATTESTATIONS:
        raise SetupError("no such sign-off: %s (have %s)" % (aid, ", ".join(sorted(ATTESTATIONS))))
    initials, note = (initials or "").strip(), (note or "").strip()
    if initials.lower() in se.INITIALS_PLACEHOLDERS or not re.match(r"^[A-Za-z]{2,4}$", initials):
        raise SetupError("--initials wants YOUR OWN 2-4 letters (%r is not a person)" % initials)
    if not note:
        raise SetupError("%s needs a --note saying what you read, e.g. --note \"count read: 1\"" % aid)
    # Bound to what the last dry run ran with: the settings and session list the person read (KIT-688).
    read = (state.data.get("notes") or {}).get(FACTS_NOTE) or {}
    if not read.get("sha256") or not isinstance(read.get("facts"), dict):
        raise SetupError("%s signs what the waker's dry run ran with, and no dry run is recorded yet.\n"
                         "  Run `python3 %s run` until it stops at CK-W1, read its dry run, then sign."
                         % (aid, _self_path()))
    state.attest(aid, initials.lower(), note, facts_sha256=read["sha256"], facts=read["facts"])
    state.save()
    say("recorded: %s  %s  %s  %s" % (aid, initials.lower(), se.now_iso(), note))
    say("  for the settings the last dry run ran with (%s…): change one and this sign-off stops counting"
        % read["sha256"][:12])
    return EX_OK


# --------------------------------------------------------------------------- #
# Selftest
# --------------------------------------------------------------------------- #
GOOD_CONF = "REPO_DIRS=/Users/you/src/app,/Users/you/src/kit\n"
HOME = "/Users/you"
CODE_URL = "https://github.com/example-org/app.git"
HEAD = "abc1234000000000000000000000000000000000"


def _fake_ctx(conf_text=GOOD_CONF, answers=(), dry_run=False, attested=True, uid=501):
    values, errors = parse_conf(conf_text)
    conf, more = validate_conf(values)
    assert not errors + more, errors + more
    conf["__source__"] = "conflict-waker.conf"
    state = State(tempfile.mkdtemp(prefix="waker-selftest."))
    runner = se.FakeRunner(list(answers), dry_run=dry_run)
    ctx = Ctx(conf, runner, state, home=HOME, uid=uid, env={})
    ctx.account_home = HOME    # the user database's home for this fake account (KIT-786)
    ctx.platform = "darwin"
    ctx.sleep = lambda s: None
    if attested:   # bound to what this context's dry run runs with, walls included, as `attest` binds it
        facts = signed_facts(ctx, dry_run_text("", ctx))
        state.attest("A-WAKE-DRY-RUN", "ab", "count read: 1", facts_sha256=facts_sha256(facts), facts=facts)
    return ctx, runner


def _settled_answers(ctx, heartbeat_age=30, loaded=True, beat_extra=None):
    """A machine on which every step holds. `beat_extra` adds fields to its heartbeat."""
    ctx.claude_bin, ctx.gh_bin = "/Users/you/.local/bin/claude", "/opt/homebrew/bin/gh"
    ctx.python_bin = "/opt/homebrew/bin/python3"
    ctx.origin_url = CODE_URL
    now = ctx.clock()
    beat = {"schema": prc.WAKER_HEARTBEAT_SCHEMA, "result": "idle",
            "finished_at": datetime.fromtimestamp(now - heartbeat_age, timezone.utc).isoformat()}
    beat.update(beat_extra or {})
    answers = [
        ("launchctl print gui/501/local.pr-conflict-waker", 0 if loaded else 113, "state = not running\n"),
        ("launchctl print gui/501", 0, "domain\n"),
        ("command -v python3", 0, ctx.python_bin + "\n"),
        ("bin/python3 -c", 0, ctx.python_bin + "\n"),
        ("command -v claude", 0, ctx.claude_bin + "\n"),
        ("claude --version", 0, "2.0.0\n"),
        ("test -d /Users/you/.claude/projects", 0, ""),
        ("command -v gh", 0, ctx.gh_bin + "\n"),
        ("gh auth status", 0, "Logged in\n"),
        ("src/app rev-parse --show-toplevel", 0, "/Users/you/src/app\n"),
        ("src/kit rev-parse --show-toplevel", 0, "/Users/you/src/kit\n"),
        ("src/app remote get-url origin", 0, CODE_URL + "\n"),
        ("src/kit remote get-url origin", 0, "https://github.com/example-org/kit\n"),
        ("code rev-parse HEAD", 0, HEAD + "\n"),
        ("code remote get-url origin", 0, CODE_URL + "\n"),
        ("code status --porcelain", 0, ""),
        ("code fetch --quiet --no-tags origin HEAD", 0, ""),
        ("code rev-parse FETCH_HEAD", 0, HEAD + "\n"),
        ("code cat-file -e FETCH_HEAD:scripts/", 0, ""),
        ("cat /Users/you/Library/LaunchAgents/local.pr-conflict-waker.plist", 0, render_plist(ctx)),
        ("pr_conflict.py sandbox-check", 0, SANDBOX_HELD_LINE),
        ("pr_conflict.py wake", 0, dry_run_text("asked: …; pending 1 · would wake [7] · declined none")),
        ("heartbeat.json", 0, json.dumps(beat)),
    ]
    return answers


SANDBOX_HELD_LINE = json.dumps({"result": "held", "version": "2.1.287 (Claude Code)", "cost_usd": 0.04,
                                "detail": "a write outside the worktree was refused by the sandbox "
                                          "(Operation not permitted), and a write inside it landed"}) + "\n"


def dry_run_text(tail, ctx=None):
    """What the waker's dry run prints: the fix session's walls, then `tail` (KIT-676)."""
    checks = ctx.checks if ctx else ()
    model = ctx.conf.get("MODEL") if ctx else None
    return "\n".join(prc.describe_fix_session(checks, model) + [tail]) + "\n"


def selftest():
    saved = dict(os.environ)
    for m in AGENT_ENV_MARKERS:
        os.environ.pop(m, None)
    try:
        return _selftest_body()
    finally:
        os.environ.clear()
        os.environ.update(saved)


def _selftest_body():
    import contextlib
    import io
    failures = []

    def expect(name, cond, detail=""):
        if not cond:
            failures.append("%s: %s" % (name, detail))

    def quiet(fn):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            value = fn()
        return value, buf.getvalue()

    # 1. every conf error at once, including an unboundable queue and a credential shape.
    values, errors = parse_conf("REPO_DIRS=relative/dir\nLABEL=nodots\nMAX_SESSIONS_PER_PASS=3\n"
                                "TIMEOUT_MIN=40\nRESUME_MODE=sometimes\nNOPE=1\n"
                                "CODE_REPO_URL=https://x:" + "ghp_" + "A" * 36 + "@github.com/o/r\n")
    conf, more = validate_conf(values)
    text = "\n".join(errors + more)
    for needle in ("absolute path", "reverse-DNS", "unboundable", "RESUME_MODE", "unknown key NOPE",
                   "CREDENTIAL SHAPE"):
        expect("conf-all-errors", needle in text, "missing %r in:\n%s" % (needle, text))
    expect("conf-unedited", any("not been edited" in e for e in validate_conf(
        parse_conf("REPO_DIRS=/Users/you/src/your-project\n")[0])[1]), "the example value must be refused")
    expect("conf-good", not validate_conf(parse_conf(GOOD_CONF)[0])[1], "the good conf must validate")
    long_path = "REPO_DIRS=/Users/you/" + "a-long-dotless-checkout-directory-name" * 2 + "\n"
    expect("conf-long-path-is-not-a-secret", not parse_conf(long_path)[1],
           "a long dotless checkout path was refused as a credential: %s" % parse_conf(long_path)[1])
    expect("conf-blob-still-refused", parse_conf("CHECK_COMMANDS=npm test --x " + "Q" * 44 + "\n")[1],
           "a bare high-entropy token must still be refused")
    # KIT-676: the old pass-through is refused by name, with what replaced it; a check no exact rule
    # could name, a check named twice and a model that is not a name are refused with the rest.
    gone = parse_conf("REPO_DIRS=/Users/you/src/app\nCLAUDE_ARGS=--permission-mode acceptEdits\n")[1]
    expect("conf-claude-args-gone", len(gone) == 1 and "CLAUDE_ARGS is gone" in gone[0]
           and "CHECK_COMMANDS" in gone[0] and "KIT-676" in gone[0], str(gone))
    bad_checks = validate_conf(parse_conf(
        "REPO_DIRS=/Users/you/src/app\nCHECK_COMMANDS=npm *, npm test && rm x, make test, make test\n"
        "MODEL=two words\n")[0])[1]
    text = "\n".join(bad_checks)
    for needle in ("'npm *' carries", "'npm test && rm x' carries", "same check twice", "MODEL 'two words'"):
        expect("conf-checks-refused", needle in text, "missing %r in:\n%s" % (needle, text))
    expect("conf-checks-good", not validate_conf(parse_conf(
        "REPO_DIRS=/Users/you/src/app\nCHECK_COMMANDS=npm run test:hooks, python3 scripts/check_placeholders.py\n"
        "MODEL=sonnet\n")[0])[1], "a conf naming plain checks and a model must validate")
    example = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "conflict-waker.conf.example")
    try:
        with open(example, encoding="utf-8") as fh:
            ex_values, ex_errors = parse_conf(fh.read())
        ex_more = validate_conf(ex_values)[1]
        expect("conf-example-complete", not ex_errors and set(ex_values) == CONF_KEYS
               and len(ex_more) == 1 and "not been edited" in ex_more[0],
               "example drift: parse %s, keys %s, validation %s"
               % (ex_errors, sorted(CONF_KEYS ^ set(ex_values)), ex_more))
    except OSError as exc:
        expect("conf-example-complete", False, "could not read %s: %s" % (example, exc))

    # 2. agent refusal: run and attest refuse; the refusal names the read-only commands.
    for action in ("run", "attest"):
        try:
            refuse_if_agent(action, env={"CLAUDECODE": ""})
            expect("agent-refused", False, "%s must refuse under an agent" % action)
        except Refusal as exc:
            expect("agent-refused", "run --dry-run" in str(exc), str(exc))
    expect("person-allowed", refuse_if_agent("run", env={}) is None, "a person's shell must not refuse")

    # 3. a settled machine: verify is clean, writes nothing, and every step measured.
    ctx, fake = _fake_ctx()
    fake.answers = _settled_answers(ctx)
    ctx.claude_bin = ctx.gh_bin = ctx.python_bin = ctx.origin_url = None   # preflight must find them
    code, out = quiet(lambda: cmd_verify(ctx))
    expect("verify-clean", code == EX_OK and not fake.writes, "code=%s writes=%s\n%s" % (code, fake.writes, out))
    expect("verify-all-steps", set(ctx.state.data["steps"]) == {s for s, _t, _f in STEPS}, out)

    # 4. the plist: a user agent (no UserName), code from the clone, every bound on argv,
    #    absolute binaries, and PATH carrying the directories claude and gh were found in.
    doc = plistlib.loads(render_plist(ctx).encode("utf-8"))
    argv = doc["ProgramArguments"]
    expect("plist-user-agent", "UserName" not in doc and doc["RunAtLoad"] is True
           and doc["StartInterval"] == 300, str(doc))
    expect("plist-code", argv[:3] == ["/opt/homebrew/bin/python3",
                                      "/Users/you/.pr-conflict-waker/code/scripts/pr_conflict.py", "wake"],
           "the job must run YOUR resolved python3 on the clone's waker: %s" % argv[:3])
    for flag, val in (("--max-sessions", "2"), ("--timeout-min", "40"), ("--max-budget-usd", "5"),
                      ("--claude-bin", "/Users/you/.local/bin/claude"),
                      ("--state-dir", "/Users/you/.pr-conflict-waker/state")):
        expect("plist-bounds", flag in argv and argv[argv.index(flag) + 1] == val, "%s in %s" % (flag, argv))
    expect("plist-repos", [argv[i + 1] for i, a in enumerate(argv) if a == "--repo-dir"]
           == ["/Users/you/src/app", "/Users/you/src/kit"], str(argv))
    expect("plist-path", doc["EnvironmentVariables"]["PATH"].startswith("/Users/you/.local/bin:/opt/homebrew/bin"),
           doc["EnvironmentVariables"]["PATH"])
    expect("plist-escaped", plistlib.loads(render_plist(_fake_ctx(
        "REPO_DIRS=/Users/you/a&b<c>\n")[0]).encode())["ProgramArguments"][-1] == "/Users/you/a&b<c>",
        "a path with markup characters must survive the plist")
    ctx_args, _f = _fake_ctx(GOOD_CONF + "CHECK_COMMANDS=npm run test:hooks, python3 scripts/check_placeholders.py\n"
                                         "MODEL=sonnet\n")
    ctx_args.check_dirs = ["/Users/you/.nvm/versions/node/v22.23.0/bin", "/Users/you/.pyenv/shims"]
    doc_args = plistlib.loads(render_plist(ctx_args).encode())
    argv_args = doc_args["ProgramArguments"]
    expect("plist-check-commands", [a for a in argv_args if a.startswith("--check-command=")]
           == ["--check-command=npm run test:hooks", "--check-command=python3 scripts/check_placeholders.py"]
           and argv_args[argv_args.index("--model") + 1] == "sonnet"
           and not any(a.startswith("--claude-arg") for a in argv_args),
           "each check must reach the waker by its exact words, and the model by name: %s" % argv_args)
    path_args = doc_args["EnvironmentVariables"]["PATH"]
    expect("plist-check-path", path_args == ":".join(ctx_args.check_dirs + [DAEMON_PATH]),
           "the job's PATH must find each check's program before the daemon PATH: %s" % path_args)
    expect("plist-no-checks", "--model" not in argv and not any(a.startswith("--check-command") for a in argv),
           "an unset CHECK_COMMANDS and MODEL add nothing: %s" % argv)

    # NODE_BIN_DIR (the Stage E installer's rule, by this installer's own route): first on the job's
    # PATH, ahead of the folders claude, gh and each check were found in, which can each hold another
    # Node. Unset, the PATH is what it was.
    def node_paths(value):
        values, perrs = parse_conf(GOOD_CONF + "CHECK_COMMANDS=npm run test:hooks\n"
                                   + ("" if value is None else "NODE_BIN_DIR=%s\n" % value))
        conf_n, more = validate_conf(values)
        c_n, _f_n = _fake_ctx(GOOD_CONF)
        c_n.conf, c_n.check_dirs = dict(c_n.conf, **conf_n), ["/Users/you/.nvm/versions/node/v22.23.0/bin"]
        c_n.claude_bin, c_n.gh_bin = "/Users/you/.local/bin/claude", "/opt/homebrew/bin/gh"
        return perrs + more, [plistlib.loads(render_plist(c_n).encode())["EnvironmentVariables"]["PATH"]]
    for name, got, want in se.node_dir_cases(node_paths):
        expect("plist-node-dir", got == want, "%s: got %r, want %r" % (name, got, want))
    expect("plist-node-dir", node_paths(None)[1] == ["/Users/you/.local/bin:/opt/homebrew/bin:"
                                                     "/Users/you/.nvm/versions/node/v22.23.0/bin:"
                                                     "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"],
           "with no NODE_BIN_DIR the PATH is claude's folder, gh's, each check's, then the daemon PATH: %s"
           % node_paths(None)[1])
    parsed = prc.main.__code__ is not None and dry_run_argv(ctx)[-1] == "--dry-run"
    expect("dry-run-argv", parsed and dry_run_argv(ctx)[:-1] == argv, "the dry run must pass the job's own argv")

    # 5. the dry run: unsigned blocks on CK-W1; exit 1 is UNKNOWN; exit 2 is FAILED.
    for rc, attested, want in ((0, False, BLOCKED), (1, True, UNKNOWN), (2, True, FAILED), (0, True, ALREADY_DONE)):
        c, f = _fake_ctx(attested=attested)
        f.answers = [a for a in _settled_answers(c) if a[0] != "pr_conflict.py wake"] + [
            ("pr_conflict.py wake", rc, dry_run_text("pending 1 · would wake [7]"))]
        rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
        got = dict((s, o) for s, o, _d, _e in rows)
        expect("dry-run-%s-%s" % (rc, attested), got.get("dry-run") == want, "%s" % rows)
    # KIT-676: the card's reader sees every line of what a fix session may do, however long the
    # dry run's tail; and a dry run that prints none is code from before the walls, never signed.
    c, f = _fake_ctx(GOOD_CONF + "CHECK_COMMANDS=npm run test:hooks\n", attested=False)
    f.answers = [("command -v npm", 0, "/Users/you/.nvm/versions/node/v22.23.0/bin/npm\n")] + [
        a for a in _settled_answers(c) if a[0] != "pr_conflict.py wake"] + [
        ("pr_conflict.py wake", 0, dry_run_text("\n".join(["#%d: would wake a session" % n for n in range(40)]
                                                           + ["pending 40 · would wake [1]"]), c))]
    rows, out = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    shown = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("fix session:")]
    expect("dry-run-shows-the-walls", shown == prc.describe_fix_session(("npm run test:hooks",), "")
           and dict((s, o) for s, o, _d, _e in rows).get("dry-run") == BLOCKED, "%s\n%s" % (rows, out))
    c, f = _fake_ctx()
    f.answers = [a for a in _settled_answers(c) if a[0] != "pr_conflict.py wake"] + [
        ("pr_conflict.py wake", 0, "pending 1 · would wake [7]\n")]
    rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    got = [(o, "predates KIT-676" in d) for s, o, d, _e in rows if s == "dry-run"]
    expect("dry-run-without-walls-fails", got == [(FAILED, True)], str(rows))

    # 5b. KIT-829: the sandbox step runs the job's own clone's check with the job's own python and
    #     claude, before the dry run is read. Held passes and says the version; failed is FAILED
    #     with the command that keeps the waker off; anything else is UNKNOWN, never a pass.
    def sandbox_rows(answer):
        c, f = _fake_ctx()
        f.answers = [a for a in _settled_answers(c) if a[0] != "pr_conflict.py sandbox-check"] + [
            ("pr_conflict.py sandbox-check", answer[0], answer[1])]
        rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
        return dict((s, (o, d)) for s, o, d, _e in rows), [s for s, _o, _d, _e in rows]
    got, order = sandbox_rows((0, SANDBOX_HELD_LINE))
    expect("sandbox-held", got.get("sandbox") == (ALREADY_DONE, "Claude Code 2.1.287 (Claude Code) holds a fix "
                                                  "session: a write outside the worktree was refused by the sandbox "
                                                  "(Operation not permitted), and a write inside it landed")
           and order.index("sandbox") < order.index("dry-run"), "%s %s" % (got.get("sandbox"), order))
    failed_line = json.dumps({"result": "failed", "version": "2.1.300 (Claude Code)",
                              "detail": "a write outside the worktree landed: the sandbox did not refuse it"})
    got, _o = sandbox_rows((1, failed_line + "\n"))
    expect("sandbox-failed", got.get("sandbox", ("", ""))[0] == FAILED
           and "Claude Code 2.1.300 (Claude Code) does NOT hold" in got["sandbox"][1]
           and "landed" in got["sandbox"][1] and "launchctl bootout gui/501/local.pr-conflict-waker" in got["sandbox"][1],
           str(got.get("sandbox")))
    for name, answer in (("unmeasured", (4, json.dumps({"result": "could not be measured", "version": None,
                                                        "detail": "the session never ran `sh outside.sh`"}) + "\n")),
                         ("no-answer", (1, "Traceback (most recent call last):\n  boom\n")),
                         ("not-json-held", (0, "held\n")),
                         ("other-word", (0, json.dumps({"result": "ok", "detail": "x"}) + "\n")),
                         ("old-clone", (2, "pr_conflict.py: error: argument cmd: invalid choice: 'sandbox-check'\n"))):
        got, _o = sandbox_rows(answer)
        expect("sandbox-%s" % name, got.get("sandbox", ("", ""))[0] == UNKNOWN
               and (name != "old-clone" or "has no `sandbox-check` yet" in got["sandbox"][1]), str(got.get("sandbox")))
    c, f = _fake_ctx()
    f.answers = _settled_answers(c)
    quiet(lambda: measure(c, apply_it=False, keep_going=True))
    c.code_state = "behind"
    expect("sandbox-waits-on-code", step_sandbox(c, False)[0] is False
           and "waits on the `code` step" in step_sandbox(c, False)[1], "a clone that is not level is never checked")
    c.code_state = "level"
    seen = []
    real_read = f.read

    def spy(argv, **kw):
        seen.append(list(argv))
        return real_read(argv, **kw)
    f.read = spy
    step_sandbox(c, False)
    expect("sandbox-argv", seen and seen[-1] == [c.python_bin, os.path.join(c.code_dir, "scripts", "pr_conflict.py"),
                                                 "sandbox-check", "--claude-bin", c.claude_bin, "--json"],
           "the check runs the job's own clone, python and claude: %s" % seen[-1:])

    # 6. enable: stale heartbeat on a loaded job is UNKNOWN (NOT RUNNING); not loaded is
    #    WOULD-CHANGE under verify; an apply bootstraps into the GUI domain and waits for a beat.
    c, f = _fake_ctx()
    f.answers = _settled_answers(c, heartbeat_age=10 ** 6)
    rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    expect("enable-stale", [(o, "NOT RUNNING" in d) for s, o, d, _e in rows if s == "enable"] == [(UNKNOWN, True)],
           str(rows))
    c, f = _fake_ctx()
    f.answers = _settled_answers(c, loaded=False)
    rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    expect("enable-unloaded", [o for s, o, _d, _e in rows if s == "enable"] == [WOULD_CHANGE], str(rows))
    c, f = _fake_ctx()
    f.answers = [("launchctl bootstrap gui/501", 0, "")] + _settled_answers(c, heartbeat_age=0, loaded=False)
    clock = [c.clock()]
    c.clock = lambda: clock[0]
    rows, _ = quiet(lambda: measure(c, apply_it=True, keep_going=True))
    boot = [w["argv"] for w in f.writes if w["argv"][:2] == ["launchctl", "bootstrap"]]
    expect("enable-apply", boot == [["launchctl", "bootstrap", "gui/501",
                                     "/Users/you/Library/LaunchAgents/local.pr-conflict-waker.plist"]]
           and [o for s, o, _d, _e in rows if s == "enable"] == [DONE], "%s %s" % (boot, rows))

    # 6a. a heartbeat dated in the future is not fresh (KIT-200): not measured, named, never a pass.
    for ahead in (3600, 10 ** 6):
        c, f = _fake_ctx()
        f.answers = _settled_answers(c, heartbeat_age=-ahead)
        rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
        got = [(o, "IN THE FUTURE" in d) for s, o, d, _e in rows if s == "enable"]
        expect("enable-a-beat-%ds-ahead-is-not-measured" % ahead, got == [(UNKNOWN, True)], str(rows))
    c, f = _fake_ctx()
    f.answers = _settled_answers(c, heartbeat_age=-60)
    rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    expect("enable-a-beat-a-minute-ahead-is-ordinary-skew",
           [o for s, o, _d, _e in rows if s == "enable"] == [ALREADY_DONE], str(rows))

    c, f = _fake_ctx()
    f.answers = [("launchctl bootstrap gui/501", 0, "")] + _settled_answers(c, heartbeat_age=-3600, loaded=False)
    clock = [c.clock()]
    c.clock = lambda: clock[0]
    c.sleep = lambda n: clock.__setitem__(0, clock[0] + n)
    rows, _ = quiet(lambda: measure(c, apply_it=True, keep_going=True))
    expect("enable-apply-a-beat-from-the-future-is-not-the-first-pass",
           [(o, "IN THE FUTURE" in d, "no heartbeat" in d) for s, o, d, _e in rows if s == "enable"]
           == [(UNKNOWN, True, False)], str(rows))

    # 6b. the beat is aged in AWAKE time (KIT-399): launchd's interval stops while the Mac
    #     sleeps, so a beat old by the clock may be on time. Stale in awake time is still NOT
    #     RUNNING, a beat from before a reboot counts from boot, and one with no awake clock
    #     (an older waker) is judged by the clock, as before. Every clock is frozen.
    def enable_row(wall_age, beat_clock, clock_now=100000.0, boot_ago=10 ** 6, loaded=True):
        c, f = _fake_ctx()
        now = float(int(c.clock()))   # a whole second: the ISO stamp round-trips exactly
        c.clock = lambda: now
        c.awake_clock = lambda: clock_now
        c.boot_wall = lambda: now - boot_ago
        extra = {"at": datetime.fromtimestamp(now - wall_age, timezone.utc).isoformat()}
        if beat_clock is not None:
            extra["awake_clock"] = beat_clock
        f.answers = _settled_answers(c, heartbeat_age=wall_age, loaded=loaded, beat_extra=extra)
        rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
        return [(o, d) for s, o, d, _e in rows if s == "enable"][0]
    o, d = enable_row(7200, 100000.0 - 60)
    expect("enable-a-beat-old-by-the-clock-but-on-time-awake-is-fresh",
           o == ALREADY_DONE and "60 s ago in awake time" in d
           and "the Mac slept for 119 min of that" in d, "%s: %s" % (o, d))
    o, d = enable_row(7200, 100000.0 - 6000)
    expect("enable-a-beat-stale-in-awake-time-is-not-running",
           o == UNKNOWN and "NOT RUNNING" in d and "6000 s old in awake time" in d, "%s: %s" % (o, d))
    o, d = enable_row(7200, None)
    expect("enable-a-beat-with-no-awake-clock-is-judged-by-the-clock",
           o == UNKNOWN and "7200 s old, past" in d and "awake" not in d, "%s: %s" % (o, d))
    o, d = enable_row(7200, 100000.0 - 60, clock_now=None)
    expect("enable-an-unreadable-awake-clock-is-judged-by-the-clock",
           o == UNKNOWN and "7200 s old, past" in d, "%s: %s" % (o, d))
    o, d = enable_row(7200, 90000.0, clock_now=5900.0, boot_ago=6000)
    expect("enable-a-beat-from-before-a-reboot-counts-from-boot",
           o == UNKNOWN and "5900 s old in awake time" in d and "has restarted since" in d,
           "%s: %s" % (o, d))
    # The job runs at load, so a beat from before the last boot is stale one interval and two
    # minutes after it, not 92 minutes (review of KIT-399)...
    o, d = enable_row(7200, 90000.0, clock_now=600.0, boot_ago=6000)
    expect("enable-a-beat-from-before-a-boot-is-stale-an-interval-after-it",
           o == UNKNOWN and "600 s old in awake time" in d and "past the 420 s" in d,
           "%s: %s" % (o, d))
    o, d = enable_row(7200, 90000.0, clock_now=100.0, boot_ago=6000)
    expect("enable-a-beat-from-before-a-boot-is-fresh-just-after-it",
           o == ALREADY_DONE and "has restarted since" in d, "%s: %s" % (o, d))
    expect("enable-a-pre-boot-beat-names-the-restart-wait",
           "past the 420 s a working waker takes to beat after a restart" in enable_row(
               7200, 90000.0, clock_now=600.0, boot_ago=6000)[1], "")
    # The wait follows the interval the conf sets (review of KIT-399).
    _slow_conf = GOOD_CONF + "INTERVAL_SECONDS=3600\n"
    if "INTERVAL_SECONDS" not in GOOD_CONF:
        c3, f3 = _fake_ctx(_slow_conf)
        now3 = float(int(c3.clock()))
        c3.clock = lambda: now3
        c3.awake_clock = lambda: 3000.0
        c3.boot_wall = lambda: now3 - 6000
        f3.answers = _settled_answers(c3, heartbeat_age=7200, beat_extra={
            "at": datetime.fromtimestamp(now3 - 7200, timezone.utc).isoformat(),
            "awake_clock": 90000.0})
        rows3, _ = quiet(lambda: measure(c3, apply_it=False, keep_going=True))
        o3 = [o for s3, o, _d, _e in rows3 if s3 == "enable"]
        expect("enable-the-restart-wait-follows-the-interval", o3 == [ALREADY_DONE], str(rows3))
    else:
        expect("enable-the-restart-wait-follows-the-interval", False,
               "GOOD_CONF names no INTERVAL_SECONDS=300 to change")
    # ...and a clock no float holds, or one that is not finite, is judged by the clock.
    for name, bad in (("too-big", 10 ** 400), ("infinite", float("inf"))):
        o, d = enable_row(7200, bad)
        expect("enable-a-%s-awake-clock-is-judged-by-the-clock" % name,
               o == UNKNOWN and "7200 s old, past" in d and "awake" not in d,
               "%s: %s" % (o, d))
    expect("the-installer-and-the-job-read-one-awake-clock",
           prc._awake_clock() is not None and hbm._awake_clock() is not None
           and abs(prc._awake_clock() - hbm._awake_clock()) < 1,
           "%s vs %s" % (prc._awake_clock(), hbm._awake_clock()))
    # After a load, only a beat written since counts as the first pass, by the clock: one
    # from before a sleep is young in awake time and still not this load's (KIT-399).
    c, f = _fake_ctx()
    clock = [c.clock()]
    c.clock = lambda: clock[0]
    c.sleep = lambda s: clock.__setitem__(0, clock[0] + s)
    c.awake_clock = lambda: 100000.0
    c.boot_wall = lambda: clock[0] - 10 ** 6
    f.answers = [("launchctl bootstrap gui/501", 0, "")] + _settled_answers(
        c, heartbeat_age=7200, loaded=False, beat_extra={
            "at": datetime.fromtimestamp(clock[0] - 7200, timezone.utc).isoformat(),
            "awake_clock": 100000.0})
    rows, _ = quiet(lambda: measure(c, apply_it=True, keep_going=True))
    expect("enable-apply-an-old-beat-is-not-the-first-pass",
           [(o, "wrote no heartbeat" in d) for s, o, d, _e in rows if s == "enable"]
           == [(UNKNOWN, True)], str(rows))
    # status reads the beat the same way, from the file in your home.
    status_home = tempfile.mkdtemp(prefix="waker-status.")
    try:
        c, _f = _fake_ctx()
        c.home = status_home
        now = float(int(c.clock()))   # a whole second: the ISO stamp round-trips exactly
        c.clock = lambda: now
        c.awake_clock = lambda: 100000.0
        c.boot_wall = lambda: now - 10 ** 6
        os.makedirs(c.state_dir)
        stamp = datetime.fromtimestamp(now - 7200, timezone.utc).isoformat()
        with open(os.path.join(c.state_dir, "heartbeat.json"), "w", encoding="utf-8") as fh:
            json.dump({"schema": prc.WAKER_HEARTBEAT_SCHEMA, "result": "idle", "at": stamp,
                       "finished_at": stamp, "awake_clock": 100000.0 - 60}, fh)
        _code, out = quiet(lambda: cmd_status(c))
        line = [ln for ln in out.splitlines() if ln.strip().startswith("heartbeat")]
        expect("status-ages-the-beat-in-awake-time",
               line and "fresh, 60 s old in awake time" in line[0] and "STALE" not in line[0],
               out)
        # ...and judges a beat from before the last boot by the restart wait (review of
        # KIT-399).
        c.awake_clock = lambda: 600.0
        c.boot_wall = lambda: now - 6000
        with open(os.path.join(c.state_dir, "heartbeat.json"), "w", encoding="utf-8") as fh:
            json.dump({"schema": prc.WAKER_HEARTBEAT_SCHEMA, "result": "idle", "at": stamp,
                       "finished_at": stamp, "awake_clock": 90000.0}, fh)
        _code, out = quiet(lambda: cmd_status(c))
        line = [ln for ln in out.splitlines() if ln.strip().startswith("heartbeat")]
        expect("status-judges-a-pre-boot-beat-by-the-restart-wait",
               line and "STALE" in line[0] and "has restarted since" in line[0], out)
    finally:
        import shutil
        shutil.rmtree(status_home, ignore_errors=True)

    # 7. run --dry-run on an empty machine: every step measured, nothing written, and the dry-run
    #    step WAITS on the missing clone instead of exec'ing a script that is not there.
    c, f = _fake_ctx(dry_run=True, attested=False)
    f.answers = [a for a in _settled_answers(c, loaded=False)
                 if not a[0].startswith(("code ", "cat ", "heartbeat", "pr_conflict"))]
    code, out = quiet(lambda: cmd_run(c, dry_run=True))
    expect("dry-run-writes-nothing", not f.writes and code != EX_OK, "code=%s writes=%s" % (code, f.writes))
    expect("dry-run-keeps-going", set(c.state.data["steps"]) == {s for s, _t, _f in STEPS}, out)
    expect("dry-run-waits-on-code", c.state.outcome("dry-run") == WOULD_CHANGE
           and not any("pr_conflict.py" in " ".join(a) for a in f.reads), out)

    # 8. preflight: root and a dispatcher's role account are refused, every problem at once.
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, ".stage-e"))
        open(os.path.join(tmp, ".stage-e", "env"), "w").close()
        c, f = _fake_ctx(uid=0)
        c.home = tmp
        f.answers = []
        rows, _ = quiet(lambda: measure(c, apply_it=False))
        detail = rows[0][2] if rows else ""
        expect("preflight-refuses", rows and rows[0][1] == FAILED and __import__("pipeline_root_guard").BODY in detail
               and "role account" in detail and "no gui/0 domain" in detail and "not on your PATH" in detail,
               detail)

    # 9. a dirty or foreign clone is FAILED, never discarded.
    for needle, out_, word in (("code status --porcelain", " M scripts/pr_conflict.py\n", "local changes"),
                               ("code remote get-url origin", "https://github.com/someone/else\n", "not")):
        c, f = _fake_ctx()
        f.answers = [(needle, 0, out_)] + _settled_answers(c)
        rows, _ = quiet(lambda: measure(c, apply_it=True, keep_going=True))
        code_row = [r for r in rows if r[0] == "code"]
        expect("clone-%s" % needle.split()[1], code_row and code_row[0][1] == FAILED and word in code_row[0][2]
               and not any("pull" in w["argv"] or "clone" in w["argv"] for w in f.writes), str(rows))

    # 10. sign-offs: the placeholder and an empty note are refused.
    st = State(tempfile.mkdtemp(prefix="waker-selftest."))
    for initials, note in ((se.INITIALS_PLACEHOLDER, "count read: 1"), ("xx", "count read: 1"), ("ab", "")):
        try:
            quiet(lambda: cmd_attest(st, "A-WAKE-DRY-RUN", initials, note))
            expect("attest-refused", False, "%r/%r must be refused" % (initials, note))
        except SetupError:
            pass

    # 10b. THE SIGN-OFF HOLDS ONLY FOR WHAT IT SIGNED (KIT-688). `attest` binds it to what the last
    #      dry run ran with. A changed setting, tool list or session line asks again and names what
    #      changed. A sign-off from before the binding asks once more. The count, and LABEL, do not.
    def dry_run_row(conf_text=GOOD_CONF, said="pending 1 · would wake [7]", state=None, env=None):
        c, f = _fake_ctx(conf_text, attested=False)
        if state is not None:
            c.state = state
        if env is not None:
            c.env = env
        f.answers = [a for a in _settled_answers(c) if a[0] != "pr_conflict.py wake"] + [
            ("pr_conflict.py wake", 0, dry_run_text(said, c))]     # the walls for this conf, then `said`
        rows, _out = quiet(lambda: measure(c, apply_it=False, keep_going=True))
        return [(o, d) for s, o, d, _e in rows if s == "dry-run"][0], c

    st = State(tempfile.mkdtemp(prefix="waker-selftest."))
    try:
        quiet(lambda: cmd_attest(st, "A-WAKE-DRY-RUN", "ab", "count read: 1"))
        expect("attest-needs-a-dry-run", False, "a sign-off with no dry run recorded must be refused")
    except SetupError as exc:
        expect("attest-needs-a-dry-run", "no dry run is recorded" in str(exc), str(exc))
    (o, d), c = dry_run_row(state=st)
    expect("unsigned-asks", o == BLOCKED and "not signed off" in d, "%s: %s" % (o, d))
    _code, out = quiet(lambda: cmd_attest(st, "A-WAKE-DRY-RUN", "ab", "count read: 1"))
    signed = st.data["attestations"]["A-WAKE-DRY-RUN"]
    expect("attest-binds", signed.get("facts_sha256") == st.data["notes"][FACTS_NOTE]["sha256"]
           and signed.get("facts", {}).get("settings", {}).get("REPO_DIRS") == "/Users/you/src/app,/Users/you/src/kit"
           and "stops counting" in out, "%s %s" % (signed, out))
    for name, kw, want, needle in (
            ("same-settings-hold", {}, ALREADY_DONE, "holds for these settings"),
            ("a-new-count-still-holds", {"said": "pending 4 · would wake [7, 8, 9]"}, ALREADY_DONE, "would wake [7, 8, 9]"),
            ("label-is-not-signed", {"conf_text": GOOD_CONF + "LABEL=local.other-waker\n"}, ALREADY_DONE, "holds"),
            ("a-bound-changed-asks", {"conf_text": GOOD_CONF + "MAX_SESSIONS_PER_PASS=1\n"}, BLOCKED,
             "changed since the sign-off (%s by ab): MAX_SESSIONS_PER_PASS." % se.now_iso()[:10]),
            ("the-tool-list-changed-asks", {"conf_text": GOOD_CONF + "CHECK_COMMANDS=make test\n"},
             BLOCKED, ": CHECK_COMMANDS, what a fix session may do."),
            ("a-checkout-added-asks", {"conf_text": "REPO_DIRS=/Users/you/src/app,/Users/you/src/kit,/Users/you/src/new\n"},
             BLOCKED, ": REPO_DIRS."),
            ("the-transcripts-moved-asks", {"env": {"CLAUDE_CONFIG_DIR": "/Users/you/other-claude"}}, BLOCKED,
             "the transcripts folder"),
            # The waker's own list changed, as a merge could change it, with every setting the same.
            ("a-session-line-changed-asks", {"said": "fix session: commands  git push --force\npending 1 · would wake [7]"},
             BLOCKED, ": what a fix session may do.")):
        (o, d), _c = dry_run_row(state=st, **kw)
        expect("signoff-%s" % name, o == want and needle in d, "%s: %s" % (o, d))
    st.data["attestations"]["A-WAKE-DRY-RUN"] = {"initials": "ab", "note": "count read: 1", "at": se.now_iso()}
    (o, d), _c = dry_run_row(state=st)
    expect("signoff-made-before-the-binding-asks", o == BLOCKED and "names no settings" in d and "KIT-688" in d,
           "%s: %s" % (o, d))

    # 10c. KIT-688's regression: signed off, then the tool list changed (CLAUDE_ARGS then, CHECK_COMMANDS now).
    c, f = _fake_ctx()
    c.conf = validate_conf(parse_conf(GOOD_CONF + "CHECK_COMMANDS=make test\n")[0])[0]
    f.answers = _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    expect("kit-688-a-tool-list-changed-after-sign-off-asks-again",
           [o for s, o, _d, _e in rows if s == "dry-run"] == [BLOCKED], str(rows))

    # 12. not macOS: preflight names the platform and points at the portable waker, and NOTHING
    #     else is read or run — not launchctl, not the clone — even when asked to keep going.
    expect("platform-darwin", platform_problem("darwin") is None, "macOS must be supported")
    c, f = _fake_ctx()
    f.answers = _settled_answers(c)
    c.platform = "linux"
    rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    expect("platform-linux", len(rows) == 1 and rows[0][:2] == ("preflight", FAILED)
           and "'linux'" in rows[0][2] and "pr_conflict.py wake" in rows[0][2] and "systemd" in rows[0][2]
           and "gui/" not in rows[0][2] and not f.reads,
           "a non-macOS machine must be told so before anything runs: %s reads=%s" % (rows, f.reads))

    # 13. CLAUDE_CONFIG_DIR: preflight looks where the JOB will look — the value this shell has —
    #     refuses a directory with no transcripts, and the plist carries the value it proved.
    c, f = _fake_ctx()
    c.env = {"CLAUDE_CONFIG_DIR": "/Users/you/alt-claude"}
    f.answers = _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=False))
    expect("claude-dir-missing", rows[0][1] == FAILED and "/Users/you/alt-claude has no projects/" in rows[0][2]
           and "CLAUDE_CONFIG_DIR" in rows[0][2], str(rows))
    c, f = _fake_ctx()
    c.env = {"CLAUDE_CONFIG_DIR": "/Users/you/alt-claude"}
    f.answers = [("test -d /Users/you/alt-claude/projects", 0, "")] + _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
    env_w = plistlib.loads(render_plist(c).encode())["EnvironmentVariables"]
    expect("claude-dir-captured", rows[0][1] == ALREADY_DONE and "transcripts from /Users/you/alt-claude" in rows[0][2]
           and env_w.get("CLAUDE_CONFIG_DIR") == "/Users/you/alt-claude", "%s %s" % (rows[0], env_w))

    # 13b. KIT-676: nothing from your settings reaches a fix session, so preflight finds each check's
    #      program where this shell does and the job's PATH carries its folder. One it cannot find is
    #      refused; a path runs as written. An SSH origin is refused: git cannot use SSH in the sandbox.
    nvm_npm = "/Users/you/.nvm/versions/node/v22.23.0/bin/npm"
    c, f = _fake_ctx(GOOD_CONF + "CHECK_COMMANDS=npm run test:hooks, ./scripts/check.sh, nosuchtool --x\n")
    f.answers = [("command -v npm", 0, nvm_npm + "\n"),
                 ("src/kit remote get-url origin", 0, "git@example.invalid:example-org/kit.git\n")] + _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=False))
    detail = rows[0][2] if rows else ""
    expect("preflight-checks-and-ssh", rows and rows[0][1] == FAILED
           and "`nosuchtool` is not on your PATH" in detail and "check.sh" not in detail
           and "over SSH" in detail and "remote set-url origin https://github.com/example-org/kit.git" in detail
           and c.check_dirs == [os.path.dirname(nvm_npm)], "%s %s" % (detail, c.check_dirs))
    c, f = _fake_ctx(GOOD_CONF + "CHECK_COMMANDS=npm run test:hooks\n")
    f.answers = [("command -v npm", 0, nvm_npm + "\n")] + _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=False))
    expect("preflight-check-found", rows and rows[0][1] == ALREADY_DONE and c.check_dirs == [os.path.dirname(nvm_npm)]
           and os.path.dirname(nvm_npm) in plistlib.loads(render_plist(c).encode())["EnvironmentVariables"]["PATH"],
           "%s %s" % (rows[:1], c.check_dirs))
    # KIT-786: a check whose program a fix session's commands may not read is refused, by name, with
    # where it may live instead. One in ~/.nvm (opened for the session's tools) passes, as one outside
    # your home would.
    c, f = _fake_ctx(GOOD_CONF + "CHECK_COMMANDS=cargo test, npm run test:hooks, /Users/you/bin/check --all\n")
    f.answers = [("command -v cargo", 0, "/Users/you/.cargo/bin/cargo\n"), ("command -v npm", 0, nvm_npm + "\n"),
                 ("test -x /Users/you/bin/check", 0, "")] + _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=False))
    detail = rows[0][2] if rows else ""
    expect("preflight-check-unreadable", rows and rows[0][1] == FAILED
           and "`cargo test`, and its program /Users/you/.cargo/bin/cargo is in your home" in detail
           and "`/Users/you/bin/check --all`, and its program /Users/you/bin/check is in your home" in detail
           and "~/.config/git, ~/.nvm, ~/.pyenv" in detail and "test:hooks`, and" not in detail
           and c.check_dirs == [os.path.dirname(nvm_npm)], detail)
    # NODE_BIN_DIR is first on the job's PATH, so it is held to the same rule: a folder in your home
    # that a fix session may not read is refused by key; one in ~/.nvm, or outside your home, passes.
    real_seen, se.node_dir_seen = se.node_dir_seen, lambda folder: ""      # these folders are on no machine
    try:
        for folder, want in (("/Users/you/.volta/bin", FAILED), ("/Users/you/.nvm/versions/node/v22.23.0/bin", ALREADY_DONE),
                             ("/opt/example/opt/node@22/bin", ALREADY_DONE)):
            c, f = _fake_ctx(GOOD_CONF + "NODE_BIN_DIR=%s\n" % folder)
            f.answers = _settled_answers(c)
            rows, _ = quiet(lambda: measure(c, apply_it=False))
            detail = rows[0][2] if rows else ""
            expect("preflight-node-dir-readable", rows and rows[0][1] == want
                   and ("NODE_BIN_DIR is in your home, where a fix session's commands may not read" in detail) == (want == FAILED),
                   "%s: %s" % (folder, rows[:1]))
    finally:
        se.node_dir_seen = real_seen
    # …judged against the home the waker denies, the user database's, never $HOME: where they
    # differ, the same program passes or is refused as the session would find it (review of #615).
    for shell_home, db_home, want in (("/Users/you", "/Users/someone", FAILED), ("/Users/me", "/Users/you", ALREADY_DONE)):
        c, f = _fake_ctx(GOOD_CONF + "CHECK_COMMANDS=npm run test:hooks\n")
        c.home, c.account_home = shell_home, db_home
        c.env = {"CLAUDE_CONFIG_DIR": "/Users/you/.claude"}    # transcripts where the settled machine has them
        f.answers = [("command -v npm", 0, nvm_npm + "\n")] + _settled_answers(c)
        rows, _ = quiet(lambda: measure(c, apply_it=False))
        expect("preflight-home-is-the-databases-%s" % db_home, rows and rows[0][1] == want
               and (want != FAILED or "%s is in /Users," % nvm_npm in rows[0][2]), "%s" % rows[:1])
    expect("ctx-home-from-the-database", Ctx({}, None, None, home="/Users/me", uid=os.getuid()).account_home
           == (prc.account_home(os.getuid()) or "/Users/me"), "Ctx takes the denied home from the user database")
    # Every host here is example.invalid: the provenance scan reads a real host after a user as an email.
    for url, want in (("git@example.invalid:o/n.git", True), ("ssh://git@example.invalid/o/n", True),
                      ("example.invalid:o/n.git", True), ("myalias:o/n", True),
                      ("https://example.invalid/o/n.git", False), ("https://user@example.invalid/o/n", False),
                      ("/srv/clones/kit", False), ("./dir:x", False), ("", False)):
        expect("ssh-url-%s" % url, ssh_url(url) is want, url)
    # A gh-backed credential helper is refused, by name, with where it was set: inside the sandbox gh
    # cannot hand git the login, so every push would fail (measured). Git's own helper passes.
    c, f = _fake_ctx()
    f.answers = [("src/kit config --get-all credential.https://github.com.helper", 0,
                  "\n!/opt/homebrew/bin/gh auth git-credential\n"),
                 ("config --get-all credential.helper", 0, "osxkeychain\n")] + _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=False))
    detail = rows[0][2] if rows else ""
    expect("preflight-gh-credential-helper", rows and rows[0][1] == FAILED and "through gh" in detail
           and "/Users/you/src/kit" in detail and "osxkeychain" in detail and "/Users/you/src/app gives" not in detail,
           detail)
    for value, want in (("!/opt/homebrew/bin/gh auth git-credential", True), ("!gh auth git-credential", True),
                        ("osxkeychain", False), ("store", False), ("", False), ("!/usr/bin/ghost x", False)):
        expect("gh-helper-%s" % value, gh_helper(value) is want, value)

    # 14. the clone is `behind` only when a script the job runs changed: a merge elsewhere leaves
    #     it level (said), a changed pr_conflict.py is named, and a missing import is FAILED.
    other = "def5678000000000000000000000000000000000"
    for diff_out, want, needle in (("", ALREADY_DONE, "identical"),
                                   ("scripts/pr_conflict.py\n", WOULD_CHANGE, "changed scripts/pr_conflict.py")):
        c, f = _fake_ctx()
        f.answers = [("code rev-parse FETCH_HEAD", 0, other + "\n"),
                     ("code diff --name-only %s %s --" % (HEAD, other), 0, diff_out)] + _settled_answers(c)
        rows, _ = quiet(lambda: measure(c, apply_it=False, keep_going=True))
        code_row = [r for r in rows if r[0] == "code"]
        expect("clone-%s" % ("unrelated-merge" if not diff_out else "job-script-merge"),
               code_row and code_row[0][1] == want and needle in code_row[0][2], str(code_row))
    c, f = _fake_ctx()
    f.answers = [("FETCH_HEAD:scripts/pipeline_labels.py", 1, "")] + _settled_answers(c)
    rows, _ = quiet(lambda: measure(c, apply_it=True, keep_going=True))
    code_row = [r for r in rows if r[0] == "code"]
    expect("clone-missing-import", code_row and code_row[0][1] == FAILED
           and "scripts/pipeline_labels.py" in code_row[0][2] and not f.writes, str(code_row))

    # 15. REQUIRED_SCRIPTS is exactly what the job execs: pr_conflict.py's module-level local
    #     imports, transitively. A new import that is not listed would make `behind` blind to it.
    import ast
    here = os.path.dirname(os.path.abspath(__file__))
    closure, todo = set(), ["pr_conflict.py"]
    while todo:
        name = todo.pop()
        if name in closure:
            continue
        closure.add(name)
        with open(os.path.join(here, name), encoding="utf-8") as fh:
            body = ast.parse(fh.read()).body
        for node in body:
            mods = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                    [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            todo += [m.split(".")[0] + ".py" for m in mods if os.path.exists(os.path.join(here, m.split(".")[0] + ".py"))]
    expect("required-scripts-are-the-closure", closure == set(REQUIRED_SCRIPTS),
           "the job execs %s but REQUIRED_SCRIPTS is %s" % (sorted(closure), sorted(REQUIRED_SCRIPTS)))

    # 11. the source: no merge/approve/label path, no sudo, no role-account daemon.
    src = open(os.path.abspath(__file__), encoding="utf-8").read()
    for token in ("pr " + "merge", "--app" + "rove", "--add-" + "label", "enable-auto-" + "merge",
                  "\"su" + "do\"", "User" + "Name\":"):
        expect("banned-token", token not in src, "the source names %r" % token)

    if failures:
        say("FAIL pipeline_conflict_waker_setup selftest:")
        for f in failures:
            say("  - " + f)
        return 1
    say("ok — pipeline_conflict_waker_setup: every conf error at once (an unboundable queue and a "
        "credential shape among them); run/attest refused under an agent; a settled machine "
        "verifies clean with no writes; the LaunchAgent carries no UserName, execs the clone, "
        "passes every bound and survives markup in a path; the dry run passes the job's own argv, "
        "blocks on CK-W1 unsigned and separates could-not-tell from failed; a loaded job with a "
        "stale heartbeat is NOT RUNNING (UNKNOWN); loading targets the GUI domain and waits for a "
        "heartbeat; a dry run writes nothing; root and a role account are refused in one pass; a "
        "dirty or foreign clone is never discarded; placeholder sign-offs refused; no merge, "
        "approve, label or sudo path; a non-macOS machine is told so before anything runs; "
        "CLAUDE_CONFIG_DIR is proved where the job will look; the clone is behind only when a "
        "script the job execs changed, and that set is the import closure; a fix session's walls "
        "are printed in full for CK-W1 and a dry run without them fails; CLAUDE_ARGS is refused by "
        "name; each check is named by its exact words and its program found on the job's PATH; an "
        "SSH origin is refused; the sign-off is bound to what its dry run ran with, so a changed "
        "setting or fix-session line asks again and says which, an older unbound sign-off asks "
        "once, and the count and LABEL ask nothing")
    return 0


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def build_parser():
    p = argparse.ArgumentParser(prog="pipeline_conflict_waker_setup.py",
                                description="Install the conflict waker as your own supervised LaunchAgent.")
    p.add_argument("command", nargs="?", default="run", choices=["run", "status", "verify", "card", "attest"])
    p.add_argument("target", nargs="?", help="a CK-id for `card`, an A-id for `attest`")
    p.add_argument("--conf", default="conflict-waker.conf")
    p.add_argument("--state", default=DEFAULT_STATE_HOME)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--initials", default="")
    p.add_argument("--note", default="")
    p.add_argument("--selftest", action="store_true")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.selftest:
        from scratch_run import contained   # KIT-450: its temp folders go when it ends
        return contained(selftest, "conflict-waker-selftest-run-")
    try:
        if args.command == "attest" or (args.command == "run" and not args.dry_run):
            refuse_if_agent(args.command)
        if args.command == "card":
            print_card(args.target or "")
            return EX_OK
        unsupported = platform_problem(sys.platform) if args.command in ("run", "verify") else None
        if unsupported:  # said before a conf is asked for: no conf makes it installable here
            say("UNSUPPORTED PLATFORM: " + unsupported)
            return EX_USAGE
        state = State(args.state)
        if args.command == "attest":
            return cmd_attest(state, args.target or "", args.initials, args.note)
        conf, errors = load_conf(args.conf)
        if errors:
            say("Your conf has %d problem(s). Every one of them, in one pass:" % len(errors))
            for e in errors:
                say("  - " + e)
            return EX_USAGE
        ctx = Ctx(conf, se.Runner(dry_run=args.dry_run), state)
        if args.command == "status":
            return cmd_status(ctx)
        if args.command == "verify":
            return cmd_verify(ctx)
        return cmd_run(ctx, args.dry_run)
    except Refusal as exc:
        say(str(exc))
        return EX_REFUSED
    except SetupError as exc:
        say("FAILED: " + str(exc))
        return EX_USAGE


if __name__ == "__main__":
    sys.exit(main())
