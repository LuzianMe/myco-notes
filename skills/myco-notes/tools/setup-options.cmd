@echo off
REM setup-options: Windows launcher for setup_options.py
where python >nul 2>nul
if %errorlevel%==0 (python -B "%~dp0setup_options.py" %*) else (py -3 -B "%~dp0setup_options.py" %*)
exit /b %errorlevel%
