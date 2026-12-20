@echo off
rem Download Muse Glimmer model via hf-mirror.com, no proxy.
set "HTTP_PROXY="
set "HTTPS_PROXY="
set "http_proxy="
set "https_proxy="
set "ALL_PROXY="
set "NO_PROXY="
set "no_proxy="
set "NODE_USE_ENV_PROXY="
set "HF_ENDPOINT=https://hf-mirror.com"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
hf download alesha-pro/Muse-Glimmer-1.5-30B-Uncensored-Strata --local-dir D:\Strata-glimmer\models\glimmer --max-workers 2
echo DOWNLOAD_EXIT_CODE=%errorlevel%