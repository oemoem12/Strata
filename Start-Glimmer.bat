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
rem Prefer the local Python 3.13 install: tokenizers 1.x (from some bundled
rem interpreters) removed Tokenizer.encode, which glimmer_serve.py uses.
set "PYTHON=python"
if exist "D:\Program Files\Python313\python.exe" set "PYTHON=D:\Program Files\Python313\python.exe"

rem ---------------- Model and engine paths ----------------
rem Model directory: packed INT4 needs packed-int4\ and packed-int4-assistant\.
rem GSQ-RCO GGUF needs packed-int4\ (tokenizer, template, vision shard) and the
rem files set in GGUF / DRAFT_GGUF below. START-HERE.bat updates these paths.
set "MODEL_DIR=D:\Strata-glimmer\models\glimmer"
rem Optional GGUF target and DFlash-2 draft: leave empty for the packed INT4 model.
set "GGUF="
set "DRAFT_GGUF="
rem Inference engine executable (compiled build output)
set "RUNNER=D:\Strata-glimmer\engine\src\glimmer15\build\glimmer_runner.exe"

rem ---------------- Network ----------------
rem Engine API port (OpenAI-compatible). The web UI host port.
set "ENGINE_PORT=18000"
set "APP_PORT=8791"
rem Engine bind address. 0.0.0.0 exposes the OpenAI-compatible API to the
rem local network (http://<this-PC's-LAN-IP>:%ENGINE_PORT%/v1); use 127.0.0.1
rem to keep it local-only. Allow TCP %ENGINE_PORT% in Windows Firewall for the
rem Private profile. The web UI host still talks to it over 127.0.0.1.
set "ENGINE_HOST=0.0.0.0"
rem API key required for engine endpoints (clients send "Authorization: Bearer
rem <key>"; x-api-key is also accepted). Empty = no auth: the LAN API is open
rem to anyone on the local network. The web UI host uses the same value as
rem STRATA_SERVER_KEY for its internal probes; when a key is set, the saved
rem model connection in Strata must carry this key too.
set "API_KEY="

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
rem The runner allows 32-262144 (new flags: --kv-type q4^|int8^|auto and
rem --vram-budget 12G; the default for packed INT4 stays 4-bit global KV).
rem Above 32768 it uses tiled attention and
rem keeps only the newest 4 host pages (8192 tokens, ~0.5 GB RAM) so a long
rem prompt no longer pins 59 KiB per token in RAM. At 163840 the CUDA split
rem workspace is about 1.4 GB (startup needs about 1.6 GB free VRAM before
rem allocating it on the 20 GB card); a request needs input + MAX_TOKENS +
rem 16 draft slots inside CAPACITY (about 128K prompt with MAX_TOKENS=32768;
rem the engine shortens the output budget for longer prompts).
rem If the engine reports "insufficient free VRAM", step down to 131072,
rem or set GLIMMER_CHUNK=512 before starting this script (halves the split
rem workspace; 512 is a supported chunk size).
set "CAPACITY=163840"
rem Output budget for one reply, INCLUDING hidden thinking. The engine stops
rem at this token count even if the model is still thinking, which leaves no
rem visible answer. 32768 gives long answers room; a prompt leaves
rem CAPACITY - prompt - 16 tokens for output, and the engine shortens the
rem budget automatically when a long prompt leaves less room than this.
set "MAX_TOKENS=32768"
rem Default reasoning effort: off | low | medium | high | xhigh.
rem The chat's Reasoning menu can pick Off/Low/Medium/High/Max per conversation
rem (sent as none/low/medium/high/xhigh for Muse Glimmer). This value is the
rem engine default when a client does not ask for one.
rem This model's template maps low=8, medium=32, high=256, xhigh=512 thinking
rem strength. xhigh with the old 2048 budget spent every token on thought and
rem returned "finish=length" with no body. medium is the balanced default.
set "REASONING_EFFORT=medium"

rem ---------------- Optional control vector ----------------
rem Refusal-direction vector (.gguf): empty = skip, or full path.
set "CVEC=D:\Strata-glimmer\models\glimmer\Muse-Glimmer-1.5-30B-refusal-direction.gguf"
rem Vector scale factor; empty = engine default.
set "CVEC_SCALE="

rem ---------------- Image encoder memory ----------------
rem The vision tower is about 7.7 GB in CPU float32 when the GPU is full.
rem Release those tensors after this many seconds without an image request
rem (the next image reloads them); 0 keeps them resident for fastest first image.
set "VISION_IDLE=300"

rem ---------------- Dependency checks ----------------
"%PYTHON%" -c "import tokenizers, jinja2" >nul 2>nul
if errorlevel 1 (
    echo Installing Python dependencies: tokenizers, jinja2 ...
    "%PYTHON%" -m pip install --disable-pip-version-check "tokenizers>=0.22.2" "jinja2>=3.1.6,<4"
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
set "ENGINE_ARGS=--model-dir %MODEL_DIR% --runner %RUNNER% --gpus %GPUS% --capacity %CAPACITY% --max-tokens %MAX_TOKENS% --reasoning-effort %REASONING_EFFORT% --vision-idle %VISION_IDLE%"
if defined GGUF set "ENGINE_ARGS=!ENGINE_ARGS! --gguf %GGUF%"
if defined DRAFT_GGUF set "ENGINE_ARGS=!ENGINE_ARGS! --draft-gguf %DRAFT_GGUF%"
if defined CVEC (
    if defined CVEC_SCALE (
        set "ENGINE_ARGS=!ENGINE_ARGS! --cvec !CVEC! --cvec-scale !CVEC_SCALE!"
    ) else (
        set "ENGINE_ARGS=!ENGINE_ARGS! --cvec !CVEC!"
    )
)
if defined API_KEY set "ENGINE_ARGS=!ENGINE_ARGS! --api-key %API_KEY%"

rem ---------------- serve / chat modes ----------------
if /i "%MODE%"=="serve" (
    cd /d "D:\Strata-glimmer\engine\src\glimmer15"
    echo Serving OpenAI-compatible API on http://%ENGINE_HOST%:%ENGINE_PORT%/v1 ...
    "%PYTHON%" glimmer_serve.py serve !ENGINE_ARGS! --host %ENGINE_HOST% --port %ENGINE_PORT%
    goto :end
)
if /i "%MODE%"=="chat" (
    cd /d "D:\Strata-glimmer\engine\src\glimmer15"
    "%PYTHON%" glimmer_serve.py chat !ENGINE_ARGS!
    goto :end
)

rem ---------------- console mode ----------------
rem Both servers run hidden in the background and write to log files, so only
rem this launcher window is shown. Nothing logs into it.
set "LOG_DIR=D:\Strata-glimmer\logs"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

rem 1) Engine: start it in the background unless it already answers.
curl.exe -s -o nul -w "%%{http_code}" --max-time 3 http://127.0.0.1:%ENGINE_PORT%/health > "%TEMP%\glimmer-health.txt" 2>nul
set /p ENGINE_CODE=<"%TEMP%\glimmer-health.txt"
if "!ENGINE_CODE!"=="200" (
    echo Engine already running on port %ENGINE_PORT%.
    goto :host
)
rem The health port opens only after ~17 GB of weights finish verifying. Do
rem not start a second engine while the first is still loading: two runners
rem would compete for the 20 GB card and can make startup look hung.
tasklist /FI "IMAGENAME eq glimmer_runner.exe" 2>nul | find /I "glimmer_runner.exe" >nul
if not errorlevel 1 goto :engine_loading
echo Starting glimmer engine on port %ENGINE_PORT% (first load verifies ~17 GB of weights, about a minute) ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%PYTHON%' -ArgumentList 'glimmer_serve.py serve !ENGINE_ARGS! --host %ENGINE_HOST% --port %ENGINE_PORT%' -WorkingDirectory 'D:\Strata-glimmer\engine\src\glimmer15' -WindowStyle Hidden -RedirectStandardOutput '%LOG_DIR%\engine.out.log' -RedirectStandardError '%LOG_DIR%\engine.err.log'"
goto :wait_init
:engine_loading
echo A glimmer_runner.exe is already starting or serving; waiting for port %ENGINE_PORT% instead of starting another model ...
:wait_init

rem 2) Wait until the engine answers (up to ~5 minutes).
set /a WAIT_TRIES=0
:wait_engine
ping -n 6 127.0.0.1 >nul
curl.exe -s -o nul -w "%%{http_code}" --max-time 3 http://127.0.0.1:%ENGINE_PORT%/health > "%TEMP%\glimmer-health.txt" 2>nul
set /p ENGINE_CODE=<"%TEMP%\glimmer-health.txt"
if "!ENGINE_CODE!"=="200" goto :host
set /a WAIT_TRIES+=1
if !WAIT_TRIES! lss 60 goto :wait_engine
echo [X] Engine did not become ready in time. See "%LOG_DIR%\engine.err.log".
type "%LOG_DIR%\engine.err.log" 2>nul
pause
goto :end

rem 3) Web UI host: adopts the engine via STRATA_SERVER_URL.
:host
curl.exe -s -o nul -w "%%{http_code}" --max-time 3 http://127.0.0.1:%APP_PORT%/api/health > "%TEMP%\strata-host-health.txt" 2>nul
set /p HOST_CODE=<"%TEMP%\strata-host-health.txt"
if "!HOST_CODE!"=="200" (
    echo Strata web UI already running on port %APP_PORT%.
    goto :open
)
echo Starting Strata web UI on http://127.0.0.1:%APP_PORT%/ ...
set "STRATA_SERVER_URL=http://127.0.0.1:%ENGINE_PORT%"
set "STRATA_REAL_ENGINE=1"
set "STRATA_SERVER_KEY=%API_KEY%"
set "STRATA_PORT=%APP_PORT%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath 'node' -ArgumentList 'server/index.mjs --dist dist' -WorkingDirectory 'D:\Strata-glimmer\app\host' -WindowStyle Hidden -RedirectStandardOutput '%LOG_DIR%\host.out.log' -RedirectStandardError '%LOG_DIR%\host.err.log'"

rem 4) Wait until the host listens, then open the browser.
set /a WAIT_TRIES=0
:wait_host
ping -n 4 127.0.0.1 >nul
curl.exe -s -o nul -w "%%{http_code}" --max-time 3 http://127.0.0.1:%APP_PORT%/ > "%TEMP%\strata-host.txt" 2>nul
set /p HOST_CODE=<"%TEMP%\strata-host.txt"
if "!HOST_CODE!"=="200" goto :open
set /a WAIT_TRIES+=1
if !WAIT_TRIES! lss 40 goto :wait_host
echo [!] Host did not answer on port %APP_PORT% yet - opening the browser anyway.
:open
if not defined STRATA_NO_BROWSER start "" http://127.0.0.1:%APP_PORT%/
echo.
echo Strata console:  http://127.0.0.1:%APP_PORT%/
echo Engine API:      http://127.0.0.1:%ENGINE_PORT%/v1/chat/completions
echo LAN API:         http://[this-PC-LAN-IP]:%ENGINE_PORT%/v1/chat/completions  (ENGINE_HOST=%ENGINE_HOST%)
echo Engine and web UI run hidden in the background; logs are in %LOG_DIR%.
echo Closing this window does not stop them.
if not defined STRATA_NO_PAUSE timeout /t 10 >nul

:end
endlocal