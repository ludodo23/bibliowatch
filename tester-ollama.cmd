@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  echo Glissez un article PDF sur tester-ollama.cmd ou consultez RECETTE-OLLAMA.md.
  pause
  exit /b 2
)
if not exist ".venv-recette\Scripts\python.exe" (
  py -3 -m venv .venv-recette || goto erreur
)
set "PY=.venv-recette\Scripts\python.exe"
"%PY%" -c "import sys; sys.exit(sys.version_info < (3,11))" || goto erreur
"%PY%" -c "import requests, pymupdf" 2>nul || "%PY%" -m pip install "requests>=2.32,<3" "pymupdf>=1.24,<2" || goto erreur
set "PYTHONPATH=%CD%\src"
"%PY%" -m bibliowatch.benchmark %*
set "STATUS=%ERRORLEVEL%"
if "%~2"=="" pause
exit /b %STATUS%
:erreur
echo Verifiez Python 3.11 ou plus recent, le lanceur py et les dependances.
pause
exit /b 1
