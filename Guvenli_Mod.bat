@echo off
set "EXE=%LOCALAPPDATA%\Programs\DSDownloader\Windows\DSDownloader.exe"
if not exist "%EXE%" (
 echo Once Kurulum.bat calistirin.
 pause
 exit /b 1
)
start "" "%EXE%" --safe-mode
