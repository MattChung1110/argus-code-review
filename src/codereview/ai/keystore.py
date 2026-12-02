"""把使用者在「設定」頁貼上的 AI 金鑰加密存在本機(Claude,以及第 32 代起的其他供應者,一個供應者一個檔案)。

Windows:用 Windows 的資料保護功能(DPAPI)加密:只有同一個 Windows 帳號在同一台電腦上才解得開,
檔案被複製到別處也讀不出內容。
macOS、Linux:金鑰交給系統的鑰匙圈(macOS 的「鑰匙圈存取」、Linux 的 Secret Service,例如 GNOME Keyring、KWallet),
資料夾裡只留一個沒有金鑰的記號檔(讓「有沒有存過」和 Windows 一樣看檔案)。系統沒有鑰匙圈時(例如沒有桌面的伺服器)
存不了,請改用環境變數。
金鑰不會寫進設定檔、資料庫、報告或日誌。
"""
from __future__ import annotations

import ctypes
import os

from pathlib import Path

FILE_NAME = "claude_key.bin"
KEYRING_SERVICE = "Argus"
_KEYRING_MARK = b"argus-keyring-v1"          # 非 Windows:檔案只有這個記號,金鑰在系統鑰匙圈


class KeyStoreUnavailable(RuntimeError):
    pass


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _path(provider: str = "claude") -> Path:
    from codereview.storage.db import data_dir

    if provider == "claude":
        return data_dir() / FILE_NAME
    safe = "".join(c if c.isalnum() else "_" for c in provider)[:60]
    return data_dir() / f"key_{safe}.bin"


def _keyring():
    """系統鑰匙圈。沒有裝 keyring 或系統沒有可用的鑰匙圈時丟 KeyStoreUnavailable。"""
    try:
        import keyring
        from keyring.backends import fail
    except ImportError as exc:
        raise KeyStoreUnavailable("沒有安裝 keyring,無法把金鑰存進系統鑰匙圈;請改用環境變數(例如 ANTHROPIC_API_KEY)。") from exc
    backend = keyring.get_keyring()
    if isinstance(backend, fail.Keyring):
        raise KeyStoreUnavailable("這台電腦沒有可用的系統鑰匙圈(Linux 需要 GNOME Keyring 或 KWallet);"
                                  "請改用環境變數(例如 ANTHROPIC_API_KEY)。")
    return keyring


def _keyring_call(action: str, provider: str, key: str = ""):
    keyring = _keyring()
    try:
        if action == "save":
            return keyring.set_password(KEYRING_SERVICE, provider, key)
        if action == "load":
            return keyring.get_password(KEYRING_SERVICE, provider) or ""
        try:
            keyring.delete_password(KEYRING_SERVICE, provider)
        except keyring.errors.PasswordDeleteError:              # 本來就沒有
            pass
        return None
    except keyring.errors.KeyringError as exc:
        raise KeyStoreUnavailable(f"系統鑰匙圈無法存取金鑰:{type(exc).__name__}") from exc


def _crypt(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise KeyStoreUnavailable("DPAPI 只有 Windows 有。")
    buffer = ctypes.create_string_buffer(data, len(data))
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = _Blob()
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not function(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(result)):
        raise KeyStoreUnavailable("Windows 無法加密或解密金鑰。")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree(result.pbData)


def save(key: str, provider: str = "claude") -> None:
    path = _path(provider)
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        _keyring_call("save", provider, key.strip())
        path.write_bytes(_KEYRING_MARK)
        return
    path.write_bytes(_crypt(key.strip().encode("utf-8"), protect=True))


def load(provider: str = "claude") -> str:
    """回傳儲存的金鑰;沒有存過或解不開時回傳空字串。"""
    path = _path(provider)
    if not path.is_file():
        return ""
    try:
        data = path.read_bytes()
        if data == _KEYRING_MARK:
            return _keyring_call("load", provider)
        return _crypt(data, protect=False).decode("utf-8")
    except (KeyStoreUnavailable, OSError, UnicodeDecodeError):
        return ""


_EXISTS_CACHE: dict = {}


def exists(provider: str = "claude") -> bool:
    """有沒有一把解得開的金鑰。檔案在、但解不開(從別台電腦複製來、損毀)時是 False,和 load() 一致。

    畫面很常問這個問題,所以記住上一次的答案;檔案變了(時間或大小)才重新解一次。
    """
    path = _path(provider)
    try:
        stamp = (str(path), path.stat().st_mtime_ns, path.stat().st_size)
    except OSError:
        return False
    cached = _EXISTS_CACHE.get(provider)
    if cached is None or cached[0] != stamp:
        _EXISTS_CACHE[provider] = (stamp, bool(load(provider)))
    return _EXISTS_CACHE[provider][1]


def clear(provider: str = "claude") -> None:
    path = _path(provider)
    try:
        if path.is_file() and path.read_bytes() == _KEYRING_MARK:
            _keyring_call("clear", provider)
    except (KeyStoreUnavailable, OSError):         # 鑰匙圈打不開:至少把記號檔刪掉,畫面就不會說「已儲存」
        pass
    path.unlink(missing_ok=True)
