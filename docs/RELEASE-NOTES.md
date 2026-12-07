## Print Cost 0.2.3

Printer status now ends the job and immediately retains its cost estimate for you to note down.

- At `finish`, keep the measured cost, electricity, filament and energy visible in both the current and last-print sensors.
- Keep the completed job on the current display until the printer starts its next job. Last-print sensors remain available during the next job too.
- If a final energy reading is still pending, show the provisional amount with `cost_status: pending_energy`, `energy_settled: false` and **Print ended; awaiting final energy reading**.
- Update the retained amount automatically when the next real energy report arrives. Allocation ends at the printer's end timestamp; whole idle intervals are excluded.
- Preserve the completed display across a reload. Genuine missing prices or measurement gaps still prevent a complete cost.

**Install after the current print has ended.** Keep the existing integration entry. Restarting or reloading during a running print still marks its monitoring gap as incomplete.

A displayed amount can now be provisional. Automations requiring settled costs must check `energy_settled: true` as well as a numeric total, currency and measurement quality.
