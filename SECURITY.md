# Security policy

This is a personal fork. It publishes no builds, and nobody promises a response time or a fix.

## Reporting a vulnerability

Do not put the details in a public issue, pull request or discussion. Contact the owner of this repository through
their GitHub profile and agree on a private way to share:

- the commit you built, your platform, and whether remote development (`openidea-server`) or plugins are involved;
- steps to reproduce the problem, or a proof of concept;
- what an attacker gains.

Problems in what this fork changed are fixed here. That includes any network connection the user did not ask for, which
counts as a security problem in this fork. Problems that also exist in the original project have to be fixed there.

## Supported versions

Only the latest commit on `main`. The original project is not trusted: each new version of it is inspected before it is
merged, but an inspection can miss things.

## Known limits

- Programs the IDE starts, such as language servers, build tools and AI agents, make their own network connections.
- Previewing an HTML file runs its scripts. They can read the other files of that project and send them out, even in
  Restricted Mode. Do not preview pages of a project you do not trust.
- A paired phone or computer gets full access: files, terminal and network.
- `openidea-server --web` trusts the project it opens.
