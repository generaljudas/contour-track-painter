@echo off
setlocal
if not defined CONTOUR_PYTHON (
  echo Set CONTOUR_PYTHON to the prepared Python executable. See docs/development.md.
  exit /b 1
)
"%CONTOUR_PYTHON%" "%~dp0automation.py" %*
