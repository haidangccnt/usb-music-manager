"""Xuất danh sách bài ra USB: ghi tuần tự vào thư mục tạm rồi đổi tên nguyên tử.

Nguyên tắc an toàn:
  * Không bao giờ ghi vào thư mục nguồn; từ chối nếu đích nằm trong nguồn.
  * Ghi vào  <folder>.__tmp  ; chỉ khi xong hết mới đổi  <folder> -> <folder>.__old,
    <folder>.__tmp -> <folder>, rồi xóa bản cũ. Lỗi giữa chừng => bản <folder> cũ còn nguyên.
  * File được ghi tuần tự vào thư mục mới trống, nên thứ tự trong bảng thư mục FAT
    cũng trùng với thứ tự đánh số (nhiều loa phát theo thứ tự này chứ không theo tên).
"""
from __future__ import annotations

import ctypes
import errno
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import manifest
from .archive import Cancelled
from .textutil import sanitize_filename

MARKER = ".usbmm_staging"
CHUNK = 1024 * 1024
FAT32_MAX_FILE = 4 * 1024 ** 3 - 1
DEFAULT_SUPPORTED = frozenset({".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".wma"})


class ExportAbort(Exception):
    pass


class ReadError(Exception):
    pass


@dataclass
class Options:
    folder: str = "PLAY"
    ascii_names: bool = True
    supported: frozenset = DEFAULT_SUPPORTED
    title_max: int = 80


@dataclass
class DriveInfo:
    root: str          # "E:\\"
    label: str
    fs: str
    kind: str          # "usb" | "fixed"
    total: int
    free: int

    @property
    def letter(self) -> str:
        return self.root[:2]


def volume_fs(root: str) -> str:
    if os.name != "nt":
        return ""
    try:
        fs = ctypes.create_unicode_buffer(64)
        lab = ctypes.create_unicode_buffer(256)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(ctypes.c_wchar_p(root), lab, 256, None, None, None, fs, 64)
        return fs.value if ok else ""
    except Exception:
        return ""


def list_drives() -> list[DriveInfo]:
    if os.name != "nt":
        return []
    k = ctypes.windll.kernel32
    mask = k.GetLogicalDrives()
    sysdrive = os.environ.get("SystemDrive", "C:").upper()
    out = []
    for i in range(26):
        if not mask & (1 << i):
            continue
        letter = chr(65 + i) + ":"
        root = letter + "\\"
        t = k.GetDriveTypeW(ctypes.c_wchar_p(root))
        if t not in (2, 3) or letter == sysdrive:
            continue
        fs = ctypes.create_unicode_buffer(64)
        lab = ctypes.create_unicode_buffer(256)
        ok = k.GetVolumeInformationW(ctypes.c_wchar_p(root), lab, 256, None, None, None, fs, 64)
        if not ok:
            continue  # ổ chưa sẵn sàng
        try:
            du = shutil.disk_usage(root)
        except OSError:
            continue
        out.append(DriveInfo(root, lab.value, fs.value, "usb" if t == 2 else "fixed", du.total, du.free))
    return out


def dest_name(n: int, width: int, track, opts: Options) -> str:
    title = sanitize_filename(track.shown_title, opts.title_max, opts.ascii_names)
    return f"{n:0{width}d} - {title}{track.ext}"


def classify(tracks) -> tuple[list, list]:
    """Tách bài xuất được / bài bị bỏ qua (kèm lý do)."""
    ok, skipped = [], []
    src_ok: dict[int, bool] = {}
    for t in tracks:
        if t.missing:
            skipped.append((t, "Bài không còn trong nguồn (đã bị xóa hoặc đổi tên)."))
            continue
        if t.source_id not in src_ok:
            src_ok[t.source_id] = Path(t.spath).exists()
        if not src_ok[t.source_id]:
            skipped.append((t, "Nguồn đã bị di chuyển hoặc xóa."))
        elif t.skind == "folder" and not (Path(t.spath) / t.inner).is_file():
            skipped.append((t, "File nguồn không còn tồn tại."))
        else:
            ok.append(t)
    return ok, skipped


@dataclass
class Check:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    total_size: int = 0
    free: int = 0
    fs: str = ""
    count: int = 0
    existing: int = 0


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def check_target(exportable, skipped, root: Path, opts: Options, source_paths=(), only_new_size=None) -> Check:
    """only_new_size: khi cập nhật nhanh, chỉ cần chỗ cho các bài mới (và không thay thế cả thư mục)."""
    c = Check(count=len(exportable), total_size=sum(t.size for t in exportable) if only_new_size is None else only_new_size)
    folder = opts.folder.strip()
    if not folder or any(ch in folder for ch in '<>:"/\\|?*') or folder in (".", ".."):
        c.errors.append("Tên thư mục đích không hợp lệ.")
    if not root.exists():
        c.errors.append("Không tìm thấy ổ đĩa / thư mục đích (USB đã được rút?).")
        return c
    for sp in source_paths:
        sp = Path(sp)
        if sp.is_dir() and _inside(root, sp):
            c.errors.append(f"Thư mục đích nằm trong nguồn nhạc «{sp.name}». Hãy chọn USB khác.")
    if not exportable:
        c.errors.append("Không có bài nào xuất được.")
    try:
        c.free = shutil.disk_usage(root).free
    except OSError:
        c.errors.append("Không đọc được dung lượng ổ đích.")
    c.fs = volume_fs(root.anchor) if root.anchor else ""
    need = c.total_size + 8 * 1024 * 1024
    if c.free and need > c.free:
        c.errors.append("Không đủ dung lượng trống trên USB (cần thêm "
                        f"{(need - c.free) / 1024 ** 2:.0f} MB). Bản cũ sẽ chỉ được xóa sau khi bản mới ghi xong, "
                        "nên cần đủ chỗ cho bản mới.")
    if c.fs.upper() == "FAT32":
        big = [t for t in exportable if t.size > FAT32_MAX_FILE]
        if big:
            c.errors.append(f"{len(big)} file lớn hơn 4 GB không thể ghi vào USB FAT32 (ví dụ: {big[0].shown_title}).")
    bad = sorted({t.ext for t in exportable if t.ext not in opts.supported})
    if bad:
        c.warnings.append("Định dạng có thể không được loa hỗ trợ: " + ", ".join(bad) +
                          ". Phần mềm không chuyển đổi định dạng; các file này vẫn được xuất nguyên bản.")
    if skipped:
        c.warnings.append(f"{len(skipped)} bài sẽ bị bỏ qua (nguồn thiếu hoặc lỗi).")
    final = root / folder
    if final.is_dir() and only_new_size is None:
        try:
            c.existing = sum(1 for _ in final.iterdir())
        except OSError:
            c.existing = 0
        c.warnings.append(f"Thư mục «{folder}» đang có {c.existing} mục. Sau khi xuất thành công, nội dung cũ sẽ được thay thế.")
    return c


@dataclass
class Result:
    status: str = "ok"           # ok | cancelled | failed
    message: str = ""
    exported: list = field(default_factory=list)   # (n, filename, track)
    failed: list = field(default_factory=list)     # (track, reason)
    skipped: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    dest: str = ""
    seconds: float = 0.0


def recover(root: Path, folder: str):
    """Khôi phục nếu lần xuất trước bị ngắt giữa hai lần đổi tên."""
    final, old = root / folder, root / (folder + ".__old")
    if not final.exists() and old.exists():
        try:
            old.rename(final)
        except OSError:
            pass


def _copy(src: Path, dst: Path, cancel):
    with open(src, "rb") as fi:
        with open(dst, "wb") as fo:
            while True:
                try:
                    buf = fi.read(CHUNK)
                except OSError as e:
                    raise ReadError(str(e))
                if not buf:
                    break
                fo.write(buf)
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
            fo.flush()   # không ép ghi xuống ổ từng file (chậm); ép một lượt sau mỗi nhóm bài trong _sync_files


def _sync_one(p):
    with open(p, "rb+") as f:
        os.fsync(f.fileno())


def _sync_files(paths):
    """Ép dữ liệu xuống USB cho một nhóm file đã ghi (tuần tự)."""
    for p in paths:
        _sync_one(p)


class _Either:
    """Sự kiện hủy gộp: người dùng bấm Hủy HOẶC xuất đã dừng (để dừng luôn việc giải nén nền)."""

    def __init__(self, a, b):
        self.a, self.b = a, b

    def is_set(self):
        return bool((self.a is not None and self.a.is_set()) or self.b.is_set())


def _write_error(e: OSError) -> str:
    if e.errno == errno.ENOSPC or getattr(e, "winerror", 0) in (112, 39):
        return "USB không đủ dung lượng."
    return f"Lỗi ghi vào USB (có thể USB đã bị rút ra): {e}"


def _rm(p: Path):
    shutil.rmtree(p, ignore_errors=True)


def copy_tracks(items, provider, cancel, progress, folder: Path, namer, res) -> list:
    """Chép lần lượt các bài vào `folder` (tuần tự để thứ tự ghi khớp thứ tự đặt).
    items: [(tag, track)]; namer(tag, track, số bài đã chép thành công) -> tên file.
    Giải nén nhóm kế tiếp ở nền trong lúc ghi nhóm hiện tại. Trả về [(tag, tên file, track)] của các bài thành công;
    bài lỗi đọc nguồn được thêm vào res.failed."""
    total = len(items)
    out, processed = [], 0
    windows, i = [], 0
    while i < total:
        win, acc = [], 0
        while i < total and len(win) < 25 and (acc < 500 * 1024 * 1024 or not win):
            win.append(items[i])
            acc += items[i][1].size
            i += 1
        windows.append(win)
    stop = threading.Event()
    either = _Either(cancel, stop)
    pool = ThreadPoolExecutor(max_workers=1)
    syncer = ThreadPoolExecutor(max_workers=2)     # ép ghi xuống USB song song với việc ghi file kế tiếp
    futs = {}

    def submit(k):
        if k < len(windows) and k not in futs:
            futs[k] = pool.submit(provider.materialize, [t for _tag, t in windows[k]], either)

    try:
        submit(0)
        for k, win in enumerate(windows):
            batch = futs.pop(k).result()
            submit(k + 1)
            written = []
            try:
                for tag, t in win:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    processed += 1
                    if t.id in batch.errors:
                        res.failed.append((t, batch.errors[t.id]))
                        progress(processed, total, f"Lỗi: {t.shown_title}")
                        continue
                    name = namer(tag, t, len(out))
                    dst = folder / name
                    progress(processed, total, name)
                    try:
                        _copy(batch.paths[t.id], dst, cancel)
                        if dst.stat().st_size != batch.paths[t.id].stat().st_size:
                            raise OSError("Kích thước file ghi ra không khớp.")
                    except ReadError as e:
                        try:
                            dst.unlink()
                        except OSError:
                            pass
                        res.failed.append((t, f"Không đọc được file nguồn: {e}"))
                        continue
                    except Cancelled:
                        raise
                    except OSError as e:
                        raise ExportAbort(_write_error(e))
                    written.append(syncer.submit(_sync_one, dst))
                    out.append((tag, name, t))
                try:
                    for f in written:          # chờ ép ghi xong cả nhóm trước khi sang nhóm sau
                        f.result()
                except OSError as e:
                    raise ExportAbort(_write_error(e))
            finally:
                batch.cleanup()
    finally:
        # dừng và dọn nhóm đang giải nén dở ở nền (khi hủy hoặc lỗi)
        stop.set()
        for f in list(futs.values()):
            try:
                f.result().cleanup()
            except Exception:  # noqa: BLE001
                pass
        pool.shutdown(wait=True)
        syncer.shutdown(wait=True)
    return out


def export(exportable, skipped, root: Path, opts: Options, provider, progress=None, cancel=None) -> Result:
    t0 = time.time()
    progress = progress or (lambda *a: None)
    res = Result(skipped=list(skipped), dest=str(root / opts.folder))
    folder = opts.folder.strip()
    final, stage, old = root / folder, root / (folder + ".__tmp"), root / (folder + ".__old")
    total = len(exportable)
    width = max(3, len(str(total)))
    try:
        recover(root, folder)
        if stage.exists():
            if (stage / MARKER).exists() or not any(stage.iterdir()):
                _rm(stage)
            else:
                raise ExportAbort(f"Thư mục «{stage.name}» đã tồn tại và không phải do phần mềm tạo; không dám xóa.")
        stage.mkdir()
        (stage / MARKER).write_text("USB Music Manager staging folder", encoding="utf-8")
        out = copy_tracks([(None, t) for t in exportable], provider, cancel, progress, stage,
                          lambda tag, t, counter: dest_name(counter + 1, width, t, opts), res)
        res.exported = [(n, name, t) for n, (_tag, name, t) in enumerate(out, 1)]
        if not res.exported:
            raise ExportAbort("Không xuất được bài nào; thư mục cũ được giữ nguyên.")
        try:
            manifest.write_manifest(stage, [(name, t) for _n, name, t in res.exported])
        except OSError:
            pass                      # không có danh mục thì lần sau chỉ cần xuất toàn bộ
        # --- hoán đổi
        try:
            (stage / MARKER).unlink()
        except OSError:
            pass
        had_old = final.exists()
        try:
            if had_old:
                if old.exists():
                    _rm(old)
                final.rename(old)
            stage.rename(final)
        except OSError as e:
            if had_old and old.exists() and not final.exists():
                try:
                    old.rename(final)
                except OSError:
                    pass
            raise ExportAbort(f"Không thể thay thế thư mục «{folder}» (đang được mở bởi chương trình khác?): {e}")
        if had_old:
            _rm(old)
            if old.exists():
                res.warnings.append(f"Chưa xóa hết thư mục cũ «{old.name}»; bạn có thể xóa thủ công.")
        res.status = "ok"
        res.message = f"Đã xuất {len(res.exported)}/{total} bài vào {final}."
    except Cancelled:
        _rm(stage)
        res.status = "cancelled"
        res.message = "Đã hủy. Thư mục cũ được giữ nguyên, không có dữ liệu dở dang."
    except ExportAbort as e:
        _rm(stage)
        res.status = "failed"
        res.message = f"{e} Thư mục cũ được giữ nguyên."
        if stage.exists():
            res.message += f" (Còn thư mục tạm «{stage.name}» chưa xóa được; sẽ được dọn ở lần xuất sau.)"
    except OSError as e:
        _rm(stage)
        res.status = "failed"
        res.message = f"Lỗi: {e}. Thư mục cũ được giữ nguyên."
    res.seconds = time.time() - t0
    return res
