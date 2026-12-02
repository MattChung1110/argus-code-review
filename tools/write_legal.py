"""產生授權相關的文件:docs/legal/(中英文的授權、隱私、第三方授權聲明)與專案根目錄的 THIRD_PARTY_NOTICES.md(英文)。

第三方清單來自目前 Python 環境裡裝好的版本(和 requirements.txt 一樣的那一套)。
用法:python tools/write_legal.py   (升級套件、改授權或隱私說明之後跑一次)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from codereview import legal  # noqa: E402


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def main() -> None:
    folder = ROOT / "docs" / "legal"
    _write(folder / "LICENSE.md", "# 使用授權條款\n\n" + legal.LICENSE_TEXT)
    _write(folder / "LICENSE.en.md", "# License\n\n" + legal.LICENSE_TEXT_EN)
    _write(folder / "PRIVACY.md", "# 隱私說明\n\n" + legal.PRIVACY_TEXT)
    _write(folder / "PRIVACY.en.md", "# Privacy Notice\n\n" + legal.PRIVACY_TEXT_EN)
    _write(folder / "THIRD_PARTY_NOTICES.md", legal.notices_markdown())
    _write(ROOT / "THIRD_PARTY_NOTICES.md", legal.notices_markdown_en())
    print(f"寫好 docs/legal 的 5 個檔案與 THIRD_PARTY_NOTICES.md({len(legal.third_party())} 個第三方元件)")


if __name__ == "__main__":
    main()
