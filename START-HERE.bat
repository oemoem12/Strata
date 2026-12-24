@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
rem =====================================================================
rem  Muse Glimmer 1.5 30B (Strata, Windows) - model setup
rem
rem  Pick a model below. The script downloads it from Hugging Face
rem  (hf-mirror.com mirror), then updates MODEL_DIR / CVEC / GGUF /
rem  DRAFT_GGUF in Start-Glimmer.bat so that launcher starts this model.
rem  Run this script again at any time to switch models.
rem =====================================================================
title Muse Glimmer 1.5 30B - Model Setup
cd /d "%~dp0"

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

rem ---------------- Network and Python ----------------
set "HTTP_PROXY="
set "HTTPS_PROXY="
set "ALL_PROXY="
set "http_proxy="
set "https_proxy="
set "all_proxy="
set "HF_ENDPOINT=https://hf-mirror.com"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "PYTHON=python"
if exist "D:\Program Files\Python313\python.exe" set "PYTHON=D:\Program Files\Python313\python.exe"

set "REPO=alesha-pro/Muse-Glimmer-1.5-30B-Uncensored-Strata"
set "VECTOR_NAME=Muse-Glimmer-1.5-30B-refusal-direction.gguf"
set "DRAFT_NAME=dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf"

:menu
cls
echo.
echo  ================================================================
echo    Muse Glimmer 1.5 30B  -  choose a model to download / use
echo  ================================================================
echo.
echo    [1] Packed INT4        best quality       about 19 GB
echo        -^> models\glimmer
echo    [2] GSQ-RCO GGUF IQ3_XXS  balanced       about 16 GB
echo        -^> models\glimmer-gguf-iq3xxs
echo    [3] GSQ-RCO GGUF IQ2_XS   smallest       about 14 GB
echo        -^> models\glimmer-gguf-iq2xs
echo    [4] GSQ-RCO GGUF IQ3_S    higher quality about 17 GB
echo        -^> models\glimmer-gguf-iq3s
echo.
echo    [0] Exit
echo.
echo  All options include the refusal-direction vector and the DFlash-2
echo  draft (GGUF options) needed by Start-Glimmer.bat.
echo.
set "CHOICE="
set /p "CHOICE=Select [1-4, 0=exit]: "
if "!CHOICE!"=="0" goto :end
if "!CHOICE!"=="1" goto :pick_packed
if "!CHOICE!"=="2" goto :pick_iq3xxs
if "!CHOICE!"=="3" goto :pick_iq2xs
if "!CHOICE!"=="4" goto :pick_iq3s
echo.
echo  Invalid choice. Enter 1, 2, 3, 4 or 0.
ping -n 3 127.0.0.1 >nul
goto :menu

:pick_packed
set "LABEL=Packed INT4"
set "MODEL_DIR=!ROOT!\models\glimmer"
set "GGUF="
set "DRAFT_GGUF="
set "CVEC=!MODEL_DIR!\%VECTOR_NAME%"
set "NEED=!MODEL_DIR!\packed-int4\tokenizer.json"
set "INCLUDES=--include packed-int4/* --include packed-int4-assistant/* --include %VECTOR_NAME% --include SHA256SUMS --include LICENSE --include USAGE_POLICY.md"
goto :check_existing

:pick_iq3xxs
set "LABEL=GSQ-RCO GGUF IQ3_XXS"
set "MODEL_DIR=!ROOT!\models\glimmer-gguf-iq3xxs"
set "QUANT=Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf"
goto :pick_gguf

:pick_iq2xs
set "LABEL=GSQ-RCO GGUF IQ2_XS"
set "MODEL_DIR=!ROOT!\models\glimmer-gguf-iq2xs"
set "QUANT=Muse-Glimmer-1.5-30B-GSQ-RCO-IQ2_XS.gguf"
goto :pick_gguf

:pick_iq3s
set "LABEL=GSQ-RCO GGUF IQ3_S"
set "MODEL_DIR=!ROOT!\models\glimmer-gguf-iq3s"
set "QUANT=Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_S.gguf"
goto :pick_gguf

:pick_gguf
set "GGUF=!MODEL_DIR!\gsq-rco-gguf\!QUANT!"
set "DRAFT_GGUF=!MODEL_DIR!\gsq-rco-gguf\%DRAFT_NAME%"
set "CVEC=!MODEL_DIR!\%VECTOR_NAME%"
set "NEED=!MODEL_DIR!\gsq-rco-gguf\!QUANT!"
set "INCLUDES=--include gsq-rco-gguf/!QUANT! --include gsq-rco-gguf/%DRAFT_NAME% --include gsq-rco-gguf/SHA256SUMS --include packed-int4/model-00004-of-00004.safetensors --include packed-int4/*.json --include packed-int4/chat_template.jinja --include %VECTOR_NAME% --include SHA256SUMS --include LICENSE --include USAGE_POLICY.md"
goto :check_existing

:check_existing
if not exist "!NEED!" goto :do_download
echo.
echo  Existing files found in:
echo    !MODEL_DIR!
echo.
set "ANS="
set /p "ANS=Reuse them without downloading? [Y/N]: "
if /i "!ANS!"=="Y" goto :apply
if /i "!ANS!"=="N" goto :do_download
goto :check_existing

:do_download
call :check_python
if errorlevel 1 goto :pause_menu
echo.
echo  Downloading !LABEL! with hf-mirror.com ...
echo    target: !MODEL_DIR!
echo  Large files: an interrupted download resumes when you run this
echo  script again and pick the same option.
echo.
"!PYTHON!" -m huggingface_hub.cli.hf download %REPO% --local-dir "!MODEL_DIR!" --max-workers 2 !INCLUDES!
if errorlevel 1 goto :download_failed
echo.
echo  Download complete.
goto :apply

:download_failed
echo.
echo  [X] Download failed or was interrupted.
echo      Check the network and run START-HERE.bat again; files that
echo      already finished are kept and will not be downloaded twice.
goto :pause_menu

:apply
echo.
echo  Updating Start-Glimmer.bat ...
set "GL_MODEL_DIR=!MODEL_DIR!"
set "GL_CVEC=!CVEC!"
set "GL_GGUF=!GGUF!"
set "GL_DRAFT=!DRAFT_GGUF!"
powershell -NoProfile -ExecutionPolicy Bypass -File "!ROOT!\tools\set-glimmer-model.ps1"
if errorlevel 1 (
    echo.
    echo  [X] Could not update Start-Glimmer.bat.
    goto :pause_menu
)
echo.
echo  Selected model: !LABEL!
echo    MODEL_DIR = !MODEL_DIR!
if defined GGUF echo    GGUF      = !GGUF!
if defined DRAFT_GGUF echo    DRAFT     = !DRAFT_GGUF!
echo    CVEC      = !CVEC!
echo.
set "ANS="
set /p "ANS=Start Start-Glimmer.bat now? [Y/N]: "
if /i "!ANS!"=="Y" (
    call "!ROOT!\Start-Glimmer.bat"
    goto :end
)
if /i "!ANS!"=="N" goto :end
goto :apply_ask

:apply_ask
echo.
set "ANS="
set /p "ANS=Start Start-Glimmer.bat now? [Y/N]: "
if /i "!ANS!"=="Y" (
    call "!ROOT!\Start-Glimmer.bat"
    goto :end
)
if /i "!ANS!"=="N" goto :end
goto :apply_ask

:pause_menu
echo.
pause
goto :menu

:check_python
"!PYTHON!" --version >nul 2>nul
if errorlevel 1 (
    echo.
    echo  [X] Python 3.10 or newer was not found.
    echo      Install it from https://www.python.org/downloads/ ^(check
    echo      "Add python.exe to PATH"^) and run this script again.
    exit /b 1
)
"!PYTHON!" -c "import huggingface_hub" >nul 2>nul
if not errorlevel 1 exit /b 0
echo  Installing huggingface_hub ...
"!PYTHON!" -m pip install --disable-pip-version-check "huggingface_hub>=1,<2"
if errorlevel 1 (
    echo  [X] Could not install huggingface_hub.
    exit /b 1
)
exit /b 0

:end
endlocal
