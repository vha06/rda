"""EnvCapabilitySensor: dynamic runtime introspection of installed data-science backends."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import platform
import sys
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from rda.core.state import utc_now_iso

# Curated families of scientific Python backends mapped by import name -> distribution name.
BACKEND_FAMILIES: dict[str, list[tuple[str, str]]] = {
    "core_tabular": [
        ("numpy", "numpy"),
        ("pandas", "pandas"),
        ("pyarrow", "pyarrow"),
        ("openpyxl", "openpyxl"),
    ],
    "statistics": [
        ("scipy", "scipy"),
        ("statsmodels", "statsmodels"),
    ],
    "ml_standard": [
        ("sklearn", "scikit-learn"),
    ],
    "ml_gradient_boosting_ext": [
        ("xgboost", "xgboost"),
        ("lightgbm", "lightgbm"),
        ("catboost", "catboost"),
    ],
    "imbalance_and_explainability": [
        ("imblearn", "imbalanced-learn"),
        ("shap", "shap"),
    ],
    "visualization": [
        ("matplotlib", "matplotlib"),
        ("seaborn", "seaborn"),
    ],
}

# Mapping from common method/catalog keywords to required importable packages.
METHOD_PACKAGE_REQUIREMENTS: dict[str, list[str]] = {
    "XGBoostClassifier": ["xgboost"],
    "XGBoostRegressor": ["xgboost"],
    "XGBoost": ["xgboost"],
    "LightGBMClassifier": ["lightgbm"],
    "LightGBMRegressor": ["lightgbm"],
    "LightGBM": ["lightgbm"],
    "CatBoostClassifier": ["catboost"],
    "CatBoostRegressor": ["catboost"],
    "CatBoost": ["catboost"],
    "SMOTE": ["imblearn"],
    "SHAP": ["shap"],
    "StatsmodelsOLS": ["statsmodels"],
    "HistGradientBoostingClassifier": ["sklearn"],
    "HistGradientBoostingRegressor": ["sklearn"],
    "GradientBoostingClassifier": ["sklearn"],
    "RandomForestClassifier": ["sklearn"],
    "RandomForestRegressor": ["sklearn"],
    "LogisticRegression": ["sklearn"],
    "RidgeRegression": ["sklearn"],
    "KMeans": ["sklearn"],
    "PCA": ["sklearn"],
}


class PackageStatus(BaseModel):
    """Availability and version status of a single Python package."""

    model_config = ConfigDict(extra="forbid")

    import_name: str
    distribution_name: str
    family: str
    installed: bool
    version: str | None = None


class EnvCapabilityManifest(BaseModel):
    """Dynamic manifest of real capabilities available inside the sandbox environment."""

    model_config = ConfigDict(extra="forbid")

    scanned_at: str
    python_version: str
    platform: str
    packages: dict[str, PackageStatus] = Field(default_factory=dict)
    available_by_family: dict[str, list[str]] = Field(default_factory=dict)
    unavailable_packages: list[str] = Field(default_factory=list)

    def is_available(self, import_name: str) -> bool:
        """Return True if package is confirmed installed in the manifest or current env."""
        key = import_name.strip().lower()
        for name, status in self.packages.items():
            if name.lower() == key or status.distribution_name.lower() == key:
                return status.installed
        return importlib.util.find_spec(import_name) is not None

    def missing_packages(self, required: list[str]) -> list[str]:
        """Return sorted subset of required import names that are NOT installed."""
        return sorted({pkg for pkg in required if not self.is_available(pkg)})

    def available_alternatives(self, missing_pkg: str) -> list[str]:
        """Dynamically suggest installed backends from compatible families (no hardcoded single choice)."""
        key = missing_pkg.strip().lower()
        target_family: str | None = None
        for name, status in self.packages.items():
            if name.lower() == key or status.distribution_name.lower() == key:
                target_family = status.family
                break

        candidates: list[str] = []
        if target_family == "ml_gradient_boosting_ext":
            candidates.extend(self.available_by_family.get("ml_gradient_boosting_ext", []))
            candidates.extend(self.available_by_family.get("ml_standard", []))
        elif target_family == "statistics":
            candidates.extend(self.available_by_family.get("statistics", []))
        elif target_family == "imbalance_and_explainability":
            candidates.extend(self.available_by_family.get("ml_standard", []))
        elif target_family is not None:
            candidates.extend(self.available_by_family.get(target_family, []))
        else:
            candidates.extend(self.available_by_family.get("ml_standard", []))
            candidates.extend(self.available_by_family.get("statistics", []))

        return sorted({c for c in candidates if c.lower() != key})

    def to_summary_dict(self) -> dict[str, Any]:
        """Compact summary suitable for Stage 3 planning context."""
        return {
            "python_version": self.python_version,
            "available_by_family": self.available_by_family,
            "unavailable_packages": self.unavailable_packages,
        }


class EnvCapabilitySensor:
    """Introspects the real Python execution environment without executing agent code."""

    @staticmethod
    def probe(extra_packages: list[str] | None = None) -> EnvCapabilityManifest:
        """Scan known data-science backends plus any extra package names."""
        packages: dict[str, PackageStatus] = {}
        available_by_family: dict[str, list[str]] = {
            fam: [] for fam in BACKEND_FAMILIES
        }
        unavailable: list[str] = []

        for family, entries in BACKEND_FAMILIES.items():
            for import_name, dist_name in entries:
                installed, version = EnvCapabilitySensor._check_package(
                    import_name, dist_name
                )
                packages[import_name] = PackageStatus(
                    import_name=import_name,
                    distribution_name=dist_name,
                    family=family,
                    installed=installed,
                    version=version,
                )
                if installed:
                    available_by_family[family].append(import_name)
                else:
                    unavailable.append(import_name)

        if extra_packages:
            available_by_family.setdefault("custom", [])
            for raw_pkg in extra_packages:
                pkg = raw_pkg.strip()
                if not pkg or pkg in packages:
                    continue
                installed, version = EnvCapabilitySensor._check_package(pkg, pkg)
                packages[pkg] = PackageStatus(
                    import_name=pkg,
                    distribution_name=pkg,
                    family="custom",
                    installed=installed,
                    version=version,
                )
                if installed:
                    available_by_family["custom"].append(pkg)
                else:
                    unavailable.append(pkg)

        return EnvCapabilityManifest(
            scanned_at=utc_now_iso(),
            python_version=sys.version.split()[0],
            platform=platform.system(),
            packages=packages,
            available_by_family={k: sorted(v) for k, v in available_by_family.items()},
            unavailable_packages=sorted(set(unavailable)),
        )

    @staticmethod
    def _check_package(import_name: str, dist_name: str) -> tuple[bool, str | None]:
        spec = importlib.util.find_spec(import_name)
        if spec is None:
            return False, None
        version: str | None = None
        for candidate in (dist_name, import_name):
            try:
                version = importlib.metadata.version(candidate)
                break
            except importlib.metadata.PackageNotFoundError:
                continue
        return True, version
