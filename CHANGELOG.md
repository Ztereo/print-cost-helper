# Changelog

## 0.2.3 — 2026-12-07

- Use printer status to end a job and immediately retain the measured cost estimate in the current and last-print sensors. The current view starts a new calculation only when the printer starts its next job.
- Display provisional costs while awaiting a real energy reading after the end, with `cost_status: pending_energy` and a clear tracking status. Update the estimate when that reading arrives, without charging whole idle intervals to the job.
- Preserve the retained display across a reload after completion. Genuine measurement gaps, missing prices and missing filament remain visible as incomplete data.
- Add real Home Assistant lifecycle tests for finish, idle, delayed energy, source outages, reload and a subsequent print.

Install after the current print ends. Keep the existing integration entry and ledger.

## 0.2.2 — 2026-12-07

- Fix microscopic unpriced-energy remainders caused by float subtraction across tariff boundaries. Energy and price durations now use consistent decimal timestamp arithmetic.
- Repair old roundoff remainders up to 1e-12 kWh when loading an existing ledger, preserving job IDs, measured energy and recorded charges. Genuine missing-price energy remains visible.
- Add regression tests for fractional timestamps, actual tariff gaps and old-ledger recovery.

Update after the current print has finished and the plug has reported at least once after its end. Keep the existing integration entry and ledger.

## 0.2.1 — 2026-12-05

- Use provider-neutral English wording for electricity price entities throughout setup, options, validation messages and documentation.
- Keep the existing timestamped schedule requirements and calculation behaviour.
- Clarify that a compatible print-job weight entity in g or kg is required; a general printer/status entity cannot be used as print weight. Prusa setups without such an entity are not supported.

## 0.2.0 — 2026-12-05

### Distribution

- Prepare the integration for `Ztereo/print-cost-helper` and Home Assistant Marketplace.
- Add local brand images, repository metadata, Marketplace installation links and publishing instructions.
- Ship the English `translations/en.json` used by custom integrations without a redundant `strings.json`.
- Run package, Home Assistant, hassfest and HACS checks from GitHub Actions.
- Add a manually triggered release workflow that waits for checks before creating a release.

### Existing behaviour

- English setup with an explicitly chosen electricity price sensor and currency; EUR is the default.
- Optional cumulative-energy sensor, so a smart plug can be added later.
- Per-print electricity and filament accounting with saved currencies and explicit manual exchange rates.

This is the first Marketplace-oriented release. Real printer measurements still need validation before relying on a result as an actual cost.

## 0.1.0 — 2026-11-26

- Initial local prototype, accounting engine, English configuration, sensors, history and filament correction.
