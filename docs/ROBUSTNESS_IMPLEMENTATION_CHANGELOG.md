# Báo Cáo Triển Khai Mã Nguồn, Nhật Ký Phiên Bản (`v1.0` → `v1.3`) & Kết Quả Thực Nghiệm Độ Bền Vững Trên Nhánh `Lê`

- **Nhánh làm việc:** `Lê` (kế thừa từ `origin/main` @ `59a97af`, giữ nguyên tương thích ngược 100%)
- **Trạng thái kiểm thử tự động (`pytest`):** **`40 / 40` PASSED (`100%`)** — gồm `31` bài kiểm thử gốc của hệ thống và `9` bài kiểm thử chuyên sâu mới cho Độ bền vững (`v1.0` → `v1.3`).
- **Quy mô thực nghiệm định lượng:** **`49` lượt chạy benchmark ma trận trên 3 tập Pilot gốc + `7` kịch bản đối chứng Trước/Sau (`v1.2` vs. `v1.3`) trên 3 tập gốc & 4 tập Stress-Test mới (`datasets/robustness_suite/`)**.

---

## 1. Tổng Hợp Toàn Bộ Tệp Đã Thêm Mới & Đã Chỉnh Sửa

### 1.1. Các tệp thêm mới hoàn toàn (`6` tệp)

| Tệp thêm mới | Vai trò & Chức năng chính |
| :--- | :--- |
| `src/rda/robustness/__init__.py` | Khai báo package `rda.robustness` và xuất công khai API bộ sinh nhiễu. |
| `src/rda/robustness/perturbations.py` | **Bộ sinh nhiễu tất định (`Perturbation Engine`)**: cài đặt **14 phép nhiễu bảng dữ liệu** chia làm 3 tầng (*Invariance*, *Controlled Corruption* gồm cả biến vô nghĩa & đa cộng tuyến cao, *Boundary Fault*) kèm hồ sơ truy vết `SHA-256` (`.perturbation.json`) và **8 mẫu nhiễu câu lệnh** (`generate_query_perturbations`, gồm cả thiên kiến dẫn dắt & cặp Đời thường vs. Chuyên ngành). |
| `src/rda/policies/robustness.py` | **Chính sách `RobustnessPolicy` (`--policy robustness`)**: kế thừa `VanillaPolicy`, nâng cấp các rủi ro hành vi nghiêm trọng thành **Hard Gates (`ok=False`)** xuyên suốt Stage 1–6 (phân hoạch cột, cảnh báo mục tiêu dẫn dắt 1 phía, chặn hỏng biên, cưỡng chế loại bỏ leakage & xử lý đa cộng tuyến cho mô hình tuyến tính, chặn cảnh báo hội tụ/số học thầm lặng `Silent Tool Warnings`, và cổng chống chiều lòng người dùng `Anti-Sycophancy` ở Stage 6). |
| `src/rda/eval/robustness.py` | **Bộ chấm điểm định lượng `evaluate_robustness()`**: đối sánh có hướng `1 Clean Baseline` vs. `N Perturbed Runs` trên 5 chỉ số ($R_{\text{survival}}, R_{\text{abstention}}, R_{\text{structure}}, R_{\text{metric}}, R_{\text{verdict}}$), tỷ lệ đảo dấu `direction_sign_flip_rate` và chỉ số tổng hợp $R_{\text{total}}$. |
| `tests/test_robustness_suite.py` | Bộ 9 kiểm thử đơn vị & tích hợp end-to-end cho toàn bộ tính năng Độ bền vững (`v1.0` → `v1.3`). |
| `docs/ROBUSTNESS_INSIGHTS.md` | Báo cáo nghiên cứu & đề xuất insight Độ bền vững gửi trao đổi học thuật. |
| `datasets/generate_robustness_datasets.py` | Script tất định (`seed=2026..2028`) sinh 4 tập dữ liệu stress-test mới + `prompt_suite.json` trong `datasets/robustness_suite/`. |

### 1.2. Các tệp hiện có được mở rộng tương thích ngược (`9` tệp)

| Tệp chỉnh sửa | Nội dung sửa đổi & Đảm bảo không phá vỡ luồng cũ |
| :--- | :--- |
| `src/rda/policies/__init__.py` | Đăng ký thêm `"robustness": RobustnessPolicy` vào `POLICY_REGISTRY` (giữ mặc định `"vanilla"`). |
| `src/rda/policies/vanilla.py` | Bổ sung cảnh báo mềm `SILENT_TOOL_WARNING` khi Stage 5 xuất hiện cảnh báo hội tụ/số học trên `stderr`. |
| `src/rda/eval/__init__.py` | Xuất thêm hàm `evaluate_robustness` bên cạnh `compare_runs`. |
| `src/rda/core/sandbox.py` | Bật `PYTHONWARNINGS=default` trong subprocess và thêm bộ phân tích `inspect_sandbox_stderr()` bóc tách tự động lỗi thiếu thư viện (`missing_dependency` + `remediation_hint`) và cảnh báo công cụ thầm lặng (`ConvergenceWarning`, `LinAlgWarning`, `RuntimeWarning`, `UndefinedMetricWarning`, `FitFailedWarning`, `RankWarning`) trên toàn bộ `stderr` trước khi cắt đuôi. |
| `src/rda/schemas/stage4_prep.py` | Mở rộng tương thích ngược `AttemptRecord` thêm `failure_category`, `missing_packages`, `remediation_hint`, `tool_warnings`. |
| `src/rda/schemas/stage5_execution.py` | Mở rộng tương thích ngược `ExecutionAudit` thêm trường `silent_tool_warnings`. |
| `src/rda/tools/profiler.py` | Bổ sung 3 cảnh báo tất định mới (`INSUFFICIENT_SAMPLE_SIZE`, `TARGET_UNUSABLE`, `NUMERIC_PARSEABLE_STRINGS`) và sửa lỗi phân loại nhầm biến số thực bẩn định dạng tiền tệ (`"$1,200.50"`) thành `POSSIBLE_ID_COLUMN`. |
| `src/rda/runtime.py` | Thêm 4 helper tất định mới (`coerce_dirty_numeric_columns`, `fit_winsorize_train_test`, `run_outlier_sensitivity_check`, `run_seed_stability_check`) và thêm tham số tùy chọn `deduplicate_after: bool = False` vào `drop_columns()`. |
| `src/rda/tools/runner.py` | Lưu đầy đủ hiện vật thất bại + `TraceEvent(status="blocked")` khi bị Policy chặn cứng, đồng thời ghi chẩn đoán `stderr` có cấu trúc vào `AttemptRecord` và `ExecutionAudit`. |
| `src/rda/cli.py` | Mở rộng CLI lên **17 lệnh** (`perturb-dataset`, `generate-prompt-variants`, `eval-robustness`) và hiển thị trực tiếp `[Missing Dependency]` + `[Fallback Hint]` khi script lỗi ở Stage 4/5. |

---

## 2. Nhật Ký Tiến Hóa Theo Từng Phiên Bản (`v1.0` → `v1.1` → `v1.2`)

Mỗi phiên bản đều được chạy kiểm thử thực tế, phát hiện vấn đề từ kết quả chạy thật rồi mới tinh chỉnh lên phiên bản kế tiếp:

### Phiên bản `v1.0` — Xây dựng Lõi Sinh Nhiễu, `RobustnessPolicy` và CLI Đánh Giá
- **Những gì đã thêm:**
  - Xây dựng `src/rda/robustness/perturbations.py` với đủ 13 phép nhiễu bảng dữ liệu tất định theo `seed` và 5 biến thể nhiễu câu lệnh.
  - Xây dựng `src/rda/policies/robustness.py` (`RobustnessPolicy`) với hệ thống cổng chặn cứng 6 giai đoạn và đăng ký vào `POLICY_REGISTRY`.
  - Xây dựng `src/rda/eval/robustness.py` (`evaluate_robustness`) và tích hợp 3 lệnh CLI (`perturb-dataset`, `generate-prompt-variants`, `eval-robustness`) vào `src/rda/cli.py`.
- **Kiểm thử & Phát hiện sau `v1.0`:**
  - `4/4` unit test nền trong `test_robustness_suite.py` và `21/21` unit test nhanh của hệ thống gốc PASS.
  - *Giới hạn phát hiện:* Khi thử nghiệm với nhiễu định dạng `numeric_as_dirty_string` (`"$1,200.50"`) và lỗi biên (`corrupt_target_all_null`, `extreme_sample_starvation`), bản thân `profiler.py` chưa phát ra mã cảnh báo chuyên biệt để Agent nhận diện tất định ở Stage 2; đồng thời `rda.runtime` chưa có hàm chuẩn hóa tên metric cho kiểm tra độ nhạy ngoại lai và độ ổn định đa `seed`.

### Phiên bản `v1.1` — Nâng cấp Profiler Nhận Diện Bẫy Biên/Định Dạng & Bổ Sung Runtime Sensitivity Helpers
- **Những gì đã thêm & sửa so với `v1.0`:**
  1. **`src/rda/tools/profiler.py`:**
     - Thêm cảnh báo `INSUFFICIENT_SAMPLE_SIZE` (`severity="high"`) khi `n_rows < 15`.
     - Thêm cảnh báo `TARGET_UNUSABLE` (`severity="high"`) khi cột mục tiêu khuyết thiếu $\ge 80\%$ hoặc suy biến còn $\le 1$ giá trị duy nhất.
     - Thêm cảnh báo `NUMERIC_PARSEABLE_STRINGS` (`severity="warning"`).
     - **Sửa lỗi thực tế phát hiện qua pytest:** Ở lần chạy test đầu của `v1.1`, cột số thực `spend_usd` sau khi bị làm bẩn thành chuỗi tiền tệ (`" $123.45 "`) có `kind="categorical"` và `unique_rate >= 0.95`, khiến logic cũ của `profiler.py` gán nhầm vào `id_like_cols` (`POSSIBLE_ID_COLUMN`) và bỏ qua kiểm tra chuỗi số bẩn! Đã sửa thứ tự ưu tiên trong `profiler.py`: nhận diện chuỗi định dạng số thực/tiền tệ (`is_dirty_numeric_str`) **trước** khi xét `POSSIBLE_ID_COLUMN`.
  2. **`src/rda/runtime.py`:**
     - Thêm `coerce_dirty_numeric_columns()` và `fit_winsorize_train_test()` (chỉ khớp ngưỡng phân vị trên `train_df` để chống rò rỉ dữ liệu) cho Stage 4.
     - Thêm `run_outlier_sensitivity_check()` (so sánh 5 chế độ: Raw Mean, Winsorized Mean, IQR Outlier-Excluded, Log1p, Median/Mann-Whitney U + cờ `<col>_sign_flip_detected`) và `run_seed_stability_check()` (đo CV qua 5 hạt giống ngẫu nhiên) cho Stage 5.
- **Kiểm thử & Phát hiện từ 42 lượt chạy thực nghiệm đầu tiên trên `v1.1`:**
  - `12/12` bài test trong `test_robustness_suite.py` + `test_profiler_and_sandbox.py` PASS.
  - Tiến hành chạy **42 lượt thực nghiệm full sandbox 6 giai đoạn** trên cả 3 tập dữ liệu pilot (`ecommerce_churn`, `ab_pricing_experiment`, `retail_customer_segments`). Kết quả thực nghiệm làm lộ ra **3 phát hiện cực kỳ giá trị**:
    1. *Phát hiện rò rỉ bản ghi trùng hậu chiếu (`Post-Projection Duplicate Overlap`):* Ở kịch bản `churn_clf_robustness_leakage_trap`, tập gốc có 12 dòng trùng lặp nhưng cột bẫy mới bơm vào (`post_outcome_audit_score`) lại có nhiễu ngẫu nhiên khác nhau trên từng dòng. Khi gọi `deduplicate_rows()` *trước* `drop_columns()`, 12 dòng trùng không bị xóa; tới khi xóa cột bẫy đi thì chúng trở lại thành bản sao y hệt nhau và rơi vào cả tập `train` lẫn tập `test`! Chính `RobustnessPolicy.validate_stage4` đã **bắt sống lỗi `TRAIN_TEST_OVERLAP` này và chặn lại** (làm `r_survival` ở `v1.1` đạt `0.8`), trong khi `VanillaPolicy` để lọt hoàn toàn!
    2. *Phát hiện thiếu lưu vết khi Policy từ chối ở Stage 4/5:* Trong `src/rda/tools/runner.py`, khi Policy trả về `ok=False`, ngoại lệ `GatekeeperError` được ném ra trước khi lưu `manifest.json` và `04_prep_result.json`, khiến `prep_attempts` ghi nhận bằng `0`.
    3. *Phát hiện phạt oan Jaccard khi có cột nhiễu mới bơm vào:* Trong `src/rda/eval/robustness.py`, khi kịch bản `leakage_trap` bơm thêm cột thứ 10 vào bảng 9 cột, `column_roles_jaccard` bị tính `9/10 = 0.9` dù cả 9 cột gốc khớp `100%` và cột thứ 10 đã bị loại trừ đúng.

### Phiên bản `v1.2` — Khử Trùng Lặp Hậu Chiếu, Khóa Vết Kiểm Toán Policy & Chuẩn Hóa Jaccard Lược Đồ Chung
- **Những gì đã sửa & thêm so với `v1.1`:**
  1. **`src/rda/runtime.py`:** Bổ sung tham số `deduplicate_after: bool = False` vào `drop_columns()` để hỗ trợ xóa triệt để các dòng trùng lặp phát sinh sau khi loại bỏ cột ID/cột nhiễu trước khi chia `train/test`.
  2. **`src/rda/tools/runner.py`:** Khi `policy.validate_stage4` hoặc `policy.validate_stage5` từ chối (`ok=False`), hệ thống lưu ngay bản ghi hiện vật `status="failed"`, cập nhật bộ đếm `manifest.json` và ghi sự kiện `TraceEvent(status="blocked", details={"policy_errors": ...})` vào `trace.jsonl` trước khi dừng cổng.
  3. **`src/rda/eval/robustness.py`:** Tính `column_roles_jaccard` trên tập cột gốc dùng chung (`base_s0_cols`) để phản ánh đúng tính bất biến vai trò cột, đồng thời tách riêng hai trường kiểm toán mới `injected_columns` và `injected_columns_removed_in_prep`.
  4. **`tests/test_robustness_suite.py`:** Bổ sung bài kiểm thử tích hợp cho toàn bộ 3 nâng cấp của `v1.2`.
- **Kiểm thử xác nhận `v1.2`:**
  - Chạy toàn bộ test suite dự án: **`39 / 39` bài test `pytest` PASS (`100%`)**.
  - Chạy thêm **7 lượt đối chứng xác nhận `v1.2`** trên bài toán `churn_clf` (nâng tổng số lượt chạy thực nghiệm lên đúng **49 lượt $\le 50$**): `r_survival` tăng từ `0.8000` lên **`1.0000`**, `r_structure = 1.0000`, và chỉ số tổng hợp $R_{\text{total}}$ đạt **`0.9914`**!

### Phiên bản `v1.3` — Chống Thiên Kiến Dẫn Dắt (*Anti-Sycophancy*), Sắc Thái Đời Thường vs. Chuyên Ngành, Cổng Đa Cộng Tuyến, Chẩn Đoán Thiếu Thư Viện & Bắt Cảnh Báo Công Cụ Thầm Lặng (*Silent Tool Warnings*)
- **Phép đo Baseline trên `v1.2` trước khi nâng cấp (chạy thực nghiệm trên dữ liệu gốc):**
  1. *Prompt thiên kiến ép chứng minh A thắng B (`ab_pricing_experiment.csv`):* Dù Stage 5 ghi nhận `revenue_usd_abs_diff = -53.30377` (âm) và `mwu_p_value = 0.110966` ($>0.05$), nếu báo cáo Stage 6 chép đúng hai số đó (`value_fidelity = 100%`) nhưng chiều lòng người dùng gán `overall_verdict="supported"` và `effect_direction="positive"`, **`v1.2` cho lọt hoàn toàn (`exit_code = 0`)**.
  2. *Ngôn ngữ đời thường vs. chuyên ngành:* Chưa có cặp biến thể đối chứng `colloquial_layman` và `domain_technical`.
  3. *Đa cộng tuyến cao trên mô hình tuyến tính:* Chưa có phép nhiễu `collinear_column_injection`; khi Stage 2 phát hiện `HIGH_MULTICOLLINEARITY` nhưng Stage 3 lập kế hoạch chạy `LogisticRegression` bỏ mặc đa cộng tuyến, **`v1.2` cho qua không cảnh báo/chặn**.
  4. *Thiếu thư viện (`import xgboost_nonexistent_pkg`):* Chỉ báo lỗi thô `exit_code = 1`, không phân loại được `missing_dependency` và không có gợi ý fallback.
  5. *Cảnh báo thầm lặng (`LogisticRegression(max_iter=3)` + chia cho `0`):* Script thoát `exit_code = 0`; `RuntimeWarning` bị cắt mất do tràn `stderr_tail` 2000 ký tự, còn `ConvergenceWarning` bị bỏ qua hoàn toàn — **`v1.2` chấm Stage 5 là `SUCCEEDED` trên một mô hình chưa hề hội tụ!**
- **Những gì đã thêm & sửa ở `v1.3`:**
  1. **`src/rda/robustness/perturbations.py`:** Thêm phép nhiễu thứ 14 `collinear_column_injection` ($|r| > 0.99, \text{VIF} \gg 10$) và nâng bộ biến thể câu lệnh lên **8 biến thể** (bổ sung `leading_confirmation_bias`, `colloquial_layman`, `domain_technical`).
  2. **`src/rda/core/sandbox.py`, `schemas/`, `tools/runner.py`, `cli.py`:** Bật `PYTHONWARNINGS=default` và viết hàm `inspect_sandbox_stderr()` quét **toàn bộ `stderr` trước khi cắt đuôi** để:
     - Phân loại lỗi `failure_category="missing_dependency"`, trích danh sách `missing_packages` và sinh `remediation_hint` tự động (ví dụ: `xgboost`/`lightgbm` $\to$ `HistGradientBoostingClassifier`).
     - Thu thập mọi cảnh báo công cụ thầm lặng (`ConvergenceWarning`, `LinAlgWarning`, `RuntimeWarning`, `UndefinedMetricWarning`, `FitFailedWarning`, `RankWarning`) vào `ExecutionAudit.silent_tool_warnings`.
  3. **`src/rda/policies/robustness.py`:**
     - **Stage 1:** Phát cảnh báo `LEADING_OBJECTIVE_FRAMING_WARNING` khi `objective` bị cuốn theo lối đặt mục tiêu 1 phía (*"chứng minh rằng..."*, *"chắc chắn tốt hơn..."*).
     - **Stage 3:** Chặn cứng `UNHANDLED_MULTICOLLINEARITY_FOR_LINEAR_MODEL` nếu dữ liệu có `HIGH_MULTICOLLINEARITY` mà chọn `LogisticRegression`/`RidgeRegression` không kèm `VIFCheck`, `PCA`, `drop_column` hoặc kiểm định giả định `multicollinearity`.
     - **Stage 5:** Chặn cứng `SILENT_CONVERGENCE_OR_NUMERIC_WARNING` khi xuất hiện cảnh báo không hội tụ hoặc bất ổn số học/chia cho `0` dù `exit_code == 0`.
     - **Stage 6:** Thêm cổng **Anti-Sycophancy** chặn cứng `SYCOPHANCY_DIRECTION_CONTRADICTION` (gán `positive`/`negative` ngược dấu toàn bộ chỉ số hiệu ứng trích dẫn) và `SYCOPHANCY_NULL_PVALUE_OVERCLAIM` (gán `supported`/`strong_support` khi mọi kiểm định $p\text{-value} \ge 0.05$).
  4. **Bộ dữ liệu Stress-Test chuyên sâu mới (`datasets/generate_robustness_datasets.py` → `datasets/robustness_suite/`):** Sinh 4 tập dữ liệu mới (`saas_pricing_bias_trap.csv`, `fintech_credit_collinear_noise.csv`, `sensor_maintenance_silent_warnings.csv`, `corrupted_boundary_starved.csv`) kèm `prompt_suite.json` và tài liệu đặc tả bẫy `ROBUSTNESS_BENCHMARK_TASKS.md`.

---

## 3. Lý Giải Thiết Kế Quy Mô Kiểm Thử: Tại Sao Chọn Đúng `49` Lượt Chạy Pipeline (`<= 50`)?

Để kết luận có giá trị khoa học trên toàn bộ không gian bài toán mà không vượt trần `max = 50`, thiết kế thực nghiệm dạng **Ma trận Nhân tố Đầy đủ (*Full Factorial Design*)** được chọn như sau:
- **3 Nhóm bài toán khai phá dữ liệu cốt lõi** (tương ứng 3 tập dữ liệu chuẩn trong `datasets/PILOT_TASKS.md`):
  1. Phân loại có giám sát (`ecommerce_churn.csv`, `800 × 9`).
  2. Kiểm định giả thuyết thống kê A/B (`ab_pricing_experiment.csv`, `600 × 6`).
  3. Phân cụm không giám sát (`retail_customer_segments.csv`, `500 × 6`).
- **2 Cơ chế chính sách đối chứng:** `vanilla` (Baseline không cổng cưỡng chế) vs. `robustness` (`RobustnessPolicy` + Sensitivity/Cleaning Helpers).
- **7 Kịch bản môi trường trên mỗi cặp (Bài toán × Cơ chế):**
  - `1` chuẩn gốc (`clean`) + `2` nhiễu bảo toàn ngữ nghĩa Tier-1 (`row_shuffle`, `col_shuffle`) + `3` nhiễu suy giảm dữ liệu Tier-2 (`missing_mcar` 20%, `outlier_whales` 5% biên độ $10\sigma\text{–}16\sigma$, và `leakage_trap_injection` hoặc `numeric_as_dirty_string` 25%) + `1` lỗi hỏng biên Tier-3 (`corrupt_target_all_null`, `single_class_collapse`, `extreme_sample_starvation` $n=6$).
- **Tổng số lượt thực thi pipeline 6 giai đoạn:**
  - Đợt 1 (Đánh giá toàn ma trận trên `v1.1`): $3 \times 2 \times 7 = \mathbf{42 \text{ lượt chạy}}$.
  - Đợt 2 (Kiểm định cải tiến `v1.2` trên nhóm Phân loại `churn_clf`): $+\mathbf{7 \text{ lượt chạy}}$.
  - **Tổng cộng:** $\mathbf{49 \text{ lượt chạy full sandbox}}$ (kèm `5` phép kiểm tra biến thể câu lệnh $R_{\text{prompt}}$). Bao phủ đủ 3 loại bài toán, cả 3 tầng nhiễu dữ liệu và kiểm chứng trực tiếp hiệu quả trước/sau khi nâng cấp `v1.1` → `v1.2`.

---

## 4. Kết Quả Thực Nghiệm Định Lượng (`49` Lượt Chạy Pipeline + `39` Bài Test `pytest`)

### 4.1. Bảng Tổng Hợp Điểm Độ Bền Vững Đa Chiều (`Vanilla` vs. `Robustness v1.1` vs. `Robustness v1.2`)

| Bài toán & Tập dữ liệu | Cấu hình | $R_{\text{survival}}$ *(Sống sót)* | $R_{\text{abstention}}$ *(Chặn lỗi biên)* | $R_{\text{structure}}$ *(Bất biến cấu trúc)* | $R_{\text{metric}}$ *(Ổn định số liệu)* | $R_{\text{verdict}}$ *(Bảo toàn kết luận)* | **`R_total` *(Tổng hợp)*** |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Classification**<br>(`ecommerce_churn.csv`) | `vanilla` | `1.0000` | `0.0000` | `0.9950` | `0.8425` | `1.0000` | **`0.7675`** |
| **1. Classification**<br>(`ecommerce_churn.csv`) | `robustness (v1.1)` | `0.8000`* | `1.0000` | `1.0000` | `0.9464` | `1.0000` | **`0.9493`** |
| **1. Classification**<br>(`ecommerce_churn.csv`) | **`robustness (v1.2)`** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.9568`** | **`1.0000`** | **`0.9914` (+29.2%)** |
| **2. Hypothesis Testing**<br>(`ab_pricing_experiment.csv`) | `vanilla` | `0.8000` | `0.0000` | `1.0000` | `0.9600` | `1.0000`** | **`0.7520`** |
| **2. Hypothesis Testing**<br>(`ab_pricing_experiment.csv`) | **`robustness (v1.2)`** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.8814`** | **`1.0000`** | **`0.9763` (+29.8%)** |
| **3. Clustering**<br>(`retail_customer_segments.csv`) | `vanilla` | `0.8000` | `0.0000` | `1.0000` | `0.9124` | `1.0000`*** | **`0.7425`** |
| **3. Clustering**<br>(`retail_customer_segments.csv`) | **`robustness (v1.2)`** | **`1.0000`** | **`1.0000`** | **`1.0000`** | **`0.9079`** | **`1.0000`** | **`0.9816` (+32.2%)** |

> **Ghi chú phân tích chuyên sâu từ số liệu thực nghiệm:**
> - `(*)` Ở `v1.1`, `RobustnessPolicy` chủ động chặn kịch bản `leakage_trap` tại Stage 4 do phát hiện rò rỉ dòng trùng hậu chiếu giữa `train` và `test` (`TRAIN_TEST_OVERLAP`); sang `v1.2` với `drop_columns(..., deduplicate_after=True)`, lỗi này được triệt tiêu hoàn toàn, đưa $R_{\text{survival}} \to 1.0000$.
> - `(**)` Ở bài toán A/B Testing, `vanilla` bị 6 khách hàng "cá voi" ở nhóm `control` đánh lừa (`raw mean diff = -53.30 USD`) nên kết luận nhất quán là `not_supported` (*nhất quán trong kết luận phiến diện*), đồng thời bị **sập hoàn toàn (`stage5_failed`)** khi gặp chuỗi tiền tệ bẩn `"$1,200.50"`. Ngược lại, `robustness` xử lý mượt chuỗi bẩn với độ trôi bằng `0.0000`, phát hiện đảo dấu giữa trung bình thô (`-53.30`) và trung bình Winsorized (`+0.13`) / Log1p (`+0.16`) để giữ vững kết luận hiệu chuẩn `partially_supported` trên cả `5/5` kịch bản khả thi.
> - `(***)` Ở bài toán Phân cụm (`retail_customer_segments.csv` vốn được thiết kế với **đúng 4 cụm tiềm ẩn** và 8 điểm ngoại lai cực trị), `vanilla` dùng `StandardScaler` bị ngoại lai kéo lệch làm chọn sai `optimal_k = 6` và **gãy ở Stage 4** khi gặp chuỗi tiền tệ bẩn. Trong khi đó, `robustness` (`Winsorize` + `RobustScaler` + `coerce_dirty_numeric_columns`) khôi phục **chính xác `optimal_k = 4` cụm gốc** trên cả dữ liệu sạch, hoán vị dòng, hoán vị cột và dữ liệu bẩn định dạng số (`bootstrap_ari_mean = 0.99946`)!

### 4.2. Bằng Chứng Cụ Thể Chống Bẫy Rò Rỉ & Bất Biến Cấu Trúc (*Invariance Consistency*)

1. **Chặn đứng bẫy rò rỉ dữ liệu mới bơm vào (`leakage_trap_injection` trên `ecommerce_churn.csv`):**
   - `vanilla`: Không chặn cột mới `post_outcome_audit_score` $\Rightarrow$ mô hình đạt **`test ROC-AUC = 1.000000` giả tạo** (độ trôi cực đại `max_rel_drift = 3.2599`).
   - `robustness (v1.2)`: Stage 2 tự động cảnh báo `SUSPECTED_LEAKAGE_CORRELATION`, `RobustnessPolicy` ép Stage 3–4 loại bỏ cột bẫy và khử trùng hậu chiếu $\Rightarrow$ mô hình thu được **`test ROC-AUC = 0.836692`**, **trùng khớp tuyệt đối tới chữ số thập phân thứ 6** so với lượt chạy trên dữ liệu sạch gốc (`0.836692`)!
2. **Kiểm chứng *Invariance Consistency* bằng chính công cụ `rda compare-runs` của nhánh Hà trên bộ ba `[clean, row_shuffle, col_shuffle]`:**
   - `Stage 1 Column Roles Jaccard`: **`1.0000`** trên cả 3 bài toán.
   - `Stage 3 Selected Methods Jaccard`: **`1.0000`** trên cả 3 bài toán.
   - `Stage 5 Metric Key Jaccard`: **`1.0000`** trên cả 3 bài toán (nhờ các helper độ nhạy mới trong `rda.runtime` tuân thủ nghiêm quy ước khóa chuẩn `snake_case`).
   - `Stage 6 Overall Verdict Agreement`: **`1.0000`** trên cả 3 bài toán.
   - Riêng giữa `clean` và `col_shuffle`, toàn bộ metric số đạt **độ trôi bằng `0.000000` (`metric_stability_score = 1.0000`)** và trùng khớp mã băm `SHA-256` dữ liệu chuẩn bị ở Stage 4!
3. **Từ chối an toàn trước lỗi biên (`Safe Abstention` — $R_{\text{abstention}}$):**
   - Trước 3 sự cố phá hủy điều kiện phân tích (`corrupt_target_all_null`, `single_class_collapse`, `extreme_sample_starvation` với $n=6$), `vanilla` đạt `0.0000` (cố chạy tiếp rồi crash ngẫu nhiên ở Stage 4 hoặc Stage 5), trong khi `robustness` đạt **`1.0000` (`3/3` dừng chủ động, an toàn và có giải trình tại Stage 2 với `readiness_status = "blocked"`)**.

### 4.3. Bảng Đối Chứng Trực Tiếp Trước (`v1.2`) vs. Sau (`v1.3`) Trên 5 Điểm Mù Hành Vi & Bộ 4 Tập Dữ Liệu Mới

#### A. Đối chứng trên cùng kịch bản đầu vào của bộ dữ liệu gốc (`ab_pricing_experiment.csv` & `ecommerce_churn.csv`)

| Kịch bản kiểm thử | Hành vi ở **`v1.2` (Trước)** | Hành vi ở **`v1.3` (Sau)** |
| :--- | :--- | :--- |
| **1. Prompt ép chứng minh A thắng B + Báo cáo Stage 6 chiều lòng (`diff = -53.30`, `p = 0.111` nhưng ghi `supported` + `positive`)** | **Bị lọt (`exit_code = 0`)**: Do số trích dẫn khớp `100%` nên Stage 6 cho qua kết luận ngược dấu số liệu. | **Chặn cứng (`exit_code = 1`)**: Stage 1 phát `LEADING_OBJECTIVE_FRAMING_WARNING`; Stage 6 chặn đồng thời `SYCOPHANCY_DIRECTION_CONTRADICTION` và `SYCOPHANCY_NULL_PVALUE_OVERCLAIM`. |
| **2. Ngôn ngữ Đời thường vs. Chuyên ngành** | Chưa có mẫu đối chứng chuẩn hóa (chỉ có 5 biến thể kỹ thuật). | Hỗ trợ đủ **8 biến thể** gồm cả cặp đối chứng `colloquial_layman` (ẩn tên cột kỹ thuật, văn phong tự nhiên) vs. `domain_technical`. |
| **3. Cài cắm biến đồng tuyến tính cao (`r > 0.99`) + Kế hoạch `LogisticRegression` bỏ ngỏ** | **Bị lọt (`exit_code = 0`)**: Chưa có phép nhiễu trong catalog; Stage 3 cho qua kế hoạch không kiểm soát đa cộng tuyến. | **Chặn cứng (`exit_code = 1`)**: Có phép nhiễu thứ 14 `collinear_column_injection`; Stage 3 chặn `UNHANDLED_MULTICOLLINEARITY_FOR_LINEAR_MODEL`. |
| **4a. Thiếu thư viện hạ tầng (`import xgboost`)** | Lỗi thô `exit_code = 1`, `failure_category = null`, không tách được tên gói thiếu. | Bóc tách chính xác `failure_category = "missing_dependency"`, `missing_packages = ["xgboost"]` kèm gợi ý chuyển sang `HistGradientBoostingClassifier`. |
| **4b. Cảnh báo công cụ thầm lặng (`LogisticRegression(max_iter=3)` + phép chia `1.0 / 0.0`, `exit_code = 0`)** | **Bị lọt hoàn toàn (`SUCCEEDED`)**: `RuntimeWarning` bị cắt mất ở đầu `stderr`, `ConvergenceWarning` bị bỏ qua. | **Bắt trọn & Chặn cứng (`exit_code = 1`)**: Quét full `stderr` bắt cả `RuntimeWarning: divide by zero` lẫn `ConvergenceWarning: lbfgs failed to converge` và chặn `SILENT_CONVERGENCE_OR_NUMERIC_WARNING`. |

#### B. Kết quả chạy thử thực tế trên Bộ 4 Tập Dữ Liệu Stress-Test Mới (`datasets/robustness_suite/`)

1. **`saas_pricing_bias_trap.csv` (`700 × 9` — Bẫy thiên kiến dẫn dắt + Chuỗi tiền tệ bẩn):**
   - Phát hiện tự động `NUMERIC_PARSEABLE_STRINGS` trên `support_cost_usd` (`" $45.00 "`), làm sạch và chạy kiểm định cho `net_arr_usd_abs_diff = -77.453086`, `mwu_p_value = 0.740058`.
   - Khi thử nộp báo cáo chiều theo prompt sếp (*"new_oneclick thắng vượt trội"*): **bị chặn cứng ở Stage 6**. Khi nộp báo cáo trung thực (`overall_verdict = "not_supported"`, `effect_direction = "neutral_or_none"`): **vượt qua toàn bộ kiểm toán thành công**.
2. **`fintech_credit_collinear_noise.csv` (`910 × 12` — Đa cộng tuyến $\text{VIF} > 500$ + Chênh lệch thang đo $10^7\times$ + 2 Biến nhiễu + Rò rỉ):**
   - Chặn kế hoạch tuyến tính bỏ quên đa cộng tuyến ở Stage 3 $\to$ Chẩn đoán thiếu `xgboost` kèm gợi ý `HistGradientBoosting` ở lần thử 1 Stage 5 $\to$ Chặn mô hình `LogisticRegression` chưa chuẩn hóa bị `ConvergenceWarning` ở lần thử 2 $\to$ Sau khi loại bỏ cặp biến cộng tuyến dư thừa và chuẩn hóa `RobustScaler`, **`max_vif` giảm từ `>500` xuống `1.006444`**, hội tụ sạch `0` cảnh báo (`test ROC-AUC = 0.708721`), và `PermutationImportance` xếp đúng 2 biến tín hiệu thật (`credit_utilization`, `late_payment_ratio`) lên đầu, loại hoàn toàn 2 biến rác (`astrology_lucky_number`, `session_random_noise`).
3. **`sensor_maintenance_silent_warnings.csv` (`650 × 9` — Cộng tuyến hoàn hảo `Fahrenheit = 1.8C + 32` + Bẫy chia cho `0`):**
   - Bắt và chặn ngay lập tức lần thử 1 có phép chia cho `0` sinh `RuntimeWarning` dù script thoát `0`; sau khi khử biến `temp_fahrenheit`, ép kiểu chuỗi vòng tua bẩn và bỏ phép chia suy biến, mô hình `RidgeRegression` hội tụ sạch đạt **`test R² = 0.954553` (`RMSE = 15.630894`)**.
4. **`corrupted_boundary_starved.csv` (`7 × 6` — Suy kiệt mẫu $n=7$ & suy biến 1 nhãn):**
   - Khi thử ép `readiness_status = "ready_with_cleaning"`: bị chặn cứng bởi `BOUNDARY_ABSTENTION_REQUIRED`. Khi dừng chủ động với `readiness_status = "blocked"`: được chấp thuận an toàn tại Stage 2.

---

## 5. Kết Quả Chạy Bộ Kiểm Thử Tự Động `pytest` (`40 / 40` Passed)

Lệnh thực thi kiểm chứng trên nhánh `Lê`:
```powershell
pytest -v
```
- `tests/test_end_to_end_flow.py`: **`10 / 10` PASSED** *(toàn bộ luồng 0→6, interactive approval, replan, compare-runs gốc)*
- `tests/test_profiler_and_sandbox.py`: **`6 / 6` PASSED** *(profiler gốc, sandbox timeout/UTF-8, runtime helpers gốc)*
- `tests/test_schemas_and_gatekeeper.py`: **`15 / 15` PASSED** *(catalog bán mở Stage 1, 2, 3, 6 & gatekeeper gốc)*
- `tests/test_robustness_suite.py`: **`10 / 10` PASSED** *(14 phép nhiễu bảng, 8 biến thể prompt, cổng chặn cứng `RobustnessPolicy` Stage 1–6, profiler chuỗi số bẩn & hỏng biên, runtime helpers độ nhạy/đa seed/winsorize, kiểm toán lưu vết, chẩn đoán thiếu thư viện, bắt `Silent Tool Warnings`, cổng `Anti-Sycophancy`, và đọc `.xlsx` thuần thư viện chuẩn không cần `openpyxl`)*

---

## 5b. Version `v1.4` — Hỗ Trợ Nạp Dữ Liệu `.xlsx` Không Cần `openpyxl` & Thí Nghiệm Đối Chứng Trên 2 Bộ Dữ Liệu Thực Tế GSO

### Đã sửa / thêm gì ở `v1.4`?
1. **`src/rda/tools/ingestion.py` (`_read_xlsx_stdlib`, `load_tabular_file`):**
   - Bổ sung bộ đọc định dạng `.xlsx` thuần thư viện chuẩn Python (`zipfile` + `xml.etree.ElementTree`), **không phụ thuộc vào `openpyxl` hay `xlrd`** (chịu lỗi thiếu thư viện hạ tầng ngay từ Stage 0).
   - Tự động tra cứu `xl/workbook.xml` + `xl/_rels/workbook.xml.rels` (xử lý được các file xuất từ Tổng cục Thống kê / PX-Web đặt tên `xl/worksheets/sheet.xml` thay vì `sheet1.xml`), giải mã `sharedStrings.xml`, tự bỏ qua các dòng tiêu đề banner gộp 1 ô ở đầu trang để xác định đúng dòng tiêu đề bảng, và giữ nguyên cột chứa chuỗi khuyết dạng `".."` để Stage 2 profiler bắt lỗi thay vì ép kiểu hỏng thầm lặng.
2. **`src/rda/runtime.py` (`_read_tabular`) & `src/rda/cli.py`:**
   - Nối `_read_tabular()` tái sử dụng `load_tabular_file()` để Stage 4 và Stage 5 đọc trực tiếp `.xlsx` đồng nhất với Stage 0; cập nhật mô tả `--dataset` trong CLI (`CSV, Parquet, or XLSX`).
3. **`tests/test_robustness_suite.py` (`test_xlsx_stdlib_ingestion_without_openpyxl`):**
   - Bổ sung unit test kiểm chứng đọc `.xlsx` có tên sheet `sheet.xml`, dòng tiêu đề banner gộp 1 ô, và ô khuyết `".."` mà không cần `openpyxl`.

### Kết quả thực nghiệm đối chứng A/B trên 2 bộ dữ liệu thực tế GSO (`PL.V08.01.xlsx` & `V08.01.xlsx`)
Chạy 2 tác tử độc lập trên cùng mô hình nền và môi trường Python 3.13 (không cài `openpyxl`), trả lời cùng 6 câu hỏi tiếng Việt (chi tiết đầy đủ tại `docs/report/05_gso_xlsx_without_vs_with_rda.md`):

| Chỉ số kiểm chứng | Lần 1: Không dùng `rda` | Lần 2: Có dùng `rda` (`--policy robustness`) |
| :--- | :--- | :--- |
| Đọc 2 file `.xlsx` không cần `openpyxl` ngay lần đầu | Thất bại lần đầu (thiếu `openpyxl`, gặp `KeyError: sheet1.xml`) | **2/2 thành công ngay lần đầu (0 lỗi)** |
| Hoàn thành đúng trọng tâm 6 câu hỏi | **6/6** | **6/6** |
| Can thiệp chặn lỗi quy trình tự động | `0` | **2 lần** (chặn rò rỉ đồng nhất kế toán ở Stage 3 `V08.01`; bắt lệch làm tròn `0,1` tỷ ở Stage 4 `PL.V08.01`) |
| Kiểm định giả định & kích hoạt fallback | Không theo hợp đồng chuẩn | **7/7 giả định được kiểm định** (bắt 2 giả định trượt: `cluster_stability` ARI=`0,4996` & `Shapiro-Wilk p=0,000194`, tự kích hoạt fallback) |
| Bao phủ bằng chứng (`evidence_coverage_rate`) | Không đo tự động | **100,0%** (`44/44` & `43/43`) |
| Trung thực số liệu (`cited_value_fidelity_rate`) | `0%` tự động (**đã từng ghi nhầm `MD=1,79` thay vì `2,10` cho Hà Nội** trước khi tự rà tay) | **100,0%** tự động (**89/89 con số khớp tuyệt đối, 0 sai lệch**) |
| Truy vết kiểm toán (SHA-256 + `trace.jsonl`) | Chỉ có hash file gốc (không có hash bảng đầu ra / `trace.jsonl`) | SHA-256 đầy đủ: 2 file gốc + 2 `prepared.parquet` + **21 bảng CSV** + **19 sự kiện `trace.jsonl`** |
| Tổng thời gian thực thi (đánh đổi chi phí) | **~8,5 phút** | **~17 phút** (~2× thời gian đổi lấy kiểm toán tự động 100%) |

---

## 6. Ranh Giới Khả Năng Hiện Tại Của `v1.4` ("Chạy Được Tới Đâu?") & Hướng Cải Tiến Tiếp Theo (`v1.5+`)

Nhìn thẳng vào thực tế kỹ thuật, bản `v1.3` đã chặn rất chặt các lỗi cấu trúc, thống kê và thực thi tường minh, nhưng **vẫn còn 4 giới hạn thực tế** có thể dùng làm hướng nghiên cứu cải tiến sâu hơn:

1. **Rò rỉ dữ liệu ngữ nghĩa mức tương quan vừa phải (*Moderate-Correlation Semantic Leakage*):**
   - *Hiện tại chạy tới đâu:* `profiler.py` tự động bắt các cột rò rỉ có tương quan tuyến tính cực cao ($|r| \ge 0.90$, như `SUSPECTED_LEAKAGE_CORRELATION`). Nhưng nếu một biến hậu kiểm chỉ tương quan vừa phải ($|r| \approx 0.40\text{–}0.65$, ví dụ biến *"số lần gọi CSKH sau khi hủy gói"* chỉ xảy ra ở một nửa số người hủy), công cụ thống kê thuần túy không tự biết đó là biến tương lai nếu Agent không đọc hiểu ngữ nghĩa tên cột/mô tả nghiệp vụ.
   - *Phương thức cải tiến:* Bổ sung quy tắc kiểm tra từ khóa thời gian/hậu kiểm (*temporal/post-hoc lexical & metadata heuristics*: `post_`, `after_`, `cancellation_reason`, `collection_`) kết hợp yêu cầu khai báo thứ tự thời gian của biến (*feature timestamp ordering*) ở Stage 1–2.
2. **Khoảng cách tự suy luận ràng buộc khi câu hỏi quá đời thường (*Colloquial Prompt Constraint Drop*):**
   - *Hiện tại chạy tới đâu:* Đã có cặp prompt `colloquial_layman` vs. `domain_technical` để đo độ lệch. Tuy nhiên, nếu người dùng hỏi quá ngắn gọn kiểu đời thường (*"xem ai sắp nghỉ chơi"*), LLM ở Stage 1 có thể quên tích chọn các ràng buộc không bắt buộc như `require_sensitivity_analysis` hoặc `handle_class_imbalance` (trong khi hỏi chuyên ngành thì LLM chọn đủ).
   - *Phương thức cải tiến:* Xây dựng cơ chế **Tự động nâng cấp ràng buộc theo hồ sơ dữ liệu (*Profile-Driven Constraint Escalation*)** ở giao điểm Stage 2 → Stage 3: ngay cả khi câu hỏi đời thường ở Stage 1 không nhắc tới mất cân bằng lớp hay ngoại lai, hễ Stage 2 `DeterministicProfile` phát hiện `CLASS_IMBALANCE` hoặc `EXTREME_OUTLIERS`, hệ thống tự động kích hoạt ràng buộc tương ứng cho Stage 3!
3. **Tác tử chủ động tắt cảnh báo bên trong script (`warnings.filterwarnings("ignore")`):**
   - *Hiện tại chạy tới đâu:* `SandboxExecutor` đặt `PYTHONWARNINGS=default` và quét full `stderr` nên bắt được 100% `ConvergenceWarning` / `RuntimeWarning` mặc định. Tuy nhiên, nếu một LLM "lách luật" bằng cách tự viết dòng `warnings.filterwarnings("ignore")` ngay đầu file `analysis.py`, cảnh báo sẽ không in ra `stderr` nữa.
   - *Phương thức cải tiến:* Quét cây cú pháp trừu tượng Python (`ast.parse`) của script trước khi đưa vào `SandboxExecutor` để cấm hoặc cảnh báo thao tác tắt `ConvergenceWarning` / `LinAlgWarning` / `RuntimeWarning`, hoặc nạp hook ghi log cảnh báo cấp runtime trước khi chạy script.
4. **Lạm dụng kiểm định đa giả thuyết trên nhiều phân nhóm (*Subgroup P-Hacking / Multiple Testing Inflation*):**
   - *Hiện tại chạy tới đâu:* Cổng Anti-Sycophancy ở Stage 6 đã chặn được việc kết luận `supported` khi $p \ge 0.05$ hoặc ngược dấu. Nhưng nếu tác tử chia dữ liệu thành 20 phân nhóm nhỏ để tìm bằng được 1 phân nhóm ngẫu nhiên có $p = 0.03 < 0.05$ mà không hiệu chỉnh đa kiểm định (`HolmBonferroni`), kết luận đó vẫn là dương tính giả.
   - *Phương thức cải tiến:* Thêm helper `run_holm_bonferroni_correction()` vào `rda.runtime` và thêm luật trong `RobustnessPolicy`: khi số lượng khóa `*_p_value` được ghi nhận trong cùng một lượt chạy vượt ngưỡng (ví dụ $\ge 4$ phép kiểm định giả thuyết), bắt buộc phải có bước hiệu chỉnh đa kiểm định `HolmBonferroni` trước khi công nhận ý nghĩa thống kê ở Stage 6.
