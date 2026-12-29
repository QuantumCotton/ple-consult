"""Read project documents and re-open generated files. Never execute a document."""

import io
import json
import zipfile
from contextlib import closing
from pathlib import PurePosixPath as Path
from xml.etree import ElementTree as ET

import wire
from PIL import Image


def page(data, path, index=1):
    if path.lower().endswith(".pdf"):
        import pypdfium2

        with closing(pypdfium2.PdfDocument(data)) as pdf:
            if not 1 <= index <= len(pdf):
                raise ValueError("page outside PDF")
            pg = pdf[index - 1]
            k = min(2.7, 3200 / max(pg.get_size()))
            return pg.render(scale=k).to_pil().copy()
    with Image.open(io.BytesIO(data)) as im:
        if im.width * im.height > 30000000:
            raise ValueError("crop oversize input in task first")
        im.seek(index - 1)
        return wire.rgb(im).copy()


def inspect(data, path):
    suf = Path(path.lower()).suffix
    if not data:
        raise ValueError("empty file")
    if suf in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"):
        return "Raster pixels " + str(page(data, path).size)
    if suf in (".xlsx", ".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        lines = []
        for ws in wb:
            lines.append("Sheet " + ws.title)
            for row in ws.iter_rows():
                lines.append(
                    " | ".join(
                        str(c.coordinate) + "=" + str(c.value)
                        for c in row
                        if c.value is not None
                    )
                )
                if len(lines) > 60000:
                    raise ValueError("Workbook needs targeted reading")
        wb.close()
        return "\n".join(lines)
    if suf in (".docx", ".pptx", ".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if (
                not z.namelist()
                or sum(i.file_size for i in z.infolist()) > 256 * 1024**2
            ):
                raise ValueError("Invalid archive size")
            if z.testzip():
                raise ValueError("bad archive member")
            if suf == ".zip":
                return "\n".join(z.namelist())
            prefix = "word/document.xml" if suf == ".docx" else "ppt/slides/slide"
            rows = []
            for k in z.namelist():
                if k.startswith(prefix) and k.endswith(".xml"):
                    rows.append(" ".join(ET.fromstring(z.read(k)).itertext()))
            if not rows:
                raise ValueError("Missing office document body")
            return "\n".join(rows)
    if suf == ".pdf":
        import pypdfium2

        with closing(pypdfium2.PdfDocument(data)) as pdf:
            if not len(pdf):
                raise ValueError("No pages")
            return "\n".join(
                "Page " + str(i + 1) + " " + pg.get_textpage().get_text_bounded()
                for i, pg in enumerate(pdf)
            )
    if suf == ".py":
        compile(data, path, "exec")
    if suf == ".json":
        json.loads(data)
    if suf in (".svg", ".xml"):
        ET.fromstring(data)
    return data.decode("utf-8", errors="replace")


def view(data, path, p=1, box=None):
    im = page(data, path, p)
    if box:
        im = im.crop(wire.crop_box(box, im.size))
    return wire.uri(im, 2100, 2 if box else 1)
