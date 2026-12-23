@echo off
rem Bring an installed mod up to date, asking nothing: after a Deadlock update, or with newer code.
rem
rem The same voices, settings and add-on as were chosen when it was installed.
rem To change any of them, or to install for the first time, run install.bat.
setlocal
call "%~dp0..\install.bat" --update %*
set "CODE=%ERRORLEVEL%"
echo %CMDCMDLINE% | findstr /i /c:"%~nx0" >nul && pause
exit /b %CODE%
