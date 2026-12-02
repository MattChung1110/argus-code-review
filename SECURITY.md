# Security Policy

Argus reads other people's source code and can send it to AI services, so security reports are taken seriously.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

E-mail **mattchung1110@gmail.com** with the subject line `[Argus security]`. Include:

- what the problem is and what an attacker could do with it;
- steps to reproduce: a minimal project or file that triggers it is ideal;
- the Argus version (Settings → About and maintenance) and your operating system (Windows, macOS or Linux) and version.

You can also use GitHub's private vulnerability reporting ("Report a vulnerability" on the Security tab), if it is enabled for the repository.

What to expect:
- We aim to acknowledge reports within 7 days, and to agree a fix and disclosure date with you after that.
- Argus is maintained by one person in their spare time, so we cannot promise faster timelines.
- We are happy to credit you in the release notes, unless you prefer not to be named.

## Supported versions

Only the latest release, and the `main` branch, receive security fixes.

## What counts as a vulnerability

These promises matter most, so breaking any of them is in scope:

- **Read-only.** Argus writes into, deletes from or changes a scanned project.
- **Code execution.**
  - Argus runs code from a scanned project outside the temporary copy.
  - Argus runs that code without the trust confirmation.
  - Merely opening or scanning a crafted project makes Argus run code.
- **Code sent to AI.** Code or secrets are sent to an AI service when the user did not choose an AI mode, or are sent to a different service than the one configured.
- **Secret handling.**
  - Masking fails to hide a secret before it is sent to an AI service.
  - An API key is stored or logged in plain text.
  - A key can be read by another user account on the same computer.
- **Reports and exports.** HTML reports or exports allow script injection from the content of a scanned project.
- **Supply chain.** A problem with the build or release process, or with a pinned dependency, that affects the packaged program (Setup.exe, the portable zip, the AppImage, .deb, .tar.gz or .dmg).

Out of scope:
- false positives or missed findings: please open a normal issue;
- problems in third-party tools that Argus calls (Ruff, Bandit, Semgrep…): report those to their projects;
- attacks that need administrator rights, or physical access to an unlocked computer.

## Fake secrets in this repository

The tests and sample projects contain **deliberately fake** keys and passwords, for example in `tests/fixtures/`. They are there so the secret checks have something to find. None of them is a real credential, so reporting them is not needed.
