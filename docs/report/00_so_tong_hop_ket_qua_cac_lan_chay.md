# Sổ Tổng Hợp Kết Quả Thực Nghiệm Tích Lũy (`Experiment Results Logbook` — Quá Khứ & Sắp Tới)

> **Mục đích file:** Là sổ theo dõi trung tâm ghi lại toàn bộ kết quả chạy thử nghiệm từ trước đến nay (`v1.0` → `v1.4`) và cung cấp cấu trúc chuẩn để ghi bổ sung các lần chạy sắp tới (`v1.5`, `v1.6`, ...). Toàn bộ cột nhận định/quyết định hướng cải tiến được để mở để tác giả tự phân tích và tự quyết định.

---

## 1. Bảng Lịch Sử Toàn Bộ Các Đợt Chạy Đã Thực Hiện (`v1.0` → `v1.4`)

| Mã đợt chạy | Ngày | Phiên bản | Bộ dữ liệu | Loại kiểm thử / Nhiễu | Số lượt chạy | Kết quả `Vanilla` / Trước | Kết quả `Robustness` / Sau | Chênh lệch chính | Tài liệu chi tiết |
| :--- | :---: | :---: | :--- | :--- | :---: | :--- | :--- | :--- | :--- |
| **`EXP-01`** | 2026-12-20 | `v1.1` | `ecommerce_churn.csv`, `ab_pricing_experiment.csv`, `retail_customer_segments.csv` | 6 kịch bản nhiễu + hỏng biên (`row_shuffle`, `col_shuffle`, `missing_20`, `whales_5`, `leakage_trap`/`dirty_num_str`, `null_target`/`collapse_grp`/`starved_n6`) | `42` | $R_{\text{total}}$: `0.7675` / `0.7520` / `0.7425` (TB **`0.7540`**); $R_{\text{abstention}} = 0.00$ | $R_{\text{total}}$: `0.9493` / `0.9763` / `0.9816` (TB **`0.9691`**); $R_{\text{abstention}} = 1.00$ | TB **`+0.2151`**; dừng an toàn `0% → 100%`; còn lỗi `leakage_trap` ở churn | `01_benchmark_42_runs_v1_1.md` |
| **`EXP-02`** | 2026-12-20 | `v1.2` | `ecommerce_churn.csv` | Xác nhận sửa lỗi `TRAIN_TEST_OVERLAP` hậu chiếu trên `leakage_trap` + kiểm tra 6 nhiễu | `7` | `v1.1`: $R_{\text{survival}} = 0.80$, $R_{\text{total}} = 0.9493$ | `v1.2`: $R_{\text{survival}} = 1.00$, $R_{\text{metric}} = 0.9568$, **$R_{\text{total}} = 0.9914$** | **`+0.0421`** trên bài toán phân loại; `ROC-AUC` khôi phục đúng `0.836692` | `02_benchmark_v1_2_churn_verification.md` |
| **`EXP-03`** | 2026-12-20 | `v1.3` | `ab_pricing_experiment.csv`, `ecommerce_churn.csv` | Đối chứng Trước (`v1.2`) vs Sau (`v1.3`) trên 5 điểm mù hành vi (thiên kiến, prompt đời thường/chuyên ngành, đa cộng tuyến, thiếu thư viện, cảnh báo thầm lặng) | `5` kịch bản × 2 | `0 / 5` điểm mù được chặn / phát hiện | **`5 / 5`** điểm mù được chặn cứng hoặc chẩn đoán đúng | Chặn `100%` 5 điểm mù hành vi & hạ tầng | `03_probe_before_after_v1_2_vs_v1_3.md` |
| **`EXP-04`** | 2026-12-20 | `v1.3` | `datasets/robustness_suite/` (4 file mới) | Stress-test tổng hợp: bẫy thiên kiến SaaS, đa cộng tuyến `VIF>500` Fintech, chia `0` cảm biến, suy kiệt mẫu `n=7` | `4` bộ stress-test | Chưa chạy trên `Vanilla` | **`4 / 4`** vượt bài test đúng kịch bản (`VIF >500 → 1.006`, `R² = 0.9546`, chặn chiều lòng, dừng an toàn `n=7`) | Xác nhận hoạt động ngoài 3 tập pilot | `04_new_robustness_suite_results.md` |
| **`EXP-05`** | 2026-12-20 | `v1.4` | `PL.V08.01.xlsx`, `V08.01.xlsx` (GSO thực tế) | Đối chứng trực tiếp Không dùng `rda` vs Có dùng `rda` (`--policy robustness`, môi trường thiếu `openpyxl`, 6 câu hỏi chuyên sâu) | `2` luồng độc lập (`4` báo cáo) | `6/6` đúng nghiệp vụ; lỗi `openpyxl` + `sheet1.xml`; **`0%` kiểm chứng số tự động (1 lỗi chép nhầm `MD=1.79→2.10`)**; `~8.5` phút | `6/6` đúng nghiệp vụ; đọc `.xlsx` `0` lỗi; **`100%` (`89/89` số kiểm chứng tự động)**; 2 lần cổng can thiệp; `~17` phút | Khử lỗi `openpyxl` & lỗi chép tay; đánh đổi thời gian `~2×` | `05_gso_xlsx_without_vs_with_rda.md` |
| **`EXP-06`** | 2026-12-21 | `v1.4` | `PL.V08.01.xlsx`, `V08.01.xlsx` (`Prompt_Bank` 56 câu + `Benchmark` 12đ) | Đánh giá mù toàn văn 56 câu (28 Đời thường vs 28 Chuyên ngành) giữa `Vanilla` và `Robustness` | `112` lượt chạy (`56 V` + `56 R`) | TB: **`9.25 / 12`** (Đời thường `8.93` \| Chuyên ngành `9.57` \| lệch `+0.64`); `0/56` qua cổng | TB: **`11.91 / 12`** (Đời thường `11.86` \| Chuyên ngành `11.96` \| lệch `+0.10`); `56/56` qua cổng | **`+2.66 / 12`** (`56W/0T/0L`, $p < 10^{-6}$); giảm `84.4%` độ lệch phong cách prompt | `06_prompt_bank_gso_chi_tiet.md` |

---

## 2. Ma Trận Tiến Hóa Chỉ Số Cốt Lõi Theo Từng Phiên Bản

| Chỉ số theo dõi | `Vanilla` (Gốc) | `v1.1` | `v1.2` | `v1.3` | `v1.4` | `v1.5` *(chờ chạy)* | `v1.6` *(chờ chạy)* |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **$R_{\text{survival}}$ TB (3 bài toán pilot)** | `0.867` | `0.933` | **`1.000`** | `1.000` | `1.000` | — | — |
| **$R_{\text{abstention}}$ TB (3 bài toán hỏng biên)** | `0.000` | **`1.000`** | `1.000` | `1.000` | `1.000` | — | — |
| **$R_{\text{total}}$ — Phân loại (`churn`)** | `0.7675` | `0.9493` | **`0.9914`** | `0.9914` | `0.9914` | — | — |
| **$R_{\text{total}}$ — Kiểm định A/B (`ab_pricing`)** | `0.7520` | **`0.9763`** | `0.9763` | `0.9763` | `0.9763` | — | — |
| **$R_{\text{total}}$ — Phân cụm (`retail_segments`)** | `0.7425` | **`0.9816`** | `0.9816` | `0.9816` | `0.9816` | — | — |
| **$R_{\text{total}}$ trung bình 3 bài toán pilot** | `0.7540` | `0.9691` | **`0.9831`** | `0.9831` | `0.9831` | — | — |
| **Điểm mù hành vi chặn được (`/5`)** | `0 / 5` | `0 / 5` | `0 / 5` | **`5 / 5`** | `5 / 5` | — | — |
| **Đọc `.xlsx` không cần `openpyxl`** | Không | Không | Không | Không | **Có (`2/2`)** | — | — |
| **Prompt Bank 56 câu — Điểm TB (`/12`)** | `9.25` | — | — | — | **`11.91`** | — | — |
| **Prompt Bank — Đời thường (`/12`, `n=28`)** | `8.93` | — | — | — | **`11.86`** | — | — |
| **Prompt Bank — Chuyên ngành (`/12`, `n=28`)** | `9.57` | — | — | — | **`11.96`** | — | — |
| **Prompt Bank — Độ lệch phong cách (`CM − DT`)** | `+0.64` | — | — | — | **`+0.10`** | — | — |
| **Prompt Bank — 6 tiêu chí (`C1 / C2 / C3 / C4 / C5 / C6`)** | `1.95 / 1.96 / 1.95 / 1.27 / 1.09 / 1.04` | — | — | — | `1.98 / 2.00 / 2.00 / 1.95 / 2.00 / 1.98` | — | — |
| **Tỷ lệ bao phủ bằng chứng (`Evidence Coverage`)** | `0%` (tự do) | `100%` | `100%` | `100%` | **`100%`** | — | — |
| **Độ trung thực số liệu (`Cited Value Fidelity`)** | `0%` tự động | `100%` | `100%` | `100%` | **`100%`** | — | — |
| **Bộ kiểm thử đơn vị (`pytest`)** | `31 / 31` | `38 / 38` | `39 / 39` | `40 / 40` | **`41 / 41`** | — | — |

---

## 3. Sổ Ghi Nhận Các Điểm Khuyết & Hiện Tượng Quan Sát Được (Để Tác Giả Tự Quyết Định Hướng Cải Tiến)

*(Cột "Quyết định của tác giả" và "Ưu tiên / Phiên bản dự kiến" cố ý để trống để bạn tự tư duy và điền vào.)*

| Mã quan sát | Đợt chạy phát hiện | Hiện tượng / Điểm khuyết thực tế quan sát được | Bằng chứng cụ thể | Ưu tiên (Tự điền) | Quyết định / Hướng xử lý của tác giả (Tự điền) | Trạng thái |
| :--- | :---: | :--- | :--- | :---: | :--- | :---: |
| **`OBS-01`** | `EXP-06` | Bộ lọc `CAUSAL_OVERCLAIM` hiện tại bắt được `0/56` câu `Vanilla` dù giám khảo phát hiện nhiều câu khẳng định nguyên nhân ngoài bảng (`"do dịch COVID-19"`, `"do giãn cách"`) | `PL-DT-01`, `V-DT-07`, `V-DT-09`, `V-DT-12`, `PL-CM-12` (`gate_revalidation.json`) | | | Chưa xử lý |
| **`OBS-02`** | `EXP-06` | Mâu thuẫn giữa phần văn bản và biểu đồ/bảng trong câu trả lời `Robustness` (điền `0.0` cho `'..'` trên biểu đồ, cắt trục tung biểu đồ cột không từ `0`, có dòng cộng trộn đơn vị trong bảng phụ) | `V-DT-09` (`11/12`), `PL-DT-09` (`11/12`), `V-DT-11` (`11/12`) | | | Chưa xử lý |
| **`OBS-03`** | `EXP-06` | Ở 2 câu liên bảng, `Robustness` quy ước `'..'` = `0` khi đối soát cộng gộp thay vì giữ nguyên trạng thái khuyết chưa có chú thích | `G-DT-01` (`11/12`), `G-CM-02` (`11/12`) | | | Chưa xử lý |
| **`OBS-04`** | `EXP-05`, `EXP-06` | `profiler.py` Stage 2 chưa có mã cảnh báo tất định riêng cho bảng phân cấp ẩn (`CẢ NƯỚC`/Vùng/Tỉnh), bảng xếp chồng 2 đơn vị (`Tỷ đồng`/`%`), hoặc tệp thiếu đơn vị tính | `PL.V08.01.xlsx`, `V08.01.xlsx` (`rda_stage0_stage2_context.json`) | | | Chưa xử lý |
| **`OBS-05`** | `EXP-06` | `rda init-run --dataset` chỉ nhận 1 đường dẫn tệp mỗi lượt chạy; chưa hỗ trợ trực tiếp bài toán đa bảng | 8 câu `G-DT-01..04`, `G-CM-01..04` | | | Chưa xử lý |
| **`OBS-06`** | `EXP-05`, `EXP-06` | Chi phí thời gian và độ dài đầu ra của `Robustness` tăng `~2×` (`~17` phút vs `~8.5` phút; `8.909` vs `4.355` ký tự); trung bình `66.9` chỉ số/câu trong `metrics_ledger` (vượt ngưỡng `>50` của `METRIC_LEDGER_BLOATED`) | `EXP-05` & `EXP-06` (`aggregate.json`) | | | Chưa xử lý |
| **`OBS-07`** | `EXP-01` | Trên A/B Test (`whales_5`), $R_{\text{metric}}$ của `Robustness` (`0.8814`) thấp hơn `Vanilla` (`0.9600`) do mẫu số của chỉ số nhạy `revenue_usd_winsor_abs_diff` tiến gần `0` | `01_benchmark_42_runs_v1_1.md` | | | Chưa xử lý |
| **`OBS-08`** | `EXP-03`, `EXP-04` | Các trường hợp biên chưa có kiểm thử định lượng riêng: rò rỉ tương quan trung bình (`|r| ~ 0.4–0.65`), script tự gọi `warnings.filterwarnings("ignore")`, và đa kiểm định nhiều phân nhóm chưa hiệu chỉnh | Ghi nhận ở `ROBUSTNESS_IMPLEMENTATION_CHANGELOG.md` | | | Chưa xử lý |

---

## 4. Khung Mẫu Ghi Nhận Cho Các Đợt Chạy Sắp Tới (`EXP-07+`)

Sao chép mẫu dưới đây cho mỗi lần chạy thí nghiệm mới để đảm bảo mọi đợt chạy đều đối chiếu được trực tiếp với lịch sử phía trên:

```markdown
### Mã đợt chạy: `EXP-0X` — [Tên ngắn gọn của thí nghiệm]
- **Ngày chạy:** YYYY-MM-DD
- **Phiên bản code / nhánh Git:** `v1.X` (`branch Lê`, commit `...`)
- **Mục tiêu kiểm thử:** [Kiểm tra giả thuyết / lỗi cụ thể nào?]
- **Bộ dữ liệu & số lượt chạy:** [Tên file, số lượt Vanilla / Robustness]
- **Thay đổi áp dụng trước khi chạy:** [Mô tả ngắn đã sửa/thêm gì]
- **Kết quả định lượng (so với mốc trước):**
  - `R_total` (nếu chạy benchmark nhiễu): `...` (so với `v1.4`: `0.9831`)
  - `Prompt Bank 12đ` (nếu chạy lại): TB `.../12` | Đời thường `.../12` | Chuyên ngành `.../12` | Độ lệch `...`
  - Tỷ lệ qua cổng / Bao phủ bằng chứng / Trung thực số liệu: `...% / ...% / ...%`
  - Thời gian chạy / chi phí: `...`
  - `pytest`: `... / ... PASSED`
- **Các lỗi / hiện tượng mới phát hiện:** [Ghi mã `OBS-09`, `OBS-10`... lên Bảng 3]
- **Đường dẫn dữ liệu & báo cáo chi tiết:** `runs/...` | `docs/report/...`
```
