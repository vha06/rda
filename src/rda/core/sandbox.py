"""Isolated subprocess sandbox for executing Agent-authored Python scripts."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rda.robustness.sensors.runtime_sensor import RuntimeWarningSensor


@dataclass(frozen=True)
class SandboxResult:
    """Result of executing a script inside the isolated Python sandbox."""

    exit_code: int
    stdout: str
    stderr: str
    duration_sec: float
    timed_out: bool = False
    captured_warnings: tuple[dict[str, Any], ...] = ()
    ast_violations: tuple[str, ...] = ()
    failure_category: str | None = None
    missing_packages: tuple[str, ...] = ()

    @property
    def critical_warnings(self) -> tuple[dict[str, Any], ...]:
        return tuple(w for w in self.captured_warnings if w.get("is_critical"))


class SandboxExecutor:
    """Executes Python scripts in a dedicated subprocess with UTF-8, AST, warning-hook, and timeout guards."""

    @staticmethod
    def run_script(
        script_path: Path,
        cwd: Path,
        env_extra: dict[str, str] | None = None,
        timeout_sec: int = 120,
        capture_warnings: bool = True,
        enforce_ast_guard: bool = False,
    ) -> SandboxResult:
        resolved_script = script_path.resolve()
        source_text = resolved_script.read_text(encoding="utf-8", errors="replace")
        ast_res = RuntimeWarningSensor.inspect_script_ast(source_text)
        if enforce_ast_guard and not ast_res.passed:
            err_msg = "\n".join(ast_res.violations)
            return SandboxResult(
                exit_code=2,
                stdout="",
                stderr=f"[RDA AST Guard] Blocked before execution:\n{err_msg}",
                duration_sec=0.0,
                timed_out=False,
                captured_warnings=(),
                ast_violations=tuple(ast_res.violations),
                failure_category="ast_guard_violation",
                missing_packages=(),
            )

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

        with tempfile.TemporaryDirectory(prefix="rda_sandbox_") as tmp_dir:
            tmp_root = Path(tmp_dir)
            warnings_jsonl = tmp_root / "captured_warnings.jsonl"
            if capture_warnings:
                wrapper_path = tmp_root / "_rda_hook_runner.py"
                wrapper_src = RuntimeWarningSensor.build_warning_hook_runner_source(
                    target_script_path=resolved_script,
                    warnings_jsonl_path=warnings_jsonl,
                )
                wrapper_path.write_text(wrapper_src, encoding="utf-8")
                cmd = [sys.executable, str(wrapper_path)]
            else:
                cmd = [sys.executable, str(resolved_script)]

            start = time.perf_counter()
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(cwd.resolve()),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_sec,
                    env=env,
                )
                duration = round(time.perf_counter() - start, 4)
                stderr = proc.stderr or ""
                captured = (
                    RuntimeWarningSensor.collect_captured_warnings(
                        warnings_jsonl if capture_warnings else None,
                        stderr=stderr,
                    )
                    if capture_warnings
                    else []
                )
                fail_cat, missing_pkgs = RuntimeWarningSensor.classify_failure(
                    proc.returncode, stderr, timed_out=False
                )
                return SandboxResult(
                    exit_code=proc.returncode,
                    stdout=proc.stdout or "",
                    stderr=stderr,
                    duration_sec=duration,
                    timed_out=False,
                    captured_warnings=tuple(w.model_dump() for w in captured),
                    ast_violations=tuple(ast_res.violations),
                    failure_category=fail_cat,
                    missing_packages=tuple(missing_pkgs),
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
                    captured_warnings=(),
                    ast_violations=tuple(ast_res.violations),
                    failure_category="timeout",
                    missing_packages=(),
                )
