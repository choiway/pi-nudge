# Contributing

Nudge is a Pi skill with a Python helper, not a Neovim plugin or Pi extension.
Keep navigation separate from editing, editor startup, and terminal focus.

## Development

Requires Python 3.9+, Git, and Neovim 0.9+ (Unix sockets; Linux or macOS).

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r skills/nudge/scripts/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
npm pack --dry-run
```

Node/npm is needed only for package checks, not for the helper. There is no
build step. Integration tests use isolated child editors, never your review
socket. Confirm that integration tests run rather than skip before submitting.

Add regression tests for behavioral changes. Preserve data-only RPC arguments,
literal Git paths, unsaved buffers, and refusal of unsafe editor states.
Never run untrusted input as Lua, Vim commands, or shell source. Document changes
to CLI behavior, exit codes, dependencies, or safety guarantees in README.md and
skills/nudge/SKILL.md. Test natural-language routing manually in Pi when changing
the skill instructions.

Open an issue with reproduction steps, OS, Python/Neovim/Pi versions, and sanitized
output. Do not include credentials, private source, or live socket access.
