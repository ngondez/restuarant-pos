@echo off
setlocal
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
  py -3.11 -m venv .venv
  if errorlevel 1 exit /b 1
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

.venv\Scripts\python.exe -c "import compileall; ok=compileall.compile_file('app.py',quiet=1) and compileall.compile_file('config.py',quiet=1) and compileall.compile_file('models.py',quiet=1) and compileall.compile_file('menu_seed.py',quiet=1) and compileall.compile_dir('routes',quiet=1); raise SystemExit(0 if ok else 1)"
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe -m pytest -q
if errorlevel 1 exit /b 1

if exist build_seed rmdir /s /q build_seed
mkdir build_seed\instance
set DATABASE_PATH=%CD%\build_seed\instance\pos.db
.venv\Scripts\python.exe init_db.py
if errorlevel 1 exit /b 1

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --name CKS-Coffee-POS --icon icon.ico --add-data "templates;templates" --add-data "static;static" --collect-all googleapiclient --collect-all google_auth_oauthlib --collect-all google.auth run_prod.py
if errorlevel 1 exit /b 1

if not exist installer mkdir installer
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" (
  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" KGZ-POS.iss
) else if exist "C:\Program Files\Inno Setup 6\ISCC.exe" (
  "C:\Program Files\Inno Setup 6\ISCC.exe" KGZ-POS.iss
) else (
  echo PyInstaller build complete. Install Inno Setup and compile KGZ-POS.iss for installer packaging.
)
echo Build finished. App folder: dist\CKS-Coffee-POS
endlocal
