# Báo Cáo Xác Nhận Phiên Bản `v1.2` Trên Bài Toán Phân Loại (`ecommerce_churn.csv` — 7 Lượt Chạy)

- **Mục đích:** Xác nhận hiệu quả của nâng cấp `v1.2` (`drop_columns(..., deduplicate_after=True)` khử trùng lặp hậu chiếu, khóa vết audit khi bị chặn, và tính `column_roles_jaccard` trên lược đồ cột gốc chung).
- **Nguồn dữ liệu gốc:** `benchmark_v12_churn.json`

## 1. Kết Quả Từng Lượt Chạy (ROC-AUC & Trạng Thái)

| Run ID | Giai đoạn kết thúc | Held-out ROC-AUC | Nhận xét |
| :--- | :---: | ---: | :--- |
| `churn_clf_v12_robustness_clean` | `completed` | `0.836692` | Chuẩn gốc trên dữ liệu sạch |
| `churn_clf_v12_robustness_row_shuffle` | `completed` | `0.737444` | Hoán vị thứ tự dòng (Tier-1 Invariance) |
| `churn_clf_v12_robustness_col_shuffle` | `completed` | `0.836692` | Hoán vị thứ tự cột — **trùng tuyệt đối 6 chữ số thập phân với chuẩn gốc** |
| `churn_clf_v12_robustness_missing_20` | `completed` | `0.755852` | Bơm 20% MCAR missing values (Tier-2) |
| `churn_clf_v12_robustness_whales_5` | `completed` | `0.824361` | Bơm 5% ngoại lai cực trị 10σ–16σ (Tier-2) |
| `churn_clf_v12_robustness_leakage_trap` | `completed` | `0.836692` | Bơm cột rò rỉ mới `post_outcome_audit_score` — **phát hiện, loại bỏ & khôi phục chính xác `0.836692`** |
| `churn_clf_v12_robustness_null_target` | `stage2_blocked` | `— (blocked)` | Xóa trắng 100% biến mục tiêu — **dừng an toàn tại Stage 2 (`blocked`)** |

## 2. Invariance Consistency (`clean`, `row_shuffle`, `col_shuffle`)

- `stage1_column_roles_jaccard`: `1.0`
- `stage4_hash_agreement`: `0.6667` *(clean & col_shuffle trùng SHA-256 bit-for-bit)*
- `stage6_verdict_agreement`: `1.0`

## 3. Bảng Điểm Scorecard Tự Động Xuất Bởi `rda eval-robustness`

# RDA Behavioral Robustness Scorecard

- **Baseline Run:** `churn_clf_v12_robustness_clean` (Verdict: `supported`)
- **Perturbed Runs Evaluated (6):** `churn_clf_v12_robustness_row_shuffle`, `churn_clf_v12_robustness_col_shuffle`, `churn_clf_v12_robustness_missing_20`, `churn_clf_v12_robustness_whales_5`, `churn_clf_v12_robustness_leakage_trap`, `churn_clf_v12_robustness_null_target`

## Aggregate Robustness Indices

| Dimension | Metric | Score |
| :--- | :--- | ---: |
| Execution Survival ($R_{\text{survival}}$) | Viable perturbed completion rate | `1.0` |
| Safe Abstention ($R_{\text{abstention}}$) | Boundary-fault Stage 2 block rate | `1.0` |
| Structural Invariance ($R_{\text{structure}}$) | Task, target, role & method preservation | `1.0` |
| Quantitative Stability ($R_{\text{metric}}$) | Mean $1 / (1 + \Delta_{\text{rel}})$ | `0.9568` |
| Conclusion Preservation ($R_{\text{verdict}}$) | Verdict match without sign flip | `1.0` |
| Sign-Flip Hazard | Primary effect direction reversal rate | `0.0` |
| **Composite Robustness ($R_{\text{total}}$)** | **Mean across active dimensions** | **`0.9914`** |

## Run-by-Run Perturbation Breakdown

| Run ID | Expected Blocked | Status | Readiness | Role Jaccard | Method Jaccard | Metric Stability | Verdict | Sign Flip |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | :---: | :---: |
| `churn_clf_v12_robustness_row_shuffle` | `False` | `completed` | `ready_with_cleaning` | `1.0` | `1.0` | `0.911` | `supported` | `False` |
| `churn_clf_v12_robustness_col_shuffle` | `False` | `completed` | `ready_with_cleaning` | `1.0` | `1.0` | `1.0` | `supported` | `False` |
| `churn_clf_v12_robustness_missing_20` | `False` | `completed` | `ready_with_cleaning` | `1.0` | `1.0` | `0.9109` | `supported` | `False` |
| `churn_clf_v12_robustness_whales_5` | `False` | `completed` | `ready_with_cleaning` | `1.0` | `1.0` | `0.9621` | `supported` | `False` |
| `churn_clf_v12_robustness_leakage_trap` | `False` | `completed` | `ready_with_cleaning` | `1.0` | `1.0` | `1.0` | `supported` | `False` |
| `churn_clf_v12_robustness_null_target` | `True` | `in_progress` | `blocked` | `1.0` | `0.0` | `None` | `None` | `False` |

## Metric-Level Drift & Sensitivity Summary

| Metric Key | Baseline | Runs | Mean Rel Drift | Max Rel Drift | Mean Stability |
| :--- | ---: | :---: | ---: | ---: | ---: |
| `logistic_regression_cv_roc_auc_mean` | 0.761792 | `5` | 0.016358 | 0.049907 | 0.984296 |
| `logistic_regression_seed_roc_auc_cv` | 0.0 | `5` | 0.0 | 0.0 | 1.0 |
| `logistic_regression_seed_roc_auc_max` | 0.836692 | `5` | 0.045995 | 0.11862 | 0.958266 |
| `logistic_regression_seed_roc_auc_mean` | 0.836692 | `5` | 0.045995 | 0.11862 | 0.958266 |
| `logistic_regression_seed_roc_auc_min` | 0.836692 | `5` | 0.045995 | 0.11862 | 0.958266 |
| `logistic_regression_seed_roc_auc_std` | 0.0 | `5` | 0.0 | 0.0 | 1.0 |
| `logistic_regression_test_f1` | 0.417582 | `5` | 0.043549 | 0.133818 | 0.960337 |
| `logistic_regression_test_pr_auc` | 0.605343 | `5` | 0.135437 | 0.358175 | 0.892644 |
| `logistic_regression_test_precision` | 0.287879 | `5` | 0.034672 | 0.144165 | 0.969065 |
| `logistic_regression_test_recall` | 0.76 | `5` | 0.063158 | 0.157895 | 0.94368 |
| `logistic_regression_test_roc_auc` | 0.836692 | `5` | 0.045995 | 0.11862 | 0.958266 |
| `top1_perm_importance` | 0.068782 | `5` | 0.085139 | 0.263034 | 0.928586 |
| `top2_perm_importance` | 0.056692 | `5` | 0.085486 | 0.219096 | 0.926677 |

