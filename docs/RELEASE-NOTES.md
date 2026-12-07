## Print Cost 0.2.2

**Update after the current print has finished and the energy meter has reported again.** Keep the existing integration entry; do not remove and re-add it. Reloading or restarting while a print is active still marks its missing monitoring boundaries as incomplete.

This release fixes a rounding error that could change a running print to **Incomplete measurements** after an electricity tariff boundary, even though its energy and prices were available. The electricity and total price could then appear as **Unknown**.

- Compute meter, job and tariff durations consistently from decimal timestamp endpoints.
- Repair microscopic unpriced-energy remainders from older ledgers (at most 1e-12 kWh) on load. Preserve measured energy, known electricity charges and print IDs.
- Keep real missing price periods incomplete. New ledgers do not use the legacy cleanup tolerance.
- Add regression tests for this failure, genuine tariff gaps and recovery of saved prints.

After updating, an affected completed print with only a legacy rounding remainder can display its cost again. This does not reconstruct genuine missing electricity prices or missing printer-status boundaries.
