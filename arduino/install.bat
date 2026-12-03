@echo off
title Instalador de Dependencias Python
color 0A

echo Atualizando o pip...
py -m pip install --upgrade pip

echo.
echo Instalando pyserial, requests e customtkinter...
py -m pip install pyserial requests customtkinter

echo.
echo ==========================================
echo Instalacao concluida com sucesso!
echo ==========================================
pause
