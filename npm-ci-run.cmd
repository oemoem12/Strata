@echo off
rem npm ci without the (currently down) local proxy.
set HTTP_PROXY=
set HTTPS_PROXY=
set http_proxy=
set https_proxy=
set ALL_PROXY=
set all_proxy=
set NO_PROXY=
set no_proxy=
cd /d D:\Strata-glimmer\app\host
call npm ci --no-audit --no-fund
echo NPM_CI_EXIT=%errorlevel%