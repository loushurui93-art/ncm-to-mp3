import base64
import ctypes
import hashlib
import json
import os
import threading
import uuid
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path


class KeyStoreError(Exception):
    pass


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_byte)),
    ]


def _default_path():
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        return root / "NCM-to-MP3" / "ekeys.json"
    return Path.home() / ".local" / "share" / "ncm-to-mp3" / "ekeys.json"


def _dpapi_transform(data, encrypt):
    input_buffer = ctypes.create_string_buffer(data)
    input_blob = _DataBlob(
        len(data),
        ctypes.cast(input_buffer, ctypes.POINTER(ctypes.c_byte)),
    )
    output_blob = _DataBlob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    function = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    function.argtypes = [
        ctypes.POINTER(_DataBlob),
        wintypes.LPCWSTR,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    function.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if not function(
        ctypes.byref(input_blob),
        None,
        None,
        None,
        None,
        1,
        ctypes.byref(output_blob),
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(output_blob.pbData)


def _protect_ekey(ekey):
    data = ekey.encode("ascii")
    if os.name == "nt":
        try:
            protected = _dpapi_transform(data, True)
        except OSError as exc:
            raise KeyStoreError(f"Windows 无法保护本地 EKey：{exc}") from exc
        return "dpapi", base64.b64encode(protected).decode("ascii")
    return "none", base64.b64encode(data).decode("ascii")


def _unprotect_ekey(protection, encoded):
    try:
        data = base64.b64decode(encoded, validate=True)
        if protection == "dpapi":
            if os.name != "nt":
                raise KeyStoreError("此密钥库由 Windows 当前用户加密，不能在其他系统直接读取。")
            data = _dpapi_transform(data, False)
        elif protection != "none":
            raise KeyStoreError("本地密钥库使用了不支持的保护方式。")
        ekey = data.decode("ascii").strip()
    except KeyStoreError:
        raise
    except (ValueError, UnicodeError, OSError) as exc:
        raise KeyStoreError("本地密钥库中的 EKey 无法读取，请删除损坏的密钥库后重试。") from exc
    if not 16 <= len(ekey) <= 8192:
        raise KeyStoreError("本地密钥库中的 EKey 长度异常。")
    return ekey


def _file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


class LocalKeyStore:
    def __init__(self, path=None):
        self.path = Path(path).expanduser() if path else _default_path()
        self._lock = threading.RLock()

    def _load(self):
        if not self.path.exists():
            return {"version": 1, "entries": {}}
        if not self.path.is_file() or self.path.stat().st_size > 64 * 1024 * 1024:
            raise KeyStoreError("本地密钥库路径无效或文件异常大。")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError) as exc:
            raise KeyStoreError(f"无法读取本地密钥库：{exc}") from exc
        if (
            not isinstance(data, dict)
            or data.get("version") != 1
            or not isinstance(data.get("entries"), dict)
        ):
            raise KeyStoreError("本地密钥库格式不受支持。")
        return data

    def lookup(self, source):
        file_hash = _file_hash(source)
        with self._lock:
            entry = self._load()["entries"].get(file_hash)
        if entry is None:
            return None
        if not isinstance(entry, dict):
            raise KeyStoreError("本地密钥库包含损坏的记录。")
        return _unprotect_ekey(entry.get("protection"), entry.get("ekey", ""))

    def save(self, source, ekey, mid=None, media_filename=None):
        if not isinstance(ekey, str) or not 16 <= len(ekey.strip()) <= 8192:
            raise KeyStoreError("拒绝保存长度异常的 EKey。")
        try:
            ekey.encode("ascii")
        except UnicodeError as exc:
            raise KeyStoreError("EKey 必须是 ASCII 文本。") from exc
        file_hash = _file_hash(source)
        protection, encoded = _protect_ekey(ekey.strip())
        with self._lock:
            data = self._load()
            data["entries"][file_hash] = {
                "ekey": encoded,
                "protection": protection,
                "mid": mid if isinstance(mid, str) else None,
                "media_filename": media_filename if isinstance(media_filename, str) else None,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            self._write(data)
        return file_hash

    def _write(self, data):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
            try:
                temporary.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                if os.name != "nt":
                    temporary.chmod(0o600)
                os.replace(temporary, self.path)
            finally:
                if temporary.exists():
                    temporary.unlink()
        except OSError as exc:
            raise KeyStoreError(f"无法保存本地密钥库：{exc}") from exc

    def count(self):
        with self._lock:
            return len(self._load()["entries"])

    def clear(self):
        with self._lock:
            try:
                self.path.unlink(missing_ok=True)
            except OSError as exc:
                raise KeyStoreError(f"无法清空本地密钥库：{exc}") from exc
