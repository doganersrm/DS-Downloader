@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
set "SRC=%CD%"
set "DST=%LOCALAPPDATA%\Programs\DSDownloader"
title DS Downloader - Kurulum
where py >nul 2>&1
if errorlevel 1 (
  where winget >nul 2>&1 || goto fail
  winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements || goto fail
)
set "PYLAUNCH=py"
where py >nul 2>&1
if errorlevel 1 set "PYLAUNCH=%LOCALAPPDATA%\Programs\Python\Launcher\py.exe"
if not exist "%PYLAUNCH%" where py >nul 2>&1 || goto fail
"%PYLAUNCH%" -3 "%SRC%\install_helpers.py" check || goto fail
if not exist "%DST%" (mkdir "%DST%" || goto fail)
if /i not "%SRC%"=="%DST%" (
  for %%F in (app.py bridge.py handoff.py history.py integration.py native_host.py install_helpers.py motw.py version.py ui_cards.py updater.py requirements.txt Kurulum.bat Guvenli_Mod.bat README.md) do (
    copy /y "%SRC%\%%F" "%DST%\%%F" >nul || goto fail
  )
  xcopy "%SRC%\assets\*" "%DST%\assets\" /E /I /Y /Q >nul || goto fail
  xcopy "%SRC%\extension\*" "%DST%\extension\" /E /I /Y /Q >nul || goto fail
  if exist "%SRC%\aria2c.exe" copy /y "%SRC%\aria2c.exe" "%DST%\aria2c.exe" >nul
)
cd /d "%DST%"
if not exist .venv\Scripts\python.exe ("%PYLAUNCH%" -3 -m venv .venv || goto fail)
if not exist Windows (mkdir Windows || goto fail)
.venv\Scripts\python.exe install_helpers.py engine >nul 2>&1
if errorlevel 1 (
  where winget >nul 2>&1 || goto fail
  winget install -e --id aria2.aria2 --accept-package-agreements --accept-source-agreements || goto fail
)
set "ROOT=%CD%"
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" goto fail
"%PY%" -m pip install -r "%ROOT%\requirements.txt" || goto fail
if not exist "%ROOT%\assets\lightning.ico" goto fail
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name DSDownloader --icon "%ROOT%\assets\lightning.ico" --add-data "%ROOT%\assets;assets" --hidden-import pystray._win32 --distpath "%ROOT%\Windows" --workpath "%ROOT%\build\app" --specpath "%ROOT%\build" "%ROOT%\app.py" || goto fail
"%PY%" -m PyInstaller --noconfirm --clean --onefile --console --name DSNativeHost --icon "%ROOT%\assets\lightning.ico" --distpath "%ROOT%\Windows" --workpath "%ROOT%\build\host" --specpath "%ROOT%\build" "%ROOT%\native_host.py" || goto fail
"%PY%" install_helpers.py engine || goto fail
.venv\Scripts\python.exe install_helpers.py finish || goto fail
start "" "%DST%\Windows\DSDownloader.exe"
exit /b 0
:fail
echo Kurulum tamamlanamadi. Hata yukarida. Eski uygulama aciksa sistem tepsisinden Cikis yapin.
pause
exit /b 1
