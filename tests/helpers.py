import math
import struct
import subprocess
import wave
from pathlib import Path

SEVENZ = r"C:\Program Files\7-Zip\7z.exe"


def make_wav(path: Path, seconds=1.0, freq=440, title=None, artist=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    rate = 8000
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        n = int(rate * seconds)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / rate))) for i in range(n)))
    if title or artist:
        from mutagen.wave import WAVE
        from mutagen.id3 import TIT2, TPE1
        m = WAVE(str(path))
        m.add_tags()
        if title:
            m.tags.add(TIT2(encoding=3, text=title))
        if artist:
            m.tags.add(TPE1(encoding=3, text=artist))
        m.save()


def make_archive(out: Path, src_dir: Path, password=None, header_enc=False, kind="7z"):
    args = [SEVENZ, "a", f"-t{kind}", "-bd", "-y", str(out), str(src_dir) + "\\*"]
    if password:
        args.append(f"-p{password}")
        if header_enc and kind == "7z":
            args.append("-mhe=on")
    subprocess.run(args, check=True, capture_output=True)
