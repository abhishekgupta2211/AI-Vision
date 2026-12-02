"""Child processes for the simulators: argument lists only, stdin from DEVNULL, output in log files (never pipes),
kill-on-close job object, and a stop() that terminates, waits and kills (children first)."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from aivision_sim import _winjob

try:  # psutil is in the approved set; used only to find grandchildren on stop
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class ManagedProcess:
    def __init__(self, name: str, args: list, log_dir: Path, cwd: Path | None = None, env: dict | None = None) -> None:
        log_dir.mkdir(parents=True, exist_ok=True)
        self.name = name
        self.args = [str(a) for a in args]
        self.out_path = log_dir / f"{name}.out.log"
        self.err_path = log_dir / f"{name}.err.log"
        self._out = open(self.out_path, "wb")
        self._err = open(self.err_path, "wb")
        e = dict(os.environ)
        if env:
            e.update(env)
        try:
            self.popen = subprocess.Popen(self.args, stdin=subprocess.DEVNULL, stdout=self._out, stderr=self._err,
                                          cwd=str(cwd) if cwd else None, env=e, creationflags=CREATE_NO_WINDOW)
        except OSError:
            self._close_logs()
            raise
        self.pid = self.popen.pid
        self.in_job = _winjob.assign(self.popen)

    def alive(self) -> bool:
        return self.popen.poll() is None

    def wait(self, timeout: float) -> int | None:
        try:
            return self.popen.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None

    def stop(self, grace_s: float = 5.0) -> int | None:
        try:
            if self.popen.poll() is None:
                kids = []
                if psutil is not None:
                    try:
                        kids = psutil.Process(self.pid).children(recursive=True)
                    except psutil.Error:
                        kids = []
                self.popen.terminate()
                try:
                    self.popen.wait(timeout=grace_s)
                except subprocess.TimeoutExpired:
                    self.popen.kill()
                    self.popen.wait(timeout=10)
                for k in kids:
                    try:
                        k.kill()
                    except Exception:  # noqa: BLE001 - already gone
                        pass
        finally:
            self._close_logs()
        return self.popen.returncode

    def _close_logs(self) -> None:
        for f in (self._out, self._err):
            try:
                f.close()
            except OSError:
                pass


def wait_tcp(host: str, port: int, timeout: float, proc: ManagedProcess | None = None) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if proc is not None and not proc.alive():
            return False
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def run_short(args: list, timeout: float) -> subprocess.CompletedProcess:
    """A short-lived tool run to completion (bounded by timeout); output is captured because the process ends."""
    return subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout,
                          creationflags=CREATE_NO_WINDOW, check=False)
