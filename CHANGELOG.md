# Changelog

All notable changes to Argus are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

The in-app version history (Settings → Release notes) lists every build in more detail.

## [Unreleased]

- PySide6 6.12 is not used yet: it pulls in Qt WebEngine (a much larger download) and needs macOS 14. mando 0.8 conflicts with radon.

## [0.3.0] - 2026-12-03

Upgrading from 0.2.x keeps your scan history and settings. Some results change on the next scan because of the new defaults below.

### Fixed
- Installed version (0.2.1 and earlier): the runtime test page ("Trial") works again. The package was missing the test harness and the translated backend texts.
- Fewer false alarms: SSRF is only reported for web-framework requests (a local variable called `request` no longer counts); command-line arguments are a low-risk source; constant `Popen` arguments are not command injection; SHA-1/MD5 used as fingerprints are no longer critical.
- Secret detection ignores display-name tables such as `{"secrets": "Secrets"}` and placeholder connection strings such as `user:password@host`.
- History comparison uses the statuses recorded at scan time, so its new/fixed counts match the overview, and a slightly changed issue is never both new and fixed.

### Changed (you will notice these)
- Scans skip draft folders, AI-agent work folders, nested worktrees and vendored packages by default (`include` in `.argus.toml` brings them back). Scanning this repository: 4,382 → 628 files.
- The same issue reported on the same line by Bandit and by Argus's own rules is shown once, with both rule IDs.
- HTML, CSV, fix-pack and batch exports run in the background (the window no longer freezes); large HTML reports are about 40% smaller.
- Command-line JSON, SARIF and terminal output follow `--lang`.
- 3D views are released when you leave them and stop redrawing when idle; repeated objects are drawn with instancing.
- English, Japanese, German, French, Spanish and Portuguese: remaining Chinese text, issue titles, singular/plural forms and clipped controls fixed; tabs that do not fit move into a "More" menu; knowledge-base descriptions are in English.
- The runtime test page finds functions in a separate process, so large projects no longer make other pages stutter.
- Quick scans are much faster (about 310 → 115 seconds on a 483-file project): the low-memory guard no longer runs garbage collection at every checkpoint.
- The whole fix loop works in English: fix packs, report templates, report import, the timeline, the progress chart, CSV and the fix-result report. Chinese and English reports can both be imported.
- Importing a report runs in the background with progress at the bottom right.
- Argus no longer asks to trust a project on its own; without an AI key the scan setup preselects the quick scan and shows an estimated duration.
- English text and layout fixes on the trust, overview, history, release-notes, 2D map and runtime test pages; singular/plural handled the same way everywhere.
- macOS and Linux: scans have a memory limit on Linux, scan processes end when Argus closes, macOS shows ⌘ shortcuts, and a fallback font is used when no Chinese font is installed.
- The packaged smoke test also covers the 3D views, four interface languages, XLSX/PDF/JSON/SARIF exports, history comparison, the knowledge base, the runtime test page and the offline update check.

## [0.2.1] - 2026-12-02

### Fixed
- Installed version: the loading screen shows its crystal animation again, and Chinese loading text is no longer garbled (the packaged loading screen looked for its images in the wrong folder and read its text in the system encoding instead of UTF-8).
- Installed version on Windows: scans and buttons no longer flash command-prompt windows. When Argus has no console of its own, every tool it starts runs without a window.

### Added
- The packaged smoke test also checks the loading screen's images and text, and that no console windows are opened, so these problems are caught before a release.
- `tools/make_video.py` records the 2D and 3D tour video; the README shows a preview.

### Changed
- anthropic 2.16.0, ruff 0.17.6, packaging 26.4; GitHub Actions checkout v7, setup-python v7, upload-artifact v7, download-artifact v8. Third-party notices regenerated.

## [0.2.0] - 2026-12-02

First public release.

### Added
- Update notifications: about once a day Argus checks GitHub Releases (read-only, can be turned off) and offers the download for your system and processor; Settings → About and maintenance has "Check for updates now". The version lives only in `src/codereview/__init__.py`, the release workflow checks that the tag matches it, and `docs/RELEASING.md` describes how to release.
- macOS and Linux, and ARM processors:
  - downloads for Windows x64 and ARM64, macOS Apple silicon and Intel (`.dmg`), and Linux x64 and ARM64 (`.AppImage`, `.deb`, `.tar.gz`); file names say the system and processor, and the README has a "which file do I need" table;
  - on macOS and Linux the interface uses the system's fonts and a bundled icon font (Phosphor Icons, MIT), data lives in `~/Library/Application Support` or `~/.local/share`, and AI keys go to the Keychain or the system keyring;
  - `scripts/setup.sh` sets up a development environment on macOS and Linux;
  - CI runs the tests and builds the package on Linux too; a manual `macOS check` workflow tests and packages on Macs. ARM builds run once the repository is public (GitHub's ARM machines are for public repositories).
- Windows downloads: `packaging/build.py` now also wraps the portable zip in a one-file installer (`Argus-…-Setup.exe`, no admin rights), and the `Release` workflow builds both on GitHub and attaches them to the release when a `v*` tag is pushed.
- Open-source release preparation:
  - English README, with the Traditional Chinese one in `README.zh-TW.md`;
  - `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` and `SECURITY.md`;
  - issue and pull request templates;
  - `THIRD_PARTY_NOTICES.md`;
  - a GitHub Actions workflow on Windows that runs the tests, runs Argus on its own source and builds the package.
- One-step setup with `scripts\setup.ps1`. Pinned dependencies are in `requirements.txt` and `requirements-dev.txt`, generated by `tools/pin_requirements.py`.
- `tools/write_legal.py` regenerates the license, privacy and third-party notice files.
- Feedback on GitHub from inside the app (Settings → About and maintenance → Feedback): report a problem (pre-filled bug form), suggest an idea or ask a question (Discussions), or e-mail.
- Nine interface languages, following the system display language by default with English as the fallback.
- An animated tutorial page.
- Many AI providers (Claude, OpenAI, Gemini, Azure OpenAI, Mistral, DeepSeek, Groq, xAI, OpenRouter, Together, Qwen, Kimi, GLM, Ollama, LM Studio) and custom OpenAI-compatible services.
- In-app feedback by e-mail.
- Five scan modes: Quick, Runtime, Standard, Deep and Full.
- A fix loop: export a fix pack for a coding agent, import its report and verify the fix with a rescan.
- Health grades, a quality gate and trust tiers that say why each finding was flagged.
- Cross-file data-flow analysis for Python, JavaScript/TypeScript, Java, Kotlin, C#, Go and PHP, and in-file data flow for several more languages.
- Windows packaging with PyInstaller: a portable zip and an install script.

### Changed
- The Tutorial page is rebuilt around a bundled sample project (`demo_shop`, opened with one click): twelve steps with real Argus screenshots (Traditional Chinese, Simplified Chinese, English) that cover the whole workflow, including how the fix pack (worksheet and report template for an AI coding agent), importing the report and the confirming rescan work. `tools/make_tutorial_shots.py` regenerates the screenshots.
- Settings → AI review lists OpenAI, Google Gemini and DeepSeek as their own cards next to Claude and Ollama, with URL and model already filled in: paste a key, or set the environment variable, and they are ready. Other services are under "More AI services". The OpenAI default model is now `gpt-5`.
- Licensed under the MIT License.
- The English interface now translates more of what the backend sends:
  - the data-flow map columns, sources and outputs;
  - list separators;
  - the language depth labels;
  - the "what changed" conclusions;
  - the "why it was flagged" explanations;
  - the titles of several more rules.
- New scoring formula.

## [0.1.0] - 2026-11-22

### Added
- First version:
  - read-only scanning core with built-in rules, secret scanning, Python taint analysis, database schema extraction and an architecture graph;
  - optional AI review;
  - desktop interface built with PySide6 and Qt Quick, including a 3D network view;
  - Runtime testing with mock data on a copy of the project.
