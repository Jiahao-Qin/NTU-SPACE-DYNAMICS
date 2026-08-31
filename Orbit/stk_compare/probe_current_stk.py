"""Verify that Python can reach the already-open Scenario6 and export a provider."""

from __future__ import annotations

from pathlib import Path

from stk_connect import StkConnectClient


def main() -> None:
    root = Path(__file__).resolve().parent
    output = root / "probe_output" / "satellite1_j2000.csv"
    with StkConnectClient() as stk:
        version = stk.query_single("GetSTKVersion /").strip()
        objects = stk.query_single("ShowNames * Class Satellite").strip()
        if "Satellite/Satellite1" not in objects:
            raise RuntimeError(
                "The current STK scenario does not contain STKFile/Scenario6 Satellite1"
            )
        stk.configure_csv_export()
        stk.export_report(
            "*/Satellite/Satellite1",
            "J2000 Position Velocity",
            output,
            start="17 Aug 2026 04:00:00.000",
            stop="17 Aug 2026 04:10:00.000",
            step_s=60.0,
        )
    print(f"STK version: {version}")
    print(f"Satellites: {objects}")
    print(f"Provider export: {output}")


if __name__ == "__main__":
    main()
