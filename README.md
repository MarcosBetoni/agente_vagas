# AI Career Agent Template

An open-source, privacy-first template for turning an LLM assistant into a structured **job-application and interview-preparation agent** — paired with a zero-dependency Markdown-to-PDF compiler (`tools/md2pdf.py`) built for clean, ATS-friendly resumes.

> **Demo Persona Disclaimer:** Every example inside `templates/` and `examples/` uses a **fictional early-career Linus Torvalds persona** (University of Helsinki, demo snapshot: `02/1992` — strictly junior/academic scope). All contact details (`linus.demo@example.invalid`, `+00 (00) 00000-0000`, `linkedin.com/in/example-linus`, `github.com/example-linus`), employers, dates, and metrics are synthetic placeholders.
>
> Want to inspect a compiled 1-page ATS output? See [examples/Linus-Torvalds-Resume-Confidential-SE.pdf](examples/Linus-Torvalds-Resume-Confidential-SE.pdf) (source: [examples/Linus-Torvalds-Resume-Confidential-SE.md](examples/Linus-Torvalds-Resume-Confidential-SE.md)). To render a PNG preview locally with Poppler: `pdftoppm -png -r 150 -singlefile examples/Linus-Torvalds-Resume-Confidential-SE.pdf docs/demo-resume-preview`.

---

## The Problem This Solves

Most people use AI for job hunting with ad-hoc prompts:
- The model hallucinates tools, inflates years of experience, or mixes academic projects into paid work history.
- Resumes break ATS parsers with two-column layouts, tables, or misplaced sections (e.g., certifications buried inside education).
- Markdown-to-PDF exports silently leak artifacts like `\$`, split job entries mid-bullet across pages, or hardcode stale PDF metadata.
- Personal data and employer/client details accidentally get pasted into public repos.

This template fixes those failure modes with:
1. A strict operating manual ([`AGENT_SPEC.md`](AGENT_SPEC.md)) with source priority, truthfulness rules, a dual **Engineering × Product** positioning switch, and mandatory PDF review.
2. Fictional example templates (`templates/`) showing exact formatting and evidence boundaries.
3. A portable, stdlib-only PDF builder ([`tools/md2pdf.py`](tools/md2pdf.py)) tested with `pytest` in GitHub Actions.
4. Safe `.gitignore` defaults so your real profile, LinkedIn PDF export, and private application files (`*.local.md`) never get committed.

---

## Architecture & Agent Flow

```mermaid
flowchart TD
    A["Job Posting (pasted text)"] --> B["Validate Completeness"]
    B -->|Missing info?| C["Stop & Ask Candidate"]
    B -->|Complete| D["Detect Track: Engineering vs Product"]
    D --> E["Load Private Sources (*.local.md)"]
    E --> F["Map Requirements vs Evidence & Gaps"]
    F --> G["Generate Tailored Markdown CV"]
    G --> H["Compile via tools/md2pdf.py"]
    H --> I["Verify Output: No \\$, Whole ### Blocks, Page Limit"]
    I --> J["Optional Interview Pack: Cheat Sheet, Study Guide, Voice Qs"]
```

### Repository Structure

```text
.
├── .github/workflows/ci.yml          # Runs pytest on push and pull requests
├── .gitignore                        # Keeps real CVs, LinkedIn exports, and applications private
├── AGENT_SPEC.md                     # Generic agent manual (truth rules, tracks, deliverables)
├── README.md                         # Project overview and customization guide
├── examples/
│   ├── Linus-Torvalds-Resume-Confidential-SE.md   # Tailored demo resume for a real job posting
│   └── Linus-Torvalds-Resume-Confidential-SE.pdf  # Compiled 1-page ATS PDF output
├── templates/
│   ├── academic-summary.example.md   # Secondary source template for academic/personal projects
│   ├── cv-base-pt.example.md         # Portuguese ATS base resume (fictional demo persona)
│   ├── projects-guide.example.md     # Technical deep-dives, trade-offs, STAR stories
│   └── resume-base-en.example.md     # English ATS base resume (fictional demo persona)
├── tests/
│   └── test_md2pdf.py                # Automated tests for PDF generation guarantees
└── tools/
    └── md2pdf.py                     # Stdlib-only Markdown -> ATS PDF compiler
```

---

## How to Adapt It to Your Own Profile

1. **Clone or use this template** and keep your personal files ignored by Git (already configured in `.gitignore`).
2. **Create your private `*.local.md` copies:**
   - Copy `templates/resume-base-en.example.md` → `resume-base-en.local.md`
   - Copy `templates/cv-base-pt.example.md` → `cv-base-pt.local.md`
   - Copy `templates/projects-guide.example.md` → `projects-guide.local.md`
   - Copy `templates/academic-summary.example.md` → `academic-summary.local.md`
   - Add an `experience-summary.local.md` file with your verified work history and metrics (this is Priority 1 in `AGENT_SPEC.md`).
   - Optionally drop your exported LinkedIn PDF locally (ignored by `.gitignore`).
3. **Update `AGENT_SPEC.md` locally** (or keep your personal notes in `experience-summary.local.md`) with your target tracks, languages, and real known gaps.
4. **Inspect a tailored example or generate a PDF from any Markdown resume:**
   See [examples/Linus-Torvalds-Resume-Confidential-SE.md](examples/Linus-Torvalds-Resume-Confidential-SE.md) for a complete tailored output using the fictional demo persona, or compile your own:
   ```bash
   python tools/md2pdf.py templates/resume-base-en.example.md out.pdf \
     --title "Linus Torvalds - Resume" \
     --author "Linus Torvalds" \
     --lang en \
     --max-pages 2
   ```
5. **Run the automated checks:**
   ```bash
   pytest -v
   ```

---

## What Broke and How I Fixed It

Real bugs caught while building and reviewing generated resumes — and the safeguards now baked into the template:

### 1. Escaped dollar signs (`\$`) leaking into rendered PDFs
- **What broke:** Markdown sources often escape currency symbols (`\$0.00`) so editors do not misinterpret two `$` signs as inline LaTeX math. The early PDF renderer printed literal backslashes (`\$0.00`) into the final PDF.
- **How it was fixed:** `parse_runs()` in [`tools/md2pdf.py`](tools/md2pdf.py) explicitly unescapes `\$` → `$` (and strips raw backticks) before layout and text emission. `tests/test_md2pdf.py` verifies that escaped currency values appear as `$` with zero leaking backslashes in the generated PDF stream.

### 2. Experience blocks splitting awkwardly across page breaks
- **What broke:** When a `### Role | MM/YYYY – MM/YYYY` entry landed near the bottom of page 1, the heading stayed on page 1 while its bullet points spilled onto page 2 — breaking visual scanability.
- **How it was fixed:** `group_blocks()` in [`tools/md2pdf.py`](tools/md2pdf.py) treats every `###` heading and its following lines as an atomic block (`break-inside: avoid`). Before drawing the block, the renderer measures its total height and moves the whole entry to the next page if it does not fit. Section headers (`##`) also look ahead so they are never orphaned at the bottom of a page. Covered by `pytest`.

### 3. `CERTIFICATIONS` mixed inside `EDUCATION`
- **What broke:** Early agent runs appended workshops, certificates, and skill badges directly inside the `Education` section, confusing ATS parsers and diluting the degree line.
- **How it was fixed:** [`AGENT_SPEC.md`](AGENT_SPEC.md) enforces a dedicated `## Certifications` (`## CERTIFICAÇÕES`) section positioned strictly between `Education` and `Languages`, reflected in both example base resumes inside `templates/`.

### 4. Windows-only font metrics & hardcoded PDF metadata
- **What broke:** The original script hardcoded `C:\Windows\Fonts\arial.ttf` at import time (crashing on Linux/CI) and embedded a fixed author/title inside the PDF `/Info` dictionary.
- **How it was fixed:** `tools/md2pdf.py` now resolves TTF metrics across Windows, Linux, and macOS with a built-in Helvetica fallback table for headless CI, and accepts `--title`, `--author`, `--lang`, and `--max-pages` via CLI.

---

## License

This template is intended to be shared openly. Add the license of your choice (e.g., MIT) before publishing to GitHub.
