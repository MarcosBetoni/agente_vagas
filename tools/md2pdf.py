"""Generate a single-column, ATS-friendly PDF with selectable text from Markdown (stdlib only).

Uses standard PDF Type1 fonts (Helvetica / Helvetica-Bold / Helvetica-Oblique) with
WinAnsiEncoding. Reads TTF glyph metrics when available on Windows, Linux, or macOS,
and falls back to built-in Helvetica character width estimates so it runs reliably
in headless Linux/CI environments with zero external dependencies.

Features:
- Unescapes Markdown currency escapes (`\\$` -> `$`).
- Keeps `###` experience/project blocks together on a single page (`break-inside: avoid`).
- Prevents orphaned `##` section headers at the bottom of a page.
- Supports both `- ` and `* ` bullet lists as well as italic location lines (`*Helsinki*`).
- Configurable PDF metadata via `--title`, `--author`, `--lang`, and `--max-pages`.

Usage:
    python tools/md2pdf.py input.md output.pdf --title "Resume - Jane Doe" --author "Jane Doe"
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import struct
import sys
from typing import Callable

FONT_REF = {"R": "/F1", "B": "/F2", "I": "/F3"}

PAGE_W, PAGE_H = 595.28, 841.89  # A4 in points
MARGIN_X, MARGIN_T, MARGIN_B = 40.0, 32.0, 32.0
USABLE_H = PAGE_H - MARGIN_T - MARGIN_B

REGULAR_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
)

BOLD_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
)

# Approximate Helvetica metrics (in 1/1000 em) used as a portable CI/Linux fallback
# when no compatible TTF file is installed on the host.
_FALLBACK_WIDTHS_REGULAR = {
    " ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667, "'": 191,
    "(": 333, ")": 333, "*": 389, "+": 584, ",": 278, "-": 333, ".": 278, "/": 278,
    "0": 556, "1": 556, "2": 556, "3": 556, "4": 556, "5": 556, "6": 556, "7": 556,
    "8": 556, "9": 556, ":": 278, ";": 278, "<": 584, "=": 584, ">": 584, "?": 556,
    "@": 1015, "A": 667, "B": 667, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778,
    "H": 722, "I": 278, "J": 500, "K": 667, "L": 556, "M": 833, "N": 722, "O": 778,
    "P": 667, "Q": 778, "R": 722, "S": 667, "T": 611, "U": 722, "V": 667, "W": 944,
    "X": 667, "Y": 667, "Z": 611, "[": 278, "\\": 278, "]": 278, "^": 469, "_": 556,
    "`": 333, "a": 556, "b": 556, "c": 500, "d": 556, "e": 556, "f": 278, "g": 556,
    "h": 556, "i": 222, "j": 222, "k": 500, "l": 222, "m": 833, "n": 556, "o": 556,
    "p": 556, "q": 556, "r": 333, "s": 500, "t": 278, "u": 556, "v": 500, "w": 722,
    "x": 500, "y": 500, "z": 500, "{": 334, "|": 260, "}": 334, "~": 584,
    "\u2013": 556, "\u2014": 1000, "\u2022": 350,
}

WidthFn = Callable[[str], float]


def load_ttf_widths(path: str) -> WidthFn:
    """Read advance widths from a TrueType font's cmap/hmtx tables."""
    data = Path(path).read_bytes()
    num_tables = struct.unpack(">H", data[4:6])[0]
    tables: dict[str, int] = {}
    for i in range(num_tables):
        tag, _, offset, _ = struct.unpack(">4sIII", data[12 + 16 * i : 28 + 16 * i])
        tables[tag.decode("ascii", errors="ignore")] = offset

    upem = struct.unpack(">H", data[tables["head"] + 18 : tables["head"] + 20])[0]
    nhm = struct.unpack(">H", data[tables["hhea"] + 34 : tables["hhea"] + 36])[0]
    hm = tables["hmtx"]
    adv = [struct.unpack(">H", data[hm + 4 * i : hm + 4 * i + 2])[0] for i in range(nhm)]

    cmap = tables["cmap"]
    nsub = struct.unpack(">H", data[cmap + 2 : cmap + 4])[0]
    sub = None
    for i in range(nsub):
        pid, eid, offset = struct.unpack(">HHI", data[cmap + 4 + 8 * i : cmap + 12 + 8 * i])
        if pid == 3 and eid == 1:
            sub = cmap + offset
            break
    if sub is None:
        raise ValueError(f"Unsupported cmap encoding in font: {path}")

    seg_count = struct.unpack(">H", data[sub + 6 : sub + 8])[0] // 2
    ends = struct.unpack(f">{seg_count}H", data[sub + 14 : sub + 14 + 2 * seg_count])
    s0 = sub + 16 + 2 * seg_count
    starts = struct.unpack(f">{seg_count}H", data[s0 : s0 + 2 * seg_count])
    deltas = struct.unpack(f">{seg_count}h", data[s0 + 2 * seg_count : s0 + 4 * seg_count])
    ro_pos = s0 + 4 * seg_count
    ros = struct.unpack(f">{seg_count}H", data[ro_pos : ro_pos + 2 * seg_count])

    cache: dict[str, float] = {}

    def width(ch: str) -> float:
        if ch in cache:
            return cache[ch]
        code, gid = ord(ch), 0
        for i in range(seg_count):
            if starts[i] <= code <= ends[i]:
                if ros[i] == 0:
                    gid = (code + deltas[i]) & 0xFFFF
                else:
                    ptr = ro_pos + 2 * i + ros[i] + 2 * (code - starts[i])
                    gid = struct.unpack(">H", data[ptr : ptr + 2])[0]
                    if gid:
                        gid = (gid + deltas[i]) & 0xFFFF
                break
        w = adv[min(gid, nhm - 1)] * 1000.0 / upem
        cache[ch] = w
        return w

    return width


def make_fallback_widths(bold: bool = False) -> WidthFn:
    """Return an approximate Helvetica width function when no TTF file is available."""
    scale = 1.06 if bold else 1.0

    def width(ch: str) -> float:
        if ch in _FALLBACK_WIDTHS_REGULAR:
            return _FALLBACK_WIDTHS_REGULAR[ch] * scale
        if ch.isupper():
            return 667.0 * scale
        if ch.islower():
            return 556.0 * scale
        return 556.0 * scale

    return width


def resolve_font_widths() -> tuple[dict[str, WidthFn], str]:
    """Load system TTF metrics if available, otherwise fall back to built-in metrics."""
    for reg_path in REGULAR_FONT_CANDIDATES:
        if Path(reg_path).is_file():
            try:
                reg = load_ttf_widths(reg_path)
            except Exception:
                continue
            bold = None
            for bold_path in BOLD_FONT_CANDIDATES:
                if Path(bold_path).is_file():
                    try:
                        bold = load_ttf_widths(bold_path)
                        break
                    except Exception:
                        continue
            if bold is None:
                bold = make_fallback_widths(bold=True)
            return {"R": reg, "B": bold, "I": reg}, reg_path
    return {
        "R": make_fallback_widths(bold=False),
        "B": make_fallback_widths(bold=True),
        "I": make_fallback_widths(bold=False),
    }, "builtin-helvetica-fallback"


WIDTH_FNS, ACTIVE_FONT_SOURCE = resolve_font_widths()


def text_width(text: str, style: str, size: float) -> float:
    return sum(WIDTH_FNS[style](ch) for ch in text) * size / 1000.0


def pdf_str(text: str) -> str:
    """Encode text as a WinAnsi (cp1252) PDF string literal."""
    encoded = text.encode("cp1252", errors="replace")
    escaped = (
        encoded.decode("latin-1")
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )
    return f"({escaped})"


def unescape_markdown_text(text: str) -> str:
    """Remove inline code backticks and Markdown escapes that leak into rendered output."""
    return text.replace("`", "").replace("\\$", "$")


def parse_runs(text: str, base: str = "R") -> list[tuple[str, str]]:
    """Split text into styled (content, style) runs supporting **bold** and \\$ unescaping."""
    cleaned = unescape_markdown_text(text)
    runs: list[tuple[str, str]] = []
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", cleaned)):
        if part:
            runs.append((part, "B" if i % 2 == 1 else base))
    return runs


def wrap_runs(runs: list[tuple[str, str]], size: float, max_w: float) -> list[list[tuple[str, str]]]:
    """Word-wrap styled runs within max_w points."""
    words: list[tuple[str, str]] = []
    for text, st in runs:
        if text[:1].isspace() and words and not words[-1][0].endswith(" "):
            words[-1] = (words[-1][0] + " ", words[-1][1])
        for tok in re.findall(r"\S+\s*", text):
            words.append((tok, st))

    lines: list[list[tuple[str, str]]] = []
    line: list[tuple[str, str]] = []
    lw = 0.0
    for tok, st in words:
        w_tok = text_width(tok.rstrip(), st, size)
        w_full = text_width(tok, st, size)
        if line and lw + w_tok > max_w:
            lines.append(line)
            line, lw = [], 0.0
        line.append((tok, st))
        lw += w_full
    if line:
        lines.append(line)
    return lines


def parse_items(markdown_text: str) -> list[tuple[str, str]]:
    """Parse a simplified ATS Markdown document into layout items."""
    items: list[tuple[str, str]] = []
    for raw_line in markdown_text.splitlines():
        s = raw_line.strip()
        if not s:
            continue
        if re.fullmatch(r"-{3,}|\*{3,}|_{3,}", s):
            continue
        if s.startswith("> "):
            items.append(("note", s[2:].strip()))
        elif s.startswith("# "):
            items.append(("h1", s[2:].strip()))
        elif s.startswith("## "):
            items.append(("h2", s[3:].strip()))
        elif s.startswith("### "):
            items.append(("h3", s[4:].strip()))
        elif s.startswith("- ") or s.startswith("* "):
            items.append(("li", s[2:].strip()))
        elif s.startswith("*") and s.endswith("*") and not s.startswith("**") and len(s) > 2:
            items.append(("loc", s[1:-1].strip()))
        else:
            items.append(("p", s))
    return items


def group_blocks(items: list[tuple[str, str]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Group each ### entry with its following lines until the next heading (break-inside: avoid)."""
    blocks: list[tuple[str, list[tuple[str, str]]]] = []
    i = 0
    while i < len(items):
        kind, text = items[i]
        if kind == "h3":
            grp = [(kind, text)]
            i += 1
            while i < len(items) and items[i][0] not in ("h1", "h2", "h3"):
                grp.append(items[i])
                i += 1
            blocks.append(("exp", grp))
        else:
            blocks.append(("single", [(kind, text)]))
            i += 1
    return blocks


def measure_item(kind: str, text: str) -> float:
    content_w = PAGE_W - 2 * MARGIN_X
    if kind == "h1":
        lines = wrap_runs(parse_runs(text, "B"), 15.5, content_w)
        return len(lines) * 18 + 1
    if kind == "h2":
        lines = wrap_runs(parse_runs(text.upper(), "B"), 10.5, content_w)
        return 5.5 + len(lines) * 13 + 4.5
    if kind == "h3":
        lines = wrap_runs(parse_runs(text, "B"), 10, content_w)
        return 3 + len(lines) * 11.5 + 0.5
    if kind == "li":
        lines = wrap_runs(parse_runs(text), 9.75, content_w - 12)
        return len(lines) * 11.3 + 0.8
    if kind == "loc":
        lines = wrap_runs(parse_runs(text, "I"), 9.5, content_w)
        return len(lines) * 11.3 + 0.8
    if kind == "note":
        lines = wrap_runs(parse_runs(text, "I"), 8.5, content_w)
        return len(lines) * 10.0 + 1.5
    lines = wrap_runs(parse_runs(text), 9.75, content_w)
    return len(lines) * 11.5 + 1.8


class _PDFRenderer:
    def __init__(self) -> None:
        self.pages: list[list[str]] = []
        self.cur: list[str] = []
        self.y: float = PAGE_H - MARGIN_T

    def new_page(self) -> None:
        if self.cur:
            self.pages.append(self.cur)
        self.cur = []
        self.y = PAGE_H - MARGIN_T

    def ensure(self, height: float) -> None:
        if self.y - height < MARGIN_B and self.cur:
            self.new_page()

    def draw_line(self, segs: list[tuple[str, str]], x: float, size: float) -> None:
        ops = [f"BT 1 0 0 1 {x:.2f} {self.y:.2f} Tm"]
        cur_style = None
        for tok, st in segs:
            if st != cur_style:
                ops.append(f"{FONT_REF[st]} {size} Tf")
                cur_style = st
            ops.append(f"{pdf_str(tok)} Tj")
        ops.append("ET")
        self.cur.append(" ".join(ops))

    def paragraph(
        self,
        runs: list[tuple[str, str]],
        size: float = 9.75,
        lead: float = 11.5,
        indent: float = 0.0,
        bullet: bool = False,
        before: float = 0.0,
        after: float = 1.8,
    ) -> None:
        self.y -= before
        x = MARGIN_X + indent
        max_w = PAGE_W - MARGIN_X - x
        lines = wrap_runs(runs, size, max_w)
        for i, segs in enumerate(lines):
            self.ensure(lead)
            self.y -= lead
            if bullet and i == 0:
                self.draw_line([("\u2022", "R")], x - 9, size)
            self.draw_line(segs, x, size)
        self.y -= after

    def rule(self) -> None:
        self.y -= 2.5
        self.cur.append(
            f"0.6 w {MARGIN_X:.2f} {self.y:.2f} m {PAGE_W - MARGIN_X:.2f} {self.y:.2f} l S"
        )
        self.y -= 2

    def render_item(self, kind: str, text: str) -> None:
        if kind == "h1":
            self.paragraph(parse_runs(text, "B"), size=15.5, lead=18, after=1)
        elif kind == "h2":
            self.ensure(40)
            self.paragraph(parse_runs(text.upper(), "B"), size=10.5, lead=13, before=5.5, after=0)
            self.rule()
        elif kind == "h3":
            self.paragraph(parse_runs(text, "B"), size=10, lead=11.5, before=3, after=0.5)
        elif kind == "li":
            self.paragraph(parse_runs(text), size=9.75, lead=11.3, indent=12, bullet=True, after=0.8)
        elif kind == "loc":
            self.paragraph(parse_runs(text, "I"), size=9.5, lead=11.3, after=0.8)
        elif kind == "note":
            self.paragraph(parse_runs(text, "I"), size=8.5, lead=10.0, after=1.5)
        else:
            self.paragraph(parse_runs(text))

    def render_markdown(self, markdown_text: str) -> list[list[str]]:
        blocks = group_blocks(parse_items(markdown_text))
        for idx, (btype, grp) in enumerate(blocks):
            if btype == "exp":
                block_h = sum(measure_item(k, t) for k, t in grp)
                if block_h <= USABLE_H:
                    self.ensure(block_h)
            elif btype == "single" and grp[0][0] == "h2":
                # Keep section headings with the first following item or block.
                needed_h = measure_item(*grp[0])
                if idx + 1 < len(blocks):
                    nxt_type, nxt_grp = blocks[idx + 1]
                    if nxt_type == "exp":
                        nh = sum(measure_item(k, t) for k, t in nxt_grp)
                        needed_h += nh if nh <= USABLE_H else measure_item(*nxt_grp[0])
                    else:
                        needed_h += measure_item(*nxt_grp[0])
                if needed_h <= USABLE_H:
                    self.ensure(needed_h)
            for k, t in grp:
                self.render_item(k, t)
        self.new_page()
        if not self.pages:
            self.pages.append([])
        return self.pages


def build_pdf_bytes(
    markdown_text: str,
    title: str = "Resume",
    author: str = "",
    lang: str = "en",
) -> tuple[bytes, int]:
    """Render Markdown to raw PDF bytes and return (pdf_bytes, page_count)."""
    renderer = _PDFRenderer()
    pages = renderer.render_markdown(markdown_text)

    objs: list[str | bytes] = []

    def add(obj: str | bytes) -> int:
        objs.append(obj)
        return len(objs)

    f1 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    f2 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    f3 = add("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique /Encoding /WinAnsiEncoding >>")

    pages_id = len(objs) + 1 + 2 * len(pages)
    kids: list[int] = []
    for content in pages:
        stream = "\n".join(content).encode("latin-1")
        cid = add(
            f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream"
        )
        pid = add(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
            f"/Resources << /Font << /F1 {f1} 0 R /F2 {f2} 0 R /F3 {f3} 0 R >> >> "
            f"/Contents {cid} 0 R >>"
        )
        kids.append(pid)

    kids_ref = " ".join(f"{k} 0 R" for k in kids)
    actual_pages_id = add(f"<< /Type /Pages /Kids [{kids_ref}] /Count {len(kids)} >>")
    assert actual_pages_id == pages_id

    info_fields = [f"/Title {pdf_str(title)}"]
    if author:
        info_fields.append(f"/Author {pdf_str(author)}")
    info = add(f"<< {' '.join(info_fields)} >>")
    cat = add(f"<< /Type /Catalog /Pages {pages_id} 0 R /Lang {pdf_str(lang)} >>")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offs: list[int] = []
    for i, obj in enumerate(objs, 1):
        offs.append(len(out))
        body = obj if isinstance(obj, bytes) else obj.encode("latin-1")
        out += f"{i} 0 obj\n".encode("ascii") + body + b"\nendobj\n"

    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii")
    for off in offs:
        out += f"{off:010d} 00000 n \n".encode("ascii")
    out += (
        f"trailer\n<< /Size {len(objs) + 1} /Root {cat} 0 R /Info {info} 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode("ascii")
    return bytes(out), len(pages)


def convert_file(
    src: str | Path,
    dst: str | Path,
    title: str | None = None,
    author: str = "",
    lang: str = "en",
    max_pages: int | None = None,
) -> int:
    """Convert a Markdown file to PDF and return the generated page count."""
    src_path = Path(src)
    dst_path = Path(dst)
    md_text = src_path.read_text(encoding="utf-8")
    resolved_title = title if title is not None else src_path.stem.replace("_", " ").replace("-", " ")
    pdf_bytes, page_count = build_pdf_bytes(
        md_text,
        title=resolved_title,
        author=author,
        lang=lang,
    )
    if max_pages is not None and page_count > max_pages:
        raise ValueError(f"PDF exceeded max_pages limit ({page_count} > {max_pages})")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_bytes(pdf_bytes)
    return page_count


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a single-column Markdown resume into an ATS-friendly PDF."
    )
    parser.add_argument("input", help="Path to the input Markdown file.")
    parser.add_argument("output", help="Path to the output PDF file.")
    parser.add_argument("--title", default=None, help="PDF Title metadata (defaults to input filename).")
    parser.add_argument("--author", default="", help="PDF Author metadata (optional).")
    parser.add_argument("--lang", default="en", help="PDF document language tag (e.g., en, pt-BR).")
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Fail with a non-zero exit code if the output exceeds this number of pages.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        pages = convert_file(
            args.input,
            args.output,
            title=args.title,
            author=args.author,
            lang=args.lang,
            max_pages=args.max_pages,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"ok {args.output} | pages: {pages} | fonts: {ACTIVE_FONT_SOURCE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
