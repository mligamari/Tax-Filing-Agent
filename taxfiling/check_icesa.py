"""Round-trip checker for ICESA quarterly unemployment-insurance (UI) files.

Like the other checkers, this reads the file back with the layout table alone and works out
on its own what each field should hold. It shares only layout-level helpers (splitting
records, checking each field's padding and justification, the name rule) with the EFW2
checkers, and nothing with the ICESA writer.

Checks:
  1. Characters, record length and line endings, then every field of every record.
  2. Record order: A, B, E, S..., T, F (the profile's record list).
  3. E: payment year, state code, account number format, the quarter's last month,
     the "S records follow" flag.
  4. S: state code, the same account as the E record, the quarter and year, excess plus
     taxable wages equal total wages, the employed-on-the-12th flags are 0 or 1, one S
     per SSN, names are letters only.
  5. T: counts the S records; its wage totals and monthly counts are the S records' sums;
     its rate is a decimal point and 5 digits, its taxes due are taxable wages times that
     rate, and the payment due and allocation amount equal the taxes due.
  6. F: counts the S and E records and repeats the T record's totals.
  7. With the source: the same employees in the same order, with the same SSN, name and
     wages, the employer's EIN, account and tax rate.

Pass the layout from taxfiling.states.profile_layout.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .check import CheckResult, _check_fields, _d, _fits, _norm, check_name_characters, expected_name, split_records
from .layout import Layout
from .model import QuarterlyReport
from .privacy import mask_ssn

WAGES = ("ui_total_wages", "ui_excess_wages", "ui_taxable_wages")
LABEL = {"ui_total_wages": "total wages", "ui_excess_wages": "excess wages", "ui_taxable_wages": "taxable wages"}


def check_icesa_file(data: bytes | str | Path, layout: Layout, profile: dict, year: int, quarter: int,
                     source: QuarterlyReport | None = None) -> CheckResult:
    raw = data if isinstance(data, bytes) else Path(data).read_bytes()
    result = CheckResult()
    issues = result.issues
    lines = split_records(raw, layout, issues)
    if profile.get("final_line_ending") is False and raw.endswith(layout.line_ending.encode("ascii")):
        issues.warning("file", "file ends with a line ending after the last record; the state's sample has none")

    parsed: list[tuple[str, dict | None, str]] = []
    for i, line in enumerate(lines, 1):
        where, rt = f"line {i}", line[:1]
        result.record_counts[rt] += 1
        if rt not in layout.records:
            issues.error(where, f"unknown record type '{rt}'")
            parsed.append((rt, None, where))
            continue
        values = _check_fields(rt, line, layout, where, issues) if len(line) == layout.record_length else None
        if values is not None:
            for key in profile.get("required_fields", {}).get(rt, []):
                if values.get(key) in (None, ""):
                    issues.error(where, f"{rt} {layout[rt][key].name} is blank; {profile['state_name']} requires it")
            for key, want in profile.get("record_values", {}).get(rt, {}).items():
                if values[key] != want:
                    issues.error(where, f"{rt} {layout[rt][key].name} is '{values[key]}', must be '{want}'")
        parsed.append((rt, values, where))

    records = profile.get("records", ["A", "B", "E", "S", "T", "F"])
    pattern = "".join(f"{rt}+" if rt == "S" else rt for rt in records)
    if not re.fullmatch(pattern, "".join(rt for rt, _, _ in parsed)):
        issues.error("file", f"records are not in the order {' '.join(records).replace('S', 'S...')}")

    def first(rt: str):
        return next(((v, w) for t, v, w in parsed if t == rt and v is not None), (None, ""))

    month = f"{quarter * 3:02d}"
    rule = profile.get("account_number")

    # ---- E -----------------------------------------------------------------
    e, e_where = first("E")
    account = None
    if e is not None:
        account = e["state_ui_account"]
        if e["payment_year"] != str(year):
            issues.error(e_where, f"E payment year '{e['payment_year']}' is not {year}")
        if e["reporting_period"] != month:
            issues.error(e_where, f"E reporting period '{e['reporting_period']}' is not {month} ({year} Q{quarter})")
        if rule and not re.fullmatch(rule["pattern"], account):
            issues.error(e_where, f"E account number '{account}' does not match: {rule['description']}")
        if e["no_workers"] != "1":
            issues.error(e_where, "E position 190 must be 1 when S records follow")

    # ---- S -----------------------------------------------------------------
    s_records = [(v, w) for rt, v, w in parsed if rt == "S" and v is not None]
    sums = {k: Decimal(0) for k in WAGES}
    months = [0, 0, 0]
    seen: dict[str, str] = {}
    for v, where in s_records:
        if account is not None and v["state_ui_account"] != account:
            issues.error(where, "S account number differs from the E record's")
        if v["reporting_quarter_year"] != f"{month}{year}":
            issues.error(where, f"S quarter and year '{v['reporting_quarter_year']}' is not {month}{year}")
        if not re.fullmatch(r"\d{9}", v["ssn"]):
            issues.error(where, "S SSN is not 9 digits")
        if _d(v["ui_excess_wages"]) + _d(v["ui_taxable_wages"]) != _d(v["ui_total_wages"]):
            issues.error(where, "S excess wages plus taxable wages do not equal total wages")
        for m in range(3):
            flag = v[f"month{m + 1}_employment"]
            if flag not in ("0", "1"):
                issues.error(where, f"S month {m + 1} employment is '{flag}', must be 0 or 1")
            months[m] += flag == "1"
        check_name_characters({"first_name": v["first_name"], "middle_name": v["middle_initial"],
                               "last_name": v["last_name"]}, "S", where, issues, profile)
        if v["ssn"] in seen:
            issues.error(where, f"second S record for SSN {mask_ssn(v['ssn'])} (first on {seen[v['ssn']]})")
        seen[v["ssn"]] = where
        for k in WAGES:
            sums[k] += _d(v[k])
    if not s_records:
        issues.error("file", "file has no employee (S) records")
    for k in WAGES:
        result.totals[k] = sums[k]

    # ---- T and F -----------------------------------------------------------
    def compare_totals(rt: str, v: dict, where: str) -> None:
        if int(v["employee_count"] or 0) != len(s_records):
            issues.error(where, f"{rt} says {int(v['employee_count'] or 0)} employees, file has "
                                f"{len(s_records)} S records")
        for k in WAGES:
            if _d(v[k]) != sums[k]:
                issues.error(where, f"{rt} {LABEL[k]} {_d(v[k])} are not the S records' sum {sums[k]}")
        for m in range(3):
            got = int(v[f"month{m + 1}_employees"] or 0)
            if got != months[m]:
                issues.error(where, f"{rt} month {m + 1} employee count is {got}, the S records have {months[m]}")

    t, t_where = first("T")
    rate = None
    if t is not None:
        compare_totals("T", t, t_where)
        if t["ui_tax_rate"]:
            if not re.fullmatch(r"\.\d{5}", t["ui_tax_rate"]):
                issues.error(t_where, f"T tax rate '{t['ui_tax_rate']}' is not a decimal point and 5 digits")
            else:
                rate = Decimal(t["ui_tax_rate"])
                due = (sums["ui_taxable_wages"] * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if _d(t["ui_tax_due"]) != due:
                    issues.error(t_where, f"T taxes due {_d(t['ui_tax_due'])} are not taxable wages x rate = {due}")
        elif _d(t["ui_tax_due"]):
            issues.error(t_where, "T has taxes due but no tax rate")
        for key in ("total_payment_due", "allocation_amount"):
            if _d(t[key]) != _d(t["ui_tax_due"]):
                issues.error(t_where, f"T {layout['T'][key].name} {_d(t[key])} is not the taxes due "
                                      f"{_d(t['ui_tax_due'])}")
    f, f_where = first("F")
    if f is not None:
        compare_totals("F", f, f_where)
        n_e = result.record_counts["E"]
        if int(f["employer_count"] or 0) != n_e:
            issues.error(f_where, f"F says {int(f['employer_count'] or 0)} employers, file has {n_e} E records")

    # ---- compare with the source -------------------------------------------
    if source is not None:
        state = profile["state"]
        want_account = re.sub(r"[\s\-]", "", source.employer.ui_accounts.get(state, "")).upper()
        if e is not None:
            if e["employer_ein"] != source.employer.ein:
                issues.error(e_where, "E EIN does not match the source employer EIN")
            if account != want_account:
                issues.error(e_where, "E account number does not match the employer's UI account")
        src_rate = source.employer.ui_rates.get(state)
        if t is not None and src_rate is not None and rate != src_rate:
            issues.error(t_where, f"T tax rate {t['ui_tax_rate']} is not the employer's rate {src_rate}")
        if len(s_records) != len(source.employees):
            issues.error("file", f"file has {len(s_records)} employees, source has {len(source.employees)} for "
                                 f"{year} Q{quarter}")
        for (v, where), w in zip(s_records, source.employees):
            result.employees_compared += 1
            if v["ssn"] != w.ssn:
                issues.error(where, f"SSN {mask_ssn(v['ssn'])} is not the source's {mask_ssn(w.ssn)} ({w.where()})")
            middle = expected_name(w.middle_name, profile).replace(" ", "")[:1]
            for key, want in (("first_name", expected_name(w.first_name, profile)),
                              ("last_name", expected_name(w.last_name, profile)), ("middle_initial", middle)):
                result.fields_compared += 1
                if not _fits(_norm(v[key]), _norm(want), layout["S"][key].length):
                    issues.error(where, f"S {layout['S'][key].name} '{v[key]}' does not match the source '{want}'")
            for key, want in (("ui_total_wages", w.gross_wages), ("ui_excess_wages", w.excess_wages),
                              ("ui_taxable_wages", w.taxable_wages)):
                result.fields_compared += 1
                if _d(v[key]) != want:
                    issues.error(where, f"S {LABEL[key]}: file has {_d(v[key])}, source has {want}")
            for m in range(3):
                result.fields_compared += 1
                if (v[f"month{m + 1}_employment"] == "1") != bool(w.employed_12th[m]):
                    issues.error(where, f"S month {m + 1} employment flag does not match the source")
    return result
