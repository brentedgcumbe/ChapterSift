@echo off
setlocal
cd /d "%~dp0"
docker compose version >nul 2>&1 || goto :missing
docker info >nul 2>&1 || goto :missing
echo Starting ChapterSift. The first build downloads the image and dependencies.
docker compose up -d --build || goto :failed
rem Look up the host port mapped to the internal service.
set "port="
for /f "tokens=1,2 delims=:" %%A in ('docker compose port finder 8787') do if "%%A"=="127.0.0.1" set "port=%%B"
if not defined port goto :custom
for /l %%N in (1,1,30) do (
    docker compose exec -T finder python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health',timeout=3).read()" >nul 2>&1 && goto :ready
    timeout /t 1 /nobreak >nul
)
goto :failed
:ready
echo Open http://localhost:%port% on this computer. Leave Docker running.
start "" "http://localhost:%port%"
exit /b 0
:missing
echo Start Docker Desktop with Linux containers and Compose, then try again.
pause
exit /b 1
:custom
echo Open the private address configured for ChapterSift. See the setup guide.
pause
exit /b 0
:failed
echo Check the Docker message above. If the port is busy, set FINDER_PORT in .env to a free port such as 18788.
echo For logs, run docker compose logs --tail 30 finder
pause
exit /b 1
