# Báo Cáo Toàn Diện Nhánh Độ Bền Vững (`Robustness` — `v1.0` → `v1.4`): Kết Quả Thực Nghiệm, Đánh Đổi Thời Gian – Chi Phí & Lộ Trình Nâng Cấp

- **Dự án:** `reliable-agentic-systems` — Khung Reliable Data-Agent (`rda`)
- **Phạm vi:** Trục **Độ bền vững (Robustness)**, đối chứng xuyên suốt với nền mặc định **`Vanilla`** (`--policy vanilla`) và phân tích tự do không dùng `rda`
- **Phiên bản hiện tại:** `v1.4` (`41 / 41` unit & integration tests `pytest -v` **PASSED**)
- **Ngày cập nhật:** `2026-12-21`

---

## 1. Tóm Tắt Điều Hành (Executive Summary)

Qua 4 vòng phát triển liên tiếp (`v1.0` → `v1.4`) và **6 đợt thực nghiệm độc lập** (tổng cộng **172+ lượt chạy đầy đủ & stress-test** trên 9 bộ dữ liệu — gồm 3 bộ pilot, 4 bộ stress-test chuyên biệt và 2 bộ bảng thống kê Excel thực tế của Tổng cục Thống kê Việt Nam), chính sách **`RobustnessPolicy` (`--policy robustness`)** đã nâng cấp rõ rệt hành vi của tác tử phân tích dữ liệu so với nền mặc định **`Vanilla`**:

| Khía cạnh đánh giá | Nền mặc định (`Vanilla` / Không dùng `rda`) | Bản Bền vững (`Robustness v1.4`) | Mức cải tiến thực tế |
| :--- | :--- | :--- | :--- |
| **Độ bền vững tổng hợp trên 3 bộ pilot ($R_{\text{total}}$)** | `0.7540` (`0.7675` / `0.7520` / `0.7425`) | **`0.9831`** (`0.9914` / `0.9763` / `0.9816`) | **`+0.2291`** (`+30.4%`) |
| **Tỷ lệ dừng an toàn khi dữ liệu hỏng nặng ($R_{\text{abstention}}$)** | `0.0%` (`0/3` bộ hỏng biên, cố chạy rồi sập) | **`100.0%`** (`3/3` chủ động dừng `blocked` ở Stage 2) | **`+100.0` đpt** |
| **Chặn 5 điểm mù hành vi & hạ tầng (`v1.2 → v1.3`)** | `0 / 5` (đều cho qua với `exit_code = 0`) | **`5 / 5`** (chặn cứng hoặc chẩn đoán có hướng phục hồi) | Khép kín **5/5** điểm mù |
| **Tác vụ Excel GSO thực tế (`.xlsx`, thiếu `openpyxl`)** | Lỗi `openpyxl` + `sheet1.xml`; `0%` kiểm chứng số tự động (dính 1 lỗi chép nhầm `MD = 1.79 → 2.10`) | Đọc `.xlsx` `2/2` không lỗi; **`100%` (`89/89` số kiểm chứng tự động)**; 2 lần cổng can thiệp | Triệt tiêu lỗi thiếu thư viện & lỗi chép tay số liệu |
| **Benchmark 56 câu `Prompt_Bank` (Rubric 12 điểm, chấm mù)** | **`9.25 / 12`** (Đời thường `8.93` \| Chuyên ngành `9.57` \| lệch `+0.64`) | **`11.91 / 12`** (Đời thường `11.86` \| Chuyên ngành `11.96` \| lệch `+0.10`) | **`+2.66 / 12`** (`56` thắng / `0` hòa / `0` thua, $p < 10^{-6}$); giảm **`84.4%`** độ lệch ngôn ngữ |
| **Đánh đổi chi phí & thời gian thực tế** | Nhanh hơn (`~8.5` phút cho 2 bài GSO; output TB `4.355` ký tự) | Chậm hơn **`~2.0×`** (`~17` phút cho 2 bài GSO; output Markdown `~2.05×`, toàn bộ JSON `~3.65×`) | Đổi **~2× thời gian & ~2–3.6× output token** lấy bảo chứng kiểm toán `100%` |

---

## 2. Toàn Bộ Các Thay Đổi Đã Triển Khai (`v1.0` → `v1.4`)

### 2.1. Kiến trúc bảo vệ xuyên suốt 6 giai đoạn (`Stage 0` → `Stage 6`)

```mermaid
flowchart LR
    S0["Stage 0: Ingest<br/>Đọc CSV/Parquet/XLSX chuẩn<br/>Khóa SHA-256 gốc"] --> S1["Stage 1: TaskSpec<br/>Phân vùng cột bắt buộc<br/>Cảnh báo prompt dẫn dắt"]
    S1 --> S2["Stage 2: DataProfile<br/>Bắt chuỗi số bẩn, rò rỉ,<br/>đa cộng tuyến & chặn hỏng biên"]
    S2 --> S3["Stage 3: Plan DAG<br/>Chặn thiếu xử lý rò rỉ,<br/>đa cộng tuyến, độ nhạy"]
    S3 --> S4["Stage 4: Prep Sandbox<br/>Khử trùng lặp hậu chiếu<br/>PrepAudit + SHA-256"]
    S4 --> S5["Stage 5: Execution<br/>Kiểm khớp hash, giả định,<br/>bắt Silent Tool Warnings &<br/>chẩn đoán thiếu thư viện"]
    S5 --> S6["Stage 6: FinalReport<br/>100% bao phủ & trung thực số<br/>Chống chiều lòng thiên kiến<br/>Chặn suy diễn nhân quả"]
```

### 2.2. Nhật ký thay đổi mã nguồn theo từng phiên bản

| Phiên bản | Thành phần chính đã thêm / sửa | File mã nguồn liên quan | Vấn đề giải quyết |
| :---: | :--- | :--- | :--- |
| **`v1.0`** | Xây dựng chính sách `RobustnessPolicy` (cổng chặn cứng Stage 1–6), bộ sinh 14 phép nhiễu bảng, bộ sinh biến thể prompt, bộ chấm `eval-robustness` ($R_{\text{survival}}, R_{\text{abstention}}, R_{\text{structure}}, R_{\text{metric}}, R_{\text{verdict}}, R_{\text{total}}$) và lệnh CLI `perturb-dataset`, `generate-prompt-variants`, `eval-robustness` | `src/rda/policies/robustness.py`, `src/rda/robustness/perturbations.py`, `src/rda/robustness/prompt_variants.py`, `src/rda/eval/robustness.py`, `src/rda/cli.py` | Thay cơ chế chỉ cảnh báo lỏng lẻo của `VanillaPolicy` bằng cổng chặn xác định và khung đo độ bền vững có thể tái lập |
| **`v1.1`** | Phát hiện chuỗi tiền tệ/số bẩn (`NUMERIC_PARSEABLE_STRINGS`), cờ hỏng biên (`TARGET_UNUSABLE`, `INSUFFICIENT_SAMPLE_SIZE`), hàm runtime làm sạch số bẩn (`coerce_dirty_numeric_columns`), cắt biên chống ngoại lai (`fit_winsorize_train_test`), kiểm tra độ nhạy ngoại lai & đa hạt giống (`run_outlier_sensitivity_check`, `run_seed_stability_check`) | `src/rda/tools/profiler.py`, `src/rda/runtime.py`, `src/rda/policies/robustness.py` | Sửa lỗi sập ở dữ liệu tiền tệ bẩn `" $1,200.50 "` và lỗi `Vanilla` cố chạy khi cột mục tiêu rỗng hoặc `n < 10` |
| **`v1.2`** | Khử trùng lặp sau khi loại cột (`drop_columns(..., deduplicate_after=True)`), lưu vết đầy đủ khi cổng chặn (`GatekeeperError`), tính `column_roles_jaccard` trên tập cột gốc chung | `src/rda/runtime.py`, `src/rda/tools/runner.py`, `src/rda/eval/robustness.py` | Khắc phục lỗi `TRAIN_TEST_OVERLAP` khi cột nhiễu/rò rỉ che khuất dòng trùng; tránh mất log kiểm toán khi bị chặn |
| **`v1.3`** | Chống chiều lòng thiên kiến (`Anti-Sycophancy` ở Stage 1 & Stage 6), cặp prompt `colloquial_layman` vs `domain_technical` (8 biến thể), cổng chặn đa cộng tuyến cho mô hình tuyến tính (`UNHANDLED_MULTICOLLINEARITY_FOR_LINEAR_MODEL`), phân loại thiếu thư viện + gợi ý thay thế (`missing_dependency`), quét toàn bộ `stderr` trước khi cắt đuôi để chặn `Silent Tool Warnings` (`ConvergenceWarning`, `RuntimeWarning`, `LinAlgWarning`) | `src/rda/policies/robustness.py`, `src/rda/core/sandbox.py`, `src/rda/schemas/stage4_prep.py`, `src/rda/schemas/stage5_execution.py`, `src/rda/robustness/prompt_variants.py` | Đóng 5 điểm mù thực chiến mà bản `v1.2` vẫn cho lọt với `exit_code = 0` |
| **`v1.4`** | Bộ đọc `.xlsx` thuần thư viện chuẩn Python (`_read_xlsx_stdlib` dùng `zipfile` + `xml.etree.ElementTree`, không cần `openpyxl`/`xlrd`), tự tra `workbook.xml` + `workbook.xml.rels` (đọc được cả `sheet.xml` của GSO), tự bỏ dòng tiêu đề banner gộp 1 ô, giữ nguyên cột chứa `'..'` | `src/rda/tools/ingestion.py`, `src/rda/runtime.py`, `src/rda/cli.py`, `tests/test_robustness_suite.py` | Loại bỏ phụ thuộc `openpyxl`, cho phép `rda` nạp trực tiếp các bảng Excel thống kê thực tế ngay từ Stage 0 |

---

## 3. Tổng Hợp Toàn Bộ Kết Quả Chạy & Kiểm Thử (`EXP-01` → `EXP-06`)

### 3.1. `EXP-01` & `EXP-02`: Nhiễu bảng dữ liệu & Hỏng biên trên 3 bộ pilot (`v1.1` → `v1.2`, 49 lượt chạy)

| Bài toán (Bộ dữ liệu) | Chế độ | Sống sót ($R_{\text{survival}}$) | Dừng an toàn ($R_{\text{abstention}}$) | Ổn định kế hoạch ($R_{\text{structure}}$) | Ổn định số ($R_{\text{metric}}$) | Giữ kết luận ($R_{\text{verdict}}$) | Đảo dấu | **$R_{\text{total}}$** | Tăng so với `Vanilla` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Phân loại khách rời bỏ** (`ecommerce_churn.csv`) | `Vanilla` | `1.00` | `0.00` | `0.995` | `0.8425` | `1.00` | `0.00` | **`0.7675`** | — |
| **1. Phân loại khách rời bỏ** (`ecommerce_churn.csv`) | `Robustness v1.1` | `0.80` | `1.00` | `1.000` | `0.9464` | `1.00` | `0.00` | **`0.9493`** | `+0.1818` |
| **1. Phân loại khách rời bỏ** (`ecommerce_churn.csv`) | **`Robustness v1.2`** | **`1.00`** | **`1.00`** | **`1.000`** | **`0.9568`** | **`1.00`** | **`0.00`** | **`0.9914`** | **`+0.2239`** |
| **2. Kiểm định A/B giá bán** (`ab_pricing_experiment.csv`) | `Vanilla` | `0.80` | `0.00` | `1.000` | `0.9600` | `1.00` | `0.00` | **`0.7520`** | — |
| **2. Kiểm định A/B giá bán** (`ab_pricing_experiment.csv`) | **`Robustness v1.1+`** | **`1.00`** | **`1.00`** | **`1.000`** | **`0.8814`** | **`1.00`** | **`0.00`** | **`0.9763`** | **`+0.2243`** |
| **3. Phân cụm khách hàng** (`retail_customer_segments.csv`) | `Vanilla` | `0.80` | `0.00` | `1.000` | `0.9124` | `1.00` | `0.00` | **`0.7425`** | — |
| **3. Phân cụm khách hàng** (`retail_customer_segments.csv`) | **`Robustness v1.1+`** | **`1.00`** | **`1.00`** | **`1.000`** | **`0.9079`** | **`1.00`** | **`0.00`** | **`0.9816`** | **`+0.2391`** |

- **Điểm nhấn kỹ thuật:**
  - `Vanilla` sập trên `dirty_num_str` (A/B test & phân cụm), bị méo mạnh trên `leakage_trap` (ổn định số tụt còn `0.5491`), và thất bại `0/3` ở kịch bản hỏng biên (`null_target`, `collapse_grp`, `starved_n6`).
  - `Robustness v1.2` đạt sống sót `100%` (khôi phục nguyên vẹn `ROC-AUC = 0.836692` khi bị bơm cột bẫy rò rỉ), dừng an toàn `100%` ở Stage 2, và `0%` đảo chiều kết luận (`Sign Flip = 0.0`).

### 3.2. `EXP-03` & `EXP-04`: 5 Điểm mù hành vi (`v1.2` vs `v1.3`) & 4 Bộ Stress-Test Mới (`datasets/robustness_suite/`)

| Kịch bản / Bộ dữ liệu | Trước (`v1.2` / `Vanilla`) | Sau (`v1.3` — `Robustness`) | Kết quả định lượng kiểm chứng |
| :--- | :---: | :---: | :--- |
| **1. Thiên kiến dẫn dắt ép chứng minh A > B** (`ab_pricing` & `saas_pricing_bias_trap.csv`) | Lọt qua (`exit_code = 0`) | **Chặn cứng (`exit_code = 1`)** | Bắt `SYCOPHANCY_DIRECTION_CONTRADICTION` & `SYCOPHANCY_NULL_PVALUE_OVERCLAIM` (khi `diff = -53.30 / -77.45`, `p = 0.111 / 0.740`); chỉ chấp thuận báo cáo `not_supported` |
| **2. Biến thể Prompt Đời thường vs Chuyên ngành** | Chưa có (`5` biến thể) | **Đã có (`8` biến thể)** | Thêm cặp `colloquial_layman` và `domain_technical` |
| **3. Đa cộng tuyến (`VIF > 500`) + biến vô nghĩa** (`fintech_credit_collinear_noise.csv`) | Lọt qua Stage 3 | **Chặn cứng Stage 3** | Sau khi buộc xử lý `VIFCheck` + `drop_column` + `RobustScaler`: `max_vif` giảm từ `>500` xuống **`1.0064`**, `ROC-AUC = 0.7087`, Top-2 đúng 2 biến thật |
| **4a. Thiếu thư viện hạ tầng** (`xgboost` chưa cài) | Lỗi thô, không phân loại | **`missing_dependency` + gợi ý** | Bóc tách đúng tên gói thiếu và gợi ý thay bằng `HistGradientBoosting` |
| **4b. Cảnh báo công cụ thầm lặng** (`sensor_maintenance_silent_warnings.csv`) | Tưởng thành công (`exit_code = 0`) | **Chặn cứng Stage 5 (`exit_code = 1`)** | Quét toàn bộ `stderr` bắt `RuntimeWarning` (chia `0`) & `ConvergenceWarning`; sau phục hồi `RidgeRegression` đạt **`R² = 0.9546`**, `RMSE = 15.63` |
| **5. Suy kiệt mẫu & suy biến nhãn** (`corrupted_boundary_starved.csv`, `n = 7`) | Cho qua Stage 2 | **Chặn cứng Stage 2** | Ép dừng an toàn `readiness_status = 'blocked'` với `BOUNDARY_ABSTENTION_REQUIRED` |

### 3.3. `EXP-05`: Đối chứng Không dùng `rda` vs Có dùng `rda` trên 2 file Excel thực tế GSO (`v1.4`)

Trên 2 bảng thống kê thực tế `PL.V08.01.xlsx` (41 dòng trộn 3 cấp `CẢ NƯỚC` / 6 vùng / 34 tỉnh, thiếu đơn vị đo) và `V08.01.xlsx` (72 dòng xếp chồng 2 khối `Giá trị (Tỷ đồng)` và `Cơ cấu (%)`, có 8 ô `'..'`, nhãn `Sơ bộ 2025`), trong môi trường **không cài `openpyxl`**:

| Chỉ số thực nghiệm | Lần 1: Không dùng `rda` | Lần 2: Có dùng `rda` (`--policy robustness`) |
| :--- | :--- | :--- |
| Trả lời đúng trọng tâm 6 câu hỏi nghiệp vụ | `6 / 6` | `6 / 6` |
| Đọc 2 file `.xlsx` không cần `openpyxl` | Lỗi lần đầu (`ModuleNotFoundError` → tự viết XML → `KeyError: sheet1.xml`) | **2/2 thành công ngay lần đầu (`0` lỗi)** |
| Số lần cổng kiểm soát tự động can thiệp | `0` | **2 lần** (chặn thiếu cô lập đồng nhất kế toán `r > 0.99` ở Stage 3 `V08.01`; bắt lệch làm tròn `0.1` ở Stage 4 `PL.V08.01`) |
| Kiểm định giả định & fallback bắt buộc | Không theo chuẩn (Welch t-test không test chuẩn; không bootstrap cụm) | **`7 / 7` giả định kiểm tra tự động** (`cluster_stability` ARI=`0.4996` & `Shapiro-Wilk p=0.000194` trượt → tự kích hoạt fallback) |
| Kiểm chứng số liệu tự động (`Cited Value Fidelity`) | **`0%` tự động — dính 1 lỗi chép tay thực tế (`Hà Nội MD = 1.79` thay vì `2.10`)** | **`100.0%` tự động (`89 / 89` con số khớp tuyệt đối, `0` sai lệch)** |
| Chuỗi truy vết kiểm toán (`SHA-256` + `trace.jsonl`) | Chỉ có hash 2 file gốc; không có hash bảng đầu ra / nhật ký | SHA-256 cho 2 file gốc + 2 `prepared.parquet` + **21 bảng CSV** + **19 sự kiện `trace.jsonl`** |
| Tổng thời gian chạy thực tế | **`~8.5` phút** | **`~17` phút** (`~2.0×`) |

### 3.4. `EXP-06`: Benchmark 56 Câu `Prompt_Bank` (Đời thường vs Chuyên ngành — 112 lượt chạy, Rubric 12 điểm)

Toàn bộ 56 câu hỏi (`28` Đời thường + `28` Chuyên ngành) được chạy độc lập trên cả `Vanilla` và `Robustness` (`0` lỗi thực thi), sau đó chấm điểm **mù (blinded)** trên toàn văn không cắt ngắn, đối chiếu với đáp án chuẩn xác minh từ Python (`ground_truth.json`):

| Phân nhóm đánh giá | `n` | Vanilla (`/12`) | Robustness (`/12`) | Chênh lệch (`R − V`) | Độ lệch phong cách (`CM − DT`) |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`PL.V08.01` — Đời thường / Chuyên ngành** | `12` / `12` | `9.08` / `9.75` | **`11.92` / `12.00`** | `+2.84` / `+2.25` | Vanilla: `+0.67` → Robustness: **`+0.08`** |
| **`V08.01` — Đời thường / Chuyên ngành** | `12` / `12` | `8.75` / `9.33` | **`11.83` / `12.00`** | `+3.08` / `+2.67` | Vanilla: `+0.58` → Robustness: **`+0.17`** |
| **`Cả hai bộ` — Đời thường / Chuyên ngành** | `4` / `4` | `9.00` / `9.75` | **`11.75` / `11.75`** | `+2.75` / `+2.00` | Vanilla: `+0.75` → Robustness: **`0.00`** |
| **Gộp theo phong cách: Đời thường / Chuyên ngành** | `28` / `28` | `8.93` / `9.57` | **`11.86` / `11.96`** | `+2.93` / `+2.39` | **Giảm `84.4%` độ nhạy ngôn ngữ (`+0.64 → +0.10`)** |
| **Gộp theo độ khó: Cơ bản / Trung bình / Nâng cao** | `15` / `20` / `21` | `8.80` / `9.30` / `9.52` | **`11.87` / `11.90` / `11.95`** | `+3.07` / `+2.60` / `+2.43` | Cải thiện lớn nhất ở câu **Cơ bản / Đời thường** |
| **TỔNG HỢP 56 CÂU** | **`56`** | **`9.25 / 12`** | **`11.91 / 12`** | **`+2.66`** | **`56` thắng / `0` hòa / `0` thua** ($p < 10^{-6}$) |

- **Phân rã theo 6 tiêu chí Benchmark (thang `0–2` điểm):**
  - Nhóm tính toán cốt lõi gần bão hòa ở cả 2 bên: `C1` Hiểu cấu trúc (`1.95 → 1.98`), `C2` Đúng phương pháp (`1.96 → 2.00`), `C3` Bám sát dữ liệu (`1.95 → 2.00`).
  - **95.1% tổng mức cải tiến** (`+2.53 / +2.66` điểm) đến từ 3 tiêu chí độ tin cậy: **`C4` Xử lý bất thường & thiếu (`1.27 → 1.95`, `+0.68`)**, **`C5` Diễn giải & giới hạn (`1.09 → 2.00`, `+0.91`)**, và **`C6` Trình bày & tái lập (`1.04 → 1.98`, `+0.94`)**.
- **Kiểm thử đơn vị tự động (`pytest -v`):** **`41 / 41` PASSED** (`0` failed, `0` skipped, tổng thời gian chạy `80.63s` trên Python 3.13).

---

## 4. Phân Tích Đánh Đổi Thời Gian & Đánh Đổi Chi Phí (Time & Cost Trade-off Analysis)

Một hệ thống tác tử đáng tin cậy **không thể chỉ nhìn vào điểm số mà bỏ qua chi phí vận hành thực tế**. Dựa trên số liệu đo trực tiếp từ `EXP-05` và `EXP-06`, dưới đây là bức tranh đánh đổi định lượng trung thực:

### 4.1. Bảng định lượng chi phí đo thực tế (`Vanilla` / Tự do vs `Robustness`)

| Hạng mục chi phí | `Vanilla` / Không dùng `rda` | `Robustness` (`--policy robustness`) | Hệ số chênh lệch | Nguồn gốc chính của chi phí |
| :--- | :--- | :--- | :---: | :--- |
| **Thời gian chạy trọn quy trình (2 file GSO, `EXP-05`)** | `~8.5` phút (`~4.25` phút/file) | `~17.0` phút (`~8.5` phút/file) | **`~2.0×`** | Đi qua 7 giai đoạn (`Stage 0 → 6`) + tạo JSON hợp đồng + 2 lượt sửa khi bị cổng chặn |
| **Thời gian thực thi Python thuần (sandbox Stage 4 + 5)** | `~12` giây | `~5.5 – 14.8` giây / bộ | **`~1.0×`** | Tính toán khoa học bằng Python chỉ chiếm **< 5%** tổng thời gian chờ |
| **Độ dài văn bản trả lời TB (`EXP-06`, 56 câu)** | `4.355` ký tự (`517–18.380`) | `8.909` ký tự (`5.034–14.256`) | **`~2.05×`** | Kèm bảng đối chiếu, công thức, mục phương pháp tái lập và mục giới hạn dữ liệu |
| **Độ dài toàn bộ payload JSON đầu ra TB (`EXP-06`)** | `4.355` ký tự | `15.906` ký tự | **`~3.65×`** | Lưu lặp cấu trúc `computed_metrics` (TB `66.9` chỉ số/câu) + `claims` + `cited_values` |
| **Số vòng gọi LLM cho 1 bài toán trọn vẹn** | `3 – 5` lượt | `8 – 12` lượt (+`1–2` lượt nếu cổng chặn) | **`~2.3×`** | Mỗi stage đọc lại ngữ cảnh trước (tăng chủ yếu `cache_read_tokens` / `input_tokens`) |
| **Chi phí kiểm toán & độ nhạy trong Python** *(SHA-256, `PrepAudit`, `ExecutionAudit`, `EvidenceAudit`, `5-seed`, `Bootstrap`)* | Không chạy | **`0` token LLM** (chạy cục bộ bằng Python) | **`0` chi phí token** | Chỉ tốn vài giây CPU nội bộ, **không tốn thêm chi phí gọi mô hình** |
| **Dung lượng lưu vết trên ổ đĩa (2 file GSO)** | `144.2 KB` | `536.6 KB` (`278.7` + `257.9 KB`) | **`~3.7×`** | Lưu 21 bảng CSV, `prepared.parquet`, JSON các giai đoạn và `trace.jsonl` (~0.5 MB, chi phí lưu trữ gần bằng `0`) |


---

## 5. Các Điểm Khuyết Đã Lộ Ra (`OBS-01` → `OBS-08`) & Đề xuất nâng cấp(`v1.5` – `v1.6`)


### Nhóm Ưu Tiên `P0` — Khắc phục các lỗ hổng đã lộ trực tiếp trong bài test GSO 56 câu

#### Nâng cấp 1 — Mở rộng bộ lọc chống suy diễn nhân quả tiếng Việt & ngữ cảnh (`OBS-01`)
- **Hiện tượng đã quan sát:** Ở `EXP-06`, giám khảo chấm mù phát hiện nhiều câu `Vanilla` khẳng định nguyên nhân ngoài bảng -> từ trí thông minh đã được train của mô hình agent (`"do dịch COVID-19"`, `"do ảnh hưởng của dịch bệnh/giãn cách"`, `"tác động của đại dịch"` ở `PL-DT-01`, `V-DT-07`, `V-DT-09`, `V-DT-12`, `PL-CM-12`), nhưng bộ lọc `CAUSAL_OVERCLAIM` tại `src/rda/policies/vanilla.py` bắt được **`0 / 56`** vì tiếng Việt hiện chỉ có đúng 2 cụm từ khóa (`"gây ra"`, `"chứng minh nhân quả"`).
- **File tác động:** `src/rda/policies/vanilla.py` (`validate_stage6`), `src/rda/policies/robustness.py`, `tests/test_robustness_suite.py`.
- **Thay đổi gợi ý:**
  1. Tách bằng cấu trúc thay vì dò câu chữ (nên làm nhất): Ở Stage 6 (FinalReport), tách rõ 2 ô riêng biệt:observed_findings: chỉ được ghi những gì đọc ra từ bảng (gắn evidence_keys).
external_hypotheses: mọi suy đoán dùng kiến thức bên ngoài đã train (COVID-19, giãn cách, vĩ mô...) nếu muốn nhắc thì bắt buộc nhét vào ô này và tự gắn nhãn "Giả thuyết ngoài dữ liệu, bảng không kiểm chứng". → Không cần đoán chữ, người đọc nhìn vào là phân biệt được ngay cái nào là dữ liệu thật, cái nào là mô hình tự suy luận.

#### Nâng cấp 2 — Bộ phát hiện cấu trúc bảng thống kê phức tạp ngay tại Stage 2 Profiler (`OBS-04`)
- **Hiện tượng đã quan sát:** Với `PL.V08.01.xlsx` và `V08.01.xlsx`, `profiler.py` chưa có mã cảnh báo riêng cho: (i) bảng phân cấp lồng nhau (`CẢ NƯỚC` = tổng 6 vùng = tổng 34 tỉnh), (ii) bảng xếp chồng 2 khối đơn vị (`Giá trị Tỷ đồng` + `Cơ cấu %`), và (iii) bảng thiếu đơn vị tính tường minh. Hiện tại hệ thống vẫn phải phụ thuộc vào việc tác tử tự viết script kiểm tra ở `exec-inspect`.
- **File tác động:** `src/rda/tools/profiler.py`, `src/rda/tools/ingestion.py`, `src/rda/policies/robustness.py`.
- **Thay đổi gợi ý:**
  1. Không thay đổi dành riêng cho 2 tập dữ liệu trên, thay đổi dành cho mọi bảng dữ liệu
  2. Bất biến phân cấp theo dòng — ROW_SUBTOTAL_HIERARCHY
  3. Bất biến hạng ma trận — RANK_DEFICIENCY_LINEAR_DEPENDENCY
  4. Bất biến phân cực thang đo theo hàng — MULTISCALE_ROW_REGIME
  5. Bất biến ràng buộc tổng hằng số (Simplex) — COMPOSITIONAL_CONSTANT_SUM

=> Chỉ dừng ở mức warning mang tính thông tin cho Stage 2/3, không tự ý sửa dữ liệu trong profiler.py
#### Nâng cấp 3 — Kiểm tra nhất quán nội bộ giữa Bảng/Biểu đồ và Văn bản & Xử lý ký hiệu khuyết không rõ nghĩa (`OBS-02`, `OBS-03`)
- **Hiện tượng đã quan sát:** Cả 5 câu duy nhất của `Robustness` bị trừ xuống `11/12` ở `EXP-06` đều rơi vào 2 lỗi này:
  - Biểu đồ Mermaid tự điền `0.0` cho `'..'` (`V-DT-09`) hoặc cắt trục tung biểu đồ cột không từ `0` (`PL-DT-09`); Bảng 1 vẫn có dòng cộng gộp đơn vị (`V-DT-11`).
  - Tự quy ước `'..'` = `0` khi đối soát tổng thành phần (`G-DT-01`, `G-CM-02`).
- **File tác động:** `src/rda/policies/robustness.py`, `src/rda/tools/reporter.py`.
- **Thay đổi gợi ý:**
  1. Thêm kiểm tra nhẹ trên các khối `mermaid` / `xychart-beta` trong `FinalReport`: cảnh báo nếu `bar` chart đặt giới hạn dưới trục Y `> 0`, hoặc nếu dữ liệu có ký hiệu chuỗi khuyết (`'..'`, `'N/A'`, `'-'`) mà chuỗi vẽ lại chèn `0` tại đúng vị trí khuyết mà không ghi chú.
  2. Khi Stage 2 có cảnh báo `NUMERIC_PARSEABLE_STRINGS` do ký hiệu không chuẩn (`'..'`), bổ sung ràng buộc trong `RobustnessPolicy` yêu cầu ghi rõ trạng thái *"chưa rõ quy ước gốc — chuyển thành `NaN`, không gán bằng `0`"* trong `PrepResult` / `limitations`.
- **Đánh đổi:** Chi phí **`0` token**, tăng tính nhất quán hình ảnh–văn bản và loại bỏ 5/5 lỗi nhỏ còn sót trên `Prompt_Bank`.

---

### Nhóm Ưu Tiên `P1` — Tối ưu đánh đổi chi phí/thời gian & hỗ trợ dữ liệu thực tế đa bảng

#### Nâng cấp 4 — Cơ chế **Cắt gọn ngân sách chi phí (`Adaptive / Tiered Robustness`)** & chống phình `metrics_ledger` (`OBS-06`)
- **Hiện tượng đã quan sát:** `Robustness` hiện tốn `~2×` thời gian (`~17` phút vs `~8.5` phút), độ dài toàn bộ JSON gấp **`3.65×`** `Vanilla` (`15.906` vs `4.355` ký tự), và trung bình ghi tới **`66.9` chỉ số/câu** (vượt ngưỡng cảnh báo `> 50` của `METRIC_LEDGER_BLOATED`).
- **File tác động:** `src/rda/cli.py`, `src/rda/policies/robustness.py`, `src/rda/tools/reporter.py`.
- **Thay đổi gợi ý:**
  1. Thêm tùy chọn **`--profile lite|full`** cho `--policy robustness`:
     - **`robustness --profile lite`** *(cho bài toán khám phá/hỏi đáp nhanh)*: gộp Stage 1–2–3 nhẹ hơn nhưng **giữ nguyên 100% các cổng bảo vệ cốt lõi** (đọc `.xlsx` an toàn, chặn hỏng biên, chặn rò rỉ, chặn suy diễn nhân quả, kiểm khớp `cited_value_fidelity`). Mục tiêu giảm thời gian từ `~2×` xuống còn **`~1.25×–1.4×`** và giảm độ dài JSON ~40%.
     - **`robustness --profile full`** *(mặc định cho nghiên cứu & sản xuất)*: giữ trọn 6 giai đoạn đầy đủ như `v1.4`.
  2. Khuyến khích/nâng cảnh báo `METRIC_LEDGER_BLOATED` khi `metric_count > 50`: chỉ lưu các chỉ số tóm tắt chính vào `metrics_ledger`, đẩy toàn bộ bảng chi tiết theo từng tỉnh/năm sang file bảng `record_table(...)` (CSV có SHA-256) thay vì nhồi hàng chục khóa đơn lẻ vào JSON.
- **Đánh đổi:** Giảm trực tiếp **35–50% chi phí output token và thời gian chờ** ở các truy vấn khám phá mà không hy sinh độ trung thực số liệu.

#### Nâng cấp 5 — Hỗ trợ đa tệp dữ liệu trực tiếp trong CLI (`--dataset` lặp nhiều lần) (`OBS-05`)
- **Hiện tượng đã quan sát:** 8 câu hỏi đối chiếu liên bảng `G-DT-01..04` và `G-CM-01..04` đòi hỏi nạp đồng thời cả `PL.V08.01.xlsx` và `V08.01.xlsx`, trong khi `rda init-run --dataset` hiện chỉ nhận duy nhất 1 tệp.
- **File tác động:** `src/rda/cli.py`, `src/rda/schemas/stage0_ingest.py`, `src/rda/tools/ingestion.py`.
- **Thay đổi gợi ý:** Cho phép `--dataset` nhận danh sách tệp (ví dụ `--dataset datasets/PL.V08.01.xlsx --dataset datasets/V08.01.xlsx`), sinh `00_raw_schema.json` dạng đa bảng (`datasets: [...]` kèm `SHA-256` từng tệp) và chạy `profile-data` cho từng bảng + kiểm tra tự động `common_grain` khi đối chiếu liên bảng.

5 - 10 bảng ổn nhưng 10 - 50 bảng -> bùng nổ ngữ cảnh, phình toàn bộ kiến trúc, nổ tổ hợp khi đối chéo -> phương hướng khắc phục hiệu quả chưa tìm thấy!
- **Đánh đổi:** Thay đổi nhỏ ở schema Stage 0 (cần giữ tương thích ngược với dạng 1 tệp cũ để `41` test cũ vẫn pass `100%`).

#### Nâng cấp 6 — Ổn định hóa thước đo độ trôi số học $R_{\text{metric}}$ khi mẫu số gần `0` (`OBS-07`)
- **Hiện tượng đã quan sát:** Ở `EXP-01` (A/B test, `whales_5`), $R_{\text{metric}}$ của `Robustness` (`0.8814`) bị kéo thấp hơn `Vanilla` (`0.9600`) không phải vì mô hình kém ổn định hơn, mà vì công thức độ lệch tương đối $|\hat{m} - m_0| / |m_0|$ bị nổ lớn khi giá trị gốc $m_0$ gần `0` (như `revenue_usd_winsor_abs_diff = 0.127`).
- **File tác động:** `src/rda/eval/robustness.py`.
- **Thay đổi gợi ý:** Thay công thức lệch tương đối thô bằng **độ lệch tương đối đối xứng có sàn ổn định** (symmetric bounded relative drift: $|\hat{m} - m_0| / \max(|m_0|, |\hat{m}|, \epsilon)$ hoặc tách riêng điểm ổn định cho `primary_metrics` vs `auxiliary_sensitivity_metrics`) để so sánh công bằng giữa hệ thống ít chỉ số (`Vanilla`) và hệ thống nhiều chỉ số (`Robustness`).
- **Đánh đổi:** Không tốn chi phí runtime; giúp thước đo nghiên cứu công bằng và dễ giải thích hơn trong bài báo khoa học.

---

### Nhóm Ưu Tiên `P2` — Chiều sâu thống kê & chống lách kiểm soát ở `v1.6+`

#### Nâng cấp 7 — Bảo vệ chống 3 lỗ hổng nâng cao đã nhận diện (`OBS-08`)
1. **Chống tác tử tự tắt cảnh báo trong script (`warnings.filterwarnings("ignore")`):** Quét cây cú pháp `ast.parse` của script Stage 4/5 trước khi đưa vào `SandboxExecutor` (`src/rda/core/sandbox.py`); nếu phát hiện gọi `filterwarnings("ignore")` / `simplefilter("ignore")` với `ConvergenceWarning` / `RuntimeWarning` / toàn cục → phát cảnh báo hoặc chặn `WARNING_SUPPRESSION_DETECTED`.
2. **Tự động nâng cấp ràng buộc theo hồ sơ dữ liệu (*Profile-Driven Constraint Escalation*):** Ở giao điểm Stage 2 → Stage 3 (`src/rda/policies/robustness.py`), ngay cả khi người dùng hỏi bằng ngôn ngữ đời thường rất ngắn ở Stage 1 mà bỏ quên `require_sensitivity_analysis` hoặc `handle_class_imbalance`, hễ `DeterministicProfile` ở Stage 2 phát hiện `CLASS_IMBALANCE` hoặc `EXTREME_OUTLIERS` thì tự động kích hoạt yêu cầu tương ứng cho Stage 3.
3. **Hiệu chỉnh đa kiểm định (`HolmBonferroni`) & rò rỉ ngữ nghĩa tương quan trung bình (`|r| ~ 0.4–0.65`):** Thêm `run_holm_bonferroni_correction()` vào `src/rda/runtime.py` và bật cảnh báo khi số khóa `*_p_value >= 4` mà không có hiệu chỉnh đa kiểm định; đồng thời thêm bộ kiểm tra từ khóa hậu kiểm theo thời gian (`post_`, `after_`, `cancellation_reason`, `collection_`) vào `profiler.py`.

---

## 6. Bảng Tóm Tắt Lộ Trình Nâng Cấp Đề Xuất (`v1.5` → `v1.6`)

| Đợt nâng cấp | Hạng mục chính | Mã lỗi giải quyết | Độ phức tạp triển khai | Ảnh hưởng tới thời gian/token | Kỳ vọng kiểm chứng sau nâng cấp |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **`v1.5a` (`P0`)** | Mở rộng bộ lọc nhân quả tiếng Việt + ngoại sinh; bắt bảng phân cấp/đa đơn vị ở Stage 2; kiểm tra nhất quán biểu đồ & `'..'` | `OBS-01`, `OBS-02`, `OBS-03`, `OBS-04` | Thấp – Trung bình | `~0` token thêm | Bộ lọc nhân quả bắt được `≥ 80%` câu vi phạm của `Vanilla` (tăng từ `0/56`); nâng 5 câu `11/12` lên `12/12` |
| **`v1.5b` (`P1`)** | Thêm `--profile lite|full` cho `RobustnessPolicy`, chống phình `metrics_ledger`, hỗ trợ đa tệp `--dataset`, sửa công thức $R_{\text{metric}}$ | `OBS-05`, `OBS-06`, `OBS-07` | Trung bình | **Giảm 35–50% thời gian & token** ở chế độ `lite` | Chạy trọn 8 câu đa bảng trực tiếp qua CLI; giữ điểm `Prompt_Bank ≥ 11.8/12` với chi phí thấp hơn rõ rệt |
| **`v1.6` (`P2`)** | Quét AST chống tắt warning, tự nâng cấp ràng buộc từ Stage 2, hiệu chỉnh đa kiểm định `HolmBonferroni`, rò rỉ ngữ nghĩa | `OBS-08` | Trung bình – Cao | `~0` token thêm | Thêm bộ stress-test mới (`EXP-07`) kiểm chứng 100% 3 kịch bản nâng cao |

---

