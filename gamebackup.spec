# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

root = Path(SPECPATH)

datas, binaries, hidden = [], [], []
for pkg in ("webview", "pythonnet", "clr_loader"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h
hidden += collect_submodules("dulwich")
hidden += collect_submodules("bundled_support")
hidden += ["pystray._win32", "pystray._util.win32"]
datas += [(str(root / "ui"), "ui")]
support_root = root / "src" / "bundled_support"
datas += [(str(path), str(path.parent.relative_to(support_root.parent)))
          for path in support_root.rglob("*") if path.suffix in (".py", ".json")
          or path.name.startswith(("LICENSE.", "NOTICE.")) or path.name.endswith(".LICENSE.txt")]
datas += [(str(root / "scripts" / "install-update.ps1"), "scripts")]

a = Analysis(
    [str(root / "run.py")],
    pathex=[str(root / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="gamebackup",
    icon=str(root / "ui" / "gamebackup.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="gamebackup",
)
