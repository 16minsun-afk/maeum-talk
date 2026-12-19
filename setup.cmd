@echo off
rem 마음톡 설치 스크립트 (윈도우)
rem  - 파이썬 가상환경을 만들고 필요한 패키지를 설치합니다.
rem  - 모델 파일(약 7.2GB)을 허깅페이스에서 내려받습니다.
rem  - 화면 파일이 없으면 Node.js로 만듭니다.
rem 이미 끝난 단계는 건너뛰므로 여러 번 실행해도 괜찮습니다.
rem 끝나면 키를 누를 때까지 창을 열어 둡니다(더블클릭으로 실행해도 결과를 볼 수 있게).
chcp 65001 >nul
setlocal
rem 파이썬이 한글을 UTF-8로 출력하게 합니다(위의 chcp 65001 과 짝).
set PYTHONUTF8=1
cd /d "%~dp0"

echo ============================================
echo   마음톡 설치를 시작합니다
echo ============================================
echo.

if exist "backend\.venv\Scripts\python.exe" goto venv_ready
echo [1/4] 파이썬 가상환경을 만드는 중입니다...
where py >nul 2>nul
if errorlevel 1 goto no_python
py -3.12 -m venv backend\.venv
if errorlevel 1 goto no_python
goto install_packages

:venv_ready
echo [1/4] 가상환경이 이미 있습니다. 건너뜁니다.

:install_packages
echo [2/4] 파이썬 패키지를 설치하는 중입니다. 처음에는 GPU 실행용 파일 약 0.6GB를 내려받아 몇 분 걸립니다...
backend\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r backend\requirements.txt -r backend\requirements-gpu.txt
if errorlevel 1 goto failed

echo.
echo [3/4] 모델 파일을 확인하는 중입니다. 없으면 약 7.2GB를 내려받습니다...
backend\.venv\Scripts\python.exe backend\scripts\download_model.py
if errorlevel 1 goto failed

echo.
if exist "frontend\dist\index.html" goto frontend_ready
where npm >nul 2>nul
if errorlevel 1 goto no_node
echo [4/4] 화면을 만드는 중입니다...
pushd frontend
call npm ci
if errorlevel 1 goto failed_in_frontend
call npm run build
if errorlevel 1 goto failed_in_frontend
popd
goto done

:frontend_ready
echo [4/4] 화면 파일이 이미 준비되어 있습니다. 건너뜁니다.

:done
echo.
echo ============================================
echo   설치가 끝났습니다.
echo   start.cmd 를 실행하면 마음톡이 열립니다.
echo ============================================
rem GPU 실행 패키지는 NVIDIA CUDA 13 런타임(cublas64_13.dll)이 있어야 불러올 수 있습니다.
rem 이 파일은 위 [2/4]에서 설치한 nvidia-cublas 패키지 안에 들어 있습니다(CUDA Toolkit 을 따로 설치하지 않아도 됩니다).
rem 서버와 같은 방법으로 찾아보고, 찾지 못하면 미리 알려 줍니다.
backend\.venv\Scripts\python.exe backend\scripts\check_gpu.py --cuda-runtime >nul 2>nul
if errorlevel 1 call :warn_no_cuda
call :wait_for_key
exit /b 0

:no_python
echo.
echo [오류] Python 3.12 를 찾을 수 없습니다.
echo        https://www.python.org/downloads/ 에서 Python 3.12 를 설치한 뒤 다시 실행해 주세요.
call :wait_for_key
exit /b 1

:no_node
echo [오류] 화면을 만들려면 Node.js 가 필요합니다.
echo        https://nodejs.org 에서 LTS 버전을 설치한 뒤 다시 실행해 주세요.
call :wait_for_key
exit /b 1

:failed_in_frontend
popd

:failed
echo.
echo [오류] 설치 중에 문제가 생겼습니다. 위에 나온 메시지를 확인해 주세요.
call :wait_for_key
exit /b 1

:warn_no_cuda
echo.
echo [주의] GPU 실행에 필요한 NVIDIA CUDA 13 런타임(cublas64_13.dll)을 찾지 못했습니다.
echo        이 파일은 nvidia-cublas 패키지에 들어 있습니다. setup.cmd 를 다시 실행해 보고,
echo        그래도 같은 안내가 나오면 README.md 의 "문제가 생겼을 때"를 확인해 주세요.
exit /b 0

:wait_for_key
rem 더블클릭으로 실행하면 끝나자마자 창이 닫혀 결과를 볼 수 없으므로, 키를 누를 때까지 기다립니다.
rem (기다리지 않게 하려면 실행하기 전에  set MAEUM_NO_PAUSE=1  을 입력하세요.)
if defined MAEUM_NO_PAUSE exit /b 0
echo.
echo 창을 닫으려면 아무 키나 누르세요.
pause >nul
exit /b 0
