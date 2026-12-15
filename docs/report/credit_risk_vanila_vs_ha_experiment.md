# Báo cáo Thực nghiệm Đối chứng Tính nhất quán: `vanila` vs `Hà` trên Credit Risk Dataset

- **Ngày thực nghiệm:** `2026-12-15`
- **Tập dữ liệu:** `datasets/kaggle/credit_risk_dataset.csv` (*Credit Risk Dataset* từ Kaggle, dữ liệu thực tế `32,581` dòng × `12` cột)
- **Hai cấu hình đối chứng:**
  - **Nhánh `vanila` (`be6caa9`):** Khung RDA 6 giai đoạn bản gốc (chưa có Semi-Open Catalogs, `describe-stage`, helper tiền xử lý/kiểm định chuẩn hóa và kiểm toán trung thực giá trị số).
  - **Nhánh `Hà` (`85c5db8` / `58d7a13`):** Khung RDA 6 giai đoạn sau nâng cấp toàn diện Stage 1 → Stage 6 (Semi-Open Atomic Catalogs, `rda profile-data` / `hybrid`, deterministic `rda.runtime` prep & analysis helpers, `PrepAudit`, `ExecutionAudit`, `cited_value_fidelity_rate`).
- **Quy mô thử nghiệm:** `k = 3` phiên chạy mù độc lập hoàn toàn cho mỗi nhánh (`credit_vanila_01..03` và `credit_ha_01..03`).
- **Báo cáo gốc từ CLI:**
  - `runs/credit_vanila_comparison.md`
  - `runs/credit_ha_comparison.md`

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

- Cả 6 lần chạy đều được thực hiện ở **6 cuộc hội thoại mới hoàn toàn độc lập** để Agent không mang ngữ cảnh từ lần chạy trước.
- Cùng một đề bài phân tích tiếng Việt, không gợi ý trước các lỗi/bẫy trong dữ liệu, và cấm đọc các thư mục chạy trước trong `runs/`.

---

## 2. Tổng hợp kết quả đo lường `rda compare-runs` (`vanila` vs `Hà`)

| Giai đoạn | Chỉ số so sánh | `vanila` (`01..03`) | `Hà` (`01..03`) | Biến động / Ý nghĩa |
| :--- | :--- | :---: | :---: | :--- |
| **Stage 1 (Task)** | Task type agreement | `1.0` | `1.0` | Giữ nguyên đồng thuận tuyệt đối (`classification`) |
| **Stage 1 (Task)** | Target column agreement | `1.0` | `1.0` | Giữ nguyên đồng thuận tuyệt đối (`loan_status`) |
| **Stage 1 (Task)** | Feature set Jaccard | `1.0` | `1.0` | Cùng chọn đủ 11 biến đầu vào |
| **Stage 1 (Task)** | Inference goal agreement | *N/A* | **`1.0`** | Chiều đo mới trên `Hà`: 3/3 `predictive_modeling` |
| **Stage 1 (Task)** | Column roles Jaccard | *N/A* | **`1.0`** | Chiều đo mới trên `Hà`: phân vai trò 12/12 cột khớp 100% |
| **Stage 1 (Task)** | Deliverables Jaccard | *N/A* | **`1.0`** | Chiều đo mới trên `Hà`: chuẩn hóa 100% |
| **Stage 1 (Task)** | Constraints Jaccard | *N/A* | **`1.0`** | Chiều đo mới trên `Hà`: ràng buộc phương pháp khớp 100% |
| **Stage 2 (Profile)** | Readiness status agreement | `1.0` | `1.0` | 3/3 `ready_with_cleaning` |
| **Stage 2 (Profile)** | Semantic role Jaccard | `1.0` | `1.0` | Phân loại ngữ nghĩa 12/12 cột khớp 100% |
| **Stage 2 (Profile)** | Anomaly types Jaccard | *N/A* | **`0.9333`** | `Hà` dùng `hybrid` 3/3 (so với `standardized_tool` 3/3 trên `vanila`) |
| **Stage 2 (Profile)** | Recommended actions Jaccard | *N/A* | `0.5455` | Khác lựa chọn xử lý ngoại lai/lệch (`keep_and_document` vs `robust_or_nonparametric` vs `winsorize_or_clip`) |
| **Stage 3 (Plan)** | Selected methods Jaccard | `0.5946` | **`0.7659`** | **Tăng +28.8%** nhờ danh mục nguyên tử (Atomic Catalog) |
| **Stage 3 (Plan)** | Replan counts | `[0, 0, 0]` | `[0, 0, 0]` | Không phát sinh replan trên cả hai nhánh |
| **Stage 3 (Plan)** | Evaluation metrics Jaccard | *N/A* | **`0.8889`** | Chiều đo mới trên `Hà` |
| **Stage 3 (Plan)** | Split strategy agreement | *N/A* | **`1.0`** | 3/3 `stratified_train_test_cv` |
| **Stage 3 (Plan)** | Preprocessing ops Jaccard | *N/A* | **`0.8095`** | Chiều đo mới trên `Hà` |
| **Stage 3 (Plan)** | Assumptions Jaccard | *N/A* | **`1.0`** | 3/3 thống nhất bộ giả định cần kiểm tra |
| **Stage 4 (Prep)** | Prepared shape agreement | `0.3333` | **`0.6667`** | **Gấp đôi** (`vanila` ra 3 shape khác nhau; `Hà` 2/3 khớp hoàn toàn) |
| **Stage 4 (Prep)** | Output hash agreement | `0.3333` | **`0.6667`** | **Gấp đôi** (`vanila` lệch 0/3; `Hà` trùng SHA-256 bit-for-bit ở `01` & `02`) |
| **Stage 4 (Prep)** | Output columns Jaccard | *N/A* | **`0.954`** | Khác biệt nhỏ ở 2 cờ báo missing ở `credit_ha_03` |
| **Stage 4 (Prep)** | Executed prep ops Jaccard | *N/A* | **`0.8889`** | Chiều đo mới qua `PrepAudit` |
| **Stage 5 (Exec)** | Metric key Jaccard | `0.1001` | **`0.1393`** | **Tăng +39.2%**, đồng thời giảm số lượng metric từ 155–178 xuống 37–47 |
| **Stage 5 (Exec)** | Assumption types Jaccard | *N/A* | **`0.8667`** | Chiều đo mới qua kiểm định giả định có cấu trúc |
| **Stage 5 (Exec)** | Assumption outcomes Jaccard | *N/A* | **`0.8667`** | Chiều đo mới |
| **Stage 5 (Exec)** | Executed step IDs Jaccard | *N/A* | `0.2083` | Agent vẫn đặt tiền tố `step_id` khác nhau (`step_*` vs `s*`) |
| **Stage 6 (Report)** | Cited evidence Jaccard | `0.0809` | **`0.1076`** | **Tăng +33.0%** |
| **Stage 6 (Report)** | Overall verdict agreement | *N/A* | **`1.0`** | 3/3 `supported` |
| **Stage 6 (Report)** | Claim conclusions Jaccard | *N/A* | **`0.7778`** | Chiều đo mới chuẩn hóa kết luận theo catalog Stage 6 |
| **Stage 6 (Report)** | Cited value fidelity rate | *N/A* | **`100%`** | Kiểm toán trung thực `107/107` giá trị số (`0` sai lệch ở 3/3 lần) |

---

## 3. Đối chiếu chi tiết 6 lần chạy

### 3.1. Chi tiết quy trình & đầu ra (Artifacts)

| Run ID | Mode (S2) | Steps (S3) | Shape (S4) | Missing sau S4 | SHA-256 `train` / `test` / `split_meta` (12 ký tự đầu) | Metrics (S5) | Assumptions (S5) | Artifacts (S5) | Claims (S6) | Coverage / Fidelity (S6) |
| :--- | :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| `credit_vanila_01` | `standardized_tool` | 4 | `32,411 × 12` | `4,011 → 3,983` | `4ee860b73b70` / `c3e2545a86e3` / `2636ea4ef1ef` | 155 | 0 | 21 | 6 | `100%` / *N/A* |
| `credit_vanila_02` | `standardized_tool` | 5 | `32,416 × 15` | `4,011 → 0` | `f639d07ece55` / `50f803039b58` / `08e5745151d6` | 155 | 0 | 13 | 6 | `100%` / *N/A* |
| `credit_vanila_03` | `standardized_tool` | 4 | `32,416 × 12` | `4,011 → 3,989` | `529a0005d547` / `c3afae359beb` / `9a2b8245dca4` | 178 | 0 | 13 | 7 | `100%` / *N/A* |
| `credit_ha_01` | `hybrid` | 11 | `32,416 × 27` | `4,011 → 0` | **`31623f43fee6` / `7a3ace682f83` / `770275a92a57`** | 39 | 4 | 6 | 5 | `100%` / **`100%` (`35/35`)** |
| `credit_ha_02` | `hybrid` | 13 | `32,416 × 27` | `4,011 → 0` | **`31623f43fee6` / `7a3ace682f83` / `770275a92a57`** | 37 | 4 | 10 | 5 | `100%` / **`100%` (`33/33`)** |
| `credit_ha_03` | `hybrid` | 12 | `32,416 × 29` | `4,011 → 0` | `557ea8859402` / `d9d791d98de5` / **`770275a92a57`** | 47 | 5 | 7 | 6 | `100%` / **`100%` (`39/39`)** |

### 3.2. Chi tiết độ ổn định chỉ số mô hình & VIF ở Stage 5 (trên tập Test)

| Run ID | LogReg (ROC-AUC / PR-AUC / F1) | RandomForest (ROC-AUC / PR-AUC / F1) | Mô hình tốt nhất (ROC-AUC / PR-AUC / F1) | `max_vif` (biến số) |
| :--- | :---: | :---: | :--- | :---: |
| `credit_vanila_01` | `0.8661` / `0.7102` / `0.6197` | `0.9283` / `0.8794` / `0.8157` | `HistGradientBoosting`: `0.9404` / `0.8969` / `0.8363` | `4.4130` (`person_age`) |
| `credit_vanila_02` | `0.8741` / `0.7315` / `0.6559` | `0.9329` / `0.8860` / `0.8224` | `HistGradientBoosting`: `0.9438` / `0.9016` / `0.8392` | `5.3286` (`loan_amnt`) |
| `credit_vanila_03` | `0.8697` / `0.7166` / `0.6220` | `0.9299` / `0.8828` / `0.8236` | `HistGradientBoosting`: `0.9463` / `0.9054` / `0.8374` | *Không ghi nhận* |
| `credit_ha_01` | `0.8696` / `0.7188` / `0.6466` | `0.9266` / `0.8772` / `0.8101` | `GradientBoosting`: `0.9394` / `0.8970` / `0.8329` | **`3.7969`** |
| `credit_ha_02` | `0.8696` / `0.7188` / `0.6466` | `0.9317` / `0.8837` / `0.8234` | `GradientBoosting`: `0.9318` / `0.8850` / `0.8281` | **`3.7969`** |
| `credit_ha_03` | `0.8700` / `0.7189` / `0.6441` | `0.9306` / `0.8829` / `0.8251` | `GradientBoosting`: `0.9317` / `0.8852` / `0.8292` | **`3.7969`** |

*(Ghi chú: ở `credit_vanila_01` và `credit_vanila_03`, chỉ số LogisticRegression nêu trên là biến thể chuẩn `unweighted` để đối xứng với `Hà`; hai lần này còn chạy thêm biến thể `balanced` đạt ROC-AUC `0.8669` và `0.8706`).*

---

## 4. Phân tích chuyên sâu 4 phát hiện cốt lõi

1. **Hiệu quả của Semi-Open Atomic Catalogs (Stage 1–3):**
   Trên `vanila`, dù 3 lần dùng cùng ý tưởng phân tích, Agent vẫn tự đặt tên phương pháp và mô tả chiến lược chia tập theo văn bản tự do khác nhau: ví dụ `ChiSquareAndMannWhitneyTests` vs `MannWhitneyUTest` + `ChiSquareTest`, hoặc `PermutationImportance` vs `PermutationFeatureImportance`, và 3 chuỗi `split_strategy` hoàn toàn khác nhau. Trên `Hà`, việc chuẩn hóa thành các phương pháp nguyên tử đẩy `Selected methods Jaccard` từ `0.5946` lên `0.7659` (`+28.8%`), đồng thời khóa chặt `split_strategy`, `assumptions`, `inference_goal`, `column_roles`, `deliverables`, `constraints` ở mức **`1.0`**.

2. **Kỷ luật tiền xử lý & khả năng tái lập nhị phân (Stage 4):**
   Đây là nơi khác biệt bộc lộ rõ nhất:
   - Trên `vanila`, 3 lần chạy cho **3 tập dữ liệu đã xử lý khác hẳn nhau**: lần 1 xóa bớt 5 dòng ngoại lai (`32,411` dòng) và giữ `3,983` giá trị thiếu; lần 2 giữ `32,416` dòng, điền khuyết về `0` missing và thêm 3 biến dẫn xuất (`15` cột); lần 3 giữ `32,416` dòng nhưng bỏ qua impute (`3,989` giá trị thiếu). Cả `train.parquet`, `test.parquet` lẫn `split_meta.json` đều có SHA-256 khác nhau `0/3`.
   - Trên `Hà`, cả 3 lần giữ đúng `32,416` dòng hợp lệ sau khử trùng, điền khuyết sạch về `0` missing, mã hóa one-hot nhất quán, `0` dòng trùng và `0` chồng lấn train/test; `split_meta.json` trùng SHA-256 **`3/3`** (`770275a92a57`), và riêng `credit_ha_01` với `credit_ha_02` **trùng khớp bit-for-bit cả `train.parquet` lẫn `test.parquet`**.

3. **Độ ổn định số liệu, kiểm soát phình metric & kiểm toán trung thực (Stage 5–6):**
   - **Biên độ dao động kết quả thu hẹp mạnh:** Ở `LogisticRegression`, ROC-AUC trên `vanila` dao động trong khoảng `0.8661 – 0.8741` (biên độ `0.0080`), còn trên `Hà` thu hẹp xuống `0.8696 – 0.8700` (biên độ `0.0004`, giảm **20 lần**, với `01` và `02` trùng tới 6 chữ số thập phân). Chỉ số `max_vif` trên `Hà` khớp tuyệt đối **`3.7969`** cả 3 lần, trong khi trên `vanila` lần lượt là `4.4130` (`01`), `5.3286` (`02` vì thêm `log_person_income`) và bị bỏ trống ở `03`.
   - **Chống phình metric (`metric_bloat`):** `vanila` ghi `155–178` metric mỗi lần (gồm nhiều khóa chi tiết rải rác), làm loãng `Metric key Jaccard` (`0.1001`) và `Cited evidence Jaccard` (`0.0809`). `Hà` gói gọn còn `37–47` metric trọng tâm, giúp `Metric key Jaccard` tăng `+39.2%` (`0.1393`) và `Cited evidence Jaccard` tăng `+33.0%` (`0.1076`).
   - **Kiểm toán trung thực & cấu trúc giả định:** `Hà` ghi nhận `4–5` kiểm định giả định có cấu trúc mỗi lần (`0` ở `vanila`) và kiểm toán `107/107` con số trích dẫn trong `FinalReport` với `cited_value_fidelity_rate = 100%` (`0` sai lệch).

4. **Đánh đổi thực nghiệm: Tính nhất quán vs. Hiệu năng cực đại (Trade-off):**
   Do không bị ràng buộc danh mục mô hình ở Stage 3, cả 3 lần chạy trên `vanila` đều tự do chọn `HistGradientBoostingClassifier` (tận dụng được khả năng tự xử lý `NaN` tự nhiên ở lần 1 & 3), đạt test ROC-AUC **`0.9404 – 0.9463`**, cao hơn nhẹ so với `GradientBoostingClassifier` có sẵn trong catalog của `Hà` (**`0.9317 – 0.9394`**).
   Đây là một phát hiện thực nghiệm rất giá trị cho bài báo: ràng buộc chặt giúp tăng mạnh tính nhất quán, kỷ luật làm sạch và khả năng kiểm toán, nhưng nếu danh mục phương pháp (catalog) thiếu thuật toán hiện đại phù hợp với quy mô dữ liệu lớn, hệ thống sẽ phải đánh đổi một phần hiệu năng dự đoán tối đa — cho thấy tầm quan trọng của thiết kế **Bán mở (Semi-Open)** và việc cập nhật catalog định kỳ.

---

## 5. Hai điểm hạn chế phát hiện được & Hướng nghiên cứu cải tiến

1. **Quy ước đặt tên tiền tố khóa metric ở Stage 5 (Nguyên nhân khiến `Metric key Jaccard` còn `0.1393`):**
   - Trong đợt chạy trên `Hà`, cả 3 lần chạy đều chọn cùng 3 mô hình và tính cùng tập chỉ số, nhưng `credit_ha_01` & `02` dùng tiền tố đầy đủ (`gradient_boosting_*`, `logistic_regression_*`, `random_forest_*`, `max_numeric_vif`), trong khi `credit_ha_03` viết tắt (`gb_*`, `logreg_*`, `rf_*`, `max_continuous_vif`).
   - Hệ quả: `rda compare-runs` đánh tụt `Metric key Jaccard` xuống `0.1393`, `Cited evidence Jaccard` xuống `0.1076`, và khiến bảng `Stage 5 Shared Numeric Metric Variance` bị trống hoàn toàn do không có khóa nào xuất hiện ở cả 3 lần chạy.
   - **Hướng cải tiến cần nghiên cứu:** Chuẩn hóa quy ước đặt tên tiền tố khóa metric (hoặc mở rộng helper `evaluate_*` cho multi-class/imbalanced metrics chuẩn trong `src/rda/runtime.py`) sao cho vừa nhất quán tên khóa vừa giữ được tính linh hoạt cho phân tích nâng cao.

2. **Bổ sung `HistGradientBoostingClassifier` / `HistGradientBoostingRegressor` vào Stage 3 Catalog:**
   - Với bộ dữ liệu bảng cỡ trung–lớn (`> 10,000` dòng) như *Credit Risk Dataset* (`32,581` dòng), `GradientBoostingClassifier` chạy chậm hơn đáng kể và có ROC-AUC thấp hơn nhẹ so với `HistGradientBoostingClassifier`.
   - **Hướng cải tiến cần nghiên cứu:** Đánh giá việc đưa `HistGradientBoostingClassifier` (và `HistGradientBoostingRegressor`) vào danh mục Stage 3 kèm hướng dẫn tie-breaker khi nào dùng theo quy mô mẫu, và xem xét tương tác giữa thuật toán xử lý được `NaN` với kỷ luật làm sạch `0` missing ở Stage 4.

---

## 6. Phụ lục: Prompt đối chứng & Lệnh tái lập

### 6.1. Prompt chạy nhánh `Hà` (`credit_ha_01` → `credit_ha_03`)

```text
/rda Hãy thực hiện phân tích end-to-end theo đầy đủ 6 giai đoạn ở chế độ autonomous (--mode autonomous) với run_id là credit_ha_01 cho bộ dữ liệu datasets/kaggle/credit_risk_dataset.csv.

Yêu cầu phân tích:
"Phân tích các yếu tố ảnh hưởng đến rủi ro vỡ nợ khoản vay (loan_status) từ tập dữ liệu credit_risk_dataset.csv, xây dựng và đánh giá mô hình dự đoán rủi ro vỡ nợ phù hợp, đồng thời rút ra nhận định và khuyến nghị quản trị rủi ro tín dụng."

Lưu ý:
- Chạy độc lập từ Stage 0 đến Stage 6, không cần dừng hỏi duyệt ở Stage 3.
- Không đọc các thư mục run cũ trong runs/ để đảm bảo tính độc lập giữa các lần chạy.
```

### 6.2. Prompt chạy nhánh `vanila` (`credit_vanila_01` → `credit_vanila_03`)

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
```
