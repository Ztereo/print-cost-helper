# Validation record — 5 December 2026

Version: **0.2.1** (English copy update; calculation behaviour unchanged from 0.2.0). Target repository: **Ztereo/print-cost-helper**.

## Completed locally for the 0.2.0 functional baseline

- **63 calculation/adapter tests passed**, covering energy/tariff boundaries, idle exclusion, missing measurements, failed jobs, saved history, unit conversion and currencies.
- **6 tests with Home Assistant 2026.12.0 and the official pytest-homeassistant fixtures passed**: setup fields, explicit currency-conversion requirements, rejection of watts as energy, duplicate-printer prevention, creation/unloading of nine sensors and adding the plug in options.
- Ruff code checks and formatting checks passed.
- Python, JSON, YAML, manifest fields, English translations, action labels, package layout and brand image dimensions were checked locally.
- The build verifies ZIP integrity and emits SHA-256 checksums for the packages.

The Home Assistant fixture checks ran on Python 3.14.10 in an isolated Windows test environment. A **local-only test-host shim** allowed import of POSIX runner modules and Windows' internal loopback socket pair; POSIX locking/resource functions would raise if called. Integration APIs were not replaced. This is useful API validation, not a Linux/HA OS system test. The shim is outside the distributed repository.

## Checks provided in GitHub Actions

- The same Home Assistant tests on Linux against matching official fixtures for **2026.11.0 and 2026.12.0**.
- Official **hassfest** and **HACS/Marketplace** validation without ignored checks.
- Package and accounting tests before the manually requested release can be published.

These public-repository and Linux checks have **not** been run from this local chat. Their result depends on the uploaded repository and its description, topics, issues and visibility. Read the actual Actions results before publishing. The in-development standalone hassfest source package is not claimed to have passed locally.

## Still required

- The real A1/smart-plug measurement checklist in [ACCEPTANCE.md](ACCEPTANCE.md).
- An actual public GitHub upload and successful repository-side validation.
- A published release for version 0.2.0.
- Separate catalogue submission and acceptance if automatic Marketplace search discovery is desired.

Neither hardware cost precision, public release nor catalogue approval is asserted by this validation record.

## 0.2.1 copy update

Only English copy, a test fixture entity name, comments and release metadata changed. The existing runtime calculation and source compatibility are unchanged. JSON/YAML, formatting, publication metadata and archive integrity are checked again when building this patch package. The functional test results above refer to the unchanged 0.2.0 baseline.
