@echo off
setlocal EnableExtensions
title Frost
chcp 65001 >nul

rem ---------------------------------------------------------------------------
rem  Frost launcher - works from ANY folder on ANY drive.
rem    1. finds Frost.py by itself (this folder first, then sub-folders)
rem    2. first run only: installs Python 3.12 (winget) if missing, creates .venv,
rem       installs the packages Frost needs
rem    3. shows where Frost was installed and asks if it should start with Windows
rem    4. starts Frost
rem  run.bat setup  : repair the install / answer the startup question again
rem  run.bat debug  : run with a visible console so errors can be read
rem  If you move the folder, just run run.bat once from the new place: the saved
rem  install location and the Windows startup shortcut are updated automatically.
rem ---------------------------------------------------------------------------

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "VENV=%ROOT%\.venv"
set "VPY=%VENV%\Scripts\python.exe"
set "VPYW=%VENV%\Scripts\pythonw.exe"
set "FLAG=%ROOT%\.frost_setup"
set "MODE=%~1"
cd /d "%ROOT%"

rem ---- 1. locate Frost.py --------------------------------------------------
set "APP="
if exist "%ROOT%\Frost.py" set "APP=%ROOT%\Frost.py"
if not defined APP for /r "%ROOT%" %%F in (Frost.py) do if exist "%%F" if not defined APP set "APP=%%F"
if not defined APP goto :no_app
for %%I in ("%APP%") do set "APPDIR=%%~dpI"

rem ---- 2. saved answers from the last setup ----------------------------------
set "F_startup="
set "F_root="
if exist "%FLAG%" for /f "usebackq tokens=1,* delims==" %%A in ("%FLAG%") do set "F_%%A=%%B"

rem ---- 3. already installed? -------------------------------------------------
if /i "%MODE%"=="setup" goto :install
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
call :find_python
if defined PYCMD goto :have_python

echo [1/4] Python 3.10+ not found. Installing Python 3.12 with winget...
where winget >nul 2>&1
if errorlevel 1 goto :no_winget
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
call :find_python
if defined PYCMD goto :have_python
rem PATH is not refreshed in this window yet - look in the usual install folders
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe" "%LocalAppData%\Programs\Python\Python313\python.exe" "%LocalAppData%\Programs\Python\Python311\python.exe" "%ProgramFiles%\Python312\python.exe") do if not defined PYCMD if exist "%%~P" set PYCMD="%%~P"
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
if exist "%VPY%" goto :venv_exists
echo [2/4] Creating virtual environment .venv ...
%PYCMD% -m venv "%VENV%"
if errorlevel 1 goto :venv_failed
goto :packages
:venv_exists
echo [2/4] Virtual environment already exists.

:packages
echo [3/4] Installing packages (this can take a few minutes)...
"%VPY%" -m pip install --upgrade pip --disable-pip-version-check
if exist "%ROOT%\requirements.txt" goto :pip_file
"%VPY%" -m pip install PySide6 pywin32 winshell
goto :pip_done
:pip_file
"%VPY%" -m pip install -r "%ROOT%\requirements.txt"
:pip_done
if errorlevel 1 goto :pip_failed
rem optional extras: real music-wave visualiser + glass theme (Frost still works without them)
if exist "%ROOT%\requirements-optional.txt" "%VPY%" -m pip install -r "%ROOT%\requirements-optional.txt" >nul 2>&1
if errorlevel 1 echo      (optional audio visualiser packages could not be installed - skipping)

:after_install
rem ---- 4. startup question: first run, "setup", or ask again if never answered --
if /i "%MODE%"=="setup" goto :ask_startup
if not exist "%FLAG%" goto :ask_startup
rem answered before: if the folder was moved, refresh the saved location + startup shortcut
if /i "%F_root%"=="%ROOT%" goto :launch
if /i "%F_startup%"=="yes" call :make_shortcut
call :write_flag
goto :launch

:ask_startup
echo.
echo [4/4] Startup option
echo      Frost is installed in this folder:
echo        "%ROOT%"
echo.
choice /c YN /n /m "Start Frost automatically when Windows boots? [Y/N] "
if errorlevel 2 goto :boot_no
set "F_startup=yes"
call :make_shortcut
if errorlevel 1 goto :shortcut_failed
echo Frost will now start with Windows.
goto :boot_done
:shortcut_failed
echo Could not add Frost to startup. You can do it by hand: press Win+R, type shell:startup and put a shortcut to run.bat there.
goto :boot_done
:boot_no
set "F_startup=no"
call :remove_shortcut
echo Okay - Frost will not start with Windows.
:boot_done
call :write_flag

:launch
if /i "%MODE%"=="debug" goto :debug
if not exist "%VPYW%" goto :debug
start "" /d "%APPDIR%" "%VPYW%" "%APP%"
endlocal
exit /b 0

:debug
pushd "%APPDIR%"
"%VPY%" "%APP%"
if errorlevel 1 pause
popd
endlocal
exit /b 0

:no_app
echo ERROR: Frost.py was not found in "%ROOT%" or any folder inside it.
pause
exit /b 1

:venv_failed
echo ERROR: Could not create the virtual environment.
pause
exit /b 1

:pip_failed
echo.
echo ERROR: Package installation failed. Check your internet connection and run this file again.
pause
exit /b 1

rem ---- helpers --------------------------------------------------------------
:find_python
set "PYCMD="
py -3 -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD exit /b 0
python -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
if not errorlevel 1 set "PYCMD=python"
exit /b 0

:make_shortcut
set "FROST_RUN=%~f0"
set "FROST_DIR=%ROOT%"
powershell -NoProfile -Command "$d=[Environment]::GetFolderPath('Startup'); Remove-Item -LiteralPath (Join-Path $d 'Nothing Island.lnk') -Force -ErrorAction SilentlyContinue; $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Frost.lnk')); $s.TargetPath=$env:FROST_RUN; $s.WorkingDirectory=$env:FROST_DIR; $s.WindowStyle=7; $s.Description='Start Frost'; $s.Save()"
exit /b %errorlevel%

:remove_shortcut
powershell -NoProfile -Command "$d=[Environment]::GetFolderPath('Startup'); foreach($n in 'Frost.lnk','Nothing Island.lnk'){ Remove-Item -LiteralPath (Join-Path $d $n) -Force -ErrorAction SilentlyContinue }" >nul 2>&1
exit /b 0

:write_flag
set "FROST_FLAG=%FLAG%"
powershell -NoProfile -Command "[IO.File]::WriteAllText($env:FROST_FLAG, 'startup=' + $env:F_startup + [Environment]::NewLine + 'root=' + $env:ROOT + [Environment]::NewLine, (New-Object Text.UTF8Encoding $false))" >nul 2>&1
exit /b 0
