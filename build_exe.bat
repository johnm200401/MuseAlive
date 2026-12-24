@echo off
rem Builds MuseAlive.exe. Only needed after changing files in the desktop folder.
cd /d "%~dp0"
if exist "%USERPROFILE%\.cargo\bin\cargo.exe" set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
cargo build --release --manifest-path desktop\Cargo.toml || (echo Build failed & pause & exit /b 1)
copy /y desktop\target\release\musealive.exe MuseAlive.exe >nul || (echo Close MuseAlive from the tray icon first, then run this again & pause & exit /b 1)
echo Done: %CD%\MuseAlive.exe
pause
