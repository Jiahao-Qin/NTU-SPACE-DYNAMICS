# STK Comparison Run

- Run ID: `full_20260831`
- STK: `STK v11.2.0`
- Scenario: `Scenario6` (pre-existing, not recreated, not saved)
- STK control: Python TCP Connect only; one connection for the full run
- Result: 8 pass, 7 fail, 3 blocked

| No. | Case ID | Function | Status |
|---:|---|---|---|
| 1 | OD-001 | TWOBODY | Pass |
| 2 | OD-002 | J2 | Fail |
| 3 | OD-003 | SGP4 | Pass |
| 4 | OD-004 | HPOP | Pass |
| 5 | CV-001 | OE2RV | Fail |
| 6 | CV-002 | RV2OE | Blocked |
| 7 | CV-003 | ECI2ECEF | Pass |
| 8 | AD-001 | YPR2EULER | Fail |
| 9 | AD-002 | EULER2YPR | Fail |
| 10 | AD-003 | EULERDYNAMICS | Fail |
| 11 | SE-001 | SUN POSITION ANALYTICAL | Pass |
| 12 | SE-002 | SUN POSITION EPHEMERIS | Pass |
| 13 | SE-003 | SUN BETA ANGLE | Pass |
| 14 | SE-004 | SUN INTENSITY | Fail |
| 15 | SE-005 | POWER CONSIDERING THERMAL | Pass |
| 16 | SE-006 | SUN RADIATION PRESSURE | Fail |
| 17 | AC-001 | ACCESS PROPAGATION | Blocked |
| 18 | AC-002 | ACCESS INTERPOLATION | Blocked |

Each case directory contains `inputs.json`, raw STK Data Provider CSV files, SDCTwin CSV output, `stk_commands.txt`, and `comparison.json`.
