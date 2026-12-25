@echo off
setlocal enabledelayedexpansion
echo ===================================================
echo   A/L Study Manager v2.0 - Windows EXE ^& Setup.exe
echo ===================================================
echo.

echo [1/4] Installing Python dependencies (PySide6, Google API, PyInstaller)...
pip install -r requirements.txt
if errorlevel 1 exit /b 1

echo.
echo [2/4] Running automated unit tests (SQLite migrations, Calendar, Google Sync, Theme)...
python -m unittest discover -s tests -v
if errorlevel 1 exit /b 1

echo.
echo [3/4] Packaging standalone Windows EXE with PyInstaller...
pyinstaller --clean --noconfirm build_exe.spec
if errorlevel 1 exit /b 1

echo.
echo Running smoke test against built executable...
start "" /wait dist\ALStudyManager\ALStudyManager.exe --smoke-test --smoke-test-out smoke_report.json
if errorlevel 1 exit /b 1
if exist smoke_report.json (
    type smoke_report.json
    del smoke_report.json >nul 2>&1
)

echo.
echo [4/4] Building Windows installer (Setup.exe) with Inno Setup...
set ISCC=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if defined ISCC (
    "%ISCC%" installer\ALStudyManager.iss
    if errorlevel 1 exit /b 1
    echo.
    echo SUCCESS! Installer created at: dist_installer\ALStudyManager-Setup-2.0.0.exe
) else (
    echo Inno Setup 6 not found. Standalone EXE built at: dist\ALStudyManager\ALStudyManager.exe
    echo Install Inno Setup 6 from https://jrsoftware.org/isdl.php or run via GitHub Actions to generate Setup.exe.
)
echo.
echo User data ^& Google OAuth tokens are stored safely at: %%LOCALAPPDATA%%\ALStudyManager\
pause
