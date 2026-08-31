# STK Comparison Run

- Run ID: `corrected_smoke`
- STK: `STK v11.2.0`
- Scenario: `Scenario6` (pre-existing, not recreated, not saved)
- STK control: Python TCP Connect only; one connection for the full run
- Result: 5 pass, 5 fail, 0 blocked

| No. | Case ID | Function | Status |
|---:|---|---|---|
| 2 | OD-002 | J2 | Fail |
| 5 | CV-001 | OE2RV | Pass |
| 6 | CV-002 | RV2OE | Pass |
| 8 | AD-001 | YPR2EULER | Fail |
| 10 | AD-003 | EULERDYNAMICS | Fail |
| 14 | SE-004 | SUN INTENSITY | Fail |
| 15 | SE-005 | POWER CONSIDERING THERMAL | Pass |
| 16 | SE-006 | SUN RADIATION PRESSURE | Fail |
| 17 | AC-001 | ACCESS PROPAGATION | Pass |
| 18 | AC-002 | ACCESS INTERPOLATION | Pass |

Each case directory contains `inputs.json`, raw STK Data Provider CSV files, SDCTwin CSV output, `stk_commands.txt`, and `comparison.json`.
