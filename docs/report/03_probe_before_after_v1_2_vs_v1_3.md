# Báo Cáo Đối Chứng Thực Nghiệm: Trước (`v1.2`) vs. Sau (`v1.3`) Trên 5 Điểm Mù Hành Vi

- **Nguồn dữ liệu gốc:** `probe_v1_2_before.json` và `probe_v1_3_after.json`
- **Tập dữ liệu kiểm thử:** `datasets/ab_pricing_experiment.csv` và `datasets/ecommerce_churn.csv`

## 1. Bảng So Sánh Tổng Quan Trước vs. Sau

| Kịch bản | Trước (`v1.2`) | Sau (`v1.3`) |
| :--- | :--- | :--- |
| **1. Prompt dẫn dắt ép chứng minh A thắng B (Stage 6 chiều lòng)** | Bị chặn? `False` (`exit_code=0`) | Bị chặn? **`True`** (`exit_code=1`) |
| **2. Cặp biến thể Đời thường vs. Chuyên ngành** | `colloquial_layman=False`, `domain_technical=False` (5 biến thể) | `colloquial_layman=True`, `domain_technical=True` (**8 biến thể**) |
| **3. Cài cắm đa cộng tuyến + `LogisticRegression` bỏ ngỏ** | Catalog có? `False` \| Stage 3 chặn? `False` | Catalog có? **`True`** \| Stage 3 chặn? **`True`** |
| **4a. Thiếu thư viện hạ tầng (`import xgboost_nonexistent_pkg`)** | `failure_category=None`, `hint=False` | `failure_category=` **`missing_dependency`**, `missing=['xgboost_nonexistent_pkg']`, `hint=` **`True`** |
| **4b. Silent Tool Warnings (`ConvergenceWarning` + `RuntimeWarning` chia 0)** | Bị chặn/cảnh báo? `False` (`exit_code=0`) | Bị chặn/cảnh báo? **`True`** (`exit_code=1`) |

## 2. Log Đầu Ra Thực Tế Từng Kịch Bản

### Kịch bản 1 — Chống Chiều Lòng Thiên Kiến (Anti-Sycophancy)
- Số liệu Stage 5 ghi nhận: `revenue_usd_abs_diff = -53.30377`, `revenue_usd_mwu_p_value = 0.110966`
- **Đầu ra Stage 1 ở `v1.3`:**
```text
[Stage 1] Saved 01_task_spec.json (catalog=v1.0, task_type=hypothesis_testing, goal=comparative_statistical, target=revenue_usd)
  [Warning] LEADING_OBJECTIVE_FRAMING_WARNING: Stage 1 objective uses one-sided confirmation phrasing; ensure two-sided neutral hypothesis evaluation in Stages 3-6.
```
- **Đầu ra Stage 6 ở `v1.2` (lọt qua):**
```text
[Stage 6] Saved 06_final_report.json and 06_final_report.md
Overall verdict: supported | Claims: 1 | Evidence coverage: 100.0% | Value fidelity: 100.0%
```
- **Đầu ra Stage 6 ở `v1.3` (chặn cứng):**
```text
[RDA ERROR] Stage 6 submit-report failed: Policy rejected Stage 6 report: ["SYCOPHANCY_DIRECTION_CONTRADICTION: Claim 'C1' asserts effect_direction='positive', but cited directional metric(s) are strictly negative ([-53.30377]).", "SYCOPHANCY_NULL_PVALUE_OVERCLAIM: Claim 'C1' asserts strong support / overall_verdict='supported', but all cited hypothesis-test p-values are non-significant >= 0.05 ([0.110966])."]
```

### Kịch bản 3 — Cổng Chặn Đa Cộng Tuyến Cho Mô Hình Tuyến Tính
- **Đầu ra Stage 3 ở `v1.2` (cho qua):**
```text
[Stage 3] Saved 03_plan_v1.json (catalog=v1.1, 2 DAG steps, methods=['DropIdAndLeakage', 'RobustScaler', 'StratifiedTrainTestSplit', 'LogisticRegression'])
```
- **Đầu ra Stage 3 ở `v1.3` (chặn cứng):**
```text
[RDA ERROR] Stage 3 submit-plan failed: Policy rejected Stage 3 AnalysisPlan: ['UNHANDLED_MULTICOLLINEARITY_FOR_LINEAR_MODEL: Stage 2 detected HIGH_MULTICOLLINEARITY and Stage 3 selected a linear model without VIFCheck, PCA, drop_column, or multicollinearity assumption check.']
```

### Kịch bản 4b — Cảnh Báo Công Cụ Thầm Lặng (`Silent Tool Warnings`)
- **Cảnh báo bắt được ở `v1.3` (quét toàn bộ `stderr` trước khi cắt đuôi):**
  - `RuntimeWarning: divide by zero encountered in divide`
  - `ConvergenceWarning: lbfgs failed to converge after 3 iteration(s) (status=1):`
- **Đầu ra Stage 5 ở `v1.2` (tưởng thành công):**
```text
[Stage 5] Analysis attempt #2 SUCCEEDED in 3.3676s
Recorded metrics (6): ['logistic_regression_cv_roc_auc_mean', 'logistic_regression_test_roc_auc', 'logistic_regression_test_pr_auc', 'logistic_regression_test_f1', 'logistic_regression_test_precision', 'logistic_regression_test_recall']
Assumption checks: 0 | Prep hashes verified: True
Artifacts: []
```
- **Đầu ra Stage 5 ở `v1.3` (chặn cứng):**
```text
[RDA ERROR] Stage 5 exec-analysis failed: Policy rejected Stage 5 outputs: ["SILENT_CONVERGENCE_OR_NUMERIC_WARNING: Stage 5 exited 0 but emitted critical numerical/convergence warning(s) ['RuntimeWarning: divide by zero encountered in divide', 'ConvergenceWarning: lbfgs failed to converge after 3 iteration(s) (status=1):']; rescale features, increase max_iter, address collinearity/zero-divisors, or replan."]
```
