#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aux_tool.py —— 文档 / PDF / 特殊图片格式任务

需要带 pymupdf / Pillow / pywin32 的 Python 运行:
    pip install pymupdf pillow pywin32 pdf2docx
    python aux_tool.py <子命令> ...

通常不直接调用, 由 ffconv.py 转交。
"""
import argparse
import os
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def say(m=""):
    print(m, flush=True)


def die(m, c=1):
    print("[错误] " + m, file=sys.stderr, flush=True)
    sys.exit(c)


def resolve_out(src, out, suffix):
    if out and out != "-":
        return Path(out)
    return Path(src).with_suffix(suffix)


def doc2pdf(src, out):
    """Word / Excel / PowerPoint → PDF (走 Office COM, 字体与排版最准)。"""
    src = Path(src).resolve()
    if not src.is_file():
        die("文件不存在: " + str(src))
    ext = src.suffix.lower()
    outpath = resolve_out(src, out, ".pdf").resolve()
    outpath.parent.mkdir(parents=True, exist_ok=True)
    import win32com.client as win32

    app = prog = None
    try:
        if ext in (".doc", ".docx", ".rtf", ".odt", ".txt", ".docm"):
            app = win32.DispatchEx("Word.Application")
            app.Visible = False
            app.DisplayAlerts = 0
            doc = app.Documents.Open(str(src), ReadOnly=True)
            # 17 = wdExportFormatPDF
            doc.ExportAsFixedFormat(str(outpath), 17, False, 0, 0, 1, 0)
            doc.Close(False)
            prog = "Word"
        elif ext in (".xls", ".xlsx", ".xlsm", ".csv", ".ods"):
            app = win32.DispatchEx("Excel.Application")
            app.Visible = False
            app.DisplayAlerts = False
            wb = app.Workbooks.Open(str(src), ReadOnly=True)
            # 0 = xlTypePDF
            wb.ExportAsFixedFormat(0, str(outpath))
            wb.Close(False)
            prog = "Excel"
        elif ext in (".ppt", ".pptx", ".pps", ".ppsx"):
            app = win32.DispatchEx("PowerPoint.Application")
            pres = app.Presentations.Open(str(src), WithWindow=False)
            # 32 = ppSaveAsPDF
            pres.SaveAs(str(outpath), 32)
            pres.Close()
            prog = "PowerPoint"
        else:
            die(f"不支持的文档类型: {ext} (支持 Word/Excel/PPT 系)")
    finally:
        try:
            if app is not None:
                app.Quit()
        except Exception:
            pass
    if not outpath.is_file():
        die("转换后没有生成 PDF, 请检查文件是否被加密或损坏")
    size = outpath.stat().st_size
    say(f"完成  {outpath.name}  {size / 1024:.0f} KB  [{prog} → PDF]")


def img2pdf(files, out, dpi=150):
    """多张图片 → 单个 PDF, 每张一页, 页面尺寸等于图片尺寸。"""
    import pymupdf

    paths = [Path(f).resolve() for f in files]
    for p in paths:
        if not p.is_file():
            die("文件不存在: " + str(p))
    outpath = Path(out).resolve()
    doc = pymupdf.open()
    try:
        for p in paths:
            pix = pymupdf.open(str(p))
            page_src = pix[0]
            pw, ph = page_src.rect.width, page_src.rect.height
            pix.close()
            page = doc.new_page(width=pw, height=ph)
            page.insert_image(page.rect, filename=str(p))
        outpath.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(outpath))
    finally:
        doc.close()
    say(f"完成  {outpath.name}  {outpath.stat().st_size / 1024:.0f} KB  {len(paths)} 页")


def pdf2docx(src, out, pages=None):
    from pdf2docx import Converter

    src = Path(src).resolve()
    outpath = resolve_out(src, out, ".docx").resolve()
    cv = Converter(str(src))
    try:
        if pages:
            pairs = []
            for part in str(pages).split(","):
                part = part.strip()
                if not part:
                    continue
                if "-" in part:
                    a, b = part.split("-", 1)
                    for i in range(int(a), int(b) + 1):
                        pairs.append(i)
                else:
                    pairs.append(int(part))
            cv.convert(str(outpath), pages=pairs)
        else:
            cv.convert(str(outpath))
    finally:
        cv.close()
    if not outpath.is_file():
        die("转换失败, 未生成 docx")
    say(f"完成  {outpath.name}  {outpath.stat().st_size / 1024:.0f} KB  [PDF → Word]")


def _page_range(doc, pages):
    if not pages:
        return list(range(doc.page_count))
    idx = []
    for part in str(pages).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            idx += list(range(int(a), int(b) + 1))
        else:
            idx.append(int(part))
    return [i for i in idx if 0 <= i < doc.page_count]


def pdf2text(src, out, pages=None):
    import pymupdf

    src = Path(src).resolve()
    outpath = resolve_out(src, out, ".txt")
    doc = pymupdf.open(str(src))
    try:
        chunks = []
        for i in _page_range(doc, pages):
            chunks.append(f"===== 第 {i + 1} 页 =====\n" + doc[i].get_text("text"))
    finally:
        doc.close()
    text = "\n".join(chunks)
    outpath.write_text(text, encoding="utf-8")
    say(f"完成  {outpath.name}  {len(text)} 字符  [PDF → 文本]")


def pdf2img(src, out, pages=None, dpi=150):
    import pymupdf

    src = Path(src).resolve()
    if out and out != "-":
        outdir = Path(out)
        if outdir.suffix.lower() in (".png", ".jpg"):
            outdir = outdir.with_suffix("")
        outdir.mkdir(parents=True, exist_ok=True)
    else:
        outdir = src.parent / (src.stem + "_pages")
        outdir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(str(src))
    made = []
    try:
        for i in _page_range(doc, pages):
            pix = doc[i].get_pixmap(dpi=dpi)
            f = outdir / f"{src.stem}_p{i + 1:03d}.png"
            pix.save(str(f))
            made.append(f)
    finally:
        doc.close()
    say(f"完成  {len(made)} 张 → {outdir}")


def pdfinfo(src):
    import pymupdf

    src = Path(src).resolve()
    doc = pymupdf.open(str(src))
    try:
        meta = doc.metadata or {}
        say(f"文件      {src}")
        say(f"页数      {doc.page_count}")
        if doc.page_count:
            r = doc[0].rect
            say(f"首页尺寸  {r.width:.0f} x {r.height:.0f} pt  ({r.width / 72 * 25.4:.0f} x {r.height / 72 * 25.4:.0f} mm)")
        say(f"文件大小  {src.stat().st_size / 1024:.0f} KB")
        for k in ("title", "author", "creator", "producer", "creationDate"):
            if meta.get(k):
                say(f"{k:<10}{meta[k]}")
        text_len = sum(len(doc[i].get_text("text").strip()) for i in range(min(doc.page_count, 5)))
        say(f"文本层    {'有 (可复制/可检索)' if text_len > 20 else '无 (疑似扫描件, 需 OCR)'}")
    finally:
        doc.close()


def imgconv(src, out, fmt, width=0, quality=85):
    from PIL import Image

    src = Path(src).resolve()
    outpath = Path(out).resolve()
    outpath.parent.mkdir(parents=True, exist_ok=True)
    fmt = fmt.lower()
    im = Image.open(str(src))
    if width:
        h = max(1, round(im.height * width / im.width))
        im = im.resize((width, h), Image.LANCZOS)
    if fmt == "ico":
        # Windows 图标必须是方形: 先补成正方形透明画布, 否则 PIL 会按比例缩放
        # 生成 (9,16)、(14,24) 这类畸形尺寸 (真实踩过的 bug)
        im = im.convert("RGBA")
        side = max(im.size)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
        sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        canvas.save(str(outpath), format="ICO", sizes=sizes)
    elif fmt == "heic":
        try:
            import pillow_heif
        except ImportError:
            die("转 HEIC 需要 pillow-heif://n  pip install pillow-heif")
        pillow_heif.register_heif_opener()
        im.convert("RGB").save(str(outpath), format="HEIF", quality=quality)
    elif fmt == "jp2":
        im.save(str(outpath), format="JPEG2000", quality_mode="rates", quality_layers=[quality / 10])
    elif fmt == "psd":
        die("Pillow 只能读 PSD, 不能写 PSD。\n  需要输出 PSD 请用 Photoshop / GIMP / Krita 等图像编辑器。")
    elif fmt in ("tif", "tiff"):
        im.save(str(outpath), format="TIFF", compression="tiff_lzw")
    elif fmt == "tga":
        im.save(str(outpath), format="TGA")
    elif fmt == "pcx":
        im.save(str(outpath), format="PCX")
    elif fmt in ("jpg", "jpeg"):
        im.convert("RGB").save(str(outpath), format="JPEG", quality=quality, optimize=True)
    elif fmt == "webp":
        im.save(str(outpath), format="WEBP", quality=quality)
    elif fmt == "png":
        im.save(str(outpath), format="PNG", optimize=True)
    elif fmt == "bmp":
        im.save(str(outpath), format="BMP")
    else:
        die(f"不支持的目标格式: {fmt}")
    say(f"完成  {outpath.name}  {outpath.stat().st_size / 1024:.0f} KB  ({Image.open(str(outpath)).size[0]}x"
        f"{Image.open(str(outpath)).size[1]})")


def main():
    ap = argparse.ArgumentParser(prog="aux_tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("doc2pdf")
    p.add_argument("src")
    p.add_argument("out")

    p = sub.add_parser("img2pdf")
    p.add_argument("--output", "-o", required=True)
    p.add_argument("files", nargs="+")

    for name in ("pdf2docx", "pdf2text", "pdf2img"):
        p = sub.add_parser(name)
        p.add_argument("src")
        p.add_argument("out", nargs="?", default="-")
        p.add_argument("--pages")

    p = sub.add_parser("pdfinfo")
    p.add_argument("src")
    p.add_argument("out", nargs="?", default="-")

    p = sub.add_parser("imgconv")
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--format", required=True)
    p.add_argument("--width", type=int, default=0)
    p.add_argument("--quality", type=int, default=85)

    a = ap.parse_args()
    if a.cmd == "doc2pdf":
        doc2pdf(a.src, a.out)
    elif a.cmd == "img2pdf":
        img2pdf(a.files, a.output)
    elif a.cmd == "pdf2docx":
        pdf2docx(a.src, a.out, getattr(a, "pages", None))
    elif a.cmd == "pdf2text":
        pdf2text(a.src, a.out, getattr(a, "pages", None))
    elif a.cmd == "pdf2img":
        pdf2img(a.src, a.out, getattr(a, "pages", None))
    elif a.cmd == "pdfinfo":
        pdfinfo(a.src)
    elif a.cmd == "imgconv":
        imgconv(a.src, a.out, a.format, a.width, a.quality)


if __name__ == "__main__":
    main()
