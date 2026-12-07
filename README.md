# Tax-Filing-Agent

Turns a spreadsheet of employee W-2 data into the fixed-width text files that state
wage-reporting portals accept (EFW2 and ICESA), then reads the file back to
prove it says exactly what the spreadsheet says.

It runs entirely on your own computer. Payroll files are full of Social Security
numbers, and many employers' privacy agreements forbid uploading them to a cloud AI
service. So the part that touches SSNs is plain Python with no network access. The one
step that uses AI, working out which column of a messy spreadsheet holds which W-2 box,
sends the model column headers and the *shape* of the values (`###-##-####`, `Aa`,
`#.##`), never a value, and a guard inside the HTTP client checks every request byte
against the workbook before it can leave. See
[AI column mapping and the privacy boundary](#ai-column-mapping-and-the-privacy-boundary)
and [SECURITY.md](SECURITY.md).

> All data in this repository is synthetic. The SSNs are random numbers attached to
> made-up people at a made-up company.

## Try the demo (about two minutes)

A small screen in your browser walks through the whole job: pick a spreadsheet, see
which column the agent thinks holds each W-2 box, fix anything it was unsure about,
choose the state file, and download it after it has been checked. No API key is
needed. It runs on your own computer, and nothing is sent anywhere.

```bash
git clone https://github.com/mligamari/Tax-Filing-Agent.git
cd Tax-Filing-Agent
python -m pip install -e .
python -m taxfiling demo           # opens http://127.0.0.1:8765/ in your browser; Ctrl+C stops it
```

What to try:

1. Click **Messy payroll export**. Its headers look like a real payroll system's
   ("Fed W/H", "SS Wgs", "St", "Work State").
2. Click **Propose a mapping**. The offline rules match 21 of the 23 required fields and leave
   two highlighted, because two columns could each be the employee's state. Pick
   **St** for `state` and **Work State** for `box15_state`.
3. Choose **Virginia annual W-2 file** and click **Make the file and check it**. The
   program writes the file, reads it back field by field and compares all 50 employees
   with the spreadsheet. The file is offered for download only if every field matches.
4. Open **What the AI would see** to read the exact message a model would get: column
   headers and value shapes like `###-##-####`, never a value. The **Audit log** shows
   what left the computer (with the offline rules, nothing).

The tidy Virginia sample also makes the quarterly unemployment-insurance file, in EFW2 or
ICESA format, for the
Virginia Employment Commission (marked provisional, see below). To use Claude instead
of the offline rules, install `".[ai]"` and start the demo from a terminal where
`ANTHROPIC_API_KEY` is set; the screen shows the exact message before you press Send.

![Column mapping step, with two fields left for the person to choose](docs/demo-mapping.png)

![Checked file: round-trip check passed, totals, masked preview and download](docs/demo-result.png)

## What works today

**Virginia W-2 annual file** (Virginia Tax, Web Upload, EFW2 format) for tax year 2025,
the default, and tax year 2026:

```text
$ python -m taxfiling w2 --state VA \
      --input examples/va_2025/w2_2025_va_synthetic.xlsx \
      --submitter examples/va_2025/submitter.json

Read 50 employees for Blue Ridge Precision Components Inc from examples/va_2025/w2_2025_va_synthetic.xlsx
Input notes: 0 error(s), 5 warning(s)
  WARNING: row 24, control 00023 (Thomas St. Clair): RW Employee Last Name: punctuation removed, 'St. Clair' written as 'ST CLAIR'
  WARNING: row 33, control 00032 (William O'Brien): RW Employee Last Name: punctuation removed, 'O'Brien' written as 'OBRIEN'
  WARNING: row 39, control 00038 (Jamal Sullivan): RW Delivery Address: '5361 Jefferson Davis Hwy' is longer than 22 characters; written as '5361 JEFFERSON DAVIS H'
  WARNING: row 47, control 00046 (Megan Batista-Cruz): RW Employee Last Name: punctuation removed, 'Batista-Cruz' written as 'BATISTACRUZ'
  WARNING: row 50, control 00049 (Marcus Smith): RW Delivery Address: '7038 Jefferson Davis Hwy' is longer than 22 characters; written as '7038 JEFFERSON DAVIS H'
Wrote W2 REPORT 2025.txt (54,482 bytes) for Virginia (Virginia Department of Taxation (Virginia Tax), Web Upload, W-2 text file)
Round-trip check: PASSED
  Records: RA 1, RE 1, RW 50, RO 1, RS 50, RT 1, RU 1, RF 1
  Compared with source: 50 employees, 1671 fields
  Box 1 wages               3,402,766.49
  Box 2 federal tax           314,718.98
  Box 3 SS wages            3,339,730.48
  Box 5 Medicare wages      3,588,144.72
  State wages (RS)          3,402,766.49
  State tax (RS)              140,869.55
  0 error(s), 4 warning(s)
    WARNING: row 39, control 00038 (Jamal Sullivan): RW street address shortened to fit: '5361 JEFFERSON DAVIS HWY' written as '5361 JEFFERSON DAVIS H'
    ...
```

Punctuation is removed from employee names (O'Brien becomes OBRIEN), as state wage
files expect; a state profile can keep it with `"keep_name_punctuation": true`. The
checker finds the two shortened streets on its own, by comparing the file with the
spreadsheet; it does not take the writer's word for anything.

The written file is committed at
[`examples/va_2025/output/W2 REPORT 2025.txt`](examples/va_2025/output/W2%20REPORT%202025.txt).
To read it field by field (SSNs masked):

```text
$ python -m taxfiling show "examples/va_2025/output/W2 REPORT 2025.txt" --record RS --limit 1
--- line 4: RS (512 characters)
      3-4   State Code                                              51
     10-18  Social Security Number (SSN)                            ***-**-5232
     19-33  Employee First Name                                     LAUREN
     34-48  Employee Middle Name or Initial                         R
     49-68  Employee Last Name                                      RAMIREZ
     95-116 Delivery Address                                        9142 MONUMENT AVE
    117-138 City                                                    COLONIAL HEIGHTS
    139-140 State Abbreviation                                      VA
    141-145 ZIP Code                                                23834
    248-267 State Employer Account Number                           30543187620F001
    274-275 State Code                                              51
    276-286 State Taxable Wages                                     82,297.12
    287-297 State Income Tax Withheld                               3,361.38

$ python -m taxfiling show "examples/va_2025/output/W2 REPORT 2025.txt" --record RO
--- line 26: RO (512 characters)
     56-66  Qualified Adoption Expenses (Code T)                    9,850.00
```

The file is a complete SSA EFW2 file, not just the records Virginia reads. RO and RU
records are written only when an employee has an amount that belongs in them, as SSA
requires: in this example, one employee's adoption benefits (Box 12 code T).

For 2026, add `--year 2026` and use [`examples/va_2026/`](examples/va_2026/). Six of its
employees have qualified overtime (Box 12 code TT, new on the 2026 Form W-2), so that
file has six RO records. The new Box 14b tipped-occupation codes go in RW from 2026; a
2025 file has no place for them, so they are reported instead.

**Virginia quarterly unemployment-insurance (UI) wage file** (Virginia Employment
Commission, VEC). Employers report each employee's wages to VEC every quarter (Forms FC-20
and FC-21); VEC's unemployment tax is based on them. VEC accepts EFW2, ICESA, Excel and
delimited files through VEC Web Upload. This file follows VEC's own EFW2 sample file
(form type "FC-20 EFW2/MMREF"), which VEC sent on request, record for record:

```text
$ python -m taxfiling ui --state VA --quarter 2 \
      --input examples/va_2025/w2_2025_va_synthetic.xlsx \
      --submitter examples/va_2025/submitter.json

Read 46 employees with 2025 Q2 wages for Blue Ridge Precision Components Inc from examples/va_2025/w2_2025_va_synthetic.xlsx
...
Wrote VEC UI 2025 Q2.txt (25,650 bytes) for Virginia (Virginia Employment Commission (VEC))
Employees on the payroll on the 12th of each month: 43, 45, 44 (in the RT record)
Round-trip check: PASSED
  Records: RA 1, RE 1, RS 46, RT 1, RF 1
  Compared with source: 46 employees, 143 fields
  UI total wages              843,341.27
  UI excess wages             816,394.52
  UI taxable wages             26,946.75
```

* **RS**, one per employee (SSA's layout): the quarter (positions 197-202, e.g. `062025`),
  the employee's total wages for the quarter (203-213) and the 10-digit VEC account number,
  zero-filled to 20 digits (248-267). Like VEC's sample, it leaves every other amount blank.
* **RT** is VEC's own totals record, not SSA's: the number of employees, total wages,
  wages above the $8,000 wage base, taxable wages, and the number of employees on the
  payroll on the 12th of each month, the totals Form FC-20 asks for.
* Records end with LF (not CR/LF), as in VEC's sample. There are no RW records, which hold
  yearly W-2 amounts.

Wages come from the workbook's Quarterly Wages sheet; the employer and each employee's
address come from the W-2 sheet, matched by SSN. `check-ui` re-reads a file on its own and
compares it with the workbook, the same way `check` does for W-2 files, and a test checks
that our file has numbers in exactly the positions where VEC's sample has them
([`tests/data/`](tests/data/) holds VEC's samples).

**Still to confirm with a test upload.** VEC's sample is a template of zeros with no field
names. Where each RT total goes is inferred from the sample's field sizes and Form FC-20,
and one two-digit RT field (positions 11-12, `00` in the sample) is unidentified; every run
prints this. The details are in [`taxfiling/states/va.json`](taxfiling/states/va.json), so
a correction is a profile change, not new code.

**The same quarterly file in ICESA format** (VEC form type "VEC: ICESA Quarterly SUI").
ICESA is the other fixed-width format state unemployment agencies use: 275-character
records instead of EFW2's 512, with its own record types. Add `--format icesa`:

```text
$ python -m taxfiling ui --format icesa --state VA --quarter 2 \
      --input examples/va_2025/w2_2025_va_synthetic.xlsx \
      --submitter examples/va_2025/submitter.json

Read 46 employees with 2025 Q2 wages for Blue Ridge Precision Components Inc from examples/va_2025/w2_2025_va_synthetic.xlsx
...
Wrote VEC UI ICESA 2025 Q2.txt (14,125 bytes) for Virginia (Virginia Employment Commission (VEC))
Employees on the payroll on the 12th of each month: 43, 45, 44 (in the S, T and F records)
Round-trip check: PASSED
  Records: A 1, B 1, E 1, S 46, T 1, F 1
  Compared with source: 46 employees, 414 fields
  UI total wages              843,341.27
  UI excess wages             816,394.52
  UI taxable wages             26,946.75
```

* **A** (who sends the file) and **B** (basic information): the submitter's EIN, name and
  address.
* **E** (employer): EIN, name, address, `UTAX` and state code 51, the 10-digit VEC account
  number, and the quarter's last month.
* **S**, one per employee: SSN, name (letters only, first name up to 12), total, excess and
  taxable wages for the quarter, whether the person was on the payroll on the 12th of each
  month, and the quarter and year (`062025`).
* **T** (employer totals): the number of employees, the three wage totals, the tax rate
  (`.02500` for 2.5%), the tax due (taxable wages times the rate), and the monthly counts.
  The rate is not on a W-2, so it comes from the settings file (`employer.ui_rates`).
* **F** (final): the same counts and totals for the whole file.
* CR/LF between records and none after the last, as in VEC's ICESA sample.

VEC's ICESA sample has no field names either, but ICESA itself is a published standard, so
here every position comes from the ICESA layout as the Texas Workforce Commission and the
Alabama Department of Labor publish it, and a test checks that the layout reads VEC's sample
with every value inside a defined field. Where VEC's sample and the standard disagree (the
sample puts the employer's ZIP code in the ZIP+4 field, for example), the file follows the
standard; `python -m taxfiling layout icesa_vec --unverified` lists those fields and the
others whose meaning is inferred.

## Install and run

Requires Python 3.10 or newer.

```bash
git clone https://github.com/mligamari/Tax-Filing-Agent.git
cd Tax-Filing-Agent
python -m pip install -e ".[test]"          # add ,ai (".[test,ai]") for the Claude / local-model mapper

python -m taxfiling w2 --state VA --input examples/va_2025/w2_2025_va_synthetic.xlsx \
    --submitter examples/va_2025/submitter.json --out "W2 REPORT 2025.txt"
python -m taxfiling check "W2 REPORT 2025.txt" --state VA \
    --input examples/va_2025/w2_2025_va_synthetic.xlsx
python -m taxfiling layout --record RO       # a layout table, with the spec page of each field
python -m pytest
```

| Command | What it does |
|---|---|
| `w2` | Reads the workbook, validates it, builds the state file and runs the round-trip check on it. The file is saved only if there are no errors and the check passes. |
| `check` | Checks any file against the layout and state rules. With `--input` it also compares every employee and amount with the source. |
| `show` | Prints a file field by field with positions. SSNs are masked unless `--show-ssn` is given. Add `--state VA --report ui_quarterly` to read VEC's own RT record, or `--report ui_quarterly_icesa` for an ICESA file. |
| `ui` | Writes a quarterly unemployment-insurance wage file for one quarter (`--quarter 1`-`4`) and runs its round-trip check: EFW2 by default, ICESA with `--format icesa`. Virginia's are provisional (see above). |
| `check-ui` | Checks a quarterly UI file; with `--input`, also compares every employee and amount with the workbook. |
| `layout` | Lists a layout table, with the page of SSA's spec that defines each field. |
| `demo` | Opens the demo screen in your browser (see [Try the demo](#try-the-demo-about-two-minutes)). `--port` changes the port, `--no-browser` skips opening a window. |
| `map` | Proposes a column mapping for a spreadsheet laid out differently from the sample, with fixed rules (default, offline), Claude (`--ai claude`) or a model on your computer (`--ai local`). `--dry-run` prints exactly what would be sent. |

`check` and `show` read the tax year from the file and pick the matching layout. `w2`
uses the state's default year (2025 for Virginia) unless `--year` is given.

## How it works

```text
 SSA spec text ──► layout builder ──► layout table (JSON) ─────────┐
 (specs/ssa/)      (tools/)           (taxfiling/layouts/)         │
                                                                   ▼
 W-2 workbook ──► column mapping ──► W-2 model ──► validation ──► EFW2 builder ──► text file
 (.xlsx)          (header → box)     (Decimal      (SSN, EIN,     (which value        │
                                      amounts)      SSA rules)     goes where)        │
                                                                                      │
             round-trip checker ◄── file parsed back with the layout table alone ◄────┘
             (record order, every field, RT/RU/RF totals, state rules,
              every employee and amount compared with the source)
```

* **Layouts are data, not code.** Every record's field positions, types and padding
  live in [`taxfiling/layouts/efw2_ty2025.json`](taxfiling/layouts/efw2_ty2025.json)
  (and `efw2_ty2026.json`), generated from SSA's own spec text as described below. A
  new tax year or a new format (ICESA) is a new table; the encoder in
  [`taxfiling/layout.py`](taxfiling/layout.py) knows nothing about EFW2.
* **States are data too.** [`taxfiling/states/va.json`](taxfiling/states/va.json)
  holds Virginia's rules: state code 51, the account number format, one RS record per
  employee, the fields Virginia requires, CR/LF between records but not after the last
  one, and the file name the state recommends. Employees with no Virginia wages are
  left out of the Virginia file, with a note naming each one.
* **The checker is independent of the writer.** It parses the file with the layout
  table alone and works out what each field should hold from the source data on its
  own (RW field `code_DD` must equal the Box 12 DD amount; RT and RU totals must equal
  the sums of the RW and RO records). A mapping mistake in the writer shows up as a
  mismatch instead of being repeated. The tests damage a good file in more than twenty
  ways and confirm each one is caught.
* **SSA's reject rules are checked before writing.** Social Security wages over the
  year's wage base ($176,100 for 2025, $184,500 for 2026), Social Security tax over its
  maximum, Medicare wages below Social Security wages plus tips, and tax withheld with
  no matching wages are errors, and no file is written.
* **Nothing is silently dropped or cut.** A name too long for its field is an error.
  An apartment number that does not fit moves to the EFW2 location-address field, and
  a street that still does not fit is shortened with a warning that shows both
  versions. A Box 12 code that SSA's file has no field for (codes J, K, L and P in
  2025) is reported for each employee who has one, and a code that is not on that
  year's Form W-2 (TT in a 2025 file) stops the file.
* **Excel damage is caught.** SSNs and ZIP codes stored as numbers lose their leading
  zeros; the reader restores them and says so.

## Where the layouts come from

Every field position comes from SSA's own specification, Publication 42-007 (EFW2), for
[tax year 2025](https://www.ssa.gov/employer/efw/25efw2.pdf) (Version 3.3, 01/20/2026)
and [tax year 2026](https://www.ssa.gov/employer/efw/26efw2.pdf) (Version 2, 9/14/2026).
The text of both PDFs is committed in [`specs/ssa/`](specs/ssa/) with its SHA-256, and
the layout tables are generated from it rather than typed in:

1. [`tools/efw2_spec_text.py`](tools/efw2_spec_text.py) reads each record's field table
   from the text: positions, lengths, names, page numbers and each field's description.
   It also reads the chart in Appendix E that says where each Box 12 code goes.
2. [`tools/build_efw2_layout.py`](tools/build_efw2_layout.py) gives every field the key
   the program uses for it, and refuses to write the layout if
   * a record has a gap, or does not end at position 512;
   * a record's field table disagrees with the summary table SSA prints above it;
   * a spec field has no key, or a key matches no spec field;
   * the spec describes a field differently from how the program treats it (blank,
     constant, text or numeric);
   * a Box 12 key names different codes from the spec's field name (`code_DD` must be
     the field named "... (Code DD)");
   * an RT or RU total is not named "Total" plus the name of the field it adds up;
   * Appendix E puts a Box 12 code anywhere other than where the layout does.
3. [`tests/test_layout_matches_spec.py`](tests/test_layout_matches_spec.py) repeats these
   comparisons on every test run, and CI rebuilds both tables from the spec text and
   fails if they differ from the committed JSON.

`python -m taxfiling layout` prints each field with the spec page that defines it, and
`python -m taxfiling layout --unverified` lists the fields not confirmed against a
published spec. There are none.

Virginia's rules come from Virginia Tax's
[Web Upload Guide for W-2s, W-2Cs, and 1099s](https://tax.am.virginia.gov/sites/default/files/inline-files/web-upload-w2-1099-guide.pdf)
(revised 1/2025), Appendix A. Virginia reads the RE record and the RS records, and
accepts the other records without checking them.

## AI column mapping and the privacy boundary

Real payroll exports never look like the sample sheet. One system says "Social Sec #",
another "EE SSN"; one puts Box 15's state in a column called "Work State", next to a
"St" column that is the employee's home state. Working out which column is which is
the one judgment call in this pipeline, and it is the only part a language model does.
Everything that touches a Social Security number stays deterministic, local Python.

```text
 workbook (.xlsx) ─► every cell, in memory on this computer ──────────────────────┐
        │                         │                                               │
        │                  denylist: every cell value                             │
        ▼                         │                                               │
 profile: headers, types,         │                                               │
 shapes (###-##-####, Aa, #.##)   │                                               │
        │                         ▼                                               │
        ├─► CHECK 1  build_payload(): patterns + denylist on the payload          │
        │                                                                         │
        ├─► CHECK 2  inside the HTTP client, on the request about to go:          │
        │            only POST to https://api.anthropic.com/v1/messages (or       │
        │            loopback for a local model), only the SDK's own headers,     │
        │            patterns + denylist on every header and the whole body       │
        │            ──► audit log: URL, headers, exact body (never the key)      │
        ▼                                                                         │
 ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄ the only thing that leaves the machine ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄ │
 Claude (api.anthropic.com) or a local model (loopback only) or no model          │
        │  answer: {field -> column id}                                           │
        ▼                                                                         │
 CHECK 3  untrusted answer: known ids and fields only, each column's              │
          shape must fit its field, required fields present                       │
        ▼                                                                         │
 mapping JSON (header names only) ─► a person reviews it                          │
        ▼                                                                         ▼
 `taxfiling w2 --mapping ...`: reader + writer + round-trip checker on the full rows
```

### What leaves the machine, and what does not

| Sent to the model | Never sent |
|---|---|
| Column headers and sheet names, unless they look like data (then withheld) | Any cell value below the header row, whole or in part |
| Cell types per column (`text`, `integer`, `decimal`, `date`) and fill counts | SSNs, names, addresses, ZIP codes, EINs, state account numbers, amounts |
| Up to three value *shapes* per column: letters collapsed to `A`/`a`/`Aa`, digits to `#` | The last four digits of an SSN (shapes have no digits at all) |
| Labels like `us_state_code` when *every* value is in a public list | The values behind those labels |
| The fixed instructions and the W-2 field list | Anything from the workbook in the URL or an HTTP header |
| The SDK's own HTTP headers: SDK and Python versions, operating system, CPU type, and your API key to authenticate | Your API key in the audit log (a placeholder stands in for it) |

This is the actual text sent for four columns of the messy example
([`examples/va_2025_messy/`](examples/va_2025_messy/)):

```text
{"id": "S1.C06", "column": "F", "header": "Social Sec #", "filled": "50 of 51", "types": {"integer": 50}, "shapes": ["#"]},
{"id": "S1.C09", "column": "I", "header": "St", "filled": "50 of 51", "types": {"text": 50}, "shapes": ["A"], "all_values_are": ["us_state_code"]},
{"id": "S1.C13", "column": "M", "header": "Fed Wages", "filled": "50 of 51", "types": {"text": 50}, "shapes": ["$#,###.##", "$#,###.#", "$#,###"]},
{"id": "S1.C35", "column": "AI", "header": "State Acct #", "filled": "50 of 51", "types": {"text": 50}, "shapes": ["##-#########A-###"]},
```

A name shape is `Aa` whatever its length; an amount shape shows its format (`#.##`,
`$#,###.##`), never its size. `python -m taxfiling map --input FILE --dry-run` prints the
whole payload, so you can read every byte before deciding to send it.

### How the boundary is enforced

The rule is enforced by code that does not trust the code before it:

1. **Shapes by construction.** The profiler ([`mapper/profile.py`](taxfiling/mapper/profile.py))
   never copies a cell value into its output, only its shape: ASCII punctuation is the only
   character of a value that can appear in one.
2. **Check 1, on the payload.** [`build_payload()`](taxfiling/mapper/boundary.py) is the only
   way to make an `OutboundPayload` (the constructor refuses to run without it), and it
   checks every string against the workbook itself: nothing shaped like an SSN, no run of
   5+ digits, no e-mail or phone number, no string equal to a cell value, no cell value of
   two or more words anywhere in it (a full name in a header), no cell value that mixes
   letters and 4+ digits (a street address), no 4-digit number that is the end of a
   9-digit cell. A header or sheet name that fails is withheld before this point.
3. **Check 2, on the wire.** The model providers ([`mapper/providers.py`](taxfiling/mapper/providers.py))
   install a request hook in the HTTP client. After the SDK has built the request, and
   before any byte is sent, the hook checks all of it, not only the body:
   * **where it goes:** only `POST https://api.anthropic.com/v1/messages` for Claude (a
     local model: the same path on `localhost`, `127.0.0.1` or `::1`), with no query
     string and no user name in the URL;
   * **the headers:** only the ones the SDK itself sends (its version, your operating
     system and Python version, timeouts, the API version). `Host` and `Content-Length`
     must match the request, and every other name and value gets the checks from check 1
     (all but the last-4 comparison, since the API version header is a date). The only
     values not compared are the ones from your Anthropic login: the API key and, with
     an `ant auth login` profile, your workspace ID;
   * **the body:** the checks from check 1 on every string and number, including each
     column header inside the user message, which travels as JSON inside a string.

   A failure stops the request; nothing is retried. Setting `ANTHROPIC_BASE_URL` cannot
   redirect it.
4. **Audit log of exactly what was sent.** Only after check 2 passes is the request
   written to `mapping-audit.jsonl`: the URL, every header and the exact body with its
   SHA-256, followed by the model's answer. The API key is the one thing left out (a
   placeholder stands in for it). A blocked request is logged with its reason and host
   only, never its path, headers or body. The mapping file records the payload hash, so
   each mapping can be traced to the request that produced it.
5. **The answer is untrusted.** The answer format lists the real column ids, so the model
   can only name columns that exist; [`mapper/proposal.py`](taxfiling/mapper/proposal.py)
   checks it again locally and compares each column's shape with its field (an SSN column
   must look like `###-##-####`, a money column must hold numbers, a flag Y/N). A model that
   swaps two columns gets a warning on each, and a person reviews the table before use.
6. **The file is still checked.** The writer and the round-trip checker run on the full rows
   exactly as before, so a wrong mapping shows up as validation errors or a failed check.
7. **Consent, and no network otherwise.** Sending asks first (or needs `--yes`). The
   `anthropic` package is an optional extra imported only by the model providers; a test
   proves `w2`, `check`, `show` and `map --ai none` never load it or any HTTP library.

### Three modes

| `--ai` | Who proposes the mapping | Network |
|---|---|---|
| `none` (default) | Fixed header rules ([`mapper/heuristic.py`](taxfiling/mapper/heuristic.py)). Cautious: when two columns match, it maps neither and says so. | None |
| `claude` | Claude (`claude-opus-5-5` by default) through Anthropic's API, with structured output | `api.anthropic.com` only |
| `local` | Any model on your computer that serves the Anthropic Messages API, such as Ollama (`--model qwen3`) | Loopback only; any other address is refused |

All three get the same payload and answer in the same format, so the checks after them
do not care which one answered.

```bash
python -m taxfiling map --input examples/va_2025_messy/w2_2025_va_messy.xlsx --dry-run      # read the payload
python -m taxfiling map --input examples/va_2025_messy/w2_2025_va_messy.xlsx                # no model
export ANTHROPIC_API_KEY=...                                                                  # or `ant auth login`
python -m taxfiling map --input examples/va_2025_messy/w2_2025_va_messy.xlsx --ai claude    # asks before sending
python -m taxfiling w2 --state VA --input examples/va_2025_messy/w2_2025_va_messy.xlsx \
    --submitter examples/va_2025/submitter.json --mapping w2_2025_va_messy.mapping.json
```

On the messy example, the fixed rules map 31 of the sheet's 33 W-2 fields and all four Box 12 pairs, and stop at "St"
versus "Work State", which only context can settle:

```text
Required fields not mapped: state, box15_state
  note: state: columns S1.C09, S1.C34 all match; left unmapped for you to choose
```

[`w2_2025_va_messy.mapping.json`](examples/va_2025_messy/w2_2025_va_messy.mapping.json) is
that proposal with the two lines added by hand. The messy workbook holds the same people
and amounts as the standard 2025 example, so the file it produces is byte-for-byte the
committed `W2 REPORT 2025.txt`; the tests and CI check that, and check that a model's
correct answer gives the same result.

### Tests that hold the boundary in place

* [`tests/test_mapper_boundary.py`](tests/test_mapper_boundary.py): for all three example
  workbooks, no SSN (dashed or not), last four of an SSN, name, street, city, ZIP, EIN, state
  account number or amount appears in the payload, and it has no run of 5+ digits. With
  shape masking switched off, or a bug that copies a value into the profile, the payload is
  refused, and the error message itself quotes no data. Headers holding a name (alone or
  inside a longer header), phone number or e-mail, and a sheet named after an SSN, are
  withheld. Each kind of data is blocked by the wire check, including in JSON keys,
  numbers and headers inside the user message. Of the HTTP headers, only the SDK's own
  pass (even when an SSN ends in the API version's year), and workbook data in any
  header's name or value is refused.
* [`tests/test_mapper_providers.py`](tests/test_mapper_providers.py) (against a mock HTTP
  transport, with sockets disabled): the request that reaches the transport is clean, and
  its URL, headers and body equal the audit log entry, except the API key, which is not in
  the log; a request built by calling the SDK directly with an SSN in it never reaches the
  transport, and neither does data put in the query string, the path, a user name in the
  URL, or a header's name or value; `ANTHROPIC_BASE_URL` and a moved client cannot change
  the host; a "local" model on another machine is refused.
* [`tests/test_mapper_proposal.py`](tests/test_mapper_proposal.py): unknown sheets, columns,
  fields, duplicates and columns from another sheet are refused; swapped columns are flagged.
* [`tests/test_mapper_end_to_end.py`](tests/test_mapper_end_to_end.py): messy workbook to
  checked Virginia file through the command line, byte-identical to the committed file, with
  no SSN in anything printed or logged.

[SECURITY.md](SECURITY.md) has the threat model: what is protected, from what, how, and
what is left over.

## Privacy and security (the rest of the pipeline)

* **No network access.** Only `map --ai claude` and `map --ai local` (and the demo's Claude
  option, which uses the same guarded client) can open a connection.
  A test runs the whole write, check and show cycle with Python's socket functions replaced
  by ones that fail, and another proves those commands never import an HTTP library.
* **SSNs stay out of everything printed.** Console output, warnings and error
  messages mask SSNs (`***-**-5232`). The same test checks that none of the 50 SSNs
  appears anywhere in the console output. Only the output file holds full SSNs,
  because the state requires them.
* **What is checked is what is saved.** The round-trip check runs on the exact bytes
  before they are written, so a file that fails its check never sits on disk under
  the name the state expects.
* **The demo screen is local only.** It listens on 127.0.0.1, answers only requests
  addressed to 127.0.0.1 or localhost, and requires a random key that is made when it
  starts and written only into its own page, so another web site open in the same browser
  cannot use it. The page may load nothing from the internet (a strict
  Content-Security-Policy), everything from the spreadsheet is shown as text, SSNs are masked
  on screen, and uploads and finished files sit in a temporary folder deleted on exit.
  Standard library only, so nothing extra to install.
* **Real data stays out of git.** `.gitignore` excludes a `private/` folder for real
  workbooks and the mapping audit log, and only synthetic data is committed.

This makes the tool much safer to run on real payroll data than pasting a
spreadsheet into a chat window. Whether that is allowed for a particular client is
still the employer's decision.

## Limitations and next steps

* **Box 11** must be split into section 457 and non-457 amounts for EFW2; the sample
  sheet has a single column, so a nonzero Box 11 stops the file.
* **One employer per file**, and Virginia only so far.
* **Not supported yet:** Puerto Rico and U.S. territory wages (their RO fields are left
  at zero), the optional employer signature PIN that 2026 adds to the RE record (left
  blank), and the state-defined RV record (Virginia defines none, so none is written).
* **The mapper** reads one row per employee with one column per box. A sheet with one row
  per Box 12 entry, or names in a single "Last, First" column, needs reshaping first.
* **The VEC quarterly files** match VEC's sample files, but the meaning of VEC's EFW2 RT
  totals fields, and of a few ICESA fields, is inferred (see above).
* **The demo** uses the synthetic submitter settings (`examples/va_<year>/submitter.json`)
  for the RA record, and makes the quarterly files only from a workbook laid out like the
  tidy sample.
* Next: more states.

Before filing for real, upload a test file through the state's portal and compare
it with SSA's free AccuWage tool. This project is a portfolio piece, not tax advice.

## Development

```bash
python -m pytest                                   # the full suite, offline
python tools/build_efw2_layout.py 2025 taxfiling/layouts/efw2_ty2025.json   # rebuild a layout
python examples/va_2025/gen_w2_2025_va.py          # regenerate a synthetic workbook
```

The tests compare each example's output with the committed file byte for byte. After a
change that is meant to alter the output, rewrite it and review the difference:

```bash
python -m taxfiling w2 --state VA --year 2025 --input examples/va_2025/w2_2025_va_synthetic.xlsx \
    --submitter examples/va_2025/submitter.json --out "examples/va_2025/output/W2 REPORT 2025.txt"
```

## Repository layout

```text
taxfiling/
  layout.py            fixed-width encoder/decoder driven by layout tables
  layouts/             layout tables (JSON) generated from SSA's spec, one per tax year
  states/              per-state rules (JSON)
  mappings/            spreadsheet column mappings (JSON)
  readers/excel.py     workbook -> W-2 model
  readers/quarterly.py workbook -> quarterly UI wages
  mapper/              column mapper: profile, privacy boundary, providers, answer checks
  validate.py          SSN, EIN, address and amount checks
  formats/efw2.py      W-2 model -> EFW2 records
  formats/efw2_quarterly.py  quarterly UI wages -> EFW2 RS records
  formats/icesa.py     quarterly UI wages -> ICESA A, B, E, S, T, F records
  check.py             round-trip checker
  check_quarterly.py   round-trip checker for quarterly UI files (EFW2)
  check_icesa.py       round-trip checker for ICESA files
  cli.py               command line
  demo/                the demo screen: app.py (pipeline), server.py (127.0.0.1 server), static/ (page)
specs/ssa/             text of SSA's EFW2 specifications for 2025 and 2026
tools/                 spec-text parser and layout builders (EFW2 from SSA's text, ICESA)
examples/va_2025/      synthetic workbook, its generator, submitter settings, output
examples/va_2026/      the same for tax year 2026
examples/va_2025_messy/ the 2025 data as a messy payroll export, its generator and mapping
docs/                  screenshots of the demo
tests/                 pytest suite
```
