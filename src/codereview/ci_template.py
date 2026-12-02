"""CI 設定範本(能力地圖 L3):GitHub Actions 與 GitLab CI。檢測台「複製 CI 設定」用。

原則:
- 用快速檢測、不用 AI(--provider none):CI 每次都跑,不能每次都花錢;要 AI 的人照註解自己改。
- 不寫 --changed:CI 每次都是全新的環境,沒有「上一次檢測」可以比,寫了也是檢查整個專案。
- 報告寫在專案資料夾外面(Argus 不寫進被檢測的資料夾),要保存時才複製進來。
- 安裝方式不寫成 pip install 某個套件名稱:Argus 沒有放在公開的套件庫,同名的套件可能是別人的。
  範本裡放 wheel 檔的位置,請改成你們實際放 Argus 的地方(專案裡、內部套件庫)。
- 註解跟著介面語言(繁體、简体、English)。
"""
from __future__ import annotations

from codereview import __version__

KINDS = ("github", "gitlab")
GITLAB_REPORTS = "../argus-reports"      # 專案資料夾旁邊(CI 的工作資料夾裡),不在被檢測的資料夾裡

NOTES = {
    "title": "Argus 程式碼檢測(只讀,不修改程式碼)",
    "github_file": "放在 .github/workflows/argus.yml",
    "gitlab_file": "加進 .gitlab-ci.yml",
    "sarif": "上傳到 GitHub 的程式碼掃描頁面用",
    "install": "安裝 Argus",
    "where": "改成你們放 Argus 的位置(例如專案裡的 tools/argus/,或內部套件庫)。不要改成 pip install 套件名稱:",
    "why": "Argus 沒有放在公開的套件庫,同名的套件可能是別人的。",
    "scan": "檢測(品質門檻沒過就以結束碼 2 擋下)",
    "ai_github": "要 AI 審查:改成 --mode standard --provider claude,並在 env 加上 ANTHROPIC_API_KEY(放在 secrets;會產生費用)",
    "gate": "品質門檻沒過就以結束碼 2 擋下。",
    "ai_gitlab": "要 AI 審查:改成 --mode standard --provider claude,並在 CI/CD 變數加上 ANTHROPIC_API_KEY(遮蔽、受保護;會產生費用)",
    "summary": "摘要",
    "copy": "報告寫在專案資料夾外面(Argus 不寫進被檢測的資料夾);要保存才複製進來",
    "legacy": "舊專案(原本就有很多問題):加上 --since origin/main --only-changed-lines 只擋這次改到的行,"
              "或先用 --write-baseline 記下基準、之後加 --baseline 只擋新的問題",
    "depth": "--since 要有完整的 git 歷史才找得到分岔點",
}
NOTES_EN = {
    "title": "Argus code review (read-only, never changes your code)",
    "github_file": "Save as .github/workflows/argus.yml",
    "gitlab_file": "Add to .gitlab-ci.yml",
    "sarif": "needed to upload to GitHub code scanning",
    "install": "Install Argus",
    "where": "Change this to where your team keeps Argus (for example tools/argus/ in the repository, or an internal index).",
    "why": "Do not change it to pip install <name>: Argus is not on the public index, and a package with that name may be someone else's.",
    "scan": "Scan (exit code 2 when the quality gate fails)",
    "ai_github": "For AI review: use --mode standard --provider claude and add ANTHROPIC_API_KEY to env from secrets (this costs money)",
    "gate": "Exit code 2 when the quality gate fails.",
    "ai_gitlab": "For AI review: use --mode standard --provider claude and add a masked, protected ANTHROPIC_API_KEY CI/CD variable (this costs money)",
    "summary": "Summary",
    "copy": "Reports are written outside the project folder (Argus never writes into the folder it checks); copy them in to keep them",
    "legacy": "Existing projects with many findings: add --since origin/main --only-changed-lines to block only on changed lines, "
              "or record a baseline with --write-baseline and add --baseline to block only on new findings",
    "depth": "--since needs the full git history to find where the branch started",
}


def wheel_name() -> str:
    return f"codereview-{__version__}-py3-none-any.whl"


def _notes(lang: str) -> dict[str, str]:
    if lang == "en":
        return NOTES_EN
    if lang == "zh_CN":
        from codereview.desktop.sentences import _simplified

        convert = _simplified()
        if convert is not None:
            return {key: convert(text) for key, text in NOTES.items()}
    return NOTES


def _scan_command(output_dir: str, lang: str) -> str:
    command = (f"codereview scan . --mode quick --provider none --gate "
               f"--sarif {output_dir}/argus.sarif --markdown {output_dir}/argus.md")
    if lang and lang != "zh_TW":
        command += f" --lang {lang}"
    return command


def github_actions(lang: str = "zh_TW") -> str:
    n = _notes(lang)
    temp = "${{ runner.temp }}"
    return f"""# {n["title"]}. {n["github_file"]}
name: Argus
on:
  pull_request:
  push:
    branches: [main]
jobs:
  argus:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write          # {n["sarif"]}
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0              # {n["depth"]}
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: {n["install"]}
        # {n["where"]}
        # {n["why"]}
        run: pip install "tools/argus/{wheel_name()}"
      - name: {n["scan"]}
        # {n["ai_github"]}
        # {n["legacy"]}
        run: {_scan_command(temp, lang)}
      - name: {n["summary"]}
        if: always()
        run: cat "{temp}/argus.md" >> "$GITHUB_STEP_SUMMARY"
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: {temp}/argus.sarif
"""


def gitlab_ci(lang: str = "zh_TW") -> str:
    n = _notes(lang)
    return f"""# {n["title"]}. {n["gitlab_file"]}
argus:
  image: python:3.12
  before_script:
    - rm -rf {GITLAB_REPORTS} && mkdir -p {GITLAB_REPORTS}
  script:
    # {n["where"]}
    # {n["why"]}
    - pip install "tools/argus/{wheel_name()}"
    # {n["gate"]}
    # {n["ai_gitlab"]}
    # {n["legacy"]}
    - {_scan_command(GITLAB_REPORTS, lang)}
  after_script:
    # {n["copy"]}
    - cp {GITLAB_REPORTS}/argus.md {GITLAB_REPORTS}/argus.sarif . || true
  artifacts:
    when: always
    paths:
      - argus.md
      - argus.sarif
"""


def template(kind: str, lang: str = "zh_TW") -> str:
    if kind == "gitlab":
        return gitlab_ci(lang)
    return github_actions(lang)
