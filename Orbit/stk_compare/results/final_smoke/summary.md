# STK Comparison Run

- Run ID: `final_smoke`
- STK: `STK v11.2.0`
- Scenario: `Scenario6` (pre-existing, not recreated, not saved)
- STK control: Python TCP Connect only; one connection for the full run
- Result: 2 pass, 1 fail, 0 blocked

| No. | Case ID | Function | Status |
|---:|---|---|---|
| 10 | AD-003 | EULERDYNAMICS | Pass |
| 15 | SE-005 | POWER CONSIDERING THERMAL | Pass |
| 16 | SE-006 | SUN RADIATION PRESSURE | Fail |

Each case directory contains `inputs.json`, raw STK Data Provider CSV files, SDCTwin CSV output, `stk_commands.txt`, and `comparison.json`.
