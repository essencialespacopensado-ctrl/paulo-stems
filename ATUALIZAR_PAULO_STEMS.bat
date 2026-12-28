@echo off
chcp 65001 >nul
title PAULO STEMS - atualizar o botao 03
set "PYTHONUTF8=1"
if not exist "%~dp0naipes_ia.py" (
  echo Extraia o ZIP primeiro e rode este arquivo de dentro da pasta extraida.
  pause
  exit /b 1
)
set "PY=D:\PauloStems_IA\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%APPDATA%\REAPER\Scripts\PauloStems\venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Nao achei a IA do PAULO STEMS neste PC.
  pause
  exit /b 1
)
"%PY%" "%~dp0atualizar.py"
pause
