@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Сборка DotaAI.exe
echo ============================================
echo   Сборка DotaAI.exe  (2-4 минуты)
echo ============================================
echo.
where python >nul 2>nul
if errorlevel 1 (
  echo [!] Python не найден.
  echo     Скачайте Python 3.10+ с https://www.python.org/downloads/
  echo     При установке отметьте галочку "Add python.exe to PATH", затем запустите этот файл снова.
  start https://www.python.org/downloads/
  pause
  exit /b 1
)
echo [1/3] Устанавливаю зависимости...
python -m pip install --upgrade pip >nul
python -m pip install pyinstaller keyboard anthropic
if errorlevel 1 goto fail
echo.
echo [2/3] Собираю exe...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name DotaAI --icon icon.ico --add-data "VERSION;." ^
  --add-data "bots;bots" ^
  --add-data "gamestate_integration_ai_assistant.cfg;." ^
  --add-data "icon.ico;." --add-data "icon.png;." ^
  --collect-submodules keyboard ^
  app.py
if errorlevel 1 goto fail
echo.
echo [3/3] Готово!
copy /y dist\DotaAI.exe DotaAI.exe >nul
echo.
echo   Файл: %CD%\DotaAI.exe
echo   Запустите его - откроется мастер установки.
echo   Этот exe можно переслать на другой компьютер: Python там не нужен.
echo.
explorer /select,"%CD%\DotaAI.exe"
pause
exit /b 0
:fail
echo.
echo [!] Сборка не удалась. Скопируйте текст ошибки выше и пришлите его мне.
pause
exit /b 1
