@echo off
chcp 65001 >nul
cd /d "%~dp0"

set PYTHON_EXE=
if exist "C:\Users\rodri\AppData\Local\Programs\Python\Python314\python.exe" set PYTHON_EXE=C:\Users\rodri\AppData\Local\Programs\Python\Python314\python.exe
if exist "C:\Users\rodri\AppData\Local\Programs\Python\Python313\python.exe" set PYTHON_EXE=C:\Users\rodri\AppData\Local\Programs\Python\Python313\python.exe
if exist "C:\Users\rodri\AppData\Local\Programs\Python\Python312\python.exe" set PYTHON_EXE=C:\Users\rodri\AppData\Local\Programs\Python\Python312\python.exe
if "%PYTHON_EXE%"=="" set PYTHON_EXE=python

echo Instalando dependencias...
"%PYTHON_EXE%" -m pip install -r requirements.txt 2>nul
if errorlevel 1 (
    echo Tentando com python/py no PATH...
    python -m pip install -r requirements.txt 2>nul
    if errorlevel 1 py -m pip install -r requirements.txt 2>nul
)
if errorlevel 1 (
    echo.
    echo ERRO: Nao foi possivel instalar. Verifique se o Python esta em Programs\Python.
    pause
    exit /b 1
)

echo.
echo Iniciando BI SPED Fiscal...
"%PYTHON_EXE%" -m streamlit run app.py 2>nul
if errorlevel 1 python -m streamlit run app.py 2>nul
if errorlevel 1 py -m streamlit run app.py 2>nul
if errorlevel 1 (
    echo ERRO: Nao foi possivel executar o Streamlit.
    pause
    exit /b 1
)
pause
