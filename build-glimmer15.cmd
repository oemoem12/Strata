@echo off
rem Build strata_glimmer15 (Windows, MSVC + CUDA 13, sm_86)
set "ALL_PROXY="
set "HTTP_PROXY="
set "http_proxy="
set "HTTPS_PROXY="
set "https_proxy="
set "NO_PROXY="
set "no_proxy="
call "d:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
cmake --build "D:\Strata-glimmer\engine\src\glimmer15\build" --config Release -j 8
echo BUILD_EXIT_CODE=%errorlevel%