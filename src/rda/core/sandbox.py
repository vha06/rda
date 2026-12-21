"""Isolated subprocess sandbox for executing Agent-authored Python scripts."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

FailureCategory = Literal[
    "missing_dependency",
    "timeout",
    "syntax_error",
    "runtime_exception",
]

_FALLBACK_PACKAGE_HINTS: dict[str, str] = {
    "xgboost": "Fallback to scikit-learn HistGradientBoostingClassifier / HistGradientBoostingRegressor or GradientBoosting.",
    "lightgbm": "Fallback to scikit-learn HistGradientBoostingClassifier / HistGradientBoostingRegressor.",
    "catboost": "Fallback to scikit-learn HistGradientBoostingClassifier + OneHotEncoder.",
    "statsmodels": "Fallback to scipy.stats and rda.runtime.run_vif_check / sklearn linear models.",
    "seaborn": "Fallback to matplotlib.pyplot (Agg backend) or tabular artifacts via record_table().",
    "plotly": "Fallback to matplotlib.pyplot (Agg backend) or record_table().",
    "imblearn": "Fallback to class_weight='balanced' and rda.runtime.stratified_train_test_split.",
}

_SILENT_WARNING_RE = re.compile(
    r"(?P<cat>ConvergenceWarning|LinAlgWarning|RuntimeWarning|UndefinedMetricWarning|FitFailedWarning|RankWarning)\s*:\s*(?P<msg>[^\r\n]+)"
)
_MOD_NOT_FOUND_RE = re.compile(r"ModuleNotFoundError:\s*No module named ['\"]([^'\"]+)['\"]")
_IMPORT_ERR_MOD_RE = re.compile(r"ImportError:\s*No module named ['\"]?([A-Za-z0-9_.-]+)['\"]?")
_IMPORT_FROM_RE = re.compile(r"ImportError:\s*cannot import name ['\"][^'\"]+['\"] from ['\"]([^'\"]+)['\"]")


def inspect_sandbox_stderr(
    stderr: str,
    exit_code: int,
    timed_out: bool = False,
) -> dict[str, Any]:
    """Extract structured missing-dependency faults and silent numerical/convergence tool warnings from stderr."""
    text = stderr or ""
    seen_warnings: list[str] = []
    for match in _SILENT_WARNING_RE.finditer(text):
        cat = match.group("cat").strip()
        msg = " ".join(match.group("msg").strip().split())
        entry = f"{cat}: {msg}"
        if entry not in seen_warnings:
            seen_warnings.append(entry)

    missing_pkgs: list[str] = []
    for rx in (_MOD_NOT_FOUND_RE, _IMPORT_ERR_MOD_RE, _IMPORT_FROM_RE):
        for m in rx.finditer(text):
            root_pkg = m.group(1).split(".")[0].strip()
            if root_pkg and root_pkg not in missing_pkgs:
                missing_pkgs.append(root_pkg)

    failure_category: FailureCategory | None = None
    remediation_hint: str | None = None
    if exit_code != 0:
        if timed_out or exit_code == 124:
            failure_category = "timeout"
            remediation_hint = "Reduce bootstrap/CV iterations, subsample, or vectorize slow Python loops."
        elif missing_pkgs:
            failure_category = "missing_dependency"
            specific = [
                f"'{pkg}': {_FALLBACK_PACKAGE_HINTS[pkg]}"
                for pkg in missing_pkgs
                if pkg in _FALLBACK_PACKAGE_HINTS
            ]
            if specific:
                remediation_hint = " ".join(specific)
            else:
                remediation_hint = (
                    f"Missing third-party package(s) {missing_pkgs} in sandbox; "
                    "rewrite using pre-installed standard stack (pandas, numpy, scipy, scikit-learn, rda.runtime)."
                )
        elif "SyntaxError:" in text or "IndentationError:" in text:
            failure_category = "syntax_error"
            remediation_hint = "Fix Python syntax/indentation error and retry locally."
        else:
            failure_category = "runtime_exception"

    return {
        "failure_category": failure_category,
        "missing_packages": missing_pkgs,
        "remediation_hint": remediation_hint,
        "tool_warnings": seen_warnings,
    }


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
        env.setdefault("PYTHONWARNINGS", "default")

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
