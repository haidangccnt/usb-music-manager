"""Đọc / giải nén từng file trong ZIP, RAR, 7Z... qua 7-Zip (chỉ đọc, không sửa file nén)."""
from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .paths import find_7z

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class ArchiveError(Exception):
    pass


class PasswordRequired(ArchiveError):
    pass


class WrongPassword(ArchiveError):
    pass


class Cancelled(Exception):
    pass


@dataclass
class Entry:
    path: str
    size: int
    stamp: str
    encrypted: bool


def _run(args: list[str], cancel=None):
    exe = find_7z()
    if exe is None:
        raise ArchiveError("Không tìm thấy 7z.exe (thư mục tools\\7zip).")
    proc = subprocess.Popen([str(exe), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
    while True:
        try:
            out, err = proc.communicate(timeout=0.25)
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                proc.kill()
                proc.communicate()
                raise Cancelled()
    return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def _pw(password):
    return [f"-p{password}"] if password else []


def _check_pw(text: str, password):
    low = text.lower()
    if any(k in low for k in ("wrong password", "cannot open encrypted archive", "enter password")):
        if password:
            raise WrongPassword("Mật khẩu không đúng.")
        raise PasswordRequired("File nén cần mật khẩu.")


def _tail(text: str) -> str:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    errs = [l for l in lines if "error" in l.lower() or "cannot" in l.lower() or "unsupported" in l.lower()]
    return " | ".join((errs or lines)[-3:])[:300]


def list_entries(path, password=None, cancel=None) -> tuple[list[Entry], bool]:
    rc, out, err = _run(["l", "-slt", "-ba", "-bd", "-sccUTF-8", "-y", *_pw(password), str(path)], cancel)
    text = out + "\n" + err
    blocks, cur = [], {}
    for line in out.splitlines():
        if not line.strip():
            if cur:
                blocks.append(cur)
                cur = {}
            continue
        k, sep, v = line.partition(" = ")
        if sep:
            cur[k] = v
    if cur:
        blocks.append(cur)
    if rc >= 2 and not blocks:
        _check_pw(text, password)
        raise ArchiveError("Không đọc được file nén (file lỗi hoặc không hỗ trợ): " + _tail(text))
    entries, enc = [], False
    for b in blocks:
        if b.get("Folder") == "+" or b.get("Attributes", "").startswith("D"):
            continue
        if "Path" not in b:
            continue
        e = b.get("Encrypted") == "+"
        enc = enc or e
        size = int(b.get("Size") or 0)
        entries.append(Entry(b["Path"], size, f"{size}|{b.get('Modified', '')}", e))
    return entries, enc


def _listfile(names: list[str]) -> str:
    fd, p = tempfile.mkstemp(suffix=".lst", dir=str(_tmp_for_lists()))
    with os.fdopen(fd, "wb") as f:
        f.write(("\n".join(names) + "\n").encode("utf-8"))
    return p


def _tmp_for_lists() -> Path:
    from .paths import tmp_dir
    return tmp_dir()


def verify_password(path, password, entry_name: str, cancel=None):
    """Thử giải mã một file để biết mật khẩu đúng hay sai."""
    lf = _listfile([entry_name])
    try:
        rc, out, err = _run(["t", "-bd", "-y", "-spd", "-scsUTF-8", "-sccUTF-8", *_pw(password), str(path), "@" + lf], cancel)
    finally:
        try:
            os.unlink(lf)
        except OSError:
            pass
    if rc >= 2:
        _check_pw(out + err, password)
        if "crc" in (out + err).lower() or "data error" in (out + err).lower():
            raise WrongPassword("Mật khẩu không đúng.")
        raise ArchiveError("Không kiểm tra được file nén: " + _tail(out + err))


def _extract_once(path, names, outdir: Path, password, cancel):
    lf = _listfile(names)
    try:
        return _run(["x", "-bd", "-y", "-spd", "-scsUTF-8", "-sccUTF-8", f"-o{outdir}", *_pw(password),
                     str(path), "@" + lf], cancel)
    finally:
        try:
            os.unlink(lf)
        except OSError:
            pass


def extract(path, names: list[str], outdir: Path, password=None, cancel=None) -> dict[str, str | None]:
    """Giải nén đúng các file `names` vào outdir (giữ cấu trúc con).
    Trả về {tên: None nếu OK, hoặc chuỗi lỗi}."""
    outdir.mkdir(parents=True, exist_ok=True)
    result: dict[str, str | None] = {}
    rc, out, err = _extract_once(path, names, outdir, password, cancel)
    text = out + "\n" + err
    if rc >= 2:
        _check_pw(text, password)
        if len(names) > 1:  # tách riêng từng file để biết file nào lỗi
            for n in names:
                result.update(extract(path, [n], outdir, password, cancel))
            return result
        p = outdir / names[0]
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
        return {names[0]: "Lỗi khi giải nén (file nén bị hỏng?): " + _tail(text)}
    for n in names:
        result[n] = None if (outdir / n).is_file() else "Không tìm thấy file trong file nén."
    return result
