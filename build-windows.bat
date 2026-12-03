@echo off
REM whalewatch windows build — run on a windows pc with python 3.11+ installed
REM (python.org, tick "add python to PATH" during install)
echo installing build tools...
python -m pip install --upgrade pyinstaller pywebview pythonnet pywin32 || goto fail
echo building...
python -m PyInstaller --noconfirm --onefile --windowed --name whalewatch ^
  --add-data "static;static" --add-data "whales.toml;." ^
  --hidden-import clr --collect-all webview whalewatch.py || goto fail
echo.
echo DONE: dist\whalewatch.exe — double-click to run. copies live in dist\
echo (first run may trigger a smartscreen prompt: more info -^> run anyway)
goto end
:fail
echo BUILD FAILED — see messages above
:end
pause
