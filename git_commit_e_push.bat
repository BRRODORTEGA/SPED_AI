@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo Verificando Git...
git status >nul 2>&1
if errorlevel 1 (
    echo Git nao encontrado ou pasta nao e um repositorio. Execute primeiro: git init
    pause
    exit /b 1
)

echo Adicionando arquivos...
git add app.py requirements.txt README.md rodar_app.bat .gitignore
if exist git_commit_e_push.bat git add git_commit_e_push.bat

echo Criando commit...
git commit -m "MVP BI SPED Fiscal: dashboard, ABT, drill-down por cliente, KPIs e layout melhorado"
if errorlevel 1 (
    echo Nenhuma alteracao para commitar ou erro no commit.
    pause
    exit /b 1
)

echo Configurando branch main...
git branch -M main 2>nul

echo Enviando para GitHub...
git push -u origin main
if errorlevel 1 (
    echo.
    echo Se for a primeira vez, pode ser necessario fazer login no GitHub.
    echo Ou execute: git push -u origin main
    pause
    exit /b 1
)

echo.
echo Concluido: codigo enviado para https://github.com/BRRODORTEGA/SPED_AI
pause
