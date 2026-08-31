# STK Comparison Run

- Run ID: `solar_fix_validation`
- STK: `STK v11.2.0`
- Scenario: `Scenario6` (pre-existing, not recreated, not saved)
- STK control: Python TCP Connect only; one connection for the full run
- Result: 0 pass, 1 fail, 0 blocked

| No. | Case ID | Function | Status |
|---:|---|---|---|
| 11 | SE-004 | SUN INTENSITY | Fail |

Each case directory contains `inputs.json`, raw STK Data Provider CSV files, SDCTwin CSV output, `stk_commands.txt`, and `comparison.json`.
