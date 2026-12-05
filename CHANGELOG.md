# 更新日志

## v3.0.0 — 2026-12-05

首个公开版本。核心目标是"让 agent 用一条命令完成格式转换"，而不是让人查 ffmpeg 文档。

### 新增

- **26 个子命令**：`probe` `doctor` `setup` `codecs` `formats` `convert` `compress` `audio`
  `img` `img2pdf` `merge` `mux` `mix` `cover` `tag` `hls` `stabilize` `seq` `batch`
  `frames` `doc2pdf` `pdf2docx` `pdf2text` `pdf2img` `pdfinfo` `mkv`
- **视频容器 30 种**，含 rm/rmvb、asf、vob、dat、m2v、f4v、3g2、dv、swf 等冷门格式
- **音频容器 24 种**，含 ra、mmf、au、caf、amr-wb、truehd、lc3 等
- **编码器直连**：`--encoder` / `--aencoder` 接受简称或任意 ffmpeg 原生编码器名
  （`libx264` `h264_nvenc` `hevc_qsv` `h264_mf` `rv20` `dca` `real_144` …）
- **硬件编码自动探测**：AMD AMF / NVIDIA NVENC / Intel QSV / Windows Media Foundation，
  失败自动回退软件编码
- **HLS 切片**：自动同时设置 GOP 与强制关键帧，硬件编码器也能正确切片
- **视频防抖**：两遍 vidstab（detect → transform），第二遍补锐度
- **文档链路**：Office COM 转 PDF（排版最准）、pymupdf 处理 PDF、pdf2docx 转 Word

### 设计

- **能重封装绝不重编码**：`--mode auto` 判断编码兼容性，兼容时只换容器，秒级完成
- **质量参数按编码器类型分流**：CRF 系用 `-crf`+`-preset`，MPEG 系用 `-q:v`，硬件用码率+QP
- **失败要说人话**：找不到 ffmpeg 直接给安装命令；硬件挂了自动回退并提示
- **转完给校验**：输出与源时长偏差超阈值时警告

### 修复

- 指定 `--encoder` 时曾被自动判定成"重封装"，参数被静默丢弃 → 现在强制重编码
- 硬件编码器忽略 `-force_key_frames` 导致 HLS 只切 1 段 → 同时给 `-g`
- 非方形图片转 ICO 生成畸形尺寸（9×16 等）→ 先补方形画布，输出标准 16→256
- 变帧率素材拼接被误判为"参数不一致" → 帧率差 <5% 仍走无损拼接
- 硬字幕烧录给硬件编码器传 `-crf` 导致码率暴涨 → 改用硬件专用参数

### 依赖

- ffmpeg 4.0+（自动发现：环境变量 → config.json → PATH → 常见目录）
- Python 3.9+（视频/音频/图片转换只用标准库）
- 可选：`pymupdf` `pillow` `pywin32` `pdf2docx`（文档与 PDF 功能）、MKVToolNix（`mkv` 子命令）
