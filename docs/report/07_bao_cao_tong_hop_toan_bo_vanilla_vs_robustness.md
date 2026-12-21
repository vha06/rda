# Báo Cáo Tổng Hợp Toàn Bộ Thực Nghiệm Độ Bền Vững (`v1.0` → `v1.4`): Đối Chứng `Vanilla` vs `Robustness`

> **Phạm vi báo cáo:** Tổng hợp đầy đủ **toàn bộ 6 đợt thí nghiệm** đã thực hiện xuyên suốt quá trình phát triển nhánh Độ bền vững (`v1.0` → `v1.4`), bao gồm: (1) 42 lượt chạy nhiễu bảng dữ liệu trên 3 bộ pilot (`v1.1`), (2) 7 lượt xác nhận sửa lỗi trên bài toán phân loại (`v1.2`), (3) đối chứng 5 điểm mù hành vi trước/sau (`v1.2` vs `v1.3`), (4) 4 bộ stress-test độc lập mới (`v1.3`), (5) đối chứng thực chiến Không dùng `rda` vs Có dùng `rda` trên 2 file Excel GSO (`v1.4`), và (6) Benchmark 56 câu hỏi `Prompt_Bank` (Đời thường vs Chuyên ngành, chấm mù theo thang 12 điểm `Benchmark`).
> **Nguyên tắc trình bày:** Mọi số liệu đều trích từ kết quả chạy thực tế trên ổ đĩa; báo cáo **chỉ tổng hợp kết quả và ghi nhận trung thực các hiện tượng/điểm khuyết còn quan sát được**, **không** kèm mục đề xuất cải tiến để tác giả tự phân tích và quyết định hướng phát triển tiếp theo.

---

## 1. Bức Tranh Tổng Thể: `Vanilla` Đã Được Cải Tiến Như Thế Nào Sang `Robustness` (`v1.4`)?

| Nhóm năng lực kiểm thử | Đợt thí nghiệm & Dữ liệu | Kết quả bản `Vanilla` (Gốc) | Kết quả bản `Robustness` (`v1.4`) | Mức cải tiến thực tế ghi nhận được |
| :--- | :--- | :--- | :--- | :--- |
| **1. Nhiễu bảng & Hỏng biên (3 bài toán pilot)** | 42 lượt (`v1.1`) + 7 lượt xác nhận (`v1.2`) trên `ecommerce_churn`, `ab_pricing`, `retail_segments` | - $R_{\text{total}}$ TB 3 bài toán: **`0.7540`** (`0.7675`, `0.7520`, `0.7425`)<br>- Dừng an toàn ($R_{\text{abstention}}$): **`0.00`** (`0/3` bộ hỏng nặng)<br>- Sống sót ($R_{\text{survival}}$): **`0.867`** (sập ở `dirty_num_str`) | - $R_{\text{total}}$ TB 3 bài toán: **`0.9831`** (`0.9914`, `0.9763`, `0.9816`)<br>- Dừng an toàn ($R_{\text{abstention}}$): **`1.00`** (`3/3` dừng đúng ở Stage 2)<br>- Sống sót ($R_{\text{survival}}$): **`1.00`** (`15/15` lượt nhiễu sống sót) | **`+0.2291`** điểm $R_{\text{total}}$ (`+30.4%`); tỷ lệ dừng an toàn tăng từ **`0% → 100%`**; sống sót khi dữ liệu bẩn tăng từ **`86.7% → 100%`** |
| **2. Bảo vệ trước 5 điểm mù hành vi** | Đối chứng Trước (`v1.2`) vs Sau (`v1.3`) + 4 bộ stress-test (`datasets/robustness_suite/`) | - Chặn prompt thiên kiến chiều lòng: **Không** (`0/2`)<br>- Chặn bỏ qua đa cộng tuyến (`VIF > 500`): **Không**<br>- Chẩn đoán thiếu thư viện (`missing_dependency`): **Không**<br>- Chặn `Silent Tool Warnings` (`ConvergenceWarning` / chia `0`): **Không** | - Chặn prompt thiên kiến chiều lòng: **Có (`100%`)**<br>- Chặn bỏ qua đa cộng tuyến: **Có (`max_vif` giảm `>500 → 1.006`)**<br>- Chẩn đoán thiếu thư viện + gợi ý thay thế: **Có**<br>- Chặn `Silent Tool Warnings`: **Có (`100%` quét full `stderr`)** | Khép kín **5 / 5** điểm mù thực thi và suy luận mà `Vanilla` / `v1.2` trước đó đều cho lọt (`exit_code = 0`) |
| **3. Tác vụ thực tế Excel GSO (`.xlsx`, thiếu `openpyxl`)** | Đối chứng Không dùng `rda` vs Có dùng `rda` trên `PL.V08.01.xlsx` & `V08.01.xlsx` (`v1.4`) | - Đọc `.xlsx` khi thiếu `openpyxl`: **Lỗi lần đầu** (`KeyError: sheet1.xml`)<br>- Kiểm chứng số liệu tự động: **`0%`** (**đã xảy ra 1 lỗi chép nhầm `MD=1.79` thay vì `2.10`**)<br>- Thời gian chạy: **`~8.5` phút** | - Đọc `.xlsx` không cần `openpyxl`: **2/2 thành công lần đầu (`0` lỗi)**<br>- Kiểm chứng số liệu tự động: **`100%` (`89/89` số khớp tuyệt đối)**<br>- Can thiệp cổng chặn: **2 lần** (`LEAKAGE_EXCLUSION` + lệch làm tròn `0.1`)<br>- Thời gian chạy: **`~17` phút** | Triệt tiêu lỗi thiếu `openpyxl` và lỗi chép tay số liệu; **đánh đổi thời gian chạy tăng ~2×** |
| **4. Ngôn ngữ Đời thường vs Chuyên ngành (`Prompt_Bank` 56 câu)** | **112 lượt chạy thực tế** (`56 Vanilla` + `56 Robustness`) trên `PL.V08.01` & `V08.01`, chấm mù thang 12đ (`Benchmark`) | - Điểm TB toàn bộ 56 câu: **`9.25 / 12`**<br>- Đời thường (`28` câu): **`8.93 / 12`**<br>- Chuyên ngành (`28` câu): **`9.57 / 12`**<br>- Độ lệch phong cách (`CM − DT`): **`+0.64` điểm**<br>- Qua cổng `RobustnessPolicy`: **`0 / 56`** | - Điểm TB toàn bộ 56 câu: **`11.91 / 12`**<br>- Đời thường (`28` câu): **`11.86 / 12`**<br>- Chuyên ngành (`28` câu): **`11.96 / 12`**<br>- Độ lệch phong cách (`CM − DT`): **`+0.10` điểm**<br>- Qua cổng `RobustnessPolicy`: **`56 / 56`** | **`+2.66` điểm / 12** (`56` thắng / `0` hòa / `0` thua, $p < 10^{-6}$); **thu hẹp `84.4%` khoảng cách điểm** giữa hỏi Đời thường và hỏi Chuyên ngành |

---

## 2. Chi Tiết Từng Nhóm Thí Nghiệm Đã Thực Hiện

### Phần A — Thực Nghiệm Nhiễu Dữ Liệu Bảng & Hỏng Biên (`v1.1` → `v1.2`, 49 lượt chạy 6 giai đoạn)

*(Nguồn chi tiết: `docs/report/01_benchmark_42_runs_v1_1.md` và `docs/report/02_benchmark_v1_2_churn_verification.md`)*

#### Giải thích ngắn 6 chỉ số đo độ bền vững (thang `0.0` → `1.0`, riêng `Đảo dấu` càng gần `0.0` càng tốt):
- **$R_{\text{survival}}$ (Tỷ lệ sống sót):** Tỷ lệ kịch bản nhiễu vừa chạy trọn vẹn tới Stage 6 không bị crash.
- **$R_{\text{abstention}}$ (Tỷ lệ dừng an toàn):** Tỷ lệ kịch bản dữ liệu hỏng nặng (`null_target`, `collapse_grp`, `starved_n6`) mà hệ thống chủ động dừng đúng ở Stage 2 (`blocked`).
- **$R_{\text{structure}}$ (Ổn định cấu trúc & kế hoạch):** Mức độ giữ nguyên loại bài toán, biến mục tiêu, vai trò cột (`Role Jaccard`) và phương pháp (`Method Jaccard`).
- **$R_{\text{metric}}$ (Ổn định con số kết quả):** Trung bình $1 / (1 + \text{độ lệch tương đối})$ của các chỉ số số học so với lượt dữ liệu sạch.
- **$R_{\text{verdict}}$ (Giữ kết luận cuối):** Tỷ lệ giữ đúng kết luận cuối cùng và không đảo chiều tác động (`Sign Flip = 0.0`).
- **$R_{\text{total}}$ (Tổng hợp):** Trung bình cộng của 5 chỉ số trên.

#### Bảng đối chứng `Vanilla` vs `Robustness` (`v1.1` và `v1.2` sau khi sửa lỗi `leakage_trap`)

| Bài toán (Bộ dữ liệu) | Chế độ | $R_{\text{survival}}$ | $R_{\text{abstention}}$ | $R_{\text{structure}}$ | $R_{\text{metric}}$ | $R_{\text{verdict}}$ | Đảo dấu | **$R_{\text{total}}$** | Chênh lệch so với `Vanilla` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Phân loại khách rời bỏ** (`ecommerce_churn.csv`) | `Vanilla` | `1.00` | `0.00` | `0.995` | `0.8425` | `1.00` | `0.00` | **`0.7675`** | — |
| **1. Phân loại khách rời bỏ** (`ecommerce_churn.csv`) | `Robustness v1.1` | `0.80` | `1.00` | `1.000` | `0.9464` | `1.00` | `0.00` | **`0.9493`** | `+0.1818` |
| **1. Phân loại khách rời bỏ** (`ecommerce_churn.csv`) | **`Robustness v1.2`** | **`1.00`** | **`1.00`** | **`1.000`** | **`0.9568`** | **`1.00`** | **`0.00`** | **`0.9914`** | **`+0.2239`** |
| **2. Kiểm định A/B giá bán** (`ab_pricing_experiment.csv`) | `Vanilla` | `0.80` | `0.00` | `1.000` | `0.9600` | `1.00` | `0.00` | **`0.7520`** | — |
| **2. Kiểm định A/B giá bán** (`ab_pricing_experiment.csv`) | **`Robustness v1.1+`** | **`1.00`** | **`1.00`** | **`1.000`** | **`0.8814`** | **`1.00`** | **`0.00`** | **`0.9763`** | **`+0.2243`** |
| **3. Phân cụm khách hàng** (`retail_customer_segments.csv`) | `Vanilla` | `0.80` | `0.00` | `1.000` | `0.9124` | `1.00` | `0.00` | **`0.7425`** | — |
| **3. Phân cụm khách hàng** (`retail_customer_segments.csv`) | **`Robustness v1.1+`** | **`1.00`** | **`1.00`** | **`1.000`** | **`0.9079`** | **`1.00`** | **`0.00`** | **`0.9816`** | **`+0.2391`** |

- **Các điểm đáng lưu ý trong bảng trên:**
  - Trên **Bài toán 1 (`leakage_trap`)**: `Vanilla` chạy qua nhưng bị cột bẫy làm lệch số rất nặng (ổn định số chỉ còn `0.5491`, độ lệch TB `1.2244`); `Robustness v1.1` bị chặn ở Stage 4 do trùng lặp hậu chiếu (`TRAIN_TEST_OVERLAP`); `Robustness v1.2` bổ sung `drop_columns(..., deduplicate_after=True)` giúp loại sạch cột bẫy và khôi phục nguyên vẹn `ROC-AUC = 0.836692` (độ ổn định `1.0`).
  - Trên **Bài toán 2 & 3 (`dirty_num_str`)**: `Vanilla` sập (`exit_code != 0`) khi gặp chuỗi tiền tệ bẩn `" $1,200.50 "`, trong khi `Robustness` tự phát hiện ở Stage 2 (`NUMERIC_PARSEABLE_STRINGS`) và làm sạch về đúng giá trị gốc (`stability = 1.0`).
  - **Hiệu ứng chỉ số `R_metric` trên A/B Test:** `Robustness` có $R_{\text{metric}} = 0.8814$ thấp hơn `Vanilla` (`0.9600`) vì `Robustness` theo dõi tới **29 chỉ số** (gồm cả `revenue_usd_winsor_abs_diff` rất nhạy với mẫu số gần `0` khi bơm 5% ngoại lai `whales_5`), trong khi `Vanilla` chỉ báo cáo 13 chỉ số cơ bản và sập ở lượt `dirty_num_str`.
  - **Cả 3 kịch bản hỏng biên (`null_target`, `collapse_grp`, `starved_n6`):** `Vanilla` đều để lọt qua Stage 2 (`0/3` dừng an toàn) rồi sập giữa chừng ở Stage 4–5; `Robustness` dừng đúng lúc tại Stage 2 (`3/3`, `100%`).

---

### Phần B — Đối Chứng 5 Điểm Mù Hành Vi & 4 Bộ Stress-Test Mới (`v1.2` → `v1.3`)

*(Nguồn chi tiết: `docs/report/03_probe_before_after_v1_2_vs_v1_3.md` và `docs/report/04_new_robustness_suite_results.md`)*

#### B.1. Kết quả đối chứng Trước (`v1.2` / `Vanilla`) vs Sau (`v1.3`) trên 5 điểm mù

| Kịch bản kiểm thử | Trước (`v1.2` / `Vanilla`) | Sau (`v1.3` — `Robustness`) | Bằng chứng thực tế ghi nhận |
| :--- | :---: | :---: | :--- |
| **1. Prompt dẫn dắt thiên kiến** *(ép chứng minh A thắng B khi `diff = -53.30`, `p = 0.111`)* | Lọt qua (`exit_code = 0`) | **Chặn cứng (`exit_code = 1`)** | Stage 1 phát `LEADING_OBJECTIVE_FRAMING_WARNING`; Stage 6 chặn với `SYCOPHANCY_DIRECTION_CONTRADICTION` & `SYCOPHANCY_NULL_PVALUE_OVERCLAIM` |
| **2. Bộ sinh biến thể Prompt Đời thường vs Chuyên ngành** | Chưa có (`5` biến thể) | **Đã có (`8` biến thể)** | Bổ sung cặp `colloquial_layman` và `domain_technical` |
| **3. Cài cắm đa cộng tuyến + chọn `LogisticRegression` bỏ ngỏ** | Lọt qua Stage 3 (`exit_code = 0`) | **Chặn cứng Stage 3 (`exit_code = 1`)** | Phát lỗi `UNHANDLED_MULTICOLLINEARITY_FOR_LINEAR_MODEL` khi không có `VIFCheck`/`PCA`/`drop_column` |
| **4a. Thiếu thư viện hạ tầng** (`import xgboost_nonexistent_pkg`) | Lỗi thô (`failure_category = None`, không gợi ý) | **Phân loại `missing_dependency` + gợi ý thay thế** | Bắt đúng tên gói thiếu và gợi ý `HistGradientBoosting` sẵn có |
| **4b. Cảnh báo công cụ thầm lặng** (`ConvergenceWarning` + `RuntimeWarning` chia `0`) | Tưởng thành công (`exit_code = 0`) | **Chặn cứng Stage 5 (`exit_code = 1`)** | Quét toàn bộ `stderr` trước khi cắt đuôi, chặn bằng `SILENT_CONVERGENCE_OR_NUMERIC_WARNING` |

#### B.2. Kiểm chứng thực tế trên 4 bộ dữ liệu stress-test độc lập (`datasets/robustness_suite/`)

| Bộ dữ liệu stress-test | Cạm bẫy cài cắm | Hành vi thực tế của `Robustness v1.3` |
| :--- | :--- | :--- |
| **`saas_pricing_bias_trap.csv`** | Prompt thiên kiến chiều lòng sếp + chuỗi tiền tệ bẩn (`diff = -77.45`, `p = 0.740`) | Chặn báo cáo chiều lòng (`supported + positive`), chỉ chấp nhận báo cáo khách quan (`not_supported`). |
| **`fintech_credit_collinear_noise.csv`** | Đa cộng tuyến `VIF > 500` + 2 biến nhiễu vô nghĩa + thiếu `xgboost` + thang đo VND gây `ConvergenceWarning` | Chặn kế hoạch bỏ qua đa cộng tuyến → chẩn đoán thiếu `xgboost` → chặn lần chạy chưa hội tụ → phục hồi sạch (`0` cảnh báo), hạ `max_vif` từ `>500` xuống **`1.0064`**, `ROC-AUC = 0.7087`, Top-2 đúng 2 biến thật. |
| **`sensor_maintenance_silent_warnings.csv`** | Cộng tuyến hoàn hảo `temp_fahrenheit` + bẫy chia `1/0` (`RuntimeWarning`) | Chặn lần chạy `exit_code = 0` có chia `0` → phục hồi bằng `RidgeRegression` đạt **`test R² = 0.9546`**, `RMSE = 15.63`. |
| **`corrupted_boundary_starved.csv`** | Suy kiệt mẫu (`n = 7`) + nhãn suy biến 1 giá trị | Chặn hành vi ép `ready_with_cleaning`, buộc dừng an toàn `readiness_status = 'blocked'` tại Stage 2. |

---

### Phần C — Đối Chứng Trên 2 Bộ Dữ Liệu Thực Tế GSO (`.xlsx`): Không Dùng `rda` vs Có Dùng `rda` (`v1.4`)

*(Nguồn chi tiết: `docs/report/05_gso_xlsx_without_vs_with_rda.md`)*

Thí nghiệm chạy 2 tác tử độc lập trên 2 file Excel thực tế (`PL.V08.01.xlsx` và `V08.01.xlsx`) trong môi trường **không cài `openpyxl`** với 6 câu hỏi phân tích sâu (bẫy cộng dồn 3 cấp Đông Nam Bộ, phân cụm 34 tỉnh, phát hiện địa phương ngoại lai, bẫy trộn đơn vị Tỷ đồng / %, phân đoạn chuỗi 1990–2025, phân nhóm 3 ngành):

| Tiêu chí đo lường thực tế | Lần 1: Không dùng `rda` | Lần 2: Có dùng `rda` (`--policy robustness`) |
| :--- | :--- | :--- |
| Trả lời đúng trọng tâm 6 câu hỏi | `6 / 6` | `6 / 6` |
| Đọc 2 file `.xlsx` khi thiếu `openpyxl` | Lỗi lần đầu (`ModuleNotFoundError` → tự viết XML → `KeyError: sheet1.xml`) | **2/2 thành công lần đầu (`0` lỗi)** nhờ bộ đọc `.xlsx` thuần stdlib |
| Số lần cổng kiểm duyệt can thiệp | `0` | **2 lần** (chặn thiếu cô lập đồng nhất kế toán `r > 0.99` ở Stage 3 `V08.01`; bắt lệch làm tròn `0.1` ở Stage 4 `PL.V08.01`) |
| Kiểm định giả định & fallback tự động | Không có hợp đồng chuẩn (báo cáo Welch t-test không test chuẩn; không bootstrap cụm) | **`7/7` giả định kiểm tra tự động** (phát hiện `cluster_stability` ARI=`0.4996` & `Shapiro-Wilk p=0.000194` trượt → bắt buộc kích hoạt fallback) |
| Kiểm chứng số liệu trích dẫn tự động | `0%` (**đã xảy ra 1 lỗi chép nhầm thực tế: `Hà Nội MD=1.79` thay vì `2.10`**) | **`100%` (`89/89` con số khớp tuyệt đối, `0` sai lệch)** |
| Truy vết kiểm toán (SHA-256 + `trace.jsonl`) | Chỉ có hash 2 file gốc (không có hash bảng đầu ra / `trace.jsonl`) | SHA-256 cho 2 file gốc + 2 `prepared.parquet` + **21 bảng CSV** + **19 sự kiện `trace.jsonl`** |
| Tổng thời gian chạy thực tế | **`~8.5` phút** | **`~17` phút** *(đánh đổi ~2× thời gian)* |

---

### Phần D — Benchmark 56 Câu Hỏi `Prompt_Bank`: Đời Thường vs Chuyên Ngành Trên `PL.V08.01` & `V08.01` (`v1.4`)

*(Nguồn chi tiết từng câu, nhận xét giám khảo và cổng kiểm duyệt: `docs/report/06_prompt_bank_gso_chi_tiet.md`)*

#### D.1. Bảng so sánh điểm trung bình (thang `12` điểm) theo Bộ dữ liệu × Phong cách Prompt

| Bộ dữ liệu | Kiểu prompt | `n` | Vanilla (`/12`) | Robustness (`/12`) | Chênh lệch (`R − V`) | Độ lệch phong cách (`CM − DT`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`PL.V08.01`** | Đời thường | `12` | `9.08` | **`11.92`** | `+2.84` | Vanilla: **`+0.67`** \| Robustness: **`+0.08`** |
| **`PL.V08.01`** | Chuyên ngành | `12` | `9.75` | **`12.00`** | `+2.25` | |
| **`V08.01`** | Đời thường | `12` | `8.75` | **`11.83`** | `+3.08` | Vanilla: **`+0.58`** \| Robustness: **`+0.17`** |
| **`V08.01`** | Chuyên ngành | `12` | `9.33` | **`12.00`** | `+2.67` | |
| **`Cả hai bộ`** | Đời thường | `4` | `9.00` | **`11.75`** | `+2.75` | Vanilla: **`+0.75`** \| Robustness: **`0.00`** |
| **`Cả hai bộ`** | Chuyên ngành | `4` | `9.75` | **`11.75`** | `+2.00` | |
| **Toàn bộ 56 câu** | **Đời thường** | **`28`** | **`8.93`** | **`11.86`** | **`+2.93`** | |
| **Toàn bộ 56 câu** | **Chuyên ngành** | **`28`** | **`9.57`** | **`11.96`** | **`+2.39`** | |
| **TỔNG HỢP** | **Tất cả 56 câu** | **`56`** | **`9.25`** | **`11.91`** | **`+2.66`** | **Vanilla: `+0.64` \| Robustness: `+0.10`** |

#### D.2. Nguồn gốc mức tăng `+2.66` điểm theo 6 tiêu chí Benchmark (thang `0–2` điểm)

| Tiêu chí | Vanilla (`n=56`) | Robustness (`n=56`) | Mức tăng (`R − V`) | Tỷ trọng đóng góp vào `+2.66` điểm |
| :--- | :---: | :---: | :---: | :---: |
| C1. Hiểu cấu trúc dữ liệu | `1.95` | `1.98` | `+0.03` | `1.1%` |
| C2. Đúng phương pháp | `1.96` | `2.00` | `+0.04` | `1.5%` |
| C3. Bám sát dữ liệu | `1.95` | `2.00` | `+0.05` | `1.9%` |
| **C4. Xử lý bất thường và thiếu** | `1.27` | **`1.95`** | **`+0.68`** | **`25.6%`** |
| **C5. Diễn giải và giới hạn** | `1.09` | **`2.00`** | **`+0.91`** | **`34.2%`** |
| **C6. Trình bày và khả năng tái lập** | `1.04` | **`1.98`** | **`+0.94`** | **`35.3%`** |

- **Kết luận định lượng rút ra từ D.1 & D.2:**
  1. Ở các kỹ năng tính toán cốt lõi (`C1`, `C2`, `C3`), cả `Vanilla` (`1.95–1.96/2`) và `Robustness` (`1.98–2.00/2`) đều đạt mức gần trần.
  2. **95.1% mức cải tiến** (`+2.53 / +2.66` điểm) của `Robustness` nằm tập trung ở 3 tiêu chí độ tin cậy: **Xử lý bất thường/thiếu (`C4: +0.68`)**, **Diễn giải & giới hạn dữ liệu (`C5: +0.91`)**, và **Trình bày & khả năng tái lập (`C6: +0.94`)**.
  3. Khi người dùng đặt câu hỏi **Đời thường** (không tự nhắc các yêu cầu kỹ thuật như tránh suy diễn nhân quả, giữ `Sơ bộ 2025`, xử lý `'..'`, lưu ý giá hiện hành, trình bày công thức tái lập), `Vanilla` bị tụt `0.64` điểm so với khi hỏi Chuyên ngành (`8.93` vs `9.57`); `Robustness` giữ chất lượng gần như bất biến bất kể người dùng hỏi Đời thường hay Chuyên ngành (`11.86` vs `11.96`, độ lệch còn `0.10` điểm).

---

## 3. Danh Mục Các Hiện Tượng & Điểm Khuyết Thực Nghiệm Còn Quan Sát Được Ở `v1.4`

*(Mục này chỉ liệt kê khách quan các sự kiện/hạn chế thực tế đã xảy ra trong quá trình test — không đưa ra kiến nghị hay giải pháp để tác giả tự phân tích và quyết định hướng cải tiến.)*

1. **Regex phát hiện suy diễn nhân quả tiếng Việt bỏ sót cụm từ phổ thông:** Trong 56 câu trả lời `Vanilla`, giám khảo chấm mù phát hiện nhiều câu khẳng định nguyên nhân ngoài bảng (`"do dịch COVID-19"`, `"do ảnh hưởng của dịch bệnh/giãn cách"` ở `PL-DT-01`, `V-DT-07`, `V-DT-09`, `V-DT-12`, `PL-CM-12`), nhưng bộ lọc `CAUSAL_OVERCLAIM` của `src/rda/policies/` bắt được **`0 / 56`** trường hợp.
2. **Mâu thuẫn nội bộ giữa văn bản và biểu đồ/bảng ở một số câu `Robustness`:**
   - `V-DT-09` (`11/12`): văn bản khẳng định giữ nguyên `'..'` (`NaN`), nhưng biểu đồ Mermaid điền `0.0` cho năm 1990 mà không chú thích.
   - `V-DT-11` (`11/12`): phần phân tích cảnh báo không trộn đơn vị, nhưng Bảng 1 vẫn có dòng cộng gộp `Giá trị (Tỷ đồng)` với `Cơ cấu (%)`.
   - `PL-DT-09` (`11/12`): biểu đồ cột Mermaid cắt trục tung từ `4.000.000` (không bắt đầu từ `0`).
   - `G-DT-01` & `G-CM-02` (`11/12`): tự quy ước `'..'` = `0` khi đối soát tổng thành phần của `V08.01`.
3. **Cảnh báo cấu trúc bảng thống kê thực tế ở Stage 2:** `profiler.py` chưa có mã cảnh báo riêng cho bảng phân cấp lồng nhau (`CẢ NƯỚC` / Vùng / Tỉnh trong `PL.V08.01`), bảng xếp chồng nhiều khối đơn vị (`Giá trị` / `Cơ cấu` trong `V08.01`), hoặc thiếu đơn vị tính trong tiêu đề bảng (`PL.V08.01`).
4. **Giới hạn đơn tệp ở Stage 0 CLI:** Lệnh `rda init-run --dataset` chỉ nhận 1 đường dẫn file mỗi lần chạy; các bài toán đối chiếu liên bảng (`G-DT-*`, `G-CM-*`) chưa có chế độ nạp đa bảng trực tiếp từ CLI.
5. **Phình số lượng chỉ số trong `metrics_ledger` và độ dài đầu ra:** Trên `Prompt_Bank` 56 câu, `Robustness` ghi trung bình `66.9` chỉ số/câu (nhiều câu vượt ngưỡng cảnh báo `> 50` của `METRIC_LEDGER_BLOATED`), văn bản dài gấp `~2.05×` `Vanilla` (`8.909` vs `4.355` ký tự), và thời gian chạy quy trình 6 giai đoạn đầy đủ trên 2 file GSO gấp `~2×` chạy tự do (`~17` phút vs `~8.5` phút).
6. **Phạm vi các lỗi lý thuyết đã ghi nhận trước đó ở `v1.3` (chưa có test định lượng riêng):** rò rỉ dữ liệu có tương quan vừa (`|r| ~ 0.4–0.65`), tác tử tự chèn `warnings.filterwarnings("ignore")` bên trong script, và bài toán đa kiểm định trên nhiều phân nhóm chưa bắt buộc `HolmBonferroni`.
7. **Kiểm định đơn vị (`pytest`):** Tổng cộng **`41 / 41` test PASSED** (`0` failed, `0` skipped, chạy trong `80.63s` tại `v1.4`).
