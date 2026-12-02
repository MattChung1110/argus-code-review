r"""在 PyCharm 按執行(Shift+F10)就會開啟桌面介面。

直譯器兩種都可以,只要裝好 requirements 裡的套件(含 PySide6-Addons,3D 圖要用):
- 自己的 Python 或 Anaconda 環境:在那個環境執行一次
    python -m pip install -r requirements-dev.txt
    python -m pip install --no-deps -e .
- 專案裡的虛擬環境:在專案資料夾執行一次 powershell -ExecutionPolicy Bypass -File scripts\setup.ps1,
  之後用 .\.venv\Scripts\python.exe main.py(或在 PyCharm 把直譯器設成 .venv)
  macOS、Linux:sh scripts/setup.sh,之後用 .venv/bin/python main.py
"""
from codereview.desktop.app import main

if __name__ == "__main__":
    main()
