@echo off
echo =======================================
echo Checking Python Installation...
python --version
if %errorlevel% neq 0 (
    echo Python is not installed or not in PATH! Please use "python3" or "py" if applicable.
    pause
    exit /b
)

echo.
echo Installing Dependencies...
pip install -r requirements.txt

echo.
echo Launching Stabilized Server v1.2.1...
python app.py

pause
