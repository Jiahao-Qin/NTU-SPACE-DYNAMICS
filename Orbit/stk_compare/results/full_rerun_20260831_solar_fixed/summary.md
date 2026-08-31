# STK Comparison Run

- Run ID: `full_rerun_20260831_solar_fixed`
- STK: `STK v11.2.0`
- Scenario: `Scenario6` (pre-existing, not recreated, not saved)
- STK control: Python TCP Connect only; one connection for the full run
- Result: 15 pass, 0 fail, 0 blocked

| No. | Case ID | Function | Status |
|---:|---|---|---|
| 1 | OD-001 | TWOBODY | Pass |
| 2 | OD-002 | J2 | Pass |
| 3 | OD-003 | SGP4 | Pass |
| 4 | OD-004 | HPOP | Pass |
| 5 | CV-001 | OE2RV | Pass |
| 6 | CV-002 | RV2OE | Pass |
| 7 | CV-003 | ECI2ECEF | Pass |
| 8 | SE-001 | SUN POSITION ANALYTICAL | Pass |
| 9 | SE-002 | SUN POSITION EPHEMERIS | Pass |
| 10 | SE-003 | SUN BETA ANGLE | Pass |
| 11 | SE-004 | SUN INTENSITY | Pass |
| 12 | SE-005 | POWER CONSIDERING THERMAL | Pass |
| 13 | SE-006 | SUN RADIATION PRESSURE | Pass |
| 14 | AC-001 | ACCESS PROPAGATION | Pass |
| 15 | AC-002 | ACCESS INTERPOLATION | Pass |

Each case directory contains `inputs.json`, raw STK Data Provider CSV files, SDCTwin CSV output, `stk_commands.txt`, and `comparison.json`.
