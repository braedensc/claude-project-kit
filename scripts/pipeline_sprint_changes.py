#!/usr/bin/env python3
"""Small configuration changes the sprint review proposes, each needing the owner's own yes (KIT-577).

    python3 scripts/pipeline_sprint_changes.py show --changes FILE
    python3 scripts/pipeline_sprint_changes.py apply --changes FILE --queue-config FILE KEY VALUE SPRINT_DATE [--yes]
    python3 scripts/pipeline_sprint_changes.py --selftest

WHAT IT DOES.  When the sprint review is built (scripts/pipeline_sprint_review.py), this module looks at what the
sprint spent against what it shipped and proposes AT MOST THREE changes to the queue's settings. Each is one fixed
question in the owner's DM, built by code from the key and the two values. Only the owner's exact reply,
`apply KEY VALUE SPRINT_DATE`, in the DM, makes a change, through apply_yes below; the same function backs the command
line, which shows the old and the new value and changes nothing without --yes. The change itself goes through
pipeline_queue_settings.change, the one write path into queue.conf (KIT-700), as the tech lead's own changes do.

WHAT IT NEVER DOES.
  - It proposes only a key in ALLOWED, a short list of the queue's own limits. Models per role, a grader and a guard are
    not on it, so they cannot be proposed, whatever a rule says.
  - It proposes only to TIGHTEN: a lower planned load, one lane fewer. It never raises a budget, a load or a lane count,
    so it cannot be made to spend more. Loosening a limit is the owner's own edit.
  - It changes nothing by itself. A proposal is a line in a file; a setting changes only on the owner's exact reply.
  - It writes nothing itself but its own proposals file. The one key named is changed by the one write path.
  - No model writes a word of it: the rules and every sentence are fixed text with numbers put in.

THE CHANGE STICKS (KIT-700).  The one write path changes the queue's installed copy of queue.conf and its settings
file, reads both back and records a ledger row; the next queue install carries the change into the owner's queue.conf.
"""
import argparse
import datetime
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import pipeline_queue_settings as queue_settings  # noqa: E402  (KIT-700: the one write path into queue.conf)

SCHEMA = "pipeline-sprint-changes/1"
FILE_NAME = "changes.json"
MAX_PROPOSALS = 3
LIFETIME_DAYS = 10             # a proposal not answered in this long is too old to apply
# The only keys a review may propose, where each lives in the queue's settings file, and the queue.conf key that
# installs it. Every one is a limit on how much the queue starts, so a change here can only be to start less.
ALLOWED = {"planned_load": ("PLANNED_LOAD", 1, None),       # (queue.conf key, lowest value, whole numbers only: None)
           "lanes_per_repo": ("LANES_PER_REPO", 1, 3)}      # (…, lowest, highest)
QUEUE_SECTION = "order"
DATE_RE = re.compile(r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}\Z")
REPLY_RE = re.compile(r"^apply ([a-z_]{1,30}) ([0-9]{1,4}(?:\.[0-9]{1,2})?) (20[0-9]{2}-[0-9]{2}-[0-9]{2})\Z")
OVER_PLAN_SHARE = 1.0          # rule 1: the sprint spent more than the plan
NOTHING_SHIPPED_SHARE = 0.25   # rule 2: coding runs spent at least this share of the plan and no pull request merged
SHIPPING_KIND = "coding"       # the one kind of work whose runs ship pull requests; the others support them
KIND_RE = re.compile(r"^[a-z][a-z_]{0,29}\Z")
MAX_KINDS = 6
TIGHTEN_TO = 0.75              # a lower planned load is this share of the old one


class ChangesError(Exception):
    """Something that stops this module, said in words that quote no value."""


def _iso(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(text):
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and 0 <= v < 10 ** 6


def fmt(v):
    v = round(float(v), 2)
    return ("%d" % v) if v == int(v) else ("%.2f" % v).rstrip("0")


def money(v):
    v = round(float(v), 2)
    return ("%d" % v) if v == int(v) else ("%.2f" % v)


def changes_path(review_dir):
    return os.path.join(review_dir, FILE_NAME)


# --------------------------------------------------------------------------- #
# The queue's settings: read (the write is pipeline_queue_settings.change)
# --------------------------------------------------------------------------- #
def read_order(path):
    """({key: number}, why): the allowed keys' current values in the queue's settings file. `why` says it could not be
    read; the review then proposes nothing and says so."""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None, "the queue's settings file could not be read"
    order = doc.get(QUEUE_SECTION) if isinstance(doc, dict) else None
    if not isinstance(order, dict):
        return None, "the queue's settings file has no %r section" % QUEUE_SECTION
    values = {}
    for key, (_conf, low, high) in ALLOWED.items():
        v = order.get(key)
        if not _num(v) or v < low or (high is not None and (v > high or v != int(v))):
            return None, "the queue's settings file gives no usable %s" % key
        values[key] = v
    return values, None


# --------------------------------------------------------------------------- #
# Proposing
# --------------------------------------------------------------------------- #
def kind_usd(usage):
    """{kind: dollars} for the dearest kinds of work in the usage file's week, from numbers it gave. A kind whose name
    or figure is not plain is left out."""
    week = usage.get("week") if isinstance(usage, dict) and isinstance(usage.get("week"), dict) else {}
    kinds = week.get("by_kind") if isinstance(week.get("by_kind"), dict) else {}
    rows = [(k, float(v["usd"])) for k, v in kinds.items()
            if isinstance(k, str) and KIND_RE.match(k) and isinstance(v, dict) and _num(v.get("usd"))]
    rows.sort(key=lambda kv: (-kv[1], kv[0]))
    return dict(rows[:MAX_KINDS])


def propose(spent, budget, merged, order, partial=False, kinds=None):
    """[{"key", "old", "new", "because"}], at most MAX_PROPOSALS, each a tightening of an allowed key, from numbers the
    review already read. `merged` is the pull requests merged in the sprint; `partial` says the count may be short, so
    a rule that rests on 'none merged' stays quiet. `kinds` is each kind of work's spend (kind_usd): the 'nothing
    shipped' rule is about the coding runs, the only kind that ships pull requests, so it needs their spend and stays
    quiet without it. Nothing is proposed from a figure that was not given."""
    out = []
    if not _num(spent) or not _num(budget) or budget <= 0 or order is None:
        return out
    load, lanes = order["planned_load"], order["lanes_per_repo"]

    def lower_load(because):
        new = max(ALLOWED["planned_load"][1], int(load * TIGHTEN_TO))
        if new < load and not any(c["key"] == "planned_load" for c in out):
            out.append({"key": "planned_load", "old": load, "new": new, "because": because})
    share = spent / budget
    if share > OVER_PLAN_SHARE:
        dear = max(sorted(kinds), key=lambda k: kinds[k]) if kinds else None
        lower_load("The sprint spent $%s of the $%s planned (%d%%)%s." % (
            money(spent), money(budget), round(100 * share),
            "; the dearest kind of work was %s ($%s)" % (dear, money(kinds[dear])) if dear else ""))
    coding = (kinds or {}).get(SHIPPING_KIND)
    if not partial and merged == 0 and coding is not None and coding / budget >= NOTHING_SHIPPED_SHARE:
        because = "Coding runs spent $%s of the $%s planned (%d%%) and no pull request merged." % (
            money(coding), money(budget), round(100 * coding / budget))
        if lanes > ALLOWED["lanes_per_repo"][1]:
            out.append({"key": "lanes_per_repo", "old": lanes, "new": lanes - 1, "because": because})
        else:
            lower_load(because)
    return out[:MAX_PROPOSALS]


def question(first_day, n, total, c):
    """The one fixed question for a proposal, built from the key and the two values."""
    return ("Sprint change %d of %d: lower %s from %s to %s. %s Reply `apply %s %s %s` to make this change; nothing "
            "changes without that exact reply. It is kept in queue.conf, so the next queue install keeps it."
            % (n, total, c["key"], fmt(c["old"]), fmt(c["new"]), c["because"], c["key"], fmt(c["new"]), first_day))


def section_lines(doc, why):
    """The review document's lines on the proposals. `doc` is None when none were made. Each kind of work's spend is
    set beside what it shipped first, so a proposal's numbers can be checked against the whole."""
    if why:
        return ["No configuration change is proposed: %s." % why]
    lines = []
    if doc and doc.get("kinds"):
        lines += ["Spend by kind of work against what it shipped:", "", "| Kind of work | Spent | Shipped |", "|---|---|---|"]
        for row in doc["kinds"]:
            shipped = ("%s pull request%s merged" % (doc["merged"], "" if doc["merged"] == 1 else "s")
                       if row["kind"] == SHIPPING_KIND and doc.get("merged") is not None
                       else "no pull request of its own")
            lines.append("| %s | $%s | %s |" % (row["kind"].replace("_", " "), money(row["usd"]), shipped))
        lines.append("")
    if not doc or not doc["proposals"]:
        return lines + ["No configuration change is proposed this sprint."]
    lines += ["Each is a separate question in your DM, and none changes anything without your exact reply:", ""]
    for c in doc["proposals"]:
        lines.append("- `%s`: %s to %s. %s" % (c["key"], fmt(c["old"]), fmt(c["new"]), c["because"]))
    return lines


# --------------------------------------------------------------------------- #
# The proposals file
# --------------------------------------------------------------------------- #
def new_doc(first_day, now, proposals, kinds=None, merged=None):
    doc = {"schema": SCHEMA, "first_day": first_day, "made_at": _iso(now),
           "proposals": [dict(c, sent_at=None, applied_at=None) for c in proposals]}
    if kinds:
        doc["kinds"] = [{"kind": k, "usd": round(v, 2)} for k, v in kinds.items()]
        doc["merged"] = merged
    return doc


def valid_doc(doc):
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or not isinstance(doc.get("first_day"), str) \
            or not DATE_RE.match(doc["first_day"]) or _parse(doc.get("made_at")) is None \
            or not isinstance(doc.get("proposals"), list) or len(doc["proposals"]) > MAX_PROPOSALS:
        return False
    if "kinds" in doc and (not isinstance(doc["kinds"], list) or len(doc["kinds"]) > MAX_KINDS or not all(
            isinstance(r, dict) and isinstance(r.get("kind"), str) and KIND_RE.match(r["kind"]) and _num(r.get("usd"))
            for r in doc["kinds"]) or not (doc.get("merged") is None or (
                isinstance(doc["merged"], int) and not isinstance(doc["merged"], bool) and 0 <= doc["merged"] < 10 ** 6))):
        return False
    for c in doc["proposals"]:
        if not isinstance(c, dict) or c.get("key") not in ALLOWED or not _num(c.get("old")) or not _num(c.get("new")) \
                or not isinstance(c.get("because"), str) or not c["new"] < c["old"]:
            return False
        for stamp in ("sent_at", "applied_at"):
            if c.get(stamp) is not None and _parse(c.get(stamp)) is None:
                return False
    return True


def load(path):
    """(doc, why): the proposals file, or why it cannot be used. A missing file is no proposals, not a fault."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        return None, None
    except (OSError, ValueError):
        return None, "the sprint changes file cannot be read"
    if not valid_doc(doc):
        return None, "the sprint changes file is not in the shape this version writes"
    return doc, None


def save(doc, path):
    if not valid_doc(doc):
        raise ChangesError("the sprint changes file would not be valid, so it was not written")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".changes-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except OSError as exc:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise ChangesError("the sprint changes file could not be written (%s)" % type(exc).__name__)


def unsent(doc):
    """[(index, question text)] for each proposal not yet sent, in order."""
    if not doc:
        return []
    total = len(doc["proposals"])
    return [(i, question(doc["first_day"], i + 1, total, c)) for i, c in enumerate(doc["proposals"])
            if c["sent_at"] is None and c["applied_at"] is None]


def mark_sent(path, index, now, sent=True):
    """Records that a proposal was sent, BEFORE it is posted, and puts the mark back (sent=False) when the post fails."""
    doc, why = load(path)
    if why or not doc or index >= len(doc["proposals"]):
        raise ChangesError(why or "the sprint changes file has no such proposal")
    doc["proposals"][index]["sent_at"] = _iso(now) if sent else None
    save(doc, path)


# --------------------------------------------------------------------------- #
# The yes
# --------------------------------------------------------------------------- #
def apply_yes(path, queue_path, key, value, date, now, dry=False, who="terminal"):
    """(state, words): the owner's exact reply `apply KEY VALUE DATE`. It makes the change only when a proposal for that
    key, value and sprint was sent and is not too old, the key is allowed, the value is still a tightening of what the
    queue's settings now say, and those settings are still what the proposal read. `dry` shows the old and the new value
    and writes nothing. Fixed words; the old and the new value are always in them. `who` is the Slack user who replied
    (the bridge's) or "terminal" (the command line): it goes in the ledger row."""
    doc, why = load(path)
    if why:
        return "unusable", "I can't use the sprint changes file (%s), so nothing was changed." % why
    if doc is None or doc["first_day"] != date:
        return "none", "I proposed no change for the sprint starting %s, so nothing was changed." % date
    if key not in ALLOWED:
        return "refused", "%s is not a setting a sprint review may change, so nothing was changed." % key[:30]
    try:
        new = float(value)
    except ValueError:
        return "refused", "That is not a number, so nothing was changed."
    found = [(i, c) for i, c in enumerate(doc["proposals"]) if c["key"] == key and c["new"] == new]
    if not found:
        return "none", "I did not propose %s %s for the sprint starting %s, so nothing was changed." % (key, fmt(new), date)
    i, c = found[0]
    if c["applied_at"] is not None:
        return "already", "%s was already changed from %s to %s; nothing more was done." % (key, fmt(c["old"]), fmt(c["new"]))
    if c["sent_at"] is None:
        return "unsent", "I have not sent you that question yet, so nothing was changed."
    made = _parse(doc["made_at"])
    if now - made > datetime.timedelta(days=LIFETIME_DAYS):
        return "old", "That proposal is more than %d days old, so nothing was changed." % LIFETIME_DAYS
    current, why = read_order(queue_path)
    if why:
        return "unusable", "%s%s, so nothing was changed." % (why[0].upper(), why[1:])
    if current[key] != c["old"]:
        return "stale", ("%s is %s now, not the %s I read when I proposed this, so nothing was changed. "
                         "Ask for a new review if you still want it." % (key, fmt(current[key]), fmt(c["old"])))
    if not new < current[key] or new < ALLOWED[key][1]:
        return "refused", "%s %s would not be a lower setting than %s, so nothing was changed." % (key, fmt(new), fmt(current[key]))
    shows = "%s: %s -> %s" % (key, fmt(current[key]), fmt(new))
    if dry:
        return "dry", "Would change %s in queue.conf and the queue's settings. Nothing was changed." % shows
    doc["proposals"][i]["applied_at"] = _iso(now)
    try:
        save(doc, path)                     # the record first: a change that cannot be recorded is not made
    except ChangesError as exc:
        return "failed", "I could not record the change to %s (%s), so nothing was changed." % (key, exc)
    try:
        state, words = queue_settings.change(queue_path, ALLOWED[key][0], fmt(new), who,
                                             "terminal" if who == "terminal" else "sprint review", now)
    except Exception as exc:  # noqa: BLE001  (the write path says its faults; this is the backstop)
        state, words = "failed", "I could not change %s (%s), so it is as it was." % (key, type(exc).__name__)
    if state != "applied":
        doc["proposals"][i]["applied_at"] = None
        try:
            save(doc, path)
        except ChangesError:
            pass
    return state, words


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #
def main(argv=None, now=None):
    """`now` is the clock `apply` judges a proposal's age by. None, the command line's case, is the real one."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--selftest", action="store_true")
    sub = ap.add_subparsers(dest="command")
    sh = sub.add_parser("show")
    sh.add_argument("--changes", required=True)
    ap_ = sub.add_parser("apply")
    ap_.add_argument("--changes", required=True)
    ap_.add_argument("--queue-config", required=True)
    ap_.add_argument("--yes", action="store_true", help="make the change; without it the old and new value are shown only")
    ap_.add_argument("key")
    ap_.add_argument("value")
    ap_.add_argument("date")
    args = ap.parse_args(argv)
    if args.selftest:
        from scratch_run import contained
        return contained(_selftest, "sprint-changes-selftest-run-")
    if args.command == "show":
        doc, why = load(os.path.expanduser(args.changes))
        if why or not doc:
            print(why or "No proposals.")
            return 0 if not why else 1
        for n, c in enumerate(doc["proposals"], 1):
            print("%d. %s: %s -> %s. %s%s" % (n, c["key"], fmt(c["old"]), fmt(c["new"]), c["because"],
                                              " (applied)" if c["applied_at"] else " (sent)" if c["sent_at"] else ""))
        return 0
    if args.command == "apply":
        state, words = apply_yes(os.path.expanduser(args.changes), os.path.expanduser(args.queue_config), args.key,
                                 args.value, args.date, now or datetime.datetime.now(datetime.timezone.utc), dry=not args.yes)
        print(words)
        return 0 if state in ("applied", "dry", "already") else 1
    ap.print_help()
    return 2


# --------------------------------------------------------------------------- #
# Selftest
# --------------------------------------------------------------------------- #
def _selftest():
    failures, total = [], [0]

    def check(name, got, want):
        total[0] += 1
        if got != want:
            failures.append("FAIL %s: got %r, want %r" % (name, str(got)[:300], str(want)[:300]))
    now = datetime.datetime(2026, 11, 17, 21, 0, tzinfo=datetime.timezone.utc)
    ORDER = {"planned_load": 40, "lanes_per_repo": 2}
    # the rules
    over = propose(130, 100, 5, ORDER, kinds={"coding": 100, "review": 30})
    check("over the plan: one lower planned load, with the numbers", [(c["key"], c["old"], c["new"]) for c in over],
          [("planned_load", 40, 30)])
    check("…and its reason states them, and the dearest kind of work", over[0]["because"],
          "The sprint spent $130 of the $100 planned (130%); the dearest kind of work was coding ($100).")
    check("on the plan or under it: nothing", (propose(100, 100, 5, ORDER), propose(40, 100, 9, ORDER)), ([], []))
    none = propose(40, 100, 0, ORDER, kinds={"coding": 40})
    check("spent a quarter of the plan and nothing merged: one lane fewer", [(c["key"], c["old"], c["new"]) for c in none],
          [("lanes_per_repo", 2, 1)])
    check("…and with one lane already, the planned load goes down instead",
          [(c["key"], c["new"]) for c in propose(40, 100, 0, {"planned_load": 40, "lanes_per_repo": 1}, kinds={"coding": 40})],
          [("planned_load", 30)])
    check("under a quarter of the plan with nothing merged: nothing", propose(20, 100, 0, ORDER, kinds={"coding": 20}), [])
    check("a count that may be short never rests a rule on 'none merged'", propose(60, 100, 0, ORDER, partial=True, kinds={"coding": 60}), [])
    check("spend on kinds that ship nothing of their own is not 'nothing shipped'", (propose(60, 100, 0, ORDER, kinds={"review": 60}),
          propose(60, 100, 0, ORDER, kinds={"coding": 10, "review": 50}), propose(60, 100, 0, ORDER)), ([], [], []))
    check("…and it is the coding runs' own spend that is stated", propose(60, 100, 0, ORDER, kinds={"coding": 30, "review": 30})[0]["because"],
          "Coding runs spent $30 of the $100 planned (30%) and no pull request merged.")
    both = propose(130, 100, 0, {"planned_load": 40, "lanes_per_repo": 1}, kinds={"coding": 130})
    check("two rules naming the same key propose it once", [(c["key"], c["new"]) for c in both], [("planned_load", 30)])
    check("over the plan and nothing merged with two lanes: the load and a lane, two proposals",
          sorted(c["key"] for c in propose(130, 100, 0, ORDER, kinds={"coding": 130})), ["lanes_per_repo", "planned_load"])
    check("a planned load of one cannot go lower", propose(130, 100, 5, {"planned_load": 1, "lanes_per_repo": 1}), [])
    check("a figure that was not given proposes nothing", (propose(None, 100, 5, ORDER), propose(130, None, 5, ORDER),
                                                           propose(130, 0, 5, ORDER), propose(130, 100, 5, None),
                                                           propose(True, 100, 5, ORDER)), ([], [], [], [], []))
    check("every proposal is a tightening of an allowed key, and at most three",
          all(c["new"] < c["old"] and c["key"] in ALLOWED for c in propose(130, 100, 0, ORDER, kinds={"coding": 130})) and MAX_PROPOSALS == 3, True)
    saved_max = MAX_PROPOSALS
    globals()["MAX_PROPOSALS"] = 1
    try:
        capped = propose(130, 100, 0, ORDER, kinds={"coding": 130})
    finally:
        globals()["MAX_PROPOSALS"] = saved_max
    check("the number of proposals is capped at the limit, whatever the rules give", len(capped), 1)
    check("the allowed list is short and holds no model, grader or guard key",
          (sorted(ALLOWED), [k for k in ALLOWED if "model" in k or "grader" in k or "guard" in k]), (["lanes_per_repo", "planned_load"], []))
    # the question
    c0 = {"key": "planned_load", "old": 40, "new": 30, "because": "The sprint spent $130 of the $100 planned (130%)."}
    usage_k = {"week": {"by_kind": {"coding": {"runs": 9, "usd": 40.0}, "review": {"runs": 4, "usd": 12.5}, "bad kind": {"usd": 9},
                                    "judge": {"usd": "x"}, "tech_lead": {"usd": 3.0}}}}
    check("the kinds of work come from the usage file's numbers, dearest first, and a plain name only",
          kind_usd(usage_k), {"coding": 40.0, "review": 12.5, "tech_lead": 3.0})
    check("a usage file with no week gives no kinds", (kind_usd({}), kind_usd(None), kind_usd({"week": {"by_kind": []}})), ({}, {}, {}))
    q = question("2026-11-10", 1, 2, c0)
    check("the question is fixed words with the key and the two values, and says what the reply is",
          (q.startswith("Sprint change 1 of 2: lower planned_load from 40 to 30. "), "Reply `apply planned_load 30 2026-11-10`" in q,
           "It is kept in queue.conf, so the next queue install keeps it." in q), (True, True, True))
    check("the reply it asks for matches the reply reader", bool(REPLY_RE.match("apply planned_load 30 2026-11-10")), True)
    for bad in ("apply planned_load 30 2026-11-10 please", " apply planned_load 30 2026-11-10x", "Apply planned_load 30 2026-11-10",
                "apply planned_load 30", "apply planned_load -30 2026-11-10", "apply planned_load 30 2026-11-1"):
        check("the reply reader refuses %r" % bad, bool(REPLY_RE.match(bad)), False)
    with tempfile.TemporaryDirectory() as tmp:
        qpath = os.path.join(tmp, "queue.json")
        cpath = os.path.join(tmp, "rev", FILE_NAME)
        copy_path, ledger = queue_settings.paths_for(qpath)
        POOL = {"owner_user_ids": ["owner-1"], "team_keys": ["PROD"], "dispatcher_user_ids": ["agent-1"]}

        def put_queue(order=None, extra=True):
            o = dict(ORDER if order is None else order, day_stop=60)
            with open(qpath, "w", encoding="utf-8") as fh:
                json.dump({"pool": POOL, "order": o, "planner": {"planned_load": o.get("planned_load"),
                                                                 "lanes_per_repo": o.get("lanes_per_repo")},
                           "reader": {"ledger_file": os.path.join(tmp, "ledger.json"), "inputs_file": os.path.join(tmp, "in.json")},
                           "morning": {"usage_file": os.path.join(tmp, "usage.json")}, "room": {"min_free_disk_gb": 10}}
                          if extra else {}, fh)
            os.chmod(qpath, 0o640)
            with open(copy_path, "w", encoding="utf-8") as fh:
                fh.write(queue_settings.installed_copy("PLANNED_LOAD=%s\nLANES_PER_REPO=%s\n" % (o.get("planned_load"), o.get("lanes_per_repo"))))
            os.chmod(copy_path, 0o600)

        def doc_(**kw):
            d = new_doc("2026-11-10", now - datetime.timedelta(days=1), over + none)
            for c in d["proposals"]:
                c["sent_at"] = _iso(now - datetime.timedelta(hours=20))
            for k, v in kw.items():
                d[k] = v
            return d
        put_queue()
        check("the queue's settings are read for the allowed keys only", read_order(qpath), ({"planned_load": 40, "lanes_per_repo": 2}, None))
        for label, order_ in (("a lane count of 9", {"planned_load": 40, "lanes_per_repo": 9}),
                              ("a fractional lane count", {"planned_load": 40, "lanes_per_repo": 1.5}),
                              ("a planned load that is text", {"planned_load": "40", "lanes_per_repo": 1}),
                              ("a planned load that is a boolean", {"planned_load": True, "lanes_per_repo": 1}),
                              ("no lanes key", {"planned_load": 40})):
            put_queue(order_)
            check("read: %s is not usable" % label, read_order(qpath)[0], None)
        put_queue(extra=False)
        check("read: a file with no order section is said", "no 'order' section" in (read_order(qpath)[1] or ""), True)
        check("read: a missing file is said", read_order(os.path.join(tmp, "nope.json"))[1], "the queue's settings file could not be read")
        put_queue()
        # the file
        save(doc_(), cpath)
        d1, why1 = load(cpath)
        check("the proposals file round-trips", (why1, [c["key"] for c in d1["proposals"]]), (None, ["planned_load", "lanes_per_repo"]))
        kdoc = new_doc("2026-11-10", now, over, {"coding": 40.0, "review": 12.5}, 5)
        save(kdoc, cpath)
        check("the kinds and the merged count round-trip", (load(cpath)[0]["kinds"], load(cpath)[0]["merged"]),
              ([{"kind": "coding", "usd": 40.0}, {"kind": "review", "usd": 12.5}], 5))
        for label, mutate in (("a kind that is not a plain name", lambda d: d["kinds"].append({"kind": "Bad Kind", "usd": 1})),
                              ("a spend that is not a number", lambda d: d["kinds"].__setitem__(0, {"kind": "coding", "usd": "x"})),
                              ("a merged count that is a boolean", lambda d: d.update(merged=True)),
                              ("seven kinds", lambda d: d.update(kinds=[{"kind": "k" + chr(97 + i), "usd": 1} for i in range(7)]))):
            bad_k = new_doc("2026-11-10", now, over, {"coding": 40.0, "review": 12.5}, 5)
            mutate(bad_k)
            try:
                save(bad_k, cpath)
                got = "written"
            except ChangesError:
                got = "refused"
            check("a proposals file with %s is never written" % label, got, "refused")
        save(doc_(), cpath)
        d1, why1 = load(cpath)
        check("a missing proposals file is no proposals, not a fault", load(os.path.join(tmp, "none.json")), (None, None))
        with open(cpath, "w", encoding="utf-8") as fh:
            fh.write("{nope")
        check("a damaged proposals file is said", load(cpath)[1], "the sprint changes file cannot be read")
        for label, mutate in (("a key outside the list", lambda d: d["proposals"][0].update(key="model_for_review")),
                              ("a raise", lambda d: d["proposals"][0].update(new=50)),
                              ("four proposals", lambda d: d.update(proposals=d["proposals"] * 2)),
                              ("a bad stamp", lambda d: d["proposals"][0].update(sent_at="yesterday")),
                              ("another schema", lambda d: d.update(schema="x"))):
            bad_doc = doc_()
            mutate(bad_doc)
            try:
                save(bad_doc, cpath)
                got = "written"
            except ChangesError:
                got = "refused"
            check("a proposals file with %s is never written" % label, got, "refused")
        save(doc_(), cpath)
        # sending
        fresh = new_doc("2026-11-10", now, over)
        save(fresh, cpath)
        check("an unsent proposal is listed with its question", [(i, t[:34]) for i, t in unsent(load(cpath)[0])],
              [(0, "Sprint change 1 of 1: lower planne")])
        mark_sent(cpath, 0, now)
        check("a sent proposal is no longer listed", unsent(load(cpath)[0]), [])
        mark_sent(cpath, 0, now, sent=False)
        check("…and the mark is put back when the post fails", len(unsent(load(cpath)[0])), 1)
        # the yes
        save(doc_(), cpath)
        put_queue()
        st, words = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now, dry=True)
        check("a dry run shows the old and the new value and changes nothing",
              (st, "planned_load: 40 -> 30" in words, read_order(qpath)[0]["planned_load"]), ("dry", True, 40))
        st, words = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now, who="U0OWNER")
        check("the exact reply changes that one key through the one write path, and the words show both values",
              (st, words.startswith("Changed the planned load (PLANNED_LOAD) from 40 to 30."), "queue.conf" in words),
              ("applied", True, True))
        after = json.load(open(qpath))
        check("only that key moved: the other keys, the other sections and the file's mode are as they were",
              (after["order"], after["planner"], after["pool"], after["room"], oct(os.stat(qpath).st_mode & 0o777)),
              ({"planned_load": 30, "lanes_per_repo": 2, "day_stop": 60}, {"planned_load": 30, "lanes_per_repo": 2}, POOL,
               {"min_free_disk_gb": 10}, "0o640"))
        check("…and queue.conf's installed copy says it, and the ledger has the owner's yes",
              (queue_settings.effective(open(copy_path).read(), "PLANNED_LOAD"),
               [(r["key"], r["old"], r["new"], r["who"], r["via"]) for r in queue_settings.rows_since(ledger, now - datetime.timedelta(days=1))[0]]),
              ("30", [("PLANNED_LOAD", "40", "30", "U0OWNER", "sprint review")]))
        check("the proposal is marked applied", [c["applied_at"] is not None for c in load(cpath)[0]["proposals"]], [True, False])
        st, words = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        check("a second yes changes nothing and says so", (st, read_order(qpath)[0]["planned_load"]), ("already", 30))
        st, _w = apply_yes(cpath, qpath, "lanes_per_repo", "1", "2026-11-10", now)
        check("a yes names one change: the other is still waiting until it is asked for", (st, read_order(qpath)[0]["lanes_per_repo"],
              [c["applied_at"] is not None for c in load(cpath)[0]["proposals"]]), ("applied", 1, [True, True]))
        put_queue()
        save(doc_(), cpath)
        for label, args, want in (("a key outside the list", ("model_for_review", "30", "2026-11-10"), "refused"),
                                  ("a value nobody proposed", ("planned_load", "31", "2026-11-10"), "none"),
                                  ("a sprint nobody proposed for", ("planned_load", "30", "2026-11-17"), "none"),
                                  ("a value that is not a number", ("planned_load", "abc", "2026-11-10"), "refused")):
            st, _w = apply_yes(cpath, qpath, args[0], args[1], args[2], now)
            check("a yes naming %s changes nothing" % label, (st, read_order(qpath)[0]), (want, {"planned_load": 40, "lanes_per_repo": 2}))
        # a proposal for a key that is not allowed, put into the file by hand, is refused at the file and never applied
        raw = doc_()
        raw["proposals"][0]["key"] = "models_for_review"
        with open(cpath, "w", encoding="utf-8") as fh:
            json.dump(raw, fh)
        st, _w = apply_yes(cpath, qpath, "models_for_review", "30", "2026-11-10", now)
        check("a key outside the list written into the file by hand is never applied", (st, read_order(qpath)[0]["planned_load"]), ("unusable", 40))
        save(doc_(), cpath)
        unsent_doc = doc_()
        unsent_doc["proposals"][0]["sent_at"] = None
        save(unsent_doc, cpath)
        st, _w = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        check("a yes to a question that was never sent changes nothing", (st, read_order(qpath)[0]["planned_load"]), ("unsent", 40))
        save(doc_(made_at=_iso(now - datetime.timedelta(days=LIFETIME_DAYS + 1))), cpath)
        st, _w = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        check("a proposal more than ten days old is not applied", (st, read_order(qpath)[0]["planned_load"]), ("old", 40))
        save(doc_(), cpath)
        put_queue({"planned_load": 35, "lanes_per_repo": 2})
        st, words = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        check("settings that moved since the proposal read them are not overwritten",
              (st, "is 35 now, not the 40" in words, read_order(qpath)[0]["planned_load"]), ("stale", True, 35))
        put_queue()
        os.unlink(qpath)
        st, _w = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        check("unreadable queue settings change nothing and are said", (st,), ("unusable",))
        put_queue()
        real_change = queue_settings.change

        def change_raises(*_a, **_k):
            raise RuntimeError("boom")
        queue_settings.change = change_raises
        try:
            st, words = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        finally:
            queue_settings.change = real_change
        check("a write path that raises is a failure: the proposal is not left marked applied",
              (st, "RuntimeError" in words, [c["applied_at"] for c in load(cpath)[0]["proposals"]]),
              ("failed", True, [None, None]))
        put_queue()
        os.unlink(copy_path)
        st, words = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        check("with no installed copy of queue.conf nothing changes, the proposal stays unapplied, and it says so",
              (st, "installed copy of queue.conf" in words, read_order(qpath)[0]["planned_load"],
               [c["applied_at"] for c in load(cpath)[0]["proposals"]]), ("unusable", True, 40, [None, None]))
        put_queue()
        os.rename(qpath, qpath + ".real")
        os.symlink(qpath + ".real", qpath)
        st, _w = apply_yes(cpath, qpath, "planned_load", "30", "2026-11-10", now)
        check("a settings file that is a link is never written through",
              (st, json.load(open(qpath + ".real"))["order"]["planned_load"], [c["applied_at"] for c in load(cpath)[0]["proposals"]]),
              ("unusable", 40, [None, None]))
        os.unlink(qpath)
        os.rename(qpath + ".real", qpath)
        # the command line. main() is given this selftest's clock: on the real one the proposal above passes
        # LIFETIME_DAYS, and every `apply` below is refused as too old from ten days after the fixture's date.
        import contextlib
        import io
        for argv, want in ((["show", "--changes", cpath], 0),
                           (["apply", "--changes", cpath, "--queue-config", qpath, "planned_load", "30", "2026-11-10"], 0),
                           (["apply", "--changes", cpath, "--queue-config", qpath, "planned_load", "31", "2026-11-10"], 1)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(argv, now=now)
            check("command line %s exits %d" % (argv[0], want), code, want)
            if argv[0] == "apply" and want == 0:
                check("…and without --yes it shows the change and makes none", ("planned_load: 40 -> 30" in out.getvalue(),
                                                                                  read_order(qpath)[0]["planned_load"]), (True, 40))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["apply", "--changes", cpath, "--queue-config", qpath, "planned_load", "30", "2026-11-10", "--yes"],
                        now=now + datetime.timedelta(days=LIFETIME_DAYS))
        check("…and a proposal past its lifetime is refused there too, with --yes",
              (code, "days old" in out.getvalue(), read_order(qpath)[0]["planned_load"]), (1, True, 40))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["apply", "--changes", cpath, "--queue-config", qpath, "planned_load", "30", "2026-11-10", "--yes"], now=now)
        check("…and with --yes it makes it", read_order(qpath)[0]["planned_load"], 30)
        # the section in the document
        check("the document says plainly when nothing is proposed", section_lines(new_doc("2026-11-10", now, []), None),
              ["No configuration change is proposed this sprint."])
        check("…and when the settings could not be read", section_lines(None, "the queue's settings file could not be read"),
              ["No configuration change is proposed: the queue's settings file could not be read."])
        check("…and lists each proposal with its numbers", section_lines(new_doc("2026-11-10", now, over), None)[2],
              "- `planned_load`: 40 to 30. The sprint spent $130 of the $100 planned (130%); the dearest kind of work was coding ($100).")
        table = section_lines(new_doc("2026-11-10", now, over, {"coding": 40.0, "review": 12.5}, 5), None)
        check("each kind of work's spend is set beside what it shipped, before the proposals",
              (table[:6], table[6]), (["Spend by kind of work against what it shipped:", "", "| Kind of work | Spent | Shipped |", "|---|---|---|",
                                       "| coding | $40 | 5 pull requests merged |", "| review | $12.50 | no pull request of its own |"], ""))
        check("…and with one merged it says so in the singular, and with the count unknown it says no number",
              (section_lines(new_doc("2026-11-10", now, [], {"coding": 40.0}, 1), None)[4],
               section_lines(new_doc("2026-11-10", now, [], {"coding": 40.0}, None), None)[4]),
              ("| coding | $40 | 1 pull request merged |", "| coding | $40 | no pull request of its own |"))
    src = open(os.path.abspath(__file__), encoding="utf-8").read()
    above = src.split("def _selftest():")[0]
    check("no model, no network, no shell: nothing of the kind is named above the selftest",
          [b for b in ("urllib", "http.client", "socket", "subprocess", "os.system", "shell=True", "os.getenv", "environ") if b in above], [])
    check("it writes the queue's settings only through the one write path into queue.conf (KIT-700)",
          (above.count("queue_settings.change("), "_write_key" in above, "os.replace(tmp, path)" in above), (1, False, True))
    if failures:
        for line in failures:
            print(line)
        print("sprint changes selftest: %d of %d checks failed" % (len(failures), total[0]))
        return 1
    print("OK: sprint changes selftest (%d checks)" % total[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
