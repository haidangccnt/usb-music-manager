"""Cấp file thật cho từng bài (thư mục: dùng thẳng file gốc; file nén: giải nén ra thư mục tạm)."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from . import archive
from .archive import ArchiveError, Cancelled


class Batch:
    def __init__(self):
        self.paths: dict[int, Path] = {}
        self.errors: dict[int, str] = {}
        self.dirs: list[Path] = []

    def cleanup(self):
        for d in self.dirs:
            shutil.rmtree(d, ignore_errors=True)
        self.dirs.clear()


class Provider:
    def __init__(self, tmp_root: Path, passwords: dict | None = None):
        self.tmp_root = Path(tmp_root)
        self.passwords = passwords if passwords is not None else {}

    def materialize(self, tracks, cancel=None) -> Batch:
        batch = Batch()
        groups: dict[int, list] = {}
        for t in tracks:
            if t.id in batch.paths or t.id in batch.errors:
                continue
            if t.skind == "folder":
                p = Path(t.spath) / t.inner
                if p.is_file():
                    batch.paths[t.id] = p
                else:
                    batch.errors[t.id] = "File nguồn không còn tồn tại hoặc đã bị di chuyển."
            else:
                groups.setdefault(t.source_id, []).append(t)
        for sid, ts in groups.items():
            apath = Path(ts[0].spath)
            if not apath.exists():
                for t in ts:
                    batch.errors[t.id] = "File nén nguồn không còn tồn tại hoặc đã bị di chuyển."
                continue
            outdir = Path(tempfile.mkdtemp(dir=str(self.tmp_root), prefix="b_"))
            batch.dirs.append(outdir)
            names = list(dict.fromkeys(t.inner for t in ts))
            try:
                res = archive.extract(apath, names, outdir, self.passwords.get(sid), cancel)
            except Cancelled:
                batch.cleanup()
                raise
            except ArchiveError as e:
                for t in ts:
                    batch.errors[t.id] = str(e)
                continue
            for t in ts:
                err = res.get(t.inner)
                if err:
                    batch.errors[t.id] = err
                else:
                    batch.paths[t.id] = outdir / t.inner
        return batch
