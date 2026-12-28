from __future__ import annotations

import mutagen


def _first(tags, *keys) -> str:
    for k in keys:
        try:
            v = tags.get(k)
        except Exception:
            v = None
        if v is None:
            continue
        if isinstance(v, (list, tuple)):
            v = v[0] if v else ""
        s = str(getattr(v, "value", v)).strip()
        if s:
            return s
    return ""


def read_tags(path) -> dict:
    out = {"title": "", "artist": "", "album": "", "duration": 0.0, "codec": ""}
    f = None
    try:
        f = mutagen.File(str(path), easy=True)
    except Exception:
        f = None
    if f is None:
        try:
            f = mutagen.File(str(path))
        except Exception:
            f = None
    if f is None:
        return out
    try:
        out["duration"] = float(getattr(f.info, "length", 0.0) or 0.0)
        out["codec"] = str(getattr(f.info, "codec", "") or "").lower()
    except Exception:
        pass
    tags = getattr(f, "tags", None)
    if tags is not None:
        out["title"] = _first(tags, "title", "Title", "TIT2", "\xa9nam")
        out["artist"] = _first(tags, "artist", "Author", "TPE1", "\xa9ART", "albumartist")
        out["album"] = _first(tags, "album", "WM/AlbumTitle", "TALB", "\xa9alb")
    return out
