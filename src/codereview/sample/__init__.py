"""教學用的樣本專案 demo_shop:一個很小的網路商店,故意放了幾個常見的問題(SQL 注入、系統指令、寫死的金鑰、
沒有主鍵的資料表…),讓第一次用的人照著教學走一遍:檢測 → 看問題 → 匯出修改包給 AI 代理 → 匯入回報 → 再檢測。

樣本打包成 zip(內容和 tests/fixtures/demo_shop 一樣,測試會核對):放成一般的程式檔的話,
Argus 檢測自己時會把這些故意的問題算成自己的。使用時解壓到使用者資料夾(CODEREVIEW_HOME)底下的 samples,
所以 AI 代理可以照修改包放心去改這份副本,不會動到任何真的專案。
"""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

ARCHIVE = Path(__file__).with_name("demo_shop.zip")
NAME = "demo_shop"


def install(folder: Path, fresh: bool = False) -> Path:
    """把樣本解壓到 folder/demo_shop,回傳它的路徑。已經有了就沿用(上次照教學改到一半的會留著),fresh 時重新解壓。"""
    target = Path(folder) / NAME
    if fresh and target.exists():
        shutil.rmtree(target)
    if not target.is_dir():
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(ARCHIVE) as archive:
            for member in archive.infolist():
                path = (Path(folder) / member.filename).resolve()
                if not path.is_relative_to(Path(folder).resolve()) or member.is_dir():
                    continue                                  # 壓縮檔裡不應該有 ../ 這類路徑;有也不寫到外面
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(member))
    return target
