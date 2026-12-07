# Print Cost

An experimental Home Assistant custom integration that calculates the cost of individual Bambu Lab print jobs from filament estimates, a smart plug's measured energy and time-varying electricity prices.

**A compatible print-job weight entity is required.** Your printer integration must expose the filament weight of the print job in grams or kilograms. A general printer or status entity cannot be used in the print-weight field. Prusa setups that do not expose a compatible print-job weight entity are not supported.

The interface and documentation are in English. Choose an **electricity price entity** and **accounting currency** during setup. **EUR is the default currency.** There is no hardcoded electricity entity or printer serial number.

Version: **0.2.3**, targeting **Home Assistant 2026.11 or newer**. Maintained by [Ztereo](https://github.com/Ztereo). Prepared for installation from [Ztereo/print-cost-helper](https://github.com/Ztereo/print-cost-helper) in the built-in Marketplace. Public catalogue inclusion is a separate submission. See [validation status](docs/VALIDATION.md) and the [physical-device acceptance checklist](docs/ACCEPTANCE.md).

## What it does

- Starts on Bambu `prepare`, `running` or `pause`; finishes on `finish` or `failed`.
- Includes the job's preparation, heating and pauses. Idle periods between jobs are excluded by timestamp overlap.
- Combines cumulative energy deltas with hourly or 15-minute electricity price schedules.
- Calculates filament cost from grams and the price per kilogram you enter.
- Exposes separate current/last print sensors for total estimate, electricity, filament and energy, plus tracking status.
- Saves a history of 100 settled prints, any prints awaiting a final energy reading and the active print.
- Allows actual filament usage to be supplied after a print, including failed prints.
- Stores currency, source currency, conversion rate and filament price with each print.

The integration reads existing Home Assistant entities. It does not connect directly to Bambu, control the printer, switch the plug or fetch exchange rates.

## Required sources

| Input | Required | Expected data |
| --- | --- | --- |
| Bambu Print status | Yes | Raw states including `prepare`, `running`, `pause`, `finish`, `failed`, `idle` |
| Print-job weight entity | Yes | Filament weight for the print job in grams (`g`) or kilograms (`kg`); a general printer/status entity is not sufficient |
| Bambu Task name | No | Print job name |
| Electricity price entity | Yes; chosen in setup | A timestamped hourly or quarter-hourly price schedule, currency and price units |
| Accounting currency | Yes; chosen in setup | EUR by default; DKK, USD, GBP, SEK, NOK and other supported currencies can be selected |
| Smart plug energy sensor | Can be added later | Cumulative energy in Wh, kWh or MWh; not instantaneous power in W |
| Filament price per kg | Yes | Your real purchase cost, in the selected accounting currency |
| Manual exchange rate | When currencies differ | Accounting currency units per **one source currency unit** |

Use a dedicated energy meter for the printer. A separate dryer or other appliance on the same meter would be charged to the print while the job is active. Frequent, fine-resolution cumulative energy reports reduce the uncertainty around job and tariff boundaries.

Print Cost uses electricity price entities already available in Home Assistant. Select the entity you want to use during setup. It must provide a compatible timestamped price schedule, currency and price units.

For compatibility, the current version reads `raw_today` and optional `raw_tomorrow` attributes containing `hour` and `price` records. Timestamps must include a time zone. An entity exposing only its current numeric price does not provide the schedule needed by this version.

<!-- ha-marketplace:exclude-start -->
## Install from Marketplace

[![Open Print Cost in your Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Ztereo&repository=print-cost-helper&category=integration)

Once this repository is public:

1. Open **Settings → Marketplace → Add from link** in Home Assistant.
2. Enter `https://github.com/Ztereo/print-cost-helper` and choose **Integration** if asked.
3. Open **Print Cost** and select **Install**. Connect GitHub if Home Assistant asks.
4. Open the integration setup after installation, or use **Settings → Devices & services → Add integration → Print Cost**.
5. On updates, follow Home Assistant's restart prompt when one is shown.

The repository can be installed from its link before it is accepted into the default searchable catalogue. This is a Home Assistant integration, not an app-store/Docker application.

### Manual fallback

Extract the manual installation ZIP and copy `custom_components/print_cost` to the same folder in your Home Assistant configuration. Restart Home Assistant, then add **Print Cost** under Devices & services. Do not copy the full repository into `custom_components`.
<!-- ha-marketplace:exclude-end -->

## Setup

Choose your printer's **Print status**, **Print weight** and optional **Task name** sensors. A single Bambu printer may be suggested. Explicitly select an **Electricity price entity** and **Currency**; EUR is the default. Enter the filament purchase price per kg in that currency, and a manual conversion rate if the electricity source uses another currency.

The **Print weight** field requires a separate entity reporting the filament weight of the print job in `g` or `kg`. If your printer integration does not expose that entity, the printer cannot be configured with this version of Print Cost. Compatible Bambu print-status states are also required.

Leave **Smart plug: cumulative energy** empty until you have a compatible meter. Add it later through **Configure**, while the printer is idle. Without it, filament can be estimated but electricity and total costs remain unknown. No YAML configuration is needed.

## Currency and electricity prices

The electricity price entity and currency are both required setup fields. EUR is suggested; you can select DKK to keep a DKK electricity source and DKK filament prices in the same currency.

If you select EUR and the source reports DKK, enter a rate expressed as **EUR per 1 DKK**. This rate is manual and remains fixed until you change it. No live exchange rate is fetched or assumed. Enter the filament price directly in EUR in this case; it is not converted a second time. When the source and selected currencies match, no exchange conversion is applied.

Supported accounting currencies: EUR, DKK, USD, GBP, SEK, NOK, CHF, CAD, AUD, NZD, JPY, CNY, PLN, CZK and HUF. Currencies are never relabelled without conversion. Each history record keeps its original currency even if you change the integration later. Filament corrections must use that print's saved currency.

The parser accepts price units per Wh, kWh or MWh, and normalizes supported minor-unit prices such as `øre/kWh` or `cent/kWh` once. It uses the selected electricity price entity's schedule values as supplied. Any tariffs, supplier fees and VAT included in those values are not added again. Configure the entity to represent the electricity price you actually pay; fixed subscription charges are outside this version's scope.

## Calculation and accuracy

```text
print cost = sum(job energy in each price period × price for that period)
           + filament grams / 1000 × filament price per kg
```

Example using one accounting currency throughout: 150 g at 20 per kg costs 3.00 in filament. Using 0.5 kWh at 0.20/kWh and 0.25 kWh at 0.40/kWh adds 0.20 in electricity, for a total estimate of 3.20.

**Measured energy is not the same as perfectly measured cost.** A cumulative meter reports energy for an interval. If a job starts/ends or a tariff changes inside that interval, this integration distributes the delta proportionally by elapsed time, assuming uniform power in that interval. The job is flagged when that happens. It does not charge whole idle intervals to the job, but a sparse interval spanning idle and printing cannot distinguish the actual power profile. Better meter reporting improves this.

**Printer status ends the job.** When the printer reports `finish`, the last calculated cost, electricity, filament and energy values remain visible immediately in both the current and last-print sensors. The current sensors retain this completed job until the printer starts its next job; the last-print sensors remain available during that next job as well. A completed job is no longer active and does not accrue energy from later idle intervals.

If the meter has not yet reported at or after the print's end, the displayed cost is **provisional**: `cost_status: pending_energy`, `energy_settled: false`, and tracking status **Print ended; awaiting final energy reading**. This amount uses the energy measured so far, so it can still change. The next real reading is split at the printer's end timestamp, updates the retained estimate and sets `cost_status: settled` and `energy_settled: true`. If the plug never reports again, the provisional amount remains visible and explicitly pending. Reading an unchanged old state on a timer is not treated as a new measurement. Genuine missing measurements or prices still leave the affected cost unknown.

`Current cost estimate` combines the entire currently reported slicer filament estimate with electricity measured so far. It is neither a forecast of the final electricity cost nor a measurement of filament already extruded. A1/Bambu print weight is a slicer/integration estimate, and may arrive late. Inspect it after a print and correct it if necessary. Include supports, purge and other consumed material when supplying actual grams. This version uses one filament price per print; AMS slots are not priced automatically. Supply a weighted average price for mixed materials if needed.

Failed or interrupted prints require actual filament grams before a total is shown. A slicer's full-job mass is not treated as consumed material for a failed job.

Missing prices are not treated as free electricity. Energy meter resets and missing job boundaries are not guessed away. After a restart during a print, recorded values survive, but the print is conservatively marked incomplete because status transitions during downtime cannot be proven. A missed job cannot be reconstructed from its current state alone.

## Sensors and history

The integration creates nine sensors. Add them to a standard Entities card using Home Assistant's dashboard editor; exact entity IDs depend on your entry name and entity registry.

| Sensor | Meaning |
| --- | --- |
| Current cost estimate | Planned filament cost plus electricity measured so far |
| Current print electricity cost | Priced energy attributed to the current job |
| Current print filament cost | Estimated or supplied grams × saved price/kg |
| Current print energy | Cumulative measured energy attributed to the current job |
| Last print cost | Immediately retained estimate for the last ended job; provisional until energy is settled |
| Last print electricity cost | Measured electricity charge so far, updated when the final energy report arrives |
| Last print filament cost | Filament cost for the last job |
| Last print energy | Measured job energy so far, updated when the final energy report arrives |
| Tracking status | Missing source, idle, preparing, printing, paused, ended, awaiting final energy or incomplete |

Cost sensor attributes include `entry_id`, `job_id`, `currency`, `source_currency`, `exchange_rate`, `filament_basis`, `flags`, `quality`, `cost_status`, `energy_settled`, `known_electricity_cost` and `unpriced_kwh`. No complete history array is copied to every sensor state. There are no `total_increasing` statistics across separate print jobs or currencies.

`cost_status` is `printing`, `pending_energy`, `settled` or `incomplete`. A numeric `total_cost` can be provisional; require `energy_settled: true` before treating an ended job's amount as settled.

Flags:

| Flag | Effect |
| --- | --- |
| `job_boundary_interpolated` | An energy interval was divided at a job start/end; estimate remains available |
| `tariff_boundary_interpolated` | An energy interval crossed a price change; estimate remains available |
| `long_meter_interval` | More than five minutes between energy samples; estimate remains available |
| `missing_meter_at_start` | Start energy is not available; total remains unknown |
| `meter_reset` | Meter decreased during the job; total remains unknown |
| `monitoring_gap` | Monitoring started/restarted during a job; total remains unknown |
| `status_gap` | Printer status was lost during a job; total remains unknown |
| `unconfirmed_end` | An active job returned to idle without an observed finish/failure; total remains unknown |
| `energy_source_unavailable` | A live energy source is missing; live energy/total is hidden until recovery |
| `rounding_residual_corrected` | A microscopic pricing remainder from a pre-0.2.2 ledger was repaired while preserving recorded energy and charges |

`quality` is always `estimate` or `incomplete`, never an assertion of exact physical measurement. Missing tariff periods with nonzero energy also make the result incomplete. Already consumed unpriced energy is not retrospectively repriced in this version.

Version 0.2.2 fixes a rounding error at tariff boundaries that could wrongly mark a fully priced job as incomplete. During upgrade, old unpriced remainders of at most `1e-12 kWh` (3.6 microjoules) are treated as legacy numerical noise; larger missing amounts remain incomplete. New ledgers calculate durations consistently from decimal timestamp endpoints, and do not apply that legacy tolerance to new missing price data. Update after an active print has finished and the meter has reported again, to preserve its observed job boundaries.

## Actions

Use **Developer tools → Actions**. Find `entry_id` and `job_id` in a cost sensor's attributes.

```yaml
action: print_cost.set_filament_usage
data:
  entry_id: YOUR_PRINT_COST_ENTRY_ID
  job_id: YOUR_PRINT_JOB_ID
  grams: 123.45
  # Optional: price/kg in THIS JOB'S saved currency, not a new global currency.
  # price_per_kg: 20
```

`grams: 0` is accepted. Corrections are saved and do not modify recorded electricity charges. A filament correction cannot recover missing energy or missing printer status.

```yaml
action: print_cost.get_history
data:
  entry_id: YOUR_PRINT_COST_ENTRY_ID
```

The response contains `jobs` (newest first) and `active`. Each job includes its own currency. The response's top-level currency is the currently configured accounting currency.

Events `print_cost_job_finished` and `print_cost_job_settled` include the print report and entry ID. The first means the observed job ended; electricity may still be pending. The second means an energy reading has passed the end boundary; it can still carry an incomplete result. Check `total_cost`, `quality`, currency and `energy_settled` before using it for further calculations. These events do not send external messages.

## Development and publication

```console
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python scripts/validate.py --release
python scripts/build.py
```

For real Home Assistant API tests on a supported test host, use Python 3.14 and install `requirements-ha-test.txt`, then run `python -m pytest tests_ha -q`. The calculation/adapter test suite uses a host double; the separate Home Assistant suite uses the official `pytest-homeassistant` package.

GitHub Actions runs package checks, real Home Assistant setup tests, official hassfest and HACS checks on pushes and pull requests. The **Publish release** workflow is manually triggered and waits for all checks before creating the versioned release. No external publication is performed by the local build script.

The source is configured for **Ztereo/print-cost-helper**. Follow [Publishing](docs/PUBLISHING.md) to upload it, set repository topics and description, run validation and publish. Automatic Marketplace catalogue discovery requires a separate submission after the checks and a full release pass. The local package does not claim that public checks or catalogue acceptance have occurred.

Remove the integration through Devices & services to delete its stored print ledger. It does not remove or change Bambu, energy or price integrations.

## Reference implementations

- [Bambu Lab integration](https://github.com/greghesp/ha-bambulab), including its sensor definitions and raw G-code states.
- [Home Assistant config flows](https://contributors.home-assistant.io/core/integrations/config-flow/), [sensor entities](https://contributors.home-assistant.io/core/entities/sensor/) and [HACS integration structure](https://hacs.dev/docs/publish/integration/).

## Next versions

Possible follow-ups after real-device validation: per-AMS-slot material prices, retrospective tariff repricing, CSV export, automatic exchange-rate sensors, and a print-history dashboard. Wear, depreciation, labour, margin and selling price are intentionally outside version 0.2.
