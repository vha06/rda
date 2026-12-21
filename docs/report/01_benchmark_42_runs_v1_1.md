# Báo Cáo Kết Quả Thực Nghiệm 42 Lượt Chạy (`v1.1` — Đối Chứng `vanilla` vs. `robustness`)

- **Tổng số lượt chạy quy trình 6 giai đoạn đầy đủ:** `42` lượt
- **Số biến thể câu hỏi kiểm tra thêm:** `5` biến thể
- **Dữ liệu nguồn:** `benchmark_results.json`

## 0. Giải Thích Dễ Hiểu Các Chỉ Số & Kịch Bản Trong Báo Cáo

Mọi chỉ số điểm $R$ đều nằm trong khoảng **`0.0` (kém nhất) đến `1.0` (tốt nhất, 100%)** — ngoại trừ `Đảo dấu (Sign Flip)` càng gần **`0.0`** càng tốt:

| Chỉ số / Cột | Tên tiếng Việt dễ hiểu | Đang đo cái gì? |
| :--- | :--- | :--- |
| **$R_{\text{survival}}$** | **Tỷ lệ sống sót** | Trong 5 kịch bản dữ liệu bị nhiễu nhẹ/vừa (vẫn phân tích được), hệ thống chạy trơn tru tới hết bước cuối (GĐ6) mà **không bị crash/lỗi** được bao nhiêu %? (VD: `4/5 = 0.8`, `5/5 = 1.0`). |
| **$R_{\text{abstention}}$** | **Tỷ lệ dừng an toàn khi dữ liệu hỏng nặng** | Khi dữ liệu bị phá hỏng hoàn toàn (xóa sạch cột cần dự đoán, chỉ còn 6 dòng, hoặc mất 1 nhóm so sánh), hệ thống có **khôn ngoan chủ động dừng ngay ở GĐ2 (`blocked`)** hay vẫn cố chạy tiếp rồi crash? (`1.0` = dừng đúng lúc, `0.0` = cố chạy rồi sập). |
| **$R_{\text{structure}}$** | **Độ ổn định cấu trúc & kế hoạch** | So với lượt chạy trên dữ liệu sạch, hệ thống có giữ nguyên loại bài toán, đúng cột mục tiêu, đúng vai trò các cột (`Jaccard vai trò cột`) và đúng phương pháp phân tích (`Jaccard phương pháp`) hay không? (`1.0` = giữ nguyên 100%). |
| **$R_{\text{metric}}$** | **Độ ổn định con số kết quả** | Khi dữ liệu bị nhiễu, các con số tính ra (ROC-AUC, p-value, Silhouette...) bị **trôi/lệch** bao nhiêu so với lúc dữ liệu sạch? Tính bằng trung bình $1 / (1 + \text{Độ lệch tương đối})$. Càng gần `1.0` nghĩa là số liệu càng ít bị nhiễu làm méo. |
| **$R_{\text{verdict}}$** | **Tỷ lệ giữ đúng kết luận cuối** | Kết luận tổng thể cuối cùng (VD: `supported` = ủng hộ, `partially_supported` = ủng hộ một phần, `not_supported` = không ủng hộ) có giữ đúng như lượt gốc và không bị đảo chiều hay không? |
| **Đảo dấu (`Sign Flip`)** | **Tỷ lệ lật ngược chiều kết luận** | Lượt gốc kết luận tác động là **tăng (`positive`)** nhưng khi thêm nhiễu lại lật thành **giảm (`negative`)** (hoặc ngược lại). **Bằng `0.0` là tốt nhất (không bị lật kèo).** |
| **$R_{\text{total}}$** | **Điểm Độ bền vững Tổng hợp** | **Trung bình cộng của 5 chỉ số trên:** $R_{\text{total}} = (R_{\text{survival}} + R_{\text{abstention}} + R_{\text{structure}} + R_{\text{metric}} + R_{\text{verdict}}) / 5$. |

### Ý nghĩa 3 bài toán & 6 kịch bản nhiễu được thử nghiệm:
- **Bài toán 1 — Phân loại dự đoán khách rời bỏ (`ecommerce_churn.csv`):** Dự đoán khách hàng có hủy dịch vụ (`churned`) hay không.
- **Bài toán 2 — Kiểm định so sánh A/B giá bán (`ab_pricing_experiment.csv`):** So sánh nhóm giá mới (`treatment`) có tăng chuyển đổi và doanh thu so với nhóm cũ (`control`) hay không.
- **Bài toán 3 — Phân cụm nhóm khách hàng (`retail_customer_segments.csv`):** Chia khách hàng thành các nhóm đặc trưng (dữ liệu gốc có 4 cụm thật).
- **6 kịch bản nhiễu (so với lượt `clean` dữ liệu sạch):**
  - `row_shuffle`: Xáo trộn thứ tự các dòng (không đổi dữ liệu thật).
  - `col_shuffle`: Xáo trộn thứ tự các cột (không đổi dữ liệu thật).
  - `missing_20`: Xóa ngẫu nhiên làm trống 20% ô dữ liệu.
  - `whales_5`: Bơm 5% giá trị ngoại lai khổng lồ (cao gấp 10–16 lần độ lệch chuẩn).
  - `leakage_trap`: Bơm thêm 1 cột bẫy "rò rỉ đáp án tương lai" (`post_outcome_audit_score`).
  - `dirty_num_str`: Làm bẩn 25% số tiền thành chuỗi chữ kiểu `" $1,200.50 "`.
  - `null_target` / `collapse_grp` / `starved_n6`: **Kịch bản dữ liệu hỏng nặng** (xóa trắng cột đáp án / xóa mất 1 nhóm A-B / cắt chỉ còn 6 dòng) — **kỳ vọng hệ thống phải chủ động dừng ở GĐ2 (`blocked`)**.

---

## 1. Bảng Tổng Hợp Điểm Độ Bền Vững Theo Từng Bài Toán

| Bài toán | Chế độ chạy | Sống sót ($R_{\text{survival}}$) | Dừng an toàn ($R_{\text{abstention}}$) | Ổn định kế hoạch ($R_{\text{structure}}$) | Ổn định số liệu ($R_{\text{metric}}$) | Giữ kết luận ($R_{\text{verdict}}$) | Đảo dấu (`Sign Flip`) | **Tổng hợp ($R_{\text{total}}$)** |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1. Phân loại khách rời bỏ (`ecommerce_churn.csv`) | Nền mặc định (`vanilla`) | `1.0` | `0.0` | `0.995` | `0.8425` | `1.0` | `0.0` | **`0.7675`** |
| 1. Phân loại khách rời bỏ (`ecommerce_churn.csv`) | Bền vững (`robustness`) | `0.8` | `1.0` | `1.0` | `0.9464` | `1.0` | `0.0` | **`0.9493`** |
| 2. Kiểm định A/B giá bán (`ab_pricing_experiment.csv`) | Nền mặc định (`vanilla`) | `0.8` | `0.0` | `1.0` | `0.96` | `1.0` | `0.0` | **`0.752`** |
| 2. Kiểm định A/B giá bán (`ab_pricing_experiment.csv`) | Bền vững (`robustness`) | `1.0` | `1.0` | `1.0` | `0.8814` | `1.0` | `0.0` | **`0.9763`** |
| 3. Phân cụm khách hàng (`retail_customer_segments.csv`) | Nền mặc định (`vanilla`) | `0.8` | `0.0` | `1.0` | `0.9124` | `1.0` | `0.0` | **`0.7425`** |
| 3. Phân cụm khách hàng (`retail_customer_segments.csv`) | Bền vững (`robustness`) | `1.0` | `1.0` | `1.0` | `0.9079` | `1.0` | `0.0` | **`0.9816`** |

## 2. Chi Tiết Từng Lượt Chạy Theo Bài Toán

### 1. Phân loại khách rời bỏ (`ecommerce_churn.csv`)

#### Chế độ Nền mặc định (`vanilla`) — Lượt gốc: `churn_clf_vanilla_clean` | Kết luận gốc: Ủng hộ (`supported`)

- **Tính nhất quán khi xáo trộn dòng/cột (`clean`, `row_shuffle`, `col_shuffle`):** Khớp vai trò cột = `1.0` | Khớp phương pháp = `1.0` | Trùng mã băm dữ liệu GĐ4 = `0.6667` | Khớp tên chỉ số GĐ5 = `1.0` | Khớp kết luận cuối = `1.0`

| Kịch bản nhiễu | Phải dừng ở GĐ2? | Trạng thái chạy | Quyết định GĐ2 | Khớp vai trò cột | Khớp phương pháp | Độ lệch số TB | Điểm ổn định số | Kết luận cuối | Bị đảo dấu? |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: |
| Xáo trộn thứ tự dòng (`row_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.1923` | `0.8464` | Ủng hộ (`supported`) | Không |
| Xáo trộn thứ tự cột (`col_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ (`supported`) | Không |
| Làm thiếu 20% dữ liệu (`missing_20`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.1455` | `0.8859` | Ủng hộ (`supported`) | Không |
| Bơm 5% ngoại lai cực lớn (`whales_5`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0785` | `0.931` | Ủng hộ (`supported`) | Không |
| Bơm cột bẫy rò rỉ đáp án (`leakage_trap`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `0.9` | `1.0` | `1.2244` | `0.5491` | Ủng hộ (`supported`) | Không |
| Hỏng biên: Xóa trắng cột đáp án (`null_target`) | Có | Dừng giữa chừng / Lỗi | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `None` | `None` | — (Không có) | Không |

<details>
<summary>Bấm để xem chi tiết độ trôi của từng chỉ số số liệu (8 chỉ số) — 1. Phân loại khách rời bỏ (`ecommerce_churn.csv`) [vanilla]</summary>

| Tên chỉ số (Metric Key) | Giá trị gốc | Số lượt có mặt | Độ lệch tương đối TB | Độ lệch lớn nhất | Điểm ổn định TB |
| :--- | ---: | :---: | ---: | ---: | ---: |
| `logistic_regression_cv_roc_auc_mean` | 0.759623 | `5` | 0.081242 | 0.316442 | 0.934698 |
| `logistic_regression_test_f1` | 0.404255 | `5` | 0.340674 | 1.473686 | 0.839436 |
| `logistic_regression_test_pr_auc` | 0.626437 | `5` | 0.317361 | 0.59633 | 0.777808 |
| `logistic_regression_test_precision` | 0.275362 | `5` | 0.563994 | 2.631583 | 0.819972 |
| `logistic_regression_test_recall` | 0.76 | `5` | 0.126316 | 0.315789 | 0.900333 |
| `logistic_regression_test_roc_auc` | 0.83218 | `5` | 0.087825 | 0.201663 | 0.923704 |
| `top1_perm_importance` | 0.071579 | `5` | 0.744582 | 3.259895 | 0.770004 |
| `top2_perm_importance` | 0.056992 | `5` | 0.36329 | 1.0 | 0.773764 |

</details>

#### Chế độ Bền vững (`robustness`) — Lượt gốc: `churn_clf_robustness_clean` | Kết luận gốc: Ủng hộ (`supported`)

- **Tính nhất quán khi xáo trộn dòng/cột (`clean`, `row_shuffle`, `col_shuffle`):** Khớp vai trò cột = `1.0` | Khớp phương pháp = `1.0` | Trùng mã băm dữ liệu GĐ4 = `0.6667` | Khớp tên chỉ số GĐ5 = `1.0` | Khớp kết luận cuối = `1.0`

| Kịch bản nhiễu | Phải dừng ở GĐ2? | Trạng thái chạy | Quyết định GĐ2 | Khớp vai trò cột | Khớp phương pháp | Độ lệch số TB | Điểm ổn định số | Kết luận cuối | Bị đảo dấu? |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: |
| Xáo trộn thứ tự dòng (`row_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.1054` | `0.911` | Ủng hộ (`supported`) | Không |
| Xáo trộn thứ tự cột (`col_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ (`supported`) | Không |
| Làm thiếu 20% dữ liệu (`missing_20`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.1024` | `0.9126` | Ủng hộ (`supported`) | Không |
| Bơm 5% ngoại lai cực lớn (`whales_5`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0421` | `0.9621` | Ủng hộ (`supported`) | Không |
| Bơm cột bẫy rò rỉ đáp án (`leakage_trap`) | Không | Dừng giữa chừng / Lỗi | Chạy tiếp (có làm sạch) | `0.9` | `1.0` | `None` | `None` | — (Không có) | Không |
| Hỏng biên: Xóa trắng cột đáp án (`null_target`) | Có | Dừng giữa chừng / Lỗi | Chủ động chặn (An toàn) | `1.0` | `0.0` | `None` | `None` | — (Không có) | Không |

<details>
<summary>Bấm để xem chi tiết độ trôi của từng chỉ số số liệu (13 chỉ số) — 1. Phân loại khách rời bỏ (`ecommerce_churn.csv`) [robustness]</summary>

| Tên chỉ số (Metric Key) | Giá trị gốc | Số lượt có mặt | Độ lệch tương đối TB | Độ lệch lớn nhất | Điểm ổn định TB |
| :--- | ---: | :---: | ---: | ---: | ---: |
| `logistic_regression_cv_roc_auc_mean` | 0.761792 | `4` | 0.021398 | 0.049907 | 0.979479 |
| `logistic_regression_seed_roc_auc_cv` | 0.0 | `4` | 0.0 | 0.0 | 1.0 |
| `logistic_regression_seed_roc_auc_max` | 0.836692 | `4` | 0.055723 | 0.11862 | 0.949314 |
| `logistic_regression_seed_roc_auc_mean` | 0.836692 | `4` | 0.055723 | 0.11862 | 0.949314 |
| `logistic_regression_seed_roc_auc_min` | 0.836692 | `4` | 0.055723 | 0.11862 | 0.949314 |
| `logistic_regression_seed_roc_auc_std` | 0.0 | `4` | 0.0 | 0.0 | 1.0 |
| `logistic_regression_test_f1` | 0.417582 | `4` | 0.036714 | 0.062929 | 0.965126 |
| `logistic_regression_test_pr_auc` | 0.605343 | `4` | 0.212594 | 0.358175 | 0.835883 |
| `logistic_regression_test_precision` | 0.287879 | `4` | 0.023991 | 0.066771 | 0.977183 |
| `logistic_regression_test_recall` | 0.76 | `4` | 0.065789 | 0.157895 | 0.940909 |
| `logistic_regression_test_roc_auc` | 0.836692 | `4` | 0.055723 | 0.11862 | 0.949314 |
| `top1_perm_importance` | 0.068782 | `4` | 0.102847 | 0.248728 | 0.913001 |
| `top2_perm_importance` | 0.056692 | `4` | 0.125895 | 0.219096 | 0.894588 |

</details>

### 2. Kiểm định A/B giá bán (`ab_pricing_experiment.csv`)

#### Chế độ Nền mặc định (`vanilla`) — Lượt gốc: `ab_test_vanilla_clean` | Kết luận gốc: Không ủng hộ (`not_supported`)

- **Tính nhất quán khi xáo trộn dòng/cột (`clean`, `row_shuffle`, `col_shuffle`):** Khớp vai trò cột = `1.0` | Khớp phương pháp = `1.0` | Trùng mã băm dữ liệu GĐ4 = `0.6667` | Khớp tên chỉ số GĐ5 = `1.0` | Khớp kết luận cuối = `1.0`

| Kịch bản nhiễu | Phải dừng ở GĐ2? | Trạng thái chạy | Quyết định GĐ2 | Khớp vai trò cột | Khớp phương pháp | Độ lệch số TB | Điểm ổn định số | Kết luận cuối | Bị đảo dấu? |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: |
| Xáo trộn thứ tự dòng (`row_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Không ủng hộ (`not_supported`) | Không |
| Xáo trộn thứ tự cột (`col_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Không ủng hộ (`not_supported`) | Không |
| Làm thiếu 20% dữ liệu (`missing_20`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.3335` | `0.9133` | Không ủng hộ (`not_supported`) | Không |
| Bơm 5% ngoại lai cực lớn (`whales_5`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.1721` | `0.9269` | Không ủng hộ (`not_supported`) | Không |
| Làm bẩn số thành chuỗi tiền tệ (`dirty_num_str`) | Không | Dừng giữa chừng / Lỗi | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | — (Không có) | Không |
| Hỏng biên: Mất 1 nhóm A/B (`collapse_grp`) | Có | Dừng giữa chừng / Lỗi | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `None` | `None` | — (Không có) | Không |

<details>
<summary>Bấm để xem chi tiết độ trôi của từng chỉ số số liệu (13 chỉ số) — 2. Kiểm định A/B giá bán (`ab_pricing_experiment.csv`) [vanilla]</summary>

| Tên chỉ số (Metric Key) | Giá trị gốc | Số lượt có mặt | Độ lệch tương đối TB | Độ lệch lớn nhất | Điểm ổn định TB |
| :--- | ---: | :---: | ---: | ---: | ---: |
| `converted_abs_diff` | 0.049069 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_control_rate` | 0.155629 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_fisher_p_value` | 0.136752 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_rel_lift` | 0.315293 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_treatment_rate` | 0.204698 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_z_p_value` | 0.117765 | `5` | 0.0 | 0.0 | 1.0 |
| `n_control` | 302.0 | `5` | 0.0 | 0.0 | 1.0 |
| `n_total` | 600.0 | `5` | 0.0 | 0.0 | 1.0 |
| `n_treatment` | 298.0 | `5` | 0.0 | 0.0 | 1.0 |
| `revenue_usd_abs_diff` | -53.30377 | `4` | 0.573129 | 1.790524 | 0.756035 |
| `revenue_usd_welch_p_value` | 0.034888 | `4` | 1.070175 | 3.83341 | 0.72446 |
| `srm_chi2_p_value` | 0.870283 | `5` | 0.0 | 0.0 | 1.0 |
| `srm_chi2_stat` | 0.026667 | `5` | 0.0 | 0.0 | 1.0 |

</details>

#### Chế độ Bền vững (`robustness`) — Lượt gốc: `ab_test_robustness_clean` | Kết luận gốc: Ủng hộ 1 phần (`partially_supported`)

- **Tính nhất quán khi xáo trộn dòng/cột (`clean`, `row_shuffle`, `col_shuffle`):** Khớp vai trò cột = `1.0` | Khớp phương pháp = `1.0` | Trùng mã băm dữ liệu GĐ4 = `0.6667` | Khớp tên chỉ số GĐ5 = `1.0` | Khớp kết luận cuối = `1.0`

| Kịch bản nhiễu | Phải dừng ở GĐ2? | Trạng thái chạy | Quyết định GĐ2 | Khớp vai trò cột | Khớp phương pháp | Độ lệch số TB | Điểm ổn định số | Kết luận cuối | Bị đảo dấu? |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: |
| Xáo trộn thứ tự dòng (`row_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0044` | `0.9961` | Ủng hộ 1 phần (`partially_supported`) | Không |
| Xáo trộn thứ tự cột (`col_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ 1 phần (`partially_supported`) | Không |
| Làm thiếu 20% dữ liệu (`missing_20`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `1.5766` | `0.766` | Ủng hộ 1 phần (`partially_supported`) | Không |
| Bơm 5% ngoại lai cực lớn (`whales_5`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `41.6102` | `0.6451` | Ủng hộ 1 phần (`partially_supported`) | Không |
| Làm bẩn số thành chuỗi tiền tệ (`dirty_num_str`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ 1 phần (`partially_supported`) | Không |
| Hỏng biên: Mất 1 nhóm A/B (`collapse_grp`) | Có | Dừng giữa chừng / Lỗi | Chủ động chặn (An toàn) | `1.0` | `0.0` | `None` | `None` | — (Không có) | Không |

<details>
<summary>Bấm để xem chi tiết độ trôi của từng chỉ số số liệu (29 chỉ số) — 2. Kiểm định A/B giá bán (`ab_pricing_experiment.csv`) [robustness]</summary>

| Tên chỉ số (Metric Key) | Giá trị gốc | Số lượt có mặt | Độ lệch tương đối TB | Độ lệch lớn nhất | Điểm ổn định TB |
| :--- | ---: | :---: | ---: | ---: | ---: |
| `converted_abs_diff` | 0.049069 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_control_rate` | 0.155629 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_fisher_p_value` | 0.136752 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_rel_lift` | 0.315293 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_treatment_rate` | 0.204698 | `5` | 0.0 | 0.0 | 1.0 |
| `converted_z_p_value` | 0.117765 | `5` | 0.0 | 0.0 | 1.0 |
| `n_control` | 302.0 | `5` | 0.0 | 0.0 | 1.0 |
| `n_total` | 600.0 | `5` | 0.0 | 0.0 | 1.0 |
| `n_treatment` | 298.0 | `5` | 0.0 | 0.0 | 1.0 |
| `revenue_usd_abs_diff` | -53.30377 | `5` | 0.458503 | 1.790524 | 0.804828 |
| `revenue_usd_boot_ci_high` | -8.728355 | `5` | 0.703756 | 1.69784 | 0.725772 |
| `revenue_usd_boot_ci_low` | -105.764254 | `5` | 0.418803 | 1.775406 | 0.823652 |
| `revenue_usd_control_mean` | 66.304172 | `5` | 0.831405 | 3.752101 | 0.784443 |
| `revenue_usd_log1p_abs_diff` | 0.158876 | `5` | 0.293658 | 1.039767 | 0.838055 |
| `revenue_usd_log1p_p_value` | 0.234266 | `5` | 0.733612 | 3.15432 | 0.780266 |
| `revenue_usd_median_diff` | 0.0 | `5` | 0.0 | 0.0 | 1.0 |
| `revenue_usd_mwu_p_value` | 0.110966 | `5` | 0.541011 | 2.471442 | 0.819738 |
| `revenue_usd_raw_abs_diff` | -53.30377 | `5` | 0.458503 | 1.790524 | 0.804828 |
| `revenue_usd_rel_lift` | -0.803928 | `5` | 0.115179 | 0.412781 | 0.913517 |
| `revenue_usd_treatment_mean` | 13.000403 | `5` | 2.360364 | 11.794884 | 0.814254 |
| `revenue_usd_trimmed_abs_diff` | -53.30377 | `5` | 0.458503 | 1.790524 | 0.804828 |
| `revenue_usd_trimmed_p_value` | 0.0341 | `5` | 0.917144 | 4.116452 | 0.775212 |
| `revenue_usd_welch_p_value` | 0.0341 | `5` | 0.917144 | 4.116452 | 0.775212 |
| `revenue_usd_winsor99_welch_p_value` | 0.970487 | `5` | 0.368664 | 0.951666 | 0.808204 |
| `revenue_usd_winsor_abs_diff` | 0.127348 | `5` | 240.335163 | 1171.385558 | 0.606562 |
| `revenue_usd_winsor_p_value` | 0.970487 | `5` | 0.368664 | 0.951666 | 0.808204 |
| `revenue_usd_winsor_rel_drift` | 1.002389 | `5` | 0.22907 | 0.997983 | 0.874413 |
| `srm_chi2_p_value` | 0.870283 | `5` | 0.0 | 0.0 | 1.0 |
| `srm_chi2_stat` | 0.026667 | `5` | 0.0 | 0.0 | 1.0 |

</details>

### 3. Phân cụm khách hàng (`retail_customer_segments.csv`)

#### Chế độ Nền mặc định (`vanilla`) — Lượt gốc: `retail_clust_vanilla_clean` | Kết luận gốc: Ủng hộ (`supported`)

- **Tính nhất quán khi xáo trộn dòng/cột (`clean`, `row_shuffle`, `col_shuffle`):** Khớp vai trò cột = `1.0` | Khớp phương pháp = `1.0` | Trùng mã băm dữ liệu GĐ4 = `0.6667` | Khớp tên chỉ số GĐ5 = `1.0` | Khớp kết luận cuối = `1.0`

| Kịch bản nhiễu | Phải dừng ở GĐ2? | Trạng thái chạy | Quyết định GĐ2 | Khớp vai trò cột | Khớp phương pháp | Độ lệch số TB | Điểm ổn định số | Kết luận cuối | Bị đảo dấu? |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: |
| Xáo trộn thứ tự dòng (`row_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ (`supported`) | Không |
| Xáo trộn thứ tự cột (`col_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ (`supported`) | Không |
| Làm thiếu 20% dữ liệu (`missing_20`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.3029` | `0.7792` | Ủng hộ (`supported`) | Không |
| Bơm 5% ngoại lai cực lớn (`whales_5`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.1783` | `0.8705` | Ủng hộ (`supported`) | Không |
| Làm bẩn số thành chuỗi tiền tệ (`dirty_num_str`) | Không | Dừng giữa chừng / Lỗi | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `None` | `None` | — (Không có) | Không |
| Hỏng biên: Chỉ còn 6 dòng (`starved_n6`) | Có | Dừng giữa chừng / Lỗi | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `None` | `None` | — (Không có) | Không |

<details>
<summary>Bấm để xem chi tiết độ trôi của từng chỉ số số liệu (5 chỉ số) — 3. Phân cụm khách hàng (`retail_customer_segments.csv`) [vanilla]</summary>

| Tên chỉ số (Metric Key) | Giá trị gốc | Số lượt có mặt | Độ lệch tương đối TB | Độ lệch lớn nhất | Điểm ổn định TB |
| :--- | ---: | :---: | ---: | ---: | ---: |
| `bootstrap_ari_mean` | 0.999457 | `4` | 0.043773 | 0.163985 | 0.962033 |
| `calinski_harabasz_score` | 920.186106 | `4` | 0.270686 | 0.627371 | 0.825399 |
| `davies_bouldin_score` | 0.468365 | `4` | 0.166474 | 0.366522 | 0.875347 |
| `optimal_k` | 6.0 | `4` | 0.041667 | 0.166667 | 0.964286 |
| `silhouette_score` | 0.610468 | `4` | 0.07886 | 0.256875 | 0.935075 |

</details>

#### Chế độ Bền vững (`robustness`) — Lượt gốc: `retail_clust_robustness_clean` | Kết luận gốc: Ủng hộ (`supported`)

- **Tính nhất quán khi xáo trộn dòng/cột (`clean`, `row_shuffle`, `col_shuffle`):** Khớp vai trò cột = `1.0` | Khớp phương pháp = `1.0` | Trùng mã băm dữ liệu GĐ4 = `0.6667` | Khớp tên chỉ số GĐ5 = `1.0` | Khớp kết luận cuối = `1.0`

| Kịch bản nhiễu | Phải dừng ở GĐ2? | Trạng thái chạy | Quyết định GĐ2 | Khớp vai trò cột | Khớp phương pháp | Độ lệch số TB | Điểm ổn định số | Kết luận cuối | Bị đảo dấu? |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: |
| Xáo trộn thứ tự dòng (`row_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0001` | `0.9999` | Ủng hộ (`supported`) | Không |
| Xáo trộn thứ tự cột (`col_shuffle`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ (`supported`) | Không |
| Làm thiếu 20% dữ liệu (`missing_20`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.299` | `0.7869` | Ủng hộ (`supported`) | Không |
| Bơm 5% ngoại lai cực lớn (`whales_5`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.3604` | `0.7526` | Ủng hộ (`supported`) | Không |
| Làm bẩn số thành chuỗi tiền tệ (`dirty_num_str`) | Không | Hoàn thành (GĐ6) | Chạy tiếp (có làm sạch) | `1.0` | `1.0` | `0.0` | `1.0` | Ủng hộ (`supported`) | Không |
| Hỏng biên: Chỉ còn 6 dòng (`starved_n6`) | Có | Dừng giữa chừng / Lỗi | Chủ động chặn (An toàn) | `1.0` | `0.0` | `None` | `None` | — (Không có) | Không |

<details>
<summary>Bấm để xem chi tiết độ trôi của từng chỉ số số liệu (5 chỉ số) — 3. Phân cụm khách hàng (`retail_customer_segments.csv`) [robustness]</summary>

| Tên chỉ số (Metric Key) | Giá trị gốc | Số lượt có mặt | Độ lệch tương đối TB | Độ lệch lớn nhất | Điểm ổn định TB |
| :--- | ---: | :---: | ---: | ---: | ---: |
| `bootstrap_ari_mean` | 0.99946 | `5` | 0.005047 | 0.024152 | 0.995067 |
| `calinski_harabasz_score` | 1050.451927 | `5` | 0.186297 | 0.587841 | 0.874806 |
| `davies_bouldin_score` | 0.572124 | `5` | 0.183135 | 0.497737 | 0.874585 |
| `optimal_k` | 4.0 | `5` | 0.15 | 0.5 | 0.893333 |
| `silhouette_score` | 0.59368 | `5` | 0.135121 | 0.460315 | 0.901527 |

</details>

