"""Quarterly unemployment-insurance (UI) wage file in ICESA format.

ICESA files have 275-character records: A (transmitter), B (basic information), E (employer),
one S per employee, T (employer totals) and F (final). Positions, widths and padding come
from the layout table (layouts/icesa_vec.json, built by tools/build_icesa_layout.py from the
published ICESA layout and checked against VEC's own sample file); this module only decides
which value goes in which field. Which records go in the file, constants such as the state
code, and the account number format come from the state's "ui_quarterly_icesa" profile.

    S 64-77   UI total wages        S 212-214  on the payroll on the 12th, months 1-3
    S 78-91   UI excess wages       S 215-220  last month and year of the quarter (122025)
    S 92-105  UI taxable wages      T 82-87    tax rate, .02500 for 2.5%
                                    T 88-100   taxes due = taxable wages x rate

The UI tax rate is not on a W-2: it comes from the settings file (employer.ui_rates).
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from ..issues import Issues
from ..layout import Layout
from ..model import Address, QuarterlyReport, QuarterlyWages
from .efw2 import Efw2Builder, render

QUARTER_END_MONTH = {1: "03", 2: "06", 3: "09", 4: "12"}


def tax_rate_field(rate: Decimal) -> str:
    """ICESA T 82-87: a decimal point and five digits, 0.025 -> .02500."""
    if not Decimal(0) <= rate < 1:
        raise ValueError(f"UI tax rate {rate} must be a fraction below 1 (0.025 for 2.5%)")
    scaled = rate * 100000
    if scaled != scaled.to_integral_value():
        raise ValueError(f"UI tax rate {rate} has more than five decimal places")
    return f".{int(scaled):05d}"


def tax_due(taxable: Decimal, rate: Decimal) -> Decimal:
    return (taxable * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class IcesaBuilder(Efw2Builder):
    """Reuses the EFW2 builder's helpers for names (punctuation removed) and field widths."""

    def __init__(self, layout: Layout, profile: dict):
        super().__init__(layout, profile)
        self.record_values = profile.get("record_values", {})

    def _values(self, record: str, values: dict[str, Any]) -> dict[str, Any]:
        out = dict(values)
        out.update(self.record_values.get(record, {}))
        return out

    def _place(self, addr: Address, record: str, prefix: str, where: str) -> dict[str, str]:
        street = " ".join(p for p in (addr.delivery.strip(), addr.location.strip()) if p)
        return {
            f"{prefix}address": self._fit(street, record, f"{prefix}address", where, truncate=True),
            f"{prefix}city": self._fit(addr.city, record, f"{prefix}city", where, truncate=True),
            f"{prefix}state": addr.state,
            f"{prefix}zip": addr.zip,
            f"{prefix}zip_ext": addr.zip_ext,
        }

    # ---- records ---------------------------------------------------------
    def a(self, report: QuarterlyReport) -> None:
        s = report.submitter
        values = {
            "payment_year": str(report.tax_year), "transmitter_ein": s.ein, "taxing_entity_code": "UTAX",
            "transmitter_name": self._fit(s.name, "A", "transmitter_name", "submitter", truncate=True),
            "contact_name": self._fit(s.contact.name, "A", "contact_name", "submitter", truncate=True),
            "contact_phone": s.contact.phone, "contact_phone_ext": s.contact.phone_ext,
        }
        values.update(self._place(s.address, "A", "transmitter_", "submitter"))
        self._add("A", self._values("A", values), "submitter")

    def b(self, report: QuarterlyReport) -> None:
        s = report.submitter
        values = {
            "payment_year": str(report.tax_year), "transmitter_ein": s.ein, "taxing_entity_code": "UTAX",
            "organization_name": self._fit(s.name, "B", "organization_name", "submitter", truncate=True),
        }
        values.update(self._place(s.address, "B", "organization_", "submitter"))
        self._add("B", self._values("B", values), "submitter")

    def e(self, report: QuarterlyReport, account: str) -> None:
        emp = report.employer
        values = {
            "payment_year": str(report.tax_year), "employer_ein": emp.ein,
            "employer_name": self._fit(emp.name, "E", "employer_name", "employer"),
            "state_ui_account": account, "reporting_period": QUARTER_END_MONTH[report.quarter],
            "no_workers": "1" if report.employees else "0",
        }
        values.update(self._place(emp.address, "E", "employer_", "employer"))
        self._add("E", self._values("E", values), "employer")

    def s(self, w: QuarterlyWages, report: QuarterlyReport, account: str) -> None:
        where = w.where()
        middle = re.sub(r"[^A-Za-z]", "", w.middle_name or "")[:1]   # an initial only: Robert -> R
        values = {
            "ssn": w.ssn,
            "last_name": self._name(w.last_name, "S", "last_name", where),
            "first_name": self._name(w.first_name, "S", "first_name", where, truncate=True),
            "middle_initial": middle,
            "ui_total_wages": w.gross_wages, "ui_excess_wages": w.excess_wages,
            "ui_taxable_wages": w.taxable_wages,
            "state_ui_account": account,
            "reporting_quarter_year": f"{QUARTER_END_MONTH[report.quarter]}{report.tax_year}",
        }
        for m in range(3):
            values[f"month{m + 1}_employment"] = "1" if w.employed_12th[m] else "0"
        self._add("S", self._values("S", values), where)

    def _totals(self, report: QuarterlyReport) -> dict[str, Any]:
        emps = report.employees
        values: dict[str, Any] = {
            "employee_count": str(len(emps)),
            "ui_total_wages": sum((e.gross_wages for e in emps), Decimal(0)),
            "ui_excess_wages": sum((e.excess_wages for e in emps), Decimal(0)),
            "ui_taxable_wages": sum((e.taxable_wages for e in emps), Decimal(0)),
        }
        for m, count in enumerate(report.employed_12th_counts, 1):
            values[f"month{m}_employees"] = str(count)
        return values

    def t(self, report: QuarterlyReport) -> None:
        values = self._totals(report)
        rate = report.employer.ui_rates.get(self.profile["state"])
        if rate is None:
            self.issues.warning("employer", f"no {self.profile['state_name']} UI tax rate in the settings file "
                                            f"(employer.ui_rates.{self.profile['state']}); the T record's rate is "
                                            "left blank and its taxes due are zero")
        else:
            try:
                values["ui_tax_rate"] = tax_rate_field(rate)
            except ValueError as exc:
                self.issues.error("employer", str(exc))
            else:
                due = tax_due(values["ui_taxable_wages"], rate)
                values.update(ui_tax_due=due, total_payment_due=due, allocation_amount=due)
        self._add("T", self._values("T", values), "totals")

    def f(self, report: QuarterlyReport) -> None:
        values = self._totals(report)
        values["employer_count"] = "1"
        self._add("F", self._values("F", values), "totals")

    def build_icesa(self, report: QuarterlyReport) -> list[tuple[str, dict[str, Any]]]:
        state = self.profile["state"]
        if self.profile.get("provisional"):
            self.issues.warning("profile", f"PROVISIONAL {self.profile['state_name']} ICESA format: "
                                           f"{self.profile.get('provisional_note', '')}")
        if report.quarter not in QUARTER_END_MONTH:
            self.issues.error("input", f"quarter {report.quarter} is not 1-4")
            return self.records
        if report.state != state:
            self.issues.error("input", f"report is for {report.state}, profile is for {state}")
        account = re.sub(r"[\s\-]", "", report.employer.ui_accounts.get(state, "")).upper()
        rule = self.profile.get("account_number")
        if not account:
            self.issues.error("employer", f"no {self.profile['state_name']} unemployment-insurance account number; "
                                          f"add it to the settings file under employer.ui_accounts.{state}")
        elif rule and not re.fullmatch(rule["pattern"], account):
            self.issues.error("employer", f"UI account '{account}' does not match the {self.profile['state_name']} "
                                          f"format: {rule['description']}")
        if report.submitter is None:
            self.issues.error("input", "no submitter settings (they supply the A and B records)")
            return self.records
        if not report.employees:
            self.issues.error("input", f"no employees with wages in {report.tax_year} Q{report.quarter}")

        self.a(report)
        self.b(report)
        self.e(report, account)
        for w in report.employees:
            self.s(w, report, account)
        self.t(report)
        self.f(report)
        return self.records


def build_icesa(report: QuarterlyReport, layout: Layout, profile: dict) -> tuple[str | None, Issues]:
    """Returns (file text, issues). File text is None when there are errors."""
    builder = IcesaBuilder(layout, profile)
    records = builder.build_icesa(report)
    if builder.issues.errors:
        return None, builder.issues
    return render(records, layout, profile.get("final_line_ending", False)), builder.issues
