# Security Policy

## Supported Versions

Security fixes are handled on the default branch until the project starts publishing tagged releases.

## Reporting a Vulnerability

Please do not open a public issue for suspected credential leaks, authentication bypasses, or data exposure bugs.

Report privately to the project maintainer with:

- A concise description of the issue
- A minimal reproduction path
- Affected commit, version, or deployment mode
- Whether credentials, cookies, session files, or article data may be exposed

## Sensitive Data

This project stores runtime state under `data/` by default. That directory may contain:

- `session.json` with WeChat login cookies and token data
- `wechat_mp.db` SQLite data
- Article HTML, Markdown, and TXT outputs
- Notification provider configuration copied into the database

Do not commit `data/`, `config.yaml`, `.env`, logs, SQLite files, or generated article content.

If a secret was committed, remove it from Git history and rotate it. Deleting it in a later commit is not enough.
