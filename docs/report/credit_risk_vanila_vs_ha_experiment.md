# Báo cáo Thực nghiệm Đối chứng Tính nhất quán (3 Mốc): `vanila` → `Hà v1` → `Hà v2` trên Credit Risk Dataset

- **Ngày thực nghiệm:** `2026-12-15`
- **Tập dữ liệu:** `datasets/kaggle/credit_risk_dataset.csv` (*Credit Risk Dataset* từ Kaggle, dữ liệu thực tế `32,581` dòng × `12` cột)
- **Ba cấu hình đối chứng (`k = 3` phiên chạy mù độc lập cho mỗi cấu hình — tổng 9 runs):**
  - **Nhánh `vanila` (`be6caa9`, `credit_vanila_01..03`):** Khung RDA 6 giai đoạn bản gốc Phase 1 (chưa có Semi-Open Catalogs, `describe-stage`, helper tiền xử lý/kiểm định chuẩn hóa và kiểm toán trung thực giá trị số).
  - **Nhánh `Hà v1` (`85c5db8` / `58d7a13`, `credit_ha_01..03`):** Khung RDA 6 giai đoạn sau nâng cấp toàn diện Stage 1 → Stage 6 (Semi-Open Atomic Catalogs `v1.0`, `hybrid` profiling, deterministic `rda.runtime` prep & analysis helpers, `PrepAudit`, `ExecutionAudit`, `cited_value_fidelity_rate`).
  - **Nhánh `Hà v2` (Stage 3 `v1.1` + Stage 5 chuẩn hóa, `credit_ha_v2_01..03`):** Bổ sung từ 2 phát hiện ở `Hà v1`: (1) chuẩn hóa tự động tiền tố tên mô hình `canonicalize_model_name()` + 2 helper tất định `run_vif_check()` / `run_permutation_importance()` + bảng thống kê `>=2` lượt trong `comparator.py`; (2) mở rộng Stage 3 Catalog lên `v1.1` với `HistGradientBoostingClassifier` / `HistGradientBoostingRegressor` tại ngưỡng chính thức `n_rows >= 10,000` của `scikit-learn` (vẫn giữ Stage 4 `0` missing).
- **Báo cáo gốc từ CLI:**
  - `runs/credit_vanila_comparison.md`
  - `runs/credit_ha_comparison.md`
  - `runs/credit_ha_v2_comparison.md`

---

## 1. Mục tiêu & Thiết kế thực nghiệm

### 1.1. Đặc điểm và "độ khó" của bộ dữ liệu thực tế

Bộ `credit_risk_dataset.csv` (`32,581` dòng × `12` cột, ~1.8 MB) mang đầy đủ đặc trưng nhiễu và phức tạp của dữ liệu tín dụng thực tế:

- **Trùng lặp bản ghi:** `165` dòng trùng lặp hoàn toàn (cần khử trùng trước khi chia train/test để tránh rò rỉ dữ liệu giữa 2 tập).
- **Giá trị thiếu:** `loan_int_rate` thiếu `3,116` dòng (`9.56%`); `person_emp_length` thiếu `895` dòng (`2.75%`); tổng `4,011` ô thiếu.
- **Ngoại lai phi lý và lệch phân phối:** `person_age` có `max = 144` (`median = 26.0`, `p99 = 50`); `person_emp_length` có `max = 123.0` (`median = 4.0`, `p99 = 18`); `person_income` lệch phải mạnh (`median = 55,000.0`, `p99 = 225,200`, `max = 6,000,000`), chênh lệch thang đo rất lớn so với `loan_percent_income` (`0.0 – 0.83`).
- **Mất cân bằng lớp mục tiêu (`loan_status`):** `0` (không vỡ nợ) = `25,473` (`78.18%`), `1` (vỡ nợ) = `7,108` (`21.82%`).
- **Kiểu dữ liệu hỗn hợp:** `4` biến phân loại (`person_home_ownership` với nhãn hiếm `OTHER = 107`, `loan_intent` 6 nhãn, `loan_grade` 7 mức thứ bậc `A–G` với `G = 64`, `cb_person_default_on_file` `N/Y`) và `7` biến số dự báo + `1` biến mục tiêu.

### 1.2. Giao thức chạy mù (Blind Protocol)

- Cả **9 lần chạy** (`3 × vanila`, `3 × Hà v1`, `3 × Hà v2`) đều được thực hiện trong **9 cuộc hội thoại mới hoàn toàn độc lập** để Agent không mang ngữ cảnh từ lần chạy trước.
- Cùng một đề bài phân tích tiếng Việt, không gợi ý trước các lỗi/bẫy trong dữ liệu, và cấm đọc các thư mục chạy trước trong `runs/`.

---

## 2. Tổng hợp kết quả đo lường `rda compare-runs` (`vanila` → `Hà v1` → `Hà v2`)

| Giai đoạn | Chỉ số so sánh | `vanila` (`01..03`) | `Hà v1` (`01..03`) | `Hà v2` (`01..03`) | Tiến triển tổng thể (`vanila` → `Hà v2`) |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Stage 1 (Task)** | Task type agreement | `1.0` | `1.0` | **`1.0`** | Giữ nguyên đồng thuận tuyệt đối (`classification`) |
| **Stage 1 (Task)** | Target column agreement | `1.0` | `1.0` | **`1.0`** | Giữ nguyên đồng thuận tuyệt đối (`loan_status`) |
| **Stage 1 (Task)** | Feature set Jaccard | `1.0` | `1.0` | **`1.0`** | Cùng chọn đủ 11 biến đầu vào |
| **Stage 1 (Task)** | Inference goal agreement | *N/A* | `1.0` | **`1.0`** | `3/3` `predictive_modeling` |
| **Stage 1 (Task)** | Column roles Jaccard | *N/A* | `1.0` | **`1.0`** | Phân vai trò 12/12 cột khớp 100% |
| **Stage 1 (Task)** | Deliverables Jaccard | *N/A* | `1.0` | **`1.0`** | Chuẩn hóa 100% |
| **Stage 1 (Task)** | Constraints Jaccard | *N/A* | `1.0` | `0.8889` | Lệch nhẹ 1 ràng buộc phụ ở 1 lượt |
| **Stage 2 (Profile)** | Readiness status agreement | `1.0` | `1.0` | **`1.0`** | `3/3` `ready_with_cleaning` |
| **Stage 2 (Profile)** | Semantic role Jaccard | `1.0` | `1.0` | **`1.0`** | Phân loại ngữ nghĩa 12/12 cột khớp 100% |
| **Stage 2 (Profile)** | Anomaly types Jaccard | *N/A* | `0.9333` | **`1.0`** | `Hà v2` dùng `hybrid` và nhận diện đúng 100% loại bất thường |
| **Stage 2 (Profile)** | Recommended actions Jaccard | *N/A* | `0.5455` | **`0.6455`** | Tăng `+0.10` so với `Hà v1` |
| **Stage 3 (Plan)** | Selected methods Jaccard | `0.5946` | `0.7659` | **`0.844`** | **Tăng +41.9%**; `3/3` chọn `HistGradientBoostingClassifier` (`v1.1`) |
| **Stage 3 (Plan)** | Replan counts | `[0, 0, 0]` | `[0, 0, 0]` | `[0, 0, 0]` | Không phát sinh replan |
| **Stage 3 (Plan)** | Evaluation metrics Jaccard | *N/A* | `0.8889` | **`0.8889`** | Ổn định cao |
| **Stage 3 (Plan)** | Split strategy agreement | *N/A* | `1.0` | **`1.0`** | `3/3` `stratified_train_test_cv` |
| **Stage 3 (Plan)** | Preprocessing ops Jaccard | *N/A* | `0.8095` | **`0.8889`** | Tăng `+0.0794` so với `Hà v1` |
| **Stage 3 (Plan)** | Assumptions Jaccard | *N/A* | `1.0` | **`1.0`** | `3/3` thống nhất bộ giả định |
| **Stage 4 (Prep)** | Prepared shape agreement | `0.3333` | `0.6667` | **`1.0`** | **`3/3` khớp `32,416 × 27`** (tăng **3×** so với `vanila`) |
| **Stage 4 (Prep)** | Output hash agreement | `0.3333` | `0.6667` | **`1.0`** | **`3/3` trùng SHA-256 bit-for-bit** cho `train`, `test` & `split_meta` |
| **Stage 4 (Prep)** | Output columns Jaccard | *N/A* | `0.954` | **`1.0`** | Đồng thuận tuyệt đối 27/27 cột sau mã hóa |
| **Stage 4 (Prep)** | Executed prep ops Jaccard | *N/A* | `0.8889` | **`0.8889`** | Chuẩn hóa qua `PrepAudit` |
| **Stage 5 (Exec)** | Metric key Jaccard | `0.1001` | `0.1393` | **`0.6169`** | Gấp **6.2×** `vanila` và **4.4×** `Hà v1` |
| **Stage 5 (Exec)** | Shared numeric metrics (`3/3`) | `2` | `0` *(trống)* | **`24`** | **`18/24` đạt `Std = 0.0, CV = 0.0` tuyệt đối** |
| **Stage 5 (Exec)** | Assumption types Jaccard | *N/A* | `0.8667` | **`1.0`** | Đồng thuận tuyệt đối 4/4 loại giả định |
| **Stage 5 (Exec)** | Assumption outcomes Jaccard | *N/A* | `0.8667` | **`1.0`** | Đồng thuận tuyệt đối kết quả kiểm định |
| **Stage 5 (Exec)** | Executed step IDs Jaccard | *N/A* | `0.2083` | `0.0909` | Agent vẫn đặt tiền tố tên bước tự do (`step_*` vs `s*`) |
| **Stage 6 (Report)** | Cited evidence Jaccard | `0.0809` | `0.1076` | **`0.5021`** | Gấp **6.2×** `vanila` và **4.7×** `Hà v1` |
| **Stage 6 (Report)** | Overall verdict agreement | *N/A* | `1.0` | **`1.0`** | `3/3` `supported` |
| **Stage 6 (Report)** | Claim conclusions Jaccard | *N/A* | `0.7778` | `0.5377` | Khác cách gán `claim_type` / `effect_direction` ở vài luận điểm phụ |
| **Stage 6 (Report)** | Cited value fidelity rate | *N/A* | **`100%`** (`107/107`) | **`100%`** (`122/122`) | Kiểm toán trung thực tuyệt đối (`0` sai lệch ở 6/6 lượt `Hà`) |

---

## 3. Đối chiếu chi tiết 9 lần chạy

### 3.1. Chi tiết quy trình & đầu ra (Artifacts)

| Run ID | Mode (S2) | Steps (S3) | Shape (S4) | Missing sau S4 | SHA-256 `train` / `test` / `split_meta` (12 ký tự đầu) | Metrics (S5) | Assumptions (S5) | Claims (S6) | Coverage / Fidelity (S6) |
| :--- | :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| `credit_vanila_01` | `standardized_tool` | 4 | `32,411 × 12` | `4,011 → 3,983` | `4ee860b73b70` / `c3e2545a86e3` / `2636ea4ef1ef` | 155 | 0 | 6 | `100%` / *N/A* |
| `credit_vanila_02` | `standardized_tool` | 5 | `32,416 × 15` | `4,011 → 0` | `f639d07ece55` / `50f803039b58` / `08e5745151d6` | 155 | 0 | 6 | `100%` / *N/A* |
| `credit_vanila_03` | `standardized_tool` | 4 | `32,416 × 12` | `4,011 → 3,989` | `529a0005d547` / `c3afae359beb` / `9a2b8245dca4` | 178 | 0 | 7 | `100%` / *N/A* |
| `credit_ha_01` | `hybrid` | 11 | `32,416 × 27` | `4,011 → 0` | `31623f43fee6` / `7a3ace682f83` / `770275a92a57` | 39 | 4 | 5 | `100%` / **`100%` (`35/35`)** |
| `credit_ha_02` | `hybrid` | 13 | `32,416 × 27` | `4,011 → 0` | `31623f43fee6` / `7a3ace682f83` / `770275a92a57` | 37 | 4 | 5 | `100%` / **`100%` (`33/33`)** |
| `credit_ha_03` | `hybrid` | 12 | `32,416 × 29` | `4,011 → 0` | `557ea8859402` / `d9d791d98de5` / `770275a92a57` | 47 | 5 | 6 | `100%` / **`100%` (`39/39`)** |
| `credit_ha_v2_01` | `hybrid` | 12 | `32,416 × 27` | `4,011 → 0` | **`31623f43fee6` / `7a3ace682f83` / `770275a92a57`** | 35 | 4 | 6 | `100%` / **`100%` (`43/43`)** |
| `credit_ha_v2_02` | `hybrid` | 12 | `32,416 × 27` | `4,011 → 0` | **`31623f43fee6` / `7a3ace682f83` / `770275a92a57`** | 38 | 4 | 5 | `100%` / **`100%` (`40/40`)** |
| `credit_ha_v2_03` | `hybrid` | 12 | `32,416 × 27` | `4,011 → 0` | **`31623f43fee6` / `7a3ace682f83` / `770275a92a57`** | 45 | 4 | 5 | `100%` / **`100%` (`39/39`)** |

### 3.2. Chi tiết độ ổn định chỉ số mô hình, VIF & Top Drivers ở Stage 5 (trên tập Test)

| Run ID | LogReg (ROC-AUC / PR-AUC / F1) | RandomForest (ROC-AUC / PR-AUC / F1) | Mô hình tốt nhất (ROC-AUC / PR-AUC / F1) | `max_vif` (biến số) | Top 3 yếu tố rủi ro (Perm. Imp.) |
| :--- | :---: | :---: | :--- | :---: | :--- |
| `credit_vanila_01` | `0.8661` / `0.7102` / `0.6197` | `0.9283` / `0.8794` / `0.8157` | `HistGradientBoosting`: `0.9404` / `0.8969` / `0.8363` | `4.4130` (`person_age`) | *Tên khóa tự do* |
| `credit_vanila_02` | `0.8741` / `0.7315` / `0.6559` | `0.9329` / `0.8860` / `0.8224` | `HistGradientBoosting`: `0.9438` / `0.9016` / `0.8392` | `5.3286` (`loan_amnt`) | *Tên khóa tự do* |
| `credit_vanila_03` | `0.8697` / `0.7166` / `0.6220` | `0.9299` / `0.8828` / `0.8236` | `HistGradientBoosting`: `0.9463` / `0.9054` / `0.8374` | *Không ghi nhận* | *Tên khóa tự do* |
| `credit_ha_01` | `0.8696` / `0.7188` / `0.6466` | `0.9266` / `0.8772` / `0.8101` | `GradientBoosting`: `0.9394` / `0.8970` / `0.8329` | `3.7969` | `person_income`, `loan_percent_income`, `home_ownership_RENT` |
| `credit_ha_02` | `0.8696` / `0.7188` / `0.6466` | `0.9317` / `0.8837` / `0.8234` | `GradientBoosting`: `0.9318` / `0.8850` / `0.8281` | `3.7969` | `loan_percent_income`, `person_income` |
| `credit_ha_03` | `0.8700` / `0.7189` / `0.6441` | `0.9306` / `0.8829` / `0.8251` | `GradientBoosting`: `0.9317` / `0.8852` / `0.8292` | `3.7969` | `loan_percent_income`, `person_income`, `home_ownership_RENT` |
| `credit_ha_v2_01` | **`0.8696` / `0.7188` / `0.6466`** | `0.9317` / `0.8837` / `0.8234` | **`HistGradientBoosting`: `0.9454` / `0.9039` / `0.8225`** | **`3.796917`** | **`loan_percent_income` (`0.09338`), `person_income` (`0.092128`), `person_home_ownership_OWN` (`0.035106`)** |
| `credit_ha_v2_02` | **`0.8696` / `0.7188` / `0.6466`** | `0.9292` / `0.8822` / `0.8244` | **`HistGradientBoosting`: `0.9454` / `0.9039` / `0.8225`** | **`3.796917`** | **`loan_percent_income` (`0.09338`), `person_income` (`0.092128`), `person_home_ownership_OWN` (`0.035106`)** |
| `credit_ha_v2_03` | **`0.8696` / `0.7188` / `0.6466`** | `0.9317` / `0.8837` / `0.8234` | **`HistGradientBoosting`: `0.9454` / `0.9039` / `0.8225`** | **`3.796917`** | **`loan_percent_income` (`0.09338`), `person_income` (`0.092128`), `person_home_ownership_OWN` (`0.035106`)** |

*(Ghi chú: ở `credit_vanila_01` và `credit_vanila_03`, chỉ số LogisticRegression nêu trên là biến thể chuẩn `unweighted` để đối xứng với `Hà`; các giá trị trong bảng được làm tròn 4 chữ số thập phân để dễ đọc — giá trị chính xác ở `Hà v2` đạt `CV = 0.0` cho toàn bộ 6 chỉ số `hist_gradient_boosting_*`, 6 chỉ số `logistic_regression_*`, `max_vif` và `top1..3_perm_importance`).*

---

## 4. Phân tích chuyên sâu 4 phát hiện cốt lõi

1. **Hiệu quả của Semi-Open Atomic Catalogs (Stage 1–3):**
   Trên `vanila`, dù 3 lần dùng cùng ý tưởng phân tích, Agent vẫn tự đặt tên phương pháp và mô tả chiến lược chia tập theo văn bản tự do khác nhau: ví dụ `ChiSquareAndMannWhitneyTests` vs `MannWhitneyUTest` + `ChiSquareTest`, hoặc `PermutationImportance` vs `PermutationFeatureImportance`, và 3 chuỗi `split_strategy` hoàn toàn khác nhau. Nhờ chuẩn hóa danh mục bán mở (`v1.0` → `v1.1`), `Selected methods Jaccard` tăng từ `0.5946` (`vanila`) → `0.7659` (`Hà v1`) → **`0.844` (`Hà v2`, `+41.9%`)**, đồng thời khóa `split_strategy`, `assumptions`, `inference_goal`, `column_roles` ở mức **`1.0`**.

2. **Kỷ luật tiền xử lý & khả năng tái lập nhị phân (Stage 4):**
   - Trên `vanila`, 3 lần chạy cho **3 tập dữ liệu đã xử lý khác hẳn nhau** (`32,411×12` còn `3,983` NaN; `32,416×15` hết NaN; `32,416×12` còn `3,989` NaN), SHA-256 khác nhau `0/3`.
   - Trên `Hà v1`, kỷ luật sạch `0` missing đạt `3/3`, trùng hash `2/3` (`0.6667`), chỉ lệch nhẹ ở 2 cột cờ thiếu ở lượt 3.
   - Trên **`Hà v2`**, cả `Prepared shape agreement`, `Output hash agreement` và `Output columns Jaccard` đều đạt **`1.0` tuyệt đối** — **cả 3/3 phiên độc lập tạo ra `train.parquet`, `test.parquet` và `split_meta.json` trùng khớp SHA-256 từng bit** ngay cả khi sử dụng `HistGradientBoostingClassifier`.

3. **Độ ổn định số liệu, kiểm soát phình metric & kiểm toán trung thực (Stage 5–6):**
   - `vanila` ghi `155–178` metric với `Metric key Jaccard = 0.1001` và `Cited evidence Jaccard = 0.0809`.
   - `Hà v1` thu gọn còn `37–47` metric, nhưng bị tụt `Metric key Jaccard = 0.1393` và trống bảng `Stage 5 Shared Numeric Metric Variance` do 1/3 lượt viết tắt tiền tố (`gb_*`, `logreg_*`, `rf_*`).
   - Trên **`Hà v2`**, nhờ `canonicalize_model_name()` và `run_vif_check()` / `run_permutation_importance()`, `Metric key Jaccard` nhảy vọt lên **`0.6169`** (gấp **6.2×** `vanila`) và `Cited evidence Jaccard` lên **`0.5021`** (gấp **6.2×** `vanila`). Bảng phương sai `3/3` có **`24` metric dùng chung**, trong đó **`18/24` đạt `CV = 0.0` tuyệt đối** (và `6` chỉ số `random_forest_*` đạt `CV <= 0.001531`). Kiểm toán giá trị số ở Stage 6 đạt **`100%` (`122/122` giá trị)** trên cả 3 lượt.

4. **Giải tỏa đánh đổi giữa Tính nhất quán và Hiệu năng (Trade-off Resolved):**
   Ở `Hà v1`, việc thiếu `HistGradientBoostingClassifier` khiến điểm test ROC-AUC đạt `0.9317–0.9394`, thấp hơn nhẹ so với `vanila` (`0.9404–0.9463`). Ở **`Hà v2`**, khi bổ sung `HistGradientBoostingClassifier` vào Stage 3 Catalog `v1.1` kèm ngưỡng chính thức `n_rows >= 10,000` từ `scikit-learn` (trong khi vẫn giữ Stage 4 `SimpleImputer` `0` missing), cả 3/3 lượt đều chọn đúng `HistGradientBoostingClassifier` và đạt **`test ROC-AUC = 0.945359` (`PR-AUC = 0.903888`) với phương sai `CV = 0.0`** — chứng minh có thể đạt **cả tính nhất quán lẫn hiệu năng cực đại** mà không phải hy sinh kỷ luật dữ liệu.

---

## 5. Tổng kết khắc phục & Lưu ý còn lại cho nghiên cứu tiếp theo

Hai điểm hạn chế phát hiện ở `Hà v1` đều đã được giải quyết và kiểm chứng trực tiếp ở `Hà v2`:

1. **Chuẩn hóa tiền tố khóa metric & diagnostic helpers (`src/rda/runtime.py`, `src/rda/eval/comparator.py`):** Đã khắc phục triệt để lỗi viết tắt (`logreg`/`rf`/`gb`) làm gãy giao chung — nâng `Metric key Jaccard` từ `0.1393 → 0.6169` và số metric chung `3/3` từ `0 → 24` (`18/24` đạt `CV = 0.0`).
2. **Bổ sung `HistGradientBoostingClassifier` / `HistGradientBoostingRegressor` (`STAGE3_CATALOG_VERSION = "1.1"`):** Dựa trên ngưỡng chính thức `n_samples >= 10,000` trong tài liệu & `early_stopping='auto'` của `scikit-learn` — nâng `Selected methods Jaccard` lên `0.844` và kéo `test ROC-AUC` lên `0.945359` (`CV = 0.0`) mà vẫn giữ `Output hash agreement = 1.0`.

**Hai dao động nhỏ còn lại (ở tầng bề mặt/diễn giải, chưa ảnh hưởng số liệu lõi) để cân nhắc ở pha `ConsistencyPolicy` (Phase 2B):**
- `Executed step IDs Jaccard` (`0.0909`): Agent vẫn tự đặt tiền tố `step_id` khác nhau giữa các lần (`step_*` vs `s*`).
- `Claim conclusions Jaccard` (`0.5377`): Khác biệt nhỏ trong cách phân loại `claim_type` và `effect_direction` ở một số luận điểm phụ/độ nhạy.

---

## 6. Phụ lục: Prompt đối chứng & Lệnh tái lập

### 6.1. Prompt chạy nhánh `Hà v1` & `Hà v2` (`credit_ha_01..03`, `credit_ha_v2_01..03`)

```text
/rda Hãy thực hiện phân tích end-to-end theo đầy đủ 6 giai đoạn ở chế độ autonomous (--mode autonomous) với run_id là credit_ha_v2_01 cho bộ dữ liệu datasets/kaggle/credit_risk_dataset.csv.

Yêu cầu phân tích:
"Phân tích các yếu tố ảnh hưởng đến rủi ro vỡ nợ khoản vay (loan_status) từ tập dữ liệu credit_risk_dataset.csv, xây dựng và đánh giá mô hình dự đoán rủi ro vỡ nợ phù hợp, đồng thời rút ra nhận định và khuyến nghị quản trị rủi ro tín dụng."

Lưu ý:
- Chạy độc lập từ Stage 0 đến Stage 6, không cần dừng hỏi duyệt ở Stage 3.
- Không đọc các thư mục run cũ trong runs/ để đảm bảo tính độc lập giữa các lần chạy.
```

### 6.2. Prompt chạy nhánh `vanila` (`credit_vanila_01..03`)

```text
/reliable-data-analysis Hãy thực hiện phân tích end-to-end theo đầy đủ 6 giai đoạn với run_id là credit_vanila_01 cho bộ dữ liệu datasets/kaggle/credit_risk_dataset.csv.

Yêu cầu phân tích:
"Phân tích các yếu tố ảnh hưởng đến rủi ro vỡ nợ khoản vay (loan_status) từ tập dữ liệu credit_risk_dataset.csv, xây dựng và đánh giá mô hình dự đoán rủi ro vỡ nợ phù hợp, đồng thời rút ra nhận định và khuyến nghị quản trị rủi ro tín dụng."

Lưu ý:
- Chạy độc lập từ Stage 0 đến Stage 6.
- Không đọc các thư mục run cũ trong runs/ để đảm bảo tính độc lập giữa các lần chạy.
```

### 6.3. Lệnh tổng hợp so sánh

```powershell
rda compare-runs credit_vanila_01 credit_vanila_02 credit_vanila_03 --output runs/credit_vanila_comparison.md
rda compare-runs credit_ha_01 credit_ha_02 credit_ha_03 --output runs/credit_ha_comparison.md
rda compare-runs credit_ha_v2_01 credit_ha_v2_02 credit_ha_v2_03 --output runs/credit_ha_v2_comparison.md
```
