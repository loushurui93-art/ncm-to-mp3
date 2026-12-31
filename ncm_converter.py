import argparse
import base64
import binascii
import json
import os
import subprocess
import sys
import tempfile
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from mutagen.id3 import APIC, ID3, ID3NoHeaderError, TALB, TIT2, TPE1
from mutagen.mp3 import MP3
import mutagen

from qmc_decoder import QQ_EXTENSIONS, decrypt_qmc

CORE_KEY = b"hzHRAmso5kInbaxW"
META_KEY = b"#14ljk_!\\]&0U<'("
METADATA_PREFIX = b"163 key(Don't modify):"
GENERAL_AUDIO_EXTENSIONS = {".flac", ".wav", ".m4a", ".ogg"}
SUPPORTED_EXTENSIONS = {".ncm"} | GENERAL_AUDIO_EXTENSIONS | QQ_EXTENSIONS


class NcmError(Exception):
    pass


@dataclass
class ConversionResult:
    output: str
    duration: float
    bitrate: int
    transcoded: bool


def _read_exact(stream, length, label):
    data = stream.read(length)
    if len(data) != length:
        raise NcmError(f"{label}不完整，文件可能已损坏")
    return data


def _read_u32(stream, label):
    data = _read_exact(stream, 4, label)
    return int.from_bytes(data, "little")


def _decrypt_aes(data, key):
    return unpad(AES.new(key, AES.MODE_ECB).decrypt(data), AES.block_size)


def _parse_metadata(encrypted):
    transformed = bytes(value ^ 0x63 for value in encrypted)
    if not transformed.startswith(METADATA_PREFIX):
        raise ValueError("未知元数据头")
    decoded = base64.b64decode(transformed[len(METADATA_PREFIX):])
    plain = _decrypt_aes(decoded, META_KEY)
    json_start = plain.find(b"{")
    if json_start < 0:
        raise ValueError("元数据中没有 JSON")
    metadata = json.loads(plain[json_start:].decode("utf-8", errors="replace"))
    if "mainMusic" in metadata:
        metadata = metadata["mainMusic"]
    return metadata if isinstance(metadata, dict) else {}


def _parse_header(stream, file_size):
    if _read_exact(stream, 8, "文件头") != b"CTENFDAM":
        raise NcmError("不是有效的 NCM 文件")
    _read_exact(stream, 2, "格式标记")
    key_length = _read_u32(stream, "密钥长度")
    if key_length == 0 or key_length % 16 or key_length > file_size - stream.tell():
        raise NcmError("密钥长度异常，暂不支持此 NCM 变体")
    encrypted_key = bytes(
        value ^ 0x64 for value in _read_exact(stream, key_length, "音频密钥")
    )
    try:
        key_data = _decrypt_aes(encrypted_key, CORE_KEY)
    except ValueError as exc:
        raise NcmError("音频密钥解析失败，文件可能已损坏") from exc
    if not key_data.startswith(b"neteasecloudmusic"):
        raise NcmError("音频密钥格式异常，暂不支持此 NCM 变体")
    key = key_data[len(b"neteasecloudmusic"):]
    if not key:
        raise NcmError("音频密钥为空")

    metadata_length = _read_u32(stream, "元数据长度")
    if metadata_length > file_size - stream.tell():
        raise NcmError("元数据长度异常")
    encrypted_metadata = _read_exact(stream, metadata_length, "元数据")
    metadata = {}
    if encrypted_metadata:
        try:
            metadata = _parse_metadata(encrypted_metadata)
        except (ValueError, binascii.Error, json.JSONDecodeError, UnicodeError):
            metadata = {}

    _read_exact(stream, 4, "校验字段")
    _read_exact(stream, 1, "封面版本")
    cover_frame_length = _read_u32(stream, "封面帧长度")
    cover_length = _read_u32(stream, "封面长度")
    if cover_length > cover_frame_length or cover_frame_length > file_size - stream.tell():
        raise NcmError("封面长度异常，文件可能已损坏")
    cover = _read_exact(stream, cover_length, "封面")
    _read_exact(stream, cover_frame_length - cover_length, "封面填充")
    return key, metadata, cover


def _make_keystream(key):
    box = list(range(256))
    swap_index = 0
    for index in range(256):
        swap_index = (swap_index + box[index] + key[index % len(key)]) & 0xFF
        box[index], box[swap_index] = box[swap_index], box[index]
    values = []
    for offset in range(256):
        index = (offset + 1) & 0xFF
        values.append(box[(box[index] + box[(box[index] + index) & 0xFF]) & 0xFF])
    return bytes(values)


def _decrypt_audio(stream, output, key):
    keystream = _make_keystream(key)
    offset = 0
    while True:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        start = offset & 0xFF
        pattern = keystream[start:] + keystream[:start]
        repeated = (pattern * ((len(chunk) + 255) // 256))[:len(chunk)]
        output.write(bytes(value ^ mask for value, mask in zip(chunk, repeated)))
        offset += len(chunk)
    if offset == 0:
        raise NcmError("文件中没有音频数据")


def _detect_audio(path):
    with path.open("rb") as stream:
        header = stream.read(16)
    if header.startswith(b"ID3") or (
        len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0
    ):
        return ".mp3"
    if header.startswith(b"fLaC"):
        return ".flac"
    if len(header) >= 8 and header[4:8] == b"ftyp":
        return ".m4a"
    if header.startswith(b"OggS"):
        return ".ogg"
    if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        return ".wav"
    raise NcmError("解出的音频格式无法识别，文件可能已损坏或使用了新加密方式")


def _find_ffmpeg():
    if getattr(sys, "_MEIPASS", None):
        bundled = Path(sys._MEIPASS) / "ffmpeg.exe"
        if bundled.exists():
            return str(bundled)
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        import shutil

        return shutil.which("ffmpeg")


def _transcode(source, destination):
    ffmpeg = _find_ffmpeg()
    if not ffmpeg:
        raise NcmError("该文件需要转码，但程序中未找到 FFmpeg")
    startup_info = None
    creation_flags = 0
    if os.name == "nt":
        startup_info = subprocess.STARTUPINFO()
        startup_info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        creation_flags = subprocess.CREATE_NO_WINDOW
    result = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-map",
            "a:0",
            "-map_metadata",
            "0",
            "-vn",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "320k",
            "-f",
            "mp3",
            str(destination),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        startupinfo=startup_info,
        creationflags=creation_flags,
    )
    if result.returncode:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise NcmError(f"MP3 转码失败：{message or '未知错误'}")


def _valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and "�" not in value


def _apply_tags(path, metadata, cover):
    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    changed = False
    fields = (
        ("musicName", TIT2),
        ("album", TALB),
    )
    for key, frame_type in fields:
        value = metadata.get(key)
        if _valid_text(value):
            tags.delall(frame_type.__name__)
            tags.add(frame_type(encoding=3, text=value))
            changed = True
    artists = metadata.get("artist")
    if isinstance(artists, list):
        names = [item[0] for item in artists if isinstance(item, list) and item and _valid_text(item[0])]
        if names:
            tags.delall("TPE1")
            tags.add(TPE1(encoding=3, text="/".join(names)))
            changed = True
    if cover:
        mime = "image/png" if cover.startswith(b"\x89PNG") else "image/jpeg"
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=cover))
        changed = True
    if changed:
        tags.save(path, v2_version=3)


def _validate_mp3(path, metadata):
    try:
        audio = MP3(path)
    except Exception as exc:
        raise NcmError("生成的 MP3 无法读取，源文件可能已损坏") from exc
    duration = float(audio.info.length)
    if duration <= 0:
        raise NcmError("生成的 MP3 时长无效")
    expected = metadata.get("duration")
    try:
        expected_seconds = float(expected) / 1000
    except (TypeError, ValueError):
        expected_seconds = 0
    if expected_seconds > 0 and abs(duration - expected_seconds) > max(2, expected_seconds * 0.02):
        raise NcmError(
            f"音频不完整：实际 {duration:.1f} 秒，记录为 {expected_seconds:.1f} 秒"
        )
    return duration, int(round(audio.info.bitrate / 1000))


def _unique_destination(output_dir, source):
    base = source.stem
    candidate = output_dir / f"{base}.mp3"
    index = 1
    while candidate.exists():
        candidate = output_dir / f"{base} ({index}).mp3"
        index += 1
    return candidate


def convert_ncm(source, output_dir):
    source = Path(source).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise NcmError("文件不存在")
    if source.suffix.lower() != ".ncm":
        raise NcmError("请选择 .ncm 文件")
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = _unique_destination(output_dir, source)
    payload_path = None
    mp3_temp_path = None
    final_path = None
    try:
        with source.open("rb") as stream:
            key, metadata, cover = _parse_header(stream, source.stat().st_size)
            with tempfile.NamedTemporaryFile(
                mode="wb", prefix=".ncm_", suffix=".audio", dir=output_dir, delete=False
            ) as payload:
                payload_path = Path(payload.name)
                _decrypt_audio(stream, payload, key)
        payload_type = _detect_audio(payload_path)
        if payload_type == ".mp3":
            mp3_temp_path = payload_path
            payload_path = None
            transcoded = False
        else:
            mp3_temp_path = output_dir / f".{uuid.uuid4().hex}.mp3"
            _transcode(payload_path, mp3_temp_path)
            transcoded = True
        _apply_tags(mp3_temp_path, metadata, cover)
        duration, bitrate = _validate_mp3(mp3_temp_path, metadata)
        final_path = _unique_destination(output_dir, source)
        if final_path != destination:
            destination = final_path
        os.replace(mp3_temp_path, destination)
        mp3_temp_path = None
        return ConversionResult(str(destination), duration, bitrate, transcoded)
    finally:
        for temporary in (payload_path, mp3_temp_path):
            if temporary and Path(temporary).exists():
                try:
                    Path(temporary).unlink()
                except OSError:
                    pass


def _media_duration(path):
    try:
        audio = mutagen.File(path)
        if audio is not None and hasattr(audio, "info"):
            return float(audio.info.length)
    except Exception:
        pass
    return 0.0


def convert_audio(source, output_dir):
    source = Path(source).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise NcmError("文件不存在")
    if source.suffix.lower() not in GENERAL_AUDIO_EXTENSIONS:
        raise NcmError("请选择 FLAC、WAV、M4A 或 OGG 音频")
    output_dir.mkdir(parents=True, exist_ok=True)
    expected_duration = _media_duration(source)
    temporary = output_dir / f".{uuid.uuid4().hex}.mp3"
    try:
        _transcode(source, temporary)
        metadata = {"duration": expected_duration * 1000} if expected_duration else {}
        duration, bitrate = _validate_mp3(temporary, metadata)
        destination = _unique_destination(output_dir, source)
        os.replace(temporary, destination)
        temporary = None
        return ConversionResult(str(destination), duration, bitrate, True)
    finally:
        if temporary and temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def convert_qmc(source, output_dir, ekey=None, ekey_db=None, ekey_fetcher=None):
    source = Path(source).expanduser().resolve()
    output_dir = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise NcmError("文件不存在")
    if source.suffix.lower() not in QQ_EXTENSIONS:
        raise NcmError("不是支持的 QQ 音乐加密格式")
    if ekey_fetcher is None:
        from qq_ekey import EKeyFetcher

        ekey_fetcher = EKeyFetcher()
    output_dir.mkdir(parents=True, exist_ok=True)
    payload_path = None
    mp3_temp_path = None
    try:
        payload, container, _source_kind = decrypt_qmc(
            source, ekey=ekey, ekey_db=ekey_db, ekey_fetcher=ekey_fetcher
        )
        payload_path = output_dir / f".{uuid.uuid4().hex}.{container}"
        payload_path.write_bytes(payload)
        expected_duration = _media_duration(payload_path)
        if container == "mp3":
            mp3_temp_path = payload_path
            payload_path = None
            transcoded = False
        else:
            mp3_temp_path = output_dir / f".{uuid.uuid4().hex}.mp3"
            _transcode(payload_path, mp3_temp_path)
            transcoded = True
        metadata = {"duration": expected_duration * 1000} if expected_duration else {}
        duration, bitrate = _validate_mp3(mp3_temp_path, metadata)
        destination = _unique_destination(output_dir, source)
        os.replace(mp3_temp_path, destination)
        mp3_temp_path = None
        return ConversionResult(str(destination), duration, bitrate, transcoded)
    finally:
        for temporary in (payload_path, mp3_temp_path):
            if temporary and temporary.exists():
                try:
                    temporary.unlink()
                except OSError:
                    pass


def convert_to_mp3(source, output_dir, ekey=None, ekey_db=None, ekey_fetcher=None):
    extension = Path(source).suffix.lower()
    if extension == ".ncm":
        return convert_ncm(source, output_dir)
    if extension in GENERAL_AUDIO_EXTENSIONS:
        return convert_audio(source, output_dir)
    if extension in QQ_EXTENSIONS:
        return convert_qmc(
            source, output_dir, ekey=ekey, ekey_db=ekey_db, ekey_fetcher=ekey_fetcher
        )
    supported = "、".join(sorted(GENERAL_AUDIO_EXTENSIONS | {".ncm"} | QQ_EXTENSIONS))
    raise NcmError(f"不支持的文件类型：{extension or '无扩展名'}。支持：{supported}")


def main():
    parser = argparse.ArgumentParser(description="将 NCM、QQ 音乐加密音频及常见音频转换为 MP3")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path.cwd() / "MP3输出")
    parser.add_argument("--ekey", help="QQ 音乐单曲 EKey")
    parser.add_argument("--ekey-db", type=Path, help="QQ 音乐 player_process_db 密钥库")
    arguments = parser.parse_args()
    ekey_fetcher = None
    if any(source.suffix.lower() in QQ_EXTENSIONS for source in arguments.files):
        from qq_ekey import EKeyFetcher

        ekey_fetcher = EKeyFetcher()
    failed = False
    for source in arguments.files:
        try:
            result = convert_to_mp3(
                source,
                arguments.output_dir,
                ekey=arguments.ekey,
                ekey_db=arguments.ekey_db,
                ekey_fetcher=ekey_fetcher,
            )
            print(json.dumps({"status": "converted", "input": str(source), **asdict(result)}, ensure_ascii=False))
        except Exception as exc:
            failed = True
            print(json.dumps({"status": "failed", "input": str(source), "error": str(exc)}, ensure_ascii=False))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
