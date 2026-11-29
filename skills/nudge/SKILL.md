---
name: nudge
description: Navigate an existing Neovim review instance from Pi without moving terminal focus. Use for requests to open files, show symbols or functions, jump to recently changed code, or show the next Git diff hunk.
license: MIT
compatibility: Python 3.9+ with msgpack; Neovim 0.9+ listening on a Unix socket; Git for diff hunks.
---

# Nudge

**Type here. Navigate there.** This is a navigation skill, not an editing tool.

## Setup

The user starts Neovim in another pane:

```sh
nvim --listen /tmp/nvim-review.sock
```

Pi runs in the repository being reviewed. `NVIM_REVIEW_SOCKET` in Pi's environment
selects another socket; the default is `/tmp/nvim-review.sock`. Never launch an
editor for the user. Missing dependencies or an unavailable socket are errors,
not reasons to start another editor or install anything automatically.

The helper is **`scripts/nudge` relative to this installed SKILL.md directory**.
Resolve its absolute path from the skill location Pi provided, not from cwd.
Use Python 3.9+ with `msgpack` installed (see README setup). Prefer an explicitly
configured interpreter or the package's `.venv/bin/python` if present. Do not
assume a virtual environment exists in a copied/published skill.

## Workflow

1. Determine the **active project being reviewed** from the user's request and
   Pi's working context. Do not use this skill's repository or Neovim's cwd.
   Always pass its absolute path as `--project`. Ask if the project is unclear.
2. Use available search/read tools to resolve a file, symbol, or recently edited
   function to an actual file and line. Search declarations and read surrounding
   context; do not guess from a symbol's name. If multiple plausible matches
   exist, ask the user to choose before navigating. For "the function you just
   changed", use the actual edit context and verify the current source location.
3. Invoke the helper with arguments passed as data. From bash, quote each
   argument correctly (e.g. Python `shlex.quote`); never concatenate raw user
   text into a shell command. Use `--` before a filename that could start with
   `-`. Do not put paths or symbol names in Vim/Lua code or `eval`.
4. Report the actual JSON destination briefly, or explain the nonzero failure.
   Never silently substitute a different file, editor, location, or Git mode.

Example invocations (replace the two absolute roots and interpreter as needed):

```sh
/absolute/pi-nudge/.venv/bin/python /absolute/pi-nudge/skills/nudge/scripts/nudge --project /absolute/review-repo open --line 42 --column 3 -- 'src/main.ts'
/absolute/pi-nudge/.venv/bin/python /absolute/pi-nudge/skills/nudge/scripts/nudge --project /absolute/review-repo next -- 'src/main.ts'
/absolute/pi-nudge/.venv/bin/python /absolute/pi-nudge/skills/nudge/scripts/nudge --project /absolute/review-repo hunks --staged -- 'src/main.ts'
```

The helper is named `nudge`; `open`, `hunks`, and `next` are its subcommands.
Run `scripts/nudge --help` (or via the selected Python) for all options.
Lines and columns are 1-based; columns are **UTF-8 byte positions**, not screen
cells or Unicode character indices. Omit column unless a precise byte offset is
known. Column 1 is valid on empty lines. Out-of-range locations are errors.

## Git review

- Hunk navigation is **file-scoped**. Resolve the intended file from context;
  ask if unclear. For a repository-wide "next", ask which file rather than
  inventing an ordering. `hunks FILE` lists JSON; `next FILE` navigates.
- Default: **unstaged**, index → working tree. `--staged`: HEAD → index.
  Never switch modes implicitly. `next --staged` refuses if the same file has
  unstaged changes, since index line numbers may not match the worktree.
- "Next" means the first hunk's destination line **strictly greater** than the
  current Neovim cursor line when already in that file. From another file it
  means the first hunk. No wrapping, persistent counters, or conversation-based
  offset. To revisit the first hunk, list `hunks` and `open` its line explicitly.
- Pure deletions land on the surviving preceding line (`new_start`), or line 1
  for a deletion at the start. Entirely deleted files cannot be opened: explain
  that the deletion must be reviewed in the diff instead. No scratch snapshot.
- Untracked files have no index diff: explain this and offer `open` at line 1.
  Binary and mode-only changes have no navigable text hunks. Renames use the
  requested current path; this is not a rename-history browser.
- Git sees disk/index state, not unsaved editor text. `next` refuses a modified
  target buffer because coordinates can be stale. Ask the user to reconcile it
  rather than writing/reloading the buffer or claiming a semantic hunk match.

## Example prompts

- "Open src/main.ts." → resolve against the active project, open line 1.
- "Show me handleRequest." → search, read matches, clarify ambiguity, then open
  the selected definition's line.
- "Jump to the function you just changed." → verify the edit context and open
  that function's current declaration line.
- "Show me the next changed hunk." → identify the file, default to unstaged,
  invoke `next`; report no next hunk rather than wrapping.
- "Show the next staged hunk in src/main.ts." → `next --staged`; explain refusal
  if unstaged edits make index coordinates unsafe.

## Safety boundaries

Only navigate. Never change text, write files, force reload, discard changes,
quit Neovim, inject terminal keys, or change terminal focus. RPC reuses the
current normal editing window; no splits or tabs are created. Neovim must
already be in **Normal mode**: other modes and special windows are refused, not
changed. The destination's folds are opened and it is centered with fixed `normal! zvzz`.
Modified buffers are safely hidden even when `hidden` is off or `bufhidden`
would normally unload/delete/wipe them. Existing target buffers are not reloaded.
The helper suppresses autocommands and modelines during navigation to avoid
incidental edits or code execution; normal plugin buffer-enter behavior will not
run. It never runs user text as Vim/Lua/shell code. A failed attempt may leave a
loaded buffer in the buffer list. Do not retry a timed-out RPC blindly: it may
already have navigated. See README for limitations and exit codes.
