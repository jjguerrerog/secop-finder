@echo off
setlocal
title SECOP - servidor local
set "PYTHON=D:\micromamba\envs\secop\python.exe"
set "SITE=%~dp0site"
set "URL=http://127.0.0.1:8000/"

if not exist "%PYTHON%" (
  echo No se encontro Python en %PYTHON%
  pause
  exit /b 1
)
if not exist "%SITE%\data\processes.json" (
  echo Faltan los datos en %SITE%\data
  pause
  exit /b 1
)

echo Abriendo %URL%
echo Deje esta ventana abierta. Cierrela para detener la pagina.
echo.
start "" /b cmd /c "%SystemRoot%\System32\timeout.exe /t 2 /nobreak >nul & start "" %URL%"
"%PYTHON%" -m http.server 8000 --bind 127.0.0.1 --directory "%SITE%"

echo.
echo El servidor se detuvo. Si dice 10048, ya habia otro abierto y la pagina debe funcionar.
pause
