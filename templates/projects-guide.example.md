# Technical Guide to Key Projects — Linus Torvalds (Demo Persona)

> **Demo Persona Disclaimer:** This guide uses a fictional early-career Linus Torvalds persona (University of Helsinki, early 1990s — junior/academic level). All organizations, project names, contacts (`linus.demo@example.invalid`, `github.com/example-linus`), and metrics are synthetic placeholders created solely to demonstrate this template.

Use this document to prepare deep technical answers (Junior Software / Systems Engineer) and product-oriented answers (APM / Junior PO) covering architecture, trade-offs, real bugs solved, and translating project jargon into industry vocabulary.

---

## 1. General Pitch (30 Seconds & 2 Minutes)

**30 seconds (Engineering focus):**
> "I'm a Computer Science student at the University of Helsinki focused on C systems programming, Unix tooling, and practical automation. Across lab work and a systems internship, I built CLI log parsers handling ~12,000 daily batch records, retry-safe polling scripts, and automated shell grading harnesses — keeping tooling lightweight, reliable, and at \$0.00 licensing cost."

**30 seconds (Product / Collaboration focus):**
> "I'm a Computer Science student who likes finding the simplest tool that removes real friction for users. As a teaching assistant and systems intern, I listened to recurring pain points from students and operators, turned them into small testable scripts and clear checklists, and cut manual review time in half without adding unnecessary complexity."

**2 minutes (5-step structure for technical interviews):**
1. **Context:** Working close to Unix/Minix systems, batch operations, and undergraduate C labs where small bottlenecks repeat every day.
2. **Pragmatism & Simplicity:** Prefer minimal, dependency-free C and POSIX shell utilities over heavy packages that are hard to debug on constrained hardware.
3. **Reliability:** Treat timeouts, malformed inputs, and partial writes as normal cases — add retries, throttling, and checksum verification up front.
4. **Testing & Documentation:** Pair tools with fixture-based I/O tests and concise `README` / handout updates so teammates can reproduce results.
5. **Continuous Learning:** Actively bridging academic OS theory with practical debugging using `gcc`, `make`, and `gdb`.

---

## 2. Deep-Dives on Key Projects

### 2.1 Batch Log Parser in C (Nordic Mail Systems – Fictional Internship)
- **Problem:** Operators manually scanned ~12,000 daily batch transfer lines to catch failed deliveries and malformed timestamps.
- **Architecture:** Single-pass streaming C utility reading from `stdin` or file path, emitting grouped summaries (`OK`, `RETRY`, `FAILED`) and exit codes suitable for shell pipelines.
- **Handling constraints:**
  - *Bounded memory:* Processes one line buffer at a time instead of loading the entire log into RAM.
  - *Malformed input:* Validates field counts and falls back to explicit warning counters rather than crashing.
  - *Cost & deployment:* Compiles with standard `gcc` and runs anywhere on Unix at \$0.00 extra licensing cost.
- **Validation & outcome:** Verified against captured weekly log fixtures; replaced manual checklist scans with structured daily reports.

### 2.2 Retry-Safe Serial Polling Script (Nordic Mail Systems – Fictional Internship)
- **Problem:** Nightly sync scripts failed silently when remote serial terminals were busy or slow to respond.
- **Solution:** Added bounded exponential-style backoff delays, explicit timeout exit codes, and a plain-text status log inspected by morning operators.
- **Outcome:** Eliminated silent overnight failures and gave operators clear diagnostics on which station failed and why.

### 2.3 Automated Lab Grading Harness (University of Helsinki – Teaching Assistant)
- **Problem:** Manually compiling and checking assignments for ~45 students each week was slow and inconsistent.
- **Solution:** Built a POSIX shell + `awk` harness that compiles each submission with `gcc -Wall -Wextra`, runs deterministic input/output fixtures, flags compiler warnings, and prints a concise diff summary.
- **Outcome:** Cut manual grading time roughly in half and surfaced recurring pointer/bounds mistakes earlier in the semester.

---

## 3. Decisions & Trade-offs

| Decision | Discarded Alternative | Why This Choice Won |
| :--- | :--- | :--- |
| **Streaming line parser in C** | Loading full log file into memory | Constant memory footprint and predictable speed on modest lab/server hardware. |
| **POSIX shell + `awk` for grading** | Custom heavyweight runtime | Already installed on every lab workstation; zero external dependencies and easy for co-TAs to inspect. |
| **Exit codes + flat-file logs** | Complex custom dashboard | Fits naturally into existing `cron` workflows and lets operators compose standard Unix tools. |
| **Explicit backoff & retry caps** | Infinite retry loops | Avoids saturating busy serial links while still recovering from transient hiccups. |

---

## 4. Quick STAR Stories

1. **Eliminating manual log triage:**
   - *Situation:* Operators spent morning cycles scanning ~12,000 daily batch transfer lines by hand.
   - *Action:* Wrote a streaming C parser with structured status counts and tested it on historical edge-case logs.
   - *Result:* Replaced repetitive manual scans with a repeatable CLI report and zero runtime dependencies.
2. **Stopping silent overnight timeouts:**
   - *Situation:* Nightly polling scripts hung or exited without clear error context when terminals were busy.
   - *Action:* Introduced bounded retries, rate throttling, and structured status logging.
   - *Result:* Removed silent failures and cut morning diagnostic guesswork.
3. **Speeding up weekly lab grading:**
   - *Situation:* Grading ~45 C submissions manually each week created inconsistent feedback delays.
   - *Action:* Automated compilation (`-Wall -Wextra`) and fixture comparisons with POSIX shell and `awk`.
   - *Result:* Halved manual grading time and helped instructors revise two lab handouts.

---

## 5. Vocabulary Translation: Project Term → Industry Term

| In the Project | How to Frame It in Interviews |
| :--- | :--- |
| Small script that reads lines and outputs counts | **Streaming CLI ETL / Log Aggregation Utility** |
| Sleeping between serial retries | **Rate Throttling & Bounded Backoff Strategy** |
| Sample input/output files for homework | **Fixture-based Regression / Golden-File Testing** |
| Nightly `cron` checksum manifest | **Automated Integrity Verification / Audit Check** |
| Building with `-Wall -Wextra` | **Static Warning Enforcement / Build Hygiene** |

---

## 6. Metrics to Cite

- **Batch log parser:** **~12,000** daily records parsed in streaming mode; **\$0.00** third-party licensing cost.
- **Teaching Assistantship:** **~45** undergraduate students supported per term; **~50%** reduction in manual grading effort via automated harnesses; **2** lab handouts updated.
- **Lab backups:** Nightly checksum verification across shared Unix lab directories.
