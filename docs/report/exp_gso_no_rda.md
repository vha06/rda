# Báo Cáo Phân Tích Dữ Liệu Tổng Mức Bán Lẻ Hàng Hóa và Doanh Thu Dịch Vụ Tiêu Dùng (Tổng Cục Thống Kê — GSO)

**Phạm vi dữ liệu:**
- **Tập dữ liệu 1 (`PL.V08.01.xlsx`):** Tổng mức bán lẻ hàng hóa và doanh thu dịch vụ tiêu dùng theo giá hiện hành phân theo địa phương (giai đoạn `2020 – Sơ bộ 2025`, 41 dòng dữ liệu gồm 1 dòng cả nước, 6 vùng kinh tế và 34 tỉnh/thành phố theo phân chia hành chính sau sáp nhập).
- **Tập dữ liệu 2 (`V08.01.xlsx`):** Tổng mức bán lẻ hàng hóa và doanh thu dịch vụ tiêu dùng theo giá hiện hành phân theo ngành kinh doanh chia theo Giá trị (`Tỷ đồng`) và Cơ cấu (`%`) (giai đoạn `1990 – Sơ bộ 2025`, 72 dòng dữ liệu chia thành 2 khối 36 năm).

**Lưu ý phương pháp luận chung:**
1. **Đơn vị và giá tính:** Cả hai tập dữ liệu đều được thống kê theo **giá hiện hành (nominal prices)**. File `PL.V08.01.xlsx` không ghi trực tiếp đơn vị đo trên tiêu đề bảng, nhưng đối chiếu chéo từng năm với dòng `Tổng số` (khối `Giá trị (Tỷ đồng)`) của `V08.01.xlsx` giai đoạn 2020–2025 cho kết quả khớp tuyệt đối 5/6 năm (năm 2022 lệch đúng `0,1` tỷ đồng do làm tròn: `5.354.351,0` so với `5.354.351,1`), xác nhận chắc chắn đơn vị của `PL.V08.01.xlsx` là **tỷ đồng**.
2. **Số liệu sơ bộ:** Cột/dòng `Sơ bộ 2025` là ước tính sơ bộ, có thể được Tổng cục Thống kê hiệu chỉnh khi công bố số chính thức.
3. **Truy xuất nguồn và tái lập:**
   - SHA-256 `PL.V08.01.xlsx`: `226f6666275b90d9c5de6d0c5a274a17cdca431f87aca4406b6c1c7e491d8a8e`
   - SHA-256 `V08.01.xlsx`: `80d562fc4387db4a8713f52deb46a5909ff15e62adb188de8cda546d280383c4`
   - Mọi thuật toán ngẫu nhiên (K-Means, Isolation Forest) đều cố định `random_state=42`.

---

## PHẦN I. PHÂN TÍCH TẬP DỮ LIỆU 1 — `PL.V08.01.xlsx` (PHÂN THEO ĐỊA PHƯƠNG, 2020–2025)

### Câu hỏi 1: Nếu muốn tính tổng doanh thu của các tỉnh thuộc Đông Nam Bộ thì có thể cộng tất cả các dòng trong bảng không?

#### Kết luận trực tiếp
**KHÔNG THỂ cộng tất cả các dòng trong bảng**, và cũng **KHÔNG THỂ cộng toàn bộ 4 dòng thuộc khối Đông Nam Bộ**. Việc cộng gộp trực tiếp sẽ dẫn đến **sai số trùng lặp nghiêm trọng (double-counting hoặc triple-counting)** do bảng dữ liệu trộn lẫn **3 cấp bậc phân cấp (hierarchy)** trong cùng một cột địa phương mà không có bất kỳ dấu hiệu định dạng nào để phân tách.

#### 1. Cấu trúc phân cấp ẩn trong `PL.V08.01.xlsx`
Kiểm tra trực tiếp mã XML của sheet `PL.V08.01` cho thấy 41 dòng dữ liệu (từ dòng 4 đến dòng 44) có **định dạng hiển thị hoàn toàn giống hệt nhau** ở cột A (`font bold=True, size=11, indent=0`, không có khoảng trắng thụt lề), nhưng thực chất gồm 3 cấp bậc lồng nhau:
- **Cấp 0 (Quốc gia):** 1 dòng (`CẢ NƯỚC`, dòng 4).
- **Cấp 1 (Vùng kinh tế):** 6 dòng (`Đồng bằng sông Hồng` — dòng 5; `Trung du và miền núi phía Bắc` — dòng 12; `Bắc Trung Bộ` — dòng 22; `Duyên hải Nam Trung Bộ và Tây Nguyên` — dòng 28; `Đông Nam Bộ` — dòng 35; `Đồng bằng sông Cửu Long` — dòng 39).
- **Cấp 2 (Tỉnh/Thành phố):** 34 dòng lá (leaf rows). Riêng vùng **Đông Nam Bộ** gồm 3 đơn vị hành chính cấp tỉnh: `Tây Ninh` (dòng 36), `Đồng Nai` (dòng 37), và `TP. Hồ Chí Minh` (dòng 38).

#### 2. Kiểm định đối chiếu cộng dồn (Additive Reconciliation Audit)
Kiểm định toàn bộ 6 năm (2020–Sơ bộ 2025) chứng minh mối quan hệ cộng gộp chặt chẽ:
- Tổng 6 dòng Vùng = dòng `CẢ NƯỚC` với sai số tuyệt đối **`0,0` tỷ đồng** ở cả 6 năm.
- Tổng 34 dòng Tỉnh = dòng `CẢ NƯỚC` với sai số `0,0` tỷ đồng ở 5/6 năm; riêng năm 2023 lệch `-0,1` tỷ đồng (`5.913.743,6` so với `5.913.743,7`), bắt nguồn từ làm tròn thập phân của vùng `Trung du và miền núi phía Bắc` (`397.517,7` so với `397.517,8`).
- Riêng **Đông Nam Bộ**: Tổng 3 tỉnh (`Tây Ninh + Đồng Nai + TP. Hồ Chí Minh`) bằng **chính xác tuyệt đối `0,0` tỷ đồng** với dòng `Đông Nam Bộ` (dòng 35) trên cả 6 năm.

#### 3. Định lượng sai số của các cách cộng sai so với cách tính đúng

| Năm | Tây Ninh | Đồng Nai | TP. Hồ Chí Minh | **Tổng đúng ĐNB (3 tỉnh = Dòng 35)** | Tỷ trọng ĐNB / Cả nước | Sai (Cách A: Cộng 4 dòng khối ĐNB — lặp 2×) | Sai (Cách B: Cộng cả 41 dòng bảng — lặp 3× Cả nước) | Tỷ lệ Cách B / ĐNB đúng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **2020** | 163.983,3 | 224.433,6 | 1.266.396,0 | **1.654.812,9** | 34,14% | 3.309.625,8 | 14.542.935,9 | 8,79× |
| **2021** | 144.666,9 | 216.461,0 | 931.957,5 | **1.293.085,4** | 29,34% | 2.586.170,8 | 13.223.437,2 | 10,23× |
| **2022** | 169.840,3 | 275.427,3 | 1.120.929,1 | **1.566.196,7** | 29,25% | 3.132.393,4 | 16.063.053,0 | 10,26× |
| **2023** | 181.691,4 | 287.322,7 | 1.313.219,3 | **1.782.233,4** | 30,14% | 3.564.466,8 | 17.741.231,0 | 9,95× |
| **2024** | 193.534,8 | 324.007,4 | 1.437.238,3 | **1.954.780,5** | 30,24% | 3.909.561,0 | 19.390.286,7 | 9,92× |
| **Sơ bộ 2025** | 211.775,2 | 359.674,8 | 1.585.693,1 | **2.157.143,1** | 30,37% | 4.314.286,2 | 21.308.953,5 | 9,88× |
| **Lũy kế 6 năm** | **1.065.491,9** | **1.687.326,8** | **7.655.433,3** | **10.408.252,0** | **30,53%** | **20.816.504,0** | **102.269.897,3** | **9,83×** |

*(Đơn vị: tỷ đồng theo giá hiện hành. Tổng `CẢ NƯỚC` lũy kế 6 năm là `34.089.965,8` tỷ đồng.)*

- **Nếu cộng tất cả 41 dòng trong bảng (Cách B):** Kết quả bằng đúng **3,00 lần tổng cả nước** (do cộng 1 lần `CẢ NƯỚC` + 1 lần 6 Vùng + 1 lần 34 Tỉnh), và lớn gấp **8,79× đến 10,26×** (trung bình lũy kế **9,83×**) tổng doanh thu thực tế của Đông Nam Bộ.
- **Nếu lọc khối Đông Nam Bộ rồi cộng cả 4 dòng (Cách A — gồm dòng tổng `Đông Nam Bộ` và 3 tỉnh):** Kết quả bị **nhân đôi chính xác (+100%)** do tính trùng dòng tổng vùng (`4.314.286,2` thay vì `2.157.143,1` tỷ đồng năm 2025).
- **Cách tính đúng:** Chỉ lọc và cộng **3 dòng cấp tỉnh thuộc Đông Nam Bộ** (`Tây Ninh`, `Đồng Nai`, `TP. Hồ Chí Minh`), hoặc đọc trực tiếp dòng tổng cấp vùng `Đông Nam Bộ` (dòng 35) sau khi đã kiểm tra đối chiếu bằng `0,0`. Ngoài ra, lưu ý cơ cấu nội vùng rất tập trung: năm 2025, `TP. Hồ Chí Minh` chiếm `73,51%` tổng vùng ĐNB (`22,32%` cả nước), `Đồng Nai` chiếm `16,67%` (`5,06%` cả nước), và `Tây Ninh` chiếm `9,82%` (`2,98%` cả nước).

---

### Câu hỏi 2: Có thể phân nhóm các tỉnh thành dựa trên quy mô doanh thu và tốc độ tăng trưởng không?

#### Kết luận trực tiếp
**HOÀN TOÀN CÓ THỂ**, và dữ liệu 34 tỉnh/thành bộc lộ cấu trúc phân nhóm có ý nghĩa kinh tế rõ rệt, **nhưng chỉ hợp lệ khi tuân thủ 3 điều kiện tiền xử lý bắt buộc**:
1. **Loại bỏ 7 dòng tổng hợp** (`CẢ NƯỚC` và 6 dòng Vùng), chỉ phân cụm đúng `n = 34` tỉnh/thành độc lập.
2. **Biến đổi logarit cho quy mô doanh thu (`log10`) trước khi chuẩn hóa Z-score:** Phân phối doanh thu năm 2025 lệch phải cực mạnh (`Mean = 208.911,3` tỷ đồng, `Median = 163.880,65` tỷ, `Std = 281.023,8`, `Skewness = +3,81`; `TP. Hồ Chí Minh = 1.585.693,1` gấp **177,4 lần** `Lai Châu = 8.939,4`). Nếu phân cụm trên doanh thu gốc không lấy log (K-Means `k=4`), `TP. Hồ Chí Minh` bị tách thành 1 cụm đơn độc (`n=1`) trong khi 21 tỉnh có quy mô chênh nhau tới 40 lần (từ `Lai Châu` đến `Đồng Nai`) bị nén chung vào một cụm! Sau khi lấy `log10(Rev_2025)`, phân phối gần đối xứng (`Mean = 5,10`, `Median = 5,21`, `Std = 0,46`, `Skewness = -0,43`).
3. **Chọn chỉ báo quy mô và khung tăng trưởng nhất quán, có kiểm định độ nhạy COVID-19:**
   - Do tương quan giữa `Doanh thu Sơ bộ 2025` và `Doanh thu trung bình 2020–2025` đạt gần tuyệt đối (`r = 0,9999`), dùng `log10(Rev_2025)` làm đại diện quy mô là hoàn toàn ổn định.
   - Với tốc độ tăng trưởng, sử dụng **CAGR toàn giai đoạn 2020–2025** (`Mean = 9,82%`, `Median = 9,81%`, `Std = 2,57%`, Cả nước = `7,94%`). Đặc biệt, tồn tại tương quan âm có ý nghĩa thống kê mạnh giữa quy mô và CAGR 2020–2025 (`Pearson r = -0,5408, p = 0,0010`; `Spearman ρ = -0,5316, p = 0,0012`). Phân tích sâu cho thấy tương quan âm này bị chi phối bởi **cú sốc bất đối xứng năm 2021** (`r(log10_Rev25, YoY_2021) = -0,5451, p = 0,0009`): các trung tâm kinh tế lớn phía Nam chịu giãn cách sâu năm 2021, làm kéo thấp CAGR 2020–2025. Khi xét riêng tăng trưởng phục hồi **CAGR 2021–2025**, tương quan âm biến mất (`r = -0,1496, p = 0,3985`).

#### 1. Đánh giá chọn số cụm trên không gian chuẩn hóa `[log10(Rev_2025), CAGR_2020_2025]`

| Số cụm ($k$) | K-Means Silhouette | Calinski-Harabasz | Davies-Bouldin | Inertia | Ward Silhouette | ARI (K-Means vs Ward) | Kích thước các cụm (K-Means) |
|---:|---:|---:|---:|---:|---:|---:|---|
| $k = 2$ | **0,4278** | 28,60 | 0,8923 | 35,91 | **0,4429** | 0,7699 | 22, 12 |
| $k = 3$ | 0,3655 | 25,98 | 0,8881 | 25,41 | 0,3951 | 0,7710 | 18, 10, 6 |
| **$k = 4$** | **0,3903** | **26,72** | **0,9076** | **18,52** | **0,3888** | **0,6779** | **5, 6, 18, 5** |
| $k = 5$ | 0,3932 | 28,49 | 0,6684 | 13,79 | 0,3894 | 0,6524 | 1 *(Điện Biên)*, 17, 9, 5, 2 |
| $k = 6$ | 0,3608 | 30,46 | 0,6766 | 10,56 | 0,3484 | 0,8251 | 4, 9, 2, 1, 7, 11 |

- **Lựa chọn tối ưu:** $k = 2$ đạt Silhouette cao nhất (`0,4278`) nhưng quá thô (chỉ tách nhóm quy mô lớn–tăng trưởng chậm/trung bình với nhóm quy mô nhỏ–tăng trưởng nhanh). $k = 5$ cải thiện nhẹ Silhouette (`0,3932`) nhưng tạo cụm đơn lẻ (`n=1`: Điện Biên). **$k = 4$** là cấu hình cân bằng tốt nhất: Silhouette phục hồi lên `0,3903`, mọi cụm đều có quy mô đủ lớn (`n = 5` đến `18`), và khớp trực quan với 4 hình thái thị trường rõ rệt. *(Ghi chú: Silhouette ~0,39 cho thấy các tỉnh phân bố tương đối liên tục trên mặt phẳng quy mô–tăng trưởng thay vì tách thành các "đảo" rời rạc hoàn toàn; vì vậy cần kết hợp kiểm định với phân nhóm hậu COVID và ma trận 2×2.)*

#### 2. Kết quả phân nhóm 4 cụm K-Means (`[log10(Rev_2025), CAGR_2020_2025]`)

| Cụm & Tên gọi kinh tế | Số tỉnh ($n$) | Rev 2025 TB / Trung vị (tỷ đ) | Tỷ trọng cả nước 2025 | CAGR 2020–2025 TB (Min–Max) | CAGR 2021–2025 TB | Danh sách địa phương (`Rev 2025`; `CAGR 20–25`) |
|---|---:|---:|---:|---:|---:|---|
| **Cụm 1 (Cluster 0):** Quy mô lớn/đầu tàu — tăng trưởng 2020–2025 chậm (hậu quả cú sốc 2021) | 5 | 622.930,5 / 297.837,2 | **43,85%** | **6,09%** (4,60%–8,03%) | 12,10% | TP. Hồ Chí Minh (`1.585.693,1`; `4,60%`), Hà Nội (`780.610,2`; `8,03%`), An Giang (`297.837,2`; `5,53%`), Đồng Tháp (`238.736,7`; `7,06%`), Tây Ninh (`211.775,2`; `5,25%`) |
| **Cụm 2 (Cluster 2):** Xương sống quy mô trung bình–khá — tăng trưởng ổn định | 18 | 186.908,9 / 176.700,5 | **47,37%** | **9,48%** (7,54%–11,66%) | 12,30% | Đồng Nai (`359.674,8`; `9,89%`), Hải Phòng (`311.048,0`; `9,42%`), Cần Thơ (`296.542,4`; `8,07%`), Lâm Đồng (`210.981,1`; `10,74%`), Quảng Ninh (`190.866,0`; `10,95%`), Gia Lai, Cà Mau, Vĩnh Long, Thanh Hóa, Đà Nẵng, Đắk Lắk, Phú Thọ, Khánh Hòa, Bắc Ninh, Hưng Yên (`133.172,3`; `11,66%`), Nghệ An, Quảng Ngãi, Quảng Trị (`86.261,5`; `8,31%`) |
| **Cụm 3 (Cluster 3):** Nhóm tăng tốc bứt phá (quy mô nhỏ–trung bình) | 5 | 79.140,4 / 53.647,3 | **5,57%** | **14,16%** (12,50%–17,77%) | **16,58%** | Ninh Bình (`197.507,5`; `13,25%`), Thái Nguyên (`79.024,5`; `14,06%`), Tuyên Quang (`53.647,3`; `12,50%`), Lạng Sơn (`41.209,0`; `13,21%`), Điện Biên (`24.313,9`; `17,77%`) |
| **Cụm 4 (Cluster 1):** Thị trường quy mô nhỏ — tăng trưởng khá ổn định | 6 | 38.045,0 / 44.132,8 | **3,21%** | **10,32%** (9,13%–11,44%) | 11,88% | Huế (`60.382,5`; `10,24%`), Lào Cai (`59.587,9`; `11,44%`), Hà Tĩnh (`50.663,2`; `9,73%`), Sơn La (`37.602,4`; `10,77%`), Cao Bằng (`11.094,7`; `9,13%`), Lai Châu (`8.939,4`; `10,58%`) |

#### 3. Kiểm định độ nhạy (Sensitivity Checks)
- **Độ nhạy theo giai đoạn tăng trưởng — Hậu COVID (`[log10(Rev_2025), CAGR_2021_2025]`):** Khi dùng CAGR 2021–2025, chất lượng phân cụm K-Means ($k=4$) tăng rõ rệt (`Silhouette = 0,4559`), nhưng phân bổ thay đổi đáng kể (`ARI = 0,4001` so với 2020–2025): `TP. Hồ Chí Minh` (`14,21%`), `An Giang` (`14,15%`), `Khánh Hòa` (`14,88%`), `Nghệ An` (`15,96%`) cùng `Đồng Nai`, `Lâm Đồng`, `Ninh Bình`, `Hưng Yên`, `Thái Nguyên` hợp thành nhóm **"Quy mô lớn/trung bình — phục hồi nhanh"** (`n=9`, CAGR 21–25 TB = `14,65%`); trong khi `Điện Biên` (`19,75%`) và `Lạng Sơn` (`18,24%`) tách thành nhóm **"Tăng tốc cực cao"** (`n=2`, TB `18,99%`). Điều này chứng minh `TP. Hồ Chí Minh` và `An Giang` không hề suy yếu nội tại, mà CAGR 2020–2025 thấp chủ yếu do điểm rơi sâu năm 2021.
- **Đối chiếu phân nhóm theo 4 góc phần tư trung vị (Rule-based Quadrants, ngưỡng `Median Rev 2025 = 163.880,65` tỷ đồng; `Median CAGR 2020–2025 = 9,81%`):**
  - *Quy mô cao + Tăng trưởng cao (`n=6` — Động lực tăng trưởng mới):* Đồng Nai, Lâm Đồng, Ninh Bình, Quảng Ninh, Thanh Hóa, Đà Nẵng.
  - *Quy mô cao + Tăng trưởng thấp (`n=11` — Thị trường trưởng thành / chịu sốc 2021):* TP. Hồ Chí Minh, Hà Nội, Hải Phòng, An Giang, Cần Thơ, Đồng Tháp, Tây Ninh, Gia Lai, Cà Mau, Vĩnh Long, Đắk Lắk.
  - *Quy mô thấp + Tăng trưởng cao (`n=11` — Thị trường mới nổi đang bắt kịp):* Phú Thọ, Hưng Yên, Nghệ An, Thái Nguyên, Huế, Lào Cai, Tuyên Quang, Lạng Sơn, Sơn La, Điện Biên, Lai Châu.
  - *Quy mô thấp + Tăng trưởng thấp (`n=6` — Quy mô nhỏ, mở rộng chậm hơn trung vị):* Khánh Hòa, Bắc Ninh, Quảng Ngãi, Quảng Trị, Hà Tĩnh, Cao Bằng.

---

### Câu hỏi 3: Những địa phương nào có đặc điểm doanh thu khác biệt đáng kể so với nhóm còn lại?

Để tránh thiên lệch do một tiêu chí đơn lẻ, chúng tôi đánh giá bất thường (outliers) trên **34 tỉnh/thành** theo **4 lớp phương pháp song song**: (i) Ngưỡng Tukey IQR (`1,5×IQR` và cực đoan `3,0×IQR`), (ii) Z-score chuẩn ($|Z| \ge 2,0$) và Modified Z-score dựa trên MAD ($|\text{ModZ}| \ge 3,0$), (iii) Khoảng cách Mahalanobis đa biến trên 6 đặc trưng chuẩn hóa (`log10(Rev_2025)`, `CAGR 20–25`, `YoY 2021`, `YoY 2022`, `YoY 2023`, `YoY Std`, kiểm định $\chi^2_{df=6}$), và (iv) Hai thuật toán học máy không giám sát: **Isolation Forest** (`contamination=0,15`) và **Local Outlier Factor (LOF)** (`n_neighbors=10, contamination=0,15`).

#### Bảng tổng hợp các địa phương khác biệt đáng kể nhất

| Địa phương | Nhóm dị biệt chính | Rev 2025 (tỷ đ) & Tỷ trọng CN | CAGR 20–25 / 21–25 | YoY 2021 / 2022 / 2023 | YoY Std (đpt) | Tín hiệu đơn biến nổi bật (IQR / Z / ModZ) | Đa biến: Mahalanobis ($p$) / IsoForest / LOF |
|---|---|---:|---:|---:|---:|---|---|
| **TP. Hồ Chí Minh** | Siêu cực quy mô + Sốc COVID sâu nhất + CAGR 20–25 thấp nhất | 1.585.693,1 (22,32%) | 4,60% / 14,21% | -26,41% / +20,28% / +17,15% | 18,77 | Rev25: `Z=+4,90, ModZ=+12,58` (`>3×IQR`); log10: `>1,5×IQR`; CAGR20-25: `Z=-2,03, ModZ=-3,27` (`<1,5×IQR`); YoY21: `Z=-2,88` (`<1,5×IQR`); Std: `Z=+2,14` (`>1,5×IQR`) | MD=`3,43` ($p=0,067$) / **True** / **True** |
| **Hà Nội** | Siêu cực quy mô thứ 2 (cùng TP.HCM chiếm 33,31% cả nước) | 780.610,2 (10,99%) | 8,03% / 11,02% | -3,16% / +19,80% / +5,26% | 8,32 | Rev25 raw: `Z=+2,03, ModZ=+5,46` (`>3×IQR`); gấp `2,17×` tỉnh thứ 3 (Đồng Nai) nhưng biến động khá ổn định | MD=`2,10` ($p=0,624$) / False / False |
| **Lạng Sơn** | Bước nhảy lệch pha đột biến năm 2023 (dị biệt đa biến #1) | 41.209,0 (0,58%) | 13,21% / 18,24% | -4,86% / +15,40% / **+41,85%** | 17,16 | YoY23: `Z=+3,81, ModZ=+8,50` (`>3×IQR`); CAGR21-25: `Z=+2,35, ModZ=+3,78` | **MD=`5,18` ($p=0,0002$)** / **True** / **True** |
| **Khánh Hòa** | Biến động mạnh nhất nước + Bật tăng kỷ lục 2022 | 147.866,2 (2,08%) | 8,80% / 14,88% | -12,45% / **+45,36%** / -0,61% | **21,62** | YoY22: `Z=+4,06, ModZ=+5,65` (`>3×IQR`); YoY Std: `Z=+2,76, ModZ=+3,59` (`>1,5×IQR`) | **MD=`4,59` ($p=0,0018$)** / **True** / **True** |
| **Điện Biên** | Đột phá tăng trưởng cao nhất cả nước | 24.313,9 (0,34%) | **17,77%** / **19,75%** | +10,19% / +28,60% / +23,61% | 8,36 | CAGR20-25: `Z=+3,09, ModZ=+4,99` (`≥3×IQR`, tăng `+126,6%` trong 5 năm); CAGR21-25: `Z=+3,01, ModZ=+4,69` (`>1,5×IQR`); YoY24 cao nhất nước (`+18,27%`) | **MD=`3,91` ($p=0,0182$)** / **True** / **True** |
| **Lai Châu** | Cực tiểu quy mô + Ổn định nhất nước | 8.939,4 (0,13%) | 10,58% / 10,86% | +9,46% / +13,50% / +8,73% | **1,95** | log10(Rev25): `Z=-2,51, ModZ=-4,01` (`<1,5×IQR`); YoY Std thấp nhất nước (`1,95` đpt) | MD=`3,35` ($p=0,082$) / **True** / **True** |
| **Cao Bằng** | Cực tiểu quy mô thứ 2 trên thang log | 11.094,7 (0,16%) | 9,13% / 10,98% | +2,04% / +15,40% / +11,86% | 4,95 | log10(Rev25): `Z=-2,31, ModZ=-3,71` (`<1,5×IQR`) | MD=`2,96` ($p=0,186$) / False / False |
| **Đà Nẵng** | Quỹ đạo nghịch pha (dương 2021, giảm sâu nhất 2023, dẫn đầu 2025) | 167.487,7 (2,36%) | 10,64% / 11,75% | +6,32% / +25,94% / **-1,23%** | 9,96 | 1 trong chỉ 2 tỉnh tăng trưởng âm năm 2023 (`-1,23%`, thấp nhất nước), sau đó dẫn đầu tăng trưởng 2025 (`+12,30%`) | **MD=`4,09` ($p=0,0102$)** / False / False |
| **An Giang** | Cú sốc COVID 2021 sâu thứ 2 + Biến động cao thứ 3 | 297.837,2 (4,19%) | 5,53% / 14,15% | **-22,93%** / +25,53% / +10,42% | 17,88 | YoY21: `Z=-2,48, ModZ=-3,33`; YoY Std: `17,88` đpt (`>1,5×IQR`); CAGR20-25 thấp thứ 3 (`5,53%`) | MD=`2,98` ($p=0,181$) / False / False |

#### Diễn giải kinh tế – thống kê các nhóm dị biệt
1. **Hai "siêu cực" quy mô (`TP. Hồ Chí Minh` và `Hà Nội`):** Riêng 2 thành phố này chiếm tròn **33,31%** tổng mức bán lẻ và dịch vụ tiêu dùng toàn quốc năm 2025 (`2.366.303,3` / `7.102.984,5` tỷ đồng). Đặc biệt `TP. Hồ Chí Minh` khác biệt toàn diện trên cả 3 trục: quy mô vượt trội gấp 2,03× Hà Nội, nhưng chịu tổn thương COVID-19 nặng nhất năm 2021 (`-26,41%`), kéo CAGR 2020–2025 xuống mức thấp nhất nước (`4,60%`).
2. **Hai cực tiểu quy mô miền núi phía Bắc (`Lai Châu`, `Cao Bằng`):** Trên thang logarit, đây là 2 địa phương duy nhất lọt dưới ngưỡng `Q1 - 1,5×IQR` (`4,05`). Đáng chú ý, `Lai Châu` không chỉ nhỏ nhất (`0,13%` cả nước) mà còn có biên độ dao động YoY thấp nhất nước (`1,95` đpt, dao động hẹp `8,7%–13,5%` suốt 5 năm), phản ánh nền tiêu dùng nội địa ít chịu tác động từ du lịch/dịch vụ mở.
3. **Bứt phá tăng trưởng vượt chuẩn (`Điện Biên`):** Là địa phương duy nhất chạm/vượt ngưỡng cực đoan `3×IQR` về CAGR 2020–2025 (`17,77%/năm`, tổng mức tăng hơn `2,26×` sau 5 năm), duy trì tăng trưởng 2 chữ số 4 năm liên tiếp 2021–2024 (kể cả năm 2021 đạt `+10,19%`). Nhóm kế cận tăng trưởng cao đáng chú ý gồm `Thái Nguyên` (`14,06%`), `Ninh Bình` (`13,25%`), `Lạng Sơn` (`13,21%`).
4. **Dị biệt quỹ đạo và cú sốc biên độ (`Lạng Sơn`, `Khánh Hòa`, `Đà Nẵng`, `An Giang`):**
   - `Lạng Sơn` đứng đầu toàn quốc về khoảng cách Mahalanobis (`MD = 5,18, p = 0,0002`) do cú nhảy đột biến `+41,85%` rơi vào **năm 2023** (trùng thời điểm mở cửa hoàn toàn thông thương biên giới phía Bắc) thay vì năm 2022 như phần lớn các tỉnh.
   - `Khánh Hòa` có độ biến động YoY lớn nhất cả nước (`21,62` đpt) với mô hình chữ V cực gắt đặc trưng của địa phương phụ thuộc mạnh vào du lịch (`-12,45%` năm 2021 → `+45,36%` năm 2022 → `-0,61%` năm 2023).
   - `Đà Nẵng` có quỹ đạo bất thường về mặt đa biến (`MD = 4,09, p = 0,0102`) khi tăng dương trong năm 2021 (`+6,32%`) và bật mạnh 2022 (`+25,94%`), nhưng lại điều chỉnh giảm sâu nhất nước năm 2023 (`-1,23%`) trước khi bứt lên dẫn đầu tăng trưởng năm 2025 (`+12,30%`).

---

## PHẦN II. PHÂN TÍCH TẬP DỮ LIỆU 2 — `V08.01.xlsx` (CHUỖI THỜI GIAN THEO NGÀNH, 1990–2025)

### Kiểm định cấu trúc và chất lượng dữ liệu `V08.01.xlsx`
- Bảng gồm **72 dòng dữ liệu** xếp chồng theo chiều dọc trong cùng 4 cột số (`Tổng số`, `Bán lẻ`, `Dịch vụ lưu trú, ăn uống`, `Dịch vụ và du lịch`):
  - **Khối 1 (dòng 4–39):** `Giá trị (Tỷ đồng )`, 36 năm (`1990 – Sơ bộ 2025`).
  - **Khối 2 (dòng 40–75):** `Cơ cấu (%)`, 36 năm (`1990 – Sơ bộ 2025`).
- **Dữ liệu khuyết:** Ngành `Dịch vụ và du lịch` giai đoạn `1990–1993` được mã hóa bằng chuỗi `".."` (4 ô trong mỗi khối = 8 ô tô nền cam `#FFFFA07A`). Cần chuyển chuẩn sang `NaN`, tuyệt đối không gán bằng `0`.
- **Đối chiếu nhất quán:** Ở khối Giá trị, tổng các ngành thành phần khớp tuyệt đối với `Tổng số` (`max |sai lệch| < 10⁻⁹`, kể cả giai đoạn 1990–1993 khi `Tổng số = Bán lẻ + Lưu trú, ăn uống`). Ở khối Cơ cấu, tổng các ngành khớp chính xác `100,0%` cả 36 năm; tỷ trọng tự tính từ khối Giá trị lệch tối đa `0,082` điểm phần trăm so với số công bố do làm tròn 1 chữ số thập phân.

---

### Câu hỏi 1: Tại sao không nên lấy giá trị tỷ đồng và tỷ trọng phần trăm để tính trung bình chung?

#### Kết luận trực tiếp
**TUYỆT ĐỐI KHÔNG ĐƯỢC gộp hai khối `Giá trị (Tỷ đồng)` và `Cơ cấu (%)` để tính trung bình chung** vì vi phạm đồng thời 4 nguyên tắc nền tảng về thứ nguyên, thang đo, tính độc lập quan sát và ý nghĩa thống kê.

#### 1. Bốn lý do cốt lõi (kèm chứng minh định lượng trực tiếp từ `V08.01.xlsx`)

1. **Vi phạm thứ nguyên đo lường (Incommensurable Units):**
   - `Giá trị (Tỷ đồng)` là đại lượng quy mô tuyệt đối (extensive monetary flow) trên thang tỷ lệ không bị chặn trên (`19.031,2` đến `7.102.984,5` tỷ đồng).
   - `Cơ cấu (%)` là đại lượng tỷ trọng không thứ nguyên (intensive compositional ratio) bị chặn cứng trong `[0, 100]` (cột `Tổng số` luôn cố định bằng `100` ở mọi năm).
   - Phép cộng `7.102.984,5 tỷ đồng + 100%` vô nghĩa về mặt toán học lẫn kinh tế; kết quả trung bình không mang đơn vị "tỷ đồng" cũng không mang đơn vị "%".

2. **Méo mó nghiêm trọng do chênh lệch thang đo tới $10^4$ lần (Scale Dominance & ~50% Downward Bias):**
   Do 36 dòng `%` có giá trị cực nhỏ ($\le 100$) so với 36 dòng `Tỷ đồng` (hàng chục nghìn đến hàng triệu), việc lấy trung bình cộng gộp 72 dòng làm **tử số hầu như không đổi nhưng mẫu số tăng gấp đôi**, kéo kết quả **tụt chính xác ~50,00% so với trung bình doanh thu thực**, đồng thời **lớn gấp 9.777× đến 13.057× so với trung bình tỷ trọng**:

| Chỉ tiêu | Số năm hợp lệ ($N$) | Mean Giá trị ĐÚNG (Tỷ đồng) | Median Giá trị (Tỷ đồng) | Mean Cơ cấu ĐÚNG (%) | Tỷ trọng gia quyền doanh thu (%) | **Mean GỘP SAI (2N dòng)** | Sai lệch so với Mean Giá trị | Tỷ lệ so với Mean Cơ cấu |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Tổng số** | 36 | 2.015.379,50 | 876.686,45 | 100,00% | 100,00% | **1.007.739,75** | **-49,9975%** | **10.077×** |
| **Bán lẻ** | 36 | 1.544.094,71 | 678.385,75 | 78,94% | 76,62% | **772.086,83** | **-49,9974%** | **9.780×** |
| **Dịch vụ lưu trú, ăn uống** | 36 | 234.083,77 | 102.042,15 | 11,97% | 11,61% | **117.047,87** | **-49,9974%** | **9.777×** |
| **Dịch vụ và du lịch** *(1994–2025)* | 32 | 266.851,14 | 170.809,80 | 10,22% | 11,80% | **133.430,68** | **-49,9981%** | **13.057×** |

3. **Trùng lặp quan sát và phụ thuộc tất định (Non-independent Duplicate Representation):**
   36 dòng `Cơ cấu (%)` không phải là 36 quan sát mới, mà chỉ là phép chuẩn hóa tất định $s_{it} = (V_{it} / V_{\text{Tổng},t}) \times 100\%$ từ 36 dòng `Giá trị`. Gộp chung hai khối làm phồng giả kích thước mẫu từ $N = 36$ lên $N = 72$ (hoặc $32 \to 64$), làm sai lệch mọi ước lượng phương sai, sai số chuẩn và kiểm định giả thuyết.

4. **Các lưu ý thống kê đúng ngay cả khi đã tách riêng 2 khối:**
   - **Trong khối Giá trị:** Chuỗi tăng **373,2 lần** theo giá hiện hành trong 35 năm (`19.031,2` → `7.102.984,5` tỷ đồng), nên trung bình cộng (`2.015.379,50` tỷ) chênh rất xa trung vị (`876.686,45` tỷ) và chịu tác động mạnh của lạm phát tích lũy. Cần ưu tiên dùng **CAGR** (`18,44%/năm` giai đoạn 1990–2025; `14,99%/năm` giai đoạn 1994–2025) hoặc phân tích theo từng giai đoạn.
   - **Trong khối Cơ cấu:** Trung bình cộng không gia quyền các năm gán trọng số ngang nhau cho năm 1994 (`93.490` tỷ) và năm 2025 (`7.102.984,5` tỷ). Giai đoạn 1994–2025, tỷ trọng không gia quyền so với **tỷ trọng gia quyền theo doanh thu** có chênh lệch rõ: `Bán lẻ` (`77,89%` vs `76,59%`, chênh `+1,30` đpt), `Dịch vụ lưu trú, ăn uống` (`11,89%` vs `11,61%`, `+0,28` đpt), và `Dịch vụ và du lịch` (`10,22%` vs `11,80%`, `-1,58` đpt).
   - Ngoài ra, cần giữ riêng cột `Tổng số` (không tính trung bình gộp với 3 ngành thành phần) và xử lý chuỗi `".."` (1990–1993) thành giá trị khuyết (`NaN`).

---

### Câu hỏi 2: Có thể nhận diện những giai đoạn tăng trưởng và suy giảm trong chuỗi thời gian không?

#### Kết luận trực tiếp
**CÓ THỂ nhận diện rất rõ ràng** cả bằng phương pháp thống kê phát hiện điểm gãy (structural changepoint detection) lẫn phân tích kinh tế vĩ mô. Chuỗi 36 năm (`1990 – Sơ bộ 2025`, 35 chuyển tiếp YoY) chia thành **6 giai đoạn đặc trưng**, trong đó cần phân biệt dứt khoát giữa:
- **Suy giảm tuyệt đối (tăng trưởng âm):** **CHỈ XẢY RA DUY NHẤT ở giai đoạn 2020–2021** (cú sốc COVID-19) trong toàn bộ lịch sử 36 năm!
- **Giảm tốc tương đối (tăng trưởng vẫn dương nhưng chậm lại rõ rệt):** Xảy ra ở giai đoạn **1996–2001** (hậu khủng hoảng châu Á) và **2012–2019** (chuyển sang mặt bằng ổn định).

#### 1. Cảnh báo điểm gãy kỹ thuật năm 1994 (Scope-Addition Break)
Trước khi phân kỳ, kiểm định dữ liệu phát hiện một điểm gãy phạm vi thống kê quan trọng: từ **1990–1993**, ngành `Dịch vụ và du lịch` chưa có số liệu (`".."`), nên `Tổng số = Bán lẻ + Lưu trú, ăn uống`. Đến **1994**, `Dịch vụ và du lịch` lần đầu được cộng vào với `7.743,0` tỷ đồng. Điều này làm tốc độ tăng trưởng `Tổng số` năm 1994 bị khuếch đại lên **`+38,97%`** (`67.273,3 → 93.490,0`), trong khi tăng trưởng cùng phạm vi 2 ngành cũ (`67.273,3 → 85.747,0`) thực tế chỉ là **`+27,46%`** (hiệu ứng mở rộng phạm vi đóng góp `+11,51` điểm phần trăm).

#### 2. Xác nhận bằng thuật toán phân đoạn tối ưu (Optimal L2 Piecewise-Constant Segmentation)
Áp dụng thuật toán quy hoạch động tối ưu bình phương sai số (L2) trên 35 giá trị YoY của `Tổng số` (`1991–2025`):
- Mô hình **$k = 7$ đoạn** đạt hệ số giải thích $R^2 = 0,8844$ và **BIC thấp nhất (`139,90`, giảm mạnh từ `170,99` ở $k=2$)**, tự động tách chuẩn xác các chế độ mà không cần gán nhãn trước:
  1. `1991–1992` (Mean `+64,42%`), 2. `1993–1995` (`+33,31%`), 3. `1996–2005` (`+14,85%`), 4. `2006–2011` (`+27,86%`), 5. `2012–2019` (`+11,29%`), 6. **`2020–2021` (`-4,99%`)**, 7. **`2022–2025` (`+12,78%`)**.
- Kiểm định chuyển chế độ giữa giai đoạn tăng tốc `2002–2011` và ổn định `2012–2019` xác nhận khác biệt cực kỳ có ý nghĩa thống kê (`Welch t = 5,141, p = 0,00051`; `Mann-Whitney U = 80,0, p = 0,00005`).

#### 3. Tổng hợp 6 giai đoạn tăng trưởng và suy giảm (1991–Sơ bộ 2025)

| Giai đoạn | Tính chất chính | Tổng số: Mean YoY (Std) | Tổng số: Min – Max YoY | CAGR giai đoạn (Tổng số) | Bán lẻ (Mean YoY) | Lưu trú, ăn uống (Mean YoY) | Dịch vụ & du lịch (Mean YoY) | Đặc điểm & mốc nổi bật |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **1. 1991–1995** | Bùng nổ danh nghĩa đầu Đổi mới (lạm phát cao) | **+45,75%** (19,09) | +29,60% – +75,52% | +44,80% | +42,60% | +50,40% | +20,63% *(chỉ 1995)* | Đỉnh 1991 (`+75,52%`), 1992 (`+53,32%`); lưu ý hiệu ứng mở rộng phạm vi năm 1994 (`+11,51` đpt) |
| **2. 1996–2001** | **Giảm tốc tương đối** hậu khủng hoảng châu Á | **+12,55%** (4,39) | +8,26% – +20,40% | +12,48% | +13,37% | +10,67% | +8,13% | Chậm rõ rệt 1997–2000; đáy tăng trưởng dương tại **1999** (`Tổng số +8,26%`, `Lưu trú +0,39%`) |
| **3. 2002–2011** | Tăng tốc hội nhập WTO & chu kỳ lạm phát cao | **+24,04%** (7,72) | +14,50% – +39,58% | +23,83% | +22,95% | +24,17% | **+35,07%** | Đỉnh sóng **2008 (`+34,99%`)** và **2009 (`+39,58%`)**; `DV & du lịch` bùng nổ (2002 `+59,32%`, 2010 `+61,70%`) |
| **4. 2012–2019** | Tăng trưởng ổn định bền vững | **+11,29%** (**1,20**) | +10,02% – +13,93% | +11,29% | +11,60% | +10,97% | +9,90% | 8 năm liên tiếp tăng đều quanh `10%–14%`, độ biến động thấp kỷ lục (`Std = 1,20` đpt); lạm phát được kiểm soát |
| **5. 2020–2021** | **SUY GIẢM TUYỆT ĐỐI** (Cú sốc COVID-19) | **-4,99%** (5,77) | **-9,07%** – **-0,91%** | **-5,08%** | -0,67% | **-21,74%** | **-17,52%** | **2 năm tăng trưởng âm duy nhất trong 36 năm:** 2020 (`-0,91%`), 2021 (`-9,07%`). Sụt lũy kế 2019→2021: Tổng số `-9,90%`, Bán lẻ `-1,50%`, Lưu trú `-38,81%`, DV&DL `-32,86%` |
| **6. 2022–2025*** | Phục hồi chữ V & bình thường hóa | **+12,78%** (5,82) | +9,30% – +21,47% | +12,67% | +10,21% | **+25,56%** | **+21,83%** | Bật tăng mạnh **2022** (`Tổng số +21,47%`, `Lưu trú +54,93%`, `DV&DL +47,02%`), rồi bình thường hóa 2023–2025 (`+10,45%`, `+9,30%`, `+9,89%`) |

*(Ghi chú quan trọng về giá hiện hành: Do số liệu tính theo giá hiện hành chưa khử lạm phát CPI, tốc độ tăng danh nghĩa rất cao trong 1991–1995 và 2008–2011 bao gồm một phần lớn yếu tố tăng giá. Ngược lại, suy giảm danh nghĩa năm 2020–2021 khẳng định chắc chắn sự thu hẹp thực tế sâu của sức mua và tiêu dùng dịch vụ.)*

#### 4. Điểm nhấn về sự bất đối xứng trong cú sốc 2020–2021 và tốc độ phục hồi
- **Năm 2020:** `Tổng số` giảm nhẹ `-0,91%`, nhưng có sự phân hóa cực mạnh: `Bán lẻ` **vẫn tăng dương `+3,26%`** (nhu cầu hàng thiết yếu), trong khi `Lưu trú, ăn uống` lao dốc `-19,50%` và `Dịch vụ và du lịch` giảm `-8,11%`.
- **Năm 2021:** Giãn cách xã hội diện rộng khiến **cả 3 ngành đều suy giảm đồng thời** (`Bán lẻ -4,61%` — năm âm duy nhất của ngành trong 36 năm; `Lưu trú, ăn uống -23,98%`; `Dịch vụ và du lịch -26,93%`), kéo `Tổng số` giảm `-9,07%`.
- **Mốc vượt đỉnh tiền đại dịch (so với 2019):** `Bán lẻ` vượt đỉnh 2019 ngay trong năm **2022** (`+13,56%` so với 2019). Ngược lại, dù bật tăng `+54,93%` và `+47,02%` năm 2022, cả `Lưu trú, ăn uống` (`-5,19%` so với 2019) và `Dịch vụ và du lịch` (`-1,28%` so với 2019) vẫn chưa hồi phục hoàn toàn trong năm 2022, và chỉ thực sự vượt mức 2019 vào **năm 2023** (`+12,32%` và `+14,90%`).

---

### Câu hỏi 3: Có thể phân nhóm các ngành theo đặc điểm tăng trưởng không?

#### Kết luận trực tiếp
**CÓ THỂ phân nhóm rất rõ ràng thành 2 nhóm kinh tế đối lập**, với **lưu ý phương pháp luận quan trọng về cỡ mẫu**: sau khi loại bỏ cột tổng hợp `Tổng số`, tập dữ liệu chỉ có **`n = 3` ngành thành phần** (`Bán lẻ`, `Dịch vụ lưu trú, ăn uống`, `Dịch vụ và du lịch`). Với $n = 3$, việc chạy máy móc các thuật toán phân cụm mẫu lớn (như K-Means với nhiều cụm hay DBSCAN) không có ý nghĩa suy diễn thống kê; thay vào đó, phương pháp đúng là **phân tích hồ sơ đa chỉ báo tăng trưởng trên giai đoạn so sánh chung 1994–2025 (31 bước chuyển YoY)**, kết hợp **ma trận tương quan đồng biến**, **khoảng cách Euclid chuẩn hóa** và **phân cụm phân cấp Ward** (trong đó $k = 2$ là phép phân hoạch phi tầm thường duy nhất).

#### 1. Bảng so sánh toàn diện hồ sơ tăng trưởng 3 ngành (giai đoạn chung `1994 – Sơ bộ 2025`)

| Chỉ tiêu tăng trưởng & rủi ro | Bán lẻ | Dịch vụ lưu trú, ăn uống | Dịch vụ và du lịch |
|---|---:|---:|---:|
| Giá trị 1994 → 2025 (tỷ đồng) | 74.091,0 → 5.360.721,6 | 11.656,0 → 876.186,6 | 7.743,0 → 866.076,3 |
| Bội số tăng quy mô (1994 → 2025) | **72,4×** | **75,2×** | **111,9×** |
| **CAGR dài hạn 1994–2025** (31 năm) | **14,81%/năm** | **14,95%/năm** | **16,44%/năm** |
| CAGR tiền COVID 1994–2019 (25 năm) | 16,93%/năm | 17,04%/năm | 19,02%/năm |
| CAGR giai đoạn biến động 2019–2025 (6 năm) | 6,40%/năm | 6,63%/năm | 6,26%/năm |
| **CAGR phục hồi hậu COVID 2021–2025** (4 năm) | **10,17%/năm** | **24,50%/năm** | **21,01%/năm** |
| Mean YoY / Median YoY (1995–2025) | 15,16% / 12,10% | 16,05% / 14,40% | 17,79% / 13,64% |
| **Độ lệch chuẩn YoY (Std, đpt)** | **9,35** | **15,90** | **18,20** |
| **Hệ số biến thiên (CV = Std / Mean)** | **0,62** | **0,99** | **1,02** |
| Biên độ YoY (Min – Max) | -4,61% (2021) đến +42,78% (2009) | -23,98% (2021) đến +54,93% (2022) | -26,93% (2021) đến +61,70% (2010) |
| **Tổn thất tích lũy COVID (2019 → 2021)** | **-1,50%** *(2020: +3,26%)* | **-38,81%** *(2020: -19,50%)* | **-32,86%** *(2020: -8,11%)* |
| **Bật tăng hậu COVID (YoY 2022)** | **+15,29%** | **+54,93%** | **+47,02%** |
| **Hệ số nhạy cảm chu kỳ ($\beta$ so với Tổng số)** | **0,94** ($r = 0,964$) | **1,31** ($r = 0,789$) | **1,13** ($r = 0,595$) |
| Diễn biến tỷ trọng: 1994 → 2019 → 2021 → 2025 | 79,3% → 75,5% → **82,5%** → 75,5% | 12,5% → 12,2% → **8,3%** → 12,3% | 8,2% → 12,3% → **9,2%** → 12,2% |

*(Ghi chú: Nếu xét toàn bộ 35 năm 1990–2025 cho 2 ngành có đủ dữ liệu, `Bán lẻ` tăng `320,1×` với CAGR `17,92%`, còn `Dịch vụ lưu trú, ăn uống` tăng `383,7×` với CAGR `18,53%`.)*

#### 2. Bằng chứng định lượng cho cấu trúc 2 nhóm (Tương quan & Phân cụm Ward)
- **Tương quan chuỗi YoY:**
  - Giai đoạn chung `1995–2025` ($n=31$): `r(Lưu trú, DV&DL) = 0,6875` cao hơn đáng kể so với `r(Bán lẻ, DV&DL) = 0,3938` (và `r(Bán lẻ, Lưu trú) = 0,6264`).
  - Giai đoạn hiện đại `2012–2025` ($n=14$): `r(Lưu trú, DV&DL) = 0,9796` — **hai ngành dịch vụ gần như đồng biến hoàn toàn**, trong khi tương quan với `Bán lẻ` thấp hơn rõ (`0,7889` và `0,8244`).
- **Khoảng cách Euclid chuẩn hóa trên 5 đặc trưng (`CAGR 94–25`, `Std YoY`, `COVID 19–21`, `Rebound 2022`, `Beta`):**
  - Khoảng cách giữa `Dịch vụ lưu trú, ăn uống` và `Dịch vụ và du lịch` chỉ là **`2,49`**, bằng xấp xỉ **56%** khoảng cách từ mỗi ngành này đến `Bán lẻ` (**`4,43`** và **`4,38`**).
  - **Phân cụm phân cấp Ward** gộp cặp `{Dịch vụ lưu trú, ăn uống; Dịch vụ và du lịch}` trước ở độ cao `2,49`, và chỉ gộp với `Bán lẻ` ở độ cao gần gấp đôi (**`4,88`**).

#### 3. Đặc trưng 2 nhóm ngành và sắc thái phân hóa nội bộ
1. **Nhóm 1 — Ngành trụ cột, tăng trưởng ổn định, tính phòng thủ cao (`Bán lẻ`):**
   - Chiếm khoảng 3/4 toàn bộ thị trường (`75,5%` năm 2025), đóng vai trò "mỏ neo" ổn định cho tổng cầu tiêu dùng.
   - Độ biến động thấp nhất (`Std = 9,35` đpt, `CV = 0,62`), độ nhạy chu kỳ thấp hơn mức trung bình thị trường (`β = 0,94`), chống chịu cực tốt trước cú sốc (`+3,26%` năm 2020; tổng giảm 2019–2021 chỉ `-1,50%`). Trong khủng hoảng 2021, tỷ trọng `Bán lẻ` tăng ngược chu kỳ lên tới `82,5%`.
2. **Nhóm 2 — Nhóm dịch vụ năng động, tăng trưởng cao nhưng nhạy cảm chu kỳ và biến động mạnh (`Dịch vụ lưu trú, ăn uống` và `Dịch vụ và du lịch`):**
   - Chiếm tổng cộng `24,5%` thị trường năm 2025 (`12,3%` và `12,2%`), có biên độ dao động gần gấp đôi `Bán lẻ` (`Std = 15,90` và `18,20` đpt; `CV ≈ 1,00`), hệ số chu kỳ cao (`β = 1,31` và `1,13`), tổn thất cực sâu khi bị hạn chế đi lại (`-38,81%` và `-32,86%` giai đoạn 2019–2021), nhưng phục hồi bùng nổ ngay khi mở cửa (`CAGR 2021–2025` đạt `24,50%` và `21,01%`, gấp hơn 2 lần `Bán lẻ`).
   - **Sắc thái khác biệt nội bộ trong Nhóm 2 (nếu tách sâu thành 3 hồ sơ riêng):**
     - `Dịch vụ và du lịch` là ngành **mở rộng cơ cấu dài hạn mạnh nhất**: tăng quy mô `111,9×` từ 1994 đến 2025 (`CAGR = 16,44%`), nâng tỷ trọng từ `8,2%` (1994) lên `12,2%` (2025), đặc biệt bứt phá trong thập kỷ 2002–2011 (`Mean YoY = +35,07%`).
     - `Dịch vụ lưu trú, ăn uống` giữ **tỷ trọng dài hạn rất ổn định quanh ~12%** (`12,5%` năm 1994 → `12,3%` năm 2025), nhưng là ngành **nhạy cảm nhất với cú sốc ngắn hạn** (`β = 1,31`, chịu cú đánh trực diện sâu nhất ngay năm 2020 `-19,50%` và bật mạnh nhất năm 2022 `+54,93%`).

---

## PHẦN III. TÓM TẮT KHUYẾN NGHỊ XỬ LÝ DỮ LIỆU & PHÂN TÍCH

1. **Đối với bảng địa phương có cấu trúc phân cấp (`PL.V08.01.xlsx`):** Luôn lập bảng ánh xạ phân cấp (`National / Region / Province`) và chạy kiểm định đối chiếu cộng dồn trước khi tổng hợp hay phân cụm; tuyệt đối không dựa vào định dạng Excel vì mọi dòng đều in đậm giống nhau. Khi phân cụm các tỉnh, bắt buộc biến đổi `log10` cho doanh thu và kiểm định độ nhạy khung thời gian (`2020–2025` vs `2021–2025`) để tránh nhầm lẫn tác động cú sốc COVID-19 với suy yếu tăng trưởng dài hạn.
2. **Đối với bảng xếp chồng nhiều đơn vị đo (`V08.01.xlsx`):** Bắt buộc tách thành hai bảng riêng biệt (`Giá trị — Tỷ đồng` và `Cơ cấu — %`), chuẩn hóa ký hiệu `".."` sang `NaN`, tách riêng cột `Tổng số`, ghi chú rõ điểm gãy phạm vi năm 1994 và bản chất giá hiện hành trước khi mô hình hóa chuỗi thời gian hay so sánh ngành.
