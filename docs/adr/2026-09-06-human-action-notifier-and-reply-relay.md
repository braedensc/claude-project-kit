# Human-action events leave the tracker through a dispatcher-side notifier; replies re-enter only as session-thread comments

**Date:** 2026-09-06 · **Status:** **Accepted** — all six decisions ratified by the owner
2026-09-11; decision 1 amended from Telegram to **Slack**, decision 3 refined
· **Context:** the notification-channel investigation (KIT-106), branch
`docs/kit-106-notification-channel-adr`. Extends build record §15 (*Where a person actually
lives in this*); builds on
[Stage E under a delegation-bound dispatcher](2026-09-05-stage-e-under-a-delegation-bound-dispatcher.md)
and [Fencing tracker text as untrusted data](2026-08-24-untrusted-ticket-data-fence.md).

## Decision

**The events that need a person are pushed to a dedicated chat channel by a small
dispatcher-side job, not by a session.** The job is the Stage E poller's sibling: same
account, same env-file rule, same state directory, same one-tick-per-interval shape. It reads
the tracker and the code host for the marks the pipeline already writes, and it sends one
short message per event. It runs outside the session sandbox, so **the session egress
allowlist is not widened** and the channel credential never enters a session's environment.

**Replies are the second step, and a reply can only ever become one comment in one
session's thread.** The job polls the channel for replies, keeps only those from the one
pinned human account that are replies to a message it sent itself, resolves the target session
from its own state file, and posts the text as a comment in that session's agent thread —
through the same re-prompt function the bounce driver uses. No command grammar exists.
Approving, merging, labelling and state changes never transit the channel.

**The channel for the reference deployment is Slack, in a private one-person channel**
(ratified 2026-09-11; see decision 1, which records the error that first pointed elsewhere).
The property that decides it is that the channel can be **read by polling** — a plain
authenticated GET with a timestamp and a cursor — so no inbound URL, no open port and no
persistent connection are needed, and the same one-shot job can send and receive. The decision
is written against that property, not the product; any channel with the same property fits.
Slack adds two things on top of it: the channel is the durable store, so an offline stretch
costs nothing, and membership extends to a second person without a rebuild.

**Ships one-way first.** The one-way half is a day's work and carries no new authority; the
reply half is a designed step with the security model below, built and reviewed on its own,
and gated on the same live re-prompt test Stage E's bounce driver is gated on.

## Why

### The problem is delivery, not classification

Every human-action event is already distinguishable. A stopped session begins its comment with
the escalation marker `<!-- pipeline-escalation: agent:blocked -->` and reports `outcome:
blocked` (`/work` step 5, contract §4). A session that asks a question through the harness's
own ask-the-user tool becomes a tracker-side elicitation activity in the session thread, which
the tracker mirrors as a thread comment. A bounce budget spent is `agent:needs-human` (§6),
applied by the bounce driver. A review that could not run is a distinct "NOT reviewed"
comment with a non-zero exit (§13, §14). A PR ready to merge is a review verdict plus green
required checks. What is missing is a channel that carries only those. Build record §15
reasoned that ticket decisions belong in the tracker and that a chat tool is only justified for
ad-hoc questions; this ADR keeps both conclusions and adds one thing: the *ping* that a
decision is waiting must not compete with bookkeeping.

### Who sends — three candidates, one survivor

- **The session — rejected.** The dispatcher copies its whole environment into every session,
  so a channel credential in that environment is a credential every session holds. A session
  could then page the owner with any text, including text a stranger placed in a public PR.
  It would also need the channel host on the session allowlist, which hands every session an
  arbitrary-text sink (the KIT-83 finding: a grant cannot be scoped to a port or path). And a
  session announcing "PR ready, please merge" is the *agent producing a human's signal*
  defect class this kit is built against.
- **The safe-outputs executor — not available on this lane.** The executor exists on the
  GitHub-Actions backend. The live dispatcher runs none; there is nothing to attach a kind to.
- **A dispatcher-side job — chosen.** Outside the sandbox, so unproxied and unallowlisted;
  reads the tracker and the code host and nothing inside the dispatcher, so it survives the
  dispatcher's replacement; and its credential lives in the same file, mode and home the
  Stage E poller's key already lives in — no new credential class.

### Channel — assessed on the reply path, not the app

| Channel | Reply path | Verdict |
|---|---|---|
| Slack | **The Web API can simply be polled**: `conversations.history` / `conversations.replies` are plain authenticated GETs taking an `oldest` timestamp and a cursor, so a one-shot job reads the channel with no socket, no inbound URL and no long-running process. Its push transports (Socket Mode, Events API) do need a supervised socket or a public URL — but nothing obliges an app to use them. The channel itself is the durable store, so an offline stretch is recovered by asking again from the last timestamp | **Chosen** (2026-09-11) |
| Telegram bot | Outbound long-poll for updates; no inbound URL, no persistent connection; mutually exclusive with a webhook, so a poll-only bot has no inbound surface at all. **Its cost is retention**: undelivered updates are discarded after 24 hours and a bot has no history API, so a laptop offline for a long weekend loses them permanently | Viable; rejected on retention and on the multi-person path |
| Discord | The Gateway is a persistent WebSocket; interactions need a public URL; a bot can DM a user only with a shared server | No advantage |
| iMessage | No API. A daemon has no access to the window server, so the dispatcher account cannot drive the Messages app. A helper in the owner's own login session runs only while logged in and does not return after a reboot with FileVault on; it would run as the owner, outside the sandbox | Rejected: the shape Stage E's first design was rejected for |
| Push-only services (ntfy, Pushover) | None | One-way only; cannot grow into replies |

A public URL is a new inbound surface on a machine whose front door is deliberately a
three-path allowlist; a persistent connection is a new long-running process to supervise.
The poll-based reply API needs neither, which is why it fits the job that already exists.

### The reply path is not a new instruction source

Contract §3 and the untrusted-data ADR settle that everything a session can write is reporting
and that tracker text is data, not instruction. A reply relay runs straight into that doctrine
if it lets a channel message become an instruction. It does not, because of six facts, each
resting on something outside the chat:

1. **Sender pinning.** The job keeps only messages whose sender id is the one configured human
   account. The channel's servers produce every update the bot receives; the API exposes no
   method by which anyone, token holder included, injects an update with a chosen sender.
   Forging a reply therefore requires the owner's channel account — phone plus password and
   second factor — which is the same standing as the owner's tracker login on the same phone.
2. **Reply-to addressing.** A message is acted on only if it is a reply to a message the job
   sent, and the target session is looked up from the job's own state file, never parsed from
   the text. There is no command grammar to abuse.
3. **The only effect is a comment.** The relayed text lands as one comment in one session
   thread, prefixed so the record shows it came through the channel. That is what the owner
   could already type in the tracker. The session it reaches is still sandboxed and still
   guard-bound; it cannot merge, approve, label or edit its guards regardless of what the
   comment says. The channel adds no authority a tracker comment lacks, and tracker comments
   carry none.
4. **The bot token's blast radius is confidentiality and phishing, not command.** A token
   holder can read the owner's replies, send the owner messages, and redirect delivery so the
   job stops hearing replies. Every genuine notification links only to the tracker and the
   code host, where the platform authenticates the owner; the highest-authority signals
   (approve, merge, label, state) never transit the channel. Revoking the token ends the
   exposure.
5. **The job's tracker key is the poller's key.** Commenting and delegating as the owner is
   already what the Stage E poller can do, with the same file and the same accepted risk. No
   new key class is introduced.
6. **Bounded and idempotent.** One notification per event, keyed on the comment or activity
   that caused it so a restart resends nothing; a size and rate cap on relayed replies, above
   which the job logs and drops; angle brackets stripped from relayed text, because the
   dispatcher pastes a comment into its prompt inside an unescaped XML wrapper.

**Accepted, and named:** the dispatcher's re-prompt access check tests the *delegator*, not
the *commenter* — it never reads the commenter's id, and four of its re-prompt paths (the
stop signal, a re-prompt on a parked session, a repository-selection answer, and the answer
to a pending ask-the-user question) run with no check at all. Already accepted for the bounce
driver; the relay is one more writer in the same thread under the same acceptance, and in a
one-person workspace the only other writers are the owner's own tools. And the channel
provider stores the message text: a blocked-session question, which may quote code, sits on a
third party's servers. That is the owner's call and is listed below.

### One gap this closes as a side effect

Under a dispatcher that writes no pin, **nothing applies `agent:blocked`.** The session
requests it (§6 says it never applies it); on the GitHub-Actions backend the dispatch
workflow greps the marker and applies the label; on the live dispatcher no component reads the
marker, so a blocked ticket looks like any other in-progress ticket. The notifier must grep the
same marker to notify, and it is a dispatcher-side component, which is exactly the writer §6
names. This ADR proposes it applies the label as it sends, and that §6 gains one line saying
so for pin-less dispatchers. It is the owner's decision (below) because it makes a new job a
label writer. It is also what would make the tracker's own view-based routing usable at all.

### What stays in the tracker, on purpose

Ticket creation and state moves, plan and summary comments, finding tickets, clean review
verdicts, the tracker's own "your agent finished" notification to the delegator, post-merge
failure and conflict issues (already GitHub issues assigned to the owner), auto-merges (the
weekly review) and system-level events (the pinned status issue, per §15). The channel
carries the decisions that are the owner's and nothing else, or it becomes the noise it
exists to escape.

## Verified

Read this week from primary sources — the channel vendors' current documentation, the
tracker's developer documentation and SDK schema, the installed dispatcher's source
(v0.2.69), and the kit — by six readers, with two skeptics per load-bearing claim. Nothing
was wired: no bot, no token, no allowlist edit, no test message.

- **The dispatcher checks the session creator on a re-prompt, not the commenter.** The
  prompted-webhook handler calls an access check that reads `webhook.agentSession.creator`;
  the activity's author id is present in the payload and never read. The check runs only on
  the ordinary-continuation branch; the stop, parked-re-prompt, repository-selection and
  ask-the-user-answer branches return before it. Confirmed by both skeptics at the cited lines.
- **A re-prompt resumes the same session in the same worktree**, verbatim, with the comment
  body pasted unescaped into an XML wrapper (`resumeSessionId` → the harness's `resume`; cwd
  = the session's worktree). If the runner is still streaming, the text is injected live.
- **The dispatcher turns a harness ask-the-user call into a tracker elicitation** with a
  `select` signal, holds the pending question in memory only, and resolves it from the next
  prompted webhook. A daemon restart mid-question loses it; the eventual answer is then
  handled as an ordinary re-prompt. The dispatcher writes no session status on the tracker
  lane; the tracker sets state itself from the last activity.
- **The egress proxy is scoped to the session, not the daemon.** No proxy environment
  variable exists anywhere in the dispatcher's packages; the proxy ports reach the harness
  subprocess only as a per-session sandbox option, and the code's own comments say the proxy
  covers shell-spawned traffic only. A launchd job in the same account outside the dispatcher
  is neither sandboxed nor proxied. Confirmed by both skeptics.
- **No component under the live dispatcher reads the escalation marker or applies
  `agent:blocked`.** The only reader is the inert GitHub-Actions lifecycle job. Under an
  unpinned session the lifecycle-label and own-ticket guards stand down and the session
  holds a workspace-scoped tracker token, so today every `agent:*` label is session-writable
  in practice. Confirmed by both skeptics.
- **Slack** (added 2026-09-07, the correction behind decision 1). `conversations.history` and
  `conversations.replies` are plain authenticated GETs taking `oldest` + `cursor`, so a
  process that is offline between calls still retrieves everything posted in the interim — the
  channel is the durable store, bounded only by plan retention (90 days on free). Nothing in
  Slack's docs or terms obliges an app to use Socket Mode or the Events API; those are
  alternatives for *event delivery* only. Internal (non-distributed) workspace apps keep Tier 3
  limits — 50+ requests/minute, `limit` up to 999 — the May 2025 tightening applying only to
  commercially distributed apps. An **incoming webhook returns no message id**, so threading
  and tracking need a bot token rather than a webhook URL. On the free plan **guests are
  paid-only** and per-channel posting restrictions exist **only for `#general`**, so channel
  membership is the only access control — hence the private channel. Confirmed by two
  independent skeptics against the live pages.
- **Telegram.** One host, `api.telegram.org`; free, with per-chat rate limits and a
  4,096-character message cap; `getUpdates` is a bot-initiated pull needing no reachable
  server, mutually exclusive with a webhook; the token gives full control (read, send,
  redirect) and is revocable; no API method injects an update; `reply_to_message` carries the
  original message id; bot chats are cloud chats stored on the vendor's servers, not
  end-to-end encrypted; anyone can message a bot first, so the relay must drop every other
  sender. Confirmed by both skeptics on the live pages (Bot API 10.3).
- **Tracker-native routing.** A Slack channel or a person can subscribe to a custom view,
  and the only per-view triggers are "issue added to the view" and "completed/canceled";
  personal notifications are per-channel × per-category with no label filter; webhooks
  filter by team and resource type only. Thread sync is bidirectional only for explicitly
  synced threads; a reply under a channel notification post is not documented as syncing.
  An OAuth scope `comments:create` exists and personal API keys can be scoped to comments
  and teams. Confirmed by both skeptics.
- **Slack, Discord, push services.** Socket Mode needs a persistent WebSocket to a host
  returned at runtime and loses events while disconnected; the Events API needs a public
  URL; the Discord Gateway is a persistent WebSocket and interactions need a public URL;
  ntfy and Pushover have no reply feature. Read from the vendors' current pages.
- **iMessage.** A daemon has no access to the window server (Apple, *Designing Daemons* and
  TN2083; a 2024 Apple DTS answer says the rule stands); a LaunchAgent defaults to the Aqua
  session type and runs only while that user is logged in; automatic login is unavailable
  with FileVault on, which it is on the reference machine; the owner's Messages database is
  unreadable by the role account before TCC is consulted. One skeptic held that "cannot launch
  a GUI application" over-reads a 2016 page for a root daemon; the window-server conclusion
  stood.

**Not verified, and named as the gate on the reply half:**

- **That a comment created through the API in the session thread produces a prompt-type
  activity and so a re-prompt.** The tracker's docs say a re-prompt fires when a user creates
  a prompt-type activity, that agents cannot create one, and that the mutation for creating
  one directly is internal; they are silent on whether an API comment counts, or whether the
  actor type matters. The bounce driver rests on the same claim from the dispatcher's source
  and is gated on a live test (KIT-99). The relay is gated on the same test. **The one-way
  half does not depend on it.**
- Whether the tracker marks a session "awaiting input" on an elicitation. It publishes no
  activity-to-state table; the notifier keys on the elicitation activity being last, not on
  the state name.
- Whether the tracker restricts who may post into a session thread beyond workspace
  membership. Moot for one person; a question for the day a second joins.
- That the deployed dispatcher's sandbox is on: the startup banner read "deny-all with 19
  allowed domains" on 2026-09-03 per the field guide; the config file was not re-read here.

> **Update, 2026-09-17 — the first gate was met in production on 2026-09-08.** A comment
> created through the tracker API in a session thread did resume that session. The bounce
> driver posted "Stage E bounce 1 of 3" into a ticket's agent-session thread with the owner's
> key at 17:44:38 UTC, and the dispatcher's agent replied in the same thread at 17:45:58,
> answering it (TOD-117). That is the mechanism the relay uses, for the identity the relay
> writes with. **It does not show** that a comment from a *different* identity resumes a
> session: that is the cross-session question KIT-99 test 7 measures, still unrun. The owner
> accepted this as the relay's gate on 2026-09-17 (KIT-118).

## Owner decisions — all six ratified 2026-09-11

*Kept as the record of what was asked. Every one is now answered in the section below; nothing
here is outstanding.*

1. The channel itself, or the zero-code one-way fallback — which still needs the label writer.
2. Whether the question text may transit the channel provider, or only a title and a link.
3. One-way first as a separate step, or both halves in one build.
4. Whether the notifier applies `agent:blocked` (the §6 amendment).
5. Which PR event is the human moment until Stage E is on ("opened") and after ("reviewed
   and green").
6. Where the job lives: beside the Stage E poller, in whichever account that lands in.

## The decisions, as ratified (proposed 2026-09-09, ratified 2026-09-11)

These were recommendations when written; **the owner ratified all six on 2026-09-11**, and the
ADR moved to *Accepted*. Decision 1 changed in the ratification — from Telegram to Slack — and
decision 3 was refined; both carry a dated amendment note in place. They are written against this ADR's own *Verified* facts and
against the idea gate, whose executor (`scripts/pipeline_plan_executor.py`, shipped) is now a
concrete **producer** of the marks this notifier consumes. One synergy runs through all of
them: **the escalation content already lives in the tracker** — the executor posts the plan,
the rejection, the question, or the no-output note as a tracker comment carrying an invisible
mark — so the channel only ever has to carry the *ping*, never the content.

1. **Channel — Slack.** *Ratified by the owner 2026-09-11.*

   > **Amended 2026-09-11.** This decision originally read *Telegram*, and it rested on a
   > factual error in this ADR's own channel table: the Slack row assessed only Slack's
   > **push** transports (Socket Mode, the Events API) and concluded it needed a supervised
   > socket or a public URL. **Slack can simply be polled.** `conversations.history` and
   > `conversations.replies` are plain authenticated GETs with `oldest` + cursor, so the same
   > one-shot job that sends can also read — the exact property that made Telegram look
   > unique. The table row is corrected above. Verified 2026-09-07 against live vendor
   > documentation by two independent skeptics, along with: an internal (non-distributed)
   > workspace app keeps Tier 3 limits — 50+ requests/minute, up to 999 messages a page —
   > because the May 2025 tightening targets commercially distributed apps only.

   Three reasons, in order of weight. **Retention:** the Slack channel is the durable store
   (90 days on the free plan), where Telegram discards undelivered bot updates after 24 hours
   with no history API to recover them — so a laptop offline for a weekend loses nothing on
   one and everything on the other. **The multi-person path:** Slack is the only option whose
   model extends to a second person without rebuilding, which the owner wants to keep open.
   **The reply path costs the same either way** now that polling is on the table.

   Discord remains rejected (a persistent gateway or a public URL, and a bot can only DM
   inside a shared server), iMessage remains the sandbox-escape shape Stage E was rejected
   for, and push-only services still cannot reply.

   **One Slack-specific requirement this adds: the bot lives in a *private* channel.** On the
   free plan guest roles are paid-only and per-channel posting restrictions exist only for
   `#general`, so **channel membership is the only access control available** — and it is
   what supplies the identity gate the dispatcher's chat lane structurally lacks, since its
   user allowlist is never consulted on the Slack path. A public channel would let any second
   workspace member join uninvited and drive the agent with the owner's authority.

2. **Content — the ping carries a title and a link, never the question text.** A blocked-session
   question can quote code, and no mainstream chat provider stores it end-to-end encrypted —
   Slack holds message content on its servers under its own keys, as Telegram does for bot
   chats (Verified, above). It does not need to: the executor already writes the question as a
   tracker comment, so the notification is "**Planning needs your input on KIT-777** → <link>",
   and the owner clicks through to read and answer *in the tracker*, where the platform
   authenticates them. This keeps code off a third party by construction, not by a redaction
   rule that can miss. (On the reply half the owner's own short answer does transit the
   provider — capped and angle-bracket-stripped per the security model's fact 6; a one-line
   "yes, rotate on reuse" is the low-sensitivity case, and anything longer belongs in the
   tracker comment the link points at.)

3. **Sequencing — three pieces, not two.** *Refined 2026-09-11, because "two-way" was doing
   double duty and the ambiguity read as a conflict with the owner's stated requirement.*

   | Piece | When | Why there |
   |---|---|---|
   | **Notifier** — the ping plus a link | **First** | A day's work, adds no new authority, depends on nothing unproven |
   | **Conversational channel** — asking it questions, seeding an idea | **In the MVP** | This is what the owner means by "two-way". It needs no relay and does **not** depend on the re-prompt claim |
   | **Reply relay** — a reply waking a blocked session | **Deferred** | Gated on the same live re-prompt test as the bounce driver (KIT-99). The owner separately prefers tapping the link through to the tracker |

   So one-way-first and two-way-in-the-MVP were never actually in tension: only the *relay* is
   deferred, and it is the piece the owner wants least.

4. **`agent:blocked` — yes, the notifier applies it, and §6 gains one line.** Under a pin-less
   dispatcher nothing else is positioned to: the notifier is the dispatcher-side writer §6
   already names, and without a writer a blocked ticket is indistinguishable from an
   in-progress one (and the tracker's own view routing never fires). The session still only
   *requests* the label — it never applies it — so the §6 invariant holds. **Mapping for the
   planning lane** (the marks the executor now writes, and the principle behind each — see the
   table below): apply `agent:blocked` on `planning-needs-input` and `planning-no-output` (the
   run needs the owner, and no-output is the §13 silent case a label makes visible); do **not**
   apply it on `epic-awaiting-approval` (a normal approval, not a block) or `planning-rejected`
   (a loud, self-explaining comment already carries its own cue).
   **Named honestly:** this ADR's *Verified* section found that under the live unpinned
   dispatcher every `agent:*` label is session-writable in practice, so applying the label
   gives it a real writer but not yet integrity — tightening that is separate hardening, not
   this build.

5. **The PR human-moment — "opened" until Stage E is live, "reviewed and green" after.** A
   config toggle the notifier reads. Before the review lane looks first, "opened" is the only
   human moment; once the review lane handles opened→reviewed, ping only when it is actually the
   owner's turn, so the channel does not fire twice for one PR.

6. **Where it lives — beside the Stage E poller, in the same role account.** The ADR designs it
   as the poller's sibling: same env-file rule, same state directory, same one-tick shape, same
   credential class. No new account, no new credential, and it moves with the poller when the
   dispatcher is replaced (Phase 2).

### The marks the notifier greps (the producer ⇄ consumer contract)

The notifier keys on marks the pipeline *already writes*, so the two never share a second
shape. The idea gate's executor writes these on the tracker today (invisible HTML comments,
`<!-- pipeline-escalation: <label> -->`), and the stopped-session escalation and the bounce
lane write the rest:

| Mark | Written by | The human moment | Apply `agent:blocked`? |
|---|---|---|---|
| `epic-awaiting-approval` | plan executor (idea gate) | a plan is filed; approve the epic | no — it is an approval, not a block |
| `planning-needs-input` | plan executor (idea gate) | the planner asked a question, filed no plan | yes |
| `planning-no-output` | plan executor (idea gate) | a planning run produced nothing | **yes** — this is the §13 silent-failure case; without the label a run that vanished is invisible on the board, so it needs the forced human look a block gives |
| `planning-rejected` | plan executor (idea gate) | a plan was refused; re-plan | no — unlike no-output, a rejection is a loud, self-explaining comment naming what failed; the owner already has their cue, so no `agent:blocked` is needed to make it visible |
| `agent:blocked` (marker) | a stopped working session (`/work` step 5) | a session is blocked on a decision | yes (this is the case §6 already names) |
| `agent:needs-human` | bounce driver | the bounce budget is spent | yes |
| `agent:needs-human` | planner job (idea gate), on the cancelled planning ticket | a planning ticket's routing could not be confirmed; all planning is stopped until the probe is signed again (KIT-184) | yes — the label lands on that dead planning ticket, never on the idea |
| `needs-human-session` (KIT-282) | a stopped working session, any author | it stopped for good; a person takes it from here | `agent:needs-human` |
| `needs-human-routing` (KIT-282) | planner job, accepted only from `executor_actor_ids` | the `agent:needs-human` planner row above, under a mark of its own | `agent:needs-human`, on that dead planning ticket |
| `fixes-spent` (KIT-282) | bounce driver, accepted only from `bounce_actor_ids` | the `agent:needs-human` bounce-driver row above, under a mark of its own | `agent:needs-human` |
| `planning-failed` (KIT-338) | planner job, accepted only from `executor_actor_ids` | planning stopped without a plan: how, and what to do next | no — the run is over, so the page is the cue |
| review "NOT reviewed" | review publisher (§14) | a review could not run | no — it is a CI-visible verdict, not a person's decision (paged since 2026-11-04 as `review-declined`, below) |
| `fix-not-pushed` (KIT-336) | bounce driver, accepted only from `bounce_actor_ids` | a fix was asked for six hours ago, and nothing was pushed | no — the driver applies `agent:needs-human` with its notice |
| `review-declined` (KIT-336) | the review poller's outcome records, never a comment | a review could not run; why, from a fixed list | no — the review is stuck, not the work |
| `review-partial` (KIT-336) | the review poller's outcome records, never a comment | a review left files unread; how many | no — the review is stuck, not the work |
| `review-left-behind` (KIT-455) | the review poller's outcome records, never a comment | a review left files unread, and the PR moved on, so no review of them is coming; how many | no — the review is stuck, not the work |
| `conflict-gave-up` (KIT-350) | the status job's file, never a comment | the conflict loop gave up on a pull request's merge conflicts | no — the pull request is stuck, not the work |
| `union-red` (KIT-350) | the status job's file, never a comment | a pull request is red only with the other open ones | no — the pull request is stuck, not the work |
| `session-ended-empty` (KIT-350) | the status job's file, never a comment | a session ended with no pull request and no question | no — the session asked for nothing |
| `daemon-health-incident` | heartbeat monitor (KIT-156), accepted only from `monitor_actor_ids` | a watched Stage E daemon, or the notifier, needs a look | no — daemon health is not a ticket's lifecycle |
| `daemon-health-recovered` | heartbeat monitor (KIT-156), accepted only from `monitor_actor_ids` | the watched daemons are reporting again | no — daemon health is not a ticket's lifecycle |

New producer marks are added to this table in the same PR that ships them, so a mark the
notifier cannot page on never exists silently.

> **Implementation note, 2026-09-13.** The shipped notifier applies **`agent:needs-human`**
> on the `agent:needs-human` mark, not the `agent:blocked` this table's last data column
> says. §6 routes the two labels differently — blocked means a question is waiting, needs-human
> means the work is terminal until a person acts — so answering a needs-human mark with a
> blocked label would file it where someone looks for a question to answer. The four planning
> rows match the table exactly, and §6's invariant is untouched either way: the session
> requests the label, this job applies it. Recorded here rather than changed in the decision,
> which stays the owner's to confirm. The reasoning lives beside `MARKS` in
> `scripts/pipeline_notify_local.py`.

> **Confirmed by the owner, 2026-09-17.** The shipped mapping is the decision. Read the table's
> `agent:needs-human` row as applying **`agent:needs-human`**, for the reason in the note above
> (KIT-115).

> **Note, 2026-10-29: what each page says (KIT-281).** "The human moment" above is what a
> mark means, not the words a person reads. Each page now opens with a sentence or two of
> plain words per mark, saying what happened and what, if anything, is needed. Then comes
> the ticket on a line of its own, `Ticket: "<title>" (<id>)`, then the link. Decision 2
> holds: `build_message` still takes the mark, the id, the title and the link, and nothing
> else. The words claim only what the mark means, since the notifier never reads the
> comment's body. The title is never part of them: anyone who can edit a ticket writes its
> title, so it keeps its own field and loses its double quote marks, the characters that
> look like one, and any pair of single ones. A page that asks a person to do something
> opens with an @mention of each id in `mention_chat_user_ids`, empty by default. Which
> pages those are is chosen by the mark, never the author: on a one-key install one author
> id writes the executor's, the monitor's, the bounce driver's and the finding job's marks.
> Two gaps stay open. The `agent:needs-human` mark still stands for three causes, so its
> page names none of them and the comment on the ticket says which; telling them apart
> needs each producer to write a mark of its own per cause. And the installer checks only
> each mention id's shape: it cannot refuse the chat bot's own id, because it does not know
> it. The words live in `MARKS` in `scripts/pipeline_notify_local.py`, and its selftest
> pins each one.

> **Note, 2026-11-03: each needs-a-person cause has its own mark, and the ready page says
> more (KIT-282, KIT-337).** The first gap above is closed. The notifier reads
> `needs-human-session` for a stopped session, the planner job writes `needs-human-routing`,
> and the bounce driver `fixes-spent`, and each page names its cause. The session brief
> told sessions to keep `agent:needs-human` until every notifier that reads its sessions knew the new
> mark, since an older one drops a mark it does not know unpaged; it tells them to write
> `needs-human-session` since 2026-11-05 (KIT-419); the planner job's installer
> likewise never moves the planner ahead of the notifier in `~/.stage-e/kit`. Each still adds `agent:needs-human`. The
> planner job's and the bounce driver's count only from their keys' author ids; from anyone
> else, or while `bounce_actor_ids` is unset, they page as `agent:needs-human` does, in its
> general words, and the pass names them, so a stop is never left unpaged and a cause is
> never named without a key holder behind it. The old mark is still read, in its general
> words. The ready-to-merge page now also reads two exact-shape lines from the bounce
> driver's comment: `Small notes: <n>` and `Label owed: hooks-change`. They reach
> `build_message` as a count and a flag in a typed `detail`, which refuses text, so
> decision 2 still holds by construction.

> **Note, 2026-11-03: the planner job pages every stop without a plan (KIT-338).** It writes
> one mark of its own, `planning-failed`, on a refusal before a run and on every run that
> ends without a plan, a stopped run included, and it now holds the executor's own refused or
> empty-run page back on every run, so a run never pages twice. The page is built from one
> exact-shape line on the comment's line 2, read only from `executor_actor_ids`: how planning
> ended (a key from a fixed list), the runs, whether anything may have been filed, and the
> idea to replan where a replan can work. These reach `build_message` as a key, a count, a
> flag and a ticket id in its exact shape, so decision 2 still holds. With `replan_in_dm` on,
> a page in direct messages ends with `To plan it again, send replan <idea> here as a new
> message.`, added after the words; it is off by default, since only a Slack bridge that acts
> can answer it. No refusal before a run offers a replan. Decision 4's `agent:blocked` on an
> empty run now applies only to a run the planner job does not own: the planner's own page
> adds no label, because that run's ticket is already closed.
>
> KIT-321 adds the plan executor's own planning pages. With `replan_in_dm` on, each ends in
> direct messages with a fixed line naming the page's own ticket, the planning ticket, which
> the bridge reads as its idea. The planner's question, which still pages on its own, says
> first `Put your answer in the idea's description`. The refused and empty-run pages come
> only from a run the planner job did not start. Each page takes a flag for its line, never
> text, so decision 2 still holds.

> **Note, 2026-11-04: the plan-ready page counts what came with the plan (KIT-274).** The
> executor writes one exact-shape line on its summary's line 2, under `epic-awaiting-approval`:
> the epic, its pieces, and how many questions the planner filed with it as notes. It is read
> only from `executor_actor_ids` and reaches `build_message` as an id and two counts, so
> decision 2 still holds: the page says how many open questions there are, never what they
> say. A page in direct messages keeps that detail in its ledger record, and the Slack bridge
> reads it there to ask its own approve question, naming the count.

> **Note, 2026-11-04: a stuck pull request pages you (KIT-336).** The table first left a
> review that could not run unpaged, as a verdict CI shows. In practice nothing shows it to a
> person: a declined review is announced once, on the pull request, and then held in silence
> by the bounce driver (KIT-142). So it pages now, and so does a review that left files
> unread, and a fix asked for and never pushed. The bounce driver's six-hour notice opens
> with `fix-not-pushed`, which counts only from `bounce_actor_ids`, like `fixes-spent`. The
> two review pages are **not marks on a comment**. They are read from the review poller's
> own outcome records, which only its role account writes, through
> `scripts/pipeline_notify_events.py`. A review mark in a comment is never paged, since a
> session can write a comment; the pass names it instead. A declined review's page says
> why from a fixed list of the poller's reasons, never in the record's own words. A partial
> review's page says how many files no review read, and waits two hours first, since the
> poller reviews withheld files on their own (KIT-425). Each pages once per pull request and
> head, from records under two days old. `review_state_dir` names the poller's state
> directory; empty, both are off and every pass says so. Decision 2 holds by construction:
> each reaches `build_message` as a key or a count in a typed `detail`.

> **Note, 2026-11-04: problems only GitHub sees page you (KIT-350).** Three more pages come
> from the status job's file (contract §16), through the same module, never from a comment:
> a conflict the conflict loop gave up on, a pull request red only with the other open ones,
> and a session that ended with no pull request and no question. The status job takes the
> first two from comments only the GitHub Actions bot writes. The first two link the pull
> request; the third links its own ticket on the tracker and nothing else. Before the third
> pages, the pass's own tickets say whether the session wrote a question mark since it began.
> A ticket the pass did not read, or a comment window too full to tell, pages nobody and
> declines the pass by name. Each pages once, from entries under two days old: a conflict
> per episode, a union red per head of the pull request (the verdict's own key changes on
> every merge), a session per session. The union check now names the head it judged on its
> marker's second line, and the status job keeps a red verdict only for the current head, so
> a push that fixed the pull request pages nothing. `status_file` names the file; empty, all
> three are off and every pass says so. Decision 2 holds: each page is its mark's words alone,
> with an empty `detail`.

> **Note, 2026-11-18: a planning run on our own runner (KIT-705).** Where a project's
> `lanes.plan` is on, the planner job asks our own runner for a plan run on the idea itself,
> and makes no planning ticket. Its `planning-failed` page then sits on the idea. Its line 2
> may say `Ended: not-started`, when the runner would not start the session, and the page says
> "the runner wouldn't start its session". A `stopped` run now reads "it was stopped before it
> finished", true on either lane. The page still adds no label, since the run is over; the
> KIT-338 note's reason, a closed ticket, holds on the old lane only. Decision 2 holds: the new
> word is one more key in the same fixed list.

## Update 2026-09-17 — the conversational lane, the front door, paging and the relay

Five owner decisions, taken after the dispatcher's source was read at the installed version,
0.2.69. Each amends one piece of this record. The six decisions above otherwise stand.

### 1. The conversational lane runs on the dispatcher's own Slack transport

Decision 3 put a conversational channel in the MVP without saying where its agent runs. The
design note that followed recommended a sandboxed dispatcher entry fed by this notifier, in the
review lane's shape. **The owner chose the dispatcher's built-in Slack transport instead, with
its tool grant trimmed** (KIT-117). His reason: he prompts it directly, and a faster, more
capable agent is worth the residual risk.

What was measured, and what each fact decided:

| Fact about the built-in chat lane | Consequence |
| --- | --- |
| It gets no sandbox. Only the ticket path passes sandbox settings | No egress allowlist and no write confinement |
| Its tool allowlist is enforced. The permission callback that allows every tool is attached only on the ticket path | Trimming the grant is a real fence |
| Its `disallowedTools` is hard-coded empty | Only the allowlist can fence it |
| Its default grant includes `Monitor`, whose parameter is a shell command, and `Task` | These are the removals |
| After the trim, the dispatcher re-appends every tool server it built for the session: the tracker, its own tools, its docs and Slack | **The trim cannot remove the dispatcher's tool server** |
| That server runs in the dispatcher's unsandboxed process. One tool delivers a message into any running session by id without checking the caller; another reads any file path and uploads it, optionally public | The lane can steer any session and read any file the role account can (KIT-162) |
| Its working directory is a fresh folder, not a repository | The kit's PreToolUse hooks do not apply. Only the role account's user-level settings would |
| The dispatcher rewrites its own config file when the tracker token refreshes | That file cannot be made read-only to the role account, so the lane can rewrite every other session's fence |
| It is inbound only, on a webhook path, verified by Slack's signing-secret HMAC when the secret is set | The front door gains a path (2, below) |
| The access check runs only on tracker webhooks. The Slack path has no user or channel allowlist | Any member of the Slack workspace can start a session |
| Its bot token is read from the dispatcher's environment, which every session inherits, and a Slack tool server is injected into every lane when the token is set | Every coding session holds the chat bot's token (KIT-157) |

**Conditions.** The grant drops `Monitor`, `Task` and `ScheduleWakeup`. The role account's
user-level settings deny reads of secret files through the `Read` tool; they do not stop the
upload tool. The Slack workspace has one member, because workspace membership is the only gate.
There are **two Slack apps**, so the notifier's token never enters the dispatcher's environment
and a leaked chat token cannot pass as a notifier ping. The Slack tool server is fenced off every
coding entry (KIT-157).

**Accepted residuals.** No sandbox on that lane. It can rewrite the dispatcher's config. There is
no identity check beyond Slack workspace membership. It can steer any running session. It can
read any file the role account can read and upload it, optionally public, so a fetched web page
can drive a credential to a public link without a shell. Any coding session can read the chat
bot's token. Steering and file upload were accepted after a recommendation to hold the lane
until a deny rule was measured, which the owner declined. Coding sessions keep the same tool
server, also by decision (KIT-162).

This reverses *Who sends* for this one lane: it is the shape rejected there, a channel
credential in the environment every session inherits. It is accepted with that named. The
notifier is unchanged and stays the only sender of pings, outside every session.

### 2. The front door gains the Slack webhook path

The one inbound path this record avoided is added, for the conversational lane only, and
verified per request against Slack's signing secret. Without the secret the dispatcher falls
back to a bearer check that no client can currently satisfy. That accident is not relied on.
The notifier still needs no inbound path.

Signature verification is switched on by the same setting that makes the dispatcher's web
server listen on **every network interface** instead of this machine only; the two cannot be
separated. Every route then answers the local network directly, past the front door. So the
owner applies a packet-filter rule, persisted across reboots, that refuses the dispatcher's port
on every interface except loopback, and verifies it from a second device. The front door still
connects locally. The application firewall is not used: it does not close a port a signed app
already holds.

**The dispatcher's API key stays unset.** Setting one would close the tool server's open auth
check, but any value also marks the dispatcher as paired with its vendor's hosted service, which
registers a failure-report tool that posts session recaps and quotes to that service from outside
the sandbox, with no opt-out. Accepted instead: a process already on this machine can call the
tool server, given a live session's id.

### 3. Heartbeat-monitor incidents page through the notifier

The monitor posts under the owner's own key, and the tracker does not notify a user of their own
comments, so its page reached nobody. Its incident and recovery comments gain marks the notifier
pages on. They carry no label and are accepted only from the monitor's author. The monitor also
starts watching the notifier's own heartbeat (KIT-156). Still uncovered: the notifier's own death,
which needs an off-box probe (KIT-45).

### 4. The relay is built now, off by default

Its gate is met (the update under *Not verified*). It ships behind a switch that defaults off, so
the notifier stays send-only until the owner turns it on (KIT-118). The reviewer's basis does not
yet include comments that arrived after delegation, so a relayed instruction still lands outside
what review checks. That half is open (KIT-118).

### 5. The needs-human label stands

Recorded under the marks table.

## Update 2026-09-24 — the daemon-health page is built (KIT-156)

Decision 3 of *Update 2026-09-17 — the conversational lane, the front door, paging and the
relay* (its section *3. Heartbeat-monitor incidents page through the notifier*) is built as
decided: two marks, no label on either, accepted only from the monitor's author, and the
notifier watched as a fourth job. The owner settled four open points on 2026-09-24:

- **A notifier exit 3 is failing** for the monitor. The notifier declined something it found:
  a ping or a label did not land, or a per-pass cap held events back. The review poller's
  exit 3 stays good: that is the poller doing its job.
- **Recovery comments ping too.** At the flap rate measured on the monitor's ticket, that is
  about ten pings a week.
- **`monitor_actor_ids` is optional.** Absent, the marks are accepted from nobody and every
  pass says `daemon-health marks: OFF`, so a config written before the key existed keeps
  loading. The installer composes it from `MONITOR_ACTOR_IDS` (default `self`, or `off`).
- **The comment window is left as it is.** The notifier names the monitor's ticket as
  saturated once it carries more comments than one pass reads. That warning is accepted.

What was built, beyond the decision:

- **Line 1 is the only line that can carry a mark.** The monitor defuses `<!--` and `-->` in
  every value it takes from a heartbeat, by the plan executor's rule. A mark forged in a
  heartbeat field cannot reach line 1.
- **A health mark from any other author is named**, with its ticket, comment and author, in
  the pass summary, and changes no exit code. The planning marks' unauthorised skips are
  still only counted.
- **The monitor reads the notifier's integer exit** through the exit table the Stage E jobs
  share. A dry-run heartbeat is judged by its time and named a rehearsal.
- **A comment that names a stopped notifier says it pinged nobody.** One whose last pass
  exited 3 is running, reads the comment on its next pass, and the comment says that instead.
- **Pings for one ticket go out oldest first**, by each comment's time, so an incident and its
  recovery found in one pass end on the current state. A health mark seen while
  `monitor_actor_ids` is absent is deferred, not dropped: switched on later, every one still
  in the window pings then.
- **The Stage E installer decides whether the notifier is watched** (`NOTIFIER_JOB_LABEL`),
  from what launchd holds and from the notifier's own config, which it reads only at
  `~/.stage-e/notifier.json` and only when launchd runs the notifier on that file. A notifier
  unloaded with its plist still installed is **paused**: not watched on that run, said by
  name, and no failure. A label with no job and no plist is refused, and the `code` step asks
  before it stops anything, so a refusal never leaves the monitor unloaded. The monitor
  refuses a watched job's heartbeat directory inside a git working tree. The notifier's
  installer never writes the monitor's config. The Stage E step owns that file whole and
  would revert anything written into it (the KIT-171 defect class). The notifier's installer
  reads it for its handover, and says ON only when the monitor's config, the monitor's own
  heartbeat and the notifier's own config file all agree — never from `notifier.conf` alone.
- **The notifier's installer asks the role account's clone which config keys its notifier
  knows** before it writes a config. A clone older than this change would refuse
  `monitor_actor_ids` on every pass.

Still open: the notifier's own death (KIT-45). Who can really write the mark is anything
holding the monitor's tracker key, as for the planning marks (`docs/NOTIFIER-OPERATOR.md`,
*What is not proven*).

## Update 2026-10-10 — the pull-request moment, "reviewed and green", is built (KIT-225)

Decision 5's second half. When Stage E concludes a pull request clean or below the
threshold, the bounce driver leaves one comment on the coding ticket, before it moves the
ticket: the `ready-to-merge` mark on line 1 and the pull request alone on line 2. A failed
comment stops the conclusion with nothing moved, so the next pass says it again; a `ready`
ledger row, naming its head, keeps a retried move at that head from saying it twice. It is
not once-only. A comment the tracker saved without answering counts as failed and is said
again: a repeated page, chosen over a lost one, the same trade the notice path makes. A
later conclusion at a new head, after a refused move and another bounce, says it again too.
The budget-spent comment now opens with `agent:needs-human`, so that moment pages too.

The notifier accepts `ready-to-merge` only from `bounce_actor_ids`, on the daemon-health
pattern: optional, OFF and said while unset, deferred not dropped, a forgery named and
skipped. It applies no label. Its ping links the pull request instead of the ticket, read
from line 2 only for that author and only in the exact shape of one, so `build_message`
still takes no comment text. The installer resolves `BOUNCE_ACTOR_IDS` (default `self`, the
Stage E key's user) like the monitor's ids, and its handover says OFF when `self` and the
driver's key differ, since every real mark would then be skipped. The "opened" half is still
not built: it needs the code host, which the notifier does not read.

## Update 2026-10-10 — a filed finding pages (KIT-243)

The finding job files a session's follow-up into the backlog with the owner's own key, so
Linear notified nobody. It now leaves one comment on the new ticket: the `finding-filed`
mark on line 1 and the source ticket on line 2. The seen-set records the mark `owed` before
the post and `posted` after; a pass that leaves one owed exits 1, and the next retries it
after reading the ticket, so a post whose answer was lost is never made twice.

The notifier accepts `finding-filed` only from `finding_actor_ids`, on the same pattern as
`ready-to-merge`. It applies no label, and pages once per finding TICKET rather than per
comment, so a doubled mark still pages once. The installer resolves `FINDING_ACTOR_IDS`
(default `self`).

## Update 2026-10-10 — the Slack bridge replaces the reply relay (KIT-224)

The relay stays built and off. The owner chose the Slack bridge to carry replies instead
(`docs/adr/2026-10-10-slack-bridge-acts-for-the-owner.md`): it checks every sender with Slack
and accepts any full member, where the relay accepted one configured user. The notifier's
part is one new switch, `bridge_pings`: it records each `agent:blocked` ping's target in a
file the bridge reads, and it refuses to run with `reply_relay` on as well.

## Update 2026-09-24 — the chat lane is on, and the composer writes (KIT-197, KIT-196)

**The lane was switched on, and kept on.** A deployment turned the conversational lane on on
2026-09-24, in the order the composer prints. Three live-file edits the composer only
described were made with three small scripts instead, tested on fixtures first: the grant,
fences and read denies merged into the dispatcher's config and the role account's user
settings; the four names written into the dispatcher's env file from hidden prompts; and one
path appended to the front door's allowlist line. `verify` then measured every row as
applied, and the door answered `401` on the Slack path, `401` on the tracker path and `404`
on the config-update route.

The live check found one thing the source reading had not (KIT-196). A chat session is
shown every built-in tool, and the grant is enforced at call time, so a tool listing proves
nothing. Calls were tested instead. Read-only commands **ran**, through Bash and through
`Monitor`: the SDK's default permission handling approves them whatever the grant says. A
write, a `touch`, a chained `echo …; touch …` and `Monitor` running `touch` were refused.
A Bash read of a path under a user-level `Read` deny was refused. `log_failure_mode` was
absent, as it is while `CYRUS_API_KEY` is unset. **The owner kept the lane on with a
read-only shell as a named residual.** It adds to the accepted residuals under *1. The
conversational lane runs on the dispatcher's own Slack transport*, in *Update 2026-09-17*:
the lane can read, through a shell as well as the `Read` tool, any file the role account
can read that no deny rule covers.

**The composer now writes (owner decision, 2026-09-24).** It had been print-and-verify only.
The three scripts' behaviour moved into it as subcommands a person runs:

| Subcommand | Piece | What it writes |
| --- | --- | --- |
| `merge [--apply]` | 1, 2, 5 | the grant and fences into the dispatcher's config, in place; the read denies into the role account's user settings |
| `env-names [--remove]` | 3 | the four names into the dispatcher's env file, from two hidden prompts |
| `front-door [--apply] [--remove]` | 7 | one path on the front door's one allowlist line, then the door's own validation |

Each refuses under a model, before its conf is read. Each writes as the role account,
through one program handed to that account's shell, with every value on standard input and
none in an argument. `merge` and `front-door` re-read the file, as they start and again just
before the write, and refuse when it is not the file they planned from: the dispatcher
rewrites its config when it refreshes a tracker token. `env-names` has no separate plan; it
reads and replaces the env file in one pass, and nothing else rewrites that file. Each
writes nothing when nothing would change, and otherwise backs the file up first, under the
role account's home, at mode 600; the user-level read denies now cover that folder and the
role account's own env file. A dry run is the default where there is one. `env-names`
refuses without a terminal, and until `verify`'s fence and port-block rows both measure as
applied: the fence before the token, and the block before the listen, on the port the
dispatcher really listens on. It compares the chat token with every value in the role
account's env file, where the notifier keeps its own, and writes nothing when it cannot read
that file. **Restarts and the port block stay printed commands the owner runs**, as
installers never load jobs: a new card restarts the dispatcher only when its own `/status`
answers `idle`, starts one launchd does not hold, and shows the state and log of one that
holds but does not answer; another turns the lane off in order. `verify` gains a row that
reads the front door's allowlist line. The live-check card now tests calls, not the listing,
and names KIT-196. A deployment that was on before this change adds the new conf keys and
runs `merge --apply` once, for the two new read denies; `docs/CHAT-LANE-OPERATOR.md`,
*Already on before this change?*, has the steps.

The writers are guarded the way `verify` is: they need administrator access, asked for once,
and they refuse in an agent environment. The markers are environment variables a session
could unset, so that refusal is tamper-evident, not tamper-proof, as for every other command
here.

**"One member" becomes "fully trusted members" (owner decision, 2026-09-24).** *1. The
conversational lane runs on the dispatcher's own Slack transport*, in *Update 2026-09-17*,
kept the Slack workspace to one member, because workspace membership is the lane's only
gate. The owner replaced that with a rule that admits more people on stated terms. Every
member of the workspace must be someone the owner would trust with the role account itself.
Nothing narrows what a member can do: the tracker's `allowedUsers` list does not apply to
Slack, so every member can read every file and token the role account can read, steer any
running session, write to the tracker, and run read-only shell commands. Members are full
members only, never guests or shared-channel users, and every one signs in with two-factor,
because each member's Slack account becomes part of the boundary. The lane is turned off
before anyone who does not meet that joins. The composer's opening warning, its order, the
app-creation card and its "never" list now say this rule, and a selftest keeps the old one
from returning.

## Update 2026-10-10 — the tracker's merge and review tools are denied by name (KIT-212)

**What was open.** The chat lane holds the tracker's whole tool server. Its hosted server
carries six tools that act on a pull request: `merge_diff`, which merges one or queues it
to merge; `submit_diff_review`, which records a review decision, an approval among them;
and `update_diff`, `save_diff_comment`, `resolve_diff_thread` and `delete_diff_comment`.
Nothing on the chat lane refused them. The kit's hooks do not run there, and the grant is
the lane's only fence. So "never merge or approve" rested on the tracker's own permissions.

**Why the grant cannot close it.** The dispatcher appends `mcp__<server>` for every server
it built, whatever `slackAllowedTools` names (edge-worker `ToolPermissionResolver.js:72-77`),
and the chat lane's `disallowedTools` is hard-coded empty (`RunnerConfigBuilder.js:78`).
Naming single tracker tools in the grant would change nothing.

**Decision.** Piece 5 gains six tool rules, `mcp__linear__<tool>` for each of the six, in
the role account's user settings. That is the one settings file every session of that
account loads (`ClaudeRunner.js:499`). The diff tools that only read stay, so the chat lane
can still read a change to explain it. Every session the role account runs loses the six,
coding, review and planning sessions too. That is intended: no part of the pipeline merges,
approves or reviews a pull request through the tracker.

**Measured 2026-10-10**, on the build the dispatcher runs (agent SDK 0.3.245, Claude Code
2.1.245, checksum matching the SDK's manifest), with a stand-in server named like the
tracker's and offering one write tool and one read tool. A deny rule naming the write tool
took it out of the session's start-up tool list and left the read tool. It did so with no
permission callback, the chat lane's shape, and with one that allows everything, the ticket
lane's shape. The control run, with no rule, listed both. No model call was made, so a
refused call itself was not observed.

**`verify` gains `chat-tools`.** It reads the newest chat session's start-up line from that
session's own log, by tool name only, and only in the folders the dispatcher names for chat
sessions. It names any of the six the session holds. It also names any tracker tool the
list does not cover whose name says it may merge, approve or act on a diff, so a tool the
tracker adds later is seen, not missed.

**What it does not close.** A session holding a GitHub token with write access can still
merge through GitHub; the session's own grant and the repository's branch protection
guard that path. And a session already running when the rules are merged keeps the six
tools until it ends, so `merge` prints the idle-restart card after it adds them. The tool server's upload and steering residuals (KIT-162) are unchanged. The kit's
PreToolUse hook lists five of the six as tracker writes, but it does not run on the chat
lane, and on the dispatcher's lane it acts only where a pin exists.

## Update 2026-11-03 — the session-feedback tool is denied by name, and the KIT-162 residual narrows (KIT-344, KIT-354)

**What was open.** The dispatcher's own tool server gives every session
`linear_agent_give_feedback`. It feeds text into any running session, or wakes a finished
one, and never checks the caller (KIT-162). The owner accepted that on 2026-09-17, beside
the server's file upload. On 2 Nov he decided to remove the tech lead's direct line into
sessions once a test showed a deny works (MVP 1, decision 8).

**Measured live on 2026-11-03**, with `scripts/pipeline_chat_lane_probe.py` on dispatcher
0.2.73, run by the owner. The probe posted in the bridge's back room, so it went with the
cutover (KIT-492); these answers are its record:

| Question | Answer |
|---|---|
| Does a deny in the role account's user settings take the feedback tool away? | YES. With the rule, the chat session's start-up list lost the tool and kept the server's six others. Without it, the tool was there. |
| Does a reply the tech lead posts under a finished session's thread wake it? | NO. The reply landed under the thread, and the session stayed finished for three minutes. |
| Can a chat session write the memory folder every chat thread shares? | YES. It wrote the probe's note there with no `Write` in its grant. |
| Do the tech lead's own timers run? | NOT MEASURED. It never called `ScheduleWakeup` when asked. |

**Decision.** Piece 5 gains five rules, by the KIT-212 mechanism:

- `mcp__cyrus-tools__linear_agent_give_feedback`;
- `ScheduleWakeup`, `CronCreate` and `RemoteTrigger`;
- an `Edit` rule on `<dispatcher home>/slack-memory/**`.

Every session the role account runs loses them. Nothing in the pipeline uses them: the
feedback tool serves only the dispatcher's orchestrator prompts, which the kit refuses. The
tech lead speaks first only when the bridge wakes it (KIT-356). The bridge passes the DM's
recent conversation under each question (KIT-298), so the shared memory folder carries
nothing the design relies on. `verify`'s `chat-tools` row checks the newest chat session
holds none of the four tools.

**What it closes.** The tech lead's direct line into a session: the feedback tool is gone,
and a reply under a finished session's thread does not wake it. Only the bridge passes the
owner's words to a session. The same holds for every coding, review and planning session.
The timers are off whether or not they ran.

**What stays open (KIT-162).**

- **`linear_upload_file` still reads any file the role account can read**, outside every
  `Read` deny, because it runs in the dispatcher's process. The owner kept it on 2026-09-17.
  Coding sessions use it for screenshots.
- **`get_agent_session_contents` still reads any session's prompts and results** (0.2.73).
  The owner allowed it on 2026-10-10.
- **The endpoint's auth check passes everything while `CYRUS_API_KEY` is unset.** A process
  on this machine can call the server's tools over loopback, the feedback tool included, if
  it has a live session's id. A coding session's own shell is such a process: its sandbox
  allows localhost. A user-settings deny reaches a session's tools only, not that path. The
  chat lane's shell is read-only (KIT-196), so it cannot make that call.
- **A reply under a RUNNING session's thread** was not measured. Only a finished one was.
- **The memory rule is not yet seen to hold.** Claude Code allows writes to its memory
  folder by its own rule, and that this deny outranks it is not measured. The probe's
  answer 3 reads NO once it does.

## Update 2026-11-11 — a follow-up the acceptance check asked for pages in its own words (KIT-607)

The finding job now also files the acceptance check's follow-up requests (contract §25). Its
`finding-filed` page says a dev asked, which is wrong for these. So the job leaves a second
mark on such a ticket instead: `acceptance-finding-filed`, with the epic on line 2. Its
page says the acceptance check asked.

It belongs to the finding job's group, so nothing else changes: the notifier accepts it only
from `finding_actor_ids`, applies no label, asks nothing of the owner, and pages once per
finding ticket across both marks. The table now has twenty-five marks.

## Update 2026-12-24 — the tracker renamed its tools, and `verify` reads a ticket session's list (KIT-988)

**What was open.** The six tracker rules of 2026-10-10 hold exact names. The tracker has
renamed its tools since: `merge_diff` became `MergePullRequest`, `submit_diff_review` became
`SubmitPullRequestReview`, and `EnablePullRequestAutoMerge` is new. No rule matched a new
name, so a coding session could merge or approve through the tracker. Nothing noticed.
`chat-tools` reads the newest chat session's list, and since the cutover (KIT-492) no chat
session starts.

**Decision.** Piece 5 gains fourteen rules. Seven take the tracker's current tools that
merge, review or change a pull request, as `mcp__*__<name>`. Claude Code takes a `*` in a
deny rule's tool name since 2.1.166, so one rule holds however a session spells the server.
Six take the old names the same way, because nobody has measured which names the role
account's connection offers. The six exact rules stay beside them: they need no `*` to work.
The last is `Monitor`. It runs a shell command, which a hook on Bash does not see before
Claude Code 2.1.314. No part of the pipeline uses it.

**`verify` gains `coding-tools`.** It reads the start-up list of the newest ticket session
that held the tracker's tools. It judges each tool by the words in its name, so a later
rename is seen. It names each such tool that no live rule takes. It fails when a rule was
there before the session started and the tool was in the list all the same. It says
`UNKNOWN`, never a pass, when it has no list from the last seven days. A session's first list
can miss the tracker, which connects in the background, as a deployment's chat session
showed on 2026-11-09. So it reads on to the list a later turn writes.

**Why not a list of allowed tools.** The tracker had 147 tools on 2026-12-24 and adds more.
Each harmless one would read as a fault until the kit named it.

**What it does not close.** A tool whose name says none of the words is not seen.
`PostComment` and `ResolveComment` stay, because tickets need them. The tracker can also run
automations, and no rule here judges what one is told to do.
