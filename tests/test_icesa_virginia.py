"""Quarterly unemployment-insurance (UI) file for the Virginia Employment Commission (VEC) in
ICESA format (VEC form type "VEC: ICESA Quarterly SUI"): A, B, E, one S per employee, T, F."""
from decimal import Decimal
from pathlib import Path

import pytest

from taxfiling.check_icesa import check_icesa_file
from taxfiling.cli import main
from taxfiling.formats.icesa import build_icesa, tax_due, tax_rate_field
from taxfiling.layout import decode_record, load_layout
from taxfiling.states import profile_layout, report_profile

from .conftest import ROOT
from .test_ui_quarterly import ui_report

VEC_SAMPLE = ROOT / "tests" / "data" / "vec_sample_icesa_quarterly.txt"

# Where this program knowingly differs from VEC's sample (see va.json "rules" and the layout notes):
# the sample's E record has a 14-digit EIN running into 15-19, and its 5-digit ZIP in ICESA's
# ZIP+4 extension field (149-153).
SAMPLE_DIFFERENCES = {("E", "blank_15"), ("E", "employer_zip_ext"), ("E", "employer_zip"),
                      ("A", "payment_year"), ("A", "taxing_entity_code"),
                      ("B", "transmitter_ein"), ("B", "taxing_entity_code")}


def build(year: int, quarter: int, report=None):
    profile = report_profile("VA", "ui_quarterly_icesa", year)
    layout = profile_layout(profile)
    report = report or ui_report(year, quarter)
    text, issues = build_icesa(report, layout, profile)
    return text, issues, report, layout, profile


def golden(year: int, quarter: int) -> Path:
    return ROOT / "examples" / f"va_{year}" / "output" / f"VEC UI ICESA {year} Q{quarter}.txt"


def sample_lines() -> list[str]:
    return VEC_SAMPLE.read_bytes().decode("ascii").split("\r\n")


@pytest.mark.parametrize("year,quarter", [(y, q) for y in (2025, 2026) for q in (1, 2, 3, 4)])
def test_matches_the_committed_golden_file(year, quarter):
    text, issues, report, layout, profile = build(year, quarter)
    assert not issues.errors
    assert text.encode("ascii") == golden(year, quarter).read_bytes()
    result = check_icesa_file(text.encode("ascii"), layout, profile, year, quarter, source=report)
    assert result.ok, result.issues


def test_layout_reads_vecs_sample_and_every_value_sits_in_a_field():
    layout = load_layout("icesa_vec")
    lines = sample_lines()
    assert [line[0] for line in lines] == ["A", "B", "E", "S", "T", "F"]
    for line in lines:
        assert len(line) == 275
        for f in layout[line[0]].fields:
            if f.type == "blank" and (line[0], f.key) not in SAMPLE_DIFFERENCES:
                assert not line[f.slice].strip(), (line[0], f.start, line[f.slice])
        decode_record(layout[line[0]], line)  # numeric fields parse


def test_vecs_sample_totals_follow_the_icesa_meanings():
    layout = load_layout("icesa_vec")
    t = decode_record(layout["T"], sample_lines()[4])
    f = decode_record(layout["F"], sample_lines()[5])
    assert t["ui_excess_wages"] + t["ui_taxable_wages"] == t["ui_total_wages"]
    assert tax_due(t["ui_taxable_wages"], Decimal(t["ui_tax_rate"])) == t["ui_tax_due"] == Decimal("4655.84")
    assert t["total_payment_due"] == t["allocation_amount"] == t["ui_tax_due"]
    for key in ("ui_total_wages", "ui_excess_wages", "ui_taxable_wages"):
        assert f[key] == t[key]
    for m in (1, 2, 3):
        assert int(f[f"month{m}_employees"]) == int(t[f"month{m}_employees"])
    assert int(f["employee_count"]) == int(t["employee_count"]) and f["employer_count"] == "0000000001"


def _shape(text: str) -> str:
    return "".join("9" if c.isdigit() else " " if c == " " else "a" for c in text)


def test_records_have_the_shape_of_vecs_sample():
    """Digits where VEC's sample has digits, blanks where it has blanks, field by field, except in
    free-text fields (names, addresses) and the documented differences."""
    text, issues, *_ = build(2025, 4)
    ours = {line[0]: line for line in text.split("\r\n")}
    layout = load_layout("icesa_vec")
    for line in sample_lines():
        rt = line[0]
        for f in layout[rt].fields:
            if (rt, f.key) in SAMPLE_DIFFERENCES or (f.type == "A" and not line[f.slice].strip().isdigit()):
                continue
            assert _shape(ours[rt][f.slice]) == _shape(line[f.slice]), (rt, f.key)


def test_file_shape_and_fields_at_their_positions():
    text, issues, report, *_ = build(2025, 2)
    assert "\r\n" in text and not text.endswith("\n")       # CR/LF between records, none after the last
    lines = text.split("\r\n")
    assert [line[0] for line in lines] == ["A", "B", "E"] + ["S"] * len(report.employees) + ["T", "F"]
    assert all(len(line) == 275 for line in lines)
    e, s, t, f = lines[2], lines[3], lines[-2], lines[-1]
    assert e[1:5] == "2025" and e[166:182] == "UTAX510000918274" and e[187:190] == "061"
    first = report.employees[0]
    assert s[1:10] == first.ssn and s[43:45] == "51" and s[142:156] == "UTAX0000918274"
    assert s[63:77] == f"{int(first.gross_wages * 100):014d}"
    assert s[211:220] == "".join("1" if x else "0" for x in first.employed_12th) + "062025"
    assert t[1:8] == f"{len(report.employees):07d}" and t[8:12] == "UTAX" and t[81:87] == ".02500"
    taxable = sum(w.taxable_wages for w in report.employees)
    assert t[87:100] == f"{int(tax_due(taxable, Decimal('0.025')) * 100):013d}"
    m1, m2, m3 = report.employed_12th_counts
    assert t[226:247] == f"{m1:07d}{m2:07d}{m3:07d}" and f[115:139] == f"{m1:08d}{m2:08d}{m3:08d}"
    assert f[1:25] == f"{len(report.employees):010d}0000000001UTAX"


def test_names_lose_punctuation_and_long_first_names_are_cut_to_12():
    report = ui_report(2025, 2)
    report.employees[0].first_name = "Maximiliana-Rose"
    report.employees[1].last_name = "O'Brien"
    text, issues, report, layout, profile = build(2025, 2, report)
    lines = text.split("\r\n")
    assert lines[3][30:42] == "MAXIMILIANAR" and lines[4][10:30] == "OBRIEN".ljust(20)
    assert any("punctuation removed" in str(i) for i in issues.warnings)
    assert any("longer than 12" in str(i) for i in issues.warnings)
    assert check_icesa_file(text.encode("ascii"), layout, profile, 2025, 2, source=report).ok


def test_rate_comes_from_the_settings_and_is_optional():
    assert tax_rate_field(Decimal("0.025")) == ".02500" and tax_rate_field(Decimal("0.0262")) == ".02620"
    with pytest.raises(ValueError):
        tax_rate_field(Decimal("2.5"))
    report = ui_report(2025, 1)
    report.employer.ui_rates.clear()
    text, issues, report, layout, profile = build(2025, 1, report)
    t = text.split("\r\n")[-2]
    assert t[81:87] == "      " and t[87:100] == "0" * 13
    assert any("UI tax rate" in str(i) for i in issues.warnings)
    assert check_icesa_file(text.encode("ascii"), layout, profile, 2025, 1, source=report).ok


def test_account_must_be_ten_digits():
    report = ui_report(2025, 1)
    report.employer.ui_accounts["VA"] = "918274"
    text, issues, *_ = build(2025, 1, report)
    assert text is None and any("10 digits" in str(i) for i in issues.errors)


def _damaged(text: str, line_no: int, start: int, new: str) -> bytes:
    lines = text.split("\r\n")
    line = lines[line_no]
    lines[line_no] = line[:start - 1] + new + line[start - 1 + len(new):]
    return "\r\n".join(lines).encode("ascii")


@pytest.mark.parametrize("line_no,start,new,message", [
    (-2, 27, "00000000000001", "not the S records' sum"),        # T total wages
    (-2, 82, ".03000", "taxes due"),                             # T rate without new taxes due
    (-1, 2, "0000000001", "employees"),                          # F employee count
    (3, 212, "2", "must be 0 or 1"),                             # S month 1 flag
    (3, 147, "0000918275", "differs from the E record"),         # S account
    (3, 215, "032025", "quarter and year"),                      # S quarter
    (2, 188, "03", "reporting period"),                          # E quarter
    (3, 11, "O'BRIEN", "punctuation"),                           # S last name
])
def test_check_catches_damage(line_no, start, new, message):
    text, issues, report, layout, profile = build(2025, 2)
    result = check_icesa_file(_damaged(text, line_no, start, new), layout, profile, 2025, 2)
    assert not result.ok
    assert any(message in str(i) for i in result.issues.errors), result.issues


def test_check_compares_with_the_source():
    text, issues, report, layout, profile = build(2025, 2)
    report.employees[5].taxable_wages += Decimal("1.00")
    report.employees[5].gross_wages += Decimal("1.00")
    result = check_icesa_file(text.encode("ascii"), layout, profile, 2025, 2, source=report)
    assert any("source has" in str(i) for i in result.issues.errors)


def test_a_line_ending_after_the_last_record_is_reported():
    text, issues, report, layout, profile = build(2025, 2)
    result = check_icesa_file((text + "\r\n").encode("ascii"), layout, profile, 2025, 2)
    assert any("line ending after the last record" in str(i) for i in result.issues.warnings)


def test_cli_writes_and_checks(tmp_path, capsys, no_network):
    out = tmp_path / "icesa.txt"
    workbook = ROOT / "examples" / "va_2025" / "w2_2025_va_synthetic.xlsx"
    settings = ROOT / "examples" / "va_2025" / "submitter.json"
    assert main(["ui", "--format", "icesa", "--state", "VA", "--quarter", "3", "--input", str(workbook),
                 "--submitter", str(settings), "--out", str(out)]) == 0
    assert out.read_bytes() == golden(2025, 3).read_bytes()
    assert main(["check-ui", str(out), "--format", "icesa", "--state", "VA", "--quarter", "3",
                 "--input", str(workbook), "--submitter", str(settings)]) == 0
    assert main(["show", str(out), "--state", "VA", "--report", "ui_quarterly_icesa", "--record", "S",
                 "--limit", "1"]) == 0
    printed = capsys.readouterr().out
    assert "PASSED" in printed and "***-**-" in printed
    for w in ui_report(2025, 3).employees:
        assert w.ssn not in printed


def test_unverified_fields_are_listed():
    layout = load_layout("icesa_vec")
    unverified = {(rt, f.key) for rt, f in layout.unverified_fields()}
    assert ("T", "total_payment_due") in unverified and ("E", "employer_zip") in unverified
    assert ("S", "ui_total_wages") not in unverified


def test_layout_file_is_what_the_build_script_makes():
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location("build_icesa_layout", ROOT / "tools" / "build_icesa_layout.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = ROOT / "taxfiling" / "layouts" / "icesa_vec.json"
    assert json.loads(path.read_text()) == module.LAYOUT
