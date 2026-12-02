## What and why

<!-- What does this change, and why is it needed? Link the issue if there is one (Fixes #123). -->

## How it was tested

<!-- Tests added or updated; for interface changes, a screenshot. -->

## Checklist

- [ ] `python -m pytest` passes locally
- [ ] Argus still never writes into the scanned project, and sends no code unless an AI mode was chosen
- [ ] New interface text is in `qsTr()` and `python tools/i18n.py` was run (English is in `ui/i18n/en.json`)
- [ ] New dependencies are in `pyproject.toml` and `python tools/pin_requirements.py` was run
- [ ] No real keys, personal paths or private project data in code, tests or screenshots
- [ ] A line was added under "Unreleased" in `CHANGELOG.md`
