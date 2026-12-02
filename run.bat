@echo off
setlocal EnableExtensions
title Frost - Nothing Island
chcp 65001 >nul

rem ---------------------------------------------------------------------------
rem  Frost launcher.  Works from ANY folder / ANY computer.
rem   - finds Frost.py by itself (this folder first, then sub-folders)
rem   - installs Python if it is missing (via winget)
rem   - creates the .venv and installs everything Frost needs
rem   - asks once whether Frost should start with Windows
rem   - starts Frost
rem  Run "run.bat setup" any time to repair the install or re-answer the boot question.
rem ---------------------------------------------------------------------------

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "VENV=%ROOT%\.venv"
set "VPY=%VENV%\Scripts\python.exe"
set "VPYW=%VENV%\Scripts\pythonw.exe"
set "BOOTFLAG=%ROOT%\.boot_asked"
set "FORCE=0"
if /i "%~1"=="setup" set "FORCE=1"

cd /d "%ROOT%"

rem ---- 1. locate Frost.py -----------------------------------------------------
set "APP="
if exist "%ROOT%\Frost.py" set "APP=%ROOT%\Frost.py"
if not defined APP for /r "%ROOT%" %%F in (Frost.py) do if exist "%%F" if not defined APP set "APP=%%F"
if not defined APP (
    echo ERROR: Frost.py was not found in "%ROOT%" or any folder inside it.
    pause
    exit /b 1
)
for %%I in ("%APP%") do set "APPDIR=%%~dpI"

rem ---- 2. already installed?  then skip straight to launch ---------------------
if "%FORCE%"=="1" goto :install
if not exist "%VPY%" goto :install
"%VPY%" -c "import PySide6, win32com, winshell" >nul 2>&1
if errorlevel 1 goto :install
goto :after_install

:install
echo.
echo  ============================================
echo    Frost - first-time setup (one time only)
echo  ============================================
echo.

rem ---- 3. find Python 3.10+ ----------------------------------------------------
call :find_python
if defined PYCMD goto :have_python

echo [1/4] Python 3.10+ not found. Installing Python 3.12 with winget...
where winget >nul 2>&1
if errorlevel 1 goto :no_winget
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
call :find_python
if defined PYCMD goto :have_python
rem PATH is not refreshed in this window yet - look in the usual install folders
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe" "%LocalAppData%\Programs\Python\Python313\python.exe" "%LocalAppData%\Programs\Python\Python311\python.exe" "%ProgramFiles%\Python312\python.exe") do (
    if not defined PYCMD if exist %%P set PYCMD="%%~P"
)
if defined PYCMD goto :have_python

:no_winget
echo.
echo ERROR: Could not install Python automatically.
echo Please install Python 3.12 from https://www.python.org/downloads/windows/
echo (tick "Add python.exe to PATH"), then run this file again.
start "" "https://www.python.org/downloads/windows/"
pause
exit /b 1

:have_python
echo [1/4] Using Python: %PYCMD%

rem ---- 4. virtual environment ----------------------------------------------------
if not exist "%VPY%" (
    echo [2/4] Creating virtual environment .venv ...
    %PYCMD% -m venv "%VENV%"
    if errorlevel 1 (
        echo ERROR: Could not create the virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [2/4] Virtual environment already exists.
)

rem ---- 5. packages ---------------------------------------------------------------
echo [3/4] Installing packages (this can take a few minutes)...
"%VPY%" -m pip install --upgrade pip
if exist "%ROOT%\requirements.txt" (
    "%VPY%" -m pip install -r "%ROOT%\requirements.txt"
) else (
    "%VPY%" -m pip install PySide6 pywin32 winshell
)
if errorlevel 1 (
    echo.
    echo ERROR: Package installation failed. Check your internet connection and run this file again.
    pause
    exit /b 1
)
rem optional: real music-wave visualiser (Frost falls back to a simulated one if this fails)
"%VPY%" -m pip install numpy pyaudiowpatch >nul 2>&1
if errorlevel 1 echo      (optional audio visualiser packages could not be installed - skipping)

rem ---- 6. start with Windows? ----------------------------------------------------
:after_install
if "%FORCE%"=="0" if exist "%BOOTFLAG%" goto :launch

echo.
echo [4/4] Startup option
choice /c YN /n /m "Start Frost automatically when Windows boots? [Y/N] "
if errorlevel 2 goto :boot_no

set "FROST_RUN=%ROOT%\run.bat"
set "FROST_DIR=%ROOT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$lnk=[Environment]::GetFolderPath('Startup')+'\Frost.lnk'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($lnk); $s.TargetPath=$env:FROST_RUN; $s.WorkingDirectory=$env:FROST_DIR; $s.WindowStyle=7; $s.Description='Start Frost'; $s.Save()"
if errorlevel 1 (
    echo Could not add Frost to startup. You can do it by hand: press Win+R, type shell:startup and put a shortcut to run.bat there.
) else (
    echo Frost will now start with Windows.
)
goto :boot_done

:boot_no
powershell -NoProfile -ExecutionPolicy Bypass -Command "$lnk=[Environment]::GetFolderPath('Startup')+'\Frost.lnk'; if (Test-Path $lnk) { Remove-Item $lnk -Force }" >nul 2>&1
echo Okay - Frost will not start with Windows.

:boot_done
echo asked> "%BOOTFLAG%"

rem ---- 7. launch -------------------------------------------------------------------
:launch
if exist "%VPYW%" (
    start "" /d "%APPDIR%" "%VPYW%" "%APP%"
) else (
    pushd "%APPDIR%"
    "%VPY%" "%APP%"
    if errorlevel 1 pause
    popd
)
endlocal
exit /b 0

rem ---- helper: sets PYCMD to a working Python 3.10+ (or leaves it empty) -------------
:find_python
set "PYCMD="
py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=py -3"
    exit /b 0
)
python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PYCMD=python"
exit /b 0
