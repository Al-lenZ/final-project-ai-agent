"""Check the compiled course report; never print local credential values."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from pypdf import PdfReader

PAPER = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--visual-reviewed', action='store_true',
                        help='Record that the operator inspected every rendered page of this PDF.')
    args = parser.parse_args()
    pdf = PAPER / 'report.pdf'
    pages = PdfReader(pdf).pages
    texts = [page.extract_text() for page in pages]
    references = next(i for i, text in enumerate(texts) if re.search(r'^References$', text, re.M))
    appendix = next(i for i, text in enumerate(texts) if re.search(r'^A\s+Task Families', text, re.M))
    reference_pages = appendix - references
    assert 6 <= references <= 9, f'Main text is {references} pages'
    assert all(abs(float(p.mediabox.width) - 595.276) < 1 and
               abs(float(p.mediabox.height) - 841.890) < 1 for p in pages), 'Expected A4'
    text = '\n'.join(texts)
    normalized = re.sub(r'\s+', ' ', text)
    assert not re.search(r'\bv[34]\b(?!\.\d)', text, re.I), 'Unexplained internal study version label'
    required = ['Abstract', 'Introduction', 'Related Work', 'Data and Environments',
                'Method', 'Results', 'Discussion', 'Conclusion and Future Work',
                'Limitations', 'Ethical Considerations', 'Team Member Contributions']
    assert all(section in normalized for section in required), 'Missing required section'
    assert not re.search(r'\?\?|\b(?:TODO|TBD|PLACEHOLDER)\b', text), 'Unresolved placeholder'
    log = (PAPER / 'build/report.log').read_text()
    assert not re.search(r'Overfull|undefined|Missing character|LaTeX Error', log, re.I), 'TeX warning/error'
    tex = '\n'.join(p.read_text() for p in [PAPER / 'main.tex', *sorted((PAPER / 'sections').glob('*.tex'))])
    cited = {key.strip() for match in re.finditer(r'\\cite\w*\{([^}]+)\}', tex)
             for key in match[1].split(',')}
    entries = dict(re.findall(r'@\w+\{([^,]+),(.*?)^\}',
                              (PAPER / 'references.bib').read_text(), re.M | re.S))
    assert cited == set(entries), 'Missing or uncited bibliography entries'
    papers = {key: value for key, value in entries.items() if key != 'sail2026models'}
    audit = json.loads((PAPER / 'reference_audit.json').read_text())
    reviewed = {row['bibkey']: row for row in audit['retained']}
    assert set(papers) == set(reviewed), 'Research bibliography differs from the source audit'
    assert hashlib.sha256((PAPER / 'references.bib').read_bytes()).hexdigest() == audit['bibliography_sha256']
    assert hashlib.sha256((PAPER / 'sections/02_related_work.tex').read_bytes()).hexdigest() == audit['related_work_sha256']
    for key, body in papers.items():
        assert int(re.search(r'year\s*=\s*\{(\d{4})\}', body)[1]) == reviewed[key]['cited_year']
    recent = sum(int(re.search(r'year\s*=\s*\{(\d{4})\}', value)[1]) >= 2025
                 for value in papers.values())
    vendor = json.loads((PAPER / 'vendor_manifest.json').read_text())
    for filename, metadata in vendor['files'].items():
        assert hashlib.sha256((PAPER / filename).read_bytes()).hexdigest() == metadata['sha256']
    evidence = json.loads((PAPER / 'evidence_manifest.json').read_text())
    for filename, digest in evidence['source_sha256'].items():
        assert hashlib.sha256((PAPER.parent / filename).read_bytes()).hexdigest() == digest, filename

    fonts = set()
    def visit(resources):
        resources = resources.get_object()
        for font in resources.get('/Font', {}).get_object().values() if '/Font' in resources else []:
            font = font.get_object()
            for leaf in font.get('/DescendantFonts', [font]):
                leaf = leaf.get_object()
                descriptor = leaf.get('/FontDescriptor')
                assert descriptor and any(k in descriptor.get_object() for k in
                                          ['/FontFile', '/FontFile2', '/FontFile3']), 'Unembedded font'
                fonts.add(str(leaf.get('/BaseFont')))
        if '/XObject' in resources:
            for obj in resources['/XObject'].get_object().values():
                obj = obj.get_object()
                if '/Resources' in obj:
                    visit(obj['/Resources'])
    for page in pages:
        visit(page['/Resources'])

    source_files = [p for p in PAPER.rglob('*') if p.is_file() and
                    p.suffix in {'.tex', '.bib', '.sty', '.bst', '.md', '.py', '.sh', '.json'} and
                    not any(part in {'build', 'qa', '__pycache__'} for part in p.relative_to(PAPER).parts)]
    searchable = text + '\n'.join(p.read_text() for p in source_files)
    assert not re.search(r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----', searchable)
    assert not re.search(r'\bsk[_-][A-Za-z0-9]{16,}\b', searchable), 'Key-shaped value found'
    checked_secrets = 0
    env = PAPER.parent / '.env'
    if env.exists():
        for line in env.read_text().splitlines():
            match = re.match(r'(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)', line)
            if match and re.search(r'key|password|secret|token', match[1], re.I):
                value = match[2].strip().strip('"\'')
                if len(value) >= 8:
                    assert value not in searchable, 'A local secret appears in paper content'
                    checked_secrets += 1
    report = {
        'pdf': 'report.pdf', 'pdf_sha256': hashlib.sha256(pdf.read_bytes()).hexdigest(),
        'main_pages': references, 'references_pages': reference_pages,
        'appendix_pages': len(pages) - appendix, 'total_pages': len(pages),
        'a4': True, 'required_sections_present': True, 'unresolved_placeholders': False,
        'standalone_internal_study_version_labels': False,
        'tex_errors_overfull_undefined_or_missing_glyphs': False,
        'official_style_hashes_match': True, 'evidence_hashes_match': True,
        'cited_research_papers': len(papers), 'research_papers_dated_2025_or_later': recent,
        'additional_service_documents': len(entries) - len(papers), 'uncited_bibliography_entries': 0,
        'source_audit_matches_bibliography_and_related_work': True,
        'fonts_embedded': sorted(fonts), 'local_secret_values_checked': checked_secrets,
        'secret_matches': 0,
        'manual_visual_review': 'All rendered pages inspected' if args.visual_reviewed else 'Not recorded for this build',
        'note': 'Layout, provenance and content checks do not validate model performance or AI failure labels.'
    }
    (PAPER / 'qa_report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'PDF checks passed: {references} main + {reference_pages} references + {len(pages)-appendix} appendix pages; embedded fonts; no secret matches.')


if __name__ == '__main__':
    main()
