# Validation record — 7 December 2026

Version: **0.2.3**. Target repository: **Ztereo/print-cost-helper**.

## Completed locally

- **69 calculation/adapter tests passed**, including immediate provisional totals at printer finish, delayed energy allocation and preservation of genuinely incomplete measurements. Existing currency, tariff-boundary and legacy-rounding regressions remain covered.
- **8 tests with Home Assistant 2026.12.0 and official pytest-homeassistant fixtures passed**. Two lifecycle tests exercise actual entity events: printer preparation/running/finish, retained current/last sensor states, idle, a delayed energy sample, an idle source outage, the next print, service history and reloading after completion. Six existing setup/validation tests remain included.
- Ruff, formatting, package metadata and archive integrity are checked by the release build and the GitHub workflow.

The local Home Assistant checks use Python 3.14.10 in an isolated Windows test environment. A local-only host shim permits POSIX runner imports and Windows' internal asyncio wake-up socket pair. Integration APIs are not replaced. The shim is outside the distributed repository. GitHub runs the Home Assistant tests on Linux for 2026.11.0 and 2026.12.0, plus official hassfest and Marketplace checks, before release publication. See [Actions](https://github.com/Ztereo/print-cost-helper/actions) for the result on the published commit.

## Cost visibility and settlement

Printer status closes the active job. Sensor display retention does not leave the job active, add idle energy, invent a meter sample or suppress genuine gaps. A provisional numeric total carries `cost_status: pending_energy` and `energy_settled: false`. A real report after the end updates the retained amount and marks energy settled. The original source interval is still prorated at the printer boundary.

Completed jobs and the display survive reload. A reload during an active print still marks a monitoring gap. Existing ledgers need no schema migration; the prior calculation-version-2 rounding fix remains in place.

## Physical checks

Physical acceptance checks are described in [ACCEPTANCE.md](ACCEPTANCE.md). Verify immediate display retention when the printer finishes and compare it with the settled amount after a delayed smart-plug report. Automated tests do not assert physical cost precision or Marketplace catalogue approval.
