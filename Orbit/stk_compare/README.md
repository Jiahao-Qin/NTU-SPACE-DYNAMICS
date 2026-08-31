# SDCTwin–STK comparison suite

This directory contains 15 reproducible comparisons matching the active test
cases in the orbit-dynamics test report.  STK must already be open with
`STKFile/Scenario6.sc`, and its Connect server must be listening on port 5001.

Run all cases with the project environment:

```powershell
.\.venv\Scripts\python.exe .\stk_compare\run_all.py
```

Run one case by executing the corresponding Python file under `cases`, for
example:

```powershell
.\.venv\Scripts\python.exe .\stk_compare\cases\01_twobody.py
```

The scripts never start STK, never create a scenario, and never save Scenario6.
`run_all.py` opens one TCP connection for the entire suite.  Individual scripts
open one connection to the same already-running instance.  Temporary test
objects are unloaded after their Data Provider files have been exported.

For `SE-004`, Python loads the source-controlled `SDCTwin Solar Intensity`
report style and creates four temporary Analysis Workbench components on
`Satellite1`.  STK's native `Solar Intensity` Data Provider supplies visible
solar-disc percentage; STK Calculation Scalars evaluate
`1361 * (1 au / apparent Sun range)^2` and multiply it by the visible fraction.
The exported `solar_intensity_custom.csv` therefore contains, in one STK report,
`time_utc`, `illumination_percent`, `irradiance_w_m2`, and
`unobstructed_irradiance_w_m2`.  The temporary components are deleted after the
export and the scenario is not saved.

Each run is written below `results/<UTC-run-id>/`.  Every case directory
contains:

- `inputs.json`: exact epochs, frames, units, model settings, and initial data;
- `stk/*.csv`: raw STK Report/Data Provider exports;
- `sdtwin/*`: SDCTwin output generated from the same inputs;
- `stk_commands.txt`: every STK command issued by Python;
- `comparison.json`: metrics, acceptance criterion, status, and limitations.

`results/LATEST.txt` records the latest run ID.  A nonzero process exit code
means that one or more cases failed or were blocked; it does not mean that STK
was restarted or that the scenario was modified on disk.
