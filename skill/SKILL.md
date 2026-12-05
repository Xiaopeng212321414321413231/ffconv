---
name: ffconv
display_name: 全能格式转换
display_name_en: ffconv — Universal Media Converter
description: |
  基于 ffmpeg 的格式转换与媒体处理技能：视频/音频/图片/文档互转，提取音频、视频合并、字幕封装、HLS 切片、视频防抖、多轨混音、封面与标签、指定体积压缩、整目录批量。适合"文件打不开、发不出、平台不支持"这类需要当场转好的场景，也适合写脚本的批处理任务。
description_zh: |
  基于 ffmpeg 的格式转换与媒体处理技能：视频/音频/图片/文档互转，提取音频、视频合并、字幕封装、HLS 切片、视频防抖、多轨混音、封面与标签、指定体积压缩、整目录批量。
description_en: |
  ffmpeg-based conversion and media processing: video/audio/image/document conversion, audio extraction, merging, subtitles, HLS, stabilization, audio mixing, cover art, tagging, target-size compression, batch processing.
category: 办公效率
version: 3.0.0
author: ffconv contributors
license: MIT
---

# 全能格式转换

把"这个文件打不开 / 发不出去 / 平台不支持"变成"已经转好了"。底层只依赖 **ffmpeg**，不依赖任何特定软件或安装包。

## 一、前置条件

| 依赖 | 必要性 | 安装 |
|---|---|---|
| ffmpeg + ffprobe | **必需** | `winget install Gyan.FFmpeg` / `brew install ffmpeg` / `sudo apt install ffmpeg` |
| Python 3.9+ | **必需**（脚本运行时） | 系统自带或 [python.org](https://www.python.org/downloads/) |
| Python 包 `pymupdf` + `pillow` | 可选（文档/PDF/ICO） | `pip install pymupdf pillow` |
| `pdf2docx` | 可选（PDF→Word） | `pip install pdf2docx` |
| MKVToolNix | 可选（`mkv` 子命令） | `winget install MKVToolNix` |
| Microsoft Office | 可选（doc2pdf 走 COM，排版最准） | 已装 Office 即可 |

自检：`python ffconv.py doctor`。

## 二、命令入口

```
FF = <技能目录>/scripts/ffconv.py
python "$FF" <子命令> [参数]
```

找不到 ffmpeg 时，用 `python "$FF" setup --ffmpeg <路径>` 把路径写进 `config.json`，之后长期有效。
查找顺序：环境变量（`FFMPEG_BIN` / `FFPROBE_BIN` / `FFSKILL_PYTHON` / `MKVMERGE_BIN`）→ `config.json` → PATH → 常见安装目录。

## 三、命令速查

| 需求 | 命令 |
|---|---|
| 看文件真实编码 | `probe 文件` |
| 环境自检 | `doctor` |
| 列出可用编码器 | `codecs`（音频 `codecs --audio`） |
| 列出容器矩阵 | `formats` |
| 视频转格式（智能判断） | `convert 输入.mkv -t mp4` |
| 高质量存档 | `convert 输入.mov -t mp4 --quality high` |
| 网页用 WebM | `convert 输入.mp4 -t webm --scale 1080p` |
| 指定编码器 | `convert 输入 -t mp4 --encoder h264_nvenc` |
| 指定音频编码器 | `convert 输入 -t mkv --aencoder dca` |
| 压到指定体积 | `compress 输入.mp4 --target-size 20` |
| 截取片段 | `convert 输入.mp4 --start 00:01:30 --duration 60 -o 片段.mp4` |
| 提取音频 | `audio 输入.mp4 -t mp3 -b 192` |
| 音频互转 | `audio 输入.wav -t flac` |
| 图片互转 | `img 图.png -t webp` / `-t jpg` / `-t ico` |
| 多图合成 PDF | `img2pdf 01.png 02.png -o 文档.pdf` |
| 视频合并（同规格无损） | `merge a.mp4 b.mp4 -o 合集.mp4` |
| 软字幕（可开关） | `mux 视频.mp4 字幕.srt -o 成品.mp4` |
| 硬字幕（烧进画面） | `mux 视频.mp4 字幕.srt --burn -o 成品.mp4` |
| 抽帧截图 | `frames 视频.mp4 --at 00:01:30,00:05:00 --outdir 截图` |
| 整目录批量 | `batch ./素材 -t mp4 --recursive` |
| HLS 切片 | `hls 输入.mp4 --segment-time 6` |
| 视频防抖 | `stabilize 输入.mp4 --shakiness 5 --smoothing 10` |
| 多轨混音 | `mix 人声.mp3 伴奏.wav -t mp3` |
| 加封面 | `cover 歌曲.mp3 封面.jpg` |
| 写标签 | `tag 歌曲.mp3 --title "曲名" --artist "作者"` |
| MKV 专用封装 | `mkv a.mp4 b.mp4 -o 合集.mkv` |
| 视频→图片序列 | `seq 视频.mp4 --fps 2 --outdir 帧` |
| 图片序列→视频 | `seq 帧目录 --reverse --fps 2 --output 视频.mp4` |
| Word/Excel/PPT → PDF | `doc2pdf 报告.docx -o 报告.pdf` |
| PDF → Word / 文本 / 图片 | `pdf2docx` / `pdf2text` / `pdf2img` |
| PDF 信息 | `pdfinfo 文件.pdf` |
| 只打印将执行的命令 | 任意命令加 `--dry-run` |
| 记住工具路径 | `setup --ffmpeg 路径 --ffprobe 路径` |

参数：`-t 目标格式`、`-o 输出`、`--outdir 输出目录`、`-y` 覆盖同名（默认自动加 `_1`）、`--hw none` 纯 CPU、`--quality high|normal|small|tiny`。

## 四、动手前的三条规则

1. **能重封装绝不重编码**。默认 `--mode auto`：容器不同但内部编码兼容时只换封装，秒级、零画质损失。你一旦指定分辨率/帧率/码率/编码器，就自动转为重编码。
2. **目标格式看接收方，不看源文件**。短视频平台要 MP4(H.264+AAC)；存档要 MKV 或高 CRF MP4；网页要 WebM；苹果生态要 MOV；发送前确认体积上限。
3. **先小样后批量**。批量前先 `--start 0 --duration 10` 转样片，确认画质与体积再全量。

## 五、覆盖范围

- **视频容器（30）**：MP4 / MKV / AVI / MOV / WMV / FLV / 3GP / 3G2 / TS / M2TS / MTS / WEBM / GIF / MPG / MPEG / VOB / DAT / M2V / MPEG1 / F4V / ASF / RM / RMVB / DV / SWF / NUT / OGV / M4V …
- **视频编码器**：`libx264` `libx265` `libaom-av1` `libvpx` `libvpx-vp9` `libvvenc` `libxvid` `mpeg4` `mpeg1video` `mpeg2video` `wmv1/2` `flv` `h263` `h263p` `svq1` `rv10` `rv20` `mjpeg` `gif` `libtheora` `dvvideo` `prores_ks` `ffv1` `huffyuv` `utvideo` `qtrle`；硬件 `h264_amf` `hevc_amf` `av1_amf` `*_qsv` `*_nvenc` `h264_mf` `hevc_mf`
- **音频编码器**：`aac` `ac3` `eac3` `dca`(DTS) `flac` `alac` `mp3` `mp2` `libopus` `libvorbis` `wmav1/2` `libopencore_amrnb` `libvo_amrwbenc` `real_144` `pcm_*` `adpcm_yamaha` `truehd` `libspeex` `libgsm` `libilbc` `liblc3` `wavpack` `tta`
- **音频容器（24）**：mp3 / wav / flac / m4a / aac / ogg / opus / ac3 / eac3 / wma / amr / amr-wb / aiff / m4r / alac / mp2 / ra / mmf / au / caf / wv / tta / speex / gsm / ilbc / lc3 / truehd
- **图片**：JPG / PNG / WEBP / BMP / GIF / TIF / ICO / TGA / PCX / JP2 / AVIF / APNG
- **文档**：DOC/DOCX/XLS/XLSX/PPT/PPTX/RTF/ODT → PDF；PDF → DOCX/TXT/图片

实际可用清单以 `codecs` / `formats` 输出为准（不同 ffmpeg 构建编译的编码器不同）。

## 六、推荐参数

| 用途 | 推荐 | 参数 |
|---|---|---|
| 传短视频平台 | MP4 (H.264+AAC) | `--quality normal --scale 1080p` |
| 本地存档 | MP4 CRF 18 或 MKV 重封装 | `--quality high` |
| 网页内嵌 | WebM (VP9+Opus) | `-t webm --scale 720p` |
| 聊天软件发送 | MP4 压体积 | `compress --target-size 20` |
| 剪辑素材 | WAV 48kHz 或 MP4 CRF 16 | `audio -t wav` |
| 语音识别 | WAV 16kHz 单声道 | `audio -t wav --channels 1 --sample-rate 16000` |
| Windows 图标 | ICO 多尺寸合集 | `img -t ico`（16→256 自动生成） |

## 七、硬件加速

默认 `--hw auto`，按 AMD → NVIDIA → Intel → Media Foundation 顺序探测。硬件编码失败会自动回退软件编码并提示。追求最小体积用软编：`--hw none --quality small`。

## 八、常见错误

1. **把 MKV 改名成 MP4 就上传**：容器变了但内部 HEVC/AV1 平台不认，照样拒收。先 `probe` 确认编码，必要时转码成 H.264+AAC。
2. **手写 `subtitles` 滤镜时多加转义**：Windows 上应写 `subtitles=C:/路径/字幕.srt`（正斜杠、不转义冒号），`\:` 写法反而失败。
3. **图片转 ICO 不设多尺寸**：资源管理器会显示异常。本工具的 `img -t ico` 已生成 16/24/32/48/64/128/256。
4. **扫描件 PDF 直接转 Word**：图片型 PDF 无文本层，转出来是空白。先 `pdfinfo` 看"文本层"，显示"无"就先 OCR。

## 九、交付前自检

- [ ] 目标格式是接收方明确支持的？
- [ ] 输出完整（时长一致、页数不丢、字幕轨在）？
- [ ] 体积在限制内（邮件 25MB、聊天软件 100MB、平台上限）？

## 十、故障排查

| 现象 | 处理 |
|---|---|
| 提示找不到 ffmpeg | 装 ffmpeg 并加入 PATH，或 `setup --ffmpeg <路径>` |
| 提示找不到 ffprobe | ffprobe 与 ffmpeg 同目录；`setup --ffprobe <路径>` |
| 文档/PDF 功能不可用 | `pip install pymupdf pillow`；需要 PDF→Word 再加 `pdf2docx` |
| 中文输出乱码 | 先 `chcp 65001` |
| 硬件编码报错 | 加 `--hw none`，或忽略（会自动回退） |
| doc2pdf 卡住 | 检查 Office 是否被"受保护的视图"弹窗阻塞，或文件加密 |
| 输出播放器打不开 | `probe` 对比源与输出编码，多半是容器与编码不匹配 |

## 十一、许可

技能代码 MIT。ffmpeg 本身按其自身许可（LGPL/GPL，取决于构建）分发，本项目不包含任何 ffmpeg 二进制。
