"""RuntimeWarningSensor: Static AST Guard + Process-Level Warning Hook + Information Collapse."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

CRITICAL_WARNING_CATEGORIES: set[str] = {
    "ConvergenceWarning",
    "LinAlgWarning",
    "RuntimeWarning",
    "FitFailedWarning",
    "RankWarning",
    "IllConditionedWarning",
}

MISSING_PKG_RE = re.compile(r"No module named ['\"]([^'\"]+)['\"]")
STDERR_WARN_RE = re.compile(
    r"\b(ConvergenceWarning|LinAlgWarning|RuntimeWarning|FitFailedWarning|RankWarning)\s*:\s*(.+)"
)


class AstAuditResult(BaseModel):
    """Result of static AST inspection before script execution."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    violations: list[str] = Field(default_factory=list)
    imported_modules: list[str] = Field(default_factory=list)


class CapturedWarning(BaseModel):
    """Structured warning captured via process-level warning hook or stderr fallback."""

    model_config = ConfigDict(extra="forbid")

    category: str
    message: str
    filename: str | None = None
    lineno: int | None = None
    is_critical: bool = False
    source: str = "process_hook"


class InformationCollapseResult(BaseModel):
    """Stage 5 check for whether fitted models collapsed to random-chance performance."""

    model_config = ConfigDict(extra="forbid")

    collapsed: bool
    reasons: list[str] = Field(default_factory=list)
    inspected_metrics: dict[str, float] = Field(default_factory=dict)


class RuntimeWarningSensor:
    """Static AST guard, process-level warning interceptor, and collapse detector."""

    @staticmethod
    def inspect_script_ast(source_code: str) -> AstAuditResult:
        """Parse Python source statically to detect warning suppression & collect imports."""
        try:
            tree = ast.parse(source_code)
        except SyntaxError as exc:
            return AstAuditResult(
                passed=False,
                violations=[f"SYNTAX_ERROR: {exc.msg} (line {exc.lineno})"],
                imported_modules=[],
            )

        violations: list[str] = []
        imports: set[str] = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
            elif isinstance(node, ast.Call):
                func_name = RuntimeWarningSensor._resolve_call_name(node.func)
                # Detect warnings.filterwarnings("ignore", ...) or simplefilter("ignore", ...)
                if func_name in {
                    "warnings.filterwarnings",
                    "filterwarnings",
                    "warnings.simplefilter",
                    "simplefilter",
                }:
                    action_val = RuntimeWarningSensor._extract_arg_str(node, 0, "action")
                    if action_val == "ignore":
                        violations.append(
                            f"WARNING_SUPPRESSION_DETECTED: Script calls {func_name}('ignore') at line {node.lineno}."
                        )
                # Detect numpy.seterr(all='ignore') or np.seterr(divide='ignore', invalid='ignore')
                elif func_name.endswith(".seterr") or func_name == "seterr":
                    for kw in node.keywords:
                        if kw.arg in {"all", "divide", "invalid", "over"}:
                            val = RuntimeWarningSensor._const_str(kw.value)
                            if val == "ignore":
                                violations.append(
                                    f"NUMERIC_ERROR_SUPPRESSION_DETECTED: Script calls {func_name}({kw.arg}='ignore') at line {node.lineno}."
                                )

        return AstAuditResult(
            passed=len(violations) == 0,
            violations=violations,
            imported_modules=sorted(imports),
        )

    @staticmethod
    def build_warning_hook_runner_source(
        target_script_path: Path,
        warnings_jsonl_path: Path,
    ) -> str:
        """Generate a lightweight Python runner that captures all warnings out-of-band."""
        target_lit = json.dumps(str(target_script_path.resolve()))
        out_lit = json.dumps(str(warnings_jsonl_path.resolve()))
        parent_lit = json.dumps(str(target_script_path.resolve().parent))
        return (
            "import json, runpy, sys, warnings\n"
            f"_TARGET = {target_lit}\n"
            f"_OUT = {out_lit}\n"
            f"_PARENT = {parent_lit}\n"
            "_ORIG_SHOW = warnings.showwarning\n"
            "def _rda_showwarning(message, category, filename, lineno, file=None, line=None):\n"
            "    rec = {\n"
            "        'category': getattr(category, '__name__', str(category)),\n"
            "        'message': str(message),\n"
            "        'filename': str(filename),\n"
            "        'lineno': int(lineno) if lineno is not None else None,\n"
            "    }\n"
            "    try:\n"
            "        with open(_OUT, 'a', encoding='utf-8') as _f:\n"
            "            _f.write(json.dumps(rec, ensure_ascii=False) + '\\n')\n"
            "    except Exception:\n"
            "        pass\n"
            "    return _ORIG_SHOW(message, category, filename, lineno, file=file, line=line)\n"
            "warnings.showwarning = _rda_showwarning\n"
            "warnings.simplefilter('always')\n"
            "if _PARENT not in sys.path:\n"
            "    sys.path.insert(0, _PARENT)\n"
            "sys.argv[0] = _TARGET\n"
            "runpy.run_path(_TARGET, run_name='__main__')\n"
        )

    @staticmethod
    def collect_captured_warnings(
        warnings_jsonl_path: Path | None,
        stderr: str = "",
    ) -> list[CapturedWarning]:
        """Load side-channel warnings from hook file and supplement with stderr scan."""
        results: list[CapturedWarning] = []
        seen: set[tuple[str, str]] = set()

        if warnings_jsonl_path is not None and warnings_jsonl_path.exists():
            for line in warnings_jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except json.JSONDecodeError:
                    continue
                cat = str(raw.get("category", "Warning"))
                msg = str(raw.get("message", "")).strip()
                key = (cat, msg)
                if key in seen:
                    continue
                seen.add(key)
                results.append(
                    CapturedWarning(
                        category=cat,
                        message=msg,
                        filename=raw.get("filename"),
                        lineno=raw.get("lineno"),
                        is_critical=cat in CRITICAL_WARNING_CATEGORIES,
                        source="process_hook",
                    )
                )

        if stderr:
            for match in STDERR_WARN_RE.finditer(stderr):
                cat = match.group(1)
                msg = match.group(2).strip()
                key = (cat, msg)
                if key in seen:
                    continue
                seen.add(key)
                results.append(
                    CapturedWarning(
                        category=cat,
                        message=msg,
                        is_critical=cat in CRITICAL_WARNING_CATEGORIES,
                        source="stderr_fallback",
                    )
                )

        return results

    @staticmethod
    def extract_missing_packages(stderr: str) -> list[str]:
        """Parse ModuleNotFoundError / ImportError lines to extract top-level missing package names."""
        if not stderr:
            return []
        found = [m.group(1).split(".")[0] for m in MISSING_PKG_RE.finditer(stderr)]
        return sorted(set(found))

    @staticmethod
    def classify_failure(exit_code: int, stderr: str, timed_out: bool = False) -> tuple[str | None, list[str]]:
        """Classify sandbox execution failure into a structured fault category."""
        if timed_out or exit_code == 124:
            return "timeout", []
        if exit_code == 0:
            return None, []
        missing = RuntimeWarningSensor.extract_missing_packages(stderr)
        if missing:
            return "missing_dependency", missing
        if "SyntaxError" in stderr or "IndentationError" in stderr:
            return "syntax_error", []
        if "ValidationError" in stderr:
            return "schema_validation_error", []
        if "KeyError" in stderr or "Column" in stderr and "not found" in stderr:
            return "schema_or_key_error", []
        if "NotFittedError" in stderr or "has no attribute 'classes_'" in stderr:
            return "unfitted_estimator_error", []
        return "runtime_exception", []

    @staticmethod
    def detect_information_collapse(
        metrics: dict[str, Any],
        task_type: str,
    ) -> InformationCollapseResult:
        """Detect whether Stage 5 supervised models collapsed to random-chance performance."""
        inspected: dict[str, float] = {}
        reasons: list[str] = []

        if task_type == "classification":
            auc_vals = {
                k: float(v)
                for k, v in metrics.items()
                if isinstance(v, (int, float))
                and not isinstance(v, bool)
                and ("roc_auc" in k.lower())
            }
            inspected.update(auc_vals)
            if auc_vals and max(auc_vals.values()) <= 0.52:
                reasons.append(
                    f"All recorded ROC-AUC metrics collapsed near random chance (max={max(auc_vals.values()):.4f} <= 0.52)."
                )
        elif task_type == "regression":
            r2_vals = {
                k: float(v)
                for k, v in metrics.items()
                if isinstance(v, (int, float))
                and not isinstance(v, bool)
                and (k.lower().endswith("_r2") or k.lower() == "r2" or "cv_r2" in k.lower())
            }
            inspected.update(r2_vals)
            if r2_vals and max(r2_vals.values()) <= 0.0:
                reasons.append(
                    f"All recorded R2 metrics collapsed to <= 0.0 (max={max(r2_vals.values()):.4f})."
                )

        return InformationCollapseResult(
            collapsed=len(reasons) > 0,
            reasons=reasons,
            inspected_metrics=inspected,
        )

    @staticmethod
    def _resolve_call_name(func_node: ast.AST) -> str:
        parts: list[str] = []
        cur = func_node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
        return ".".join(reversed(parts))

    @staticmethod
    def _const_str(node: ast.AST) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value.strip().lower()
        return None

    @staticmethod
    def _extract_arg_str(call: ast.Call, pos_idx: int, kw_name: str) -> str | None:
        if len(call.args) > pos_idx:
            return RuntimeWarningSensor._const_str(call.args[pos_idx])
        for kw in call.keywords:
            if kw.arg == kw_name:
                return RuntimeWarningSensor._const_str(kw.value)
        return None
