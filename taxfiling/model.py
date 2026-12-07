"""Format-neutral data model for one employer's wage report.

Readers (the spreadsheet reader, driven by a column mapping) produce these objects;
format writers (EFW2, ICESA) consume them. Amounts are Decimal dollars.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Address:
    delivery: str = ""          # street address
    location: str = ""          # suite, apartment, attention line
    city: str = ""
    state: str = ""             # postal abbreviation
    zip: str = ""
    zip_ext: str = ""


@dataclass
class Contact:
    name: str = ""
    phone: str = ""
    phone_ext: str = ""
    email: str = ""
    fax: str = ""


@dataclass
class Submitter:
    """Who transmits the file (EFW2 RA record). Not on a W-2, so it comes from a config file."""
    ein: str
    user_id: str                # SSA BSO User ID (8 characters)
    name: str
    address: Address
    contact: Contact
    software_code: str = "98"   # 98 = in-house program
    preparer_code: str = "L"    # L = self-prepared
    resub: bool = False
    resub_wfid: str = ""


@dataclass
class Employer:
    ein: str
    name: str
    address: Address
    contact: Contact = field(default_factory=Contact)
    kind_of_employer: str = "N"     # N = none of F/S/T/Y apply (private for-profit)
    employment_code: str = "R"      # R = regular (Form 941)
    terminating_business: bool = False
    state_ids: dict[str, str] = field(default_factory=dict)  # state postal code -> state employer account
    ui_accounts: dict[str, str] = field(default_factory=dict)  # state postal code -> unemployment-insurance account
    ui_rates: dict[str, Decimal] = field(default_factory=dict)  # state postal code -> UI tax rate (0.025 = 2.5%)


@dataclass
class StateWages:
    state: str                  # Box 15 postal code
    employer_state_id: str      # Box 15 state ID
    wages: Decimal              # Box 16
    tax: Decimal                # Box 17


@dataclass
class W2:
    """One employee's Form W-2. box12 maps code (e.g. "D", "DD") to amount."""
    control_number: str
    ssn: str                    # 9 digits, no hyphens
    first_name: str
    middle_name: str
    last_name: str
    suffix: str
    address: Address
    box1_wages: Decimal = Decimal(0)
    box2_fed_tax: Decimal = Decimal(0)
    box3_ss_wages: Decimal = Decimal(0)
    box4_ss_tax: Decimal = Decimal(0)
    box5_medicare_wages: Decimal = Decimal(0)
    box6_medicare_tax: Decimal = Decimal(0)
    box7_ss_tips: Decimal = Decimal(0)
    box8_allocated_tips: Decimal = Decimal(0)
    box10_dependent_care: Decimal = Decimal(0)
    box11_nonqualified: Decimal = Decimal(0)
    box12: dict[str, Decimal] = field(default_factory=dict)
    statutory_employee: bool = False
    retirement_plan: bool = False
    third_party_sick_pay: bool = False
    box14b_tipped_occupation: str = ""
    states: list[StateWages] = field(default_factory=list)
    source_row: int | None = None   # spreadsheet row, for error messages

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def where(self) -> str:
        row = f"row {self.source_row}, " if self.source_row else ""
        return f"{row}control {self.control_number} ({self.display_name})"


@dataclass
class WageReport:
    tax_year: int
    submitter: Submitter | None
    employer: Employer
    employees: list[W2]


@dataclass
class QuarterlyWages:
    """One employee's unemployment-insurance (UI) wages for one calendar quarter.

    Quarterly UI wage reports (EFW2-style or ICESA) ask for gross wages paid in the
    quarter, the part above the state's taxable wage base ("excess"), the taxable rest,
    and whether the person was on the payroll on the 12th of each month."""
    ssn: str                    # 9 digits, no hyphens
    first_name: str
    middle_name: str
    last_name: str
    suffix: str = ""
    address: Address = field(default_factory=Address)   # filled from the W-2 sheet by SSN
    gross_wages: Decimal = Decimal(0)
    excess_wages: Decimal = Decimal(0)
    taxable_wages: Decimal = Decimal(0)
    employed_12th: tuple[bool, bool, bool] = (False, False, False)
    control_number: str = ""
    source_row: int | None = None

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def where(self) -> str:
        row = f"row {self.source_row}, " if self.source_row else ""
        return f"{row}control {self.control_number} ({self.display_name})"


@dataclass
class QuarterlyReport:
    """One employer's UI wage report for one state and quarter."""
    tax_year: int
    quarter: int                # 1-4
    state: str                  # postal code of the UI agency's state
    employer: Employer          # employer.ui_accounts[state] holds the UI account number
    employees: list[QuarterlyWages]
    submitter: Submitter | None = None

    @property
    def employed_12th_counts(self) -> tuple[int, int, int]:
        """People on the payroll on the 12th of month 1, 2 and 3 of the quarter."""
        return tuple(sum(e.employed_12th[m] for e in self.employees) for m in range(3))  # type: ignore[return-value]
