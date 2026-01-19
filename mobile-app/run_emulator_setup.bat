@echo off
setlocal
echo ===================================================
echo   Job Aggregator - Android Setup & Run Assistant
echo ===================================================
echo.

set "FLUTTER_BIN="
set "EMULATOR_ID=Medium_Phone_API_36.1"

:: 1. Check if flutter is in PATH
where flutter >nul 2>nul
if %errorlevel% equ 0 (
    echo [OK] Flutter found in global PATH.
    set "FLUTTER_BIN=flutter"
    goto :FOUND
)

:: 2. Check common known locations (Found via search)
if exist "D:\LOCAL DOC\flutter\bin\flutter.bat" (
    echo [OK] Flutter found at: D:\LOCAL DOC\flutter\bin
    set "FLUTTER_BIN=D:\LOCAL DOC\flutter\bin\flutter.bat"
    goto :FOUND
)

if exist "D:\LOCAL DOC\flutter_windows_3.38.5-stable\flutter\bin\flutter.bat" (
    echo [OK] Flutter found at: D:\LOCAL DOC\flutter_windows_3.38.5-stable\flutter\bin
    set "FLUTTER_BIN=D:\LOCAL DOC\flutter_windows_3.38.5-stable\flutter\bin\flutter.bat"
    goto :FOUND
)

:NOT_FOUND
echo [ERROR] Flutter not found in PATH or common locations!
echo Please allow me to help you find it.
pause
exit /b

:FOUND
echo.
echo [1/3] Launching Emulator (%EMULATOR_ID%)...
call "%FLUTTER_BIN%" emulators --launch %EMULATOR_ID%

echo.
echo [2/3] Repairing Android Configuration...
call "%FLUTTER_BIN%" create .
echo [OK] Configuration repaired.

echo.
echo [3/3] Launching App on Emulator...
echo (Waiting for emulator to boot...)
timeout /t 10
echo Running: "%FLUTTER_BIN%" run
echo.
call "%FLUTTER_BIN%" run

pause
endlocal
