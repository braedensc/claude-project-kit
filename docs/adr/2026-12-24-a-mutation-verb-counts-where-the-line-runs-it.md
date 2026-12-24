# A mutation verb counts where the line runs it

**Date:** 2026-12-24 · **Status:** Accepted on merge · **Context:** three reads of a hook refused on 2026-12-23

## Decision

Two changes to the PreToolUse hook, in one pull request because both are in the shell lexer's
reading of a command.

1. **Self-protection's Bash arm asks a second question.** The pattern that guards the hook
   files (`_mutate_re`, shared with the git-store guard and grader-path protection) found a
   verb (`install`, `rm`, `tee`, `sed -i`, a `git` subcommand, an interpreter) anywhere on
   the line. It is now the first test only. When it matches, the shell lexer is asked
   whether that verb is the word a command **runs**, with the protected path among that
   command's own words. If not, the command passes. The redirect arm is unchanged.
2. **The lexer follows more of what stands before a command.** One table, `_WRAPPERS`,
   names each wrapper, its options that take a value, and its own leading words:
   `timeout 300`, `nice -n 5`, `doas`, `caffeinate`, `stdbuf`, `arch`, `ionice`, `setsid`,
   `noglob`, and the older ones. `NAME+=x`, `NAME[i]=x` and a name with a letter outside
   ASCII are assignments. `su -c` and `find -exec` are followed. Every guard that asks
   which word a command runs reads the same table.

## Why

- **The verb list refused reads.** A `git grep` whose pattern named `install`, and a `cat`
  and a `sed -n` of a hook under a folder named `install-guard`, were all refused. Every
  arm of the pattern had the fault, not only `install`.
- **A refusal with no cause teaches the wrong thing.** A session that is refused a read
  learns to respell, which is the habit the guards exist to make visible.
- **The install guard had the lexer's gaps.** `timeout 300 npm install x`, `nice`,
  `xargs -n 1`, `sudo -S`, `PATH+=:/x` and `find -exec` each put an install past it.

## What it does not do

- **The second test only ever allows.** It never refuses a line the old pattern allowed.
- **It is not asked on a line the lexer does not read reliably:** a heredoc, `$(…)` or
  backticks, `$'…'`, a bracket outside quotes, a `${` that holds a `{`, a command word that
  is a variable or a glob, a shell or interpreter reading a pipe. There the old verdict
  stands, so a read on such a line is still refused. Each of these was found by running
  generated lines through real `bash` and `zsh`: the shell ran a verb the lexer had read as
  text.
- **Two shapes now get past self-protection** that the old pattern caught only by matching
  anywhere: a verb behind a wrapper the table does not list (`flock`, `chrt`, `parallel`,
  a function's body), and a verb inside a string another command runs (`env -S`, `watch`,
  `trap`, `ssh`). The same shapes get past the install guard.

The guard stays advisory, as `docs/SECURITY.md` says of every Bash pattern guard. What holds
is that a hook change must survive a reviewed pull request and CI.

## Evidence

The battery gains a case for each false positive, each wrapper, each option that takes a
value and each line the second test must not be asked about. A sweep of 139 deliberate
breaks of the new code left none that no case catches. About 90,000 generated lines run
through real shells showed no line where the old pattern refused, the new one allows, and a
shell runs the mutation.
