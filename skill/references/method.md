# 方法与参数手册

> 配套 `SKILL.md`。这里是参数细节、容器/编码对照和踩过的坑，日常操作用速查表就够。

## 1. 质量档与码率

| 档位 | CRF(x264/x265) | 硬件 QP | preset | 适用 |
|---|---|---|---|---|
| `high` | 18 | 18 | slow | 存档、二次剪辑 |
| `normal` | 23 | 23 | medium | 通用、上传平台 |
| `small` | 28 | 28 | medium | 压体积、聊天软件 |
| `tiny` | 32 | 32 | fast | 预览、草稿 |

指定体积时改用 ABR：`视频码率 ≈ (目标MB × 8 × 1024 ÷ 时长秒) − 音频码率`，再加 `-maxrate 1.3×`、`-bufsize 2×`。体积为近似值，转完要复核。

编码器不同，质量参数也不同：

- **CRF 系**（`libx264` `libx265` `libvpx-vp9` `libaom-av1` `libvvenc`）：`-crf N -preset …`
- **MPEG 系**（`mpeg4` `mpeg1video` `mpeg2video` `mjpeg` `wmv2` `flv` `h263` `rv20` `libxvid`）：`-q:v 2~31`（越小越好）
- **硬件**：`-b:v` + QP（`-rc cqp -qp N`），不支持 CRF

## 2. 重封装 vs 重编码

`--mode auto` 判定：

1. 指定了 `--scale / --fps / --target-size / --no-audio / --crf / --codec / --encoder / --aencoder / 非 normal 质量档` → 强制重编码（否则参数会被静默忽略）。
2. 否则看目标容器默认编码是否与源一致：mp4/mov 里 h264 或 hevc + aac/mp3 → 重封装；hevc 进 MP4 自动加 `-tag:v hvc1`。
3. MKV → MP4 重封装时字幕转 `mov_text`，否则 MP4 不认。

重封装本质 `-map 0 -c copy`，耗时取决于磁盘 IO，画质零损失。

## 3. 容器与默认编码

| 目标 | 默认视频 | 默认音频 | 备注 |
|---|---|---|---|
| mp4 | h264 | aac | `+faststart` 网页秒开 |
| mkv | h264 | aac | 万能容器，多轨/字幕 |
| webm | vp9 | libopus | 网页用，编码慢 |
| mov | h264 | aac | 苹果生态 |
| avi | mpeg4 | libmp3lame | 老设备 |
| flv | h264 | aac | 老播放器 |
| wmv / asf | wmv2 | wmav2 | 老 Windows |
| ts / m2ts / mts | h264 | aac | 电视盒子/录制 |
| 3gp / 3g2 | h264 | aac | 老人机 |
| f4v | h264 | aac | 网页旧格式 |
| vob | mpeg2video | ac3 | DVD |
| dat | mpeg1video | mp2 | VCD |
| m2v / mpeg1 | mpeg2video / mpeg1video | mp2 | 裸流 |
| rm / rmvb | rv20 | real_144 | 老式 Real |
| dv | dvvideo | pcm_s16le | 摄像机 |
| swf | flv1 | libmp3lame | Flash |
| nut | h264 | - | 实验中转格式 |
| gif | gif | - | 两遍调色板，fps 12、宽 480 |

扩展名与封装器名不一致时需显式 `-f`：`.rm/.rmvb→rm`、`.dat→mpeg1video`、`.m2v→mpeg2video`、`.swf→swf`、`.wmv→asf`、`.m4a/.m4r→ipod`、`.ra→rm`、`.mmf→mmf`、`.au→au`、`.caf→caf`。

## 4. 编码器硬性约束

| 编码器 | 约束 |
|---|---|
| `libopencore_amrnb` | 8000 Hz、单声道 |
| `libvo_amrwbenc` | 16000 Hz、单声道 |
| `libgsm` | 8000 Hz、单声道 |
| `dca`(DTS) | 需 `-strict -2` |
| `libvpx-vp9` | 用 CRF 时需 `-b:v 0` |
| `real_144` | 极低码率（约 14kbps），时长元数据可能缺失 |
| `h264_mf` / `hevc_mf` | Windows Media Foundation，参数支持有限 |

工具里这些约束已内置在 `AUDIO_ARGS`，不必手写。

## 5. Windows / 跨平台坑

1. **字幕滤镜路径**：写 `subtitles=C:/路径/字幕.srt`——正斜杠、不转义冒号。`subtitles=C\\:/…`、`'C\:/…'`、`filename=C\:/…` 在 Windows 上实测全部失败。路径含空格时用单引号包住整段值。
2. **filter 里的逗号**：`-vf "select=eq(n\,60)"` 在 bash 下反斜杠会被吞，改 `-ss 时间点 -frames:v 1` 更稳。
3. **引号规则**：cmd / PowerShell / bash 三套不同；用 Python `subprocess` 传 list 时不要自己拼引号。
4. **中文文件名**：ffmpeg 本身支持 UTF-8 路径，问题通常出在控制台代码页（`chcp 65001`）。
5. **`.cmd` 启动器**（如需包装脚本）：必须 CRLF + 纯 ASCII，LF 或中文注释会让 cmd 报"系统找不到指定的路径"。

## 6. 文档链路

- **doc/xlsx/pptx → PDF**：走 Office COM（Word `ExportAsFixedFormat(path, 17)`、Excel `ExportAsFixedFormat(0, path)`、PPT `SaveAs(path, 32)`），排版最准，前提是装了 Office。
- **PDF → DOCX**：`pdf2docx.Converter`，`--pages 0-5` 可只转指定页。
- **PDF → 文本**：`pymupdf.get_text("text")`，保留分页标记。
- **PDF → 图片**：`get_pixmap(dpi=150)`，每页一张 PNG。
- **扫描件判定**：前 5 页文本 < 20 字符视为无文本层，需 OCR。

## 7. 特殊操作的实现要点

| 操作 | 要点 |
|---|---|
| HLS 切片 | 必须同时给 `-g <切片秒×fps>` 与 `-force_key_frames`；硬件编码器常忽略后者，只给它会切出 1 段 |
| 视频防抖 | 两遍：`vidstabdetect` 出 trf 文件 → `vidstabtransform` 应用；第二遍加 `unsharp` 补锐度 |
| 多轨混音 | `amix=inputs=N:duration=longest:dropout_transition=2`，注意先统一采样率 |
| 封面嵌入 | `-map 0:a -map 1:v -disposition:v:0 attached_pic`，mp3 再加 `-id3v2_version 3` |
| 无损拼接 | 同编码同分辨率同帧率（帧率差 <5% 也算同）时用 `concat` demuxer + `-c copy`；否则先统一规格 |
| 图片→PDF | 用 pymupdf 按图片尺寸建页，比 ffmpeg 更稳 |
| 视频↔序列 | 正向 `-vf fps=N` 输出 `%04d.jpg`；反向 `-framerate N -i %04d.jpg` |

## 8. 校验

```powershell
python ffconv.py probe 输出文件      # 编码/分辨率/时长/体积
python ffconv.py pdfinfo 输出.pdf    # 页数/尺寸/文本层
```

内置校验：转换后比对源与输出时长，偏差 >2% 且 >2 秒时提示"可能截断"；显式截取不触发。

## 9. 性能参考（实测，AMD 核显硬件编码）

| 任务 | 素材 | 耗时 |
|---|---|---|
| mp4→mkv 重封装 | 34.6MB / 87s | 1.2s |
| 压到 10MB | 同上 | 12.9s |
| 降 720p | 同上 | 11.5s |
| 30s 防抖（两遍） | 1920×890 | 66s |
| 95MB 录音 → m4a 64k | 1h43m | 62s |
| 12.7MB APK 无关，略 | — | — |

规律：重封装看磁盘 IO；重编码看时长与分辨率，硬件编码通常比软编快 5~10 倍；防抖是两遍编码，耗时约等于转码两倍。
