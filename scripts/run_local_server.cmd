@echo off
setlocal

cd /d "%~dp0\.."

set "HOST=127.0.0.1"
set "PORT=8765"
set "APP_DIR=src"
set "APP_FACTORY=iraqi_law_rag.interfaces.api.app:create_app"
set "LOG_OUT=storage\uvicorn.out.log"
set "LOG_ERR=storage\uvicorn.err.log"

if not exist "storage" mkdir "storage"

".venv\Scripts\python.exe" -m uvicorn --app-dir "%APP_DIR%" "%APP_FACTORY%" --factory --host "%HOST%" --port "%PORT%" 1>>"%LOG_OUT%" 2>>"%LOG_ERR%"
