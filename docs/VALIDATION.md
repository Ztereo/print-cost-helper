# Validation record — 7 December 2026

Version: **0.2.2**. Target repository: **Ztereo/print-cost-helper**.

## Completed locally

- **68 calculation/adapter tests passed**, including five new regressions for fractional timestamp boundaries, real tariff gaps, recovery of old rounding residuals, preservation of real missing energy and strict treatment of small real gaps in new ledgers.
- The old code reproduced false unpriced energy in 6 of 25 sampled fractional-timestamp pairs across a covered tariff boundary. With the correction, all 25 remain fully priced.
- **6 tests with Home Assistant 2026.12.0 and official pytest-homeassistant fixtures passed**: setup fields, explicit currency-conversion requirements, watts rejection, duplicate-printer prevention, creation/unloading of nine sensors and adding the plug in options.
- Ruff code checks and formatting checks passed.
- Python, JSON, YAML, manifest fields, English translations, action labels, package layout and brand image dimensions were checked locally.
- The build verifies ZIP integrity and emits SHA-256 checksums.

The Home Assistant fixture checks ran on Python 3.14.10 in an isolated Windows test environment. A **local-only test-host shim** allowed import of POSIX runner modules and Windows' internal loopback socket pair; POSIX locking/resource functions would raise if called. Integration APIs were not replaced. This is API validation, not a Linux/HA OS system test. The shim is outside the distributed repository.

## Saved-print recovery

The regression tests preserve a saved print's identifier, measured energy and known electricity charges while repairing an old numerical pricing remainder. Only legacy ledgers without calculation version 2 receive the cleanup, and only for positive unpriced energy up to `1e-12 kWh`. Real missing energy above that limit remains incomplete, and new version-2 ledgers keep even smaller real missing energy visible.

Update after a current print finishes and the meter reports again. Reloading mid-print still creates the existing monitoring-gap flag because status boundaries during downtime cannot be proven. This correction does not clear unrelated gaps or reconstruct missing tariff data.

## GitHub and physical checks

The repository workflows also run these Home Assistant tests on Linux, official hassfest and HACS/Marketplace checks without ignored rules. The **0.2.2** checks have not been run on the public repository from this local chat; run them after uploading the correction and before publishing the new release.

Real A1/smart-plug measurement validation remains described in [ACCEPTANCE.md](ACCEPTANCE.md). Local tests do not assert physical cost precision or Marketplace catalogue approval.
