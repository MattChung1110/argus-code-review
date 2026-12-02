"""Export the public version of Argus: the committed files minus what `.publicignore` lists.

公開版 = 目前提交(HEAD)的檔案,扣掉 .publicignore 列的內部檔案(進化紀錄、量測、研究、看得到私人資訊的截圖)。
匯出到另一個資料夾,不動這個儲存庫、不改寫歷史;匯出後再檢查一次有沒有作者電腦的路徑或真實專案的名稱。

用法:
  python scripts/export_public.py <空的目標資料夾>
  python scripts/export_public.py <空的目標資料夾> --init [--author "Name <email>"]
      另外在目標資料夾 git init,用指定的作者做第一個提交(公開儲存庫從一個乾淨的提交開始);
      作者預設是 Chung Chi Cheng <mattchung1110@gmail.com>(公開用的信箱)
"""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AUTHOR = "Chung Chi Cheng <mattchung1110@gmail.com>"      # 公開儲存庫的提交作者(使用者選定的公開信箱)


def prefixes() -> list[str]:
    lines = (ROOT / ".publicignore").read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def excluded(name: str, rules: list[str]) -> bool:
    return any(name == rule.rstrip("/") or name.startswith(rule) for rule in rules)


def export(target: Path) -> list[str]:
    """把 HEAD 的公開檔案寫到 target,回傳寫了哪些檔案(相對路徑)。"""
    archive = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    rules = prefixes()
    written = []
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            if not member.isfile() or excluded(member.name, rules):
                continue
            path = (target / member.name).resolve()
            if not path.is_relative_to(target.resolve()):           # 防止 ../ 之類的路徑寫到外面
                raise ValueError(f"unexpected path in archive: {member.name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(tar.extractfile(member).read())
            written.append(member.name)
    return written


def private_hits(target: Path) -> list[str]:
    """匯出的檔案裡,還看得到作者電腦或真實專案的地方(和 tests/test_open_source.py 同一套樣式)。"""
    sys.path.insert(0, str(ROOT / "tests"))
    import test_open_source as guard

    hits = []
    for path in target.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in guard.TEXT_SUFFIXES or path.name == "test_open_source.py":
            continue
        text = path.read_bytes().decode("utf-8", "replace")
        for label, pattern in guard.PRIVATE.items():
            if pattern.search(text):
                hits.append(f"{path.relative_to(target).as_posix()}: {label}")
    return hits


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target")
    parser.add_argument("--init", action="store_true", help="git init the target and make the first commit")
    parser.add_argument("--author", default=DEFAULT_AUTHOR, help=f'author for the first commit (default: "{DEFAULT_AUTHOR}")')
    args = parser.parse_args()
    target = Path(args.target)
    if target.exists() and any(target.iterdir()):
        print(f"{target} is not empty; choose an empty or new folder.")
        return 1
    if target.resolve().is_relative_to(ROOT.resolve()):
        print("Export to a folder outside this repository.")
        return 1
    target.mkdir(parents=True, exist_ok=True)
    files = export(target)
    size = sum((target / f).stat().st_size for f in files)
    print(f"Exported {len(files)} files ({size / 1e6:.1f} MB) to {target}")
    hits = private_hits(target)
    if hits:
        print("Private information found; fix these before publishing:")
        print("\n".join(hits[:50]))
        return 1
    if args.init:
        name, _, email = args.author.partition("<")
        if not name.strip() or not email.endswith(">"):
            print("--init needs --author \"Name <email>\" (the public author of the first commit).")
            return 1
        # 作者與提交者都用這個身分:不然提交者會是這台電腦 git 設定裡的信箱
        identity = ["-c", f"user.name={name.strip()}", "-c", f"user.email={email[:-1].strip()}"]
        subprocess.run(["git", "init", "-b", "main"], cwd=target, check=True)
        subprocess.run(["git", "add", "-A"], cwd=target, check=True)
        subprocess.run(["git", *identity, "commit", "-q", "-m", "Argus: first public release"], cwd=target, check=True)
        print("Created the first commit; add a remote and push when you are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
