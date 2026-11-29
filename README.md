# Nudge

**Type here. Navigate there.**

A standalone Pi skill for navigating an **existing Neovim instance** while
reviewing code in Pi. No extension, custom tool, tmux integration, or terminal
focus switching. Pi resolves symbols; the bundled `nudge` helper only navigates
and optionally locates Git text hunks.

## Prerequisites

- Pi with skill/package support.
- Python 3.9+ and [`msgpack`](https://pypi.org/project/msgpack/) 1.x.
- Neovim 0.9+ listening on a **local Unix socket**, in Normal mode with a normal
  editing window selected. Tested with Neovim 0.11.5; older supported versions
  have not been integration-tested.
- Git for `hunks` and `next`; not needed for `open`.

No Node runtime dependencies or build step. The package manifest exposes only
`skills/` according to Pi's installed skill and package conventions. Python's
runtime requirement is bundled at `skills/nudge/scripts/requirements.txt`.
Pi does not install Python dependencies for you.

## Install from GitHub

Once published, replace `YOUR-USER` with the repository's GitHub owner:

```sh
git clone https://github.com/YOUR-USER/pi-nudge.git
cd pi-nudge
python3 -m venv .venv
.venv/bin/python -m pip install -r skills/nudge/scripts/requirements.txt
pi install "$PWD"
```

This clone-based install keeps the Python environment beside the skill. You can
also use `pi install git:github.com/YOUR-USER/pi-nudge@v0.1.0`, but that does
**not** install Python dependencies. For that form, create a separate Python
environment with `msgpack` and tell Pi its absolute interpreter path. Do not
install both forms at once.

## Install locally

From this checkout (these commands intentionally change Pi settings **only when
YOU run them**):

```sh
cd /path/to/pi-nudge
python3 -m venv .venv
.venv/bin/python -m pip install -r skills/nudge/scripts/requirements.txt
pi install "$PWD"
```

A local package is loaded in place, not copied. Keep this directory and its
virtual environment available. Personal install writes a package declaration
in Pi's user settings. For a project-only install, run
`pi install --local /absolute/path/to/pi-nudge` **from the reviewed project**
and grant project trust when prompted. Nothing is installed automatically by
this project or its helper.

To try without persisting a package declaration:

```sh
cd /path/to/reviewed-repository
pi --skill /absolute/path/to/pi-nudge/skills/nudge
```

Restart Pi or use `/reload` after installing/editing. Pi should advertise `nudge`;
`/skill:nudge Open src/main.ts` explicitly loads it if automatic routing does
not. This is Pi's built-in skill invocation, not a custom slash command.

### Run

In the editor pane:

```sh
nvim --listen /tmp/nvim-review.sock
```

In the Pi pane:

```sh
cd /path/to/reviewed-repository
export NVIM_REVIEW_SOCKET=/tmp/nvim-review.sock  # optional; this is the default
pi
```

Ask:

| Prompt | Behavior |
| --- | --- |
| Open src/main.ts. | Open the project-relative file at line 1. |
| Show me handleRequest. | Pi searches and reads definitions; asks if ambiguous. |
| Jump to the function you just changed. | Pi verifies its edit context and jumps to the declaration. |
| Show me the next changed hunk in src/main.ts. | Next unstaged hunk after the editor cursor in that file. |
| Show the next staged hunk in src/main.ts. | Next index hunk, only if worktree coordinates are safe. |

The skill resolves its helper relative to **its installed directory**, and
passes the **reviewed project's absolute root** separately. It must not `cd`
into the skill repository and treat that as the reviewed project. If using a
copied skill without this checkout's `.venv`, supply a Python environment with
`msgpack` installed and tell Pi its interpreter path. No PATH installation of
`nudge` is needed; it remains self-contained under the skill directory.

### Uninstall

```sh
pi remove /absolute/path/to/pi-nudge
```

For project scope, run `pi remove --local /absolute/path/to/pi-nudge` from
the same reviewed project. Restart Pi or `/reload`. Removing a local package
removes its declaration, not the checkout. Delete this checkout and its `.venv`
only if no longer wanted. A one-invocation `--skill` needs no uninstall.

## Helper CLI

Use the virtual environment's Python explicitly, or activate it to run the
executable `skills/nudge/scripts/nudge` directly. Below, `nudge` means that
bundled executable in the selected environment.

```text
nudge [--project ROOT] [--socket PATH] open [--line N] [--column N] -- FILE
nudge [--project ROOT] [--socket PATH] hunks [--staged] -- FILE
nudge [--project ROOT] [--socket PATH] next [--staged] -- FILE
nudge --help
nudge open --help
```

Global options precede the subcommand. Relative `FILE` paths resolve against
`--project` (default: **caller's cwd**, never the helper or editor cwd). Absolute
paths are accepted; `open` is not restricted to Git or to files inside the root.
Symlinks are resolved to their real target. `hunks`/`next` require a path within
the project's Git working tree. Use `--` before dash-leading filenames. Shell
callers must quote arguments as data, not interpolate raw user input into code.

Exact example:

```sh
/absolute/path/to/pi-nudge/.venv/bin/python \
  /absolute/path/to/pi-nudge/skills/nudge/scripts/nudge \
  --project /path/to/reviewed-repository \
  open --line 42 --column 3 -- 'src/main.ts'
```

- Socket: `--socket` overrides `NVIM_REVIEW_SOCKET`, otherwise
  `/tmp/nvim-review.sock`. Unix sockets only, not TCP or Windows named pipes.
- `open`: defaults to line 1, column 1. Positions are **1-based UTF-8 byte
  offsets**, not visual cells or Unicode character counts. A column inside a
  multibyte character, after the last character, or outside the buffer fails;
  column 1 is valid for an empty line. Existing buffers are not reloaded.
- Success prints JSON, e.g. `{"path":"/repo/src/main.ts","line":42,"column":3}`.
  The returned position is the actual editor cursor. `hunks` instead returns
  `path`, `coordinates` (`worktree`/`index`), and a `hunks` array containing
  `old_start`, `old_count`, `new_start`, `new_count`, and destination `line`.
- Failures print a diagnostic on stderr; no silent editor fallback.

| Exit | Meaning |
| --- | --- |
| 0 | Success (an empty `hunks` list is also success) |
| 2 | Invalid/missing CLI arguments |
| 3 | Missing Python dependency or Git executable |
| 4 | Missing/invalid project or file, deleted navigation target, filesystem failure |
| 5 | Socket unavailable, disconnected, or RPC timed out |
| 6 | Editor refused navigation, invalid location/mode/window, or no next hunk |
| 7 | Git failure, untracked file, or unsafe staged coordinates |

A socket request times out after five seconds of inactivity. A timeout or
transport error can happen **after** navigation executed: inspect the editor
before retrying. The helper never launches Neovim.

## Git semantics

Hunks are **per file**, ordered by Git's new-side line numbers, with zero context.
`next` uses the target Neovim window's current cursor, not stored helper state:

- In the requested file: choose the first destination **strictly after** the
  cursor line. Another file: choose the first hunk. **No wrapping.**
- To revisit the first hunk, use `hunks`, then `open --line N`.
- Default compares **index → worktree** (unstaged); `--staged` compares
  **HEAD → index**. Unborn repositories can list staged additions.
- `next --staged` refuses when that file also has unstaged changes, since the
  displayed worktree is not an index snapshot. It never creates a scratch/index
  buffer. `hunks --staged` can still list index coordinates.
- `next` also refuses unsaved changes in the target buffer. `open` deliberately
  permits them without reloading; Pi must not infer current diff coordinates
  from an unsaved buffer. Git operates on disk/index, not editor contents.
- Pure deleted-line hunks land on the preceding surviving line (`new_start`),
  or line 1 for a deletion at the beginning. An empty surviving file has line 1.
  Entirely deleted files have no destination: review the diff, not a new buffer.
- Untracked files have no index diff; explicitly use `open` at line 1. Binary
  and mode-only changes have no text destinations. Renames use the requested
  current path, not historical-name navigation. Staged whole-file deletions
  absent from the index are reported as absent/untracked, not opened.
- Repository-wide ordering, semantic symbol search, and historical revision
  buffers are intentionally not implemented. Pi resolves the intended file and
  asks when ambiguous. Git external diff drivers and textconv are disabled;
  pathspecs are literal, including special-character names.

## Architecture and safety

`SKILL.md` supplies routing, clarification, search, and invocation instructions.
The Python helper uses a small synchronous MessagePack-RPC client over a Unix
socket and calls `nvim_exec_lua` with **constant source plus a separate data
array**. Paths never become executable Lua/Vim code. Git uses subprocess argv,
never a shell. No semantic search library or extra Pi extension is required.

Navigation uses the **current normal editing window**, preserving its window
identity; it does change that window's displayed buffer and cursor. It creates
no split or tab and does not move terminal focus. Non-Normal modes (Insert,
Visual, terminal, command-line, etc.) and special windows are refused rather
than exited. Fixed `normal! zvzz` opens destination folds and centers vertically;
this is an internal RPC action, not terminal keystroke injection. Near buffer
edges there may not be enough lines to center exactly.

No buffer text is edited, written, force-reloaded, or discarded, and Neovim is
never quit. The displaced buffer's `bufhidden` is temporarily set to `hide`
while switching, then restored, so unsaved changes survive even with `hidden`
off or `bufhidden=wipe/delete/unload`. Global `eventignore` and `modeline` are
restored after navigation or failure. Autocommands and modelines are suppressed
during buffer creation/load/switch, so navigation does not execute path-supplied
modelines or plugin hooks. **Tradeoff:** normal filetype/plugin BufEnter behavior
will not run for a newly loaded buffer; this prioritizes navigation-only safety.
Existing configuration timers/background plugins remain outside the helper's
control; use a trusted editor/socket. Opening a file reads it into memory and
may have ordinary editor bookkeeping such as swap-file behavior.

Invalid targets may leave an unused loaded buffer; a later RPC failure may
leave the destination displayed. The helper is not a transactional editor
rollback mechanism. Concurrent manual navigation or file/index edits can race
with hunk selection. No cursor history, persistent hunk index, focus APIs,
editor startup, or personal configuration changes are performed.

## Development and tests

```sh
cd /path/to/pi-nudge
python3 -m venv .venv
.venv/bin/python -m pip install -r skills/nudge/scripts/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

Tests cover validation, project-relative/absolute paths, spaces, quotes, Unicode,
newlines and command-like filenames, dependency/socket failures, literal Git
pathspecs, staged/unstaged/deletion/untracked behavior, real cursor navigation,
centering, mode refusal, modified buffers, hook suppression, and hunk progression.
They create temporary repositories with **per-command fixture author settings**;
no Git configuration is changed. Integration tests spawn a unique headless
Neovim using `-u NONE -i NONE -n`, connect only to that temporary socket, and
terminate only that child. They never use `NVIM_REVIEW_SOCKET`. Integration tests
skip explicitly if Neovim or msgpack is unavailable; Git tests skip without Git.

The automated suite does not require Pi model credentials. Natural-language
routing/ambiguity handling and visible terminal-focus behavior are specified by
the skill but require a manual two-pane Pi session to validate end to end.
No automatic install or personal configuration is part of testing.

## Contributing and releases

See [CONTRIBUTING.md](CONTRIBUTING.md) for development checks and
[RELEASING.md](RELEASING.md) for the publishing checklist.
See [SECURITY.md](SECURITY.md) for security reporting guidance.

## License

MIT; see [LICENSE](LICENSE). No copyright-holder identity is asserted.
