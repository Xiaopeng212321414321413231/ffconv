# 安装与排障

## 1. 安装 ffmpeg

| 平台 | 命令 |
|---|---|
| Windows（winget） | `winget install Gyan.FFmpeg` |
| Windows（scoop） | `scoop install ffmpeg` |
| Windows（手动） | 下载 <https://www.gyan.dev/ffmpeg/builds/> 的 release 包，解压后把 `bin` 加入 PATH |
| macOS | `brew install ffmpeg` |
| Debian / Ubuntu | `sudo apt update && sudo apt install ffmpeg` |
| Arch | `sudo pacman -S ffmpeg` |

验证：

```bash
ffmpeg -version
ffprobe -version
```

两个都要有。只有 ffmpeg 没有 ffprobe 时，`probe` 类命令会失败并提示。

## 2. 安装技能

把 `skill/` 整个目录放到 agent 的技能目录，例如：

```
~/.workbuddy/skills/ffconv/
├── SKILL.md
├── scripts/
└── references/
```

也可以不安装，直接跑 `python skill/scripts/ffconv.py <命令>`。

## 3. 配置工具路径（可选）

ffmpeg 不在 PATH 时，用一次 setup 记住它：

```powershell
python ffconv.py setup --ffmpeg "C:\ffmpeg\bin\ffmpeg.exe" --ffprobe "C:\ffmpeg\bin\ffprobe.exe"
```

写入 `skill/config.json`（已在 .gitignore 中排除，不会提交）。

查找优先级：

1. 环境变量 `FFMPEG_BIN` / `FFPROBE_BIN` / `FFSKILL_PYTHON` / `MKVMERGE_BIN`
2. `config.json`
3. 系统 PATH
4. 常见安装目录（`C:\ffmpeg\bin`、`~/bin`、winget Links、scoop shims、chocolatey bin、`/usr/local/bin`、`/opt/homebrew/bin`）

## 4. 可选依赖

```powershell
pip install pymupdf pillow     # PDF 信息/转图片、图片转 ICO
pip install pdf2docx           # PDF → Word
```

需要 doc2pdf（Office → PDF）时还要装 Microsoft Office（走 COM 接口，排版最准）。

MKV 专用封装需要 MKVToolNix：

```powershell
winget install MKVToolNix
```

## 5. 自检

```powershell
python ffconv.py doctor
```

输出包含：ffmpeg / ffprobe / mkvmerge 路径、文档 Python 依赖状态、硬件编码器实测结果、Office 是否存在。

## 6. 常见故障

| 现象 | 原因与处理 |
|---|---|
| `没有找到 ffmpeg` | 未安装或未进 PATH；用 `setup --ffmpeg` 指定 |
| `没有找到 ffprobe` | 安装包不完整（有些精简包只带 ffmpeg）；装完整版或单独指定 |
| 文档命令报 `No module named pymupdf` | `pip install pymupdf pillow` |
| 中文输出乱码 | Windows 控制台执行 `chcp 65001` |
| 硬件编码报 AMF/QSV/NVENC 错误 | 驱动或参数不支持；加 `--hw none` 用 CPU |
| `doc2pdf` 卡住 | Office 弹了"受保护的视图"提示；或文件有密码 |
| 输出文件播放器打不开 | 用 `probe` 对比源与输出编码，通常是容器与编码不匹配 |
| HLS 只切出一段 | 确认用的是本工具的 `hls`（它同时设置 GOP 与关键帧） |

## 7. 硬件编码说明

| 编码器 | 需要 |
|---|---|
| `h264_amf` / `hevc_amf` / `av1_amf` | AMD 显卡 + 较新驱动 |
| `h264_qsv` / `hevc_qsv` / `av1_qsv` | Intel 核显（6 代以上） |
| `h264_nvenc` / `hevc_nvenc` / `av1_nvenc` | NVIDIA 显卡 |
| `h264_mf` / `hevc_mf` | Windows 10/11 自带 Media Foundation |

`doctor` 会实测每一种是否真能编码，而不是只看 ffmpeg 是否编译进去。默认 `--hw auto` 依次尝试 AMD → NVIDIA → Intel → MF。
