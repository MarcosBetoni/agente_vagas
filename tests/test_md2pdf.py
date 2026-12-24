"""Unit tests for tools/md2pdf.py covering ATS PDF generation guarantees."""

from __future__ import annotations

from pathlib import Path
import re
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

import md2pdf  # noqa: E402


def _extract_page_streams(pdf_bytes: bytes) -> list[str]:
    """Extract raw content stream text for each PDF page object."""
    streams = re.findall(rb"stream\n(.*?)\nendstream", pdf_bytes, flags=re.DOTALL)
    return [s.decode("latin-1") for s in streams]


def _decode_pdf_text(stream: str) -> str:
    """Extract concatenated literal text strings emitted by Tj operators."""
    parts: list[str] = []
    for match in re.finditer(r"\(([^\\()]*(?:\\.[^\\()]*)*)\)\s*Tj", stream):
        raw = match.group(1)
        unescaped = (
            raw.replace(r"\(", "(")
            .replace(r"\)", ")")
            .replace(r"\\", "\\")
        )
        parts.append(unescaped)
    return "".join(parts)


def test_escaped_dollar_signs_render_as_literal_dollar() -> None:
    md = (
        "# Linus Torvalds\n"
        "Delivered automation at \\$0.00 infrastructure cost and saved \\$1,200/year.\n"
    )
    pdf_bytes, page_count = md2pdf.build_pdf_bytes(md, title="Currency Test", author="Demo")
    assert page_count == 1

    text = _decode_pdf_text(_extract_page_streams(pdf_bytes)[0])
    assert "$0.00" in text
    assert "$1,200/year" in text
    assert r"\$" not in text


def test_h3_experience_block_stays_together_on_same_page() -> None:
    # Fill most of page 1 so the final ### block cannot fit completely on page 1
    # and must move wholesale onto page 2 (break-inside: avoid).
    filler_lines = [
        "# Linus Torvalds",
        "## Experience",
    ]
    for i in range(1, 64):
        filler_lines.append(f"- Filler experience bullet number {i} describing sample work.")

    target_header = "UNIQUE_ROLE_HEADER_SHOULD_STAY_WITH_BULLETS"
    target_bullets = [
        "TARGET_BULLET_ONE_ATOMIC_BLOCK",
        "TARGET_BULLET_TWO_ATOMIC_BLOCK",
        "TARGET_BULLET_THREE_ATOMIC_BLOCK",
        "TARGET_BULLET_FOUR_ATOMIC_BLOCK",
        "TARGET_BULLET_FIVE_ATOMIC_BLOCK",
        "TARGET_BULLET_SIX_ATOMIC_BLOCK",
    ]
    filler_lines.append(f"### {target_header} | 01/1991 - 08/1991")
    filler_lines.append("*Helsinki, Finland*")
    for bullet in target_bullets:
        filler_lines.append(f"- {bullet}")

    pdf_bytes, page_count = md2pdf.build_pdf_bytes("\n".join(filler_lines))
    assert page_count == 2

    streams = _extract_page_streams(pdf_bytes)
    page1_text = _decode_pdf_text(streams[0])
    page2_text = _decode_pdf_text(streams[1])

    assert target_header not in page1_text
    assert target_header in page2_text
    for bullet in target_bullets:
        assert bullet not in page1_text
        assert bullet in page2_text


def test_pdf_has_selectable_text_and_respects_cli_metadata(tmp_path: Path) -> None:
    sample_cv = REPO_ROOT / "templates" / "resume-base-en.example.md"
    out_pdf = tmp_path / "linus_demo.pdf"

    pages = md2pdf.convert_file(
        sample_cv,
        out_pdf,
        title="Linus Torvalds - Demo Resume",
        author="Linus Torvalds",
        lang="en",
        max_pages=2,
    )

    assert 1 <= pages <= 2
    raw = out_pdf.read_bytes()
    assert raw.startswith(b"%PDF-1.4")
    assert b"/Title (Linus Torvalds - Demo Resume)" in raw
    assert b"/Author (Linus Torvalds)" in raw
    assert b"/Lang (en)" in raw
    assert b"/BaseFont /Helvetica" in raw

    all_text = " ".join(_decode_pdf_text(s) for s in _extract_page_streams(raw))
    assert "Linus Torvalds" in all_text
    assert "linus.demo@example.invalid" in all_text
    assert "CERTIFICATIONS" in all_text
    assert "$0.00" in all_text
    assert r"\$" not in all_text


def test_max_pages_limit_is_enforced(tmp_path: Path) -> None:
    md_path = tmp_path / "long_resume.md"
    out_pdf = tmp_path / "long_resume.pdf"
    lines = ["# Long Resume"] + [f"- Line item {i} for overflow testing." for i in range(1, 140)]
    md_path.write_text("\n".join(lines), encoding="utf-8")

    with pytest.raises(ValueError, match="exceeded max_pages"):
        md2pdf.convert_file(md_path, out_pdf, max_pages=2)
    assert not out_pdf.exists()


def test_fallback_font_widths_work_without_ttf() -> None:
    reg = md2pdf.make_fallback_widths(bold=False)
    bold = md2pdf.make_fallback_widths(bold=True)
    assert reg("A") > reg("i")
    assert bold("A") >= reg("A")
    assert md2pdf.pdf_str("Cost $0 (demo)") == r"(Cost $0 \(demo\))"


def test_demo_example_fits_on_one_clean_page(tmp_path: Path) -> None:
    demo_md = REPO_ROOT / "examples" / "Linus-Torvalds-Resume-Confidential-SE.md"
    out_pdf = tmp_path / "demo_one_page.pdf"

    pages = md2pdf.convert_file(
        demo_md,
        out_pdf,
        title="Linus Torvalds - Resume - Software Engineer",
        author="Linus Torvalds",
        lang="en",
        max_pages=1,
    )
    assert pages == 1

    raw = out_pdf.read_bytes()
    text = " ".join(_decode_pdf_text(s) for s in _extract_page_streams(raw))
    assert "demo snapshot: 02/1992" in text
    assert "Advanced (C1)" in text
    assert "KEPT SEPARATE" not in text.upper()
    assert "$0.00" in text
    assert r"\$" not in text
