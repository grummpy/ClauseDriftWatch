from pathlib import Path

from clausedriftwatch.engine import compare, compare_versions, docx_text, split_clauses

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
V1 = (SAMPLES / "sample-synthetic/services-agreement-v1.txt").read_text()
V2 = (SAMPLES / "sample-synthetic/services-agreement-v2.txt").read_text()


def by_title(changes):
    return {c.title: c for c in changes}


def kinds(change):
    return {f.kind for f in change.flags}


def test_split_numbered_text():
    clauses = split_clauses(V1)
    titles = [c.title for c in clauses]
    assert titles[:3] == ["Preamble", "Services", "Fees"]
    assert len(clauses) == 9


def test_sample_planted_changes_are_flagged():
    ch = by_title(compare(V1, V2))
    assert "obligation_weakened" in kinds(ch["Services"])  # shall -> may
    assert "qualifier_removed" in kinds(ch["Services"])  # 'reasonable' dropped
    assert "number_changed" in kinds(ch["Fees"])  # 30 -> 15 days
    assert "number_changed" in kinds(ch["Termination"])  # 30 -> 60 days
    cap = [f for f in ch["Liability Cap"].flags if f.kind == "number_changed"][0]
    assert "dollar amount" in cap.reason and "$1,000,000" in cap.reason and "$500,000" in cap.reason
    assert ch["Insurance"].status == "removed" and ch["Insurance"].severity == "high"
    assert ch["Automatic Renewal"].status == "added"
    assert ch["Governing Law"].status == "moved"  # same text, new number
    assert ch["Confidentiality"].status == "cosmetic"  # only a comma removed
    assert ch["Confidentiality"].severity == "none"


def test_unchanged_document_has_no_flags():
    assert all(c.severity == "none" for c in compare(V1, V1))


def test_negation_flip():
    old = "1. Use. Customer may share reports with affiliates."
    new = "1. Use. Customer may not share reports with affiliates."
    ch = compare(old, new)[0]
    assert "negation_added" in kinds(ch)


def test_docx_reader_roundtrip(tmp_path):
    import io
    import zipfile

    xml = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           '<w:p><w:r><w:t>1. Fees. Customer shall pay within 30 days.</w:t></w:r></w:p></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    assert "within 30 days" in docx_text(buf.getvalue())


def test_real_commonpaper_csa_history():
    """Real public data: Common Paper Cloud Service Agreement v2 -> v3 (CC BY 4.0)."""
    real = SAMPLES / "real-commonpaper"
    v2 = (real / "CSA-v2-2025-05.md").read_text()
    v3 = (real / "CSA-v3-2026-09.md").read_text()
    assert len(split_clauses(v2)) > 90
    ch = compare(v2, v3)
    titled = {}
    for c in ch:
        titled.setdefault(c.title, c)
    # v3 dropped the separate 'Increased Claims' sentence from the liability cap
    cap = titled["Liability Cap"]
    assert any(f.kind == "sentence_removed" and "Increased" in f.old for f in cap.flags)
    # v3 added a confidentiality carve-out to the indirect damages waiver
    assert "exception_changed" in kinds(titled["Indirect Damages Waiver"])
    # indemnity was restructured: old 'Protection by Provider' clause removed, new obligations clause added
    assert titled["Protection by Provider"].status == "removed"
    assert titled["Indemnifying Party Obligations"].status == "added"
    # most clauses are untouched and must not be flagged
    quiet = sum(1 for c in ch if c.severity == "none")
    assert quiet > 80


def test_three_version_chain():
    real = SAMPLES / "real-commonpaper"
    files = ["CSA-v1.0-2022-02.md", "CSA-v2-2025-05.md", "CSA-v3-2026-09.md"]
    res = compare_versions([(f, (real / f).read_text()) for f in files])
    assert len(res["steps"]) == 2
    assert res["steps"][0]["summary"]["by_severity"]["high"] > res["steps"][1]["summary"]["by_severity"]["high"]
