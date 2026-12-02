"""Run the MarketLens AI API and research worker under one supervisor.

Use this entrypoint for a single-instance deployment where the platform
expects one foreground command. The API and worker remain separate child
processes so they have isolated event loops and resource lifecycles, while
sharing one terminal's logs and shutdown lifecycle.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=False)

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
API_STARTUP_TIMEOUT = float(os.getenv("API_STARTUP_TIMEOUT_SECONDS", "90"))
CHILD_SHUTDOWN_TIMEOUT = float(os.getenv("CHILD_SHUTDOWN_TIMEOUT_SECONDS", "20"))

_shutdown_requested = False


def _request_shutdown(signum: int, _frame: object) -> None:
    """Ask the supervisor loop to stop both child processes gracefully."""
    global _shutdown_requested
    _shutdown_requested = True
    print(f"\n[MarketLens] Received signal {signum}; shutting down.", flush=True)


def _probe_host(host: str) -> str:
    """Convert wildcard bind addresses to loopback addresses for readiness checks."""
    if host in {"0.0.0.0", ""}:
        return "127.0.0.1"
    if host == "::":
        return "::1"
    return host


def _wait_for_api(process: subprocess.Popen[bytes]) -> None:
    """Wait until Uvicorn is accepting connections or fail on startup errors."""
    deadline = time.monotonic() + API_STARTUP_TIMEOUT
    address = _probe_host(HOST)

    while time.monotonic() < deadline and not _shutdown_requested:
        exit_code = process.poll()
        if exit_code is not None:
            raise RuntimeError(
                f"FastAPI exited during startup with code {exit_code}."
            )

        try:
            with socket.create_connection((address, PORT), timeout=0.5):
                print(
                    f"[MarketLens] FastAPI is accepting connections on {HOST}:{PORT}.",
                    flush=True,
                )
                return
        except OSError:
            time.sleep(0.25)

    if _shutdown_requested:
        return
    raise RuntimeError(
        f"FastAPI did not become ready within {API_STARTUP_TIMEOUT:.0f} seconds."
    )


def _start_process(name: str, command: list[str]) -> subprocess.Popen[bytes]:
    environment = os.environ.copy()
    environment["PYTHONUNBUFFERED"] = "1"
    print(f"[MarketLens] Starting {name}...", flush=True)
    return subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        env=environment,
        # Keep terminal Ctrl+C targeted at this supervisor; it forwards one
        # graceful interrupt to each child during its shutdown sequence.
        start_new_session=(os.name != "nt"),
    )


def _stop_process(name: str, process: subprocess.Popen[bytes]) -> None:
    """Stop a child gracefully, then escalate only if it does not exit."""
    if process.poll() is not None:
        return

    print(f"[MarketLens] Stopping {name}...", flush=True)
    try:
        # SIGINT lets Uvicorn and asyncio.run() execute their shutdown/finally paths.
        process.send_signal(signal.SIGINT)
        process.wait(timeout=CHILD_SHUTDOWN_TIMEOUT)
    except subprocess.TimeoutExpired:
        print(f"[MarketLens] {name} did not stop in time; sending SIGTERM.", flush=True)
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            print(f"[MarketLens] Force-killing {name}.", flush=True)
            process.kill()
            process.wait()
    except ProcessLookupError:
        pass


def main() -> int:
    """Start API then worker; stop both if either process exits."""
    signal.signal(signal.SIGINT, _request_shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _request_shutdown)

    processes: list[tuple[str, subprocess.Popen[bytes]]] = []
    python = sys.executable
    exit_code = 0

    try:
        api = _start_process(
            "FastAPI",
            [
                python,
                "-m",
                "uvicorn",
                "market_intelligence.api.app:app",
                "--host",
                HOST,
                "--port",
                str(PORT),
                "--workers",
                "1",
            ],
        )
        processes.append(("FastAPI", api))
        _wait_for_api(api)

        if _shutdown_requested:
            return 0

        worker = _start_process(
            "Research worker",
            [python, "-m", "market_intelligence.workers.research_worker"],
        )
        processes.append(("Research worker", worker))

        print("", flush=True)
        print("=" * 62, flush=True)
        print(" MarketLens AI — SINGLE-COMMAND RUNTIME", flush=True)
        print("=" * 62, flush=True)
        print(f" API:       http://{_probe_host(HOST)}:{PORT}", flush=True)
        print(f" API docs:  http://{_probe_host(HOST)}:{PORT}/docs", flush=True)
        print(" Worker:    started as a managed process", flush=True)
        print(" Logs:      API and worker share this terminal", flush=True)
        print(" Shutdown:  Ctrl+C / SIGTERM stops both", flush=True)
        print("=" * 62, flush=True)

        while not _shutdown_requested:
            for name, process in processes:
                child_exit = process.poll()
                if child_exit is not None:
                    raise RuntimeError(
                        f"{name} exited unexpectedly with code {child_exit}; "
                        "stopping the remaining service."
                    )
            time.sleep(0.5)

    except RuntimeError as exc:
        print(f"[MarketLens] Runtime error: {exc}", file=sys.stderr, flush=True)
        exit_code = 1
    finally:
        # Reverse order: stop the queue consumer before stopping the API.
        for name, process in reversed(processes):
            _stop_process(name, process)
        if processes:
            print("[MarketLens] API and worker have stopped.", flush=True)

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
