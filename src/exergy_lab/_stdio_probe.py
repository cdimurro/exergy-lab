"""Minimal newline-delimited MCP client for bounded readiness probes."""

from __future__ import annotations

import contextlib
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator

_MAX_LINE = 1024 * 1024
_PROTOCOLS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Readiness probe timed out.")
    return remaining


def _terminate(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        if proc.poll() is None:
            taskkill = os.path.join(
                os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"
            )
            try:
                subprocess.run(
                    [taskkill, "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
            if proc.poll() is None:
                proc.kill()
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)


@contextlib.contextmanager
def _start(command: list[str], env: dict[str, str]) -> Iterator[subprocess.Popen]:
    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        start_new_session=os.name != "nt",
    )
    try:
        yield proc
    finally:
        if proc.returncode is None:
            _terminate(proc)
            proc.wait(timeout=3)


class Probe:
    def __init__(self, process: subprocess.Popen, deadline: float):
        self.proc = process
        self.deadline = deadline
        self.pending: queue.Queue[bytes] = queue.Queue(maxsize=1)
        self.stopped = threading.Event()
        self.next_id = 0
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        assert self.proc.stdout is not None
        while not self.stopped.is_set():
            line = self.proc.stdout.readline(_MAX_LINE + 1)
            while not self.stopped.is_set():
                try:
                    self.pending.put(line, timeout=0.1)
                    break
                except queue.Full:
                    continue
            if not line or len(line) > _MAX_LINE:
                break

    def receive(self) -> bytes:
        try:
            line = self.pending.get(timeout=_remaining(self.deadline))
        except queue.Empty:
            raise TimeoutError(
                "Readiness probe timed out waiting for stdout."
            ) from None
        if len(line) > _MAX_LINE:
            raise ValueError("Readiness probe exceeded the stdout line limit.")
        return line

    def write(self, message: dict) -> None:
        _remaining(self.deadline)
        assert self.proc.stdin is not None
        self.proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n"
        )
        self.proc.stdin.flush()

    def request(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        self.write({"id": self.next_id, "method": method, "params": params or {}})
        try:
            line = self.receive()
            if not line:
                code = self.proc.poll()
                raise ValueError(
                    f"Command closed stdout before responding (exit: {code})."
                )
            if not line.endswith(b"\n"):
                raise ValueError("Invalid stdio response framing.")
            response = json.loads(line)
            if not isinstance(response, dict) or response.get("jsonrpc") != "2.0":
                raise ValueError("Invalid JSON-RPC response.")
            if type(response.get("id")) is not int or response["id"] != self.next_id:
                raise ValueError("Unexpected JSON-RPC response ID.")
            if "error" in response:
                raise ValueError("Server returned a JSON-RPC error.")
            if not isinstance(response.get("result"), dict):
                raise ValueError("Missing JSON-RPC result object.")
        except (TimeoutError, ValueError) as exc:
            raise ValueError(f"{method}: {exc}") from None
        return response["result"]

    def initialize(self, version: str) -> dict:
        result = self.request(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "exergy-lab doctor", "version": version},
            },
        )
        if result.get("protocolVersion") not in _PROTOCOLS:
            raise ValueError("Unsupported negotiated MCP protocol version.")
        capabilities = result.get("capabilities")
        if not isinstance(capabilities, dict) or not isinstance(
            capabilities.get("tools"), dict
        ):
            raise ValueError("Server did not advertise MCP tool support.")
        self.write({"method": "notifications/initialized"})
        self.request("ping")
        return result

    def finish(self) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        if self.receive():
            raise ValueError(
                "Command emitted unexpected stdout after the final response."
            )
        code = self.proc.wait(timeout=_remaining(self.deadline))
        if code != 0:
            raise ValueError(f"Command failed during shutdown (exit: {code}).")


@contextlib.contextmanager
def open_probe(
    command: list[str], env: dict[str, str], deadline: float
) -> Iterator[Probe]:
    probe = None
    try:
        with _start(command, env) as proc:
            probe = Probe(proc, deadline)
            try:
                yield probe
            finally:
                probe.stopped.set()
    finally:
        if probe is not None:
            probe.reader.join(timeout=0.3)
            if not probe.reader.is_alive() and proc.stdout is not None:
                proc.stdout.close()
            if proc.stdin is not None:
                proc.stdin.close()


def runtime_version(
    mode: str, command: list[str], package: str, env: dict[str, str], deadline: float
) -> str:
    python = command[:-1] + ["python"] if mode == "uvx" else [sys.executable]
    version_code = f"from importlib.metadata import version;print(version({package!r}))"
    with open_probe([*python, "-c", version_code], env, deadline) as probe:
        line = probe.receive()
        if not line:
            raise ValueError(
                "Runtime version probe returned no version; check the pinned installation."
            )
        probe.finish()
    try:
        return line.decode("ascii").strip()
    except UnicodeError:
        raise ValueError("Runtime version probe returned invalid output.") from None
