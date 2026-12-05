#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ffconv.py —— 基于 ffmpeg 的一站式格式转换命令行工具

设计原则:
  1. 自动发现系统中的 ffmpeg / ffprobe (环境变量 > config.json > PATH > 常见安装目录),
     不绑定任何特定发行版或安装包。
  2. 能重封装就绝不重编码; 需要重编码时按用途选预设, 而不是无脑 -crf 23。
  3. 每条命令都可 --dry-run 打印真实执行的 ffmpeg 参数, 便于复核与复现。
  4. 只用标准库, 任意 CPython 3.9+ 都能跑 (文档/PDF 任务转交给内置 Python)。

用法:  python ffconv.py <子命令> ...      参见  python ffconv.py -h
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

VERSION = "2.0.0"

# ----------------------------------------------------------------------------
# 控制台输出 (Windows 管道/GBK 控制台都要能正确打印中文)
# ----------------------------------------------------------------------------
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def say(msg=""):
    print(msg, flush=True)


def err(msg):
    print(msg, file=sys.stderr, flush=True)


def die(msg, code=1):
    err("[错误] " + msg)
    sys.exit(code)


def warn(msg):
    err("[提示] " + msg)


# ----------------------------------------------------------------------------
# 工具链发现 —— 全部依赖标准外部工具, 不绑定任何特定发行版
#   优先级: 环境变量 > config.json > PATH > 常见安装目录
# ----------------------------------------------------------------------------
CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.json"
EXE = ".exe" if os.name == "nt" else ""
COMMON_BIN_DIRS = [
    Path(r"C://ffmpeg//bin"),
    Path.home() / "bin",
    Path(os.environ.get("LOCALAPPDATA") or "") / "Microsoft" / "WinGet" / "Links",
    Path.home() / "scoop" / "shims",
    Path(r"C://ProgramData//chocolatey//bin"),
    Path("/usr/local/bin"),
    Path("/opt/homebrew/bin"),
    Path("/usr/bin"),
]


def load_config():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(data):
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def find_exe(name, config_key=None, env_key=None):
    """按 环境变量 → 配置文件 → PATH → 常见目录 的顺序查找可执行文件。"""
    if env_key and os.environ.get(env_key):
        raw = Path(os.environ[env_key])
        if raw.is_file():
            return raw
        if raw.is_dir() and (raw / name).is_file():
            return raw / name
    cfg = load_config()
    if config_key and cfg.get(config_key):
        raw = Path(cfg[config_key])
        if raw.is_file():
            return raw
        if raw.is_dir() and (raw / name).is_file():
            return raw / name
    w = shutil.which(name)
    if w and Path(w).is_file():
        return Path(w)
    for d in COMMON_BIN_DIRS:
        try:
            cand = Path(d) / name
        except TypeError:
            continue
        if cand.is_file():
            return cand
    return None


FFMPEG = None
FFPROBE = None
DOC_PY = None
MKVMERGE = None


def bootstrap():
    """惰性初始化: 只在真正要跑命令时查找, 避免 --help 也报错。"""
    global FFMPEG, FFPROBE, DOC_PY, MKVMERGE
    if FFMPEG is not None:
        return
    FFMPEG = find_exe("ffmpeg" + EXE, "ffmpeg", "FFMPEG_BIN")
    FFPROBE = find_exe("ffprobe" + EXE, "ffprobe", "FFPROBE_BIN")
    MKVMERGE = find_exe("mkvmerge" + EXE, "mkvmerge", "MKVMERGE_BIN")
    DOC_PY = find_exe("python" + EXE, "python", "FFSKILL_PYTHON")
    if FFMPEG is None:
        die(
            "没有找到 ffmpeg。请先安装 ffmpeg (任意发行版均可):\n"
            "  Windows: winget install Gyan.FFmpeg   或   scoop install ffmpeg\n"
            "  macOS:   brew install ffmpeg\n"
            "  Linux:   sudo apt install ffmpeg\n"
            "已安装但不在 PATH 时, 运行:  ffconv setup --ffmpeg <ffmpeg 路径>"
        )
    if FFPROBE is None:
        die(
            "没有找到 ffprobe (ffmpeg 通常与它同目录)。\n"
            "  请确认安装的是完整包, 或运行:  ffconv setup --ffprobe <ffprobe 路径>"
        )


def python_has_doc_deps(py):
    if not py:
        return False
    rc, _ = run([str(py), "-c", "import pymupdf, PIL"])
    return rc == 0




# ----------------------------------------------------------------------------
# 子进程助手
# ----------------------------------------------------------------------------
def run(cmd, quiet=True, check=False):
    cmd = [str(c) for c in cmd]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE if quiet else None,
        stderr=subprocess.PIPE if quiet else None,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    out = ""
    if quiet:
        out = (proc.stdout or b"").decode("utf-8", "replace") + (proc.stderr or b"").decode("utf-8", "replace")
    if check and proc.returncode != 0:
        raise RuntimeError(out.strip()[-2000:] or f"命令失败: {' '.join(cmd)}")
    return proc.returncode, out


def ff(args, dry=False, quiet=True):
    bootstrap()
    cmd = [FFMPEG, "-hide_banner", "-nostdin"] + [str(a) for a in args]
    if dry:
        say("  " + " ".join(_quote_for_display(c) for c in cmd))
        return 0, ""
    rc, out = run(cmd, quiet=quiet)
    if rc != 0:
        # 只回显最后十几行, 避免刷屏
        tail = "\n".join([l for l in out.strip().splitlines()[-14:]])
        raise RuntimeError(tail or "ffmpeg 非零退出")
    return rc, out


def _quote_for_display(s):
    s = str(s)
    return f'"{s}"' if (" " in s and not s.startswith('"')) else s


# ----------------------------------------------------------------------------
# 探测
# ----------------------------------------------------------------------------
def probe(path):
    bootstrap()
    path = str(path)
    if not Path(path).is_file():
        die("文件不存在: " + path)
    rc, out = run([FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    if rc != 0:
        die("无法解析该文件 (可能不是音视频/图片, 或文件已损坏):\n" + out.strip()[-800:])
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        die("ffprobe 输出不是合法 JSON")


def meta(path):
    """整理成便于决策的字典。"""
    d = probe(path)
    fmt = d.get("format", {})
    streams = d.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    subs = [s for s in streams if s.get("codec_type") == "subtitle"]

    def fnum(x, default=0.0):
        try:
            return float(x)
        except (TypeError, ValueError):
            return default

    fps = 0.0
    if v:
        if v.get("avg_frame_rate") and v["avg_frame_rate"] != "0/0":
            n, _, dd = v["avg_frame_rate"].partition("/")
            try:
                fps = float(n) / float(dd or 1)
            except ZeroDivisionError:
                fps = 0.0
    return {
        "path": str(path),
        "container": fmt.get("format_name", "?"),
        "duration": fnum(fmt.get("duration")),
        "size": int(fnum(fmt.get("size"))),
        "bitrate": int(fnum(fmt.get("bit_rate"))),
        "video": {
            "codec": v.get("codec_name") if v else None,
            "width": v.get("width") if v else None,
            "height": v.get("height") if v else None,
            "fps": round(fps, 3),
            "pix_fmt": v.get("pix_fmt") if v else None,
            "bitrate": int(fnum(v.get("bit_rate"))) if v else 0,
        } if v else None,
        "audio": {
            "codec": a.get("codec_name") if a else None,
            "channels": a.get("channels") if a else None,
            "sample_rate": int(fnum(a.get("sample_rate"))) if a else 0,
            "bitrate": int(fnum(a.get("bit_rate"))) if a else 0,
        } if a else None,
        "subtitles": [s.get("codec_name") for s in subs],
    }


def hhmmss(sec):
    sec = max(0, int(round(sec)))
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def human_size(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024


def print_meta(m):
    v, a = m["video"], m["audio"]
    say(f"文件      {m['path']}")
    say(f"容器      {m['container']}    大小 {human_size(m['size'])}    时长 {hhmmss(m['duration'])}")
    if v:
        say(f"视频      {v['codec']}  {v['width']}x{v['height']}  {v['fps']} fps  {v['pix_fmt']}"
            + (f"  码率 {v['bitrate'] // 1000} kbps" if v["bitrate"] else ""))
    else:
        say("视频      无 (纯音频或图片)")
    if a:
        say(f"音频      {a['codec']}  {a['channels']} 声道  {a['sample_rate']} Hz"
            + (f"  {a['bitrate'] // 1000} kbps" if a["bitrate"] else ""))
    else:
        say("音频      无")
    if m["subtitles"]:
        say("字幕轨    " + ", ".join(m["subtitles"]))


# ----------------------------------------------------------------------------
# 编码参数决策
# ----------------------------------------------------------------------------
VIDEO_PRESETS = {          # 用途 → (crf, preset, 说明)
    "high":     (18, "slow",   "高质量 / 存档"),
    "normal":   (23, "medium", "通用 / 上传"),
    "small":    (28, "medium", "压体积 / 分享"),
    "tiny":     (32, "fast",   "极限压缩 / 预览"),
}
# 支持 -crf/-preset 的编码器; 其余用 -q:v (MPEG 系) 或按码率
CRF_VIDEO = {"libx264", "libx264rgb", "libx265", "libvpx-vp9", "libvpx", "libaom-av1",
             "libvvenc", "libsvtav1", "libwebp"}
QSCALE_VIDEO = {"mpeg4", "mpeg1video", "mpeg2video", "mjpeg", "wmv1", "wmv2", "flv",
                "h263", "h263p", "svq1", "rv10", "rv20", "libxvid", "gif"}
AUDIO_TARGETS = {
    "mp3": ("libmp3lame", "mp3"), "wav": ("pcm_s16le", "wav"), "flac": ("flac", "flac"),
    "m4a": ("aac", "m4a"), "aac": ("aac", "adts"), "ogg": ("libvorbis", "ogg"),
    "opus": ("libopus", "opus"), "ac3": ("ac3", "ac3"), "eac3": ("eac3", "eac3"),
    "wma": ("wmav2", "asf"), "amr": ("libopencore_amrnb", "amr"),
    "amr-wb": ("libvo_amrwbenc", "amr"), "aiff": ("pcm_s16be", "aiff"), "m4r": ("aac", "m4r"),
    "alac": ("alac", "m4a"), "mp2": ("mp2", "mp2"), "ra": ("real_144", "rm"),
    "mmf": ("adpcm_yamaha", "mmf"), "au": ("pcm_s16be", "au"), "caf": ("pcm_s16le", "caf"),
    "wv": ("wavpack", "wv"), "tta": ("tta", "tta"), "speex": ("libspeex", "ogg"),
    "gsm": ("libgsm", "gsm"), "ilbc": ("libilbc", "lbc"), "lc3": ("liblc3", "lc3"),
    "truehd": ("truehd", "truehd"),
}
# 某些编码器有硬性约束 (采样率/声道/严格模式), 在这里统一补齐
AUDIO_ARGS = {
    "libopencore_amrnb": ["-ar", "8000", "-ac", "1"],
    "libvo_amrwbenc": ["-ar", "16000", "-ac", "1"],
    "dca": ["-strict", "-2"],
    "libgsm": ["-ar", "8000", "-ac", "1"],
}
# 用户可用简称指定编码器; 也接受 ffmpeg 原生名 (如 h264_nvenc / hevc_qsv / av1_amf)
VIDEO_ENC_ALIASES = {
    "h264": "libx264", "hevc": "libx265", "av1": "libaom-av1", "vp9": "libvpx-vp9",
    "vp8": "libvpx", "xvid": "libxvid", "theora": "libtheora", "mpeg4": "mpeg4",
    "mpeg2": "mpeg2video", "mpeg1": "mpeg1video", "wmv1": "wmv1", "wmv2": "wmv2",
    "flv1": "flv", "h263": "h263", "h263p": "h263p", "svq1": "svq1",
    "rv10": "rv10", "rv20": "rv20", "mjpeg": "mjpeg", "gif": "gif",
    "prores": "prores_ks", "dnxhd": "dnxhd", "ffv1": "ffv1", "huffyuv": "huffyuv",
    "utvideo": "utvideo", "qtrle": "qtrle", "webp": "libwebp", "png": "png",
}
AUDIO_ENC_ALIASES = {
    "mp3": "libmp3lame", "aac": "aac", "ac3": "ac3", "eac3": "eac3", "dts": "dca",
    "flac": "flac", "alac": "alac", "opus": "libopus", "vorbis": "libvorbis",
    "wma": "wmav2", "wma1": "wmav1", "amr-nb": "libopencore_amrnb",
    "amr-wb": "libvo_amrwbenc", "mp2": "mp2", "real": "real_144",
    "pcm16": "pcm_s16le", "truehd": "truehd", "speex": "libspeex",
    "gsm": "libgsm", "ilbc": "libilbc", "lc3": "liblc3", "wavpack": "wavpack",
}
CONTAINER_VIDEO = {
    "mp4": ("h264", "aac"), "m4v": ("h264", "aac"), "mov": ("h264", "aac"),
    "mkv": ("h264", "aac"), "avi": ("mpeg4", "libmp3lame"), "flv": ("h264", "aac"),
    "wmv": ("wmv2", "wmav2"), "webm": ("vp9", "libopus"), "ts": ("h264", "aac"),
    "m2ts": ("h264", "aac"), "mts": ("h264", "aac"), "3gp": ("h264", "aac"),
    "3g2": ("h264", "aac"), "f4v": ("h264", "aac"), "ogv": ("theora", "libvorbis"),
    "gif": ("gif", None), "mpg": ("mpeg2video", "mp2"), "mpeg": ("mpeg2video", "mp2"),
    "vob": ("mpeg2video", "ac3"), "dat": ("mpeg1video", "mp2"), "m2v": ("mpeg2video", None),
    "mpeg1": ("mpeg1video", "mp2"), "asf": ("wmv2", "wmav2"), "wmv3": ("wmv2", "wmav2"),
    "rm": ("rv20", "real_144"), "rmvb": ("rv20", "real_144"),
    "dv": ("dvvideo", "pcm_s16le"), "swf": ("flv1", "libmp3lame"), "nut": ("h264", None),
}
VIDEO_EXTS = set(CONTAINER_VIDEO)
AUDIO_EXTS = set(AUDIO_TARGETS)
IMAGE_EXTS = {"jpg", "jpeg", "png", "bmp", "gif", "tif", "tiff", "webp", "ico", "tga", "pcx", "heic", "psd", "jp2", "avif", "apng"}
DOC_EXTS = {"doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "html", "htm", "odt", "rtf", "csv"}

# 扩展名 ↔ ffmpeg 封装器名不完全一致时必须显式指定
MUXER_OF_EXT = {
    ".dat": "mpeg1video", ".m2v": "mpeg2video", ".mpeg1": "mpeg1video",
    ".rm": "rm", ".rmvb": "rm", ".dv": "dv", ".swf": "swf", ".vob": "vob",
    ".wmv": "asf", ".wmv3": "asf", ".asf": "asf", ".wma": "asf",
    ".m4a": "ipod", ".m4r": "ipod", ".alac": "ipod",
    ".ra": "rm", ".mmf": "mmf", ".au": "au", ".caf": "caf",
}

HW_ENCODERS = {
    "amd":    {"h264": "h264_amf", "hevc": "hevc_amf", "av1": "av1_amf"},
    "intel":  {"h264": "h264_qsv", "hevc": "hevc_qsv", "av1": "av1_qsv"},
    "nvidia": {"h264": "h264_nvenc", "hevc": "hevc_nvenc", "av1": "av1_nvenc"},
    "mf":     {"h264": "h264_mf", "hevc": "hevc_mf"},   # Windows 自带 Media Foundation
}
SW_ENCODERS = {"h264": "libx264", "hevc": "libx265", "vp9": "libvpx-vp9", "av1": "libaom-av1",
               "mpeg4": "mpeg4", "mpeg2video": "mpeg2video", "mpeg1video": "mpeg1video",
               "wmv2": "wmv2", "wmv1": "wmv1", "gif": "gif", "theora": "libtheora",
               "flv1": "flv", "flv": "flv", "h263": "h263", "h263p": "h263p",
               "svq1": "svq1", "rv10": "rv10", "rv20": "rv20", "dvvideo": "dvvideo",
               "libxvid": "libxvid", "mjpeg": "mjpeg", "prores_ks": "prores_ks"}
CODEC_OF_EXT = {  # 目标容器默认编码
    ".mp4": "h264", ".m4v": "h264", ".mov": "h264", ".mkv": "h264", ".flv": "h264",
    ".ts": "h264", ".m2ts": "h264", ".mts": "h264", ".3gp": "h264", ".3g2": "h264",
    ".f4v": "h264", ".webm": "vp9", ".avi": "mpeg4", ".mpg": "mpeg2video",
    ".mpeg": "mpeg2video", ".vob": "mpeg2video", ".dat": "mpeg1video",
    ".m2v": "mpeg2video", ".mpeg1": "mpeg1video", ".asf": "wmv2", ".wmv": "wmv2",
    ".wmv3": "wmv2", ".rm": "rv20", ".rmvb": "rv20", ".dv": "dvvideo",
    ".swf": "flv1", ".nut": "h264", ".ogv": "theora", ".gif": "gif",
}


def encoder_list():
    rc, out = run([FFMPEG, "-hide_banner", "-encoders"])
    return out


def is_hw_encoder(name):
    return bool(re.search(r"nvenc|_amf|_qsv|_mf$|d3d12va|videotoolbox|_vaapi$", name))


def resolve_video_encoder(name):
    """接受简称或 ffmpeg 原生编码器名, 返回 (真实名, 是否硬件)。"""
    want = VIDEO_ENC_ALIASES.get(name.lower(), name)
    if not re.search(rf"\b{re.escape(want)}\b", encoder_list()):
        die(f"该 ffmpeg 不支持视频编码器: {name}\n  用 `ffconv codecs` 看本机可用清单")
    return want, is_hw_encoder(want)


def resolve_audio_encoder(name):
    want = AUDIO_ENC_ALIASES.get(name.lower(), name)
    if not re.search(rf"\b{re.escape(want)}\b", encoder_list()):
        die(f"该 ffmpeg 不支持音频编码器: {name}\n  用 `ffconv codecs --audio` 看本机可用清单")
    return want


def pick_video_encoder(codec, hw):
    """返回 (编码器名, 是否为硬件)。hw=auto 时优先 AMD(本机 Radeon), 其次 Intel/NVIDIA/Media Foundation。"""
    encs = encoder_list()
    order = []
    if hw in (None, "", "auto"):
        order = ["amd", "nvidia", "intel", "mf"]
    elif hw != "none":
        order = [hw]
    for vendor in order:
        name = HW_ENCODERS.get(vendor, {}).get(codec)
        if name and re.search(rf"\b{name}\b", encs):
            return name, True
    return SW_ENCODERS.get(codec, "libx264"), False


SCALE_ALIAS = {"2160p": 2160, "1440p": 1440, "1080p": 1080, "720p": 720, "480p": 480, "360p": 360}


def scale_filter(scale):
    if not scale:
        return None
    s = str(scale).lower().rstrip("ph")
    if s in SCALE_ALIAS:
        return f"scale=-2:{SCALE_ALIAS[s]}:flags=lanczos"
    if s.isdigit():
        return f"scale=-2:{int(s)}:flags=lanczos"
    if "x" in s:
        w, _, h = s.partition("x")
        w = w if w not in ("", "-1", "auto") else "-2"
        h = h if h not in ("", "-1", "auto") else "-2"
        return f"scale={w}:{h}:flags=lanczos"
    die(f"看不懂的 --scale 值: {scale} (可用 1080p / 720p / 1280x720 / 854)")


def auto_output(src, ext, out=None):
    src = Path(src)
    if out:
        p = Path(out)
        if p.is_dir():
            p = p / (src.stem + "." + ext)
        return p
    return src.with_name(src.stem + "." + ext)


def unique_path(p, force=False):
    p = Path(p)
    if force or not p.exists():
        return p
    i = 1
    while True:
        cand = p.with_name(f"{p.stem}_{i}{p.suffix}")
        if not cand.exists():
            return cand
        i += 1


# ----------------------------------------------------------------------------
# 子命令: probe / doctor / setup
# ----------------------------------------------------------------------------
def cmd_probe(a):
    if a.json:
        say(json.dumps(meta(a.file), ensure_ascii=False, indent=2))
    else:
        print_meta(meta(a.file))


def _test_hw(vendor, codec="h264"):
    name = HW_ENCODERS[vendor][codec]
    if not re.search(rf"\b{name}\b", encoder_list()):
        return False, "未编译进 ffmpeg"
    rc, out = run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                   "-i", "testsrc2=size=640x360:rate=15:duration=0.6",
                   "-c:v", name, "-f", "null", "-"])
    if rc == 0:
        return True, "可正常编码"
    tail = out.strip().splitlines()
    return False, (tail[-1] if tail else "初始化失败")


def cmd_doctor(a):
    bootstrap()
    say("=== 工具链 ===")
    say(f"ffmpeg      {FFMPEG}")
    rc, out = run([FFMPEG, "-version"])
    say(f"  版本      {(out.splitlines() or ['?'])[0][:78]}")
    say(f"ffprobe     {FFPROBE}")
    say(f"mkvmerge    {MKVMERGE or '未安装 (仅 mkv 子命令需要)'}")
    py_state = "已配置且依赖齐全" if python_has_doc_deps(DOC_PY) else "缺失 (文档/PDF 功能不可用)"
    say(f"文档 Python {DOC_PY or '未找到'}  [{py_state}]")
    say("")
    say("=== 硬件编码实测 ===")
    for vendor in ("amd", "intel", "nvidia", "mf"):
        ok, why = _test_hw(vendor)
        say(f"  {vendor:<7} {'可用' if ok else '不可用'}  ({why})")
    say("")
    say("=== Office (doc2pdf 依赖) ===")
    for app, key in (("Word", "WINWORD.EXE"), ("Excel", "EXCEL.EXE"), ("PowerPoint", "POWERPNT.EXE")):
        p = shutil.which(key) or ""
        if not p:
            for base in (r"C://Program Files//Microsoft Office//Root//Office16",
                         r"C://Program Files (x86)//Microsoft Office//Root//Office16"):
                if Path(base, key).is_file():
                    p = str(Path(base, key))
                    break
        say(f"  {app:<11} {p or '未安装'}")
    if not python_has_doc_deps(DOC_PY):
        say("")
        say("提示: 文档/PDF 需要 pymupdf + pillow, 安装后重跑 doctor:")
        say("  pip install pymupdf pillow      (需要 PDF→Word 再加 pdf2docx)")


def cmd_setup(a):
    """把工具路径写入 config.json, 供技能长期使用。"""
    cfg = load_config()
    changed = []
    for key, val, name in (("ffmpeg", a.ffmpeg, "ffmpeg"), ("ffprobe", a.ffprobe, "ffprobe"),
                           ("python", a.python, "python"), ("mkvmerge", a.mkvmerge, "mkvmerge")):
        if val:
            cfg[key] = str(Path(val).expanduser().resolve())
            changed.append(f"{name} → {cfg[key]}")
    if not changed:
        say(f"当前配置: {json.dumps(cfg, ensure_ascii=False, indent=2) if cfg else '(空)'}")
        say("用法: ffconv setup --ffmpeg C:////ffmpeg////bin////ffmpeg.exe [--ffprobe ...] [--python ...] [--mkvmerge ...]")
        return
    save_config(cfg)
    say("已写入 " + str(CONFIG_PATH))
    for c in changed:
        say("  " + c)
    say("可运行 ffconv doctor 验证。")


# ----------------------------------------------------------------------------
# 子命令: convert (视频/音频/图片通吃)
# ----------------------------------------------------------------------------
def decide_mode(m, ext, mode, a=None):
    """auto: 容器不同但内部编码本来就兼容 → 直接重封装。
    但只要用户要求改画面/改了码率参数, 就必须重编码。"""
    if mode != "auto":
        return mode
    if a is not None and (a.scale or a.fps or a.target_size or a.no_audio or a.crf is not None
                          or a.codec or getattr(a, "encoder", None) or getattr(a, "aencoder", None)
                          or a.quality != "normal"):
        return "recode"
    v, a = m["video"], m["audio"]
    if not v or v["codec"] in (None, "gif", "png", "mjpeg", "bmp"):
        return "recode"
    want_v, want_a = CONTAINER_VIDEO.get(ext, ("h264", "aac"))
    v_ok = (v["codec"] == want_v) or (want_v in ("h264",) and v["codec"] in ("h264",))
    a_ok = a is None or (a["codec"] == want_a) if want_a else True
    if ext == "mp4" and v["codec"] in ("h264", "hevc") and (a is None or a["codec"] in ("aac", "mp3")):
        v_ok = True
    return "remux" if (v_ok and a_ok) else "recode"


def build_convert_cmd(src, out, ext, m, a):
    v, aud = m["video"], m["audio"]
    mode = decide_mode(m, ext, a.mode, a)
    scale = scale_filter(a.scale)
    args = [("-ss", str(a.start)) if a.start else ("-ss", "0")]
    if a.start:
        args = ["-ss", str(a.start)]
    else:
        args = []
    args += ["-i", str(src)]
    if a.duration:
        args += ["-t", str(a.duration)]

    if ext == "gif":
        fps = a.fps or 12
        w = SCALE_ALIAS.get(str(a.scale).lower().rstrip("p"), 480) if a.scale else 480
        vf = f"fps={fps},scale={w}:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse"
        return args + ["-filter_complex", vf, "-loop", "0", "-y", str(out)], "recode"

    if mode == "remux":
        args += ["-map", "0", "-c", "copy"]
        if ext in ("mp4", "mov") and "mp4" not in m["container"].replace(",", " "):
            # MKV → MP4 重封装时字幕要转成 mov_text, 否则 MP4 不认
            args += ["-c:s", "mov_text"]
        return args + ["-y", str(out)], "remux"

    if getattr(a, "encoder", None):
        venc, is_hw = resolve_video_encoder(a.encoder)
        codec = venc
    else:
        codec = a.codec or CODEC_OF_EXT.get("." + ext, "h264")
        venc, is_hw = pick_video_encoder(codec, a.hw)
    crf, preset, _ = VIDEO_PRESETS[a.quality]
    if a.crf is not None:
        crf = a.crf

    args += ["-c:v", venc]
    if a.target_size and m["duration"] > 0:
        total_kbps = (a.target_size * 8 * 1024) / m["duration"]
        ab = 128 if aud else 0
        vk = max(150, int(total_kbps - ab))
        args += ["-b:v", f"{vk}k", "-maxrate", f"{int(vk * 1.3)}k", "-bufsize", f"{vk * 2}k"]
        say(f"[参数] 目标 {a.target_size} MB → 视频 {vk} kbps")
    elif is_hw:
        args += ["-b:v", {18: "6M", 23: "3M", 28: "1.5M", 32: "800k"}[crf], "-rc", "cqp", "-qp", str(crf)]
    elif venc in CRF_VIDEO:
        args += ["-crf", str(crf), "-preset", preset]
        if venc in ("libvpx-vp9", "libvpx"):
            args += ["-b:v", "0", "-row-mt", "1"]
    elif venc in QSCALE_VIDEO:
        args += ["-q:v", str(max(2, min(31, int(round(crf * 0.25)))))]
    if is_hw:
        say(f"[参数] 硬件编码 {venc}")

    if venc in ("libx265", "hevc_amf", "hevc_qsv", "hevc_nvenc", "hevc_mf", "hevc_d3d12va"):
        args += ["-tag:v", "hvc1"]
    if v and v.get("pix_fmt") and "10" in str(v["pix_fmt"]) and codec in ("h264",):
        args += ["-pix_fmt", "yuv420p"]
    if v and ext in ("mp4", "mov", "m4v"):
        args += ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if a.fps:
        args += ["-r", str(a.fps)]
    if scale:
        args += ["-vf", scale]
    if a.no_audio:
        args += ["-an"]
    elif aud:
        if getattr(a, "aencoder", None):
            aenc = resolve_audio_encoder(a.aencoder)
        else:
            aenc = CONTAINER_VIDEO.get(ext, ("h264", "aac"))[1] or "aac"
        args += ["-c:a", aenc]
        args += AUDIO_ARGS.get(aenc, [])
        lossless = aenc.startswith("pcm") or aenc in ("flac", "alac", "truehd", "wavpack", "tta", "dca")
        ab = a.audio_bitrate or ("128k" if aenc in ("aac", "libmp3lame", "libopus", "libvorbis", "eac3", "mp2") else None)
        if ab and not lossless:
            args += ["-b:a", str(ab)]
    mux = MUXER_OF_EXT.get("." + ext)
    if mux:
        args += ["-f", mux]
    args += ["-map_metadata", "-1", "-y", str(out)]
    return args, mode


def convert_one(src, out, ext, a, quiet=False):
    m = meta(src)
    args, mode = build_convert_cmd(src, out, ext, m, a)
    if a.dry_run:
        say(f"[{mode}] {Path(src).name} → {Path(out).name}")
        ff(args, dry=True)
        return out
    # 硬件编码失败(驱动/参数不支持)时自动回退软编
    try:
        ff(args)
    except RuntimeError as e:
        msg = str(e)
        if re.search(r"amf|qsv|nvenc|hardware|device", msg, re.I) and not a.no_fallback:
            warn("硬件编码失败, 自动回退软件编码…")
            args = [("libx264" if x in ("h264_amf", "h264_qsv", "h264_nvenc") else
                     "libx265" if x in ("hevc_amf", "hevc_qsv", "hevc_nvenc") else x) for x in args]
            args = [arg for i, arg in enumerate(args) if not (arg in ("-rc", "cqp") or
                                                             (i > 0 and args[i - 1] in ("-rc", "cqp")))]
            if "-crf" not in args:
                args.insert(args.index("-y"), "-crf")
                args.insert(args.index("-crf") + 1, str(VIDEO_PRESETS[a.quality][0]))
            ff(args)
        else:
            raise
    if not quiet and Path(out).is_file():
        nm = meta(out)
        say(f"完成  {Path(out).name}  {human_size(nm['size'])}  {hhmmss(nm['duration'])}  [{mode}]")
        truncated = bool(getattr(a, "start", None) or getattr(a, "duration", None))
        if not truncated and m["duration"] > 1 and abs(nm["duration"] - m["duration"]) > max(2.0, m["duration"] * 0.02):
            warn(f"时长不一致: 源 {hhmmss(m['duration'])} → 输出 {hhmmss(nm['duration'])}, 请检查是否截断")
    return out


def cmd_convert(a):
    srcs = [Path(p) for p in a.input]
    for p in srcs:
        if not p.is_file():
            die("文件不存在: " + str(p))
    ext = (a.to or "").lower().lstrip(".")
    if not ext:
        src = srcs[0]
        if src.suffix.lower().lstrip(".") in IMAGE_EXTS:
            die("图片请用 img 子命令 (会自动保持画质并支持 ico/webp)")
        ext = "mp4"
    if ext not in CONTAINER_VIDEO and ext not in ("gif",):
        die(f"convert 子命令支持这些目标: {', '.join(sorted(CONTAINER_VIDEO))}\n"
            f"  音频 → 用 audio 子命令;  图片 → 用 img 子命令;  文档 → 用 doc2pdf / pdf2docx")
    outs = []
    for p in srcs:
        out = unique_path(auto_output(p, ext, a.output if len(srcs) == 1 else a.outdir), force=a.yes)
        convert_one(p, out, ext, a)
        outs.append(str(out))
    if len(outs) > 1:
        say(f"共处理 {len(outs)} 个文件")


# ----------------------------------------------------------------------------
# 子命令: audio 提取/转码
# ----------------------------------------------------------------------------
def cmd_audio(a):
    src = Path(a.input)
    if not src.is_file():
        die("文件不存在: " + str(src))
    meta(src)
    ext = (a.to or "mp3").lower().lstrip(".")
    if ext not in AUDIO_TARGETS:
        die(f"不支持的目标音频格式: {ext}\n  支持: {', '.join(sorted(AUDIO_TARGETS))}")
    enc = resolve_audio_encoder(a.encoder) if a.encoder else AUDIO_TARGETS[ext][0]
    mux = MUXER_OF_EXT.get("." + ext) or AUDIO_TARGETS[ext][1]
    out = unique_path(auto_output(src, ext, a.output), force=a.yes)
    args = (["-ss", str(a.start)] if a.start else []) + ["-i", str(src)]
    if a.duration:
        args += ["-t", str(a.duration)]
    args += ["-vn", "-sn", "-map_metadata", "-1", "-c:a", enc]
    args += AUDIO_ARGS.get(enc, [])
    lossless = enc.startswith("pcm") or enc in ("flac", "alac", "truehd", "wavpack", "tta", "dca")
    if a.bitrate and not lossless:
        args += ["-b:a", f"{a.bitrate}k" if str(a.bitrate).isdigit() else str(a.bitrate)]
    elif not lossless and enc in ("libmp3lame", "aac", "libopus", "libvorbis", "mp2", "eac3"):
        args += ["-b:a", "192k"]
    if a.sample_rate:
        args += ["-ar", str(a.sample_rate)]
    elif ext == "wav" and not AUDIO_ARGS.get(enc):
        args += ["-ar", "44100"]
    if a.channels:
        args += ["-ac", str(a.channels)]
    if mux:
        args += ["-f", mux]
    args += ["-y", str(out)]
    if a.dry_run:
        ff(args, dry=True)
        return
    ff(args)
    nm = meta(out)
    say(f"完成  {out.name}  {human_size(nm['size'])}  {hhmmss(nm['duration'])}  编码 {enc}")


# ----------------------------------------------------------------------------
# 子命令: img 图片转换
# ----------------------------------------------------------------------------
def cmd_img(a):
    srcs = [Path(p) for p in a.input]
    for p in srcs:
        if not p.is_file():
            die("文件不存在: " + str(p))
    ext = (a.to or "png").lower().lstrip(".")
    if ext == "pdf":
        return cmd_img2pdf(a)
    if ext in ("ico", "heic", "psd", "tga", "pcx", "jp2"):
        # 这些格式 ffmpeg 不支持写, 交给带 Pillow 的 Python
        bootstrap()
        if not python_has_doc_deps(DOC_PY):
            die("转 ico/heic/psd 需要带 Pillow 的 Python://n  pip install pillow")
        aux = Path(__file__).resolve().parent / "aux_tool.py"
        outs = []
        for p in srcs:
            out = unique_path(auto_output(p, ext, a.output if len(srcs) == 1 else a.outdir), force=a.yes)
            rc, o = run([str(DOC_PY), str(aux), "imgconv", str(p), str(out), "--format", ext,
                         "--width", str(a.width or 0), "--quality", str(a.quality_jpg)], quiet=False)
            if rc != 0:
                die(f"转换失败: {p.name}\n{o}")
            outs.append(str(out))
            say(f"完成  {out.name}  {human_size(Path(out).stat().st_size)}")
        return
    for p in srcs:
        out = unique_path(auto_output(p, ext, a.output if len(srcs) == 1 else a.outdir), force=a.yes)
        args = ["-i", str(p), "-map_metadata", "-1"]
        if a.width:
            args += ["-vf", f"scale={a.width}:-2:flags=lanczos"]
        if ext in ("jpg", "jpeg"):
            args += ["-q:v", str(max(1, min(31, int(31 - a.quality_jpg * 0.3)))), "-pix_fmt", "yuvj420p"]
        elif ext == "webp":
            args += ["-quality", str(a.quality_jpg), "-compression_level", "4"]
        elif ext == "png":
            args += ["-compression_level", "6"]
        args += ["-y", str(out)]
        if a.dry_run:
            ff(args, dry=True)
            continue
        ff(args)
        say(f"完成  {out.name}  {human_size(Path(out).stat().st_size)}")


# ----------------------------------------------------------------------------
# 子命令: merge 合并 / mux 字幕 / frames 抽帧 / compress 压缩
# ----------------------------------------------------------------------------
def cmd_merge(a):
    srcs = [Path(p) for p in a.input]
    for p in srcs:
        if not p.is_file():
            die("文件不存在: " + str(p))
    ms = [meta(p) for p in srcs]
    vsig = {(x["video"]["codec"], x["video"]["width"], x["video"]["height"]) for x in ms if x["video"]}
    asig = {x["audio"]["codec"] if x["audio"] else None for x in ms}
    fps_list = [x["video"]["fps"] for x in ms if x["video"]]
    # 手机拍摄常是变帧率 (49.491 vs 49.269), 差异 <5% 仍可无损拼接
    fps_ok = (max(fps_list) - min(fps_list)) <= max(1.0, 0.05 * max(fps_list)) if fps_list else True
    same = len(vsig) <= 1 and len(asig) == 1 and fps_ok
    out = unique_path(auto_output(srcs[0], "mp4", a.output), force=a.yes)
    tmp = Path(tempfile.mkdtemp(prefix="ffconv_"))
    try:
        if same and not a.recode:
            listfile = tmp / "list.txt"
            lines = []
            for p in srcs:
                lines.append("file '" + str(p.resolve()).replace("\\", "/").replace("'", r"'\''") + "'")
            listfile.write_text("\n".join(lines), encoding="utf-8")
            args = ["-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy",
                    "-movflags", "+faststart", "-y", str(out)]
            if a.dry_run:
                ff(args, dry=True)
            else:
                ff(args)
                say(f"完成  {out.name}  {human_size(out.stat().st_size)}  [无损拼接, 参数一致]")
        else:
            warn("片段参数不一致, 需要重编码后拼接 (慢, 建议先统一规格)")
            # 先各自规整成中间文件, 再 concat
            norm = []
            for i, p in enumerate(srcs):
                t = tmp / f"n{i}.mp4"
                base = next((x["video"] for x in ms if x["video"]), None) or {"width": 1280, "height": 720, "fps": 30}
                bw, bh = int(base["width"] or 1280), int(base["height"] or 720)
                bfps = round(base["fps"] or 30, 3)
                vf = (f"scale={bw}:{bh}:force_original_aspect_ratio=decrease,"
                      f"pad={bw}:{bh}:-1:-1,setsar=1,fps={bfps}")
                ff(["-i", str(p), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-c:a", "aac", "-ar", "48000", "-ac", "2", "-y", str(t)])
                norm.append(t)
            listfile = tmp / "list.txt"
            listfile.write_text("\n".join(f"file '{str(t).replace(chr(92), '/')}'" for t in norm), encoding="utf-8")
            args = ["-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", "-y", str(out)]
            ff(args, dry=a.dry_run)
            say(f"完成  {out.name}  {human_size(out.stat().st_size)}  [已统一到 {bw}x{bh}/{bfps}fps]")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _escape_sub(path):
    """libass 在 Windows 上的实测结论: 正斜杠 + 不转义冒号即可;
    路径含空格/逗号/方括号时用单引号包裹 (ffmpeg 7.1 实测通过)。"""
    p = str(Path(path).resolve()).replace("\\", "/")
    if re.search(r"[ ,\[\];()]", p):
        p = "'" + p.replace("'", r"\'") + "'"
    return p


def cmd_mux(a):
    vid, sub = Path(a.video), Path(a.subtitle)
    for p in (vid, sub):
        if not p.is_file():
            die("文件不存在: " + str(p))
    ext = vid.suffix.lower().lstrip(".") or "mp4"
    out = unique_path(auto_output(vid, ext, a.output), force=a.yes)
    if a.burn:
        vf = f"subtitles='{_escape_sub(sub)}':force_style='FontName=Microsoft YaHei,FontSize=20'"
        args = ["-i", str(vid), "-vf", vf] + _video_codec_args(a) + ["-c:a", "copy", "-y", str(out)]
        say("[模式] 硬字幕 (画面烧录, 任何播放器都显示, 不可关闭)")
    else:
        subcodec = "mov_text" if ext in ("mp4", "mov", "m4v") else "srt"
        args = ["-i", str(vid), "-i", str(sub), "-map", "0", "-map", "1:0",
                "-c", "copy", "-c:s", subcodec, "-y", str(out)]
        say("[模式] 软字幕 (可开关的独立轨道)")
    ff(args, dry=a.dry_run)
    if not a.dry_run:
        say(f"完成  {out.name}  {human_size(out.stat().st_size)}  字幕轨 {meta(out)['subtitles'] or '无'}")


def cmd_frames(a):
    src = Path(a.input)
    if not src.is_file():
        die("文件不存在: " + str(src))
    m = meta(src)
    outdir = Path(a.outdir or src.parent / (src.stem + "_frames"))
    outdir.mkdir(parents=True, exist_ok=True)
    times = []
    if a.at:
        for t in str(a.at).split(","):
            t = t.strip()
            if not t:
                continue
            sec = 0.0
            if ":" in t:
                parts = [float(x) for x in t.split(":")]
                for x in parts:
                    sec = sec * 60 + x
            else:
                sec = float(t)
            times.append(sec)
    if a.count:
        n = max(1, a.count)
        step = m["duration"] / (n + 1)
        times += [step * (i + 1) for i in range(n)]
    if not times:
        times = [m["duration"] / 2 if m["duration"] else 0]
    made = []
    for t in sorted(set(round(x, 3) for x in times)):
        name = f"{src.stem}_{hhmmss(t).replace(':', '-')}.png"
        outp = outdir / name
        ff(["-ss", f"{t}", "-i", str(src), "-frames:v", "1", "-y", str(outp)], dry=a.dry_run)
        made.append(outp)
        if not a.dry_run:
            say(f"  {outp.name}  ({hhmmss(t)})")
    say(f"共导出 {len(made)} 帧 → {outdir}")


def cmd_compress(a):
    a.to = "mp4"
    a.mode = "recode"
    if not a.target_size:
        die("请用 --target-size 指定目标体积 (MB), 例如 --target-size 50")
    cmd_convert(a)


# ----------------------------------------------------------------------------
# 子命令: 批量
# ----------------------------------------------------------------------------
def cmd_batch(a):
    root = Path(a.input)
    if not root.is_dir():
        die("不是目录: " + str(root))
    ext = (a.to or "mp4").lower().lstrip(".")
    pattern = a.match or (",".join(sorted(VIDEO_EXTS)) if ext in CONTAINER_VIDEO else ",".join(sorted(IMAGE_EXTS)))
    exts = {e.strip().lower().lstrip(".") for e in pattern.split(",")}
    files = sorted([p for p in (root.rglob("*") if a.recursive else root.glob("*"))
                    if p.is_file() and p.suffix.lower().lstrip(".") in exts])
    files = [p for p in files if p.suffix.lower().lstrip(".") != ext]
    if not files:
        die(f"目录里没有匹配 {','.join(sorted(exts))} 的文件: {root}")
    outdir = Path(a.outdir) if a.outdir else root / ("converted_" + ext)
    outdir.mkdir(parents=True, exist_ok=True)
    say(f"待处理 {len(files)} 个文件 → {outdir}")
    ok = fail = 0
    t0 = time.time()
    for i, p in enumerate(files, 1):
        out = unique_path(outdir / (p.stem + "." + ext), force=a.yes)
        say(f"[{i}/{len(files)}] {p.name}")
        try:
            if ext in IMAGE_EXTS and ext not in ("ico", "heic", "psd"):
                sub = argparse.Namespace(**vars(a))
                sub.input = [str(p)]
                sub.output = str(out)
                cmd_img_silent = ["-i", str(p), "-y", str(out)]
                ff(cmd_img_silent)
            else:
                convert_one(p, out, ext, a)
            ok += 1
        except Exception as e:
            fail += 1
            err(f"  失败: {p.name} → {e}")
    say(f"\n完成 {ok} 个, 失败 {fail} 个, 耗时 {time.time() - t0:.1f}s")


# ----------------------------------------------------------------------------
# 子命令: codecs / formats —— 能力清单
# ----------------------------------------------------------------------------
def cmd_codecs(a):
    bootstrap()
    encs = encoder_list()
    vids, auds = [], []
    for line in encs.splitlines():
        p = line.split()
        if len(p) >= 2 and p[0][:1] in ("V", "A", "S") and "." in p[0]:
            name, desc = p[1], " ".join(p[2:])
            if not re.match(r"^[A-Za-z0-9_.\-]+$", name):
                continue
            if p[0][0] == "V":
                vids.append((name, desc))
            elif p[0][0] == "A":
                auds.append((name, desc))
    hw = [n for n, _ in vids if is_hw_encoder(n)]
    sw = [n for n, _ in vids if not is_hw_encoder(n)]
    if not a.audio:
        say(f"=== 视频编码器 ({len(vids)} 个) ===")
        say(f"硬件加速 ({len(hw)}): " + ", ".join(sorted(hw)))
        say(f"软件编码 ({len(sw)}): " + ", ".join(sorted(sw)))
        say("")
        say("默认映射: h264→" + SW_ENCODERS["h264"] + "  hevc→" + SW_ENCODERS["hevc"]
            + "  vp9→" + SW_ENCODERS["vp9"] + "  av1→" + SW_ENCODERS["av1"])
        say("用法: convert 输入 -t mp4 --encoder h264_nvenc    (也接受 libx264 / hevc_qsv 等原生名)")
        say("本机硬件实测: " + ", ".join(f"{v}={'可用' if _test_hw(v)[0] else '不可用'}"
                                          for v in ("amd", "intel", "nvidia", "mf")))
    else:
        say(f"=== 音频编码器 ({len(auds)} 个) ===")
        for n, d in sorted(auds):
            say(f"  {n:<22}{d[:50]}")
        say("")
        say("用法: audio 输入 -t mp3 --encoder dts   /  convert 输入 -t mkv --aencoder flac")


def cmd_formats(a):
    say("=== 视频容器 ===")
    say(f"{'扩展名':<8}{'视频':<12}{'音频':<12}备注")
    for ext in sorted(CONTAINER_VIDEO):
        venc, aenc = CONTAINER_VIDEO[ext]
        note = ""
        if ext in ("mp4", "mov"):
            note = "加 +faststart, 网页秒开"
        elif ext == "mkv":
            note = "万能容器, 多轨/字幕"
        elif ext == "webm":
            note = "网页用, 编码慢"
        elif ext == "gif":
            note = "两遍调色板"
        elif ext in ("vob", "dat", "m2v", "mpeg1"):
            note = "老式 MPEG, 需显式 -f"
        say(f"{ext:<8}{venc:<12}{str(aenc or '-'):<12}{note}")
    say("")
    say("=== 音频容器 ===")
    say(", ".join(f"{e}({AUDIO_TARGETS[e][0]})" for e in sorted(AUDIO_TARGETS)))
    say("")
    say("=== 图片 ===")
    say(", ".join(sorted(IMAGE_EXTS)))
    say("走 ffmpeg: png/jpg/webp/bmp/tif/gif  |  走 Pillow: ico/tga/pcx/jp2  |  需额外库: heic(pillow-heif)、psd(仅读)")


# ----------------------------------------------------------------------------
# 子命令: hls / stabilize / mix / cover / tag / mkv / seq
# ----------------------------------------------------------------------------
def _video_codec_args(a, codec="h264", extra_before=()):
    """复用的视频编码参数块, 供 hls/stabilize/seq 使用。"""
    if getattr(a, "encoder", None):
        venc, is_hw = resolve_video_encoder(a.encoder)
    else:
        venc, is_hw = pick_video_encoder(codec, getattr(a, "hw", "auto"))
    crf = getattr(a, "crf", None) or VIDEO_PRESETS[getattr(a, "quality", "normal")][0]
    preset = VIDEO_PRESETS[getattr(a, "quality", "normal")][1]
    out = list(extra_before) + ["-c:v", venc]
    if is_hw:
        out += ["-b:v", {18: "6M", 23: "3M", 28: "1.5M", 32: "800k"}[crf], "-rc", "cqp", "-qp", str(crf)]
    elif venc in CRF_VIDEO:
        out += ["-crf", str(crf), "-preset", preset]
    elif venc in QSCALE_VIDEO:
        out += ["-q:v", str(max(2, min(31, int(round(crf * 0.25)))))]
    return out


def cmd_hls(a):
    src = Path(a.input)
    if not src.is_file():
        die("文件不存在: " + str(src))
    info = meta(src)
    outdir = Path(a.outdir or src.parent / (src.stem + "_hls"))
    outdir.mkdir(parents=True, exist_ok=True)
    playlist = outdir / "index.m3u8"
    fps = (info["video"] or {}).get("fps") or 25
    args = ["-i", str(src)]
    if a.scale:
        args += ["-vf", scale_filter(a.scale)]
    args += _video_codec_args(a)
    # 关键帧: 硬件编码器常忽略 force_key_frames, 所以同时给 -g (GOP=切片时长)
    args += ["-g", str(max(1, int(round(a.segment_time * fps)))),
             "-force_key_frames", f"expr:gte(t,n_forced*{a.segment_time})"]
    args += ["-c:a", "aac", "-b:a", "128k", "-ac", "2"]
    args += ["-f", "hls", "-hls_time", str(a.segment_time), "-hls_playlist_type", "vod",
             "-hls_segment_filename", str(outdir / "seg_%03d.ts")]
    args += ["-y", str(playlist)]
    if a.dry_run:
        ff(args, dry=True)
        return
    ff(args)
    segs = sorted(outdir.glob("seg_*.ts"))
    say(f"完成  {playlist.name}  {len(segs)} 个切片  {human_size(sum(s.stat().st_size for s in segs))}")
    say(f"目录  {outdir}")


def cmd_stabilize(a):
    src = Path(a.input)
    if not src.is_file():
        die("文件不存在: " + str(src))
    meta(src)
    ext = (a.to or src.suffix.lstrip(".") or "mp4").lower()
    out = unique_path(auto_output(src, ext, a.output), force=a.yes)
    tmp = Path(tempfile.mkdtemp(prefix="ffstab_"))
    trf = tmp / "transforms.trf"
    try:
        say("[1/2] 检测抖动…")
        ff(["-i", str(src), "-vf",
            f"vidstabdetect=shakiness={a.shakiness}:accuracy=15:result='{trf}'",
            "-f", "null", "-"])
        say("[2/2] 应用平滑…")
        vf = (f"vidstabtransform=input='{trf}':smoothing={a.smoothing}:zoom=0:optzoom=1,"
              f"unsharp=5:5:0.8:3:3:0.4")
        args = ["-i", str(src), "-vf", vf] + _video_codec_args(a)
        if meta(src)["audio"]:
            args += ["-c:a", "copy"]
        if a.scale:
            args = ["-i", str(src), "-vf", vf + "," + scale_filter(a.scale)] + _video_codec_args(a)
            if meta(src)["audio"]:
                args += ["-c:a", "copy"]
        args += ["-y", str(out)]
        ff(args, dry=a.dry_run)
        if not a.dry_run:
            say(f"完成  {out.name}  {human_size(out.stat().st_size)}  [防抖完成]")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cmd_mix(a):
    srcs = [Path(p) for p in a.input]
    for p in srcs:
        if not p.is_file():
            die("文件不存在: " + str(p))
    if len(srcs) < 2:
        die("混音至少要 2 个输入文件")
    for p in srcs:
        m = meta(p)
        if m["video"]:
            warn(f"{p.name} 含视频轨, 混音只取音频")
    ext = (a.to or "mp3").lower().lstrip(".")
    out = unique_path(srcs[0].with_name(srcs[0].stem + "_mix." + ext), force=a.yes)
    enc = resolve_audio_encoder(a.encoder) if a.encoder else AUDIO_TARGETS.get(ext, ("libmp3lame", "mp3"))[0]
    args = []
    for p in srcs:
        args += ["-i", str(p)]
    norm = [f"[{i}:a]" for i in range(len(srcs))]
    filt = "".join(norm) + f"amix=inputs={len(srcs)}:duration={a.duration_mode}:dropout_transition=2[aout]"
    args += ["-filter_complex", filt, "-map", "[aout]", "-c:a", enc]
    args += AUDIO_ARGS.get(enc, [])
    if not (enc.startswith("pcm") or enc in ("flac", "alac")):
        args += ["-b:a", a.bitrate or "192k"]
    mux = MUXER_OF_EXT.get("." + ext) or AUDIO_TARGETS.get(ext, (enc, ext))[1]
    if mux:
        args += ["-f", mux]
    args += ["-y", str(out)]
    ff(args, dry=a.dry_run)
    if not a.dry_run:
        say(f"完成  {out.name}  {human_size(out.stat().st_size)}  {len(srcs)} 轨混音")


def cmd_cover(a):
    media, img = Path(a.input), Path(a.image)
    for p in (media, img):
        if not p.is_file():
            die("文件不存在: " + str(p))
    m = meta(media)
    ext = media.suffix.lstrip(".").lower()
    if m["video"]:
        die("这个命令用于给音频加封面; 视频请用 mux 子命令加字幕")
    out = unique_path(auto_output(media, ext, a.output), force=a.yes)
    args = ["-i", str(media), "-i", str(img), "-map", "0:a", "-map", "1:v",
            "-c:a", "copy", "-c:v", "mjpeg", "-disposition:v:0", "attached_pic"]
    if ext in ("mp3",):
        args += ["-id3v2_version", "3"]
    mux = MUXER_OF_EXT.get("." + ext)
    if mux:
        args += ["-f", mux]
    args += ["-y", str(out)]
    ff(args, dry=a.dry_run)
    if not a.dry_run:
        say(f"完成  {out.name}  {human_size(out.stat().st_size)}  [已嵌入封面]")


def cmd_tag(a):
    src = Path(a.input)
    if not src.is_file():
        die("文件不存在: " + str(src))
    meta(src)
    ext = src.suffix.lstrip(".").lower()
    out = unique_path(auto_output(src, ext, a.output), force=a.yes)
    args = ["-i", str(src), "-map", "0", "-c", "copy"]
    pairs = {"title": a.title, "artist": a.artist, "album": a.album,
             "album_artist": a.album_artist, "date": a.date, "comment": a.comment, "genre": a.genre}
    for k, v in pairs.items():
        if v:
            args += ["-metadata", f"{k}={v}"]
    if ext == "mp3":
        args += ["-id3v2_version", "3"]
    mux = MUXER_OF_EXT.get("." + ext)
    if mux:
        args += ["-f", mux]
    args += ["-y", str(out)]
    ff(args, dry=a.dry_run)
    if not a.dry_run:
        say(f"完成  {out.name}  [已写入标签] " + ", ".join(f"{k}={v}" for k, v in pairs.items() if v))


def cmd_mkv(a):
    bootstrap()
    mkv = MKVMERGE
    if not mkv:
        die("没有找到 mkvmerge。请安装 MKVToolNix 并确保 mkvmerge 在 PATH 中,\n"
            "  或运行: ffconv setup --mkvmerge <mkvmerge 路径>")
    srcs = [Path(p) for p in a.input]
    out = unique_path(Path(a.output) if a.output else auto_output(srcs[0], "mkv"), force=a.yes)
    cmd = [str(mkv), "-o", str(out)]
    if a.no_audio:
        cmd += ["--no-audio"]
    if a.no_video:
        cmd += ["--no-video"]
    cmd += [str(p) for p in srcs]
    if a.dry_run:
        say("  " + " ".join(_quote_for_display(c) for c in cmd))
        return
    rc, o = run(cmd)
    if rc != 0:
        die("mkvmerge 失败:\n" + o.strip()[-800:])
    say(f"完成  {out.name}  {human_size(out.stat().st_size)}  [mkvmerge 封装]")
    for line in o.splitlines():
        if "Progress" not in line and line.strip():
            say("  " + line.strip()[:110])


def cmd_seq(a):
    src = Path(a.input)
    if not src.exists():
        die("路径不存在: " + str(src))
    if a.reverse:
        if not src.is_dir():
            die("反向(图片序列→视频)需要输入目录")
        # 自动识别序列是 png 还是 jpg, 避免默认值踩空
        if not a.pattern:
            a.pattern = "*.png" if list(src.glob("*.png")) else "*.jpg"
        imgs = sorted(src.glob(a.pattern))
        if not imgs:
            die(f"目录里没有匹配 {a.pattern} 的图片")
        fmt = "png" if a.pattern.endswith("png") else "jpg"
        name_pattern = a.name_pattern or ("%04d.png" if fmt == "png" else "%04d.jpg")
        out = unique_path(Path(a.output) if a.output else src / (src.name + "_seq.mp4"), force=a.yes)
        args = ["-framerate", str(a.fps), "-i", str(src / name_pattern)]
        args += _video_codec_args(a)
        args += ["-pix_fmt", "yuv420p", "-y", str(out)]
        ff(args, dry=a.dry_run)
        if not a.dry_run:
            say(f"完成  {out.name}  {len(imgs)} 帧 → {human_size(out.stat().st_size)}")
        return
    if src.is_dir():
        die("正向(视频→图片)需要输入视频文件; 加 --reverse 才是图片序列转视频")
    outdir = Path(a.outdir or src.parent / (src.stem + "_frames_seq"))
    outdir.mkdir(parents=True, exist_ok=True)
    args = ["-i", str(src), "-vf", f"fps={a.fps}"]
    if a.scale:
        args[-1] += "," + scale_filter(a.scale)
    args += ["-q:v", "2", "-y", str(outdir / (a.name_pattern or "%04d.jpg"))]
    ff(args, dry=a.dry_run)
    if not a.dry_run:
        n = len(list(outdir.glob("*.jpg"))) + len(list(outdir.glob("*.png")))
        say(f"完成  {n} 张图 → {outdir}")


# ----------------------------------------------------------------------------
# 子命令: 文档 / PDF (需要带 pymupdf / pillow 的 Python)
# ----------------------------------------------------------------------------
def _aux(*args, quiet=False):
    bootstrap()
    aux = Path(__file__).resolve().parent / "aux_tool.py"
    py = DOC_PY if python_has_doc_deps(DOC_PY) else sys.executable
    cmd = [str(py), str(aux)] + [str(x) for x in args]
    # 统一捕获输出再回显, 避免子进程直接写控制台导致中文乱码 / 顺序错乱
    rc, out = run(cmd, quiet=True)
    if rc != 0:
        die("文档任务失败:\n" + out.strip()[-1500:])
    if out.strip():
        say(out.strip())
    return out


def cmd_doc2pdf(a):
    for p in a.input:
        p = Path(p)
        if not p.is_file():
            die("文件不存在: " + str(p))
        out = a.output if (a.output and len(a.input) == 1) else None
        _aux("doc2pdf", str(p), out or "-")


def cmd_pdf(a):
    p = Path(a.input)
    if not p.is_file():
        die("文件不存在: " + str(p))
    _aux(a.pdf_action, str(p), a.output or "-", *(["--pages", a.pages] if getattr(a, "pages", None) else []))


def cmd_img2pdf(a):
    srcs = [Path(p) for p in a.input]
    for p in srcs:
        if not p.is_file():
            die("文件不存在: " + str(p))
    out = Path(a.output) if a.output else srcs[0].with_suffix(".pdf")
    out = unique_path(out, force=a.yes)
    _aux("img2pdf", "--output", str(out), *[str(p) for p in srcs])


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def add_out(ap, default_ext=None):
    ap.add_argument("-o", "--output", help="输出文件 (只处理一个输入时生效)")
    ap.add_argument("--outdir", help="输出目录 (批量时用)")
    ap.add_argument("-y", "--yes", action="store_true", help="覆盖同名文件 (默认自动加 _1 后缀)")
    ap.add_argument("--dry-run", action="store_true", help="只打印将要执行的命令, 不实际转换")


def add_enc(ap, with_target=True):
    ap.add_argument("--hw", default="auto", choices=["auto", "amd", "intel", "nvidia", "mf", "none"],
                    help="硬件编码: auto=优先 AMD(本机 Radeon), none=纯 CPU")
    ap.add_argument("--encoder", help="直接指定视频编码器 (libx264/h264_nvenc/hevc_qsv/rv20...)")
    ap.add_argument("--aencoder", help="直接指定音频编码器 (libopus/dca/flac/libopencore_amrnb...)")
    ap.add_argument("--quality", default="normal", choices=list(VIDEO_PRESETS),
                    help="画质档: high 存档 / normal 通用 / small 压体积 / tiny 极限")
    ap.add_argument("--crf", type=int, help="手动指定 CRF (越小越清晰越大)")
    ap.add_argument("--codec", choices=["h264", "hevc", "vp9", "av1", "mpeg4"], help="视频编码")
    ap.add_argument("--fps", type=float, help="帧率")
    ap.add_argument("--scale", help="分辨率: 1080p / 720p / 1280x720 / 854")
    ap.add_argument("--audio-bitrate", dest="audio_bitrate", help="音频码率, 如 128k")
    ap.add_argument("--no-audio", action="store_true", help="去掉音轨")
    ap.add_argument("--start", help="起始时间 (秒或 hh:mm:ss)")
    ap.add_argument("--duration", help="截取时长")
    if with_target:
        ap.add_argument("--target-size", dest="target_size", type=float, help="目标体积 MB")
    ap.add_argument("--mode", default="auto", choices=["auto", "remux", "recode"],
                    help="auto=编码兼容时只换封装(最快零损失)")
    ap.add_argument("--no-fallback", action="store_true", help="硬件编码失败时不回退 CPU")


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="ffconv",
        description="ffconv —— 视频/音频/图片/文档 格式转换 (基于 ffmpeg)",
        epilog="例: ffconv convert a.mkv -t mp4 --quality high     ffconv doctor",
    )
    ap.add_argument("-V", "--version", action="version", version=f"ffconv {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("probe", help="查看文件真实编码信息")
    p.add_argument("file")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("doctor", help="自检环境 (ffmpeg/硬件编码/Office)")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("setup", help="记录 ffmpeg / ffprobe / python / mkvmerge 路径")
    for k in ("ffmpeg", "ffprobe", "python", "mkvmerge"):
        p.add_argument("--" + k)
    p.set_defaults(func=cmd_setup)

    p = sub.add_parser("convert", help="视频互转 (含压缩)")
    p.add_argument("input", nargs="+")
    p.add_argument("-t", "--to", help="目标格式, 如 mp4/mkv/webm/gif")
    add_enc(p)
    add_out(p)
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("audio", help="提取音频 / 音频格式互转")
    p.add_argument("input")
    p.add_argument("-t", "--to", default="mp3")
    p.add_argument("-b", "--bitrate", help="码率 kbps, 如 192")
    p.add_argument("--encoder", help="直接指定音频编码器 (libopus/dca/real_144/...)")
    p.add_argument("--channels", type=int, choices=[1, 2], help="声道数")
    p.add_argument("--sample-rate", dest="sample_rate", type=int)
    p.add_argument("--start")
    p.add_argument("--duration")
    add_out(p)
    p.set_defaults(func=cmd_audio)

    p = sub.add_parser("codecs", help="列出本机可用的视频/音频编码器")
    p.add_argument("--audio", action="store_true", help="只看音频编码器")
    p.set_defaults(func=cmd_codecs)

    p = sub.add_parser("formats", help="列出支持的容器与默认编码")
    p.set_defaults(func=cmd_formats)

    p = sub.add_parser("hls", help="转成 HLS 切片 (m3u8 + ts)")
    p.add_argument("input")
    p.add_argument("--outdir", help="输出目录 (默认 源名_hls)")
    p.add_argument("--segment-time", dest="segment_time", type=float, default=6, help="单个切片秒数")
    add_enc(p, with_target=False)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_hls)

    p = sub.add_parser("stabilize", help="视频防抖 (两遍 vidstab)")
    p.add_argument("input")
    p.add_argument("--shakiness", type=int, default=5, help="抖动强度 1-10")
    p.add_argument("--smoothing", type=int, default=10, help="平滑帧数")
    p.add_argument("-t", "--to")
    add_enc(p, with_target=False)
    add_out(p)
    p.set_defaults(func=cmd_stabilize)

    p = sub.add_parser("mix", help="多轨音频混音 (amix)")
    p.add_argument("input", nargs="+")
    p.add_argument("-t", "--to", default="mp3")
    p.add_argument("--duration-mode", dest="duration_mode", default="longest",
                   choices=["longest", "shortest", "first"], help="混音长度策略")
    p.add_argument("--encoder")
    p.add_argument("-b", "--bitrate")
    add_out(p)
    p.set_defaults(func=cmd_mix)

    p = sub.add_parser("cover", help="给音频嵌入封面图")
    p.add_argument("input")
    p.add_argument("image")
    add_out(p)
    p.set_defaults(func=cmd_cover)

    p = sub.add_parser("tag", help="写入标题/艺术家/专辑等标签")
    p.add_argument("input")
    for k in ("title", "artist", "album", "album-artist", "date", "comment", "genre"):
        p.add_argument("--" + k, dest=k.replace("-", "_"))
    add_out(p)
    p.set_defaults(func=cmd_tag)

    p = sub.add_parser("mkv", help="用 mkvmerge 封装/合并 (MKV 专用)")
    p.add_argument("input", nargs="+")
    p.add_argument("--no-audio", action="store_true", help="只保留视频")
    p.add_argument("--no-video", action="store_true", help="只保留音频")
    add_out(p)
    p.set_defaults(func=cmd_mkv)

    p = sub.add_parser("seq", help="视频↔图片序列")
    p.add_argument("input")
    p.add_argument("--reverse", action="store_true", help="图片序列→视频")
    p.add_argument("--pattern", help="图片通配符, 默认 *.png")
    p.add_argument("--name-pattern", dest="name_pattern", help="序列命名模板, 默认 %04d.png/.jpg")
    add_enc(p, with_target=False)
    add_out(p)
    p.set_defaults(func=cmd_seq)

    p = sub.add_parser("img", help="图片格式互转 (png/jpg/webp/ico/tif)")
    p.add_argument("input", nargs="+")
    p.add_argument("-t", "--to", default="png")
    p.add_argument("--width", type=int, help="等比缩放到指定宽度")
    p.add_argument("--quality-jpg", dest="quality_jpg", type=int, default=85, help="有损画质 1-100")
    add_out(p)
    p.set_defaults(func=cmd_img)

    p = sub.add_parser("merge", help="多段视频合并")
    p.add_argument("input", nargs="+")
    p.add_argument("--recode", action="store_true", help="强制重编码拼接")
    add_out(p)
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("mux", help="给视频加字幕 (软/硬)")
    p.add_argument("video")
    p.add_argument("subtitle")
    p.add_argument("--burn", action="store_true", help="烧录进画面 (硬字幕)")
    p.add_argument("--hw", default="auto")
    add_out(p)
    p.set_defaults(func=cmd_mux)

    p = sub.add_parser("frames", help="按时间点抽帧")
    p.add_argument("input")
    p.add_argument("--at", help="时间点, 逗号分隔, 如 00:01:30,00:03:00")
    p.add_argument("--count", type=int, help="均匀抽取 N 帧")
    add_out(p)
    p.set_defaults(func=cmd_frames)

    p = sub.add_parser("compress", help="压到指定体积")
    p.add_argument("input", nargs="+")
    add_enc(p, with_target=False)
    p.add_argument("--target-size", dest="target_size", type=float, required=True, help="目标体积 MB")
    p.add_argument("-t", "--to", default="mp4")
    add_out(p)
    p.set_defaults(func=cmd_compress)

    p = sub.add_parser("batch", help="整目录批量转换")
    p.add_argument("input")
    p.add_argument("-t", "--to", default="mp4")
    p.add_argument("--match", help="源扩展名, 逗号分隔 (默认按目标类型推断)")
    p.add_argument("--recursive", action="store_true")
    add_enc(p)
    add_out(p)
    p.set_defaults(func=cmd_batch)

    p = sub.add_parser("doc2pdf", help="Word/Excel/PPT → PDF")
    p.add_argument("input", nargs="+")
    add_out(p)
    p.set_defaults(func=cmd_doc2pdf)

    p = sub.add_parser("img2pdf", help="多张图片 → 一个 PDF")
    p.add_argument("input", nargs="+")
    add_out(p)
    p.set_defaults(func=cmd_img2pdf)

    p = sub.add_parser("pdf2docx", help="PDF → Word")
    p.add_argument("input")
    p.add_argument("--pages", help="页码范围, 如 0,2 或 0-5")
    add_out(p)
    p.set_defaults(func=cmd_pdf, pdf_action="pdf2docx")

    p = sub.add_parser("pdf2text", help="PDF → 纯文本")
    p.add_argument("input")
    p.add_argument("--pages")
    add_out(p)
    p.set_defaults(func=cmd_pdf, pdf_action="pdf2text")

    p = sub.add_parser("pdf2img", help="PDF 每页导出图片")
    p.add_argument("input")
    p.add_argument("--pages")
    add_out(p)
    p.set_defaults(func=cmd_pdf, pdf_action="pdf2img")

    p = sub.add_parser("pdfinfo", help="PDF 页数/尺寸/元信息")
    p.add_argument("input")
    add_out(p)
    p.set_defaults(func=cmd_pdf, pdf_action="pdfinfo")

    a = ap.parse_args(argv)
    bootstrap()
    try:
        a.func(a)
    except RuntimeError as e:
        die(str(e))
    except KeyboardInterrupt:
        die("已中断", 130)


if __name__ == "__main__":
    main()
