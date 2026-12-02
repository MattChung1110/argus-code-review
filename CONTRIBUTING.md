# Contributing to Argus

Thank you for helping. Bug reports, false-positive reports, translations, new checks and documentation fixes are all welcome.

## Before you start

- For anything bigger than a small fix, please open an issue first so we can agree on the approach.
- Security problems should **not** go into a public issue. See [SECURITY.md](SECURITY.md).
- By contributing you agree that your work is released under the [MIT License](LICENSE) and that you follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

Python 3.11+ (3.12 recommended). Windows 10/11:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
.\.venv\Scripts\python.exe main.py          # the desktop app
.\.venv\Scripts\python.exe -m pytest        # the tests (no API key or network needed)
```

macOS and Linux:

```sh
sh scripts/setup.sh
.venv/bin/python main.py
.venv/bin/python -m pytest              # on a Linux machine without a display: xvfb-run -a .venv/bin/python -m pytest
```

## Ground rules of the code base

These are what users rely on. A pull request that breaks one of them will not be merged.

1. **Read-only.** Argus never writes into the project it scans. Anything that runs the project's code (Runtime mode, tests, mock data) works on a copy in a temporary folder. Results, settings and logs go to the user data folder (`%LOCALAPPDATA%\CodeReviewApp` on Windows, `~/Library/Application Support/CodeReviewApp` on macOS, `~/.local/share/CodeReviewApp` on Linux) or `CODEREVIEW_HOME`.
2. **No code leaves the computer unless the user chose an AI mode.** Secrets are masked before anything is sent, and the user can always see where the code goes.
3. **Every check says what happened.** For each check, the user must be able to tell whether it ran, found something, did not apply or could not run, and why. A check never fails silently.
4. **Tests never use real keys or the network.** AI providers are faked in tests. Fake secrets in tests are split or obviously fake (for example `"AKIA" + "A" * 16`), so that secret scanners and GitHub push protection stay quiet.
5. **No personal data in the repository.** That means no paths from your own computer, no names or results of your own private projects, and no real e-mail addresses other than the project contact. `tests/test_open_source.py` checks for this.

## Making a change

- **Style.** Run `python -m ruff check --isolated --select E4,E7,E9,F,B src` before you push; CI runs the same command. Keep functions small: `tests/test_evolve_run059.py` fails on any function with cyclomatic complexity above 20.
- **Tests.** Add or update tests in `tests/`. A new check needs a test that it finds the problem and a test that it stays quiet on safe code. `tests/fixtures/` holds small sample projects with planted problems.
- **Language.** Most comments and docstrings are in Traditional Chinese, because the project started that way. English is welcome in new code. Do not rewrite existing comments just to change their language.
- **User interface.** The interface is Qt Quick (QML) in `ui/`, and can be opened in Qt Design Studio through `ui/CodeReview.qmlproject`. When you add a `Backend` property or slot in `src/codereview/desktop/backend.py`, add the same name to the design-time mock in `ui/mock/CodeReviewBackend/Backend.qml`.
- **Translations.**
  - Interface text is written in Traditional Chinese inside `qsTr()`.
  - English goes in `ui/i18n/en.json`. Japanese, Korean, Spanish, French, German and Portuguese go in `ui/i18n/<code>.json` (interface text) and `ui/i18n/backend_<code>.json` (short labels sent by the backend).
  - After editing, run `python tools/i18n.py`. It regenerates the `.ts` and `.qm` files and reports missing English text; the tests fail if any English is missing.
  - Simplified Chinese is generated automatically.
- **Dependencies.** Add a new dependency to `pyproject.toml`, then run `python tools/pin_requirements.py` to regenerate `requirements.txt` and `requirements-dev.txt`. Prefer the standard library. Every runtime dependency ends up in the packages and in the third-party notices (`python tools/write_legal.py`).

## Releases

Versioning and the release steps are in [docs/RELEASING.md](docs/RELEASING.md).

## Pull requests

- Keep one topic per pull request, and explain what changed and why.
- Make sure `python -m pytest` passes locally. CI runs the same tests on Windows and Linux. It also runs Argus on its own source code and builds the Windows and Linux packages. macOS is tested by a separate workflow that maintainers run by hand.
- If the change is visible in the interface, add a screenshot.
- Add a line under "Unreleased" in [CHANGELOG.md](CHANGELOG.md).

## Reporting a false positive

False positives are bugs too. Please include:
- the check name or rule ID (shown on the issue);
- a minimal code snippet that triggers it, with names changed if the code is private;
- what you expected Argus to say instead.
