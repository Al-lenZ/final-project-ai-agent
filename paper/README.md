# ACL-format course report

This folder contains an English research-paper synthesis of the completed web-agent
evaluation release `da68ee292308b88f00dbcf82d79227ea876f11cf`. It preserves the separation
between the architecture comparison, batching/ledger controls, retention/execution
study, shared-task model comparisons, and official-benchmark evaluation.
The original numerical reports and the independent `training/` directory are unchanged.
The paper also incorporates a later, separately saved AI evidence adjudication of
the same 100 failure cases; this does not revise the evaluated release or its scores.

## Files

- `main.tex`: root document; compile this file.
- `sections/`: editable sections, including limitations, ethics, team contributions, and appendix.
- `references.bib`: primary-source references; bibliographic metadata checked against the source papers/repository.
- `reference_sources.json`: official metadata URLs and the selection record for added literature.
- `reference_audit.md`, `reference_audit.json`: per-paper author/year/version and
  claim-support checks, primary-source evidence locations, source hashes, scope,
  and the decision to retain or remove each reference.
- `acl.sty`, `acl_natbib.bst`: **unmodified official ACL files**, pinned in `vendor_manifest.json`.
- `tools/prepare.py`: numeric cross-checks, source hashes, and vector figures; no model calls.
- `evidence_manifest.json`: source hashes and the evaluated release.
- `tools/check_pdf.py`, `qa_report.json`: reproducible PDF, font, style, source-hash,
  page-count and local-secret checks; visual inspection is recorded separately.
- `report.pdf`: compiled report.
- `build/`, `qa/`: ignored compilation and visual-review intermediates.

The official `preprint` option supplies non-anonymous authors and page numbers for a
course report; the ACL layout, font size, margins and style file are not modified.
Authors use the team-confirmed spelling **Allen Zhou**. Individual contributions
reflect the user's statement.

## Build

Requirements: an existing TeX distribution with `latexmk`, `pdflatex` and BibTeX, plus `uv`.
Run from the repository root:

```bash
bash paper/build.sh
```

The first preparation run needs the cached plotting/PDF dependencies. If absent, install
them into uv's **repo-contained** cache once:

```bash
./scripts/repo-run uv run --with matplotlib==3.11.2 --with pypdf==7.1.0 --with pillow==13.0.0 \
  python -c 'import matplotlib, pypdf, PIL'
```

No Sail calls, AWS resources, model training, or website execution are needed to build.
TeX caches and generated files stay in this folder; Python caches use the existing
repo wrapper. An Overleaf project can use the root TeX file, sections, bibliography,
official style files, `generated/numbers.tex`, and `figures/*.pdf` without Python.

## Course requirements used

Verified from the [official project page](https://www.cmu-agents.com/#/project):

- ACL-format LaTeX PDF; aim for 6–9 pages of main text, **maximum 9**.
- References and optional appendix excluded from the main-text limit.
- Abstract, introduction, related work, data, method, results, discussion,
  conclusion/future work, limitations, ethical considerations, and team contributions.
- Repository links must be accessible to course staff; submission is through Canvas.

The report includes all these content sections. It is not a poster or a Canvas submission.
The current PDF has **9 main-text pages + 2 reference pages + 3 appendix pages**.
It uses A4 paper and embedded fonts; the build log has no overfull boxes, unresolved
references or missing glyphs. All 14 pages were rendered and visually inspected.
Before submitting, the team should review the paper, verify repository access, and
confirm that the contribution statement still matches the final work.

## Literature and diagram revision

The report cites **20 research papers**, including **18 dated 2025–2026**; the two
2024 papers document the underlying WebArena environment and Magentic-One architecture.
One additional Sail service-documentation reference is not counted as a paper.
All 21 bibliography entries are cited in the text. The [source audit](reference_audit.md)
checks all 16 newly added papers and the earlier five research citations against
original PDFs and official author/publisher records. WebThinker was removed as
redundant peripheral background. Formal publications now use their formal
publication years; preprints retain the original arXiv year and a pinned version.
BrowserGym follows the authors' recommended TMLR author list. Claim wording
distinguishes interface-specific architectures and LLM-judged correctness.

Related Work now connects environment coverage, observation representations,
context retention/compression, within-episode concurrency, coordination, failure
verification, and training to this study's narrower inference-time comparisons.
The abstract, limitations, and ethics are condensed while preserving material
scope and validity caveats.
Figure 1 now draws a direct arrow from **submitted answer + final website state**
to **Outcome checker**, with termination distinguished from the observation loop.

## Reader-facing terminology

The PDF names studies by their purpose rather than internal release numbers.
Source directories and condition identifiers remain unchanged for reproduction.

| Earlier shorthand / code | Name used in the report |
|---|---|
| Original grid | Architecture comparison |
| Legacy ledger/ablations | Initial ledger ablations |
| Oracle split | Oracle task decomposition |
| v3 DeepSeek controls (`reports/supplement_v3/`) | Batching and ledger controls |
| v3 GLM validation | GLM Flash model comparison |
| v3 independent timing | Batching and tab timing |
| v4 mechanism (`reports/followup_v4/`) | Retention/execution study |
| v4 Qwen validation | Qwen model comparison |
| Official-task anchor | Official shopping tasks / official-benchmark evaluation |
| `sequential` / Seq | Single-tab |
| `multitab` / Multi | Multi-tab |
| `multitab_parallel` / Parallel | Prompted multi-tab |
| `orchestrated` / Orchestrator | Planner-workers |

“Prompted multi-tab” makes the scheduling-prompt intervention explicit; ordinary
multi-tab already permits concurrent cross-tab actions. “Latest per tab” and
“This round only” identify the observation-history settings. Runtime tables name
the compared conditions and the ratio direction, and define counts and units.
GLM Flash means the task-executing **GLM-5.3-Flash**; **GLM-5.3** is the separate
failure-review model. The values and experimental grouping are unchanged.

## Evidence boundaries

- Human failure annotation remains unfinished; all AI reviews are identified as AI.
- The later adjudication sees prior labels and is not independent blind annotation.
  Its 71 supported behavior/outcome descriptions, 19 specification-affected cases,
  and 10 unresolved value-origin cases measure evidence coverage, not causal accuracy.
  Thirteen cases have all displayed per-item checks passing but no final submission;
  this overlapping diagnostic does not alter the original success definition.
- Qwen's weak sequential baseline and the different API tiers are explicit limitations.
- Task-spec ambiguities and pre-outcome versus post-hoc sensitivity analyses remain visible.
- Browser distribution changed on recovery despite an identical Chrome version; timing is qualified.
- The later Gemma SFT extension has a locked 24-task cross-provider comparison in
  the appendix. It remains separate from the original inference grids; endpoint
  differences, a small sample and incomplete long-trajectory coverage limit learning claims.
- Original main-grid wall times are not used as controlled latency evidence.
- No API keys, cloud credentials, raw provider reasoning, or environment caches are part
  of the paper source package.

The Results and Discussion sections explain these completion and coordination
diagnostics. The failure-review appendix retains earlier label distributions and
documents the adjudication protocol, evidence coverage, and limits. The separate
[Chinese case reader](../reports/failure_ai_adjudication/index.html) provides
per-case judgments, source excerpts and line numbers. Build-time checks verify
the new counts and source hashes alongside the unchanged experimental results.
