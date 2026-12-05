# Islamabad historical coverage audit

Backfill location is Islamabad, Pakistan (33.6844° N, 73.0479° E). Source and storage time use UTC. Display analysis uses Asia/Karachi.

## Live boundary probes

- **ERA5 earliest documented day, 1940-01-01.** The live endpoint returned a temperature at 00:00 UTC. Liquid rain and total precipitation were null for the first five hours and first populated at 05:00 UTC. The source is hourly reanalysis on the approximately 25 km ERA5 grid. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- **CAMS August 2022 boundary.** The August 1–31 probe first returned modeled UV and pollutant concentrations on August 4 at 00:00 UTC. The first populated modeled US AQI and the earliest hour with all requested CAMS audit metrics were August 5 at 00:00 UTC. Some early ozone hours were missing. The global product is natively three-hourly at about 45 km. The API's hourly output can contain temporally interpolated modeled values. [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api)
- **Recent boundary.** The last jointly populated hour was 2026-11-28 23:00 UTC. The ERA5 endpoint returned 120 newer hourly timestamps for November 29 through December 3 with null temperature, liquid rain and total precipitation, while CAMS returned populated AQI, UV and PM2.5 through December 3 at 23:00 UTC. These newer probe rows are outside the persisted joint backfill.

## Persisted window and metric missingness

The inclusive window is **2024-12-01 00:00 UTC through 2026-11-28 23:00 UTC** (728 days). Small live samples at both ends validated the requested variables and units before the full download. The archive contains **34,944 source records** (17,472 each from ERA5 and CAMS) across **17,472 aligned UTC hours**. No source-days were incomplete and there were zero duplicate city/source/hour keys. The table uses the expected hourly grid as its denominator.

| Metric | Units | Provenance | Available hours | Missing |
| --- | --- | --- | ---: | ---: |
| Temperature | °C | ERA5 reanalysis | 17,472 | 0.00% |
| Total precipitation | mm per preceding hour | ERA5 reanalysis | 17,472 | 0.00% |
| Liquid rain amount | mm per preceding hour | ERA5 reanalysis | 17,472 | 0.00% |
| Rain occurrence | Binary, liquid rain > 0 mm | Derived from ERA5 | 17,472 | 0.00% |
| Relative humidity | % | ERA5 reanalysis | 17,472 | 0.00% |
| Wind speed | km/h | ERA5 reanalysis | 17,472 | 0.00% |
| Wind direction | Degrees | ERA5 reanalysis | 17,472 | 0.00% |
| Surface pressure | hPa | ERA5 reanalysis | 17,472 | 0.00% |
| Modeled AQI | US AQI | CAMS archived forecast | 17,472 | 0.00% |
| UV Index | Dimensionless index | Modeled value from the CAMS API | 17,472 | 0.00% |
| PM2.5, PM10, CO, NO₂, SO₂, O₃ | µg/m³ each | CAMS archived forecast | 17,472 each | 0.00% each |
| Independent station AQI and pollutant concentrations | Station-defined | No licensed station series collected | 0 | 100.00% |
| Observed rain probability | — | Rain occurrence is the label for probability estimation | — | Not applicable |

CC BY 4.0 data from Open-Meteo, ECMWF ERA5 and Copernicus CAMS. The keyless hosted service was used for non-commercial internship work. The raw and prepared files are ignored local artifacts. AQICN's live feed was excluded from the archive. Obtain applicable permission and audit station identity, gaps and overlap before using station data to evaluate accuracy. [Open-Meteo terms](https://open-meteo.com/en/terms), [AQICN terms](https://aqicn.org/api/tos/)

These archives support EDA and modeled-reference labels. Their valid timestamps do not establish the values that could have been known at those times. The point-in-time replay uses actual capture timestamps and requires known issue times for forecasts. An immutable as-issued archive or prospective collection is still required for historical serving parity.

The feature-phase recheck used small live forecast and historical probes, then reused all 1,456 source-day partitions for the established window. No archive days were downloaded again and none were incomplete. Prospective snapshots are now stored separately. Only these independently captured live forecasts can use the project's own receipt timestamp as evidence of availability when the upstream issue time is missing.

The [predictor archive audit](predictor_coverage.md) adds a separate IFS weather cohort with conservative reconstructed release times. The original dates, metric coverage and provenance in this report are unchanged.
