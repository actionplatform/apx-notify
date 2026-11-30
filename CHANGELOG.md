# Changelog

## v0.1.0 — 2026-11-30

### Features
- render the platform's approval events (#3)
- **plugin:** NotifyPlugin routes events by channel, kind and project and delivers each
- **channels:** Slack, Discord, Teams and a signed webhook over a guarded HTTPS transport
- **message:** each event kind as a title, lines and links

### Bug Fixes
- **transport:** connect to the address the guard checked, without proxies

### Docs
- README snippet as ruff formats it
- README — events, options, deliveries, the signed webhook, network rules

### CI
- code quality through ci-github, conventional commits, git-flow and PyPI publishing

### Chores
- apx-notify package metadata and agent rules
- initial commit
