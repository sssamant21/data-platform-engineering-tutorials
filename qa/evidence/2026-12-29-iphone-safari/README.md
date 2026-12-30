# iPhone Safari automated validation — PASS

## Release disposition

**Complete.** No publication blocker was identified by this automated test. Keep the existing tutorial websites published. This is a scoped browser QA result, not a certification of all website behavior.

- Report saved: 2026-12-29 23:34:20 EST (2026-12-30 04:34:20.244 UTC).
- User-reported device: physical iPhone; report user agent identifies iPhone Safari (Version/27.2 as reported; not independently verified).
- Viewport: 440 CSS pixels for every result.
- Inventory/check version: `tutorial-check-f622e411389d294a`.
- Evidence: [original unmodified JSON](tutorial-device-check.json).
- SHA-256: `c5ac97c4655032d87684e16eb9a38a3a34e2fd41e503fbc45c36cd8fc809643f`.
- Repository implementation reviewed: [device checker](../../../portal/device.js) and [manifest generator](../../../portal/device.py).

## Results

| Tutorial inventory | Unique pages checked | Flagged pages |
| --- | ---: | ---: |
| sql-tutorials | 214 | 0 |
| postgresql | 233 | 0 |
| mongodb-enterprise | 83 | 0 |
| snowflake | 104 | 0 |
| redis-enterprise | 83 | 0 |
| kafka | 125 | 0 |
| **Total** | **842** | **0** |

All 842 reported inventory entries were checked, every path is distinct and every error array is empty. This establishes coverage of the checker inventory, not necessarily every URL on the site.

## Automated checks implemented

The checker loads each listed reading page in an iframe. It checks document width/overflow, heading and navigation presence, programmatic drawer opening/closing (where applicable), expected table/code/diagram DOM counts, visible content bounds, programmatic horizontal scrolling, link syntax, same-origin destinations against the generated manifest, and same-page fragment targets. It flags timeouts and inspection errors.

## Remaining limitations

- No independent manual visual inspection of all pages or physical touch gesture testing.
- No automated clipboard/copy-button or interactive search execution test in this report.
- No external destination HTTP validation, or exhaustive cross-page anchor validation.
- No landscape, different iPhone viewport, physical Android, Firefox, or desktop Safari coverage established by this report.
- No formal WCAG/accessibility audit or comprehensive performance measurement.
- Report metadata is browser-reported; device identity and report integrity at time of creation were not independently attested.

These limitations are not failures identified by this test. Re-run the device checker after changes affecting the reading-page inventory, layout, navigation, or checker version. Preserve previous evidence for traceability.

## Status tracker

| QA task | Status |
| --- | --- |
| Preserve original mobile evidence | Complete |
| Automated iPhone Safari inventory validation | Complete — PASS |
| Resolve flagged pages | None reported |
| Existing website publication | Retain; this record does not modify site source |
| Additional manual and device checks | Not established by this report |
