# ffconv

> 一个给 AI agent 用的媒体格式转换技能：视频、音频、图片、文档，一条命令搞定。

它把"文件打不开 / 发不出去 / 平台不支持"这类最常见的问题，变成一条可直接执行的命令。底层只依赖 ffmpeg，不绑定任何特定软件或安装包。

```
python ffconv.py convert 会议录像.mkv -t mp4 --scale 720p
python ffconv.py compress 手机视频.mp4 --target-size 20
python ffconv.py audio 播客.mp3 -t wav --channels 1 --sample-rate 16000
```

## 为什么用它

| 普通做法 | ffconv |
|---|---|
| 手动拼 ffmpeg 参数，一次记不住就得翻文档 | 20+ 个子命令，参数按用途给好默认值 |
| 不确定该转码还是只换封装，白白损失画质 | 自动判断：编码兼容就只换封装，秒级、零损失 |
| 硬件加速要自己试 `_qsv` / `_nvenc` / `_amf` | 自动探测可用硬件编码器，失败自动回退 CPU |
| 转完不知道有没有转坏 | 自动比对时长、报告体积与编码，异常会提示 |

## 安装

**1. 装 ffmpeg**（必需）

```powershell
winget install Gyan.FFmpeg     # Windows
brew install ffmpeg            # macOS
sudo apt install ffmpeg        # Debian/Ubuntu
```

**2. 放好技能**

```powershell
git clone https://github.com/<you>/ffconv.git
# 把 skill/ 目录拷贝到你的 agent 技能目录，例如 WorkBuddy：
#   ~/.workbuddy/skills/ffconv/
```

**3. 自检**

```powershell
python skill/scripts/ffconv.py doctor
```

如果 ffmpeg 不在 PATH 里：

```powershell
python skill/scripts/ffconv.py setup --ffmpeg "C:\ffmpeg\bin\ffmpeg.exe" --ffprobe "C:\ffmpeg\bin\ffprobe.exe"
```

**可选依赖**（只有文档/PDF/ICO 才需要）：

```powershell
pip install pymupdf pillow          # PDF、图片、ICO
pip install pdf2docx                # PDF → Word
```

## 能力一览

| 类别 | 命令 | 说明 |
|---|---|---|
| 探测 | `probe` / `codecs` / `formats` / `doctor` | 真实编码、可用编码器、容器矩阵、环境体检 |
| 视频 | `convert` | 30 种容器互转，支持指定编码器、分辨率、帧率、截取 |
| 压缩 | `compress` | 按目标体积编码 |
| 音频 | `audio` | 提取/互转，24 种音频容器 |
| 图片 | `img` / `img2pdf` | png/jpg/webp/ico/tif…；多图合成 PDF |
| 合成 | `merge` / `mux` / `mix` / `cover` / `tag` | 拼接、字幕、混音、封面、标签 |
| 流媒体 | `hls` | m3u8 + ts 切片，关键帧自动对齐 |
| 修复 | `stabilize` | 两遍 vidstab 视频防抖 |
| 批量 | `batch` / `seq` | 整目录转换；视频↔图片序列 |
| 文档 | `doc2pdf` / `pdf2docx` / `pdf2text` / `pdf2img` / `pdfinfo` | Office→PDF 走 COM，排版最准 |

每个命令都支持 `--dry-run`，只打印即将执行的 ffmpeg 命令而不实际转换——方便复核和复制。

## 设计原则

1. **能重封装绝不重编码**：只改容器不重新压缩，速度是转码的几十倍，画质零损失。
2. **参数按用途给默认值**：`--quality high|normal|small|tiny` 覆盖 90% 场景，需要精调时用 `--crf` / `--encoder`。
3. **失败要说人话**：找不到 ffmpeg 时直接告诉你怎么装；硬件编码挂了自动回退并提示。
4. **转完给校验**：输出时长与源不一致会警告，避免"转了一半"的静默错误。

## 目录结构

```
ffconv/
├── skill/
│   ├── SKILL.md              # 技能说明（agent 读这个）
│   ├── scripts/
│   │   ├── ffconv.py         # 主程序，纯标准库
│   │   └── aux_tool.py       # 文档/PDF/ICO，需要 pymupdf + pillow
│   └── references/
│       └── method.md         # 参数细节、容器对照、踩坑记录
├── docs/installation.md      # 安装与排障
└── examples/                 # 常用命令示例
```

## 环境要求

- Python 3.9+（脚本只用标准库，文档功能额外需要 pymupdf/pillow）
- ffmpeg 4.0+（`codecs`/`formats` 会显示当前构建实际支持的编码器）
- Windows / macOS / Linux 均可；Windows 下硬件编码支持 AMD AMF、Intel QSV、NVIDIA NVENC 与 Media Foundation

## 许可

代码以 [MIT](LICENSE) 发布。ffmpeg 是其各自作者的独立项目，按自身许可（LGPL/GPL，取决于构建）分发；本仓库不包含任何 ffmpeg 二进制文件。

## 致谢

早期版本参考了公开技能市场上的一份格式转换文本（作者 hckp），当前实现与文档已全部重写：代码为独立实现，参数与结论均经本机实测校准。
