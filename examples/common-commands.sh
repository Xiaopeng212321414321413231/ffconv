#!/usr/bin/env bash
# 常用场景示例：把 FF 换成你自己环境里的路径
FF="python /path/to/ffconv/skill/scripts/ffconv.py"

# --- 发不出去的视频 ---
$FF convert 会议录像.mkv -t mp4 --scale 720p --quality normal     # 通用 MP4
$FF compress 手机视频.mp4 --target-size 20                        # 压到 20MB 以内
$FF convert 素材.mov -t mp4 --quality high                         # 存档用高画质
$FF convert 录屏.mp4 -t webm --scale 1080p                          # 网页用

# --- 只要声音 ---
$FF audio 课程视频.mp4 -t mp3 -b 192
$FF audio 播客.mp3 -t wav --channels 1 --sample-rate 16000         # 喂给语音识别
$FF audio 整张专辑.flac -t m4a -b 256

# --- 剪辑前处理 ---
$FF convert 长视频.mp4 --start 00:12:30 --duration 90 -o 片段.mp4
$FF merge part1.mp4 part2.mp4 part3.mp4 -o 合集.mp4                 # 同规格无损拼接
$FF frames 视频.mp4 --at 00:00:10,00:01:00 --outdir 截图

# --- 字幕 ---
$FF mux 视频.mp4 字幕.srt -o 带软字幕.mp4                            # 播放器可开关
$FF mux 视频.mp4 字幕.srt --burn -o 带硬字幕.mp4                      # 烧进画面

# --- 图片与文档 ---
$FF img 截图.png -t webp --quality-jpg 85
$FF img 图标.png -t ico                                             # 16→256 多尺寸
$FF img2pdf 01.png 02.png 03.png -o 扫描件.pdf
$FF doc2pdf 报告.docx -o 报告.pdf
$FF pdf2docx 合同.pdf -o 合同.docx

# --- 音频处理 ---
$FF cover 歌曲.mp3 封面.jpg
$FF tag 歌曲.mp3 --title "曲名" --artist "歌手" --album "专辑"
$FF mix 人声.mp3 伴奏.wav -t mp3

# --- 流媒体与修复 ---
$FF hls 视频.mp4 --segment-time 6
$FF stabilize 手持拍摄.mp4 --shakiness 6 --smoothing 10

# --- 批量 ---
$FF batch ./素材 -t mp4 --recursive
$FF seq 视频.mp4 --fps 2 --outdir 帧
$FF seq 帧 --reverse --fps 2 --output 回合成.mp4

# --- 只想看看会执行什么 ---
$FF convert 任意.mp4 -t mkv --dry-run
