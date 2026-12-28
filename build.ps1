# Đóng gói USBMusicManager.exe (portable). Cần Python 3.10+, PySide6, mutagen, pyinstaller.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python tools\make_icon.py
python -m PyInstaller USBMusicManager.spec --noconfirm --distpath dist --workpath build
Copy-Item docs\HUONG_DAN.md dist\USBMusicManager\HUONG_DAN.md -Force
Write-Host "Xong: dist\USBMusicManager\USBMusicManager.exe"
