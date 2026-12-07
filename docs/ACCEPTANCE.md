# Real-device acceptance test

This checklist is for the first installation. The local automated tests do not replace these checks.

Before installation, confirm that the printer integration exposes a separate print-job weight entity in `g` or `kg`, as well as compatible print-status states. A general printer/status entity cannot substitute for print-job weight. Prusa setups without a compatible print-job weight entity are not supported.

1. Confirm Home Assistant is 2026.11 or newer. Install the component while the A1 is idle. Choose the three Bambu entities, electricity price source, accounting currency and your actual filament price per kg.
2. Confirm the price source has `raw_today` records with `hour` (a timezone-aware timestamp) and `price`, plus currency and price unit attributes. Make sure the price source includes the tariffs and VAT you intend to pay for. Forecast values are not used.
3. With no plug configured, expect `Waiting for energy sensor`. A print can have a filament estimate, but no electricity or total cost. Old jobs cannot have their missing energy recovered by adding a plug later.
4. Once the plug is installed and the printer is idle, select its cumulative energy entity in integration options. Verify that its unit is Wh, kWh or MWh and record the starting meter value. Keep the printer alone on that meter.
5. Print a small, known single-material file. Confirm one job starts at preparation, the task name appears, the grams match Bambu's print weight and the active energy rises. Account for the meter's reporting delay.
6. Pause and resume. Confirm the same `job_id` remains and there is only one history entry after finishing. Power during the job's pause is attributed to the job.
7. Finish the print. Confirm the current and last-print sensors immediately retain its measured estimate. Before the next real energy reading, expect `cost_status: pending_energy`, `energy_settled: false` and the pending-energy tracking status. After the report, confirm the retained amount updates and `energy_settled` becomes true. Compare attributed energy with the meter readings. A report spanning the boundary is prorated and flagged.
8. Leave the printer idle. The finished print's settled energy and charges must stop changing and remain visible. Start the next print: the current view must switch to the new job while the last-print sensors retain the previous job.
9. Run a print across an hourly or quarter-hourly tariff change. Compare price × energy in each interval with the source schedule. Do not compare only total energy × the final tariff.
10. If using different currencies, compare the converted tariff with source tariff × your configured rate. Filament is already in the selected accounting currency. After changing settings between jobs, confirm earlier history records still have their saved currency.
11. Cancel a small test job if practical. Expect missing filament cost until actual consumed grams are supplied using `set_filament_usage`. Include discarded material, not just the finished object.
12. Check a transient unavailable plug reading does not reset the counter or invent free energy. A decrease in the cumulative meter must flag the affected print incomplete.
13. Restart Home Assistant during a noncritical test print only if you want to validate recovery. The ledger should survive and the job should be marked incomplete because status boundaries during downtime are unknown.

For a problem report, include HA version, component version, relevant sensor attributes, the saved print report and the source integration versions. Redact printer serials, IP addresses and personal task names before sharing publicly.
