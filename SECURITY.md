# Security

Nudge connects to a trusted, existing local Neovim Unix socket. Anyone able to
access that socket can generally execute editor RPC, independently of this
helper. Keep the socket private to your account; do not expose it over a network.
Only use trusted editor configurations and review third-party Pi skills before
installing them. See README.md for navigation guarantees and limitations.

Only the latest release is maintained. Security fixes are released as needed;
there is no guaranteed response time.

Once hosted on GitHub, report suspected vulnerabilities through the repository's
Security → Advisories → Report a vulnerability feature, if enabled. If private
reporting is unavailable, open an issue asking for a private contact channel
without publishing exploit details, credentials, or private file contents.
