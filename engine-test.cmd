@echo off
setlocal
set "MODEL_DIR=D:\Strata-glimmer\models\glimmer"
set "RUNNER=D:\Strata-glimmer\engine\src\glimmer15\build\glimmer_runner.exe"
cd /d D:\Strata-glimmer\engine\src\glimmer15
python -u glimmer_serve.py serve --model-dir "%MODEL_DIR%" --runner "%RUNNER%" --gpus 1 --capacity 12288 --max-tokens 2048 --reasoning-effort low --host 127.0.0.1 --port 18000
echo SERVE_EXIT=%errorlevel%