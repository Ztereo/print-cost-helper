## Print Cost 0.2.1

The first Marketplace-oriented release for tracking electricity and filament costs per Bambu Lab print.

- English setup with a required electricity price entity and currency choice. EUR is the default.
- Requires a compatible entity reporting the print job's filament weight in grams or kilograms. A general printer/status entity cannot be used in that field; Prusa setups without a print-job weight entity are not supported.
- Optional cumulative-energy sensor; add your smart plug later in integration options.
- Hourly and quarter-hourly schedules from compatible electricity price entities, unit normalization and explicit manual currency conversion.
- Separate current/last print costs, saved history and actual filament correction.
- Local light/dark brand images, publication metadata and gated release workflows.

The calculation is an estimate: Bambu filament mass is slicer data, and meter intervals spanning a job or tariff boundary are prorated. Missing measurements remain visible. Check the README and real-device acceptance checklist before relying on a result as an actual cost.

The repository is installable by Marketplace link once public. Inclusion in the searchable default catalogue is a separate submission.
