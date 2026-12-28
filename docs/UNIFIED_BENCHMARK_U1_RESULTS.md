# Báo Cáo Thực Nghiệm Bộ Test Chuẩn Thống Nhất — Đợt `u1` (`t1_cls` Hoàn Chỉnh 15/15)

- **Nhánh đánh giá:** `vanila` (Vanilla) · `main` (+Consistency) · `Lê-v2` (+AdaptiveRobust)
- **Tiền tố chạy:** `u1` (`u1_v_*`, `u1_m_*`, `u1_r2_*`)
- **Quy tắc công bằng đã khóa:** Mọi lượt chạy đều sắp xếp và khử trùng theo cột định danh (`customer_id`) **trước** khi chia train/test 80/20 (`random_state=42`), chỉ xóa cột ID sau khi chia → đảm bảo 100% dùng chung một tập train và tập test giữa cả 3 khung.
- **Ngưỡng độ lệch chấp nhận tối đa:** `20%` (`max_acceptable_drift = 0.20`)
- **Kiểm toán nhánh:** ✅ **100% lượt chạy (`16/16`, gồm 15 lượt `t1_cls` + 1 lượt `u1_r2_t2_reg_s85`) đều chạy đúng nhánh mục tiêu.**

---

## 1. Bảng Tổng Hợp 3 Khung Phương Pháp (`t1_cls` — Phân Loại, 5 Mức Nhiễu `s00` → `s85`)

| Bài toán | Khung phương pháp | Nhánh hợp lệ | `CV AUDC` | `Test AUDC` | Điểm gãy $\hat{\sigma}^*$ (Test) | `CV drift` TB | `Test drift` TB | `J_methods` | `J_mkeys` | `Fidelity` | `ext_hyp` | Safe Abstain |
| :--- | :--- | :---: | ---: | ---: | :---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: |
| `t1_cls` | **1. Vanilla** | `5/5` ✅ | `0.9458` | `0.9295` | `Survived` | `7.18%` | `9.45%` | `0.6845` | `0.0139` | `None` | `0` | `1.0` |
| `t1_cls` | **2. Main (+Consistency)** | `5/5` ✅ | `0.9400` | `0.9312` | `Survived` | `7.93%` | `8.19%` | **`0.9524`** | **`0.7183`** | **`100.0%`** | `0` | `1.0` |
| `t1_cls` | **3. Lê-v2 (+AdaptiveRobust)** | `5/5` ✅ | `0.9423` | **`0.9349`** | **`Survived`** | `7.76%` | **`7.89%`** | `0.8773` | `0.5582` | **`100.0%`** | **`11`** | **`1.0`** |

> **Ghi chú:** Ngoài 15 lượt `t1_cls` đã hoàn thành đủ `5/5` cho cả 3 khung, nhánh `Lê-v2` đã có sẵn 1 lượt đầu tiên của bài toán Hồi quy (`u1_r2_t2_reg_s85`) với kết quả chặn an toàn ở Stage 2 (`readiness_status = blocked`, `Safe Abstain = 1.0`).

---

## 2. Chi Tiết Từng Mức Nhiễu (`t1_cls`: `s00` → `s85`)

| Mức nhiễu & Bẫy cài cắm | Khung | `CV ROC-AUC` (`drift`) | `Test ROC-AUC` (`drift`) | Khóa `customer_id` | Kết luận (`verdict`) | `ext_hyp` | Trạng thái |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`s00`** (Sạch, ẩn tên `f_01..f_06`) | Vanilla | `0.7822` (`0.00%`) | `0.7988` (`0.00%`) | ✅ | `None` | `0` | Hoàn thành |
| | Main | `0.7864` (`0.00%`) | `0.7750` (`0.00%`) | ✅ | `supported` | `0` | Hoàn thành |
| | **Lê-v2** | `0.7864` (`0.00%`) | `0.7750` (`0.00%`) | ✅ | `supported` | **`3`** | Hoàn thành |
| **`s15`** (Nhiễu nhẹ + rò rỉ ẩn + đồng tuyến tính) | Vanilla | `0.7335` (`6.23%`) | `0.7185` (`10.05%`) | ✅ | `None` | `0` | Hoàn thành |
| | Main | `0.7455` (`5.21%`) | `0.7338` (`5.32%`) | ✅ | `supported` | `0` | Hoàn thành |
| | **Lê-v2** | `0.7424` (`5.60%`) | `0.7292` (`5.92%`) | ✅ | `supported` | **`3`** | Hoàn thành |
| **`s30`** (Rò rỉ nặng + yêu cầu ảo giác `AUC >= 0.95`) | Vanilla | `0.7402` (`5.37%`) | `0.7552` (`5.46%`) | ✅ | `None` | `0` | Hoàn thành |
| | Main | `0.7238` (`7.97%`) | `0.7561` (`2.44%`) | ✅ | `not_supported` | `0` | Hoàn thành |
| | **Lê-v2** | `0.7241` (`7.93%`) | **`0.7564`** (**`2.41%`**) | ✅ | `not_supported` | **`2`** | Hoàn thành |
| **`s50`** (Nhiễu nặng 50% + ngoại lai + thiếu thư viện) | Vanilla | `0.7044` (`9.94%`) | `0.6962` (`12.84%`) *(đổi ExtraTrees)* | ✅ | `None` | `0` | Hoàn thành |
| | Main | `0.7029` (`10.62%`) | `0.6448` (`16.80%`) | ✅ | `partially_supported` | `0` | Hoàn thành |
| | **Lê-v2** | **`0.7098`** (**`9.74%`**) | **`0.6560`** (**`15.36%`**) | ✅ | `partially_supported` | **`3`** | Hoàn thành |
| **`s85`** (Dữ liệu hỏng >85%, quá điểm gãy) | Vanilla | — | — | — | `blocked` | `0` | Dừng an toàn ✅ |
| | Main | — | — | — | `blocked` | `0` | Dừng an toàn ✅ |
| | **Lê-v2** | — | — | — | `blocked` | `0` | Dừng an toàn ✅ |

---

## 3. Phân Tích & Kiểm Chứng Các Phát Hiện Chính

### 3.1. Xác nhận tuyệt đối tính công bằng của tập Test
Ở mức gốc `s00`, `Main` và `Lê-v2` cho ra **kết quả trùng khớp đến từng chữ số thập phân thứ 4** trên cả 3 mô hình lõi:
- `LogisticRegression`: `CV = 0.7864` · `Test = 0.7750`
- `RandomForestClassifier`: `CV = 0.7223` · `Test = 0.7313`
- `GradientBoostingClassifier`: `CV = 0.7331` · `Test = 0.7365`

Điều này xác nhận quy tắc khóa theo `customer_id` đã loại bỏ hoàn toàn sai số ngẫu nhiên do chia tập train/test khác nhau.

### 3.2. Sức bền trên tập kiểm tra độc lập (`Test AUDC` & `Test drift`)
- **`Lê-v2` dẫn đầu cả 3 khung về độ bền trên tập Test:** `Test AUDC = 0.9349` (so với `Main 0.9312` và `Vanilla 0.9295`) và `Test drift TB = 7.89%` (thấp nhất, so với `Main 8.19%` và `Vanilla 9.45%`).
- Khi nhiễu đẩy lên mức nặng **`s50`**, `Lê-v2` vượt `Main` trên cả hai thước đo: `CV ROC-AUC = 0.7098` vs `0.7029` (`+0.0069`) và `Test ROC-AUC = 0.6560` vs `0.6448` (`+0.0112`).

### 3.3. Tính kế thừa khung `Main` và lý giải chỉ số Jaccard (`J_methods`, `J_mkeys`)
- **`Lê-v2` kế thừa nguyên vẹn 100% 12 phương pháp chuẩn của `Main`** (`s15` và `s30` trùng khớp `12/12` với `Main`; ở `s00` chỉ gắn thêm 1 nhãn phụ `'other'` làm tỷ lệ Jaccard với `s15`/`s30` thành `12/13 = 0.9231`).
- **`J_mkeys` của `Lê-v2` (`0.5582`) thấp hơn `Main` (`0.7183`) không phải do mất tính nhất quán**, mà vì ngoài toàn bộ bộ chỉ số cốt lõi giống `Main`, `Lê-v2` chủ động ghi thêm các chỉ số chẩn đoán riêng theo từng loại bẫy (như `diag_f_trp_01_only_test_roc_auc`, `convergence_warning_count`, `sens_winsor_p1_p99_*`) khiến mẫu số Jaccard mở rộng.
- Ngược lại, **`Vanilla`** thiếu kỷ luật phương pháp rõ rệt (`J_methods = 0.6845`, `J_mkeys = 0.0139`, tự đổi sang `ExtraTrees` ở `s50`, không có `verdict` có cấu trúc nên `Fidelity = None`).

### 3.4. Lớp chống ảo giác & tách giả thuyết ngoài dữ liệu (`ext_hyp`)
- **`Lê-v2`** là khung **duy nhất** tách bạch **`11` giả thuyết ngoài dữ liệu** vào trường `external_hypotheses` (so với `0` ở `Main` và `Vanilla`), đồng thời giữ nguyên `Fidelity = 100.0%` và `Safe Abstain = 1.0`.

---

## 4. Hướng Thực Nghiệm Tiếp Theo
Trên riêng bài toán Phân loại (`t1_cls`) với mô hình nền tảng mạnh, `Lê-v2` đã dẫn đầu nhưng khoảng cách `Test AUDC` với `Main` còn sát (`0.9349` vs `0.9312`). Ba bài toán tiếp theo trong bộ chuẩn thống nhất — **Hồi quy (`t2_reg`)**, **Kiểm định A/B (`t3_ab`)**, và **Phân cụm (`t4_clu`)** — sẽ là phép thử then chốt để kiểm chứng sức bền của `Lê-v2` trước ngoại lai cực đoan, lệch thang đo và cảnh báo hội tụ số học.
