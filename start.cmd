@echo off
rem 마음톡 실행 스크립트 (윈도우)
rem  - 백엔드 서버를 켜고 브라우저에서 http://localhost:8000 을 엽니다.
rem  - 이 컴퓨터 안에서만 접속할 수 있습니다. 끝낼 때는 이 창에서 Ctrl+C 를 누르세요.
chcp 65001 >nul
setlocal
rem 파이썬이 한글을 UTF-8로 출력하게 합니다(위의 chcp 65001 과 짝).
set PYTHONUTF8=1
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" goto need_setup
if not exist "frontend\dist\index.html" goto need_setup

echo 마음톡을 시작합니다. 모델을 불러오는 데 20초쯤 걸립니다.
echo 잠시 뒤 브라우저가 열립니다. 주소: http://localhost:8000
echo 끝낼 때는 이 창에서 Ctrl+C 를 누르거나 창을 닫으세요.
echo.

rem 4초쯤 뒤에 브라우저를 엽니다. 모델이 준비되기 전에는 화면에 "불러오는 중"이라고 보입니다.
rem (브라우저를 자동으로 열고 싶지 않으면 실행하기 전에  set MAEUM_NO_BROWSER=1  을 입력하세요.)
if not defined MAEUM_NO_BROWSER start "" /b cmd /c "ping -n 5 127.0.0.1 >nul & start http://localhost:8000"

cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto server_failed
exit /b 0

:server_failed
echo.
echo [오류] 서버가 꺼졌습니다. 위에 나온 메시지를 확인해 주세요.
echo        이미 다른 창에서 마음톡이 켜져 있으면(8000번 포트 사용 중) 그 창을 먼저 닫아 주세요.
pause
exit /b 1

:need_setup
echo 아직 설치가 끝나지 않았습니다. 먼저 setup.cmd 를 실행해 주세요.
pause
exit /b 1
