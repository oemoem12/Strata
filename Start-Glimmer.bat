@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
rem =====================================================================
rem  Strata x Muse Glimmer 1.5 30B - integrated launcher (Windows)
rem
rem  console = bundled Strata web UI + glimmer engine (default).
rem            Opens the browser at the app host; the host adopts the
rem            glimmer engine as its inference backend (chat, skills,
rem            monitor, OpenAI/Anthropic API all work).
rem  serve   = glimmer engine OpenAI API only (no web UI).
rem  chat    = interactive chat in this terminal.
rem
rem  Edit the parameters below and save, then run again.
rem =====================================================================

rem ---------------- Mode selection ----------------
set "MODE=console"

rem ---------------- Python interpreter ----------------
rem Needs tokenizers>=0.22 and jinja2 (auto-installed if missing).
set "PYTHON=python"

rem ---------------- Model and engine paths ----------------
rem Model directory: must contain packed-int4\ and packed-int4-assistant\
set "MODEL_DIR=D:\Strata-glimmer\models\glimmer"
rem Inference engine executable (compiled build output)
set "RUNNER=D:\Strata-glimmer\engine\src\glimmer15\build\glimmer_runner.exe"

rem ---------------- Network ----------------
rem Engine API port (OpenAI-compatible). The web UI host port.
set "ENGINE_PORT=18000"
set "APP_PORT=8791"

rem ---------------- Inference parameters ----------------
rem GPUs: 1 | 2 | 4 (this machine: 1x RTX 3080 20GB -> keep 1).
set "GPUS=1"

rem ---------------- KV cache and context length ----------------
rem Glimmer keeps the global KV cache at 4 bits (KV32) and the local decode
rem ring at BF16. Both widths are fixed in the CUDA kernels: there is no
rem runtime --kv switch, and the Strata main engine's --kv int8|k8v4|q4_0
rem flags do not apply to Glimmer. 4-bit global KV is already the
rem memory-saving path, which is why a long context fits in VRAM.
rem KV_BITS records that fixed global width for reference (informational).
set "KV_BITS=4"
rem Streaming context is built in: finished prompt windows spill to host RAM
rem in 2048-token pages, and each turn restores the longest common token
rem prefix. No flag is needed -- raising CAPACITY is what lengthens the window.
rem 65536 is the engine's HARD cap (runner checks 32-65536); it is the longest
rem context possible without recompiling the CUDA engine. Above 32768 the
rem runner uses tiled attention: at 65536 its workspace needs ~2.28 GB free
rem VRAM and streaming uses ~3.8 GB host RAM. This PC had ~2.6 GB VRAM and
rem ~4.2 GB RAM free at setup time, so 65536 is tight. If the engine reports
rem "insufficient free VRAM", step down to 49152 (workspace ~1.77 GB) or
rem 32768 (~1.27 GB). A request needs input + MAX_TOKENS + 16 draft slots
rem inside CAPACITY.
set "CAPACITY=65536"
rem Default max tokens per response.
set "MAX_TOKENS=2048"
rem Default reasoning effort: low | medium | high | xhigh
set "REASONING_EFFORT=low"

rem ---------------- Optional control vector ----------------
rem Refusal-direction vector (.gguf): empty = skip, or full path.
set "CVEC=D:\Strata-glimmer\models\glimmer\Muse-Glimmer-1.5-30B-refusal-direction.gguf"
rem Vector scale factor; empty = engine default.
set "CVEC_SCALE="

rem ---------------- Dependency checks ----------------
%PYTHON% -c "import tokenizers, jinja2" >nul 2>nul
if errorlevel 1 (
    echo Installing Python dependencies: tokenizers, jinja2 ...
    %PYTHON% -m pip install --disable-pip-version-check "tokenizers>=0.22.2" "jinja2>=3.1.6,<4"
    if errorlevel 1 (
        echo [X] Dependency install failed.
        pause
        exit /b 1
    )
)
where node >nul 2>nul
if errorlevel 1 (
    echo [X] Node.js not found. Install Node 24.12 or newer from nodejs.org.
    pause
    exit /b 1
)
if not exist "D:\Strata-glimmer\app\host\dist\index.html" (
    echo [!] Web UI not built yet - building it now, this first time takes a few minutes ...
    pushd D:\Strata-glimmer\app\host
    if not exist node_modules call npm ci --no-audit --no-fund
    call npm run build
    popd
)

rem ---------------- Shared engine arguments ----------------
set "ENGINE_ARGS=--model-dir %MODEL_DIR% --runner %RUNNER% --gpus %GPUS% --capacity %CAPACITY% --max-tokens %MAX_TOKENS% --reasoning-effort %REASONING_EFFORT%"
if defined CVEC (
    if defined CVEC_SCALE (
        set "ENGINE_ARGS=!ENGINE_ARGS! --cvec !CVEC! --cvec-scale !CVEC_SCALE!"
    ) else (
        set "ENGINE_ARGS=!ENGINE_ARGS! --cvec !CVEC!"
    )
)

rem ---------------- serve / chat modes ----------------
if /i "%MODE%"=="serve" (
    cd /d "D:\Strata-glimmer\engine\src\glimmer15"
    echo Serving OpenAI-compatible API on http://127.0.0.1:%ENGINE_PORT%/v1 ...
    %PYTHON% glimmer_serve.py serve !ENGINE_ARGS! --host 127.0.0.1 --port %ENGINE_PORT%
    goto :end
)
if /i "%MODE%"=="chat" (
    cd /d "D:\Strata-glimmer\engine\src\glimmer15"
    %PYTHON% glimmer_serve.py chat !ENGINE_ARGS!
    goto :end
)

rem ---------------- console mode ----------------
rem 1) Engine: start it in its own window unless it already answers.
curl.exe -s -o nul -w "%%{http_code}" --max-time 3 http://127.0.0.1:%ENGINE_PORT%/health > "%TEMP%\glimmer-health.txt" 2>nul
set /p ENGINE_CODE=<"%TEMP%\glimmer-health.txt"
if "!ENGINE_CODE!"=="200" (
    echo Engine already running on port %ENGINE_PORT%.
    goto :host
)
echo Starting glimmer engine on port %ENGINE_PORT% (first load verifies ~17 GB of weights, about a minute) ...
start "Strata Glimmer Engine" cmd /k "cd /d D:\Strata-glimmer\engine\src\glimmer15 && %PYTHON% glimmer_serve.py serve !ENGINE_ARGS! --host 127.0.0.1 --port %ENGINE_PORT%"

rem 2) Wait until the engine answers (up to ~5 minutes).
set /a WAIT_TRIES=0
:wait_engine
timeout /t 5 /nobreak >nul
curl.exe -s -o nul -w "%%{http_code}" --max-time 3 http://127.0.0.1:%ENGINE_PORT%/health > "%TEMP%\glimmer-health.txt" 2>nul
set /p ENGINE_CODE=<"%TEMP%\glimmer-health.txt"
if "!ENGINE_CODE!"=="200" goto :host
set /a WAIT_TRIES+=1
if !WAIT_TRIES! lss 60 goto :wait_engine
echo [X] Engine did not become ready in time. Check the "Strata Glimmer Engine" window.
pause
goto :end

rem 3) Web UI host: adopts the engine via STRATA_SERVER_URL.
:host
echo Starting Strata web UI on http://127.0.0.1:%APP_PORT%/ ...
start "Strata Console" cmd /k "cd /d D:\Strata-glimmer\app\host && set STRATA_SERVER_URL=http://127.0.0.1:%ENGINE_PORT%&& set STRATA_REAL_ENGINE=1&& set STRATA_PORT=%APP_PORT%&& node server\index.mjs --dist dist"

rem 4) Wait until the host listens, then open the browser.
set /a WAIT_TRIES=0
:wait_host
timeout /t 3 /nobreak >nul
curl.exe -s -o nul -w "%%{http_code}" --max-time 3 http://127.0.0.1:%APP_PORT%/ > "%TEMP%\strata-host.txt" 2>nul
set /p HOST_CODE=<"%TEMP%\strata-host.txt"
if "!HOST_CODE!"=="200" goto :open
set /a WAIT_TRIES+=1
if !WAIT_TRIES! lss 40 goto :wait_host
echo [!] Host did not answer on port %APP_PORT% yet - opening the browser anyway.
:open
start "" http://127.0.0.1:%APP_PORT%/
echo.
echo Strata console:  http://127.0.0.1:%APP_PORT%/
echo Engine API:      http://127.0.0.1:%ENGINE_PORT%/v1/chat/completions
echo Keep both windows open; closing the engine window stops inference.

:end
endlocal