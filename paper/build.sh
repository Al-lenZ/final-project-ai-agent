#!/bin/bash
set -euo pipefail
PAPER_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$PAPER_ROOT")"
cd "$REPO_ROOT"
export TEXMFVAR="$PAPER_ROOT/build/texmf-var"
export TEXMFCONFIG="$PAPER_ROOT/build/texmf-config"
export TEXMFCACHE="$PAPER_ROOT/build/texmf-cache"
mkdir -p "$PAPER_ROOT/build"
./scripts/repo-run uv run --offline --with matplotlib==3.11.2 --with pypdf==7.1.0 --with pillow==13.0.0 python paper/tools/prepare.py
cd "$PAPER_ROOT"
latexmk -pdf -jobname=report -interaction=nonstopmode -halt-on-error -file-line-error -outdir=build main.tex
cp build/report.pdf report.pdf
cd "$REPO_ROOT"
./scripts/repo-run uv run --offline --with pypdf==7.1.0 python paper/tools/check_pdf.py
echo "Built paper/report.pdf"
