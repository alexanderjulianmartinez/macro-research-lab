# Security policy

Macro Research Lab is local software:
- It has no accounts, no hosted service and no telemetry.
- The optional dashboard binds to localhost through Streamlit's defaults. Do not expose it to a network you don't
  trust.

## Reporting a vulnerability

Please use GitHub's **private vulnerability reporting** ("Report a vulnerability" under the repository's Security
tab) rather than a public issue. Include:
- the affected version or commit
- steps to reproduce
- the impact you see

I will acknowledge reports when I can. Since this is a spare-time project, I can't promise a response time.

## Scope notes

- **Credentials.** The only credential the software uses is an optional `BLS_API_KEY`, read from the environment
  or `.env`, which git ignores. Never commit `.env`.
- **Downloaded data.** Downloaded files are parsed as data; nothing downloaded is executed. Parsers refuse
  unexpected formats.
- **Dependencies.** Dependencies are pinned in `uv.lock`. Run `uvx pip-audit` against an export of the lock file
  to check for known vulnerabilities.
