# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec file for packaging A/L Study Manager v2.0 into a Windows EXE.

NOTE: Never bundle user-specific OAuth tokens (token.json), credentials.json, or local .db files.
"""

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

block_cipher = None
icon_file = str(Path("assets") / "icon.ico") if (Path("assets") / "icon.ico").exists() else None

# Include Google API discovery & optional QtWebEngine resources required at runtime when packaged
google_datas = []
for pkg in ("googleapiclient", "httplib2", "certifi", "requests", "oauthlib", "requests_oauthlib"):
    try:
        google_datas += collect_data_files(pkg)
    except Exception:
        pass

bundled_datas = [
    ("templates", "templates"),
    ("assets", "assets"),
] + google_datas

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=bundled_datas,
    hiddenimports=[
        "sqlite3",
        "csv",
        "json",
        "googleapiclient.discovery",
        "googleapiclient.errors",
        "google.auth.transport.requests",
        "google.oauth2.credentials",
        "google_auth_oauthlib.flow",
        "google_auth_httplib2",
        "httplib2",
        "certifi",
        "requests",
        "oauthlib",
        "requests_oauthlib",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineCore",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pytest"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ALStudyManager",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ALStudyManager",
)
