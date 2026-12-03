# Argus

**See your code as a living map, and review it without changing a line.** Argus is a read-only code review desk for Windows, macOS and Linux. Point it at a project folder. It maps the architecture, the data flow of every function and the database schema. It then finds bugs, security risks and structural problems with built-in rules, optional external tools and optional AI review. Argus never modifies your files: after each scan it compares file hashes to prove that every file is exactly as it was. When you want fixes, it writes a fix pack for your AI coding agent and checks every claimed fix with a rescan.

Version 0.3.0 · MIT License · [繁體中文說明](README.zh-TW.md)

![Argus mapping its own source code as a 3D network: every file, the imports between them and where the issues are](docs/showcase/network-3d.jpg)

[![Download Argus](https://img.shields.io/github/v/release/MattChung1110/argus-code-review?label=Download&style=for-the-badge&color=17C3F2)](#download)

**One-minute tour** (3D network, data flow, architecture views, database; no sound):

https://github.com/user-attachments/assets/be9b67bf-217f-42be-bad0-9fa32599ae48

## What it does

- **Five scan modes**, each one adding to the one before:

  | Mode | What it adds | Runs your code | Needs AI |
  |------|--------------|----------------|----------|
  | Quick | Rules, secret scanning, data-flow analysis, database schema checks, architecture map. Read-only | No | No |
  | Runtime | Behaviour baseline: runs each function on a copy of the project with fixed mock data and reports changes; can also run the project's own tests | On a copy | No |
  | Standard | AI review file by file and an AI-written summary; changed lines get a line-by-line AI pass | On a copy | Yes |
  | Deep | Cross-file AI analysis and a second, adversarial AI that throws out weak findings | On a copy | Yes, about twice the cost |
  | Full | AI-designed mock data for more branches, and an authentication/authorization review of request handlers | On a copy | Yes, highest cost |

- **176 checks in three layers.** Built-in rules need nothing installed. External tools such as Ruff, Bandit, mypy, pip-audit, ESLint, Semgrep, gitleaks and OSV-Scanner run when they are installed. AI review is optional. For every check, the *Checks* page says whether it ran, found something, did not apply (and why) or could not run (and how to install what it needs).
- **Many languages.** The deepest analysis is for Python: cross-file taint tracking on the syntax tree. JavaScript, TypeScript, Java, Kotlin, C#, Go and PHP get cross-file data flow. Ruby, Rust, C, C++, Scala and Swift get data flow within a file. Pattern rules cover Dart, Lua, Perl, Groovy, Elixir, shell, PowerShell, notebooks and templates. Infrastructure files are checked too: Docker, Kubernetes, Terraform, CI pipelines and others.
- **Compares scans.** Each scan is compared with the previous one: new, fixed, reappeared and long-standing issues. You also get a health grade, a quality gate (pass / warn / fail) and a summary for managers.
- **Hands fixes to an AI agent.** Argus can export a fix pack for a coding agent, import the agent's report and verify the fix with a rescan.
- **AI providers.** Claude, OpenAI, Gemini, Azure OpenAI, Mistral, DeepSeek, Groq, xAI, OpenRouter, Together, Qwen, Kimi and GLM, plus local Ollama or LM Studio. You can add any OpenAI-compatible service yourself. Passwords and keys are masked before anything is sent.
- **Nine interface languages.** English, 繁體中文, 简体中文, 日本語, 한국어, Español, Français, Deutsch and Português. By default Argus follows the system display language and falls back to English.

## Gallery

All pictures below are Argus scanning **its own source code** (about 450 files), captured with `tools/make_showcase.py`.

### Video tour (1 minute)

The video at the top of this page (also as [MP4](docs/showcase/argus-tour.mp4), 1080p, no sound). It is also attached to each [release](https://github.com/MattChung1110/argus-code-review/releases/latest). Recorded with `tools/make_video.py`.

### 3D code network

Every file is a node; lines are imports and calls. Drag to turn it, scroll to zoom, click a file to light up what it depends on and what depends on it.

![The 3D network turning](docs/showcase/spin.gif)

| Grouped by feature | Coloured by severity |
|---|---|
| ![3D network grouped by feature](docs/showcase/network-3d-by-category.jpg) | ![3D network by severity](docs/showcase/network-3d-by-severity.jpg) |
| **One file selected** | **Down to the functions** |
| ![A selected file and its connections](docs/showcase/network-3d-selected.jpg) | ![Function nodes inside the files](docs/showcase/network-3d-functions.jpg) |

### Architecture, six ways

| 2D layers | Risk matrix |
|---|---|
| ![2D layered architecture](docs/showcase/architecture-2d.jpg) | ![Risk matrix](docs/showcase/risk-matrix.jpg) |
| **Treemap** | **Dependency matrix** |
| ![Treemap](docs/showcase/treemap.jpg) | ![Dependency matrix](docs/showcase/dependency-matrix.jpg) |
| **Call chain** | **Wide view** |
| ![Call chain](docs/showcase/call-chain.jpg) | ![The whole network from further away](docs/showcase/network-3d-far.jpg) |

### Data flow and database

Where external input comes in, which files handle it, which tables it touches and where it ends up. Red lines are unvalidated input reaching a dangerous operation.

| Data flow, 3D | Data flow, 2D |
|---|---|
| ![3D data flow](docs/showcase/dataflow-3d.jpg) | ![2D data flow](docs/showcase/dataflow-2d.jpg) |
| **Database, 3D** | **Database, 2D** |
| ![3D database schema](docs/showcase/database-3d.jpg) | ![2D database schema](docs/showcase/database-2d.jpg) |

### Scanning, issues and trust

| Scanning | Issues and the fix pipeline |
|---|---|
| ![A scan in progress](docs/showcase/scanning.jpg) | ![Issues page with the fix pipeline](docs/showcase/findings.jpg) |
| **Overview** | **Trust: how each issue was found** |
| ![Overview](docs/showcase/overview.jpg) | ![Trust page](docs/showcase/trust.jpg) |
| **History** | **Checks: what ran and what did not** |
| ![History and comparison](docs/showcase/history.jpg) | ![Checks page](docs/showcase/checks.jpg) |

![Start-up screen](docs/showcase/splash.jpg)

## Download

Click a file name to download it. Pick the one for your computer:

<!-- downloads:start -->
| Your computer | Download (click to download) |
| --- | --- |
| Windows 10 (1809 or later) or 11, Intel or AMD | [Argus-0.3.0-windows-x64-Setup.exe](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-windows-x64-Setup.exe) (installer)<br>[Argus-0.3.0-windows-x64-portable.zip](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-windows-x64-portable.zip) (portable) |
| Windows 11 on ARM (Snapdragon, Surface Pro X, Surface Pro 11) | [Argus-0.3.0-windows-arm64-Setup.exe](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-windows-arm64-Setup.exe) (installer)<br>[Argus-0.3.0-windows-arm64-portable.zip](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-windows-arm64-portable.zip) (portable) |
| Mac with Apple silicon (M1 and later) | [Argus-0.3.0-macos-arm64.dmg](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-macos-arm64.dmg) (disk image) |
| Mac with an Intel processor | [Argus-0.3.0-macos-x64.dmg](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-macos-x64.dmg) (disk image) |
| Linux x64 (Ubuntu 22.04+, Debian 12+, Fedora 36+) | [Argus-0.3.0-linux-x64.AppImage](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-linux-x64.AppImage) (AppImage)<br>[Argus-0.3.0-linux-x64.deb](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-linux-x64.deb) (Debian/Ubuntu package)<br>[Argus-0.3.0-linux-x64.tar.gz](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-linux-x64.tar.gz) (archive) |
| Linux ARM64 (Ubuntu 24.04+, Raspberry Pi 5 with a 64-bit OS) | [Argus-0.3.0-linux-arm64.AppImage](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-linux-arm64.AppImage) (AppImage)<br>[Argus-0.3.0-linux-arm64.deb](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-linux-arm64.deb) (Debian/Ubuntu package)<br>[Argus-0.3.0-linux-arm64.tar.gz](https://github.com/MattChung1110/argus-code-review/releases/download/v0.3.0/Argus-0.3.0-linux-arm64.tar.gz) (archive) |

**Which one is my computer?**
- **Windows:** Settings → System → About → *System type*. "x64-based processor" means x64; "ARM-based processor" means ARM64.
- **Mac:** Apple menu → About This Mac. *Chip: Apple M…* means Apple silicon; *Processor: Intel* means Intel.
- **Linux:** open a terminal and run `uname -m`.
  - `x86_64` means x64.
  - `aarch64` means ARM64.
- 32-bit systems are not supported: Qt 6, which Argus is built on, has no 32-bit version.

All files: [release page](https://github.com/MattChung1110/argus-code-review/releases/tag/v0.3.0). Newer versions: [latest release](https://github.com/MattChung1110/argus-code-review/releases/latest).
<!-- downloads:end -->

**First launch**
- **Windows:** the files are not code-signed yet. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**.
- **macOS:** the app is not signed with an Apple Developer ID or notarized, so macOS blocks it the first time. Open it once, then go to **System Settings → Privacy & Security**, click **Open Anyway** next to Argus, and open it again. On macOS 14 and older, Control-click Argus and choose **Open** also works. Needs macOS 13 or later.
- **Linux:** make the AppImage executable first (`chmod +x`). If it does not start, install FUSE (`sudo apt install libfuse2t64` on Ubuntu 24.04, `libfuse2` on 22.04) or run it with `--appimage-extract-and-run`. Chinese, Japanese and Korean text needs a CJK font such as `fonts-noto-cjk`.

AI keys you paste in Settings are stored encrypted on Windows, in the Keychain on macOS, and in the system keyring (GNOME Keyring or KWallet) on Linux. Without a keyring, set an environment variable such as `ANTHROPIC_API_KEY` instead.

**Getting updates.** About once a day after starting, Argus checks GitHub Releases for a newer version. It sends nothing and never installs anything by itself. When there is one, a note at the bottom right offers the right file for your computer. You can turn this off in Settings → About and maintenance, or check by hand there. To hear about new versions on GitHub, click **Watch → Custom → Releases** on this repository, or follow the [releases feed](https://github.com/MattChung1110/argus-code-review/releases.atom).

Every file is built by the [Release workflow](.github/workflows/release.yml) on GitHub's own machines for that system, straight from the tagged source, and is smoke-tested (scan a sample project, open every page) before it is published.

## Install from source

On Windows you need Windows 10 or 11 and Python 3.11 or newer (3.12 recommended, from [python.org](https://www.python.org/downloads/windows/)). macOS and Linux are below.

```powershell
git clone https://github.com/MattChung1110/argus-code-review.git
cd argus-code-review
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

`scripts\setup.ps1` does three things:
- creates a virtual environment in `.venv` inside the project folder;
- installs the pinned dependencies from `requirements-dev.txt`, so you get exactly the versions the tests ran with;
- installs Argus itself.

Add `-Runtime` to skip the test and packaging tools. Keep the project folder path short (under about 80 characters, for example `C:\src\argus`) unless Windows long path support is enabled: PySide6 installs files with very long paths.

If you already have a Python environment you want to use, run these two commands in it instead:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps -e .
```

**macOS and Linux** need Python 3.11 or newer (3.12 recommended):

```sh
git clone https://github.com/MattChung1110/argus-code-review.git
cd argus-code-review
sh scripts/setup.sh            # add --runtime to skip the test and packaging tools
.venv/bin/python main.py
```

On Ubuntu or Debian, Qt also needs some system libraries; `scripts/setup.sh` lists them if they are missing.

## Use

Start the desktop app from the installed shortcut, or from source:

```powershell
.\.venv\Scripts\python.exe main.py     # Windows
```
```sh
.venv/bin/python main.py                # macOS and Linux
```

New to Argus? Open **Tutorial** in the sidebar and press **Open the sample project**: it walks through the whole workflow on `demo_shop`, a small sample with planted problems, using real screenshots — scan, read the results, export a fix pack for an AI coding agent, import its report and rescan to confirm. To scan your own code, click **Add project**, pick a folder and press **Start scan**.

To use AI review, open **Settings → AI review**. Paste an API key, or pick a local Ollama or LM Studio model; with a local model, no code leaves your computer. Keys are encrypted with Windows DPAPI so only your Windows account can read them; on macOS they go to the Keychain and on Linux to the system keyring (GNOME Keyring or KWallet). You can set a cost cap for each scan.

Command line:

```powershell
.\.venv\Scripts\python.exe -m codereview.cli scan C:\Projects\MyApp --mode quick --gate --json result.json
.\.venv\Scripts\python.exe -m codereview.cli scan C:\Projects\MyApp --mode standard --cost-cap 5
.\.venv\Scripts\python.exe -m codereview.cli ask C:\Projects\MyApp "Where could SQL injection happen?"
.\.venv\Scripts\python.exe -m codereview.cli benchmark
```

- `--gate` exits with code 2 when the quality gate fails, so a CI job can block a merge. `docs/ci/` has GitHub Actions and GitLab CI templates.
- Data is stored in `%LOCALAPPDATA%\CodeReviewApp` on Windows, `~/Library/Application Support/CodeReviewApp` on macOS and `~/.local/share/CodeReviewApp` on Linux, never inside the scanned project. Set `CODEREVIEW_HOME` to move it, or `CODEREVIEW_DB_URL` to share one database with a team.
- With `CODEREVIEW_OFFLINE=1`, Argus skips everything that needs the network.

The full user guide, `docs/使用說明.md`, is currently in Traditional Chinese.

## Build a package

```powershell
.\.venv\Scripts\python.exe packaging\build.py     # Windows
```
```sh
.venv/bin/python packaging/build.py                # macOS and Linux
```

PyInstaller cannot cross-compile, so this packages the system and processor it runs on. It builds the program in `dist/build<N>/`, smoke-tests it, then creates the files to publish: the Windows installer and portable zip; the macOS `.dmg`; or the Linux `.tar.gz`, `.deb` (needs `dpkg-deb`) and `.AppImage` (needs [appimagetool](https://github.com/AppImage/appimagetool); point the `APPIMAGETOOL` environment variable at it). The [Release workflow](.github/workflows/release.yml) does this for all six platforms when a `v*` tag is pushed.

## Development

```powershell
.\.venv\Scripts\python.exe -m pytest
```

The tests use fake AI providers and quick scans: they need no API key and no network. `tests/test_desktop.py` loads every page of the QML interface in the background and fails on any QML error or warning.

| Path | Contents |
|------|----------|
| `src/codereview/` | Scanning core. `scan.py` is the one place that wires the analyzers together |
| `src/codereview/desktop/` | Python side of the desktop app (PySide6 / Qt Quick) |
| `ui/` | Qt Design Studio project (`ui/CodeReview.qmlproject`); `ui/i18n/` holds the translations |
| `tests/` | Tests; `tests/fixtures/` holds sample projects with planted problems |
| `tools/` | Translation, requirements pinning and branding scripts |
| `packaging/` | PyInstaller spec, build script and installer |

See [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and [SECURITY.md](SECURITY.md) to report a vulnerability.

## Known limitations

- The macOS and Linux builds are new. They pass the tests and the smoke test on GitHub's machines but have had little use on real computers yet; please [report problems](https://github.com/MattChung1110/argus-code-review/issues/new?template=bug_report.yml). The macOS app is not notarized.
- No 32-bit builds: Qt 6 has none.
- Not everything is translated yet. The interface, the scan steps and the titles of the most common rules are; some text the backend writes is still in Traditional Chinese: finding details for less common rules, parts of the scan log, the fix pack for coding agents (agents read it fine, but you may not), and the user guide. Translations are welcome.
- Only Python and QML interfaces get the feature map. Taint analysis outside Python does not know about project-specific sanitizer functions.
- There are no user accounts. Anyone who can reach a shared database can see all of its records.

## License

MIT. See [LICENSE](LICENSE). Third-party components are used under their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

Feedback: [report a problem](https://github.com/MattChung1110/argus-code-review/issues/new/choose), [suggest an idea or ask a question](https://github.com/MattChung1110/argus-code-review/discussions), or email mattchung1110@gmail.com. The same options are in the app under Settings → About and maintenance. · Made by Chung Chi Cheng
