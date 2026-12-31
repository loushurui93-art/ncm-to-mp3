import os
from pathlib import Path

import imageio_ffmpeg
import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent

PyInstaller.__main__.run(
    [
        str(ROOT / "app.py"),
        "--name=NCM转MP3",
        "--onefile",
        "--windowed",
        "--clean",
        "--noconfirm",
        f"--distpath={ROOT}",
        f"--workpath={ROOT / '.build'}",
        f"--specpath={ROOT / '.build'}",
        f"--icon={ROOT / 'app.ico'}",
        f"--add-binary={imageio_ffmpeg.get_ffmpeg_exe()}{os.pathsep}.",
        f"--add-data={ROOT / 'app.ico'}{os.pathsep}.",
        f"--add-data={ROOT / 'QMC_LICENSE.txt'}{os.pathsep}.",
        f"--add-data={ROOT / 'QMUNLOCK_LICENSE.txt'}{os.pathsep}.",
        "--collect-all=tkinterdnd2",
        "--hidden-import=Crypto.Cipher.AES",
        "--hidden-import=mutagen.mp3",
    ]
)
