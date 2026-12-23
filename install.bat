@echo off
rem Install Deadlock Voice Chat, or change what is installed: double-click this file, or run install.bat
rem
rem It opens a wizard in this window: which heroes' voices to download, how
rem many to keep on the graphics card, and a review before anything is touched.
rem All of it is dlv-install (src\deadlock_voice\install.py); this script only
rem sees to it that uv, which runs the project, is there. Options go through:
rem   install.bat --gui      the wizard in a window of its own
rem   install.bat --plain    no wizard: plain text, asking before the two big steps
rem   install.bat --yes      no wizard and no questions
rem   install.bat --help     the rest
setlocal
cd /d "%~dp0"
set "CODE=1"

call :find_uv
if defined UV goto run

echo Deadlock Voice Chat is run by uv, a small program that fetches Python and the
echo packages the mod needs. It was not found on this computer.
echo.
echo It can be installed now with its own installer (https://docs.astral.sh/uv/),
echo which puts it in %USERPROFILE%\.local\bin and adds that folder to your PATH.
set "ANSWER="
set /p "ANSWER=Install uv now? [Y/n] "
if not defined ANSWER set "ANSWER=y"
if /i not "%ANSWER:~0,1%"=="y" (
    echo Nothing was installed. Run install.bat again once uv is there.
    goto end
)
powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
if errorlevel 1 (
    echo uv could not be installed. See https://docs.astral.sh/uv/ for other ways, then run install.bat again.
    goto end
)
call :find_uv
if not defined UV (
    echo uv was installed, but not where this script looks. Open a new window and run install.bat again.
    goto end
)
echo.

:run
"%UV%" run dlv-install %*
set "CODE=%ERRORLEVEL%"

:end
rem Opened by a double-click, the window would close before anything could be read.
echo %CMDCMDLINE% | findstr /i /c:"%~nx0" >nul && pause
exit /b %CODE%

:find_uv
set "UV="
for %%I in (uv.exe) do if not "%%~$PATH:I"=="" set "UV=%%~$PATH:I"
if not defined UV if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not defined UV if exist "%USERPROFILE%\.cargo\bin\uv.exe" set "UV=%USERPROFILE%\.cargo\bin\uv.exe"
if not defined UV if exist "%~dp0tools\uv\uv.exe" set "UV=%~dp0tools\uv\uv.exe"
exit /b 0
