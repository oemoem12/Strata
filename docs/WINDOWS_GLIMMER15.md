# Strata x Muse Glimmer 1.5 30B — Windows 便携启动包

**版本 / Version:** `v0.2.29-win-glimmer15`  
**发布页 / Release:** https://github.com/oemoem12/Strata/releases/tag/v0.2.29-win-glimmer15

[中文使用说明](#中文使用说明) | [English Guide](#english-guide)

---

# 中文使用说明

## 包内文件

```text
Strata-Glimmer15-Windows\
├─ START-HERE.bat             模型下载/切换向导（首次使用先运行它）
├─ Start-Glimmer.bat          Windows 启动脚本（OpenAI 兼容 API / 交互聊天）
├─ tools\set-glimmer-model.ps1  向导用来更新 Start-Glimmer.bat 模型路径的脚本
├─ README.md                  本双语文档
├─ LICENSE                    Strata 项目 MIT 许可证
├─ engine\
│  ├─ glimmer_runner.exe      Glimmer 1.5 推理引擎（Windows x64，RTX 3080 / sm_86）
│  ├─ glimmer_serve.py        OpenAI 兼容 API 服务（Python）
│  ├─ glimmer_protocol.py     消息与工具调用协议
│  ├─ glimmer_vision.py       图像编码（CPU 视觉塔；需要 torch 等可选包）
│  ├─ libcrypto-3-x64.dll     OpenSSL 运行库（引擎依赖）
│  └─ VCOMP140.DLL            MSVC OpenMP 运行库
└─ models\                    模型下载目录（由 START-HERE.bat 创建）
```

## 系统要求

- Windows 10 / 11 x64
- NVIDIA 显卡：RTX 3080 20GB（本引擎按 `sm_86` 编译）。`CAPACITY=163840`（160K）约占用 18.4 GB 显存，需要 20GB 显存；显存不足时把 `CAPACITY` 降到 `131072` / `114688` / `98304` / `65536`，或在启动前设 `GLIMMER_CHUNK=512` 把分块工作区减半。
- 内存：建议 32GB。权重从磁盘映射读取、上传显卡后主机映射即释放，引擎空载工作集约 165MB；识图时 CPU 视觉塔约占 7.7GB，停止发图 `VISION_IDLE` 秒后自动释放并归还物理内存（32GB 机器实测空闲可用内存约 22GB）。
- 磁盘：Packed INT4 约 19GB；GGUF 选项约 14–17GB（另含 tokenizer、视觉 shard 等共享文件）。
- Python 3.10 或更新版本（启动脚本首次运行会自动 `pip install tokenizers jinja2`，需要联网一次）。
- 识图可选依赖：`torch`、`torchvision>=0.27`、`Pillow`、`safetensors`（仅发图时需要；已验证 `torch 2.12.1+cpu` / `torchvision 0.27.1+cpu`）。纯文本对话不依赖这些包。
- 如果提示缺少 `VCOMP140.DLL`，安装 [Microsoft Visual C++ 2015-2022 Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe)（包内已附带该文件，通常可直接使用）。

## 1. 下载 / 选择模型（推荐用 START-HERE.bat）

双击 **`START-HERE.bat`**，按菜单选择（默认从 hf-mirror.com 下载，支持断点续传；已下载的文件会跳过/可复用）：

| 选项 | 模型 | 大小 | 模型目录 | 说明 |
| --- | --- | ---: | --- | --- |
| `1` | Packed INT4（+ DFlash-2 助手） | 约 19GB | `models\glimmer` | 质量最好，默认推荐 |
| `2` | GSQ-RCO GGUF IQ3_XXS（+ DFlash-2 draft） | 约 16GB | `models\glimmer-gguf-iq3xxs` | 质量/体积均衡 |
| `3` | GSQ-RCO GGUF IQ2_XS（+ DFlash-2 draft） | 约 14GB | `models\glimmer-gguf-iq2xs` | 体积最小 |
| `4` | GSQ-RCO GGUF IQ3_S（+ DFlash-2 draft） | 约 17GB | `models\glimmer-gguf-iq3s` | GGUF 中质量更高 |
| `0` | 退出 | — | — | |

向导会自动完成：

1. 检查 Python 与 `huggingface_hub`（缺失时自动安装）；
2. 下载所选模型的全部所需文件，包括拒绝方向向量 `Muse-Glimmer-1.5-30B-refusal-direction.gguf`；GGUF 选项还会带上 `packed-int4` 的 tokenizer/模板/视觉 shard 和 `dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf` draft；
3. 调用 `tools\set-glimmer-model.ps1` 更新 `Start-Glimmer.bat` 中的 `MODEL_DIR`、`CVEC`、`GGUF`、`DRAFT_GGUF`，使启动脚本按所选模型启动；
4. 询问是否立即启动 `Start-Glimmer.bat`。

之后随时可以再次运行 `START-HERE.bat` 切换模型。

### 手动下载（可选）

模型仓库（Hugging Face 国内镜像）：

https://hf-mirror.com/alesha-pro/Muse-Glimmer-1.5-30B-Uncensored-Strata

Packed INT4 整个仓库约 19GB，下载到 `models\glimmer\` 后目录结构为：

```text
models\glimmer\
├─ Muse-Glimmer-1.5-30B-refusal-direction.gguf    拒绝方向向量
├─ packed-int4\
│  ├─ tokenizer.json / tokenizer_config.json / chat_template.jinja
│  ├─ config.json / processor_config.json / generation_config.json
│  ├─ model-00001-of-00004.safetensors ... model-00004-of-00004.safetensors
│  └─ （其余量化配置文件）
├─ packed-int4-assistant\
│  ├─ model.safetensors
│  └─ （其余配置文件）
└─ gsq-rco-gguf\                                  （仅 GGUF 选项需要）
   ├─ Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf（或 IQ2_XS / IQ3_S）
   └─ dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf
```

命令行下载（推荐，支持断点续传）：

```bat
pip install "huggingface_hub>=1,<2"
set HF_ENDPOINT=https://hf-mirror.com
python -m huggingface_hub.cli.hf download alesha-pro/Muse-Glimmer-1.5-30B-Uncensored-Strata --local-dir models\glimmer --max-workers 2
```

用浏览器下载时，在 "Files and versions" 中下载 `packed-int4`、`packed-int4-assistant`（GGUF 还需要 `gsq-rco-gguf` 中对应的量化模型、`dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf`，以及 `packed-int4\model-00004-of-00004.safetensors`、`packed-int4\*.json`、`packed-int4\chat_template.jinja`）和向量文件，保持子目录结构不变。

> 说明：模型仓库里的 `gsq-rco-gguf\mmproj-*.gguf` 是 llama.cpp 用的视觉投影文件，本引擎不使用，可不下；识图使用 `packed-int4\model-00004-of-00004.safetensors` 中的视觉塔权重。

## 2. 启动

双击 **`Start-Glimmer.bat`**（首次建议先运行 `START-HERE.bat` 下载模型）。

- 默认 `MODE=serve`：在前台启动 OpenAI 兼容 API 服务，监听 `0.0.0.0:18000`。
- 首次启动会校验并上传约 17GB 权重，需要约 30–60 秒；看到 `Serving on ('0.0.0.0', 18000)` 即就绪。
- 运行期间请勿关闭窗口；`Ctrl+C` 或关闭窗口即可停止。
- 同一张显卡只能运行一个实例。

接口地址：

- 本机：`http://127.0.0.1:18000/v1`
- 局域网：`http://<本机局域网IP>:18000/v1`

默认 `API_KEY=` 为空，表示**不鉴权**，局域网内任何人都可调用。如需鉴权，在 `Start-Glimmer.bat` 中给 `API_KEY` 填一个值，然后客户端请求带上 `Authorization: Bearer <key>` 或 `x-api-key: <key>`。

如果局域网无法访问，请在 Windows 防火墙中放行 TCP `18000` 端口（专用网络 / 本地子网）。

## 3. API 调用示例

模型名固定为 `muse-glimmer`。

```bat
curl http://127.0.0.1:18000/v1/models
```

```bat
curl -X POST http://127.0.0.1:18000/v1/chat/completions ^
  -H "Content-Type: application/json" ^
  -d "{\"model\":\"muse-glimmer\",\"messages\":[{\"role\":\"user\",\"content\":\"你好\"}],\"max_tokens\":512}"
```

支持 `stream: true` 流式返回。若设置了 `API_KEY`，请加请求头：

```text
Authorization: Bearer <你的API_KEY>
```

其他端点：`GET /health`（不鉴权）、`GET /v1/models`、`GET /v1/status`、`GET /metrics`、`POST /v1/unload`（卸载模型释放显存）、`POST /v1/load`（重新加载）、`POST /v1/shutdown`（停止服务）。

### 识图（可选）

安装识图依赖（纯文本使用可跳过）：

```bat
python -m pip install torch "torchvision>=0.27" pillow safetensors
```

请求中使用 OpenAI 格式的 `image_url`（仅支持 base64 的 PNG / JPEG / WebP data URL，不支持 URL 抓取和视频）：

```bat
curl -X POST http://127.0.0.1:18000/v1/chat/completions ^
  -H "Content-Type: application/json" ^
  -d "{\"model\":\"muse-glimmer\",\"messages\":[{\"role\":\"user\",\"content\":[{\"type\":\"text\",\"text\":\"描述这张图\"},{\"type\":\"image_url\",\"image_url\":{\"url\":\"data:image/png;base64,...\"}}]}],\"max_tokens\":512,\"reasoning_effort\":\"none\"}"
```

- 首次发图会加载约 7.7GB CPU float32 视觉权重并导入 torch，较慢（数十秒）；之后同一张图/相同网格走缓存。
- 默认 `VISION_IDLE=300`：连续 300 秒没有图片请求后自动释放视觉权重并归还物理内存，下次发图会重新加载；设为 `0` 可保持常驻（首图更快但持续占用约 7.7GB 内存）。
- 单图限制：解码后 8MiB、16MP、单边 16384px；单次请求最多 8 张图、总计 8192 视觉 token（多图时自动均分预算）。
- 30B 模型已占满 20GB 显存，视觉编码自动在 CPU 上运行。

## 4. Start-Glimmer.bat 常用设置

打开 BAT 可直接修改以下参数并保存：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `MODE` | `serve` | `serve` = OpenAI 兼容 API；`chat` = 在本窗口交互聊天 |
| `ENGINE_HOST` | `0.0.0.0` | `0.0.0.0` 允许局域网访问；`127.0.0.1` 仅本机 |
| `ENGINE_PORT` | `18000` | API 端口 |
| `API_KEY` | 空 | 留空不鉴权；填写后启用 Bearer / x-api-key 鉴权 |
| `MODEL_DIR` | `models\glimmer` | 模型目录，由 `START-HERE.bat` 自动更新 |
| `GGUF` / `DRAFT_GGUF` | 空 | GGUF 量化模型与 DFlash-2 draft 路径，由 `START-HERE.bat` 写入；Packed INT4 时为空 |
| `CAPACITY` | `163840` | 上下文长度（最高 262144）。显存不足时按 `131072` → `114688` → `98304` → `65536` 递减 |
| `MAX_TOKENS` | `32768` | 单次输出上限（**包含隐藏思考**）；提示词较长时引擎会自动下调 |
| `REASONING_EFFORT` | `medium` | 默认思考强度：`off` / `low` / `medium` / `high` / `xhigh` |
| `VISION_IDLE` | `300` | 识图空闲多少秒后释放视觉权重并归还内存；`0` = 常驻不释放 |
| `CVEC` | 拒绝向量路径 | 留空则跳过拒绝方向向量 |
| `PYTHON` | `python` | Python 解释器命令，可填完整路径 |

KV 缓存：Glimmer 全局 KV 缓存固定为 4-bit（KV32），解码局部缓存为 BF16，使用 CUDA 内核内置宽度，没有运行时开关；`KV_BITS=4` 仅为说明用变量。GGUF 模型可用 `--kv-type`（`q4` / `int8` / `auto`，GGUF 默认 `int8`）和 `--vram-budget`（如 `12G`）微调，需手工在 `Start-Glimmer.bat` 的 `ENGINE_ARGS` 中添加。

### v0.2.29 主要更新

- **识图在 Windows 上可用**：CPU 视觉塔、多图 8192 token 预算均分、按 `(图片, 网格)` 缓存 embedding；空闲 `VISION_IDLE` 秒后自动释放约 7.7GB 视觉权重并把内存还给系统。
- **内存占用大幅下降**：权重 shard 改为 Win32 文件映射（只读文件后备页），runner 上传显卡后立即释放主机映射；引擎从旧版可用内存约 1.9GB 提升到空闲约 22GB（32GB 内存机器实测），runner 工作集约 165MB。
- **START-HERE.bat 模型向导**：只保留 Glimmer 引擎，提供 4 个模型下载选项（Packed INT4 / GGUF IQ3_XXS / IQ2_XS / IQ3_S），下载后自动更新 `Start-Glimmer.bat` 并可直接启动。
- **GGUF + DFlash-2 支持**（`--gguf` / `--draft-gguf`，由向导自动配置）。
- **160K 上下文 / 32K 输出 / 五档思考强度**（`off` / `low` / `medium` / `high` / `xhigh`）。
- 发布版 `Start-Glimmer.bat` 默认不包含 API Key（`API_KEY=` 留空）。

### 常见问题

- **提示 Model not found**：确认模型位于对应 `MODEL_DIR`，且 `packed-int4\tokenizer.json` 存在；或重新运行 `START-HERE.bat` 选择模型。
- **提示 GGUF / Assistant model missing**：重新运行 `START-HERE.bat` 对应选项补全文件；Packed INT4 需要 `packed-int4-assistant\model.safetensors`，GGUF 需要 `gsq-rco-gguf\` 下的量化文件与 draft。
- **提示 insufficient free VRAM**：关闭占用显存的其他程序，或把 `CAPACITY` 调低到 `131072` / `114688` / `98304` / `65536`；也可在启动前设置 `GLIMMER_CHUNK=512`。
- **返回 `reasoning_content` 但 `content` 为空**：输出预算被思考耗尽，调高 `MAX_TOKENS` 或降低 `REASONING_EFFORT`。
- **发图报缺少 torch / torchvision / Pillow / safetensors**：执行 `python -m pip install torch "torchvision>=0.27" pillow safetensors`，注意 torchvision 必须 >= 0.27。
- **首次发图很慢 / 发图后内存升高**：CPU 视觉权重约 7.7GB，首次加载与编码需要数十秒；空闲 `VISION_IDLE` 秒后会释放并回收内存（可看日志 `Vision: released encoder weights (idle)`）。想一直保持快速首图可设 `VISION_IDLE=0`。
- **返回 401 invalid or missing API key**：BAT 中设置了 `API_KEY`，请求需带对应请求头。
- **提示缺少 VCOMP140.DLL**：安装 VC++ 2015-2022 Redistributable x64，或确认包内 `engine\VCOMP140.DLL` 未被杀毒软件删除。
- **模型许可与使用条款**：请遵循模型仓库中的 `LICENSE`、`USAGE_POLICY.md` 及当地法律法规。本启动包代码采用 MIT 许可证（见 `LICENSE`）。

---

# English Guide

## Package Contents

```text
Strata-Glimmer15-Windows\
├─ START-HERE.bat             Model download / switch wizard (run this first)
├─ Start-Glimmer.bat          Windows launcher (OpenAI-compatible API / interactive chat)
├─ tools\set-glimmer-model.ps1  Helper used by START-HERE to update Start-Glimmer.bat
├─ README.md                  This bilingual document
├─ LICENSE                    Strata MIT license
├─ engine\
│  ├─ glimmer_runner.exe      Glimmer 1.5 inference engine (Windows x64, RTX 3080 / sm_86)
│  ├─ glimmer_serve.py        OpenAI-compatible API server (Python)
│  ├─ glimmer_protocol.py     Message and tool-call protocol
│  ├─ glimmer_vision.py       Image encoder (CPU vision tower; needs optional torch packages)
│  ├─ libcrypto-3-x64.dll     OpenSSL runtime (engine dependency)
│  └─ VCOMP140.DLL            MSVC OpenMP runtime
└─ models\                    Model directory (created by START-HERE.bat)
```

## Requirements

- Windows 10 / 11 x64
- NVIDIA GPU: RTX 3080 20GB (the engine is built for `sm_86`). `CAPACITY=163840` (160K) uses about 18.4 GB of VRAM, so a 20GB card is required. On insufficient VRAM lower `CAPACITY` to `131072` / `114688` / `98304` / `65536`, or set `GLIMMER_CHUNK=512` before starting to halve the split workspace.
- RAM: 32GB recommended. Weight shards are file-mapped and the host mappings are released after upload, so the idle runner working set is about 165MB. The CPU vision tower uses about 7.7GB while in use and is released (and returned to the OS) after `VISION_IDLE` seconds without image requests; on a 32GB machine about 22GB stays free when idle.
- Disk: about 19GB for Packed INT4; about 14–17GB for the GGUF options (plus shared tokenizer/vision files).
- Python 3.10+ (the launcher runs `pip install tokenizers jinja2` on first run; internet is needed once).
- Optional image dependencies: `torch`, `torchvision>=0.27`, `Pillow`, `safetensors` (only needed for images; verified with `torch 2.12.1+cpu` / `torchvision 0.27.1+cpu`). Text-only chat does not need them.
- If `VCOMP140.DLL` is reported missing, install the [Microsoft Visual C++ 2015-2022 Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe). The DLL is already bundled in `engine\`, so it normally works out of the box.

## 1. Download / Choose a Model (START-HERE.bat recommended)

Double-click **`START-HERE.bat`** and pick an option (downloads come from hf-mirror.com, are resumable, and reuse existing files):

| Option | Model | Size | Model directory | Notes |
| --- | --- | ---: | --- | --- |
| `1` | Packed INT4 (+ DFlash-2 assistant) | ~19GB | `models\glimmer` | Best quality, recommended default |
| `2` | GSQ-RCO GGUF IQ3_XXS (+ DFlash-2 draft) | ~16GB | `models\glimmer-gguf-iq3xxs` | Balanced quality / size |
| `3` | GSQ-RCO GGUF IQ2_XS (+ DFlash-2 draft) | ~14GB | `models\glimmer-gguf-iq2xs` | Smallest |
| `4` | GSQ-RCO GGUF IQ3_S (+ DFlash-2 draft) | ~17GB | `models\glimmer-gguf-iq3s` | Higher quality among the GGUF options |
| `0` | Exit | — | — | |

The wizard will:

1. check Python and `huggingface_hub` (installing the latter if missing);
2. download every file the chosen model needs, including the refusal-direction vector; GGUF options also bring the `packed-int4` tokenizer/template/vision shard and the `dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf` draft;
3. call `tools\set-glimmer-model.ps1` to update `MODEL_DIR`, `CVEC`, `GGUF` and `DRAFT_GGUF` in `Start-Glimmer.bat` so the launcher starts that model;
4. ask whether to start `Start-Glimmer.bat` right away.

Run `START-HERE.bat` again at any time to switch models.

### Manual download (optional)

Model repository (Hugging Face mirror):

https://hf-mirror.com/alesha-pro/Muse-Glimmer-1.5-30B-Uncensored-Strata

The whole Packed INT4 repository is about 19GB. Extracted into `models\glimmer\` it looks like this:

```text
models\glimmer\
├─ Muse-Glimmer-1.5-30B-refusal-direction.gguf    refusal-direction vector
├─ packed-int4\
│  ├─ tokenizer.json / tokenizer_config.json / chat_template.jinja
│  ├─ config.json / processor_config.json / generation_config.json
│  ├─ model-00001-of-00004.safetensors ... model-00004-of-00004.safetensors
│  └─ (other quantization config files)
├─ packed-int4-assistant\
│  ├─ model.safetensors
│  └─ (other config files)
└─ gsq-rco-gguf\                                  (GGUF options only)
   ├─ Muse-Glimmer-1.5-30B-GSQ-RCO-IQ3_XXS.gguf (or IQ2_XS / IQ3_S)
   └─ dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf
```

Command-line download (resumable):

```bat
pip install "huggingface_hub>=1,<2"
set HF_ENDPOINT=https://hf-mirror.com
python -m huggingface_hub.cli.hf download alesha-pro/Muse-Glimmer-1.5-30B-Uncensored-Strata --local-dir models\glimmer --max-workers 2
```

With a browser, open "Files and versions" and download `packed-int4`, `packed-int4-assistant` (for GGUF also the chosen file in `gsq-rco-gguf`, `dflash-Muse-Glimmer-1.5-30B-Q4_K.gguf`, plus `packed-int4\model-00004-of-00004.safetensors`, `packed-int4\*.json` and `packed-int4\chat_template.jinja`) and the vector file, keeping the folder structure unchanged.

> Note: `gsq-rco-gguf\mmproj-*.gguf` in the repository is a llama.cpp vision projector. This engine does not use it; images are encoded by the vision tower in `packed-int4\model-00004-of-00004.safetensors`.

## 2. Start

Double-click **`Start-Glimmer.bat`** (run `START-HERE.bat` first to download a model).

- The default is `MODE=serve`: it runs the OpenAI-compatible API server in this console on `0.0.0.0:18000`.
- The first start verifies and uploads about 17GB of weights and takes roughly 30–60 seconds. When you see `Serving on ('0.0.0.0', 18000)`, the server is ready.
- Keep the console window open while using it. Press `Ctrl+C` or close the window to stop.
- Only one instance can run on the card at a time.

Endpoints:

- Local: `http://127.0.0.1:18000/v1`
- LAN: `http://<this-PC-LAN-IP>:18000/v1`

`API_KEY=` is empty by default, which means **no authentication**: anyone on the local network can call the API. To require a key, set `API_KEY` in `Start-Glimmer.bat` and send `Authorization: Bearer <key>` or `x-api-key: <key>` from clients.

If the LAN address is unreachable, allow inbound TCP port `18000` in Windows Firewall (Private / LocalSubnet).

## 3. API Examples

The model name is always `muse-glimmer`.

```bat
curl http://127.0.0.1:18000/v1/models
```

```bat
curl -X POST http://127.0.0.1:18000/v1/chat/completions ^
  -H "Content-Type: application/json" ^
  -d "{\"model\":\"muse-glimmer\",\"messages\":[{\"role\":\"user\",\"content\":\"Hello\"}],\"max_tokens\":512}"
```

Streaming with `stream: true` is supported. If you set `API_KEY`, add:

```text
Authorization: Bearer <your-API_KEY>
```

Other endpoints: `GET /health` (no auth), `GET /v1/models`, `GET /v1/status`, `GET /metrics`, `POST /v1/unload` (free VRAM while keeping the HTTP server), `POST /v1/load` (reload the model), `POST /v1/shutdown` (stop the server).

### Images (optional)

Install the image dependencies (skip for text-only use):

```bat
python -m pip install torch "torchvision>=0.27" pillow safetensors
```

Send an OpenAI-style `image_url` part (inline base64 PNG / JPEG / WebP data URLs only; no URL fetching or video):

```bat
curl -X POST http://127.0.0.1:18000/v1/chat/completions ^
  -H "Content-Type: application/json" ^
  -d "{\"model\":\"muse-glimmer\",\"messages\":[{\"role\":\"user\",\"content\":[{\"type\":\"text\",\"text\":\"Describe this image\"},{\"type\":\"image_url\",\"image_url\":{\"url\":\"data:image/png;base64,...\"}}]}],\"max_tokens\":512,\"reasoning_effort\":\"none\"}"
```

- The first image imports torch, loads about 7.7GB of CPU float32 vision weights and encodes, so it takes tens of seconds. The same image at the same grid is cached afterwards.
- Default `VISION_IDLE=300`: after 300 seconds without image requests the vision weights are released and physical RAM is returned to the OS; the next image reloads them. Set it to `0` to keep them resident for faster first images (uses about 7.7GB RAM continuously).
- Limits: 8MiB decoded, 16 megapixels and 16384 pixels per side per image; at most 8 images and 8192 visual tokens per request (the budget is split across images).
- The 30B model fills the 20GB card, so the vision encoder runs on the CPU automatically.

## 4. Start-Glimmer.bat Settings

Edit the BAT file and save it to change these values:

| Parameter | Default | Meaning |
| --- | --- | --- |
| `MODE` | `serve` | `serve` = OpenAI-compatible API; `chat` = interactive chat in this window |
| `ENGINE_HOST` | `0.0.0.0` | `0.0.0.0` exposes the API to the LAN; `127.0.0.1` keeps it local-only |
| `ENGINE_PORT` | `18000` | API port |
| `API_KEY` | empty | Empty = no auth; set a value to require Bearer / x-api-key auth |
| `MODEL_DIR` | `models\glimmer` | Model directory; updated by `START-HERE.bat` |
| `GGUF` / `DRAFT_GGUF` | empty | GGUF target and DFlash-2 draft paths, written by `START-HERE.bat`; empty for Packed INT4 |
| `CAPACITY` | `163840` | Context length (up to 262144). On insufficient VRAM step down: `131072` → `114688` → `98304` → `65536` |
| `MAX_TOKENS` | `32768` | Per-reply output budget (**includes hidden thinking**); shortened automatically for long prompts |
| `REASONING_EFFORT` | `medium` | Default thinking effort: `off` / `low` / `medium` / `high` / `xhigh` |
| `VISION_IDLE` | `300` | Seconds without image requests before vision weights are released; `0` keeps them resident |
| `CVEC` | refusal vector path | Empty = skip the refusal-direction vector |
| `PYTHON` | `python` | Python command; can be a full path |

KV cache: Glimmer keeps the global KV cache at 4 bits (KV32) and the local decode ring at BF16. Both widths are fixed in the CUDA kernels; there is no runtime switch. `KV_BITS=4` is informational only. For GGUF models `--kv-type` (`q4` / `int8` / `auto`, `int8` by default for GGUF) and `--vram-budget` (for example `12G`) can be added to `ENGINE_ARGS` in `Start-Glimmer.bat` manually.

### What's new in v0.2.29

- **Images work on Windows**: CPU vision tower, multi-image 8192-token budget sharing, embedding cache keyed by `(image, grid)`, and automatic release of the ~7.7GB vision weights after `VISION_IDLE` seconds.
- **Much lower memory use**: weight shards use Win32 file mappings (read-only file-backed pages), and the runner releases host mappings after uploading to the GPU. On a 32GB machine free RAM went from about 1.9GB to about 22GB when idle; the runner working set is about 165MB.
- **Model wizard in START-HERE.bat**: Glimmer only, four download choices (Packed INT4 / GGUF IQ3_XXS / IQ2_XS / IQ3_S), then updates `Start-Glimmer.bat` automatically and offers to start it.
- **GGUF + DFlash-2 support** (`--gguf` / `--draft-gguf`, configured by the wizard).
- **160K context / 32K output / five reasoning levels** (`off` / `low` / `medium` / `high` / `xhigh`).
- The release `Start-Glimmer.bat` ships without an API key (`API_KEY=` empty).

### Troubleshooting

- **"Model not found"**: make sure the model is in the selected `MODEL_DIR` and `packed-int4\tokenizer.json` exists, or run `START-HERE.bat` again.
- **"GGUF / Assistant model missing"**: run `START-HERE.bat` and pick the matching option to complete the files. Packed INT4 needs `packed-int4-assistant\model.safetensors`; GGUF needs the quantized file and draft under `gsq-rco-gguf\`.
- **"insufficient free VRAM"**: close other GPU users, or lower `CAPACITY` to `131072` / `114688` / `98304` / `65536`; you can also set `GLIMMER_CHUNK=512` before starting.
- **`reasoning_content` is present but `content` is empty**: hidden thinking used up the output budget. Raise `MAX_TOKENS` or lower `REASONING_EFFORT`.
- **Image request reports missing torch / torchvision / Pillow / safetensors**: run `python -m pip install torch "torchvision>=0.27" pillow safetensors`; torchvision must be >= 0.27.
- **First image is slow / memory rises after an image**: the CPU vision weights are about 7.7GB and take tens of seconds to load and encode. After `VISION_IDLE` seconds without images they are released and memory is reclaimed (look for `Vision: released encoder weights (idle)`). Set `VISION_IDLE=0` to keep them resident.
- **401 "invalid or missing API key"**: `API_KEY` is set in the BAT; send the matching header with the request.
- **"VCOMP140.DLL is missing"**: install the VC++ 2015-2022 Redistributable x64, or check that `engine\VCOMP140.DLL` was not removed by antivirus software.
- **Model license and usage**: follow the `LICENSE`, `USAGE_POLICY.md`, and local laws. The launcher package code is MIT licensed (see `LICENSE`).
