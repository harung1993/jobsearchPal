"""Resume check: the free check of the person's own file (2026-12-01)."""
from autoapply import resumecheck
from resume_fixtures import BODY, CONTACT, make_blank_pdf, make_docx


def _faults(findings):
    return {x["id"]: x for x in findings if x["group"] != "right"}


def test_contact_only_in_header_is_fix_first(tmp_path):
    p = make_docx(tmp_path, body=["JO RIVERA", "EXPERIENCE", "Analyst | Acme\t2020 - 2024"], header=CONTACT)
    f = _faults(resumecheck.structure(p))
    assert f["contact_in_header"]["group"] == "fix_first"


def test_contact_in_header_and_body_passes(tmp_path):
    p = make_docx(tmp_path, header=CONTACT)
    assert "contact_in_header" not in _faults(resumecheck.structure(p))


def test_contact_only_in_text_box_is_fix_first(tmp_path):
    p = make_docx(tmp_path, body=["JO RIVERA", "EXPERIENCE"], textbox="jo@example.com 617-555-0100")
    assert "contact_in_header" in _faults(resumecheck.structure(p))


def test_table_columns_image(tmp_path):
    f = _faults(resumecheck.structure(make_docx(tmp_path, table=True, columns=2, image=True)))
    assert f["tables"]["group"] == "fix_first" and f["columns"]["group"] == "fix_first"
    assert f["images"]["group"] == "fix_first"  # at the top of page 1: reads as a photo


def test_clean_docx_has_right_rows(tmp_path):
    out = resumecheck.structure(make_docx(tmp_path))
    assert not _faults(out)
    assert {"tables", "columns", "images", "contact_in_header"} <= {x["id"] for x in out if x["group"] == "right"}


def test_spaced_letters_and_headings():
    f = _faults(resumecheck.text_checks("S K I L L S\nHIGHLIGHTS\nAnalyst | Acme 2020 - 2024\n" + CONTACT))
    assert f["spaced_letters"]["group"] == "fix_first"
    assert f["headings"]["group"] == "worth_a_look" and "HIGHLIGHTS" in f["headings"]["body"]


def test_no_dates_and_missing_contact():
    f = _faults(resumecheck.text_checks("EXPERIENCE\nAnalyst at Acme\n- Ran reports"))
    assert f["dates"]["group"] == "worth_a_look"
    assert f["contact_missing"]["group"] == "fix_first"


def test_no_fault_for_gaps_length_or_missing_numbers():
    text = "\n".join([CONTACT, "EXPERIENCE", "Analyst | Acme\t2015 - 2016", "Analyst | Bolt\t2020 - 2024", "- Ran reports"])
    assert not _faults(resumecheck.text_checks(text))


def test_image_pdf_is_one_finding(tmp_path):
    out = resumecheck.check_file(make_blank_pdf(tmp_path))
    assert list(_faults(out)) == ["no_text"]


def test_big_file_and_wrong_signature(tmp_path):
    p = make_docx(tmp_path)
    with open(p, "ab") as f:
        f.write(b"\0" * (2_600_000))
    assert "too_big" in _faults(resumecheck.file_checks(p))
    fake = tmp_path / "Fake Resume.docx"
    fake.write_bytes(b"%PDF-1.4 not really")
    assert "file_type" in _faults(resumecheck.file_checks(fake))


def test_check_file_docx_combines(tmp_path):
    out = resumecheck.check_file(make_docx(tmp_path, table=True))
    ids = _faults(out)
    assert "tables" in ids and all(x["group"] in resumecheck.GROUPS for x in out)
    assert all(set(x) >= {"id", "group", "title", "body", "where"} for x in out)


def test_reviewed_file_prefers_original_upload(tmp_path):
    from types import SimpleNamespace
    (tmp_path / "materials").mkdir()
    (tmp_path / "data").mkdir()
    s = SimpleNamespace(root=tmp_path, data_dir=tmp_path / "data")
    assert resumecheck.reviewed_file(s) is None
    base = make_docx(tmp_path / "materials")
    assert resumecheck.reviewed_file(s) == base
    pdf = make_blank_pdf(tmp_path / "materials", "Rivera Resume.pdf")
    import json
    from autoapply import resume_rebuild
    (tmp_path / "data" / resume_rebuild.MARKER).write_text(json.dumps({"original": pdf.name}))
    assert resumecheck.reviewed_file(s) == pdf
