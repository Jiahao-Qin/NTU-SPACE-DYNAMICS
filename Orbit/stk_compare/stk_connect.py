"""Small STK Connect TCP client used by the comparison suite.

The client only attaches to an already running STK Connect server.  It never
starts STK and never creates or loads a scenario.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import socket


class StkConnectError(RuntimeError):
    """Raised when STK rejects a Connect command or the socket is unavailable."""


@dataclass
class StkConnectClient:
    host: str = "127.0.0.1"
    port: int = 5001
    timeout_s: float = 30.0

    def __post_init__(self) -> None:
        self._socket: socket.socket | None = None
        self.command_log: list[str] = []

    def __enter__(self) -> "StkConnectClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def connect(self) -> None:
        if self._socket is not None:
            return
        try:
            connection = socket.create_connection(
                (self.host, self.port), timeout=self.timeout_s
            )
        except OSError as exc:
            raise StkConnectError(
                f"STK Connect is not available at {self.host}:{self.port}. "
                "Open STK with STKFile/Scenario6.sc before running the tests."
            ) from exc
        connection.settimeout(self.timeout_s)
        self._socket = connection
        self.command("ConControl / AckOn")
        self.command("ConControl / AsyncOff")

    def close(self) -> None:
        if self._socket is None:
            return
        try:
            # AckOff takes effect before STK forms a response, so waiting for an
            # ACK here would block until the socket timeout.
            self._socket.sendall(
                b"ConControl / AckOff\nConControl / Disconnect\n"
            )
        except OSError:
            pass
        finally:
            self._socket.close()
            self._socket = None

    def _read_exactly(self, length: int) -> bytes:
        if self._socket is None:
            raise StkConnectError("STK Connect client is not connected")
        chunks: list[bytes] = []
        remaining = length
        while remaining:
            chunk = self._socket.recv(remaining)
            if not chunk:
                raise StkConnectError("STK closed the Connect socket unexpectedly")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def command(self, command: str) -> str:
        """Send a command that returns ACK/NACK but no data payload."""

        if self._socket is None:
            raise StkConnectError("STK Connect client is not connected")
        self.command_log.append(command)
        self._socket.sendall(command.encode("utf-8") + b"\n")
        first = self._read_exactly(1)
        status = first + self._read_exactly(3 if first == b"N" else 2)
        decoded = status.decode("ascii", errors="replace")
        if decoded != "ACK":
            raise StkConnectError(f"STK returned {decoded!r} for command: {command}")
        return decoded

    def try_command(self, command: str) -> bool:
        """Run a command and return False when STK responds with NACK."""

        try:
            self.command(command)
        except StkConnectError:
            return False
        return True

    def query_single(self, command: str) -> str:
        """Send a Connect command with one length-prefixed response payload."""

        self.command(command)
        header = self._read_exactly(40).decode("ascii", errors="replace")
        fields = header.split()
        if len(fields) < 2 or not fields[1].isdigit():
            raise StkConnectError(f"Invalid STK return header: {header!r}")
        return self._read_exactly(int(fields[1])).decode("utf-8", errors="replace")

    def configure_csv_export(self) -> None:
        self.command(
            "ExportConfig / Connection Delimiter Comma Quotes Char "
            "HeaderInQuotes Off Headers One UseCommaForDecPnt Off "
            "KeepReportLines Off ShowStartStop Off WriteReportTitle Off "
            "WriteObjectNames Off WriteSectionTitles Off"
        )

    def export_report(
        self,
        object_path: str,
        style: str,
        output_file: Path,
        *,
        start: str | None = None,
        stop: str | None = None,
        time_period: str | None = None,
        step_s: float | None = None,
        access_object: str | None = None,
        additional_data: str | None = None,
    ) -> Path:
        """Export an STK Report/Data Provider style to a CSV file."""

        output_file = output_file.resolve()
        output_file.parent.mkdir(parents=True, exist_ok=True)
        if output_file.exists():
            output_file.unlink()
        options = [
            f'ReportCreate {object_path}',
            "Type Export",
            f'Style "{style}"',
            f'File "{output_file}"',
        ]
        if time_period is not None:
            options.append(f"TimePeriod {time_period}")
        elif start is not None and stop is not None:
            options.append(f'TimePeriod "{start}" "{stop}"')
        if step_s is not None:
            options.append(f"TimeStep {step_s:.9g}")
        if access_object is not None:
            options.append(f"AccessObject {access_object}")
        if additional_data is not None:
            options.append(f'AdditionalData "{additional_data}"')
        self.command(" ".join(options))
        if not output_file.exists():
            raise StkConnectError(
                f"STK acknowledged the report but did not create {output_file}"
            )
        return output_file
