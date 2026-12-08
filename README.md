# GreenRoots Allotment Management System

An object-oriented Python application for **GreenRoots Community Association**. It manages allotment
sites, plots, plot holders, allocations, maintenance charges, payments, receipts, site reports and
announcements.

* **Language:** Python 3.12+
* **Interfaces:** a menu-driven console app (`main.py`) **and** a Tkinter GUI (`main_gui.py`), both
  built on the same service layer
* **Data:** held **in memory** in Python collections (dicts, lists, sets). No database and no
  continuous file storage. JSON/CSV import and export happen only when the user chooses them.

---

## 1. Getting started

```bash
# 1. Create and activate a virtual environment (recommended)
python -m venv .venv
# Windows:   .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

# 2. Install the test runner and the optional chart library
pip install -r requirements.txt

# 3. Run the console application
python main.py

# 4. Or run the graphical interface
python main_gui.py

# 5. Run the automated tests
python -m pytest -v
```

In **VS Code**, open the project folder and use *Run and Debug*. Three launch configurations are
provided (console app, GUI, tests). The *Testing* panel also finds the pytest suite automatically.

The GUI has a **side menu** on the left (Home, Sites, Plots, Members, Allocations, Payments, Notices,
Reports) and uses a simple maroon and light-green colour scheme. Sample data is kept small (no more
than three records in any list) so every screen is easy to read.

> At start-up the console app asks for today's date (the `datetime` module is not on the permitted
> module list, see section 6) and offers to load **sample data** so every feature can be explored.
> Type `!` at any prompt to cancel the current action without making changes.

---

## 2. Requirements coverage

| Req | Feature | Where it is implemented |
|-----|---------|-------------------------|
| a | Allotment sites (unique ID, name, location, manager, plots, facilities) | `models/site.py`, `models/facility.py`, `services/site_service.py` |
| b | Plots (unique ID, size, location in site, occupancy status) | `models/plot.py`, `services/site_service.py` |
| c | Plot holders, Standard vs Concessionary members | `models/person.py`, `services/member_service.py` |
| d | Allocation create/modify/remove, no double-booking, plot limits | `models/allocation.py`, `services/allocation_service.py` |
| e | Maintenance charges with itemised, justified rules | `services/charge_calculator.py`, `models/charge.py` |
| f | Payments (one-off and instalments), simulated processing, receipts | `models/payment.py`, `models/receipt.py`, `services/billing_service.py`, `services/payment_gateway.py` |
| g | Site manager reporting | `services/report_service.py`, `ui/text_reports.py` |
| h | Site announcements | `models/announcement.py`, `services/announcement_service.py` |
| i | Maintainability and scalability | Layered architecture, `GreenRootsSystem` facade, polymorphic extension points |
| + | Overdue charges report (arrears, days overdue, contact) | `ReportService.overdue_charges`, `MaintenanceCharge.arrears_pence` |
| + | Data protection: subject access export and anonymisation | `DataExchangeService.export_subject_access`, `MemberService.anonymise_plot_holder` |
| + | Activity (audit) log of every change | `models/activity.py`, `DataStore.record`, `ReportService.activity_log` |

---

## 3. Project structure

```
greenroots-allotment/
├── main.py                     # console entry point
├── main_gui.py                 # Tkinter entry point
├── greenroots/
│   ├── config.py               # paths and app title
│   ├── exceptions.py           # custom exception hierarchy
│   ├── sample_data.py          # demo data created through the services
│   ├── models/                 # domain classes (data + their own rules)
│   │   ├── enums.py            # PlotStatus, MembershipType, PaymentMethod, ...
│   │   ├── person.py           # Person -> SiteManager / PlotHolder -> Standard / Concessionary
│   │   ├── site.py  plot.py  facility.py  announcement.py
│   │   ├── allocation.py
│   │   ├── charge.py           # MaintenanceCharge + ChargeLine
│   │   ├── payment.py          # PaymentPlan -> OneOffPlan / InstalmentPlan, Payment
│   │   ├── receipt.py
│   │   └── activity.py         # ActivityEntry for the audit log
│   ├── services/               # business rules / use cases
│   │   ├── data_store.py       # in-memory dicts, sets and indexes + SessionClock
│   │   ├── site_service.py  member_service.py  allocation_service.py
│   │   ├── charge_calculator.py  billing_service.py  payment_gateway.py
│   │   ├── announcement_service.py  report_service.py
│   │   ├── data_exchange_service.py   # optional JSON / CSV import & export
│   │   └── system.py           # GreenRootsSystem facade used by both UIs
│   ├── ui/
│   │   ├── console_io.py  menu.py  cli_app.py      # menu-driven interface
│   │   ├── gui_app.py                               # Tkinter interface (side menu, maroon and light green)
│   │   └── text_format.py  text_reports.py          # shared report layout
│   └── utils/                  # SimpleDate, money (pence), validators, IdGenerator
├── tests/                      # pytest: unit, component and application-level tests
├── samples/new_plot_holders.csv  # example file for the CSV import
└── exports/                    # default folder for user-initiated exports
```

### Layers

```
 Console UI (cli_app)     Tkinter GUI (gui_app)        <- presentation: input & display only
            \                  /
         GreenRootsSystem (facade)
   Site | Member | Allocation | Billing | Announcement | Report | DataExchange services
            |                                          <- business rules
        DataStore (dicts / sets in memory)  +  domain models
```

---

## 4. Object-oriented design

| Principle | How it is applied |
|-----------|-------------------|
| **Encapsulation** | Attributes are private (`_name`) and exposed through `@property`. Setters validate input, IDs are read-only, `Payment` is fully immutable, and collection properties return copies. |
| **Inheritance** | `Person → SiteManager / PlotHolder → StandardMember / ConcessionaryMember`; `PaymentPlan → OneOffPlan / InstalmentPlan`; `LabelledEnum` base for all enums; custom `GreenRootsError` hierarchy. |
| **Polymorphism** | `plot_discount_rate()` and `max_plots()` differ per member type, so billing and allocation never check the type. `schedule()` / `minimum_payment()` differ per payment plan. |
| **Composition** | `AllotmentSite` owns its `Plot`, `Facility` and `Announcement` objects. `MaintenanceCharge` owns its `ChargeLine` and `Payment` objects. |
| **Aggregation / association** | `AllotmentSite` → `SiteManager` (the manager exists independently). `Allocation` links `PlotHolder` ↔ `Plot`. |
| **Abstraction** | Base methods raise `NotImplementedError` (the `abc` module is not permitted). A facade hides the services from the UIs. |
| **Collections** | `dict` for O(1) lookup by ID, `set` for unique charge periods and members holding plots, `list` for ordered history. |
| **Separation of concerns** | Models → services → UI. Two different UIs reuse the same rules, which shows the layers are independent. |

### Class diagram (Mermaid, renders on GitHub)

```mermaid
classDiagram
    class Person {
        -_person_id
        -_first_name
        -_last_name
        -_email
        -_phone
        +full_name
        +role()
    }
    class SiteManager
    class PlotHolder {
        -_address
        -_registration_date
        +membership_type
        +plot_discount_rate()
        +max_plots()
    }
    class StandardMember
    class ConcessionaryMember {
        -_concession_reason
    }
    Person <|-- SiteManager
    Person <|-- PlotHolder
    PlotHolder <|-- StandardMember
    PlotHolder <|-- ConcessionaryMember

    class AllotmentSite {
        -_plots: dict
        -_facilities: dict
        -_announcements: dict
        +add_plot()
        +occupancy_rate()
    }
    class Plot {
        -_size_sqm
        -_status: PlotStatus
        +mark_occupied()
        +mark_available()
    }
    AllotmentSite "1" *-- "0..*" Plot
    AllotmentSite "1" *-- "0..*" Facility
    AllotmentSite "1" *-- "0..*" Announcement
    AllotmentSite "0..*" o-- "0..1" SiteManager

    class Allocation {
        -_start_date
        -_end_date
        +end()
        +move_to_plot()
        +transfer_to_holder()
    }
    Allocation "0..*" --> "1" PlotHolder
    Allocation "0..*" --> "1" Plot

    class MaintenanceCharge {
        -_lines: list
        -_payments: list
        +total_pence
        +outstanding_pence
        +status
        +add_payment()
    }
    class PaymentPlan {
        +schedule()
        +minimum_payment()
    }
    PaymentPlan <|-- OneOffPlan
    PaymentPlan <|-- InstalmentPlan
    MaintenanceCharge "1" *-- "1..*" ChargeLine
    MaintenanceCharge "1" *-- "0..*" Payment
    MaintenanceCharge --> "1" PaymentPlan
    MaintenanceCharge ..> Allocation : charged for
    Receipt ..> Payment : confirms
```

---

## 5. Maintenance charge rules (requirement e)

All rates are held in `ChargePolicy` and can be changed from *Settings → Update charging rates*.
New rates only apply to charges raised afterwards.

| # | Rule | Default | Justification |
|---|------|---------|---------------|
| 1 | Plot rent = size (m²) × rate | £0.40 / m² / year | Larger plots use more water and need more path and boundary upkeep |
| 2 | Part-year pro-rata | months remaining in the year, including the start month | Members who join mid-year pay only for the months they hold the plot |
| 3 | Membership discount on rent | Standard 0%, Concessionary 50% | Keeps allotments affordable for eligible members. Shared costs are not discounted |
| 4 | Shared facilities levy | £5 per facility at the site, capped at £30 | Sites with more facilities cost more to run, and the cap keeps it affordable |
| 5 | Administration & insurance fee | £10 per plot per year | Fixed cost of insurance and administering each tenancy |
| – | Payment terms | due 30 days after issue | Standard invoice terms |

**Example:** a concessionary member with a 100 m² plot at a site with 3 facilities pays
£40.00 rent − £20.00 discount + £15.00 levy + £10.00 fee = **£45.00**.

Money is stored as **integer pence** to avoid floating-point rounding errors. Instalments are split
exactly, with any leftover pence added to the first instalment.

---

## 6. Constraints from the brief and design decisions

* **Permitted modules only:** `csv, enum, json, matplotlib, os, pytest, random, tkinter, math, unittest`.
  * No `datetime` → `utils/simple_date.py` provides a validated, immutable `SimpleDate` value object,
    and a `SessionClock` holds "today" (set at start-up). Being able to set the date also makes
    overdue logic easy to test.
  * No `uuid` → `IdGenerator` makes readable sequential IDs (`PLOT-0001`).
  * No `abc` / `dataclasses` / `re` → base methods raise `NotImplementedError`, and validation is
    written by hand.
* **Payment processing is simulated** (`SimulatedPaymentGateway`): card payments over £500 are
  declined, an optional seeded random decline rate is available, and authorisation codes come from
  `random`.
* **Data protection (UK GDPR):** only the personal data needed to run a tenancy is stored.
  * *Right of access:* *Plot holders → Export a member's personal data* writes everything held about
    one member (details, allocations, charges, receipts, purposes) to a JSON file.
  * *Right to erasure vs. financial records:* a member with no charges can be deleted. A member with
    charges cannot be deleted, because the accounts must keep those records. Instead they are
    **anonymised**: name, email, phone, address and any concession reason (which can reveal health
    or income details) are replaced with placeholders. The payer name on their receipts is redacted too,
    while the amounts still add up.
  * The activity log stores IDs, not names or contact details, so it is not another copy of personal data.
  * Exports are user-initiated, and the `exports/` folder is excluded from Git so personal data is
    never committed.
* **Date rules:** payments, registrations, allocation end dates and charge issue dates cannot be later
  than the session date. Charges can be raised for next year at the latest. A business record dated
  in the future would make overdue and balance reports wrong.

---

## 7. Testing

```bash
python -m pytest -v
```

| File | Level | What it covers |
|------|-------|----------------|
| `tests/test_utils.py` | Unit | Dates, leap years, money rounding, validators, ID generation |
| `tests/test_models.py` | Class | Encapsulation, polymorphism, status transitions, payment plans, charge status |
| `tests/test_services.py` | Component | All business rules: double-booking, plot limits, charge calculation, payments, reports |
| `tests/test_data_exchange.py` | Component | JSON round-trip, rejecting invalid files, CSV import/export |
| `tests/test_rules_privacy_audit.py` | Component | Date rules, overdue report, GDPR export and anonymisation, activity log |
| `tests/test_console_app.py` | Application | Scripted end-to-end runs of the console menu, re-prompting, cancel, error display, new reports and GDPR actions |

---

## 8. Using the sample CSV import

*Import / export → Import new plot holders from CSV*, then enter `samples/new_plot_holders.csv`.
Three rows are imported and the deliberately broken fourth row is reported with its line number.

---

## 9. Version history

| Version | Changes |
|---------|---------|
| 1.3 | GUI redesign: side menu on the left, maroon and light-green colours only, fewer buttons per page, simple English labels, every window opens in the centre, no date controls in the GUI. Smaller sample data (no more than three records in any list). The 1.2 colour theme (`theme.py`) was replaced. 120 automated tests. |
| 1.2 | GUI colour theme (dark blue, teal, dark maroon, zinc): coloured header and tabs, teal action buttons, maroon buttons for destructive actions, striped tables with overdue charges in maroon, styled forms and report views. |
| 1.1 | Date rules (no future-dated payments, registrations, allocation end dates or charge issue dates; charge year limit). Overdue charges report with arrears and days overdue. UK GDPR subject access export and anonymisation of former members. Activity (audit) log, included in JSON export and import. GUI: member search, charge preview, overdue and audit reports, horizontal scrolling for wide reports. 120 automated tests. |
| 1.0 | Requirements a–i: sites, plots, plot holders, allocations, maintenance charges, payments and receipts, reports, announcements; console and Tkinter interfaces; JSON/CSV import and export; 98 automated tests. |
