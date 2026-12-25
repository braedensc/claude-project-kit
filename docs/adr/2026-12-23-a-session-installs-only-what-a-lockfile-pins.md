# A session installs only what a lockfile already pins

**Date:** 2026-12-23 · **Status:** Accepted on merge · **Context:** a supply-chain audit of a development machine

## Decision

The PreToolUse hook blocks a Bash command that installs or fetches a package in a form no
lockfile pins. The block tells the session to print the command for the owner, with one line
on why the package is needed.

| | Examples |
| --- | --- |
| Allowed | `npm ci`, `pnpm install --frozen-lockfile`, `yarn install --immutable`, `bun install --frozen-lockfile`, `uv sync --locked`, `poetry install`, `pip install --require-hashes -r <file>`; every read and every removal; `npx <tool>` for a tool the project already has |
| Blocked: adds, updates or re-resolves | `npm install [pkg]`, bare `npm install`, `npm update`, `npm audit fix`, `pnpm add`, `yarn add`, bare `yarn`, `pip install`, `uv add`, `poetry add`, `conda install`, `brew install`, `gem install`, `cargo install`, `go get` |
| Blocked: fetches and runs | `npx`, `npm exec` or `bunx` of a tool the project does not have, `pnpm dlx`, `uvx`, `pipx run`, `npm init <initializer>` |

The whole table is `_PKG_TOOLS` in `.claude/hooks/pre-tool-use.py`. A project whose sessions
may add packages sets `INSTALL_GUARD_ON = False` there, by a human's hand.

## Why

- **An install is code execution.** A package's install scripts run at once, and the package
  itself runs the first time anything imports it, as the owner's account, with the owner's
  files and credentials in reach.
- **Nothing asked.** Projects made from this kit run sessions in `bypassPermissions`, and the
  hook had no rule about installs. `npx` makes it sharper: in a shell with no terminal it
  installs a missing package without its usual prompt.
- **A model can name a package that does not exist.** Names like that get registered by
  people who wait for them.
- **Review comes too late.** A new dependency is reviewed in the pull request, but the install
  on the developer's machine happens before anyone reads it.

So choosing which code arrives is the owner's step, for the same reason a merge is. The
lockfile is the record of that choice, and the rule keeps its writers to two: the owner, and
a dependency bot whose pull request the owner merges.

## Why bare `npm install` is blocked too

With a lockfile in step, bare `npm install` installs the same tree `npm ci` does. With
`package.json` edited first, it resolves the new entry and rewrites the lockfile, which is the
gated step in two moves. `npm ci` fails instead. The same holds for `pnpm install`, `yarn`,
`bun install`, `uv sync` and `pip install -r` without their frozen flags.

## How `npx` is judged

`npx <tool>` is allowed when npm would find the tool without asking the registry. npm looks
for a command link (`node_modules/.bin/<tool>`) in every folder from the command's directory
up. It looks for a package, and for the project's own name and commands, only in its local
prefix: the first folder, going up, that holds a `package.json` or a `node_modules` (measured
with npm 10.9.8, 24 Dec 2026). So in a worktree nested in the main checkout, a package that
only the main checkout has installed is blocked. The directory is the folder the call
says its shell starts in (the desktop app's terminal has a `cwd` of its own), else the
payload's `cwd`, moved by each literal `cd` on the line. A directory the hook cannot read (a variable, a
substitution, no `cwd` at all) fails closed, and the block names `npx --no <tool>`, which
never downloads. A name with a version (`tool@4`) always asks the registry, so it is blocked.
So is `owner/repo`, which npm reads as a GitHub repository, whatever folder of that name is
installed.

## How `--help` is judged

`--help` or `-h` allows a command only among the tool's own options, before the first word
that is not an option: `npm install --help` prints help and runs nothing. After that word the
flag belongs to what the command runs. `npx cowsay --help` and `uvx ruff --help` still fetch a
package and run it, so they are judged like any other command. Asking a tool for its help is
the first thing a session does with a tool it does not know, so a help flag that switched the
guard off would have opened the ordinary path.

## Limits

The guard reads command text through the shell lexer, so it is advisory, like every Bash
guard here, and the bypass battery does not measure it. These get past it:

- a tool named by a variable (`$PM install x`); a variable in its path alone does not hide it
  (`$DIR/npm install x` is blocked);
- an install inside a script, a Makefile or a `package.json` script;
- a value flag the table does not know, placed before the subcommand;
- a tool or a subcommand the table does not list (`pip download`, `go run pkg@version`,
  `deno run <url>`, a system package manager such as `apt-get`);
- a lockfile entry written by hand and then installed with `npm ci`.

It makes the ordinary path visible and the owner's. What holds is review of the lockfile diff,
CI's own clean install, `ignore-scripts`, and a sandbox whose network allowlist no registry
is on. Version managers (`nvm`, `pyenv`, `mise`, `rustup`, `corepack prepare`) are not
covered.

## Consequences

- A session that needs a package stops and prints the command. An unattended session asks
  in its ticket.
- A dependency update arrives as the bot's pull request. A session that must build on one
  cherry-picks the bot's commit, so the lockfile is still the bot's, then runs `npm ci`.
- The kit's own instructions to a session say `npm ci` where they said `npm install`
  (`CLAUDE.md`, `BOOTSTRAP-PROMPT.md`). Scaffolding a new project (`npm create`, the first
  `npm install` of a stack) is the owner's to run, or the project switches the guard off
  until its first lockfile is committed.
- The battery gained 139 block and allow cases and 6 reason cases. Each block case fails
  against the hook without the guard.
