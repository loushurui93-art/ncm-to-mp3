"""Automatic QQ Music EKey retrieval adapted from QM Unlock (MIT)."""

import ctypes
import json
import os
import re
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

API_URL = "https://u.y.qq.com/cgi-bin/musicu.fcg"
MAX_RESPONSE_SIZE = 1024 * 1024
MAX_CREDENTIAL_FILE_SIZE = 16 * 1024 * 1024
MAX_PROCESS_SCAN_SIZE = 768 * 1024 * 1024
PROCESS_SCAN_SECONDS = 20
AUTH_TOKEN_CHARS = frozenset(
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/-_="
)
MID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,60}$")
RESOURCE_EXTENSIONS = {
    ".mgg", ".mgg0", ".mgg1", ".mgg2", ".mgg3", ".mggl", ".mgalaxy", ".mmp4",
    ".mflac", ".mflac0", ".mflac1", ".mflach",
}


class EKeyError(Exception):
    pass


@dataclass(frozen=True)
class QQCredentials:
    uin: str
    authst: str
    login_type: str = "3"


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("PartitionId", wintypes.WORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


def _token_after(data, offset):
    while offset < len(data) and data[offset] in b':= \t\\"':
        offset += 1
    end = offset
    while end < len(data) and data[end] in AUTH_TOKEN_CHARS and end - offset < 4096:
        end += 1
    if end - offset < 20:
        return None
    return data[offset:end].decode("ascii")


def extract_authst(data):
    for marker in (b'"authst"', b'\\"authst\\"', b"authst="):
        start = 0
        while True:
            index = data.find(marker, start)
            if index < 0:
                break
            token = _token_after(data, index + len(marker))
            if token:
                return token
            start = index + len(marker)
    marker = "authst".encode("utf-16le")
    start = 0
    while True:
        index = data.find(marker, start)
        if index < 0:
            break
        end = min(len(data), index + len(marker) + 8192)
        start = max(0, index - 4)
        end -= (end - start) % 2
        text = data[start:end].decode("utf-16le", errors="ignore").encode("ascii", errors="ignore")
        token = extract_authst(text)
        if token:
            return token
        start = index + len(marker)
    return None


def _read_uin(config_path):
    try:
        content = config_path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        raise EKeyError(
            "未找到本机 QQ 音乐登录信息。请启动桌面版 QQ 音乐并登录后重试。"
        ) from exc
    for line in content.splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and name.lower() == "uin":
            uin = value.strip()
            if uin.isdigit() and uin != "0" and len(uin) <= 20:
                return uin
    raise EKeyError("QQ 音乐配置中没有有效账号，请重新登录桌面版 QQ 音乐。")


def _configure_windows_api():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.VirtualQueryEx.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.POINTER(MEMORY_BASIC_INFORMATION),
        ctypes.c_size_t,
    ]
    kernel32.VirtualQueryEx.restype = ctypes.c_size_t
    kernel32.ReadProcessMemory.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.ReadProcessMemory.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


def _qqmusic_processes(kernel32):
    snapshot = kernel32.CreateToolhelp32Snapshot(0x0002, 0)
    invalid_handle = wintypes.HANDLE(-1).value
    if not snapshot or snapshot == invalid_handle:
        raise EKeyError("无法检查 QQ 音乐进程。")
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return []
        processes = []
        while True:
            name = entry.szExeFile.lower()
            if name in {"qqmusic.exe", "qqmusicdesktop.exe", "qmbrowser.exe"} or (
                name.startswith("qqmusic") and name.endswith(".exe")
            ):
                processes.append((entry.th32ProcessID, name))
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
        return processes
    finally:
        kernel32.CloseHandle(snapshot)


def _scan_process(kernel32, pid, deadline):
    process = kernel32.OpenProcess(0x0410, False, pid)
    if not process:
        return None
    try:
        address = 0
        scanned = 0
        carry = b""
        while scanned < MAX_PROCESS_SCAN_SIZE and time.monotonic() < deadline:
            info = MEMORY_BASIC_INFORMATION()
            queried = kernel32.VirtualQueryEx(
                process,
                ctypes.c_void_p(address),
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if not queried or not info.RegionSize:
                break
            base = info.BaseAddress or 0
            next_address = base + info.RegionSize
            readable = (
                info.State == 0x1000
                and info.Type in {0x20000, 0x1000000}
                and not info.Protect & 0x101
            )
            if readable:
                offset = 0
                while offset < info.RegionSize and scanned < MAX_PROCESS_SCAN_SIZE:
                    if time.monotonic() >= deadline:
                        return None
                    count = min(
                        1024 * 1024,
                        info.RegionSize - offset,
                        MAX_PROCESS_SCAN_SIZE - scanned,
                    )
                    buffer = ctypes.create_string_buffer(count)
                    bytes_read = ctypes.c_size_t()
                    success = kernel32.ReadProcessMemory(
                        process,
                        ctypes.c_void_p(base + offset),
                        buffer,
                        count,
                        ctypes.byref(bytes_read),
                    )
                    if success and bytes_read.value:
                        chunk = carry + buffer.raw[:bytes_read.value]
                        token = extract_authst(chunk)
                        if token:
                            return token
                        carry = chunk[-8192:]
                        scanned += bytes_read.value
                    offset += count
            if next_address <= address:
                break
            address = next_address
        return None
    finally:
        kernel32.CloseHandle(process)


def _authst_from_cookie_files(root):
    for name in ("SetCookie.dat", "_SetCookie.dat"):
        path = root / name
        try:
            if not path.is_file() or path.stat().st_size > MAX_CREDENTIAL_FILE_SIZE:
                continue
            token = extract_authst(path.read_bytes())
        except OSError:
            continue
        if token:
            return token
    return None


def load_credentials():
    if os.name != "nt":
        raise EKeyError("当前系统暂不支持自动读取 QQ 音乐登录状态，请使用 Windows 版。")
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise EKeyError("无法定位 QQ 音乐配置目录。")
    root = Path(appdata) / "Tencent" / "QQMusic"
    uin = _read_uin(root / "QQMusicServiceConfig.ini")
    kernel32 = _configure_windows_api()
    processes = _qqmusic_processes(kernel32)
    deadline = time.monotonic() + PROCESS_SCAN_SECONDS
    for pid, _name in processes:
        token = _scan_process(kernel32, pid, deadline)
        if token:
            return QQCredentials(uin=uin, authst=token)
        if time.monotonic() >= deadline:
            break
    token = _authst_from_cookie_files(root)
    if token:
        return QQCredentials(uin=uin, authst=token)
    if processes:
        raise EKeyError(
            "已发现 QQ 音乐，但无法读取登录状态。请重新登录，并确保本工具与 QQ 音乐以相同权限运行。"
        )
    raise EKeyError(
        "未找到可用的 QQ 音乐登录状态。请启动桌面版 QQ 音乐并登录后重试，无需填写 EKey。"
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _validate_resource(mid, filename):
    if not isinstance(mid, str) or not MID_PATTERN.fullmatch(mid):
        raise EKeyError("QQ 音乐文件中的歌曲标识无效。")
    if (
        not isinstance(filename, str)
        or not filename
        or len(filename) > 255
        or filename != filename.strip()
        or any(character in filename for character in "/\\")
        or any(ord(character) < 32 or ord(character) == 127 for character in filename)
        or Path(filename).suffix.lower() not in RESOURCE_EXTENSIONS
    ):
        raise EKeyError("QQ 音乐文件中的资源文件名无效或暂不支持。")


def fetch_ekey(mid, filename, credentials):
    _validate_resource(mid, filename)
    payload = {
        "comm": {
            "authst": credentials.authst,
            "ct": "19",
            "cv": "1859",
            "uin": credentials.uin,
            "tmeLoginType": credentials.login_type,
        },
        "req_1": {
            "module": "music.vkey.GetEVkey",
            "method": "CgiGetEVkey",
            "param": {
                "filename": [filename],
                "guid": "10000",
                "songmid": [mid],
                "songtype": [1],
                "uin": credentials.uin,
                "loginflag": 1,
                "platform": "27",
                "ctx": 1,
            },
        },
    }
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Referer": "https://y.qq.com/",
            "User-Agent": "QQMusic/20 NCM-to-MP3",
        },
        method="POST",
    )
    try:
        with _OPENER.open(request, timeout=20) as response:
            body = response.read(MAX_RESPONSE_SIZE + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise EKeyError("连接 QQ 音乐取钥接口失败，请检查网络后重试。") from exc
    if len(body) > MAX_RESPONSE_SIZE:
        raise EKeyError("QQ 音乐取钥接口返回了异常数据。")
    try:
        response = json.loads(body.decode("utf-8"))
        request_data = response["req_1"]
        data = request_data["data"]
        item = data["midurlinfo"][0]
    except (UnicodeError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise EKeyError("QQ 音乐取钥接口返回格式不受支持。") from exc
    request_code = request_data.get("code", 0)
    result_code = item.get("result", data.get("retcode", 0))
    ekey = item.get("ekey")
    if request_code == 0 and result_code == 0 and isinstance(ekey, str) and ekey.strip():
        if not 16 <= len(ekey.strip()) <= 8192:
            raise EKeyError("QQ 音乐返回的 EKey 长度异常。")
        return ekey.strip()
    code = result_code if result_code not in (None, 0) else request_code
    if code == 104003:
        raise EKeyError("当前 QQ 音乐账号没有此歌曲资源的访问权限，请确认会员或购买状态。")
    if code == 104005:
        raise EKeyError("QQ 音乐登录状态已过期或资源不匹配，请在 QQ 音乐中重新登录后重试。")
    raise EKeyError(f"QQ 音乐未返回该文件的 EKey（服务状态：{code}）。")


class EKeyFetcher:
    def __init__(self):
        self._credentials = None

    def fetch(self, mid, filename):
        if self._credentials is None:
            self._credentials = load_credentials()
        return fetch_ekey(mid, filename, self._credentials)
