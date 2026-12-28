@setlocal
@rem Without this, Windows would run a python.bat from the folder the agent is working in.
@set NoDefaultCurrentDirectoryInExePath=1
@python "%~dp0harness.py" %*
