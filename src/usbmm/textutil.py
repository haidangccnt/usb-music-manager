from __future__ import annotations

import re
import unicodedata


def strip_diacritics(s: str) -> str:
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    d = unicodedata.normalize("NFD", s)
    return unicodedata.normalize("NFC", "".join(c for c in d if unicodedata.category(c) != "Mn"))


def norm(s: str) -> str:
    """Chuẩn hóa để tìm kiếm: chữ thường, bỏ dấu tiếng Việt."""
    return re.sub(r"\s+", " ", strip_diacritics(s).lower()).strip()


_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def sanitize_filename(s: str, max_len: int = 80, ascii_names: bool = False) -> str:
    s = unicodedata.normalize("NFC", s or "")
    if ascii_names:
        s = strip_diacritics(s)
    out = []
    for ch in s:
        if ord(ch) < 32:
            continue
        if ch in "/\\|":
            out.append("-")
        elif ch == ":":
            out.append(" -")
        elif ch == '"':
            out.append("'")
        elif ch in "<>?*":
            continue
        else:
            out.append(ch)
    s = re.sub(r"\s+", " ", "".join(out)).strip(" .")
    if len(s) > max_len:
        s = s[:max_len].rstrip(" .")
    if not s:
        s = "Khong ten"
    if s.split(".")[0].upper() in _RESERVED:
        s = "_" + s
    return s


def natural_key(s: str):
    """Khóa sắp xếp tự nhiên như Explorer: 'Bài 2' đứng trước 'Bài 10'."""
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", norm(s))]


def fmt_duration(sec: float) -> str:
    sec = int(round(sec or 0))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_size(n: int) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{int(n)} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return ""
