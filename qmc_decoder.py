"""QMC decoder adapted from music-geshizhuanhuan (MIT); see QMC_LICENSE.txt."""

import base64
import math
import sqlite3
import struct
from dataclasses import dataclass
from pathlib import Path

V1_STATIC_KEY = bytes([
    0xC3, 0x4A, 0xD6, 0xCA, 0x90, 0x67, 0xF7, 0x52, 0xD8, 0xA1, 0x66, 0x62, 0x9F, 0x5B, 0x09, 0x00,
    0xC3, 0x5E, 0x95, 0x23, 0x9F, 0x13, 0x11, 0x7E, 0xD8, 0x92, 0x3F, 0xBC, 0x90, 0xBB, 0x74, 0x0E,
    0xC3, 0x47, 0x74, 0x3D, 0x90, 0xAA, 0x3F, 0x51, 0xD8, 0xF4, 0x11, 0x84, 0x9F, 0xDE, 0x95, 0x1D,
    0xC3, 0xC6, 0x09, 0xD5, 0x9F, 0xFA, 0x66, 0xF9, 0xD8, 0xF0, 0xF7, 0xA0, 0x90, 0xA1, 0xD6, 0xF3,
    0xC3, 0xF3, 0xD6, 0xA1, 0x90, 0xA0, 0xF7, 0xF0, 0xD8, 0xF9, 0x66, 0xFA, 0x9F, 0xD5, 0x09, 0xC6,
    0xC3, 0x1D, 0x95, 0xDE, 0x9F, 0x84, 0x11, 0xF4, 0xD8, 0x51, 0x3F, 0xAA, 0x90, 0x3D, 0x74, 0x47,
    0xC3, 0x0E, 0x74, 0xBB, 0x90, 0xBC, 0x3F, 0x92, 0xD8, 0x7E, 0x11, 0x13, 0x9F, 0x23, 0x95, 0x5E,
    0xC3, 0x00, 0x09, 0x5B, 0x9F, 0x62, 0x66, 0xA1, 0xD8, 0x52, 0xF7, 0x67, 0x90, 0xCA, 0xD6, 0x4A,
])

V1_EXTENSIONS = {
    ".tkm", ".bkcmp3", ".bkcm4a", ".bkcflac", ".bkcwav", ".bkcape", ".bkcogg", ".bkcwma",
    ".666c6163", ".6d7033", ".6f6767", ".6d3461", ".776176",
}
V2_EXTENSIONS = {
    ".mflac", ".mflac0", ".mflac1", ".mflach", ".mgg", ".mgg0", ".mgg1", ".mgg2", ".mgg3",
    ".mggl", ".mgalaxy", ".mmp4", ".qmc", ".qmcflac", ".qmcogg", ".qmc0", ".qmc2", ".qmc3",
    ".qmc4", ".qmc6", ".qmc8",
}
QQ_EXTENSIONS = V1_EXTENSIONS | V2_EXTENSIONS
MAX_EKEY_LENGTH = 0x500
MUSICEX_BLOCK = 0xC0


class QmcError(Exception):
    pass


class QmcKeyError(QmcError):
    pass


@dataclass
class Footer:
    size: int
    ekey: str | None
    kind: str
    resource_id: str | None = None
    mid: str | None = None
    media_filename: str | None = None


def sniff_container(header):
    if header.startswith(b"fLaC"):
        return "flac"
    if header.startswith(b"OggS"):
        return "ogg"
    if header.startswith(b"ID3") or (
        len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0
    ):
        return "mp3"
    if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        return "wav"
    if len(header) >= 8 and header[4:8] == b"ftyp":
        return "m4a"
    return "bin"


def _is_base64_text(value):
    return bool(value) and all(
        byte in b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="
        for byte in value
    )


def _read_utf16le(data):
    output = []
    for index in range(0, len(data) - 1, 2):
        low, high = data[index], data[index + 1]
        if low == 0 and high == 0:
            break
        if high == 0 and 0 < low < 128:
            output.append(chr(low))
        else:
            break
    return "".join(output)


def parse_footer(tail):
    if len(tail) < 8:
        return None
    if tail.endswith(b"STag"):
        body = tail[:-4]
        payload, size_bytes = body[:-4], body[-4:]
        payload_length = int.from_bytes(size_bytes, "big")
        if len(payload) < payload_length:
            raise QmcError("STag 长度不一致")
        parts = payload[len(payload) - payload_length:].decode("utf-8", "replace").split(",")
        if len(parts) != 3 or parts[1] != "2" or not parts[0].isdigit():
            raise QmcError("STag 内容非法")
        return Footer(payload_length + 8, None, "STag", resource_id=parts[0], mid=parts[2])
    if tail.endswith(b"QTag"):
        body = tail[:-4]
        payload, size_bytes = body[:-4], body[-4:]
        payload_length = int.from_bytes(size_bytes, "big")
        if len(payload) < payload_length:
            raise QmcError("QTag 长度不一致")
        parts = payload[len(payload) - payload_length:].decode("utf-8", "replace").split(",")
        if len(parts) != 3 or parts[2] != "2" or not parts[1].isdigit():
            raise QmcError("QTag 内容非法")
        if not _is_base64_text(parts[0].encode("latin-1")):
            raise QmcError("QTag EKey 非法")
        return Footer(payload_length + 8, parts[0], "QTag", resource_id=parts[1])
    if tail.endswith(b"musicex\x00"):
        payload = tail[:-8]
        if len(payload) < 12 or int.from_bytes(payload[-4:], "little") != 1:
            raise QmcError("MusicEx 版本不支持或数据不完整")
        data = payload[:-4]
        payload_length = int.from_bytes(data[-4:], "little")
        if payload_length != MUSICEX_BLOCK:
            raise QmcError("MusicEx 长度非法")
        inner_source = data[:-4]
        inner = inner_source[len(inner_source) - (payload_length - 0x10):]
        return Footer(
            MUSICEX_BLOCK,
            None,
            "MusicEx",
            mid=_read_utf16le(inner[12:72]),
            media_filename=_read_utf16le(inner[72:172]),
        )
    payload, size_bytes = tail[:-4], tail[-4:]
    payload_length = int.from_bytes(size_bytes, "little")
    if payload_length > MAX_EKEY_LENGTH:
        return None
    if len(payload) < payload_length:
        raise QmcError("QMC 尾部长度不一致")
    ekey_bytes = payload[len(payload) - payload_length:]
    zero = ekey_bytes.find(b"\x00")
    if zero >= 0:
        ekey_bytes = ekey_bytes[:zero]
    if not _is_base64_text(ekey_bytes):
        raise QmcError("QMC EKey 非法")
    return Footer(payload_length + 4, ekey_bytes.decode("latin-1"), "PcV1Legacy")


def lookup_ekey(db_path, *names):
    candidates = [Path(str(name)).name for name in names if name]
    candidates += [str(name) for name in names if name]
    tables = (
        ("audio_file_ekey_table", "file_path", "ekey"),
        ("EKeyFileInfo", "filePath", "eKey"),
        ("p2p_cache_info_table", "file_id", "ekey"),
    )
    try:
        connection = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise QmcKeyError(f"无法读取 QQ 音乐密钥库：{exc}") from exc
    try:
        available = {
            row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        for table, path_column, key_column in tables:
            if table not in available:
                continue
            for path, ekey in connection.execute(f"SELECT {path_column}, {key_column} FROM {table}"):
                if path is None or ekey is None:
                    continue
                path_text = str(path)
                if Path(path_text).name in candidates or any(
                    len(candidate) >= 8 and candidate in path_text for candidate in candidates
                ):
                    return str(ekey).strip()
    except sqlite3.Error as exc:
        raise QmcKeyError(f"密钥库结构无法读取：{exc}") from exc
    finally:
        connection.close()
    return None


def _xor_stream(data, key_stream):
    if not data:
        return b""
    return (int.from_bytes(data, "little") ^ int.from_bytes(key_stream, "little")).to_bytes(
        len(data), "little"
    )


def qmc1_transform(data, key, offset_start=0):
    output = bytearray(data)
    position = offset_start
    index = 0
    while index < len(output):
        if position <= 0x7FFF:
            take = min(0x8000 - position, len(output) - index)
            phase = position % 128
        else:
            remainder = position % 0x7FFF
            take = min(0x7FFF - remainder, len(output) - index)
            phase = remainder % 128
        base = key if phase == 0 else key[phase:] + key[:phase]
        key_stream = (base * ((take + len(key) - 1) // len(key)))[:take]
        output[index:index + take] = _xor_stream(bytes(output[index:index + take]), key_stream)
        index += take
        position += take
    return bytes(output)


TEA_DELTA = 0x9E3779B9
TEA_ROUNDS = 16
EKEY_V2_PREFIX = base64.b64encode(b"QQMusic EncV2,Key:")
EKEY_V2_KEY1 = b"386ZJY!@#*$%^&)("
EKEY_V2_KEY2 = b"**#!(#$%&^a1cZ,T"


def _tea_mix(value, subtotal, key1, key2):
    left = ((value << 4) & 0xFFFFFFFF) + key1
    right = (value >> 5) + key2
    middle = (subtotal + value) & 0xFFFFFFFF
    return (left ^ middle ^ right) & 0xFFFFFFFF


def _tea_decrypt_block(block, key_words):
    high = (block >> 32) & 0xFFFFFFFF
    low = block & 0xFFFFFFFF
    subtotal = (TEA_DELTA * TEA_ROUNDS) & 0xFFFFFFFF
    for _ in range(TEA_ROUNDS):
        low = (low - _tea_mix(high, subtotal, key_words[2], key_words[3])) & 0xFFFFFFFF
        high = (high - _tea_mix(low, subtotal, key_words[0], key_words[1])) & 0xFFFFFFFF
        subtotal = (subtotal - TEA_DELTA) & 0xFFFFFFFF
    return (high << 32) | low


def tea_cbc_decrypt(ciphertext, key16):
    words = struct.unpack(">IIII", key16)
    if len(ciphertext) % 8 or len(ciphertext) < 10:
        raise ValueError("TEA 密文长度非法")
    previous = 0
    current = 0
    plain = bytearray()
    for index in range(0, len(ciphertext), 8):
        block = int.from_bytes(ciphertext[index:index + 8], "big")
        next_value = _tea_decrypt_block((block ^ current) & 0xFFFFFFFFFFFFFFFF, words)
        plain += ((next_value ^ previous) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "big")
        previous = block
        current = next_value
    body_start = 1 + (plain[0] & 7) + 2
    body_end = len(ciphertext) - 7
    if any(plain[body_end:]):
        raise ValueError("TEA 尾部校验失败")
    return bytes(plain[body_start:body_end])


def _f32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def _simple_key():
    output = bytearray()
    for index in range(8):
        value = abs(math.tan(_f32(106.0 + _f32(index * _f32(0.1)))))
        output.append(max(0, min(int(_f32(_f32(value) * 100.0)), 255)))
    return bytes(output)


SIMPLE_KEY = _simple_key()


def _ekey_v1(ekey):
    decoded = base64.b64decode(ekey)
    if len(decoded) < 8:
        raise ValueError("EKey 解码后不足 8 字节")
    header, cipher = decoded[:8], decoded[8:]
    tea_key = bytearray()
    for simple, header_byte in zip(SIMPLE_KEY, header):
        tea_key += bytes((simple, header_byte))
    return header + tea_cbc_decrypt(cipher, bytes(tea_key))


def derive_master_key(ekey):
    if ekey.startswith(EKEY_V2_PREFIX):
        payload = base64.b64decode(ekey[len(EKEY_V2_PREFIX):])
        payload = tea_cbc_decrypt(payload, EKEY_V2_KEY1)
        payload = tea_cbc_decrypt(payload, EKEY_V2_KEY2)
        zero = payload.find(b"\x00")
        return _ekey_v1(payload if zero < 0 else payload[:zero])
    return _ekey_v1(ekey)


def compress_key(long_key):
    if not long_key:
        raise ValueError("QMC 主密钥为空")
    output = bytearray(128)
    for index in range(128):
        key_index = (index * index + 71214) % len(long_key)
        shift = (key_index + 4) % 8
        output[index] = (
            (long_key[key_index] << shift) | (long_key[key_index] >> shift)
        ) & 0xFF
    return bytes(output)


def qmc2_hash(key):
    result = 1
    for value in key:
        if value == 0:
            continue
        next_value = (result * value) & 0xFFFFFFFF
        if next_value == 0 or next_value <= result:
            break
        result = next_value
    return float(result)


def segment_key(segment_id, seed, key_hash):
    if seed == 0:
        return 0
    denominator = ((segment_id + 1) * seed) & 0xFFFFFFFFFFFFFFFF
    return int(key_hash / float(denominator) * 100.0)


class MapStream:
    def __init__(self, master_key):
        self.key = compress_key(master_key)

    def decrypt(self, data):
        return qmc1_transform(data, self.key)


class Rc4Stream:
    def __init__(self, master_key):
        self.key = bytes(master_key)
        self.length = len(self.key)
        self.state = [index & 0xFF for index in range(self.length)]
        swap = 0
        for index in range(self.length):
            swap = (swap + self.state[index] + self.key[index]) % self.length
            self.state[index], self.state[swap] = self.state[swap], self.state[index]
        self.index = 0
        self.swap = 0
        self.hash = qmc2_hash(self.key)
        self.key_stream = bytes(self._next_byte() for _ in range(0x1400 + 512))

    def _next_byte(self):
        self.index = (self.index + 1) % self.length
        self.swap = (self.swap + self.state[self.index]) % self.length
        self.state[self.index], self.state[self.swap] = self.state[self.swap], self.state[self.index]
        return self.state[(self.state[self.index] + self.state[self.swap]) % self.length]

    def decrypt(self, data):
        output = bytearray(data)
        position = 0
        start = 0
        if position < 0x80:
            take = min(0x80, len(output))
            for index in range(take):
                seed = self.key[position % self.length]
                output[index] ^= self.key[segment_key(position, seed, self.hash) % self.length]
                position += 1
            start += take
        while start < len(output):
            segment_id = position // 0x1400
            block_offset = position % 0x1400
            seed = self.key[segment_id % self.length]
            skip = segment_key(segment_id, seed, self.hash) & 0x1FF
            take = min(0x1400 - block_offset, len(output) - start)
            stream = self.key_stream[skip + block_offset:skip + block_offset + take]
            output[start:start + take] = _xor_stream(bytes(output[start:start + take]), stream)
            start += take
            position += take
        return bytes(output)


def make_qmc2_stream(master_key):
    if not master_key:
        raise QmcError("QMC 主密钥为空")
    return MapStream(master_key) if len(master_key) <= 300 else Rc4Stream(master_key)


def decrypt_qmc(path, ekey=None, ekey_db=None, ekey_fetcher=None, key_store=None):
    path = Path(path)
    data = path.read_bytes()
    if not data:
        raise QmcError("QQ 音乐文件为空")
    extension = path.suffix.lower()
    if extension in V1_EXTENSIONS:
        payload = qmc1_transform(data, V1_STATIC_KEY)
        container = sniff_container(payload[:64])
        if container == "bin":
            raise QmcError("解密后不是可识别的音频，文件可能已损坏")
        return payload, container, "qmc-v1"
    try:
        footer = parse_footer(data[-1024:])
    except QmcError:
        footer = None
    if footer is None:
        header = qmc1_transform(data[:64], V1_STATIC_KEY)
        if sniff_container(header) != "bin":
            payload = qmc1_transform(data, V1_STATIC_KEY)
            return payload, sniff_container(payload[:64]), "qmc-v1"
        raise QmcError("未找到有效的 QMC 尾部信息，文件可能损坏或使用了新加密方式")
    selected_ekey = footer.ekey or (ekey.strip() if ekey else None)
    selected_from_store = False
    if not selected_ekey and ekey_db:
        selected_ekey = lookup_ekey(
            ekey_db, path.name, footer.mid, footer.media_filename, footer.resource_id
        )
    if not selected_ekey and key_store:
        selected_ekey = key_store.lookup(path)
        selected_from_store = bool(selected_ekey)
    if not selected_ekey and ekey_fetcher and footer.kind == "MusicEx":
        filename = footer.media_filename or ""
        if not Path(filename).suffix:
            filename += path.suffix.lower()
        selected_ekey = ekey_fetcher.fetch(footer.mid, filename)
    if not selected_ekey:
        raise QmcKeyError(
            f"{footer.kind} 文件没有内嵌密钥，且当前封装不支持自动取钥。"
        )
    try:
        master_key = derive_master_key(selected_ekey.encode("latin-1").strip())
        payload = make_qmc2_stream(master_key).decrypt(data[:len(data) - footer.size])
    except (ValueError, IndexError, ZeroDivisionError) as exc:
        raise QmcError(f"EKey 无法解密此文件：{exc}") from exc
    container = sniff_container(payload[:64])
    if container == "bin":
        raise QmcError("解密后不是可识别的音频，EKey 可能不匹配或文件已损坏")
    if key_store and not footer.ekey and not selected_from_store:
        key_store.save(
            path,
            selected_ekey,
            mid=footer.mid,
            media_filename=footer.media_filename,
        )
    return payload, container, f"qmc-v2:{footer.kind}"
