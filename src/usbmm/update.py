"""Cập nhật nhanh thư mục đã xuất: chỉ chép bài mới, xóa bài đã bỏ, đánh số lại — không xuất lại toàn bộ."""
from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import exporter, manifest
from .archive import Cancelled
from .exporter import ExportAbort, Options, Result, copy_tracks, dest_name


@dataclass
class Plan:
    reuse: list = field(default_factory=list)     # (vị trí trong danh sách, tên file cũ, track)
    new: list = field(default_factory=list)       # (vị trí trong danh sách, track)
    remove: list = field(default_factory=list)    # tên file cũ sẽ bị bỏ
    renames: int = 0                              # số file giữ lại nhưng đổi số thứ tự / tên
    append_only: bool = False                     # chỉ thêm bài vào cuối: thứ tự ghi trên USB vẫn đúng
    new_size: int = 0
    unknown: list = field(default_factory=list)   # file lạ trong thư mục (không do phần mềm tạo): không đụng tới


def plan_update(exportable, root: Path, opts: Options) -> Plan | None:
    """So danh sách mong muốn với danh mục trong thư mục đích. None nếu chưa có danh mục (cần xuất toàn bộ)."""
    folder = root / opts.folder.strip()
    files = manifest.read_manifest(folder)
    if files is None or not folder.is_dir():
        return None
    try:
        sizes = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file()}
    except OSError:
        return None
    avail: dict[str, list] = {}
    claimed_names = set()
    for f in files:
        if sizes.get(f["name"]) == f["size"]:
            avail.setdefault(f["key"], []).append(f["name"])
    plan = Plan()
    for pos, t in enumerate(exportable):
        lst = avail.get(manifest.track_key(t))
        if lst:
            old = lst.pop(0)
            claimed_names.add(old)
            plan.reuse.append((pos, old, t))
        else:
            plan.new.append((pos, t))
            plan.new_size += t.size
    plan.remove = [f["name"] for f in files if f["name"] in sizes and f["name"] not in claimed_names]
    known = {f["name"] for f in files}
    plan.unknown = sorted(n for n in sizes if n not in known and not n.startswith("."))
    # tên mới dự kiến (giả định mọi bài mới đều chép được)
    width = max(3, len(str(len(exportable))))
    final = {pos: dest_name(pos + 1, width, t, opts) for pos, t in enumerate(exportable)}
    plan.renames = sum(1 for pos, old, _t in plan.reuse if final[pos] != old)
    k = len(plan.reuse)
    plan.append_only = (not plan.remove and plan.renames == 0 and
                        [pos for pos, *_ in plan.reuse] == list(range(k)) and
                        [pos for pos, _t in plan.new] == list(range(k, len(exportable))))
    return plan


def load_from_folder(db, root: Path, folder_name: str):
    """Đọc danh mục trong thư mục đích và ghép với thư viện. Trả về (danh sách track theo thứ tự trên USB, số file không khớp)."""
    folder = root / folder_name
    if not folder.is_dir():
        return None
    files = manifest.read_manifest(folder)
    if files is None:
        return _adopt_legacy(db, folder)
    by_key: dict[str, list] = {}
    for t in db.search(""):
        if not t.missing:
            by_key.setdefault(manifest.track_key(t), []).append(t)
    out, unmatched = [], 0
    try:
        present = {p.name for p in folder.iterdir() if p.is_file()}
    except OSError:
        return None
    for f in sorted(files, key=lambda f: f["name"].lower()):
        if f["name"] not in present:
            continue
        lst = by_key.get(f["key"])
        if lst:
            out.append(lst[0])
        else:
            unmatched += 1
    return out, unmatched


def read_play_files(db, folder: Path):
    """Chỉ ĐỌC (không ghi gì vào thư mục): các file đang có trong thư mục đã xuất.
    Trả về (present, other) hoặc None nếu chưa có thư mục.
    present = [{name, key, size}] các file nhận diện được (theo danh mục, hoặc theo dung lượng + tên bài nếu xuất bằng bản cũ);
    other = tên các file còn lại (file lạ, file đã bị sửa...)."""
    if not folder.is_dir():
        return None
    try:
        sizes = {p.name: p.stat().st_size for p in folder.iterdir()
                 if p.is_file() and not p.name.startswith((".", "~"))}
    except OSError:
        return None
    files = manifest.read_manifest(folder)
    if files is None:
        m = _match_legacy(db, folder)
        files = m[1] if m else []
    present = [f for f in files if sizes.get(f["name"]) == f["size"]]
    names = {f["name"] for f in present}
    return present, sorted(n for n in sizes if n not in names)


def _adopt_legacy(db, folder: Path):
    """Thư mục xuất bằng bản cũ (chưa có danh mục): nhận diện từng file theo dung lượng + tên bài, rồi ghi danh mục
    để lần sau cập nhật nhanh được. Trả về None nếu không nhận diện được file nào."""
    m = _match_legacy(db, folder)
    if m is None:
        return None
    out, entries, unmatched = m
    if not out:
        return out, unmatched if unmatched else None
    try:
        manifest._atomic_write(folder / manifest.MANIFEST, {"version": 1, "written": time.time(), "files": entries})
    except OSError:
        pass
    return out, unmatched


def _match_legacy(db, folder: Path):
    """Nhận diện file theo dung lượng + tên bài (không ghi gì). Trả về (tracks, entries, số file không khớp) hoặc None."""
    try:
        found = sorted((p for p in folder.iterdir() if p.is_file() and not p.name.startswith((".", "~"))),
                       key=lambda p: p.name.lower())
    except OSError:
        return None
    if not found:
        return None
    by_size: dict[int, list] = {}
    for t in db.search(""):
        if not t.missing:
            by_size.setdefault(t.size, []).append(t)
    out, entries, unmatched = [], [], 0
    for p in found:
        try:
            size = p.stat().st_size
        except OSError:
            continue
        tail = p.name.split(" - ", 1)[1] if " - " in p.name else p.name
        hit = None
        for t in by_size.get(size, []):
            if t.ext != p.suffix.lower():
                continue
            if any(exporter.dest_name(0, 1, t, Options(ascii_names=a)).split(" - ", 1)[1] == tail for a in (True, False)):
                hit = t
                break
        if hit is None:
            unmatched += 1
            continue
        out.append(hit)
        entries.append({"name": p.name, "key": manifest.track_key(hit), "size": size})
    return out, entries, unmatched


def apply_pending(folder: Path, journal: dict):
    """Thực hiện (hoặc thực hiện nốt) các thao tác xóa/đổi tên đã ghi trong nhật ký. Chạy lại nhiều lần vẫn đúng."""
    for name in journal.get("delete", []):
        try:
            (folder / name).unlink()
        except FileNotFoundError:
            pass
    ops = [(s, d) for s, d in journal.get("ops", []) if s != d]
    for i, (s, d) in enumerate(ops):                       # lượt 1: dời nguồn sang tên tạm (tránh trùng tên)
        src, tmp = folder / s, folder / f"~t{i}"
        if src.exists() and not tmp.exists():
            os.replace(src, tmp)
    for i, (s, d) in enumerate(ops):                       # lượt 2: tên tạm -> tên chính thức
        tmp = folder / f"~t{i}"
        if tmp.exists():
            os.replace(tmp, folder / d)
    entries = journal.get("manifest", [])
    manifest._atomic_write(folder / manifest.MANIFEST, {"version": 1, "written": time.time(), "files": entries})
    try:
        (folder / manifest.PENDING).unlink()
    except FileNotFoundError:
        pass


def recover_pending(folder: Path) -> bool:
    """Nếu lần cập nhật trước bị ngắt giữa chừng thì làm nốt. Trả về True nếu có làm."""
    j = manifest.read_pending(folder)
    if j is None:
        return False
    apply_pending(folder, j)
    return True


def _clean_temp_new(folder: Path):
    try:
        for p in folder.iterdir():
            if p.name.startswith("~n"):
                try:
                    p.unlink()
                except OSError:
                    pass
    except OSError:
        pass


def update(exportable, skipped, root: Path, opts: Options, provider, progress=None, cancel=None) -> Result:
    t0 = time.time()
    progress = progress or (lambda *a: None)
    folder = root / opts.folder.strip()
    res = Result(skipped=list(skipped), dest=str(folder))
    try:
        if not folder.is_dir():
            raise ExportAbort("Chưa có thư mục này trên USB; hãy xuất toàn bộ.")
        if recover_pending(folder):
            res.warnings.append("Đã hoàn tất lần cập nhật trước bị ngắt giữa chừng.")
        plan = plan_update(exportable, root, opts)
        if plan is None:
            raise ExportAbort("Thư mục này chưa có danh mục do phần mềm tạo (chưa xuất bằng phần mềm); hãy xuất toàn bộ.")
        if plan.new_size + 8 * 1024 * 1024 > shutil.disk_usage(root).free:
            raise ExportAbort("USB không đủ dung lượng trống cho các bài mới.")
        width = max(3, len(str(len(exportable))))
        if plan.append_only:
            # Chỉ thêm vào cuối: ghi thẳng bằng tên chính thức, nối tiếp số thứ tự -> thứ tự ghi trên USB vẫn đúng.
            base = len(plan.reuse)
            out = []
            if plan.new:
                out = copy_tracks(list(plan.new), provider, cancel, progress, folder,
                                  lambda tag, t, c: dest_name(base + c + 1, width, t, opts), res)
            entries = [{"name": n, "key": manifest.track_key(t), "size": (folder / n).stat().st_size}
                       for _p, n, t in plan.reuse]
            entries += [{"name": n, "key": manifest.track_key(t), "size": (folder / n).stat().st_size}
                        for _tag, n, t in out]
            manifest._atomic_write(folder / manifest.MANIFEST, {"version": 1, "written": time.time(), "files": entries})
            res.exported = [(i, n, t) for i, (_p, n, t) in enumerate(plan.reuse, 1)] + \
                           [(base + i, n, t) for i, (_tag, n, t) in enumerate(out, 1)]
            kept = len(plan.reuse)
        else:
            # Chép bài mới vào thư mục đích với tên tạm (~n…); chưa đụng tới file cũ.
            try:
                out = copy_tracks([(pos, t) for pos, t in plan.new], provider, cancel, progress, folder,
                                  lambda tag, t, c: f"~n{tag}{t.ext}", res)
            except BaseException:
                _clean_temp_new(folder)
                raise
            by_pos = {tag: (name, t) for tag, name, t in out}
            reuse_by_pos = {pos: (old, t) for pos, old, t in plan.reuse}
            survivors = [pos for pos in range(len(exportable)) if pos in reuse_by_pos or pos in by_pos]
            width = max(3, len(str(len(survivors))))
            ops, entries, final_names = [], [], []
            for c, pos in enumerate(survivors, 1):
                src, t = reuse_by_pos[pos] if pos in reuse_by_pos else by_pos[pos]
                dst = dest_name(c, width, t, opts)
                ops.append([src, dst])
                final_names.append(dst)
                entries.append({"name": dst, "key": manifest.track_key(t), "size": t.size})
                res.exported.append((c, dst, t))
            if len(set(n.lower() for n in final_names)) != len(final_names):
                raise ExportAbort("Hai bài có tên file đích trùng nhau.")
            clash = sorted(set(n.lower() for n in final_names) & {u.lower() for u in plan.unknown})
            if clash:
                raise ExportAbort(f"Trong thư mục đích có file lạ trùng tên với file sẽ ghi ({clash[0]}); hãy xuất toàn bộ.")
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            # Từ đây trở đi không hủy được: ghi nhật ký rồi thực hiện (nếu bị ngắt, lần sau tự làm nốt).
            journal = {"ops": ops, "delete": list(plan.remove), "manifest": entries}
            manifest.write_pending(folder, journal)
            apply_pending(folder, journal)
            kept = len(reuse_by_pos)
        if not res.exported:
            raise ExportAbort("Không còn bài nào trong danh sách.")
        res.status = "ok"
        res.message = (f"Đã cập nhật {folder}: giữ {kept} bài, thêm {len(out) if plan.new else 0} bài mới, "
                       f"bỏ {len(plan.remove)} bài, đổi số {plan.renames} bài.")
    except Cancelled:
        _clean_temp_new(folder)
        res.status = "cancelled"
        res.message = "Đã hủy. Các bài trên USB được giữ nguyên."
    except ExportAbort as e:
        _clean_temp_new(folder)
        res.status = "failed"
        res.message = f"{e} Các bài trên USB được giữ nguyên."
    except OSError as e:
        _clean_temp_new(folder)
        res.status = "failed"
        res.message = f"Lỗi khi cập nhật USB: {e}"
    res.seconds = time.time() - t0
    return res
