## 02. Attendance capture

This section covers everything from a finger on a biometric device to a submitted **Attendance** row carrying the values payroll reads: the device registry, the ingest endpoints (bridge push, ZKTeco ADMS push, heartbeat, command tunnel), how punches become **Employee Checkin** rows (employee matching, de-duplication, IN/OUT labelling), how check-ins become **Attendance** (stock HRMS auto attendance plus our repair layer: day sync, self-heal, Attendance Fix, Repair from Check-ins), the Attendance and Leave Application hooks that decide status and the four shift-deviation fields, HR's correction tools (First IN / Last OUT and shift correction, Employee Checkin form edits, Import Punches, Late Excuse, Field Duty), the Attendance Correction Log, the heartbeat alert and the midday digest.

Boundaries. Shift Type fields, the check-in window rule, shift assignment, rotation, backdated shift changes, Shift Early Closure and how late/early minutes are *priced* belong to **03**. Overtime Sheet measurement and replacement leave for holiday work belong to **04** (this section only says when they are re-measured). Leave types, the Leave Application override and the "Give Leave" dialog belong to **05**. The Monthly Attendance BS report itself (its grid, filters and colours) belongs to **09**; this section describes only the correction dialogs it opens and the data it reads back.

All dates in this section are **AD** (Gregorian) unless marked BS. Punches, attendance dates and shift times are stored and compared in AD, in the site's time zone (Asia/Kathmandu); there is no time-zone conversion anywhere in the pipeline — a device timestamp is stored exactly as the device sent it. The only BS inputs are the Attendance Fix "Month" period (a BS year and BS month) and the "Miti" column accepted by the two Excel imports.

Notation: **[HRMS]** = standard HRMS behaviour we rely on and do not change; **[OURS]** = our customisation. Nothing in this area lives in `rdp_common_app` except the BS month calendar helpers used by Attendance Fix (BS month name list, BS→AD month range, AD→BS conversion) — see **01**.

---

### 2.1 The pipeline at a glance

```
ZKTeco / Hikvision devices, HTMS-86 (HAMS .mdb files)
        │  (on a factory LAN the ERP server cannot reach)
        ▼
K40 Bridge — Windows tray app on a site PC  ──────────────► (alternative, normally unused)
        │ HTTPS, Frappe API key of a bridge user               ZKTeco device in "ADMS" server mode
        │                                                      pushes directly to  /iclock/*
        ├─ POST receive_attendance  (batches of ≤100 punches)           │
        ├─ POST heartbeat ping      (every sync cycle)                  │
        └─ GET/POST poll_commands / report_command_result (every 30 s)  │
        ▼                                                              ▼
 assert_known_device (serial must be registered + enabled; else 403 / silently ignored)
        ▼
 process_attendance_records
   group by (device user ID, calendar date) → resolve employee (device company first,
   then the device's cross-company allow-list) → merge with the day's existing check-ins →
   drop near-duplicates → label IN, OUT, IN, … by time → insert Employee Checkin rows →
   sync_day (refresh an existing past Present/Half Day row; policy 3.4)
        ▼
 Employee Checkin  ──(HRMS hourly auto attendance, if enabled on the Shift Type)──► Attendance
        │                                                                          ▲
        ├─ nightly self-heal (days with unlinked punches, last 45 days) ───────────┤
        ├─ Attendance Fix (HR, bulk, background) ───────────────────────────────────┤
        ├─ Repair from Check-ins (HR, one day, Attendance form) ─────────────────────┤
        ├─ First IN / Last OUT / shift correction (Monthly Attendance BS), Import ──┤
        │  Punches, Employee Checkin form edits (rebuild the day) ──────────────────┤
        └─ Field Duty submit (creates Present for a day with no punch) ─────────────┘
 Attendance validate (every creator): HRMS checks + leave → holiday flag → field-duty Present →
   shift + four deviation fields → >2 h late = half day → came in on leave = half day
```

Design principles the client insisted on, which a re-implementation must keep:

1. **A device push never changes an attendance status.** It may add punches, link them, and refresh the numbers (hours, in/out, deviations) of a past Present/Half Day day. Status decisions are made only by attendance creation (HRMS auto attendance or our `reconcile_employee_day` primitive) and by the validate hooks. The single exception is policy 3.4 (came in while on leave → Half Day).
2. **A human edit of a past day's punches rebuilds the whole day** (status included), stamps the punch, and writes an audit log row.
3. **Punches are grouped by calendar day** everywhere. All shifts in use are day shifts (06–14, 09–17, 12–20). Overnight shifts are refused by the correction tools.
4. **Attendance inside a submitted salary slip is never changed** by any correction tool (the slip would silently disagree with what was paid). Payout slips (Dashain allowance, leave encashment — slips whose `custom_payout_type` is set, see **08**) do not count as "paid days"; only regular monthly slips do.
5. **Ingest never retry-storms and never half-commits**: each (employee, day) group is processed under its own savepoint.

---

### 2.2 Data model

#### 2.2.1 Biometric Device (custom doctype) [OURS]

Registry of devices allowed to send punches. A punch carries only a device user number; the device's company is what makes that number mean one person (each company's device / HTMS install numbers its users from 1).

- Not submittable. Naming: by field `device_name` (rename allowed). Title field `device_name`. Track changes on. Sort by modified desc.
- Permissions: HR Manager and System Manager — read, write, create, delete, report, export. HR User — read, report, export.
- Listed in the app's "company data to be ignored" list, so it survives "Delete Company Transactions".

| Section | Label | Fieldname | Type | Options / default | Notes |
|---|---|---|---|---|---|
| Device Information | Device Name | `device_name` | Data | — | Mandatory, unique, in list view. "Unique name for this device (e.g., Main Office Device)". |
| | Device Serial | `device_serial` | Data | — | Mandatory, unique, in list view. Hardware serial; must equal the `device_identifier` the bridge sends or the `SN` the ADMS push sends. Every endpoint matches on this. |
| | Company | `company` | Link → Company | — | Mandatory, in list view. Punches map to employees of this company first. |
| | Device IP | `device_ip` | Data | — | Optional, informational only (shown in alert mails). Blank for software sources like HTMS-86. |
| (column) | Enabled | `enabled` | Check | default 1 | Unticked → every endpoint rejects this serial. |
| | Connection Status | `connection_status` | Select | `Connected` / `Disconnected` | Written only by the hourly heartbeat job. |
| Cross-Company Attendance | Allowed Employees from Other Companies | `allowed_employees` | Table → Biometric Device Allowed Employee | — | Section help: employees from OTHER companies allowed to punch on this device; own company matched first, this list only on a miss. Empty = own company only. |
| Sync Information | Last Contact Time | `last_contact_time` | Datetime | — | Read-only. Stamped by the bridge's heartbeat ping every cycle, even with no punches. Heartbeat alerting reads this. |
| | Last Sync Time | `last_sync_time` | Datetime | — | Read-only. Stamped whenever an ingest call for this serial finishes (even if 0 punches were stored — see 2.4.1 step 5). |
| | Total Synced | `total_synced` | Int | default 0 | Read-only. Running total of punches reported as synced. |
| Punch Handling | Duplicate Threshold (seconds) | `duplicate_threshold_seconds` | Int | default 60 | De-duplication window; 0 = exact-timestamp de-duplication only. |
| Heartbeat Alerting | Alert Threshold (minutes) | `alert_threshold_minutes` | Int | default 120 | Device counts as disconnected after this many minutes without contact. 0/blank is treated as 120. |
| | Alert Recipients | `alert_recipients` | Table → Biometric Device Alert Recipient | — | Down/recovered emails. Empty = no heartbeat alerting for this device (and its Connection Status is never updated). Also receive the daily digest. |
| Daily Attendance Digest | Digest Recipients | `digest_recipients` | Table → Biometric Device Alert Recipient (same child doctype) | — | Receive the 13:10 digest together with the Alert Recipients; pooled per company. Both lists empty for all of a company's devices = no digest for that company. |
| Notes | Notes | `notes` | Text Editor | — | Free text. |

**Child: Biometric Device Alert Recipient** (table, used by both recipient lists; distinguished by parent field `alert_recipients` / `digest_recipients`)

| Label | Fieldname | Type | Notes |
|---|---|---|---|
| Email | `email` | Data (options Email) | Mandatory, in list view |
| Name (optional) | `recipient_name` | Data | In list view; not used by code |

**Child: Biometric Device Allowed Employee**

| Label | Fieldname | Type | Notes |
|---|---|---|---|
| Employee | `employee` | Link → Employee | Mandatory |
| Employee Name | `employee_name` | Data | Read-only, fetched from employee |
| Company | `company` | Link → Company | Read-only, fetched from employee |
| Device User ID | `device_user_id` | Data | The user ID this visitor is enrolled under ON THIS DEVICE. Blank = use the employee's own Attendance Device ID. Set it only when that ID is already taken by an employee of the device's own company. |

**Validation on save (Biometric Device `validate`)** — keeps the allow-list unambiguous. For each row in order (rows whose employee does not exist are skipped):

1. Same employee twice → "Row N: {employee} is listed more than once." (title *Duplicate Employee*).
2. Employee belongs to the device's own company → refused: they already match without the list; "Set their Attendance Device ID on the Employee record instead." (title *Same Company*).
3. Effective ID = row's Device User ID, else the employee's Attendance Device ID (trimmed). None → refused: a punch could never match them (title *No Device User ID*).
4. Shadowing: if an employee of the device's own company already has that Attendance Device ID → refused, naming that employee: their punches would win the first lookup and the visitor would never be recognised; "Enrol {visitor} under a different ID on this device and enter it as Device User ID." (title *Device User ID Shadowed*).
5. Two rows claiming the same effective ID → refused (title *Duplicate Device User ID*).

**Form button** [OURS]: on a saved device, a primary button **Force Bridge Sync**. If Device Serial is empty it says bridges identify themselves by serial and stops. Otherwise it confirms ("Queue a Force-Sync command for the bridge serving '{device}'? The bridge will pick it up on its next poll (~30 seconds)."), calls the desk endpoint `enqueue_command(device, "force_sync")`, shows an alert "Queued BDC-00012 — waiting for bridge…", then polls the command row every 3 seconds up to 30 times (~90 s). On Done/Failed it shows a dialog with command name, status, bridge poll count, completed-at and the result text (green for Done, red for Failed). After 90 s still pending: orange message "the bridge may be offline; open the Biometric Device Command record".

#### 2.2.2 Biometric Device Command (custom doctype) [OURS]

A queue the ERP uses to ask the bridge to do something, because the server cannot reach the devices.

- Not submittable. Naming `BDC-.#####` (BDC-00001…). Sort by `requested_at` desc. Track changes.
- Permissions: HR Manager, System Manager — read/write/create/delete/report/export; HR User — read/report/export.

| Section | Label | Fieldname | Type | Options / default | Notes |
|---|---|---|---|---|---|
| | Device | `device` | Link → Biometric Device | — | Mandatory, in list view |
| | Command Type | `command_type` | Select | `force_sync` / `test_connection` | Mandatory |
| (column) | Status | `status` | Select | `Pending` / `Running` / `Done` / `Failed`, default Pending | Read-only |
| | Requested By | `requested_by` | Link → User | — | Read-only; set on insert to the session user if empty |
| | Requested At | `requested_at` | Datetime | — | Read-only; set on insert to now if empty |
| Execution | Started At | `started_at` | Datetime | — | Read-only; set when a bridge claims it |
| | Completed At | `completed_at` | Datetime | — | Read-only |
| (column) | Bridge Poll Count | `attempts` | Int | default 0 | Read-only; +1 each time a bridge claims it |
| Payload | Payload (JSON) | `payload` | Long Text | — | Optional JSON arguments |
| Result | Result | `result` | Long Text | — | Read-only; text the bridge reports |

Validate: status must be one of the four values. There is **no timeout or reaper**: a command a bridge claimed (Running) and never reported stays Running forever. Only `force_sync` has a desk button; `test_connection` can only be queued through the endpoint.

#### 2.2.3 Employee Checkin — standard fields we rely on, plus our custom fields

Standard [HRMS] fields used: `employee`, `employee_name`, `time` (Datetime), `log_type` (IN/OUT), `device_id` (we store the device **serial** here), `shift`, `shift_start`, `shift_end`, `shift_actual_start`, `shift_actual_end` (filled by HRMS's shift fetch), `attendance` (link to the Attendance the punch was used for), `skip_auto_attendance` (HRMS's "do not process" flag — HRMS sets it permanently when attendance creation fails; our repair paths clear it).

Custom fields [OURS]:

| Label | Fieldname | Type | Placement | Properties | Written by / read by |
|---|---|---|---|---|---|
| Company | `custom_company` | Link → Company | after `employee_name` | read-only, fetch from `employee.company`, in list view, in standard filter | Set explicitly by ingest and by fetch on any other creation path. Existing rows were back-filled from the employee's current company. Used for company filtering in lists. |
| HR Correction | `custom_correction_section` | Section Break | after `shift_actual_end` | collapsible, shown only when `custom_time_edited` is ticked | — |
| Corrected by HR | `custom_time_edited` | Check | in that section | read-only, in standard filter. "Time set by hand from Monthly Attendance BS, not read from the device" | Stamped by every hand correction (2.11). Read by the report highlight. |
| Device Time | `custom_original_time` | Datetime | | read-only. "What the device recorded. Blank when the punch was added by hand" | Kept from the FIRST correction; never overwritten by later ones. |
| Reason | `custom_edit_reason` | Small Text | | read-only | |
| (column break) | `custom_correction_column` | Column Break | | | |
| Corrected By | `custom_edited_by` | Link → User | | read-only | |
| Corrected On | `custom_edited_on` | Datetime | | read-only | |

Why the stamps live on the punch and not on the Attendance: a corrected day's attendance is deleted and rebuilt, and may be rebuilt again by self-heal or a backdated shift change; the punches survive.

#### 2.2.4 Employee — Attendance Device ID made company-scoped [OURS]

- Property change: `Employee.attendance_device_id` **unique = 0** (stock ERPNext has it globally unique). The unique DB index is replaced by a plain index. Reason: one device per company and every device numbers users from 1, so the same work number legitimately repeats across companies.
- Employee `validate` hook (runs alongside other Employee validate hooks): if `attendance_device_id` (trimmed) and `company` are both set and another Employee **in the same company** has the same ID → error *Duplicate Attendance Device ID*: "Attendance Device ID {id} is already used by {name} ({employee}) in company {company}. It must be unique within a company so biometric punches map to the right person."
- Note: stock HRMS's own field-based check-in API (matching on device ID alone, company-blind) is not used; all ingest goes through our company-aware code.

#### 2.2.5 Attendance — custom fields used in this area

| Label | Fieldname | Type | Placement | Properties | Meaning |
|---|---|---|---|---|---|
| Worked on Holiday | `custom_worked_on_holiday` | Check | after `status` | read-only | Ticked by the validate hook when the date is a holiday on the employee's holiday list (else the company default list). Owned by **04** (holiday work); listed here because it gates the late rule. |
| Shift Deviation | `custom_shift_deviation_section` | Section Break | after `modify_half_day_status` | | |
| Late Entry | `custom_late_entry` | Duration (seconds) | | read-only. "How late the employee punched in after shift start" | Whole minutes, seconds dropped, stored as seconds |
| Early Entry | `custom_early_entry` | Duration | | read-only | |
| (column) | `custom_col_break_deviation` | Column Break | | | |
| Early Exit | `custom_early_exit` | Duration | | read-only | |
| Late Exit | `custom_late_exit` | Duration | | read-only | Basis for overtime outside the shift (**04**) |
| Late Excused | `custom_late_excused` | Check | after `custom_late_exit` | **Allow on Submit**. "Lateness stays recorded, but is not fined and does not make a half day" | HR waiver for one day |
| Reason for Excusing | `custom_late_excuse_reason` | Small Text | after `custom_late_excused` | depends on and mandatory when Late Excused; **Allow on Submit** | |

Other Attendance custom fields (`custom_ot_eligibility`, `custom_attendance_allowances`, `custom_source`, a `posting_date` where present) belong to **07**. If an Attendance `posting_date` field exists on the site, our creators fill it with the attendance date when empty.

#### 2.2.6 Shift Assignment — correction stamps [OURS]

Created for the shift-correction path of 2.11. Section "Shift Correction" (collapsible) with, all read-only: **Corrected from Monthly Attendance** `custom_shift_corrected` (Check), **Shift Before** `custom_corrected_from_shift` (Data — the shift name(s) the days held before, comma-separated), **Reason** `custom_shift_correction_reason` (Small Text), column break, **Corrected By** `custom_shift_corrected_by` (Link User), **Corrected On** `custom_shift_corrected_on` (Datetime). The report's amber Shift cell reads these.

#### 2.2.7 Attendance Fix (custom doctype) [OURS]

Bulk repair tool for a company and a period, run in a background worker on submit.

- **Submittable.** Naming series field `naming_series`, single option `AF-.YYYY.-` (AF-2026-00001). Track changes.
- Permissions: HR Manager, System Manager — full incl. submit/cancel/amend; HR User — read/report/export.

| Section | Label | Fieldname | Type | Options / default | Notes |
|---|---|---|---|---|---|
| | Series | `naming_series` | Select | `AF-.YYYY.-` | Mandatory |
| | Shift Type | `shift_type` | Link → Shift Type | — | Optional. Blank = everyone in the company, each day computed against the shift that day's punches carry, else their Default Shift. Set = only people assigned to this shift, all days computed against it. |
| | Company | `company` | Link → Company | — | Mandatory |
| | Repair Scope | `repair_scope` | Select | `All Employees` / `Selected Employees`, default All Employees | Mandatory. A legacy value `All Employees in Shift` is silently converted to `All Employees` on save. |
| (column) | Period | `period` | Select | `Month` / `Date Range`, default Month | Mandatory |
| | BS Year | `bs_year` | Int | — | Shown and mandatory when Period = Month; non-negative |
| | BS Month | `bs_month` | Select | blank, Baisakh, Jestha, Ashadh, Shrawan, Bhadra, Ashwin, Kartik, Mangsir, Poush, Magh, Falgun, Chaitra | Shown and mandatory when Period = Month |
| | From Date | `from_date` | Date (AD) | — | Mandatory when Date Range; read-only when Month (computed); in list view |
| | To Date | `to_date` | Date (AD) | — | Same |
| Who to Repair | Employees | `employees` | Table → Attendance Fix Employee | — | Shown and mandatory when scope = Selected Employees |
| | Devices (optional) | `devices` | Table MultiSelect → Attendance Fix Device | — | Limit to employees who have punches from these devices in the period. Picker shows enabled devices only. |
| Status | Status | `status` | Select | `Pending` / `Queued` / `Running` / `Fixed` / `Failed`, default Pending | Read-only, in list view |
| | Progress % | `progress_percentage` | Int | 0 | Read-only |
| | Current Step | `progress_message` | Data | — | Read-only |
| Summary | Employees Processed | `employees_processed` | Int | 0 | Read-only |
| | Stale Absent Rows Deleted | `absent_rows_deleted` | Int | 0 | Read-only |
| (column) | Attendance Created/Updated | `attendance_created_or_updated` | Int | 0 | Read-only |
| | Checkins Relinked | `checkins_relinked` | Int | 0 | Read-only |
| Log | Per-Day Log | `log` | Long Text | — | Read-only; last 500 lines kept |
| | Amended From | `amended_from` | Link → Attendance Fix | — | Standard |

**Child: Attendance Fix Employee** — Employee (Link, mandatory), Name `employee_name` (fetched, read-only), Department `department` (fetched, read-only), Company `company` (fetched, read-only). Employee picker: Active employees of the chosen company.

**Child: Attendance Fix Device** — Device `device` (Link → Biometric Device, mandatory).

Behaviour in 2.7.4.

#### 2.2.8 Attendance Correction Log (custom doctype) [OURS]

One immutable row per hand correction of a day's attendance, written in the same transaction as the correction.

- Not submittable. Naming `ACL-.#####`. Title field `employee_name`. Sort by `done_on` desc. **No "New"** (in_create: entries are only created by code). Track changes off.
- Permissions: System Manager — read, report, export, **delete**; HR Manager and HR User — read, report, export. Nobody has write.
- Validate: any save of an existing entry is refused ("A correction log entry cannot be changed.") except during a patch.

| Section | Label | Fieldname | Type | Options | Notes |
|---|---|---|---|---|---|
| | Employee | `employee` | Link → Employee | | read-only, list view, standard filter, indexed |
| | Employee Name | `employee_name` | Data | | read-only, list view |
| | Company | `company` | Link → Company | | read-only, standard filter |
| (column) | Attendance Date | `attendance_date` | Date | | read-only, list view, standard filter, indexed |
| | Correction | `correction_type` | Select | `Punch Time Edited`, `Punch Added`, `Punch Deleted`, `Shift Changed`, `Re-marked`, `Replacement Leave`, `Leave Given` | read-only, list view, standard filter |
| | Made From | `source` | Select | `Monthly Attendance BS`, `Employee Checkin Form` | read-only, standard filter |
| Change | Before | `old_value` | Data | | read-only, list view |
| (column) | After | `new_value` | Data | | read-only, list view |
| | Reason | `reason` | Small Text | | read-only |
| Done By | User | `done_by` | Link → User | | read-only, standard filter |
| | Name | `done_by_name` | Data | | read-only (user's full name) |
| (column) | On | `done_on` | Datetime | | read-only, list view |
| Records | Attendance | `attendance` | **Data** | | Names as they were at the time — a correction rebuilds attendance, so an old entry may name a row that no longer exists (hence Data, not Link) |
| | Employee Checkin | `employee_checkin` | Data | | |
| (column) | Shift Assignment | `shift_assignment` | Data | | |
| | Leave Application | `leave_application` | Data | | |

List view indicator colour by Correction: Punch Time Edited orange, Punch Added blue, Punch Deleted red, Shift Changed purple, Re-marked gray, Replacement Leave green, Leave Given cyan; clicking the indicator filters by that type.

`Replacement Leave` entries are written when a correction grants/tops up/takes back replacement leave (**04**); `Leave Given` by the Give Leave dialog (**05**). A one-off back-fill created one entry per already-stamped punch (Punch Time Edited if it had a device time, else Punch Added) and per stamped Shift Assignment, skipping any already logged.

#### 2.2.9 Field Duty (custom doctype) [OURS]

Who was away from the office on official work, which day, from when to when, where. Those hours count as time at work.

- **Submittable.** Naming `FD-#####` (format expression `FD-{#####}`). Title field `reason`. Track changes.
- Permissions: HR Manager, System Manager — full incl. submit/cancel/amend; HR User — read/report/export.

| Section | Label | Fieldname | Type | Notes |
|---|---|---|---|---|
| | Company | `company` | Link → Company | Mandatory, list view, standard filter |
| (column) | Reason | `reason` | Small Text | Mandatory. "What the work was, for the whole sheet. A row's own Purpose says more." |
| Who, When | Rows | `rows` | Table → Field Duty Row | Mandatory |
| Result (shown once submitted/cancelled) | Attendance Rows Updated | `attendance_updated` | Int | Read-only, no copy |
| | Amended From | `amended_from` | Link → Field Duty | Standard |

**Child: Field Duty Row**

| Label | Fieldname | Type | Notes |
|---|---|---|---|
| Employee | `employee` | Link → Employee | Mandatory |
| Name | `employee_name` | Data | Fetched, read-only |
| Date | `duty_date` | Date (AD) | Mandatory |
| From | `from_time` | Time | Mandatory. "When they left for the work (or started it, if they went straight there)." |
| To | `to_time` | Time | Mandatory. "When the work ended. Counted as time at work even with no punch." |
| Place | `place` | Data | |
| Purpose | `purpose` | Data | |
| Attendance | `attendance` | Link → Attendance | Read-only, no copy. The Attendance this duty created for a day with no punch. |

Behaviour in 2.12.

---

### 2.3 Ingest endpoints

All four bridge-facing endpoints and the ADMS handler gate on the same check.

#### 2.3.1 Device gate — `assert_known_device(serial)` [OURS]

- Trim the serial. Empty → write an Error Log titled "Biometric Device Rejected" ("Empty device serial in request.") and raise a permission error (HTTP 403) "Device serial is required."
- Look up a Biometric Device with `device_serial` = serial **and** `enabled` = 1. None → Error Log "Biometric Device Rejected" ("Unregistered or disabled device serial: '…'") and 403 "Device serial {serial} is not registered or is disabled."
- Returns the device record name.

Consequence: disabling a device or changing its serial makes its punches 403; the bridge keeps them queued (they are not lost). Changing a device's company re-targets which employees its numbers resolve to (future punches only).

#### 2.3.2 Bridge push — `receive_attendance(attendance_data, device_identifier)` [OURS]

Whitelisted, POST only, requires an authenticated user (the bridge uses an API key/secret of a dedicated user; the bridge's setup notes ask for Employee Checkin create and Biometric Device read/write, though the server writes with permission checks bypassed).

1. Device gate on `device_identifier` (403 on failure).
2. `attendance_data` may be a JSON string or a list. Invalid JSON → "attendance_data must be a valid JSON array". Not a list → "attendance_data must be a list of records". Each element must be an object → "Each record must be a dict with 'user_id' and 'timestamp'", and contain both keys → "Each record must have 'user_id' and 'timestamp' keys".
3. Returns the result of `process_attendance_records` (2.4).

Payload example: `{"device_identifier": "CKUX201960123", "attendance_data": [{"user_id": "17", "timestamp": "2026-11-20 09:02:41"}, {"user_id": "17", "timestamp": "2026-11-20 17:08:05"}]}`.

#### 2.3.3 ZKTeco ADMS push — `/iclock/*` [OURS]

A website page renderer (Frappe `page_renderer` hook) that claims the path `iclock` and anything under `iclock/`. It is unauthenticated (devices cannot log in); the serial gate is the only protection. The internal handoff notes call it "an unused open door": the live path is the bridge.

Every response is plain text, HTTP 200 — even on errors — so a misbehaving device does not retry-storm. Every hit is logged to a dedicated `iclock` log file (method, endpoint, SN, query string).

| Request | Response |
|---|---|
| `GET /iclock/cdata?SN=<sn>` (handshake) | A config block, exactly: `GET OPTION FROM: <sn>` / `ATTLOGStamp=9999` / `OperLogStamp=9999` / `AttPhotoStamp=None` / `ErrorDelay=30` / `Delay=10` / `TransTimes=00:00;14:05` / `TransInterval=1` / `TransFlag=TransData AttLog OpLog` / `Realtime=1` / `Encrypt=None` (one per line). Stamp 9999 tells the device to upload everything it holds. Not gated by serial. |
| `POST /iclock/cdata?SN=<sn>&table=ATTLOG` (table name case-insensitive, `table` or `Table`) | Body is tab-separated lines; field 1 = user ID, field 2 = timestamp; other fields ignored. Blank lines skipped; lines with fewer than 2 fields or an empty user/timestamp counted as skipped. Unknown/disabled serial → logged warning, Error Log via the gate, response `OK: 0` — **the device believes the data was delivered and will not resend it**. Otherwise the records go to `process_attendance_records` with the SN as device identifier, the transaction is committed, response `OK: <synced count>`. |
| `POST cdata` with any other table (OPERLOG, USER, BIODATA, FINGERPRINT…) | `OK` (acknowledged, ignored) |
| `GET /iclock/getrequest` | `OK` (no commands are ever sent to ADMS devices) |
| `/iclock/ping`, `/iclock/devicecmd`, `/iclock/fdata`, any other path | `OK` |
| Any exception | Logged, Error Log "ZKTeco ADMS handler error" with endpoint, query string, first 2000 chars of body and traceback; response `OK` so the device clears its queue |

#### 2.3.4 Heartbeat ping — `ping(device_serial)` [OURS]

Whitelisted, POST, authenticated. The bridge calls it every sync cycle whether or not there were new punches. Device gate, then set `last_contact_time` = now (without touching `modified`), commit, return `{ok: true, device: <name>}`. This is what lets the heartbeat job tell "bridge alive, device quiet" from "bridge dead".

#### 2.3.5 Command tunnel [OURS]

- `poll_commands(device_serial, max_commands=5)` — whitelisted, GET or POST. Device gate. Take up to `max_commands` **Pending** commands for that device, oldest `requested_at` first. For each, claim it atomically: a single conditional update "set status Running, started_at now, attempts + 1, where name = X and status = Pending"; only if exactly one row changed is it returned (so two bridge processes never get the same command). Commit. Returns `{device, commands: [{name, command_type, payload}]}`, where payload is the parsed JSON, `{}` when empty, or `{"raw": "<text>"}` when not valid JSON.
- `report_command_result(device_serial, command, status, result=None)` — whitelisted, POST. Status must be `Done` or `Failed` ("status must be 'Done' or 'Failed'."). Device gate. Command must exist ("Command X not found.") and belong to the calling device (permission error "Command X does not belong to device Y."). If the command is already Done/Failed → return `{name, status, no_op: true}` without changes (idempotent re-reports). Otherwise set status, result (empty string if none), completed_at = now; commit.
- `enqueue_command(device, command_type, payload=None)` — whitelisted desk helper. Type must be `force_sync` or `test_connection` ("Unsupported command_type …"). Payload string kept as is, object serialised to JSON. Inserted **with** permission checks (the user needs create on Biometric Device Command). Commits, returns the name.

#### 2.3.6 The K40 Bridge (Windows application, shipped in the same repository) [OURS]

Re-implementers need its contract, not its internals:

- Tray/desktop app on a site PC; reads punches from ZKTeco devices (TCP 4370), Hikvision devices (ISAPI HTTP) or HTMS-86/HAMS Access `.mdb` files; keeps a local store of already-synced punches.
- Sync interval configurable (default once a day; 2-minute near-real-time possible). "Force Sync All / Selected" buttons locally; the server's `force_sync` command triggers the same.
- Pushes new punches in batches of **100** to `receive_attendance`, timestamps formatted `YYYY-MM-DD HH:MM:SS`, `device_identifier` = configured serial. It identifies each record's outcome by the id `"{user_id}_{timestamp}"` in the response lists: `synced_punches` (stored), `skipped_punches` (permanent business reason — stop resending), `failed_punches` (transient — retry). If a record is in none of the lists (older server) it is taken as synced only when the response has 0 errors and synced ≥ batch size, else retried.
- Calls the heartbeat ping every cycle; polls `poll_commands` every **30 seconds** in a separate loop and reports results.
- Known data hazard (bridge warns): an HTMS install can hold one employee number for several people; the server would attribute the punch to whoever holds that Attendance Device ID in the device's company.

---

### 2.4 From punches to Employee Checkin — `process_attendance_records(records, device_identifier)` [OURS]

Called by `receive_attendance` and by the ADMS handler. Input: list of `{user_id, timestamp}`.

#### 2.4.1 Steps

1. Empty input → returns success with all counts 0 and message "No attendance records to process".
2. If a device identifier is given, read the Biometric Device with that serial (no enabled filter — the gate already ran): its name, company and duplicate threshold. Threshold = the device's value if not null, else 60 seconds. No device row → no company filter and no allow-list (legacy behaviour).
3. For each record: trim `user_id` and `timestamp` (both as strings); if either is empty the record is **silently dropped** (not counted). Parse the timestamp with formats `YYYY-MM-DD HH:MM:SS`, then `YYYY-MM-DDTHH:MM:SS`, then ISO-8601. Unparseable → counted as **skipped** with detail "Invalid timestamp: …" (permanent). Group parsed records by (user_id, calendar date of the timestamp).
4. For each group, under its own savepoint:
   - Resolve the employee (2.4.2). None → roll back the savepoint, count every record in the group as **skipped**, detail "Employee not found having ID: {id} (company {company}) in device {serial}".
   - Merge and store (2.4.3). Count the group's records as **synced** (note: records dropped as near-duplicates still count as synced — they are "delivered").
   - Any exception → roll back the savepoint, count the group as **failed** (+1 error per group), detail "{id}: {first 100 chars of error}", Error Log "Biometric Processing Error" with device ID, date and error.
5. If a device identifier was given, update the device: `last_sync_time` = now and `total_synced` += synced count (this happens even when 0 were synced).
6. Commit (the function always commits — tests and callers must not rely on rollback).
7. Return `{success: true, synced, errors, skipped, message: "Synced N punches, S skipped, E errors.", error_details: first 10, synced_punches, failed_punches, skipped_punches}` where the three lists hold the `"{user_id}_{timestamp}"` ids.

#### 2.4.2 Which employee a punch belongs to — two steps, in this order

1. An Employee whose `attendance_device_id` = user ID **and** whose company = the device's company (if the device has no company: any company). This always wins.
2. Only on a miss: the device's **Allowed Employees** list. A row whose Device User ID equals the user ID wins (first such row). Otherwise, among rows with a **blank** Device User ID, an employee whose own Attendance Device ID equals the user ID.

Because step 2 is only reached when step 1 found nobody, a visitor can never shadow a host-company employee; together with the device's save validation and the per-company uniqueness on Employee, the match is unambiguous by construction. The employee's own current company is stamped on the check-in (`custom_company`), not the device's — so a visitor's punch carries the visitor's company.

Changing an employee's Attendance Device ID or company re-routes future punches only; stored check-ins keep their employee.

#### 2.4.3 Merge, de-duplicate, label

For the employee and date:

1. Read the day's existing check-ins (00:00:00 to 23:59:59.999999).
2. **Existing rows are always kept.** Walk the new timestamps in ascending order (exact repeats inside the batch collapsed first). Skip a new timestamp if it equals an existing row's time, or if the threshold is > 0 and it lies **strictly less than** `threshold` seconds from any punch already kept for the day (existing rows or new punches accepted earlier in this walk). Threshold 0 = only exact duplicates dropped.
3. Sort all kept times. Label by position: 1st IN, 2nd OUT, 3rd IN, … — **nothing forced**. An odd day therefore ends on IN, which shows at a glance that a punch is missing (client, 2026-10-15: "we do in out in"). Existing rows whose label differs are relabelled; new rows are inserted with: employee, employee name, `custom_company` = employee's company, time, label, `skip_auto_attendance` = 0, `device_id` = device serial. While inserting, a request-wide flag ("in biometric day reconcile") suppresses our per-check-in hooks (2.5), so the day is handled once, not per punch.
4. Run `sync_day(employee, date)` once for the day (2.6).

Why plain alternation is safe: every Shift Type is configured with HRMS's "Alternating entries as IN and OUT during the same shift", where HRMS takes the first punch as in and the last as out whatever the labels say. The labels are for people (the Attendance form's check-in log, the digest). A one-off migration relabelled all existing punches the same way (per employee per calendar date, ordered by time then name). Earlier the last punch was forced to OUT; that is gone.

#### 2.4.4 Worked examples

*De-duplication* (threshold 60 s). Batch for user 9901 on 2026-06-08: 09:00:01, 09:00:03, 09:00:05, 17:30:00, 17:30:02. Kept: 09:00:01 (IN), 17:30:00 (OUT). Re-sending the same batch inserts nothing. A later punch at 09:02:00 (119 s after 09:00:01) is kept → the day reads IN 09:00:01, OUT 09:02:00, IN 17:30:00 (odd, ends IN). A punch exactly 60 s after a kept one is kept (the test is "less than").

*Late-arriving punch.* Day already holds 09:00 IN, 13:00 OUT, 14:00 IN, 17:05 OUT. A punch at 08:30 arrives days later → IN 08:30, OUT 09:00, IN 13:00, OUT 14:00, IN 17:05.

*Cross-company.* Work number 9901 exists in company A and company B. A punch from A's device lands on A's employee only; the same number from B's device lands on B's employee.

---

### 2.5 Check-ins entered, edited or deleted outside the device pipeline [OURS]

Four Employee Checkin document hooks keep the day consistent for punches made on the desk form, through the REST API, by Data Import or by mobile apps. All four do nothing when the "in biometric day reconcile" flag is set (device pipeline and our own correction code set it) or when employee/time are missing. HRMS's auto attendance links punches with a direct query and fires no hooks.

| Event | Rule |
|---|---|
| **before_validate** | Only for an existing punch that is linked to an attendance and whose time changed. HRMS refuses any time change on a linked punch ("Please cancel the attendance before modifying time"). If every affected day (old date and new date) may be re-marked (passes the guards of 2.11.4: past, not paid, not a leave day, has a non-overnight rostered shift), the link is dropped so HRMS lets the move through; the day is rebuilt in on_update. If a day is inside a submitted salary slip, the save is refused with the *Payroll Already Submitted* message (more useful than HRMS's "cancel the attendance"). Otherwise (leave day, today, no shift) the link stays and HRMS's refusal stands. |
| **after_insert** | Relabel the day's alternation (overriding the log type the user picked). If the punch carries a `device_id` (a device punch that came through another door, e.g. HRMS's own check-in API) or its date is today or later → `sync_day` only. Otherwise it is a **hand entry on a past day**: stamp it (Corrected by HR, Device Time blank, reason "Added on Employee Checkin form", user, now), re-mark the day (2.11.6) with the note "Punch HH:MM:SS added on Employee Checkin {name}.", then write a Correction Log row (Punch Added, source Employee Checkin Form, before blank, after HH:MM:SS). |
| **on_update** | Skipped on insert. Only when `time` or `log_type` changed. Affected days = new date plus the old date. **Log type only**: relabel and `sync_day` each day (the alternation wins, so a manual label change is undone). **Time changed**: stamp the punch (Device Time = its time before this edit, unless it was already corrected, in which case the first device reading is kept; reason "Edited on Employee Checkin form"), relabel and re-mark each affected day with the note "Punch {name} moved on the Employee Checkin form: {old} → {new}.", then log Punch Time Edited (before/after as full date-times). Note: a device punch edited by hand is treated as a correction. |
| **after_delete** | Relabel and re-mark the day with the note "Punch HH:MM:SS ({name}) deleted on the Employee Checkin form.", then log Punch Deleted (before = clock time, after blank, reason "Deleted on Employee Checkin form"). |

"Re-mark the day" falls back to `sync_day` whenever the correction module refuses the day (2.11.6).

---

### 2.6 `sync_day` and `refresh_attendance_values` — refreshing numbers, never status [OURS]

`sync_day(employee, date)` runs after every device push group, after desk entries on today/device punches, and as the fallback for refused corrections.

1. First apply policy 3.4 for a saved leave day (`half_day_if_came_in`, 2.9.4) — **today included**.
2. Today or a future date → stop (today belongs to HRMS's realtime auto attendance).
3. Find the day's Attendance with status **Present or Half Day** and docstatus draft or submitted. None (no row, Absent, On Leave, Work From Home) → stop: creating rows and changing status is the repair tools' job.
4. Read the day's check-ins. Link every unlinked one to that row (HRMS helper) and clear its `skip_auto_attendance` flag.
5. Shift = the row's shift; else the most frequent shift among the day's check-ins; else the employee's Default Shift. None → stop.
6. `refresh_attendance_values(row, shift, check-ins)`:
   - Prepare check-ins: include skipped ones; any check-in missing `shift` or `shift_actual_end` gets HRMS's shift fetch run and saved; keep only those whose shift = this shift.
   - Run HRMS `ShiftType.get_attendance` on them [HRMS] → working hours, late-entry flag, early-exit flag, in time, out time (its status is discarded).
   - Round working hours to the Attendance field's own precision (1 decimal on older HRMS 15.x, 2 on later) **before comparing and before writing**. (Bug fixed: comparing an unrounded 8.32 against a stored 8.3 rewrote every row on every pass and never converged.)
   - Write only changed values among: working hours, HRMS late-entry and early-exit flags, in time, out time. If in or out time changed, also recompute the four deviation fields (2.9.3) using field-duty effective times (2.12) and the half-day-leave rule.
   - Written directly to the database — works on submitted rows and does **not** run validate. So a changed in-time does **not** re-run the >2 h late rule or the holiday flag. Use Repair / a correction to re-decide status.

*Worked example* (from the test suite). 09:00–17:00 shift. Punches 09:10 and 13:00 exist; a submitted Present row has in 09:10, out 13:00, hours 3.83. The device later pushes 17:20. Result: still Present, still submitted, out 17:20, hours 8.17 (8.2 at one-decimal precision), Late Exit 1200 s (20 min), 3 punches linked to the row.

---

### 2.7 Turning check-ins into Attendance

#### 2.7.1 Stock HRMS auto attendance [HRMS — relied on, unchanged]

Runs hourly (HRMS's own scheduler entry) for every Shift Type with **Enable Auto Attendance** ticked and both **Process Attendance After** and **Last Sync of Checkin** set (or auto-update last sync on). It takes unlinked, non-skipped check-ins whose shift has ended before last sync, computes status/hours with `get_attendance` (Absent / Half Day by the Shift Type's working-hour thresholds, else Present — see **03**), skips holidays unless "mark auto attendance on holidays" (holiday list = **Shift Type's list first**), creates a **submitted** Attendance in one step (insert + submit, so `validate` and `before_submit` run but **`before_save` does not** — which is why all our Attendance hooks are on `validate`), links the punches, and marks Absent every assigned employee-day with no attendance between Process Attendance After and last sync. On any validation error it permanently sets `skip_auto_attendance` on the punches (the "poison" our self-heal clears).

Our influence on it: the Attendance validate hooks (2.9) and a runtime patch making a check-in window of 0 mean "to the edge of the calendar day" for day shifts (**03**). With a whole-day window, the day is processed once last sync passes midnight, not at shift end.

Expected Shift Type configuration (see **03**): determine check-in/out = "Alternating entries as IN and OUT during the same shift", working hours = first check-in to last check-out.

#### 2.7.2 The shared per-day primitive — `reconcile_employee_day` [OURS]

Used by Attendance Fix, self-heal, Repair from Check-ins, the punch-correction rebuild, Field Duty (indirectly) and leave cancel. Inputs: shift (may be none), employee, date, a set of holiday dates to skip, counters, log lines, `include_skipped` (also use poisoned check-ins) and `mark_absent_when_no_checkins`.

| Situation | Action |
|---|---|
| Date in the holiday set | Do nothing |
| No check-ins, attendance exists (any status, draft or submitted) | Leave it (HR may have entered it) |
| No check-ins, no attendance, `mark_absent_when_no_checkins` on | Mark **Absent** via HRMS's `mark_attendance` (with the shift if any); counter + log "marked Absent (no checkins)" |
| No check-ins, no attendance, flag off | Do nothing |
| Check-ins, attendance exists and is **not Absent** | If On Leave: apply policy 3.4 (`half_day_if_came_in`); if it became Half Day, count + log. Link orphan check-ins (count "relinked"). If status Present/Half Day and a shift is known: `refresh_attendance_values` (count if changed). Status never otherwise changed. |
| Check-ins, attendance Absent or none, **no shift** | Keep what exists; log "punches carry no shift and the employee has no Default Shift" |
| Check-ins, Absent/none, shift known | Prepare check-ins for the shift (fetch shift where missing; drop skipped ones unless `include_skipped`; keep only those resolving to this shift). None left → keep the existing row, log "no checkins resolvable to this shift" (evidence is never deleted without a replacement). Otherwise: cancel and delete the Absent row (counter "absent rows deleted"); compute with HRMS `get_attendance`; create a submitted Attendance with HRMS `mark_attendance_and_link_log` (all Attendance validate hooks run); fill posting date if that field exists; clear the skip flag on the linked punches; log "created {name} ({status}, hours=…)". If HRMS rejected it (it swallows the validation error and poisons the punches with a comment), log "attendance creation rejected by HRMS — see checkin comments". |

#### 2.7.3 Nightly self-heal — `heal_unlinked_checkins` [OURS]

Scheduler: **daily_long** (midnight, long queue). Reason: stock auto attendance gives each (employee, day) exactly one attempt and fails permanently and silently when (F1) the device was offline and punches arrived after HRMS had already marked the day Absent (duplicate-attendance error → punches poisoned), (F2) any validation error poisons the punches, (F3) punches were stored before the employee had a shift assignment, so they carry no shift and are never selected.

1. Window: from 00:00 of (today − **45** days) up to, but excluding, 00:00 today.
2. Groups: distinct (employee, calendar date) having at least one check-in with **no attendance link** in the window, ordered by date then employee, at most **3000** groups per run (sized for ~265 employees × a ten-day outage; the rest drain the next night).
3. For each group, resolve the shift: the most frequent shift among that day's check-ins, else the employee's Default Shift. **Skip** the group unless: a shift was found; it has auto attendance enabled; it has a last-sync time; the date is on/after its Process Attendance After (if set); and the shift's day window has closed — shift end on that date (+1 day for overnight) plus the check-out allowance after shift end (with the whole-day rule: 0 = to 23:59:59) is **before** the shift's last-sync time. This keeps self-heal from racing the realtime flow.
4. Run `reconcile_employee_day` with `include_skipped` = yes, `mark_absent_when_no_checkins` = **no** (self-heal never marks anyone Absent — that is HRMS's job), and **no holiday skip** (punches on holidays still count). Per-group savepoint; on error roll back, Error Log "Attendance self-heal failed: {employee} {date}", continue.
5. Commit. If anything was created/updated/relinked or failed, write a summary line plus every per-day line to the `biometric` log.

Edge: self-heal only visits days with **unlinked** punches; a day whose punches are all linked but whose values are stale is not revisited (use Repair).

Holiday consequence: HRMS never auto-marks holidays (with the usual setting), so holiday work becomes attendance only through self-heal, Repair from Check-ins, a correction, or hand entry — not Attendance Fix (which skips holidays).

#### 2.7.4 Attendance Fix — bulk repair [OURS]

**Form behaviour (client script):**
- New document with Period = Month and no month chosen → fills BS Year and BS Month with the **current BS month** and From/To Date with its AD first/last day (server call). Changing Period to Month, or BS Year / BS Month, refreshes the dates.
- Draft with scope Selected Employees → button **Add Employees**: requires Company and dates; fetches every employee of the company employed in the period (and on the shift, if one is picked), adds those not already listed, alert "Added N employee(s). Remove the ones you do not want."
- Submitted: headline by status — Queued (orange) "Reconciliation is queued…", Running (orange) with a live progress bar and "Processing: {current step}", Fixed (green) "Fixed: N attendance row(s), N checkin(s) relinked, N stale Absent row(s) deleted.", Failed (red) "Reconciliation failed — see the Log field". The form listens to a realtime event `attendance_fix_progress` and reloads every 5 s while Running.

**Validate:**
1. Legacy scope value converted.
2. Month mode: BS Year and BS Month required ("Pick the BS Year and BS Month."); From/To = AD first and last day of that BS month, recomputed on the server so they can never disagree with the month shown. Unknown month → "{month} {year} is not a BS month the calendar knows."
3. From and To required ("Set From Date and To Date, or pick a BS Month."); From ≤ To.
4. Selected Employees: at least one row ("Add at least one employee, or set Repair Scope to All Employees."); no duplicates ("Row N: X is listed more than once."); all must belong to the Company (refused, listing up to 8 names); if a Shift Type is picked, employees not assigned to it (HRMS's assigned-employees helper on From Date, counting default shift) get an orange **warning** (not a block): they will be processed but their check-ins will not resolve to this shift, so nothing will change for them.

**On submit:** set status Queued and enqueue the worker on the **long** queue (timeout 4 hours) after commit. Never runs in the web request — a wide range fires every Attendance hook tens of thousands of times. **On cancel:** status back to Pending (nothing done by the run is undone).

**Worker:**
1. Runs as Administrator; skips if the document is no longer submitted or its status is not Queued/Running (no double runs). Sets Running, commits. Audit trail credits the document's owner.
2. Employees:
   - Selected Employees → exactly the listed names (not intersected with the shift roster — a lapsed assignment is exactly who a targeted repair is for).
   - All Employees with a Shift Type → employees assigned to it (or with it as default shift) on From Date.
   - All Employees without → the company's employees employed in the period.
   - Then, for every mode: keep only employees of the company **employed in the period** — status not Inactive, joined on/before To Date, and either Active or relieved on/after From Date.
   - If devices were chosen: keep only employees with at least one check-in in the period whose `device_id` is one of those devices' serials.
3. Each employee's dates are clipped to employment: from max(From, joining date) to min(To, relieving date). (Without it, a month run on a new joiner marks Absent before they existed, which HRMS rejects.)
4. Holidays: the employee's own holiday list, else the company's default holiday list (not the Shift Type's list) — those dates are skipped entirely.
5. For each employee and date, under a savepoint: shift = the picked Shift Type, else resolved per day as in self-heal (majority of that day's check-in shifts, else Default Shift). Run `reconcile_employee_day` with `include_skipped` = **no** and `mark_absent_when_no_checkins` = **yes**. On error: roll back that day, log "{employee} {date}: SKIPPED — {error}", Error Log, continue.
6. Progress: per employee and every 10 days processed, write % and message and publish the realtime event to the owner.
7. Finish: write counters and the last 500 log lines, status **Fixed**, commit. Fatal error outside the per-day loop: roll back, status **Failed**, append "FATAL:" + last 4000 chars of traceback to the log, Error Log, re-raise.

Important consequences: Attendance Fix is the **only** path that creates Absent rows from empty days; it skips holidays, so it never creates holiday-work attendance; it does not use poisoned (skipped) check-ins.

*Example.* HR picks Company NGI, Month, BS 2083 Kartik (AD 2026-10-18 → 2026-11-16), All Employees, no shift. For employee E joined 2026-11-01: days 1–16 Nov only. 3 Nov: punches 08:57 and 17:04, an Absent row exists → Absent deleted, Present created (hours 8.1). 4 Nov: no punches, no row → Absent. 5 Nov is a holiday on E's list → skipped.

#### 2.7.5 Repair from Check-ins — one day, from the Attendance form [OURS]

Button **Repair from Check-ins** on any saved, non-cancelled Attendance with employee and date. Confirm: "Rebuild attendance for {name} on {date} from the day's check-ins? Working hours, in/out and the late/early fields are recomputed. A stale **Absent** row with punches against it is replaced."

Server `repair_attendance_day(employee, date)`: HR Manager or System Manager only. Employee must exist. Shift = most frequent shift of that day's check-ins, else Default Shift; none → *No Shift* error ("…no rules to compute attendance against. Assign a shift and try again."). Then `reconcile_employee_day` with **no shift gates** (unlike self-heal — a human has made that judgement), **no holiday skip**, `include_skipped` = yes, `mark_absent_when_no_checkins` = **no** (creating an Absent from an empty day is a payroll decision). Under a savepoint; errors roll back, are logged and re-raised. Returns changed?, replaced? (the row name changed — a stale Absent was deleted and rebuilt), shift, before/after (status, hours), counters and log.

UI result: nothing changed → green alert "Already correct — nothing to change." Otherwise a dialog "Attendance repaired" with Shift, Before (status · hours or "no attendance row"), After, "N check-in(s) relinked", "stale Absent row replaced", and the log lines. If the row was replaced the form navigates to the new Attendance, else reloads.

Note the shift source differs from the correction tool (2.11): Repair uses the punches' resolved shift / Default Shift; the correction uses the **roster** (dated Shift Assignment, else Default Shift).

#### 2.7.6 Hand entry and Data Import

Attendance can be keyed or imported. It passes through all validate hooks (2.9): the shift is filled from the roster, deviations computed from the typed in/out, the late rule applied. HRMS does not derive working hours from typed in/out times, so hand rows carry 0 hours unless typed.

#### 2.7.7 Attendance form additions [OURS]

- **Checkin Log**: under the Status field (or the date field), a table of the day's Employee Checkins in time order — "Checkin" (green indicator) for IN, "Checkout" (orange) for OUT, the time as a link to the check-in. "No Employee Checkin records for this date." when none. Re-rendered when employee or date changes.
- **Repair from Check-ins** button (2.7.5).

---

### 2.8 Order of hooks on Attendance

On every Attendance save/submit-on-create, in this order:

1. The app's generic audit-trail handlers (cross-cutting, **09**).
2. **[HRMS]** Attendance controller `validate`: date not in future / before joining, one row per employee per day (half-day-leave exceptions), overlapping shifts, employee status, and `check_leave_record`: an approved, submitted Leave Application covering the date sets `leave_type`, `leave_application` and status **On Leave** (or **Half Day** on the leave's half-day date).
3. **[OURS]** in registration order:
   1. `set_holiday_flag` — tick Worked on Holiday (**04**).
   2. `mark_present_if_on_duty` — field duty (2.12).
   3. `set_shift_deviation_fields` (2.9.2).
   4. `enforce_late_arrival_half_day` (2.9.5).
   5. `half_day_when_working_on_leave` (2.9.4).
4. The app-wide numbering engine (wildcard validate, **01**).

On **Update after Submit** (only Late Excused / its reason are editable after submit): `check_late_excuse_change` (before) then `apply_late_excuse_change` (on) — 2.10.

Why `validate` and never `before_save`: HRMS auto attendance and our creators insert Attendance already submitted, and on that path Frappe runs `before_submit`, not `before_save`.

---

### 2.9 Attendance rules

#### 2.9.1 Is it standard? Summary

| Rule | Owner |
|---|---|
| Leave → On Leave / Half Day | [HRMS] |
| Status from working-hour thresholds | [HRMS] (thresholds are Shift Type settings, **03**) |
| Shift filled from roster on any Attendance | [OURS] |
| Four deviation fields, minute flooring, half-day-leave halves, early-closure end | [OURS] |
| >N hours late = Half Day (half absent) | [OURS], policy 1.2 |
| Came in on leave = Half Day (other half Present, leave kept) | [OURS], policy 3.4 |
| Field duty day is Present | [OURS] |
| Late Excused waiver | [OURS] |

#### 2.9.2 `set_shift_deviation_fields` (validate)

1. Reset the four deviation fields to 0.
2. If the row has no shift but has employee and date, fill the shift from the **roster** for that date: the latest-starting submitted, Active Shift Assignment covering the date, else the employee's Default Shift. (Hand-made rows arrive with no shift; without one every deviation stays 0 and late time, meals and the half-day rule silently read nothing.)
3. No shift → stop.
4. Effective times = punches widened by field duty (2.12). Compute the four values (2.9.3) with the row's company (for early closure) and half-day flag = "status is Half Day **and** a leave type or leave application is set".
5. Errors are logged ("Error calculating shift deviation for Attendance …"), never raised.

Edge (code as written): this hook runs before the "came in on leave" hook, so on the very save where On Leave becomes Half Day the deviations are measured against the whole shift (the half-day flag was still false). The direct-write path of policy 3.4 (2.9.4) re-measures with the halves.

#### 2.9.3 The deviation formula — `compute_shift_deviations` [OURS]

Inputs: shift (start, end), date, in time, out time, company, half-day flag.

- shift start = date + start time; shift end = date + end time (+1 day if end < start).
- **Flooring**: every deviation is whole minutes with the seconds dropped, stored in seconds: `floor(seconds / 60) × 60`. 30 min 59 s → 1800; 59 s → 0. (HR, 2026-11-02: "if 1.45 min late then we have to take 1 min"; it used to round to nearest, so 09:34:34 read 35 min late where HR's sheet said 34.)
- Owed window: full day = [shift start, shift end].
- **In**: diff = in − owed start. > 0 → Late Entry = floor(diff); < 0 → Early Entry = floor(|diff|).
- **Out**: closed-at = the closing time of a submitted Shift Early Closure for this company/shift/date (**03**), else shift end; for the first half of a half-day leave, closed-at = min(closed-at, owed end). If out > **shift end** → Late Exit = floor(out − shift end) (overtime always counts from the normal end, never from a closing time). Else if out < closed-at → Early Exit = floor(closed-at − out). Leaving between closed-at and shift end is neither.
- Only one of each pair is non-zero.
- **Half-day leave** (flag true and at least one of in/out present) [HR, 2026-11-05]: every shift has a 30-minute break starting exactly at its midpoint: break start = shift start + (shift end − shift start)/2, break end = break start + 30 min (9–17 → 13:00–13:30; 6–14 → 10:00–10:30; 12–20 → 16:00–16:30). Measure twice — first half: owed [shift start, break start]; second half: owed from break end to shift end. Cost = Late Entry + Early Exit. Take the half with the lower cost; first half on a tie. A late-arrival half day (no leave on it) is not a half-day leave and is measured against the whole shift.

*Worked examples:*

| Shift | In | Out | Flags | Result |
|---|---|---|---|---|
| 09:00–17:00 | 09:20:45 | 16:30:00 | full day | Late Entry 1200 s (20 min), Early Exit 1800 s, others 0 |
| 09:00–17:00 | 08:50 | 17:20 | full day | Early Entry 600, Late Exit 1200 |
| 09:00–17:00, early closure at 14:00 | 09:00 | 13:30 | full day | Early Exit 1800 (from 14:00, not 17:00) |
| 09:00–17:00, early closure at 14:00 | 09:00 | 15:00 | full day | Early Exit 0, Late Exit 0 |
| 09:00–17:00 | 13:50 | 17:00 | half-day leave | First half: late 4 h 50 m = 17400, cost 17400. Second half (owed 13:30–17:00): late 1200, early 0, cost 1200 → **Late Entry 1200 s** |
| 12:00–20:00 | 15:03 | 18:28 | half-day leave | First half (12:00–16:00): late 10980 s, cost 10980. Second half (16:30–20:00): Early Entry 87 min, Early Exit 92 min = 5520, cost 5520 → second half: **Early Entry 5220, Early Exit 5520** |
| 09:00–17:00 | 09:00 | 12:30 | half-day leave | First half (owed 09:00–13:00): Early Exit 1800, cost 1800. Second half (owed 13:30–17:00): Early Entry 16200, Early Exit 16200, cost 16200 → first half: **Early Exit 1800 s** |

#### 2.9.4 Came in while on leave → Half Day (policy 3.4, client meeting 2026-09-15) [OURS]

"Reporting to office while on leave counts as a half day." HRMS forces On Leave from the leave application and never looks at punches.

- **Validate hook `half_day_when_working_on_leave`**: if status is On Leave **and** a leave application is linked **and** (the row has an in time **or** the employee has any Employee Checkin on that calendar date) **and** no submitted regular salary slip covers the date → status Half Day, Half Day Status **Present** (the half worked); the leave type is kept so payroll still deducts the leave half and the leave balance still counts the full day.
- **Direct path `half_day_if_came_in(employee, date)`** — for a leave day already saved (HRMS updates an existing row for a leave with a direct write, no hooks; and punches arriving later link without saving the row). Finds a submitted Attendance On Leave with a leave application; if the person punched that day and the day is not paid → write status Half Day, Half Day Status Present directly; re-measure the deviations with the half-day rule; add comment "Came in while on leave: Half Day, leave kept (policy 3.4)." Called from: `sync_day` (every push, today included), Leave Application on_submit, `reconcile_employee_day` (On Leave rows), the correction tools on a leave day.
- **Leave Application `on_submit`** (after HRMS has marked the days): if the application is Approved, run the direct path for every day from From to To.
- **Leave Application `on_cancel`** (after HRMS has cancelled every On Leave / Half Day attendance in the leave's dates, marking nothing in their place): for every day from From to min(To, yesterday) that has punches, under a savepoint: if the day passes the correction guards (2.11.4) and now has no attendance, rebuild it from the punches (2.11.5) with the note "Marked again from the punches after leave {name} was cancelled." Refused days are silently skipped; errors are logged ("Re-marking after leave cancel failed: …"). Days without punches stay unmarked (absence is HRMS's call); today and later are left to the day's normal marking.
- A one-off migration applied the rule to all existing submitted On Leave rows with punches.

*Example:* Leave approved for 11–13 Sep (Home Leave). The person punched in on all three days → three Half Days, other half Present, Home Leave kept on each.

#### 2.9.5 More than N hours late → Half Day (policy 1.2, client meeting 2026-09-15) [OURS]

Validate hook `enforce_late_arrival_half_day`:

1. No shift or no in time → stop.
2. Worked on Holiday ticked → stop. Holiday work is not late: there is no shift start to arrive after (client, 2026-10-15).
3. Late Excused ticked → run the **undo** (below) and stop.
4. Status already On Leave, Absent or Half Day → stop.
5. Limit = Shift Type's **Half Day If Late By (Hours)** `custom_half_day_if_late_by_hours` (**03**; default 2). ≤ 0 or blank → rule off for that shift.
6. Cutoff = date + shift start + limit hours. If in time is **strictly after** the cutoff → status **Half Day**, Half Day Status **Absent**, leave type cleared. There is no grace period. This is HRMS's "half absent": the salary slip counts a Half Day with status Absent and no leave type as half a day absent (× the half-day fraction in Payroll Settings, normally 0.5) — pay identical to half LWP but nothing reads as leave (client: "nobody took leave").
7. Errors are logged, not raised.

The comparison uses the raw in time (seconds included), while Late Entry is floored: in 11:00:30 on a 09:00 shift with limit 2 h → **Half Day** although Late Entry shows exactly 120 min.

*Examples (09:00 shift, limit 2):* in 11:00:00 → Present, Late Entry 7200 s. In 11:01 → Half Day, half absent. Limit 0 → in 13:00 stays Present.

History a re-implementer must not resurrect: an absolute "late arrival cutoff time" on the Shift Type was removed (2026-10-13) because the desk form kept filling it with the time of saving and half-dayed whole companies; a short-lived "Late Half Day" leave type was replaced by half-absent.

**Undo for an excused day** (`_undo_excused_late_half_day`): only if status is Half Day, Half Day Status Absent and no leave type (the rule's own signature — a half day with a leave type was granted, not deducted). If the Shift Type's "working hours threshold for half day" is set and the row's working hours are below it, keep the Half Day (the short hours earned it independently). Otherwise status Present, Half Day Status cleared.

---

### 2.10 Late Excuse [OURS]

Purpose: the late rules are deliberately blind (landslide on the highway, a funeral). HR can waive one day: the lateness stays recorded and visible in reports, but is not fined (**07**) and a half day caused only by lateness goes back to Present. A reason is required ("a waiver nobody has to justify is a waiver nobody can audit").

**Where HR does it:**
- On the Attendance form: tick Late Excused, type the reason, **Update** (submitted) or Save (draft). No cancel/amend needed (both fields are Allow on Submit since 2026-10-29).
- From Monthly Attendance BS: the day's **Late Excused** cell. For HR Manager/System Manager, on a day with an Attendance and some late minutes (late-in plus early-leaving minutes) or already excused, the cell reads "Excuse ✎" (or a green "✓ Excused" chip with the reason as tooltip) and opens dialog **Late Excuse**: header with name, BS date (AD date), "Late in N min, left early N min · status", explanatory note; fields **Late Excused** (Check) and **Reason for Excusing** (Small Text, shown and mandatory when ticked). Save → endpoint below → alert "Excused. Day is now {status}." / "Excuse removed. Day is now {status}." and report refresh.

**Endpoint `set_late_excuse(attendance, excused, reason)`**: HR Manager/System Manager. Cancelled attendance → "Attendance X is cancelled." Sets the tick, and the reason (trimmed) only when ticked (cleared when unticked); saves with permissions bypassed; returns the new status and tick.

**Rules on a submitted Attendance (Update after Submit):**
- Before update: only if the tick or the reason changed. Ticked with an empty reason → *Reason Needed* "Give the reason for excusing the late arrival." If a submitted regular salary slip covers the day → *Already Paid* "Salary Slip X for this day is already submitted, so excusing the lateness would not change the pay. Cancel the slip first, or settle it as a Payroll Adjustment." (A draft slip is fine: the fine is recomputed when slips are made and again on submit.)
- On update: only if the tick changed. Re-run the late rule (2.9.5) on the document (excused → undo; unexcused → the rule may demote again) and write any changed status / half-day status / leave type directly.
- On a draft, the validate hooks do the same work.

A rebuild by a correction (2.11.5) carries Late Excused and its reason onto the new row and re-applies the undo.

---

### 2.11 Correcting a day: First IN / Last OUT, shift correction, Import Punches

Problem it solves: the commonest fault is a missing punch. Before this tool HR had to leave the report, find HRMS refusing to move a linked punch, cancel the attendance, fix the punch, then run Attendance Fix. Now one step, one transaction, from the cell HR is looking at.

#### 2.11.1 UI — dialog "Correct Attendance" (Monthly Attendance BS) [OURS]

For HR Manager/System Manager, on **past** days only, the IN, OUT and Shift cells of the report carry a pencil. A missing IN/OUT shows a red "— —" ("No punch recorded. Click to add it."). Corrected punches/shifts are highlighted with the stamp text as tooltip (2.11.8). Clicking opens:

| Field | Type | Default / notes |
|---|---|---|
| (intro) | HTML | Name · BS date (AD date); "Now: IN …, OUT …, status"; explanation; link "View this day's log" (opens the Correction Log list filtered to employee and date) |
| First IN | Time | current IN |
| Last OUT | Time | current OUT |
| Shift | Link → Shift Type | current shift; picker filtered to Shift Types whose `custom_company` = the report's company |
| Same Shift Until | Date | this day. "Leave as this day for one day; up to 31 days." |
| Reason | Small Text | Mandatory. "Kept in the Attendance Correction Log, e.g. Forgot to punch out; confirmed by supervisor." |

Primary **Save Correction**. Only changed parts are sent: punches only if IN or OUT differ from the current values (then both are required — "Enter both First IN and Last OUT." — and OUT must be after IN); shift only if a shift is chosen and differs from the current one or the until-date differs from the day ("Same Shift Until cannot be before this day."). Result dialog "Day Corrected": Attendance link — status, IN → OUT; "Changed: …"; "Also re-marked: …" per other day; "Overtime: …" lines; warnings in amber with ⚠. Report refreshes.

Report toolbar buttons related to this section (HR Manager/System Manager): **Correction Log** (everyone; opens the log filtered to the report's employee/period), **Import Punches**, **Field Duty** (opens the Field Duty list). Give Leave, Close Shift Early and Early Closures belong to **05**/**03**.

#### 2.11.2 Endpoint `correct_day(employee, attendance_date, in_time, out_time, reason, shift, shift_to_date)` [OURS]

POST, HR Manager/System Manager. Entirely one transaction: any refusal rolls back everything.

1. The stamp fields must exist (and the Shift Assignment stamp fields if a shift is given), else "Attendance correction is not set up on this site yet. Run bench migrate."
2. Reason: HTML stripped, trimmed; empty → *Reason Required* "Give a reason for the correction. It is kept with the change." Employee must exist.
3. In/out: both or neither ("Enter both First IN and Last OUT, or neither."); combined with the date; OUT must be after IN ("OUT (…) must be after IN (…).").
4. Days: from the date to `shift_to_date` (only when a shift is given; default the same day). End before start → refused. More than **31** days → "A shift correction covers at most 31 days. Use the Shift Roster for longer periods."
5. Guards for every day: past (2.11.4) and not paid. Read each day's existing attendance. If a shift change is requested and the **clicked** day is a leave day → refused (*Leave Day*: "{date} is {status} through leave. Its shift is not corrected here: change the leave itself."). Later days of a range are not leave-checked; a leave day inside the range keeps its row and only gets its shift field set (2.11.5).
6. Shift change (if any) — 2.11.7.
7. Shift for the clicked day = the **rostered** shift (after the change) — 2.11.4.
8. Punch change (if any) — 2.11.3.
9. If nothing changed at all → one entry "nothing changed; attendance re-marked from the punches" (type **Re-marked**). Saving unchanged values is how HR asks for a day to be re-marked from its punches.
10. Note for the Attendance comment: "Corrected from Monthly Attendance BS: {changes}. Reason: {reason}".
11. Re-mark every day of the range (2.11.5), with a request flag so follow-on log entries (replacement leave) are attributed to the report.
12. Write one Correction Log row per change entry per affected day (source Monthly Attendance BS; Before/After; reason; the day's new attendance name; check-in or shift assignment name).
13. If the new IN or OUT lies outside the shift's check-in window (start − before-minutes to end + after-minutes, with the whole-day rule) → warning "{times} is outside {shift}'s check-in window ({opens} to {closes}); it is counted because HR set it."
14. Return the clicked day (attendance, status, hours, IN, OUT, overtime lines, warnings), the change lines and the other days' lines.

#### 2.11.3 What happens to the punches (never a delete)

- Read the day's punches. The middle punches (all but first and last) must lie between the new IN and OUT inclusive; otherwise refused *Other Punches in the Way*: "The day also has punches at …, outside … to …. They would stay first or last. Choose times around them, or correct them in Employee Checkin."
- Exactly one punch: it is taken as whichever of the new IN / new OUT it is **closer** to (OUT only if strictly closer; a tie → IN). A 17:05 tap is kept as the OUT and a new IN is added.
- Two or more: first = IN side, last = OUT side. None: both added.
- For each side: no punch → insert a new Employee Checkin (employee, time, label) stamped Corrected by HR, reason, user, now, **Device Time blank**; change type **Punch Added**, before blank, after "IN 09:00". A punch at a different time → move it by direct write (HRMS would refuse a linked punch; the link is dropped in the rebuild anyway), stamped, Device Time = its device reading (its time before the move, or the reading saved by its first correction — so a second edit cannot launder a typed time as the device's); type **Punch Time Edited**, before "OUT 16:10", after "OUT 17:00". Same time → untouched, not stamped.
- Our check-in hooks are suppressed during these writes; then the day is relabelled once.

#### 2.11.4 Guards (shared with the form path and leave cancel)

| Guard | Refusal title / message gist |
|---|---|
| Date is today or later | *Not Yet*: "Only past days can be corrected. Today's attendance is marked automatically once the shift ends." |
| A submitted regular Salary Slip covers the date | *Payroll Already Submitted*: "{date} is inside submitted salary slip {slip}. Correcting attendance there would disagree with what was paid. Cancel the slip first." |
| Existing attendance is a leave day (status On Leave or Work From Home, or any leave application / leave type on it) | *Leave Day* (for shift corrections and for the form path; punch corrections on a leave day keep the row — policy 3.4) |
| No rostered shift (no dated assignment, no Default Shift, and no shift on the existing row) | *No Shift*: "{employee} has no shift on {date}. Assign one first, so there are rules to mark the day against." |
| Rostered shift is overnight (end ≤ start) | *Overnight Shift*: punches are grouped by calendar day; correct through Employee Checkin and Attendance Fix |

A **draft** salary slip covering the day is allowed with a warning: "Draft salary slip X covers this day. Run Prepare Payroll Inputs on its Payroll Entry before submitting, so it picks this up." (**07**)

#### 2.11.5 Re-marking a day

Per day of the correction:

- **Day has punches and is not a leave day → rebuild:**
  1. Cancel (if submitted) and delete the existing attendance, ignoring links (an approved Overtime Sheet row may link it; it is re-measured right after).
  2. **Pin** every punch of the day to the rostered shift: clear the attendance link and skip flag; set shift, shift start/end = date + shift times, actual start/end = the check-in window. Reason: HRMS's per-punch shift fetch gives a punch outside the rostered shift's window to the employee's Default Shift, splitting a day across two shifts (seen: a 09:00 IN on a 12–20 day went to the 9–17 default and the attendance silently ignored the time HR typed).
  3. `reconcile_employee_day` with the shift, no holiday skip, include skipped, no Absent marking. All Attendance validate hooks run (status by hours, the >2 h rule, holiday flag, deviations) — this is why the row is rebuilt rather than patched.
  4. No attendance came out → refuse *Attendance Not Marked*: "HRMS would not mark attendance from these times, so nothing was changed." + the log lines (whole correction rolled back).
  5. If the old row had Late Excused, copy the tick and reason and re-apply the undo (2.9.5), written directly.
  6. Comment the note on the new Attendance; re-measure approved Overtime Sheet rows for the day (**04**); re-check replacement leave for the day (**04**), writing a Correction Log row per outcome (type Replacement Leave, reason "Follows the corrected punches"; a ⚠ outcome is also shown as an orange message, never a failure).
  7. Warnings: draft slip (2.11.4); if the old row's shift differs from the rostered one: "Re-marked on {shift}, the shift rostered for this day; it was marked on {old} before."
- **No punches, or a leave day:** keep the row. If it exists: set its shift to the rostered shift (direct write), comment the note; for a leave day run `sync_day` (policy 3.4: punched → Half Day, leave kept; then values follow the punches). Overtime re-measure and replacement-leave re-check still run. Line "{date}: {status} kept, shift set to {shift}" (or "no attendance").

#### 2.11.6 The same re-mark from the Employee Checkin form — `remark_from_form` [OURS]

Called by the check-in hooks (2.5) for a past day. Returns "handled" or "not mine" (then the caller runs `sync_day`).

1. Run the guards. Refused because it is a leave day → apply policy 3.4 directly and, if the day is now Half Day with a leave type, show green "Came in while on leave: {date} is a Half Day, the other half Present, {leave type} kept (policy 3.4)." (title "Punch saved"). Any other refusal on a past day → orange message titled "Attendance for {date} not re-marked" with the reason. Return "not mine".
2. No punches left on the day (after a delete): leave the attendance as it is with an orange message "No punches are left on {date}, so its attendance X (status) was left as it is. Correct it by hand if it is wrong."
3. During Data Import, a patch or a migration: enqueue a background job on the short queue, de-duplicated per (employee, day) and enqueued after commit, so an import of ten punches for one day rebuilds it once.
4. Otherwise rebuild inline (2.11.5) under a savepoint so the report shows the change as soon as the save returns. Success → message "Attendance for {date} re-marked: {status}, {IN} → {OUT}." plus warnings and overtime lines (green; a transient alert if no warnings). Failure → roll back the rebuild only, Error Log, orange message "The punch was saved, but the attendance for {date} could not be re-marked (see Error Log). Use Correct First IN / Last OUT in Monthly Attendance BS." The punch save always stands.

Differences from the dialog: the punch is already saved, so refusals are warnings, not errors; the source in the log is "Employee Checkin Form".

#### 2.11.7 Shift correction (one day or a short range)

1. Target shift must exist (*No Such Shift*); if it has a company (`custom_company`), it must be the employee's (*Another Company's Shift*); it must not be overnight (*Overnight Shift*).
2. If every day of the range is already on that shift → no change.
3. "Before" = the distinct shift names held over the range ("no shift" where none), comma-joined.
4. Detach the days (clear `shift` on all their attendance rows and the shift fields on their check-ins — HRMS will not cancel an assignment still named by attendance or punches; **03**).
5. With a flag that makes our Shift Assignment hooks stand aside: carve the roster exactly as the roster tools do — the standing assignment ends the day before and resumes the day after, untouched outside the range (**03**) — and create one Active Shift Assignment covering exactly the range (not merged into a neighbour, so the stamp marks only corrected days).
6. Stamp it: Corrected from Monthly Attendance, Shift Before, Reason, Corrected By, Corrected On.
7. Change entry "shift {before} → {shift} for {span} ({assignment})", type **Shift Changed**, logged for every day of the range.

Why not HRMS's Shift Request: everyone holds an open-ended assignment, and HRMS refuses the overlap.

*Example (from tests):* shifts 9–17 and 12–20; employee on 9–17. Punch 12:00 on day D. Correct shift to 12–20 for D only → one new assignment D–D stamped "from 9–17"; D re-marked on 12–20, Late Entry 0 (it would have been 3 h late on 9–17); the day before is still 9–17.

#### 2.11.8 Report read-back

- Edited punches: for every punch with Corrected by HR in the period, a tooltip "{time} — was device read {original} | no punch on the device. Changed by {full name} on {yyyy-MM-dd HH:mm}. Reason: {reason}" keyed by (employee, date, punch time); the report highlights the IN or OUT cell whose punch is in the set.
- Corrected shifts: for every submitted stamped Shift Assignment overlapping the period, "Shift {before} → {shift}. Changed by {name} on {…}. Reason: {…}" on each covered day; the report shows an amber "✎ changed" Shift cell.

#### 2.11.9 Import Punches — staff with no device [OURS]

For people who sign a register, or a day the device was down. Button **Import Punches** (Monthly Attendance BS, HR Manager/System Manager) opens an extra-large dialog: Company (default = report's), help text, **Download Template**, **Upload Sheet** (.xlsx or .csv, private), a preview table, **Reason** (mandatory, default "Manual attendance sheet (no device punch)"), primary **Import**.

- Template: workbook "Punches - {company abbr}.xlsx", one sheet, header Employee, Employee Name, Date (AD), Miti, IN, OUT (bold, light-blue fill), one row per active employee of the company prefilled with ID and name, panes frozen at C2.
- Reading (nothing saved): header names are matched case-insensitively — employee: "employee", "employee id", "id", "employee code"; name: "employee name", "name"; AD date: "date (ad)", "date", "ad date"; BS date: "miti", "date (bs)", "bs date"; IN: "in", "in time", "first in"; OUT: "out", "out time", "last out". Missing required columns → "The first row must name Employee, Date (or Miti), IN and OUT columns." Lines with blank IN, blank OUT and no date are skipped silently. Employee = an exact Employee ID of the company, else a name matching exactly one active employee of the company (spaces normalised, case-insensitive); several matches → "'X' is more than one employee; give the Employee ID"; none → "no {company} employee 'X'". Dates: a date cell, or text `YYYY-MM-DD` (also `/` or `.`) — a year ≥ 2050 is read as **BS** and converted, otherwise AD. Times: a time cell, an Excel day fraction, or text such as `09:05`, `9.05`, `5 PM`, `12 AM`; a bare number without minutes or AM/PM is rejected. Per-line refusals: unreadable date/time, OUT not after IN, the same employee and day twice, a day that is not over yet ("only past days are entered"). Each error is "Row N: …".
- Preview: "N day(s) ready" table (Employee, Name, Date, IN, OUT) and "Not read:" lines in red.
- Import: endpoint `import_punches(rows, reason)` (POST, correction roles; reason required "Give a reason. It is kept on the punches and in the Attendance Correction Log."). Each row goes through `correct_day` with the IN/OUT and the reason, each under its own savepoint; a refused row (paid month, leave day, no shift…) is rolled back and reported with its error text, the rest still go in. Result "N day(s) entered." plus "Refused:" lines (orange if any). The punches are stamped as entered by hand with the reason; Correction Log rows record who did it.

---

### 2.12 Field Duty [OURS]

Problem: someone who punches in at 09:00, leaves at 10:00 for a site visit and never returns reads as gone at 10:00 — seven hours early, fined, no overtime for the evening the visit ran into; someone sent straight to a client has no punch and reads Absent. HR used to fix the month's sheet by hand.

#### 2.12.1 The rule

For a submitted Field Duty row for (employee, date):

- Duty window = earliest From to latest To across all submitted rows for that employee and date (validation keeps it to one row in practice), as date-times on that date.
- **Effective IN = earlier of the first punch and From; effective OUT = later of the last punch and To.** With no punch, the effective times are the duty window itself.
- Everything that measures a day uses the effective times: the four deviation fields (2.9.3), overtime hours and the meals that follow (**04**). The punches are never changed; the Attendance keeps the device's IN/OUT; the report's remarks say "Field duty 10:00-17:30 (Butwal: delivery)" (several spans comma-joined; place and purpose joined with ": ").
- A day with no punch is **Present**. Leave days stay leave. Field duty does **not** authorise overtime: the Overtime Sheet still decides who is paid for staying late (policy 5.1); duty only makes the hours measurable.

*Example:* 09:00–17:00 shift. Punches 09:00 only (or 09:00 and 10:00). Duty 10:30–17:30 at "Butwal", purpose "delivery". Effective 09:00 → 17:30: Early Exit 0, Late Exit 1800 s (30 min, measurable as overtime if an Overtime Sheet approves it). No punch at all and duty 10:00–16:00 → Present, Late Entry 3600 s, Early Exit 3600 s.

#### 2.12.2 Validate

1. Reason required (*Reason Needed* "Give the reason for the field duty.").
2. Every row: employee must belong to the document's company ("Row N: X does not work for {company}."); To must be after From ("Row N: To (…) must be after From (…)." — so a duty cannot cross midnight); the same (employee, date) may not appear twice on the sheet ("…is already on this sheet for {date}. Put the day on one row."); and may not already be on another **submitted** Field Duty (*Already On Field Duty*, with a link: "Cancel or amend that one.").

#### 2.12.3 Submit and cancel

Both run the same procedure; by the time it runs the document's own docstatus is saved, so on submit the duty is visible to the effective-time lookup and on cancel it is not.

1. Refuse if any row's date is inside a submitted regular salary slip (*Already Paid* "Row N: {date} is inside submitted salary slip X. Cancel the slip first.").
2. Note: submit "On field duty ({name}): the hours away count as time at work."; cancel "Field Duty {name} cancelled: measured from the punches again."
3. For each row whose date is not in the future (future days are handled when they are marked, since the Attendance hooks read the duty):
   - Look up the **submitted** attendance for the day.
   - Leave day (On Leave, or a leave type/application on it) and not a Half Day → skip.
   - Cancelling, and the attendance is the one this duty created (its name is in the row's Attendance field), and the day has no punches → comment and **cancel** that attendance (without the duty there is nothing to mark).
   - Attendance Present / Half Day / Work From Home → re-measure: recompute the four deviation fields from effective times (half-day-leave aware), write directly, comment, re-measure approved Overtime Sheet rows for the day.
   - Cancelling otherwise → nothing.
   - Submitting with no attendance or an Absent one → cancel the Absent (with comment), create a new **Present** attendance (amended from the Absent if there was one), insert and submit (validate fills the shift from the roster and the minutes from effective times), comment, store its name in the row's Attendance field.
4. Write "Attendance Rows Updated" = count of days changed; alert "N attendance day(s) updated."

#### 2.12.4 Attendance validate hook `mark_present_if_on_duty`

If status is Absent with no leave type and no leave application, and a submitted duty window exists for the employee and date → status Present. Covers HRMS marking the day Absent at shift end, after the duty was submitted.

#### 2.12.5 Excel import on the Field Duty form

Draft Field Duty, button group **Excel**: **Download Template** (needs Company; workbook "Field Duty - {abbr}.xlsx", header Employee, Employee Name, Date (AD), Miti, From, To, Place, Purpose, prefilled with active employees) and **Import from Excel** (.xlsx/.csv). Column names accepted as in 2.11.9 plus From: "from", "from time", "start"; To: "to", "to time", "end"; Place: "place", "location"; Purpose: "purpose", "work", "reason". Required: employee or name, a date column, From, To ("The first row must name Employee, Date (or Miti), From and To columns."). Lines with blank From, blank To and no date skipped. Errors per line as in 2.11.9 ("From 'x' is not a time"…). The rows **replace** the form's table; message "N row(s) read. Check them, then Save and Submit." with "Not read:" lines (orange when there are errors). Nothing is saved until HR saves and submits. Roles: HR Manager, System Manager.

---

### 2.13 Heartbeat alert — `check_bridge_heartbeats` [OURS]

Scheduler: **hourly**.

1. For each **enabled** device: recipients = its Alert Recipients' emails. None → skip entirely (Connection Status is not updated either).
2. Threshold = Alert Threshold (minutes), 0/blank → 120. Contact time = Last Contact Time, else Last Sync Time (for rows predating the heartbeat field).
3. Connected if contact time exists and is ≥ now − threshold; else Disconnected.
4. Same as stored Connection Status → nothing. Different → store the new status (without touching modified) and email — **only on a transition**, so a permanently dead device mails once:
   - **Down** — subject "[Biometric] Bridge for '{device name}' has stopped syncing"; body: device name, serial and IP ("—" if blank), "has not reported a sync in over {threshold} minutes", Last sync (contact time or "never"), Checked at, common causes (bridge PC off, device lost LAN, bridge crashed; punches are safe on the device until its memory fills), "You will receive a follow-up email once syncing resumes."
   - **Recovered** — subject "[Biometric] Bridge for '{device name}' is syncing again"; body: resumed, last sync, checked at, and "If days were lost while the bridge was offline, run an Attendance Fix for the affected date range so missing attendance is rebuilt from the catch-up checkins."
5. Mail is queued (not sent inline). A mail failure is logged ("Biometric heartbeat email failed for …") and does not block other devices; the new status is already stored. Commit.

Edge: a device whose stored status is blank and which is in contact gets a "syncing again" email on its first check (blank → Connected counts as a transition).

*Example:* threshold 120; last contact 10:05; the 12:00 run (cut-off 10:00) → still Connected; the 13:00 run (cut-off 11:00) → Disconnected, one Down mail; bridge pings at 15:20; 16:00 run → Connected, one Recovered mail.

---

### 2.14 Midday attendance digest — `send_daily_attendance_digest` [OURS]

Scheduler: cron **13:10 every day** (Asia/Kathmandu). Midday so the day is still correctable (someone chased at 13:10 can still punch out); :10 not :00 so it does not race HRMS's hourly auto attendance at :00. Purpose: "a bridge that stopped three days ago looks exactly like a workforce that stopped punching".

**Who and when.** Companies = distinct companies of enabled devices. Per company (errors logged per company, "Attendance digest failed: {company}"): recipients = distinct emails from **both** Alert Recipients and Digest Recipients of the company's enabled devices (client, 2026-10-15: everyone listed on the device is told). No recipients → skip (that is how the digest is turned off). Company holiday list (below) has today as a holiday → **not sent** (nobody is there to act); no data is lost because section A is a window.

**Company holiday list:** the first holiday list found on a Shift Type whose `custom_company` is the company; else the company's default holiday list; else the personal holiday list of any active employee of the company. (The Shift Type list is the one HRMS auto attendance honours and the only one reliably populated.)

**Section A — Missed Punches** (window = the **3** days before today, i.e. today−3 to today−1; every calendar day, holidays included; today excluded because no day shift has ended at send time). Employees (by Employee.company) with an **odd** number of check-ins on a calendar date. Columns: Date, Employee, Name, Department, Shift, Punches, First Punch, Last Punch, Hours, Attendance Status, Attendance — the last four from the day's draft/submitted Attendance ("— none —" when missing). Sorted newest date first, then name. The window overlaps on purpose: an unfixed day is reported again tomorrow; a row leaves the list by being corrected, not by ageing out; a bridge backlog pushed days late still appears.

**Section B — Not Seen Today** (as of send time). Submitted, Active Shift Assignments of active employees of the company covering today (employees on Default Shift only, with no assignment, are not covered). Due = shift start today ≤ now. Excluded: anyone with a check-in today; anyone with an approved, submitted Leave Application covering today; anyone for whom today is a holiday (holiday list = the assignment's Shift Type list, else the employee's, else the company list above). Columns: Employee, Name, Department, Shift, Shift Started, Minutes Overdue (floor of minutes since shift start). Sorted most overdue first.

**Section C — Device Status.** Each enabled device of the company: Device, Serial, IP, Last Contact (last contact else last sync), Last Sync, Silent (min), Total Synced, Status: "NEVER REPORTED" (no contact ever), "DOWN" (silent minutes > threshold, default 120), else "OK". Counted as "down" for the subject when status ≠ OK.

**Email.**
- Subject: "Attendance digest — {company} — {summary}", summary = comma-joined "N missed punch(es)", "N not seen", "N device(s) down" for non-zero counts, or "all clear".
- HTML: company heading; "Attendance digest · yyyy-mm-dd HH:MM"; three count chips (red if > 0, green if 0): missed punches, not seen today, devices down; if all zero a green box "Nothing to action. Every punch pairs up, everyone rostered has been seen, and all devices are reporting."; then the three sections with titles ("Missed Punches — {from} → {to}" or a single date, "Not Seen Today — {today}", "Device Status"), one-line blurbs, tables limited to **15** rows each with "…and N more — see the attached workbook.", or "None." in green.
- Attachment: workbook "attendance-digest-{first 20 chars of company, spaces → -}-{today}.xlsx" with three sheets (Missed Punches, Not Seen Today, Device Status), same columns, bold header, column width min(longest value + 2, 40), header row frozen. Omitted if the spreadsheet library is unavailable.
- Sent immediately, linked to the Company record.

**Preview endpoint** `preview_digest(company, for_date=None)` (System Manager/HR Manager): returns the rendered HTML without sending; `for_date` pins section A to that single day. No desk button calls it.

---

### 2.15 Scheduled jobs in this area

| Job | Schedule | What |
|---|---|---|
| `check_bridge_heartbeats` [OURS] | hourly | 2.13 |
| `heal_unlinked_checkins` [OURS] | daily_long (midnight, long queue) | 2.7.3 |
| `send_daily_attendance_digest` [OURS] | cron `10 13 * * *` | 2.14 |
| HRMS auto attendance + last-sync update [HRMS] | hourly (HRMS's own) | 2.7.1 |

Other daily_long jobs that read attendance (replacement leave grant, overtime measure-pending) run in random order relative to self-heal and re-scan their windows nightly — **04**. The scheduler must be enabled on the site for any of this to run.

---

### 2.16 Roles summary

| Action | Roles |
|---|---|
| Register/edit Biometric Device, queue bridge commands | HR Manager, System Manager (HR User read-only) |
| Bridge endpoints | Any authenticated user with a valid API key (gate = registered, enabled serial). ADMS `/iclock` is unauthenticated. |
| Attendance Fix create/submit | HR Manager, System Manager |
| Repair from Check-ins, Correct Attendance, Import Punches, Late Excuse from the report, Attendance Fix "Add Employees" roster | HR Manager, System Manager |
| Field Duty create/submit, its Excel template/import | HR Manager, System Manager |
| Attendance Correction Log | read: HR User, HR Manager, System Manager; delete: System Manager only; nobody writes |
| Digest preview | HR Manager, System Manager |

---

### 2.17 The separate apps `attendance_sync` and `biometric_integration`

Both are present on the bench. **avinashgroup_app does not use either**: it imports nothing from them, declares no dependency on them, and its own pipeline (endpoints, doctypes, hooks) is complete without them. Every reference to "attendance_sync" in our code is our own module of that name.

- `attendance_sync` (third-party): a Hikvision pull app with a "Device Configuration" doctype and an hourly job that fetches logs and creates check-ins. Not part of our design — do not rebuild.
- `biometric_integration`: our predecessor app. It has its own "Biometric Device" doctype (same name as ours), its own K40 bridge script posting to its own endpoint, and Attendance hooks (before_save deviation fields rounded to the nearest minute; before_submit "adjust out time up to shift end when approved"; on_update "auto-submit when out ≥ shift end"). Not part of our design — do not rebuild.

Unclear from the code: whether either app is still *installed* on the working site (that is site data, not code). If `biometric_integration` were installed, its Attendance hooks would also run and its deviation rounding would conflict with ours; the two Biometric Device doctypes would also clash. A re-implementation should have only our pipeline.

---

### 2.18 Edge cases and known landmines

- **Calendar-day grouping** breaks a genuine night shift (20:00→04:00 would split into two days). All current shifts are day shifts; the correction tools refuse overnight shifts.
- **Unregistered serial on ADMS** is acknowledged with `OK: 0` — the device will not resend. On the bridge path it is a 403 and the bridge retries.
- **Empty user ID / timestamp** records vanish silently (counted nowhere); bad timestamps are "skipped".
- **Near-duplicates count as synced** in the totals although not stored.
- **Last Sync Time is stamped even when 0 punches were stored** (any ingest call for a known serial).
- **Bridge commands never time out** (Running forever if a bridge dies mid-command).
- **`sync_day` writes bypass validate**: an earlier punch arriving later does not undo a late half day; a later IN does not create one. Use Repair or a correction.
- **Self-heal requires auto attendance on** the shift (plus last sync, plus the window closed); if auto attendance is off it does nothing. Repair has no such gate.
- **Attendance Fix skips holidays** (employee/company list) and never builds holiday-work attendance; it is the only path that marks Absent from empty days. With "consider unmarked attendance as Present" in Payroll Settings, running it over a period with missing punches turns paid days into unpaid ones.
- **Different holiday-list precedence**: our code uses employee list → company default; HRMS auto attendance and the digest prefer the Shift Type's list.
- **Leave day inside a shift-correction range** (not the clicked day) is not refused; it keeps its row with only the shift field changed.
- **Late rule compares raw seconds**, Late Entry is floored (11:00:30 = half day yet "120 min late").
- **Heartbeat first check** sends a "recovered" mail when the stored status was blank.
- **Field Duty To must be after From** on the same date — no duties across midnight.
- **The digest's Not Seen Today ignores employees without a Shift Assignment** (Default Shift only).
- HRMS `mark_attendance_and_link_log` swallows validation errors and poisons punches; our repair tools pass `include_skipped` to use them anyway (Attendance Fix does not).

---

### Re-implementation checklist for this area

1. Make `Employee.attendance_device_id` non-unique (plain index) and add the Employee validate rule "unique within company".
2. Add `custom_company` (fetched from employee) and the six HR-correction stamp fields to Employee Checkin; the four deviation Duration fields, Late Excused and its reason (both Allow on Submit) to Attendance; the five correction stamp fields to Shift Assignment. (Worked on Holiday comes with **04**; Half Day If Late By with **03**.)
3. Create Biometric Device (+ Alert Recipient child used twice, + Allowed Employee child) with the allow-list validation and the Force Bridge Sync button; Biometric Device Command.
4. Implement the device gate, then `receive_attendance`, heartbeat `ping`, `poll_commands` (atomic claim), `report_command_result` (idempotent), `enqueue_command`.
5. Implement `process_attendance_records`: grouping, per-group savepoint, two-step employee resolution, threshold de-duplication against kept punches, plain IN/OUT alternation, suppression flag for per-check-in hooks, device counters, result lists with `user_id_timestamp` ids, commit.
6. Optionally implement the `/iclock` ADMS renderer (always 200 plain text, exact config block).
7. Implement `compute_shift_deviations` (floor to minute, early-closure end, half-day-leave halves around the midpoint 30-minute break) and the roster lookup (dated assignment, else Default Shift).
8. Implement `refresh_attendance_values` (precision-rounded compare/write, never status) and `sync_day` (policy 3.4 first, past days, Present/Half Day only, link orphans, clear skip flags).
9. Register Attendance validate hooks in order: holiday flag → field-duty Present → shift + deviations → late half day (with excuse undo, holiday exemption) → came-in-on-leave; plus the two Update-after-Submit hooks for Late Excused.
10. Implement `reconcile_employee_day` exactly per the table in 2.7.2 on top of HRMS's `get_attendance`, `mark_attendance_and_link_log`, `mark_attendance`.
11. Implement the nightly self-heal (45-day window, 3000 groups, gates, no Absent, no holiday skip) and the Attendance form (check-in log, Repair from Check-ins).
12. Create Attendance Fix (+ Employee, + Device children) with BS-month period, validation, background worker, progress, counters and log.
13. Implement Leave Application on_submit / on_cancel hooks for policy 3.4 and re-marking after cancel.
14. Create Attendance Correction Log (immutable, list colours) and `log_correction`.
15. Implement the correction module: guards, punch move/add rules with device-reading preservation, pinning + rebuild, late-excuse carry-over, overtime and replacement-leave follow-ups, shift correction carving + stamps; the `correct_day` endpoint; the Employee Checkin hooks (before_validate detach, after_insert, on_update, after_delete) with background deferral under import; report read-back helpers.
16. Add the Correct Attendance and Late Excuse dialogs and the Import Punches dialog/template/reader/importer to Monthly Attendance BS (**09** for the report itself); `set_late_excuse` endpoint.
17. Create Field Duty (+ Row) with validation, submit/cancel procedure, effective-time function used by every measurement, the Attendance validate hook, report remarks helper and the Excel template/import.
18. Schedule: heartbeat hourly, self-heal daily (long queue, midnight), digest at 13:10; implement both emails and the 3-sheet workbook exactly.
19. Configure every Shift Type for "Alternating entries" and first-in/last-out hours (**03**), register devices with serial + company + recipients, fill every employee's Attendance Device ID and shift, and enable the scheduler.
20. Run the test scenarios in 2.4.4, 2.6, 2.9.3, 2.9.5, 2.11.7 and 2.12.1 as acceptance tests.
