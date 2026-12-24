@echo off
rem Configure strata_glimmer15 on Windows (MSVC + CUDA 13, sm_86)
rem MSBuild chokes on duplicate-case env vars (NO_PROXY vs no_proxy); clear proxies for the local build.
set "ALL_PROXY="
set "HTTP_PROXY="
set "http_proxy="
set "HTTPS_PROXY="
set "https_proxy="
set "NO_PROXY="
set "no_proxy="
call "d:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
cmake -S "D:\Strata-glimmer\engine\src\glimmer15" -B "D:\Strata-glimmer\engine\src\glimmer15\build" ^
  -DCMAKE_BUILD_TYPE=Release ^
  -DGLIMMER_CUDA=ON ^
  -DGLIMMER_GGUF=ON ^
  -DCMAKE_CUDA_ARCHITECTURES=86 ^
  -DOPENSSL_ROOT_DIR="C:\Program Files\OpenSSL-Win64" ^
  -DOPENSSL_INCLUDE_DIR="C:\Program Files\OpenSSL-Win64\include" ^
  -DOPENSSL_CRYPTO_LIBRARY="C:\Program Files\OpenSSL-Win64\lib\VC\x64\MD\libcrypto.lib"