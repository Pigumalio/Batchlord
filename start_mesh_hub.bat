@echo off
REM ============================================
REM Mesh Conversion Hub - One-Click Launcher
REM Auto-installs dependencies if needed
REM ============================================

cd /d "%~dp0"

REM Try py command first (Windows Python Launcher)
py --version >nul 2>&1
if %errorlevel% equ 0 (
    goto :found_py
)

REM Try python command
python --version >nul 2>&1
if %errorlevel% equ 0 (
    goto :found_python
)

REM Try python3 command
python3 --version >nul 2>&1
if %errorlevel% equ 0 (
    goto :found_python3
)

REM No Python found
echo.
echo ============================================
echo   ERROR: Python Not Found
echo ============================================
echo.
echo Please install Python 3.11+ from:
echo https://www.python.org/downloads/
echo.
echo IMPORTANT: During installation:
echo   [X] Add Python to PATH
echo   [X] Install for all users
echo.
pause
exit /b 1

:found_py
set PYTHON_CMD=py
goto :check_deps

:found_python
set PYTHON_CMD=python
goto :check_deps

:found_python3
set PYTHON_CMD=python3
goto :check_deps

:check_deps
echo Checking Python: %PYTHON_CMD%
%PYTHON_CMD% --version

REM Check if dependencies are installed
%PYTHON_CMD% -c "import flask, trimesh, numpy" >nul 2>&1
if %errorlevel% neq 0 (
    cls
    echo.
    echo ============================================
    echo   Installing Dependencies...
    echo ============================================
    echo.
    echo Installing Flask, trimesh, and numpy...
    echo This will only happen once. Please wait...
    echo.

    REM Install packages (ignore warnings about PATH)
    %PYTHON_CMD% -m pip install Flask trimesh numpy

    REM Verify installation by checking imports again
    echo.
    echo Verifying installation...
    %PYTHON_CMD% -c "import flask, trimesh, numpy" >nul 2>&1

    if %errorlevel% neq 0 (
        echo.
        echo ============================================
        echo   Installation Failed
        echo ============================================
        echo.
        echo Packages could not be imported.
        echo Please try manually:
        echo %PYTHON_CMD% -m pip install Flask trimesh numpy
        echo.
        pause
        exit /b 1
    )

    echo.
    echo Dependencies installed successfully!
    timeout /t 2 >nul
)

REM Clear Python cache to ensure latest code is used
echo Clearing Python cache...
if exist __pycache__ (
    rmdir /s /q __pycache__ 2>nul
)
if exist glb_to_stl_converter.pyc (
    del /q *.pyc 2>nul
)

REM Launch the web interface
cls
echo.
echo ============================================
echo      MESH CONVERSION HUB
echo ============================================
echo.
echo Starting server...
echo.
echo The browser will open automatically.
echo If not, navigate to: http://localhost:5000
echo.
echo Press Ctrl+C to stop the server
echo.
echo ============================================
echo.

REM Start Flask server and open browser
start http://localhost:5000
%PYTHON_CMD% -B mesh_hub.py

REM Pause if server exits
if %errorlevel% neq 0 (
    echo.
    echo Server stopped with error code: %errorlevel%
    echo.
)
pause
