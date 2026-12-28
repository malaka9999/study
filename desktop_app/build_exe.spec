# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec file for packaging A/L Study Manager v2.0 into a Windows EXE.

NOTE: Never bundle user-specific OAuth tokens (token.json), credentials.json, or local .db files.
"""

from pathlib import Path
from PyInstaller.utils.hooks import collect_all

block_cipher = None
icon_file = str(Path("assets") / "icon.ico") if (Path("assets") / "icon.ico").exists() else None

# Bundle complete Google API, OAuth2, TLS & HTTP packages cleanly into frozen Windows builds
google_datas = []
google_binaries = []
google_hiddenimports = []
for pkg in (
    "googleapiclient",
    "google.auth",
    "google_auth_oauthlib",
    "google_auth_httplib2",
    "httplib2",
    "certifi",
    "requests",
    "oauthlib",
    "requests_oauthlib",
    "uritemplate",
    "cachetools",
    "rsa",
    "pyasn1",
    "pyasn1_modules",
):
    try:
        d, b, h = collect_all(pkg)
        google_datas += d
        google_binaries += b
        google_hiddenimports += h
    except Exception:
        pass

bundled_datas = [
    ("templates", "templates"),
    ("assets", "assets"),
] + google_datas

base_hiddenimports = [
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
    "uritemplate",
    "cachetools",
    "rsa",
    "pyasn1",
    "pyasn1_modules",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineCore",
]
seen_imports = set(base_hiddenimports)
for imp in google_hiddenimports:
    if imp not in seen_imports:
        seen_imports.add(imp)
        base_hiddenimports.append(imp)

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=google_binaries,
    datas=bundled_datas,
    hiddenimports=base_hiddenimports,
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
