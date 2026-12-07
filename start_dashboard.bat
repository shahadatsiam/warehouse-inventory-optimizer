@echo off
cd /d "%~dp0"
echo Starting Warehouse Inventory Optimizer at http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
python -u server.py
pause
