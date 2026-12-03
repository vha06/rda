"""Isolated subprocess sandbox for executing Agent-authored Python scripts."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SandboxResult:
    """Result of executing a script inside the isolated Python sandbox."""

    exit_code: int
    stdout: str
    stderr: str
    duration_sec: float
    timed_out: bool = False


class SandboxExecutor:
    """Executes Python scripts in a dedicated subprocess with UTF-8 and timeout guards."""

    @staticmethod
    def run_script(
        script_path: Path,
        cwd: Path,
        env_extra: dict[str, str] | None = None,
        timeout_sec: int = 120,
    ) -> SandboxResult:
        src_root = Path(__file__).resolve().parents[2]
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["MPLBACKEND"] = "Agg"

        existing_pypath = env.get("PYTHONPATH", "")
        if existing_pypath:
            env["PYTHONPATH"] = f"{src_root}{os.pathsep}{existing_pypath}"
        else:
            env["PYTHONPATH"] = str(src_root)

        if env_extra:
            env.update(env_extra)

        start = time.perf_counter()
        try:
            proc = subprocess.run(
                [sys.executable, str(script_path.resolve())],
                cwd=str(cwd.resolve()),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                env=env,
            )
            duration = round(time.perf_counter() - start, 4)
            return SandboxResult(
                exit_code=proc.returncode,
                stdout=proc.stdout or "",
                stderr=proc.stderr or "",
                duration_sec=duration,
                timed_out=False,
            )
        except subprocess.TimeoutExpired as exc:
            duration = round(time.perf_counter() - start, 4)
            stdout = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            stderr = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            timeout_note = f"\n[RDA Sandbox] Execution timed out after {timeout_sec}s."
            return SandboxResult(
                exit_code=124,
                stdout=stdout,
                stderr=(stderr + timeout_note).strip(),
                duration_sec=duration,
                timed_out=True,
            )
