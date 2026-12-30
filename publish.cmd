@echo off
py "%~dp0tools\publish.py" %*
echo %cmdcmdline% | find /i "%~nx0" >nul && pause
