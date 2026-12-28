# -*- mode: python ; coding: utf-8 -*-
# Build:  pyinstaller USBMusicManager.spec --noconfirm
from pathlib import Path

root = Path(SPECPATH)

a = Analysis(
    [str(root / "run.py")],
    pathex=[str(root / "src")],
    binaries=[],
    datas=[
        (str(root / "tools" / "7zip" / "7z.exe"), "tools/7zip"),
        (str(root / "tools" / "7zip" / "7z.dll"), "tools/7zip"),
        (str(root / "tools" / "7zip" / "License.txt"), "tools/7zip"),
        (str(root / "assets" / "app.png"), "assets"),
    ],
    hiddenimports=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization",
              "PySide6.QtPdf", "PySide6.QtSql",
              "pytest", "py7zr"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="USBMusicManager",
    console=False,
    icon=str(root / "assets" / "app.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="USBMusicManager")
