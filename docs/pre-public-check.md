# Pre-release check (before the first public release)

Two rounds of checks were run before Argus 0.2.0 was made public. This page lists what was checked, what was found and fixed, what is still known to be missing, and what is left to do once the repository is public.

## What was checked

| Area | How |
| --- | --- |
| Personal information | Every file and every commit was searched for local paths, user and machine names, private project names, wrong e-mail addresses and key-like strings; all 321 images were checked for EXIF/XMP metadata, and screenshots were looked at one by one. |
| Secrets | Pattern search across the whole history (Anthropic, OpenAI, GitHub, AWS, Google, Slack, private keys) plus Argus's own secret scan. Every hit is a documented fake (for example AWS's `AKIAIOSFODNN7EXAMPLE`) or built at run time in tests. |
| Dependencies | `pip-audit` on every pinned package: no known vulnerabilities. Dependabot alerts: none open. |
| Workflows | Least privilege (`contents: read`; only the release publish step can write), no `pull_request_target`, no secrets besides the built-in token, inputs passed through environment variables. |
| Licences | MIT licence; third-party notices list every pinned package with the installed version, the bundled Python runtime, the PyInstaller bootloader and the Phosphor icon font. Qt for Python (LGPL-3.0) is dynamically linked and replaceable in every package. |
| Documentation | Every relative link in the README files, CONTRIBUTING, SECURITY, CHANGELOG and release notes resolves; download names match what the build produces; versions agree (0.2.0 in `pyproject.toml`, the program, the CHANGELOG and the release notes). |
| Install from source | A fresh clone into an empty folder, `scripts\setup.ps1`, then the whole test suite: all tests pass. |
| Packages | Windows: the installer installs into the user folder, creates Start menu and desktop shortcuts, the installed program passes the smoke test (scan a sample, open all 19 pages), and the uninstaller removes the program and both shortcuts. Linux and macOS: built, smoke-tested and screenshotted on GitHub's machines. |
| Tests | Full suite on Windows (local and GitHub Actions) and Linux (GitHub Actions); interface tests on macOS (Apple silicon and Intel). |

## Found and fixed

- A privacy test listed the author's private project names (split into pieces); it now compares hashes instead.
- Documentation still said "Windows only" in several places, and gave Windows-only paths for data and keys; it now covers Windows, macOS and Linux.
- The two READMEs disagreed on which languages get cross-file data flow.
- The CHANGELOG described the first public release under "Unreleased", and listed the 0.1.0 entry twice.
- Third-party notices showed an older version of one package and did not list the Python runtime or the PyInstaller bootloader that the packages include.
- The release workflow gave every job write access; now only the publish step has it.
- The CI templates in `docs/ci/` pointed at a placeholder address; they now install from this repository.
- In the English interface, the scan progress (scan type, scope, step names, "running … checks …"), the grade cap ("… critical issues still open, so the grade is at most D") and the cost estimates were shown in Chinese. They are translated now, and the English screenshots were retaken.
- Internal development notes were removed from the user guide and design notes; outdated screenshots that no page uses were left out of the repository.
- Dependabot now also checks for new package and GitHub Actions versions every week.

## Known limitations

- Some text the backend writes is still in Traditional Chinese: finding details for less common rules, parts of the scan log, the fix pack for coding agents, and the user guide.
- The packages are not code-signed. Windows SmartScreen warns on first launch, and the macOS app is not notarized (see the README for the steps).
- The Windows ARM64 and Linux ARM64 packages are built by the release workflow only once the repository is public, because GitHub's ARM machines are for public repositories. They have not been run before the first release.
- The macOS and Linux packages pass the tests and the smoke test on GitHub's machines but have had little use on real computers.

## After the repository is public

- Turn on private vulnerability reporting and secret scanning (both need a public repository on the free plan).
- Run the release workflow again so the Windows ARM64 and Linux ARM64 packages are built and attached.
- Pin the welcome post in Discussions.
- Consider branch protection for `main`.
