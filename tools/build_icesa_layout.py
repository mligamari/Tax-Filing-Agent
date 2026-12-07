"""Build taxfiling/layouts/icesa_vec.json: the ICESA quarterly UI wage file as the Virginia
Employment Commission (VEC) uses it.

ICESA files are 275-character records A (transmitter), B (basic information), E (employer),
S (employee), T (employer total) and F (final). No state publishes the layout as text that a
program can read, so the table below is typed from two sources and checked against a third:

  icesa-twc         Texas Workforce Commission, "ICESA Format - QuickFile Wage Reporting Program":
                    a full field-by-field ICESA layout (positions, lengths, meanings).
  icesa-alabama     Alabama Department of Labor, "ICESA Format for Magnetic Media (275)
                    (Condensed)": the same positions for the fields Alabama reads.
  vec-sample-icesa  VEC's own sample file (tests/data/vec_sample_icesa_quarterly.txt), which
                    has values but no field definitions.

A field is "verified" when its position and meaning in the ICESA layout agree with where VEC's
sample puts a value. Fields where VEC's sample differs from the ICESA layout, or where only one
of them says anything, are marked verified: false with a note. tests/test_icesa_virginia.py
reads VEC's sample with this table and fails if any character of the sample falls in a field
the table calls blank.

    python tools/build_icesa_layout.py taxfiling/layouts/icesa_vec.json
"""
from __future__ import annotations

import json
import sys

T, S, V = "icesa-twc", "icesa-alabama", "vec-sample-icesa"


def f(start, end, key, name, type_="A", sources=(T,), **extra):
    d = {"key": key, "name": name, "start": start, "end": end, "type": type_, "sources": list(sources)}
    d.update(extra)
    return d


def blank(start, end, name="Blank", sources=(T,)):
    return f(start, end, f"blank_{start}", name, "blank", sources)


def const(value, name="Record Identifier"):
    return f(1, 1, "record_id", name, "const", (T, V), value=value)


A = [
    const("A"),
    f(2, 5, "payment_year", "Payment Year", verified=False,
      notes="ICESA: year being reported (YYYY). VEC's sample leaves it blank; this program fills it"),
    f(6, 14, "transmitter_ein", "Transmitter Federal EIN", sources=(T, S, V)),
    f(15, 18, "taxing_entity_code", "Taxing Entity Code", sources=(T, S), verified=False,
      notes="ICESA: constant UTAX. VEC's sample leaves it blank; this program fills it"),
    blank(19, 23),
    f(24, 73, "transmitter_name", "Transmitter Name", sources=(T, S, V)),
    f(74, 113, "transmitter_address", "Transmitter Street Address", sources=(T, V)),
    f(114, 138, "transmitter_city", "Transmitter City", sources=(T, V)),
    f(139, 140, "transmitter_state", "Transmitter State", sources=(T, V)),
    blank(141, 153),
    f(154, 158, "transmitter_zip", "Transmitter ZIP Code", sources=(T, V)),
    f(159, 163, "transmitter_zip_ext", "Transmitter ZIP Code Extension"),
    f(164, 193, "contact_name", "Transmitter Contact", sources=(T, V)),
    f(194, 203, "contact_phone", "Transmitter Contact Telephone Number", sources=(T, V)),
    f(204, 207, "contact_phone_ext", "Telephone Extension/Box"),
    f(208, 213, "authorization_number", "Media Transmitter/Authorization Number"),
    f(214, 214, "c3_indicator", "C-3 Data Indicator (Texas only)"),
    blank(215, 219),
    f(220, 220, "allocation_list_indicator", "Allocation List Indicator"),
    f(221, 229, "service_agent_id", "Service Agent ID"),
    f(230, 242, "total_remittance", "Total Remittance Amount", "M", empty="blank"),
    f(243, 250, "media_creation_date", "Media Creation Date (MMDDYYYY)"),
    blank(251, 275),
]

B = [
    const("B"),
    f(2, 5, "payment_year", "Year", sources=(T, V)),
    f(6, 14, "transmitter_ein", "Transmitter Federal EIN", verified=False,
      notes="VEC's sample leaves it blank; this program fills it as ICESA asks"),
    blank(15, 22, "Computer"),
    blank(23, 24, "Internal Label"),
    blank(25, 25),
    blank(26, 27, "Density"),
    blank(28, 30, "Recording Code"),
    blank(31, 32, "Number of Tracks"),
    blank(33, 34, "Blocking Factor"),
    f(35, 38, "taxing_entity_code", "Taxing Entity Code", verified=False,
      notes="ICESA: constant UTAX. VEC's sample leaves it blank; this program fills it"),
    blank(39, 146),
    f(147, 190, "organization_name", "Organization Name", sources=(T, V)),
    f(191, 225, "organization_address", "Street Address", sources=(T, V)),
    f(226, 245, "organization_city", "City", sources=(T, V)),
    f(246, 247, "organization_state", "State", sources=(T, V)),
    blank(248, 252),
    f(253, 257, "organization_zip", "ZIP Code", sources=(T, V)),
    f(258, 262, "organization_zip_ext", "ZIP Code Extension"),
    blank(263, 275),
]

E = [
    const("E"),
    f(2, 5, "payment_year", "Payment Year", sources=(T, S, V), required="Y"),
    f(6, 14, "employer_ein", "Federal EIN", sources=(T, S, V), required="Y"),
    blank(15, 23),
    f(24, 73, "employer_name", "Employer Name", sources=(T, S, V), required="Y",
      notes="VEC's sample starts the name at 29, after a 14-digit EIN; ICESA starts it at 24"),
    f(74, 113, "employer_address", "Employer Street Address", sources=(T, V)),
    f(114, 138, "employer_city", "Employer City", sources=(T, V)),
    f(139, 140, "employer_state", "Employer State", sources=(T, S, V),
      notes="Alabama's condensed layout calls 139-140 the state code"),
    blank(141, 148),
    f(149, 153, "employer_zip_ext", "ZIP Code Extension", verified=False,
      notes="ICESA: ZIP+4 extension here, ZIP code at 154-158. VEC's sample has the 5-digit ZIP here; "
            "this program follows ICESA"),
    f(154, 158, "employer_zip", "ZIP Code", verified=False, notes="see 149-153"),
    blank(159, 159),
    f(160, 160, "type_of_employment", "Type of Employment"),
    f(161, 162, "blocking_factor", "Blocking Factor", sources=(T, V), verified=False,
      notes="'25' in VEC's sample, written the same; Texas leaves it blank"),
    f(163, 166, "establishment_number", "Establishment Number or Coverage Group/PRU"),
    f(167, 170, "taxing_entity_code", "Taxing Entity Code", "const", (T, S, V), value="UTAX"),
    f(171, 172, "state_code", "State Code (FIPS)", sources=(T, V), required="Y"),
    f(173, 182, "state_ui_account", "State Unemployment Insurance Account Number", sources=(T, S, V),
      required="Y", notes="VEC account: 10 digits with leading zeros (VEC's sample and portal help; Alabama "
                          "also uses 173-182)"),
    blank(183, 187, "Blank (Texas: NAICS code)", (V,)),
    f(188, 189, "reporting_period", "Reporting Period (last month of the quarter)", sources=(T, S, V),
      required="Y"),
    f(190, 190, "no_workers", "No Workers/No Wages (1 = S records follow)", "N", (T, V), empty="blank"),
    f(191, 191, "tax_type_code", "Tax Type Code"),
    f(192, 196, "taxing_entity_code_2", "Taxing Entity Code (local)"),
    f(197, 203, "state_control_number", "State Control Number"),
    f(204, 208, "unit_number", "Unit Number", "N", empty="blank"),
    blank(209, 255),
    f(256, 256, "foreign_indicator", "Foreign Indicator"),
    blank(257, 257),
    f(258, 266, "other_ein", "Other EIN"),
    blank(267, 275),
]


S_ = [
    const("S"),
    f(2, 10, "ssn", "Social Security Number", sources=(T, S, V), required="Y"),
    f(11, 30, "last_name", "Employee Last Name", sources=(T, S, V), required="Y"),
    f(31, 42, "first_name", "Employee First Name", sources=(T, S, V), required="Y"),
    f(43, 43, "middle_initial", "Employee Middle Initial", sources=(T, S, V)),
    f(44, 45, "state_code", "State Code (FIPS)", sources=(T, S, V), required="Y"),
    blank(46, 49, "Blank (Alabama: quarter and year)"),
    f(50, 63, "total_gross_wages", "State QTR Total Gross Wages", "M", (T, V),
      notes="zeros in VEC's sample and blank in Texas's; this program writes zeros"),
    f(64, 77, "ui_total_wages", "State QTR Unemployment Insurance Total Wages", "M", (T, V)),
    f(78, 91, "ui_excess_wages", "State QTR Unemployment Insurance Excess Wages", "M", (T, V)),
    f(92, 105, "ui_taxable_wages", "State QTR Unemployment Insurance Taxable Wages", "M", (T, V)),
    f(106, 120, "sdi_taxable_wages", "Quarterly State Disability Insurance Taxable Wages", "M", (T, V)),
    f(121, 129, "tip_wages", "Quarterly Tip Wages", "M", (T, V)),
    f(130, 131, "weeks_worked", "Number of Weeks Worked", "N", (T, V)),
    f(132, 134, "hours_worked", "Number of Hours Worked", "N", (T, V)),
    blank(135, 142),
    f(143, 146, "taxing_entity_code", "Taxing Entity Code", "const", (T, V), value="UTAX"),
    f(147, 156, "state_ui_account", "State Unemployment Insurance Account Number", sources=(T, S, V),
      required="Y", notes="VEC account, 10 digits (Alabama: 147-156; Texas: 9 digits at 147-155)"),
    blank(157, 176, "Blank (Texas: NAICS and unit codes)", (V,)),
    f(177, 190, "state_taxable_wages", "State Taxable Wages (income tax)", "M", (T, V)),
    f(191, 204, "state_income_tax", "State Income Tax Withheld", "M", (T, V)),
    f(205, 206, "seasonal_indicator", "Seasonal Indicator", "N", (T, V)),
    f(207, 207, "employer_health_insurance", "Employer Health Insurance Code"),
    f(208, 208, "employee_health_insurance", "Employee Health Insurance Code"),
    f(209, 209, "probationary_code", "Probationary Code"),
    f(210, 210, "officer_code", "Officer Code"),
    f(211, 211, "wage_plan_code", "Wage Plan Code"),
    f(212, 212, "month1_employment", "Month 1 Employment (1 = on the payroll on the 12th)", sources=(T, V)),
    f(213, 213, "month2_employment", "Month 2 Employment", sources=(T, V)),
    f(214, 214, "month3_employment", "Month 3 Employment", sources=(T, V)),
    f(215, 220, "reporting_quarter_year", "Reporting Quarter and Year (MMYYYY, last month)", sources=(T, V),
      required="Y"),
    f(221, 226, "date_first_employed", "Date First Employed"),
    f(227, 232, "date_of_separation", "Date of Separation"),
    blank(233, 275),
]

T_ = [
    const("T"),
    f(2, 8, "employee_count", "Total Number of Employees (S records)", "N", (T, S, V), count_of="S"),
    f(9, 12, "taxing_entity_code", "Taxing Entity Code", "const", (T, V), value="UTAX"),
    f(13, 26, "total_gross_wages", "State QTR Total Gross Wages for Employer", "M", (T, V)),
    f(27, 40, "ui_total_wages", "State QTR UI Total Wages for Employer", "M", (T, V), sum_of="ui_total_wages"),
    f(41, 54, "ui_excess_wages", "State QTR UI Excess Wages for Employer", "M", (T, V), sum_of="ui_excess_wages"),
    f(55, 68, "ui_taxable_wages", "State QTR UI Taxable Wages for Employer", "M", (T, V),
      sum_of="ui_taxable_wages"),
    f(69, 81, "tip_wages", "Quarterly Tip Wages for Employer", "M", (T, V)),
    f(82, 87, "ui_tax_rate", "UI Tax Rate This Quarter (decimal point and 5 digits, e.g. .02620)",
      sources=(T, V)),
    f(88, 100, "ui_tax_due", "State QTR UI Taxes Due (taxable wages x rate)", "M", (T, V),
      notes="VEC's sample: 177,703.97 x .02620 = 4,655.84, as ICESA defines it"),
    f(101, 111, "prior_underpayment", "Previous Quarter(s) Underpayment", "M", (T, V)),
    f(112, 122, "interest", "Interest", "M", (T, V)),
    f(123, 133, "penalty", "Penalty", "M", (T, V)),
    f(134, 144, "credit_overpayment", "Credit/Overpayment", "M", (T, V)),
    f(145, 148, "employer_assessment_rate", "Employer Assessment Rate", "N", (T, V)),
    f(149, 159, "employer_assessment", "Employer Assessment Amount", "M", (T, V)),
    f(160, 163, "employee_assessment_rate", "Employee Assessment Rate", "N", (T, V)),
    f(164, 174, "employee_assessment", "Employee Assessment Amount", "M", (T, V)),
    f(175, 185, "total_payment_due", "Total Payment Due", "M", (T, V), verified=False,
      notes="equals the taxes due in VEC's sample; written the same (no interest, penalty or credit)"),
    f(186, 198, "allocation_amount", "Allocation Amount", "M", (T, V), verified=False,
      notes="equals the taxes due in VEC's sample; written the same"),
    f(199, 212, "wages_subject_to_income_tax", "Wages Subject to State Income Tax", "M", (T, V)),
    f(213, 226, "state_income_tax", "State Income Tax Withheld", "M", (T, V)),
    f(227, 233, "month1_employees", "Month 1 Employment for Employer", "N", (T, V)),
    f(234, 240, "month2_employees", "Month 2 Employment for Employer", "N", (T, V)),
    f(241, 247, "month3_employees", "Month 3 Employment for Employer", "N", (T, V)),
    f(248, 250, "county_code", "County Code"),
    f(251, 257, "outside_county_employees", "Outside County Employees", "N", (T, V)),
    f(258, 267, "document_control_number", "Document Control Number"),
    blank(268, 275),
]

F = [
    const("F"),
    f(2, 11, "employee_count", "Total Number of Employees in File", "N", (T, S, V), count_of="S"),
    f(12, 21, "employer_count", "Total Number of Employers in File", "N", (T, V), count_of="E"),
    f(22, 25, "taxing_entity_code", "Taxing Entity Code", "const", (T, V), value="UTAX"),
    f(26, 40, "total_gross_wages", "Quarterly Total Gross Wages in File", "M", (T, V)),
    f(41, 55, "ui_total_wages", "Quarterly State UI Total Wages in File", "M", (T, V), sum_of="ui_total_wages"),
    f(56, 70, "ui_excess_wages", "Quarterly State UI Excess Wages in File", "M", (T, V), sum_of="ui_excess_wages"),
    f(71, 85, "ui_taxable_wages", "Quarterly State UI Taxable Wages in File", "M", (T, V),
      sum_of="ui_taxable_wages"),
    f(86, 100, "sdi_taxable_wages", "Quarterly State Disability Insurance Taxable Wages in File", "M", (T, V)),
    f(101, 115, "tip_wages", "Quarterly Tip Wages in File", "M", (T, V)),
    f(116, 123, "month1_employees", "Month 1 Employment for Employers in File", "N", (T, V)),
    f(124, 131, "month2_employees", "Month 2 Employment for Employers in File", "N", (T, V)),
    f(132, 139, "month3_employees", "Month 3 Employment for Employers in File", "N", (T, V)),
    blank(140, 275),
]

LAYOUT = {
    "format": "ICESA",
    "title": "ICESA quarterly UI wage file, as used by the Virginia Employment Commission (VEC)",
    "record_length": 275,
    "line_ending": "\r\n",
    "sources": {
        T: {"title": "Texas Workforce Commission, ICESA Format - QuickFile Wage Reporting Program "
                     "(ICESA format published by NASWA, with fields defined for Texas)",
            "url": "https://twc.texas.gov/sites/default/files/ui/docs/"
                   "icesa-tape-format-with-c3-c4-mwr-allocation-data-information-twc.pdf"},
        S: {"title": "Alabama Department of Labor, ICESA Format for Magnetic Media (275) (Condensed)",
            "url": "https://labor.alabama.gov/uc/filespec/ADOL_ICESA.pdf"},
        V: {"title": "VEC sample file sample_ICESA_Quarterly_Wage_Report_VEC.txt (received from VEC by "
                     "email, 2026-11-19); copy in tests/data/vec_sample_icesa_quarterly.txt"},
    },
    "records": {
        "A": {"name": "Transmitter", "fields": A},
        "B": {"name": "Basic Information (Authorization)", "fields": B},
        "E": {"name": "Employer", "fields": E},
        "S": {"name": "Employee Wage", "fields": S_},
        "T": {"name": "Employer Total", "fields": T_},
        "F": {"name": "Final", "fields": F},
    },
}

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "taxfiling/layouts/icesa_vec.json"
    with open(out, "w") as fh:
        fh.write(json.dumps(LAYOUT, indent=1) + "\n")
    print(f"wrote {out}")
