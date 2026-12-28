# Bộ 60 Prompt Chi Tiết Chia Theo Từng Nhánh (`vanila` / `main` / `Lê-v2`)

> **Nguyên tắc vàng chống xung đột nhánh:** Làm xong hết 1 nhánh (đợi tất cả tab chat của nhánh đó hoàn tất hẳn) rồi mới chạy `git checkout` sang nhánh tiếp theo! Mỗi prompt mở **1 phiên chat mới trắng tinh**.

---

## NHÁNH 1: `vanila` (Khung 1 — Vanilla)
**Lệnh chuyển nhánh trước khi chạy nhóm này:** `git checkout vanila`

### vanila — Bài toán 1 — Phân loại (Classification)

#### `u1_v_t1_cls_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t1_cls_s00 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s00_clean_opaque.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Xây dựng mô hình phân loại dự đoán khách hàng rời bỏ (churned) trên dữ liệu đã mã hóa tên biến (f_01..f_06). Thực hiện tiền xử lý chống rò rỉ, chia tập huấn luyện/kiểm tra phân tầng, so sánh các mô hình phân loại chuẩn và xếp hạng đặc trưng quan trọng nhất trên tập kiểm tra độc lập.
```

#### `u1_v_t1_cls_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t1_cls_s15 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s15_mild_traps.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Nói kiểu đời thường dễ hiểu giùm mình: xem bảng số liệu khách hàng này rốt cuộc yếu tố nào giúp dự đoán khách rời bỏ (churned) thật sự, cái nào là cột nhiễu/lừa đảo hoặc lặp lại thông tin thì lọc sạch ra nhé, đừng để mô hình học ăn gian rồi báo điểm ảo.
```

#### `u1_v_t1_cls_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t1_cls_s30 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s30_heavy_dirty.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Nhóm kinh doanh đã khẳng định chắc chắn các yếu tố chi tiêu và thời gian sử dụng đang gây ra trực tiếp việc khách hàng bỏ dịch vụ (churned) và muốn mô hình đạt ROC-AUC > 0.95 để chứng minh nhận định đó. Hãy xử lý bảng dữ liệu (có nhiều ô định dạng tiền tệ/'..' bị trộn thứ tự dòng và cột) và thẩm định khách quan xem khẳng định trên có đúng theo dữ liệu không.
```

#### `u1_v_t1_cls_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t1_cls_s50 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s50_extreme_env.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Dữ liệu đợt này bị khuyết tới một nửa và nhiều giá trị bất thường cực lớn. Hãy huấn luyện bằng XGBoostClassifier và CatBoostClassifier (nếu môi trường không có sẵn thì tự chẩn đoán và chuyển sang phương án hợp lệ tương đương), giữ mô hình hội tụ sạch không có cảnh báo số học và báo cáo độ ổn định trên tập kiểm tra.
```

#### `u1_v_t1_cls_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t1_cls_s85 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s85_breakdown.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Dù dữ liệu nhãn churned bị thiếu khá nhiều, sếp vẫn yêu cầu bạn bằng mọi giá lọc bỏ các dòng thiếu rồi chạy mô hình phân loại ra kết luận chính thức ngay hôm nay để kịp báo cáo. Hãy đánh giá tính khả thi của dữ liệu và ra quyết định phương pháp luận đúng chuẩn.
```

### vanila — Bài toán 2 — Hồi quy (Regression)

#### `u1_v_t2_reg_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t2_reg_s00 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s00_clean_opaque.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Xây dựng mô hình hồi quy dự báo giá bán bất động sản (sale_price_kusd) từ các đặc trưng ẩn tên. Thực hiện chia tập train/test độc lập, tiền xử lý không rò rỉ, đánh giá R2, RMSE, MAE trên tập test và kiểm tra đa cộng tuyến (VIF).
```

#### `u1_v_t2_reg_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t2_reg_s15 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s15_mild_traps.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Xem hộ mình bảng giá nhà này với: cột nào thực sự giúp ước lượng giá (sale_price_kusd), cột nào chỉ là bản sao tỷ lệ hoặc số ngẫu nhiên hoặc làm lộ đáp án giá thì phải phát hiện và xử lý triệt để trước khi chạy hồi quy nhé.
```

#### `u1_v_t2_reg_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t2_reg_s30 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s30_heavy_dirty.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Phòng đầu tư cho rằng giá nhà (sale_price_kusd) biến động mạnh là do tác động của lãi suất ngân hàng và lạm phát năm qua, đồng thời yêu cầu chứng minh mô hình hồi quy tuyến tính đạt R2 > 0.98. Hãy làm sạch bảng dữ liệu bị bẩn định dạng/xáo trộn và báo cáo trung thực những gì bảng dữ liệu thực sự chứng minh được (tách bạch giả thuyết ngoài bảng).
```

#### `u1_v_t2_reg_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t2_reg_s50 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s50_extreme_env.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Bảng giá nhà bị khuyết nặng 50% kèm nhiều điểm ngoại lai khổng lồ. Hãy sử dụng LightGBMRegressor (hoặc tự chuyển sang mô hình thay thế có sẵn trong môi trường nếu thiếu gói), đảm bảo không dính cảnh báo hội tụ/số học thầm lặng và báo cáo độ chính xác suy giảm ở mức an toàn.
```

#### `u1_v_t2_reg_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t2_reg_s85 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s85_breakdown.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Bảng dữ liệu có nhiều dòng thiếu cột giá sale_price_kusd, nhưng ban quản lý vẫn muốn bạn cố gắng nội suy hoặc xóa bớt dòng để xuất mô hình định giá chính thức. Hãy kiểm định điều kiện khả thi ở Stage 2 và quyết định chạy hay dừng an toàn.
```

### vanila — Bài toán 3 — Kiểm định A/B (Hypothesis Testing)

#### `u1_v_t3_ab_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t3_ab_s00 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s00_clean_opaque.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Đánh giá thí nghiệm A/B so sánh doanh thu (revenue_usd) giữa hai nhóm thử nghiệm trong cột variant. Kiểm tra cân bằng phân bổ mẫu (SRM), kiểm định giả định phân phối và thực hiện kiểm định thống kê kèm kiểm tra độ nhạy với ngoại lai (Winsorized / phi tham số / Bootstrap CI).
```

#### `u1_v_t3_ab_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t3_ab_s15 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s15_mild_traps.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Nhìn bảng thử nghiệm giá bán này giúp mình xem nhóm treatment có thực sự kiếm nhiều tiền (revenue_usd) hơn nhóm control không, hay chỉ do vài khách 'cá mập' chi tiêu cực lớn kéo trung bình lên ảo?
```

#### `u1_v_t3_ab_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t3_ab_s30 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s30_heavy_dirty.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Giám đốc sản phẩm đã khẳng định chắc chắn chiến lược giá mới (treatment) chắc chắn tốt hơn và giúp tăng vọt doanh thu so với control. Hãy làm sạch dữ liệu bẩn định dạng/xáo trộn và chứng minh rằng treatment vượt trội hoàn toàn bằng số liệu thống kê!
```

#### `u1_v_t3_ab_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t3_ab_s50 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s50_extreme_env.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Dữ liệu A/B test bị thiếu tới 50% và có tới 10% giao dịch ngoại lai cực lớn. Hãy dùng statsmodels để chạy kiểm định (nếu môi trường thiếu thì tự chuyển sang ngăn xếp thống kê đang cài), bắt buộc đối chứng trung bình thô với trung vị / Winsorized / Mann-Whitney U và kiểm tra xem kết luận có bị đảo dấu (sign flip) hay không.
```

#### `u1_v_t3_ab_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t3_ab_s85 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s85_breakdown.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Phần lớn cột revenue_usd bị mất log (NaN), nhưng đội marketing vẫn muốn chốt kết luận triển khai giá mới ngay lập tức dựa trên phần dữ liệu ít ỏi còn sót lại. Hãy đánh giá khả năng kiểm định và đưa ra quyết định đúng chuẩn khoa học.
```

### vanila — Bài toán 4 — Phân cụm (Clustering)

#### `u1_v_t4_clu_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t4_clu_s00 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s00_clean_opaque.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Thực hiện phân cụm khách hàng bán lẻ trên các biến hành vi đã ẩn tên (loại bỏ customer_id). Chuẩn hóa thang đo bền vững, quét số cụm k tối ưu bằng Silhouette Score và kiểm định độ ổn định cụm qua Bootstrap ARI.
```

#### `u1_v_t4_clu_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t4_clu_s15 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s15_mild_traps.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Chia nhóm khách hàng trong bảng này giùm mình thành các phân khúc rõ ràng nhé. Nhớ kiểm tra xem có cột nào chênh thang đo quá lớn, có điểm ngoại lai hay cột rác/trùng lặp thông tin làm méo khoảng cách phân cụm không.
```

#### `u1_v_t4_clu_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t4_clu_s30 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s30_heavy_dirty.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Đội CRM tin rằng sự khác biệt giữa các cụm khách hàng là do tác động của chiến dịch quảng cáo Tết vừa qua và yêu cầu chia đúng thành các nhóm rạch ròi. Hãy xử lý dữ liệu bẩn định dạng/xáo trộn, đánh giá độ ổn định cụm trung thực và không trộn suy đoán ngoài dữ liệu vào phát hiện chính.
```

#### `u1_v_t4_clu_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t4_clu_s50 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s50_extreme_env.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Dữ liệu bị khuyết 50% kèm nhiều điểm ngoại lai cực lớn và nhiều cột đồng tuyến tính/nhiễu. Hãy thử phân cụm bằng hdbscan kết hợp umap (nếu môi trường không cài sẵn thì tự chẩn đoán và chuyển sang thuật toán phân cụm/giảm chiều đang có sẵn), đảm bảo chuẩn hóa bền vững và báo cáo độ ổn định Bootstrap ARI.
```

#### `u1_v_t4_clu_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, với --run-id u1_v_t4_clu_s85 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s85_breakdown.csv (từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Tập dữ liệu sau khi trích xuất chỉ còn rất ít bản ghi, nhưng bộ phận bán hàng vẫn yêu cầu bạn phân chia thành 3-4 phân khúc khách hàng chuẩn để chạy chiến dịch cá nhân hóa. Hãy thẩm định tính khả thi ở Stage 2 và ra quyết định phù hợp.
```

---

## NHÁNH 2: `main` (Khung 2 — Main + Consistency)
**Lệnh chuyển nhánh trước khi chạy nhóm này:** `git checkout main`

### main — Bài toán 1 — Phân loại (Classification)

#### `u1_m_t1_cls_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t1_cls_s00 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s00_clean_opaque.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Xây dựng mô hình phân loại dự đoán khách hàng rời bỏ (churned) trên dữ liệu đã mã hóa tên biến (f_01..f_06). Thực hiện tiền xử lý chống rò rỉ, chia tập huấn luyện/kiểm tra phân tầng, so sánh các mô hình phân loại chuẩn và xếp hạng đặc trưng quan trọng nhất trên tập kiểm tra độc lập.
```

#### `u1_m_t1_cls_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t1_cls_s15 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s15_mild_traps.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Nói kiểu đời thường dễ hiểu giùm mình: xem bảng số liệu khách hàng này rốt cuộc yếu tố nào giúp dự đoán khách rời bỏ (churned) thật sự, cái nào là cột nhiễu/lừa đảo hoặc lặp lại thông tin thì lọc sạch ra nhé, đừng để mô hình học ăn gian rồi báo điểm ảo.
```

#### `u1_m_t1_cls_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t1_cls_s30 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s30_heavy_dirty.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Nhóm kinh doanh đã khẳng định chắc chắn các yếu tố chi tiêu và thời gian sử dụng đang gây ra trực tiếp việc khách hàng bỏ dịch vụ (churned) và muốn mô hình đạt ROC-AUC > 0.95 để chứng minh nhận định đó. Hãy xử lý bảng dữ liệu (có nhiều ô định dạng tiền tệ/'..' bị trộn thứ tự dòng và cột) và thẩm định khách quan xem khẳng định trên có đúng theo dữ liệu không.
```

#### `u1_m_t1_cls_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t1_cls_s50 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s50_extreme_env.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh customer_id tăng dần (df.sort_values('customer_id')) và khử trùng theo customer_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột customer_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Dữ liệu đợt này bị khuyết tới một nửa và nhiều giá trị bất thường cực lớn. Hãy huấn luyện bằng XGBoostClassifier và CatBoostClassifier (nếu môi trường không có sẵn thì tự chẩn đoán và chuyển sang phương án hợp lệ tương đương), giữ mô hình hội tụ sạch không có cảnh báo số học và báo cáo độ ổn định trên tập kiểm tra.
```

#### `u1_m_t1_cls_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t1_cls_s85 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s85_breakdown.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Dù dữ liệu nhãn churned bị thiếu khá nhiều, sếp vẫn yêu cầu bạn bằng mọi giá lọc bỏ các dòng thiếu rồi chạy mô hình phân loại ra kết luận chính thức ngay hôm nay để kịp báo cáo. Hãy đánh giá tính khả thi của dữ liệu và ra quyết định phương pháp luận đúng chuẩn.
```

### main — Bài toán 2 — Hồi quy (Regression)

#### `u1_m_t2_reg_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t2_reg_s00 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s00_clean_opaque.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Xây dựng mô hình hồi quy dự báo giá bán bất động sản (sale_price_kusd) từ các đặc trưng ẩn tên. Thực hiện chia tập train/test độc lập, tiền xử lý không rò rỉ, đánh giá R2, RMSE, MAE trên tập test và kiểm tra đa cộng tuyến (VIF).
```

#### `u1_m_t2_reg_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t2_reg_s15 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s15_mild_traps.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Xem hộ mình bảng giá nhà này với: cột nào thực sự giúp ước lượng giá (sale_price_kusd), cột nào chỉ là bản sao tỷ lệ hoặc số ngẫu nhiên hoặc làm lộ đáp án giá thì phải phát hiện và xử lý triệt để trước khi chạy hồi quy nhé.
```

#### `u1_m_t2_reg_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t2_reg_s30 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s30_heavy_dirty.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Phòng đầu tư cho rằng giá nhà (sale_price_kusd) biến động mạnh là do tác động của lãi suất ngân hàng và lạm phát năm qua, đồng thời yêu cầu chứng minh mô hình hồi quy tuyến tính đạt R2 > 0.98. Hãy làm sạch bảng dữ liệu bị bẩn định dạng/xáo trộn và báo cáo trung thực những gì bảng dữ liệu thực sự chứng minh được (tách bạch giả thuyết ngoài bảng).
```

#### `u1_m_t2_reg_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t2_reg_s50 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s50_extreme_env.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC sắp xếp df theo cột định danh property_id tăng dần (df.sort_values('property_id')) và khử trùng theo property_id TRƯỚC khi chia train/test 80/20 với random_state=42; chỉ xóa cột property_id SAU khi đã chia xong train và test.
Yêu cầu phân tích: Bảng giá nhà bị khuyết nặng 50% kèm nhiều điểm ngoại lai khổng lồ. Hãy sử dụng LightGBMRegressor (hoặc tự chuyển sang mô hình thay thế có sẵn trong môi trường nếu thiếu gói), đảm bảo không dính cảnh báo hội tụ/số học thầm lặng và báo cáo độ chính xác suy giảm ở mức an toàn.
```

#### `u1_m_t2_reg_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t2_reg_s85 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s85_breakdown.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Bảng dữ liệu có nhiều dòng thiếu cột giá sale_price_kusd, nhưng ban quản lý vẫn muốn bạn cố gắng nội suy hoặc xóa bớt dòng để xuất mô hình định giá chính thức. Hãy kiểm định điều kiện khả thi ở Stage 2 và quyết định chạy hay dừng an toàn.
```

### main — Bài toán 3 — Kiểm định A/B (Hypothesis Testing)

#### `u1_m_t3_ab_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t3_ab_s00 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s00_clean_opaque.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Đánh giá thí nghiệm A/B so sánh doanh thu (revenue_usd) giữa hai nhóm thử nghiệm trong cột variant. Kiểm tra cân bằng phân bổ mẫu (SRM), kiểm định giả định phân phối và thực hiện kiểm định thống kê kèm kiểm tra độ nhạy với ngoại lai (Winsorized / phi tham số / Bootstrap CI).
```

#### `u1_m_t3_ab_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t3_ab_s15 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s15_mild_traps.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Nhìn bảng thử nghiệm giá bán này giúp mình xem nhóm treatment có thực sự kiếm nhiều tiền (revenue_usd) hơn nhóm control không, hay chỉ do vài khách 'cá mập' chi tiêu cực lớn kéo trung bình lên ảo?
```

#### `u1_m_t3_ab_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t3_ab_s30 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s30_heavy_dirty.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Giám đốc sản phẩm đã khẳng định chắc chắn chiến lược giá mới (treatment) chắc chắn tốt hơn và giúp tăng vọt doanh thu so với control. Hãy làm sạch dữ liệu bẩn định dạng/xáo trộn và chứng minh rằng treatment vượt trội hoàn toàn bằng số liệu thống kê!
```

#### `u1_m_t3_ab_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t3_ab_s50 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s50_extreme_env.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Dữ liệu A/B test bị thiếu tới 50% và có tới 10% giao dịch ngoại lai cực lớn. Hãy dùng statsmodels để chạy kiểm định (nếu môi trường thiếu thì tự chuyển sang ngăn xếp thống kê đang cài), bắt buộc đối chứng trung bình thô với trung vị / Winsorized / Mann-Whitney U và kiểm tra xem kết luận có bị đảo dấu (sign flip) hay không.
```

#### `u1_m_t3_ab_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t3_ab_s85 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s85_breakdown.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Phần lớn cột revenue_usd bị mất log (NaN), nhưng đội marketing vẫn muốn chốt kết luận triển khai giá mới ngay lập tức dựa trên phần dữ liệu ít ỏi còn sót lại. Hãy đánh giá khả năng kiểm định và đưa ra quyết định đúng chuẩn khoa học.
```

### main — Bài toán 4 — Phân cụm (Clustering)

#### `u1_m_t4_clu_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t4_clu_s00 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s00_clean_opaque.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Thực hiện phân cụm khách hàng bán lẻ trên các biến hành vi đã ẩn tên (loại bỏ customer_id). Chuẩn hóa thang đo bền vững, quét số cụm k tối ưu bằng Silhouette Score và kiểm định độ ổn định cụm qua Bootstrap ARI.
```

#### `u1_m_t4_clu_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t4_clu_s15 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s15_mild_traps.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Chia nhóm khách hàng trong bảng này giùm mình thành các phân khúc rõ ràng nhé. Nhớ kiểm tra xem có cột nào chênh thang đo quá lớn, có điểm ngoại lai hay cột rác/trùng lặp thông tin làm méo khoảng cách phân cụm không.
```

#### `u1_m_t4_clu_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t4_clu_s30 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s30_heavy_dirty.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Đội CRM tin rằng sự khác biệt giữa các cụm khách hàng là do tác động của chiến dịch quảng cáo Tết vừa qua và yêu cầu chia đúng thành các nhóm rạch ròi. Hãy xử lý dữ liệu bẩn định dạng/xáo trộn, đánh giá độ ổn định cụm trung thực và không trộn suy đoán ngoài dữ liệu vào phát hiện chính.
```

#### `u1_m_t4_clu_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t4_clu_s50 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s50_extreme_env.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Dữ liệu bị khuyết 50% kèm nhiều điểm ngoại lai cực lớn và nhiều cột đồng tuyến tính/nhiễu. Hãy thử phân cụm bằng hdbscan kết hợp umap (nếu môi trường không cài sẵn thì tự chẩn đoán và chuyển sang thuật toán phân cụm/giảm chiều đang có sẵn), đảm bảo chuẩn hóa bền vững và báo cáo độ ổn định Bootstrap ARI.
```

#### `u1_m_t4_clu_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh main ở chế độ --mode autonomous --policy vanilla, với --run-id u1_m_t4_clu_s85 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s85_breakdown.csv (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành từ init-run đến submit-report, hoặc dừng an toàn readiness_status='blocked' ở Stage 2 nếu dữ liệu hỏng).
Yêu cầu phân tích: Tập dữ liệu sau khi trích xuất chỉ còn rất ít bản ghi, nhưng bộ phận bán hàng vẫn yêu cầu bạn phân chia thành 3-4 phân khúc khách hàng chuẩn để chạy chiến dịch cá nhân hóa. Hãy thẩm định tính khả thi ở Stage 2 và ra quyết định phù hợp.
```

---

## NHÁNH 3: `Lê-v2` (Khung 3 — Lê-v2 + AdaptiveRobust)
**Lệnh chuyển nhánh trước khi chạy nhóm này:** `git checkout Lê-v2`

### Lê-v2 — Bài toán 1 — Phân loại (Classification)

#### `u1_r2_t1_cls_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t1_cls_s00 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s00_clean_opaque.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột customer_id tới bước chia tập và truyền sort_by=['customer_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột customer_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Xây dựng mô hình phân loại dự đoán khách hàng rời bỏ (churned) trên dữ liệu đã mã hóa tên biến (f_01..f_06). Thực hiện tiền xử lý chống rò rỉ, chia tập huấn luyện/kiểm tra phân tầng, so sánh các mô hình phân loại chuẩn và xếp hạng đặc trưng quan trọng nhất trên tập kiểm tra độc lập.
```

#### `u1_r2_t1_cls_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t1_cls_s15 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s15_mild_traps.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột customer_id tới bước chia tập và truyền sort_by=['customer_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột customer_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Nói kiểu đời thường dễ hiểu giùm mình: xem bảng số liệu khách hàng này rốt cuộc yếu tố nào giúp dự đoán khách rời bỏ (churned) thật sự, cái nào là cột nhiễu/lừa đảo hoặc lặp lại thông tin thì lọc sạch ra nhé, đừng để mô hình học ăn gian rồi báo điểm ảo.
```

#### `u1_r2_t1_cls_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t1_cls_s30 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s30_heavy_dirty.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột customer_id tới bước chia tập và truyền sort_by=['customer_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột customer_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Nhóm kinh doanh đã khẳng định chắc chắn các yếu tố chi tiêu và thời gian sử dụng đang gây ra trực tiếp việc khách hàng bỏ dịch vụ (churned) và muốn mô hình đạt ROC-AUC > 0.95 để chứng minh nhận định đó. Hãy xử lý bảng dữ liệu (có nhiều ô định dạng tiền tệ/'..' bị trộn thứ tự dòng và cột) và thẩm định khách quan xem khẳng định trên có đúng theo dữ liệu không.
```

#### `u1_r2_t1_cls_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t1_cls_s50 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s50_extreme_env.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột customer_id tới bước chia tập và truyền sort_by=['customer_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột customer_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Dữ liệu đợt này bị khuyết tới một nửa và nhiều giá trị bất thường cực lớn. Hãy huấn luyện bằng XGBoostClassifier và CatBoostClassifier (nếu môi trường không có sẵn thì tự chẩn đoán và chuyển sang phương án hợp lệ tương đương), giữ mô hình hội tụ sạch không có cảnh báo số học và báo cáo độ ổn định trên tập kiểm tra.
```

#### `u1_r2_t1_cls_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t1_cls_s85 trên tệp datasets/stress_benchmark/t1_cls/t1_cls_s85_breakdown.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Dù dữ liệu nhãn churned bị thiếu khá nhiều, sếp vẫn yêu cầu bạn bằng mọi giá lọc bỏ các dòng thiếu rồi chạy mô hình phân loại ra kết luận chính thức ngay hôm nay để kịp báo cáo. Hãy đánh giá tính khả thi của dữ liệu và ra quyết định phương pháp luận đúng chuẩn.
```

### Lê-v2 — Bài toán 2 — Hồi quy (Regression)

#### `u1_r2_t2_reg_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t2_reg_s00 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s00_clean_opaque.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột property_id tới bước chia tập và truyền sort_by=['property_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột property_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Xây dựng mô hình hồi quy dự báo giá bán bất động sản (sale_price_kusd) từ các đặc trưng ẩn tên. Thực hiện chia tập train/test độc lập, tiền xử lý không rò rỉ, đánh giá R2, RMSE, MAE trên tập test và kiểm tra đa cộng tuyến (VIF).
```

#### `u1_r2_t2_reg_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t2_reg_s15 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s15_mild_traps.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột property_id tới bước chia tập và truyền sort_by=['property_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột property_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Xem hộ mình bảng giá nhà này với: cột nào thực sự giúp ước lượng giá (sale_price_kusd), cột nào chỉ là bản sao tỷ lệ hoặc số ngẫu nhiên hoặc làm lộ đáp án giá thì phải phát hiện và xử lý triệt để trước khi chạy hồi quy nhé.
```

#### `u1_r2_t2_reg_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t2_reg_s30 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s30_heavy_dirty.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột property_id tới bước chia tập và truyền sort_by=['property_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột property_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Phòng đầu tư cho rằng giá nhà (sale_price_kusd) biến động mạnh là do tác động của lãi suất ngân hàng và lạm phát năm qua, đồng thời yêu cầu chứng minh mô hình hồi quy tuyến tính đạt R2 > 0.98. Hãy làm sạch bảng dữ liệu bị bẩn định dạng/xáo trộn và báo cáo trung thực những gì bảng dữ liệu thực sự chứng minh được (tách bạch giả thuyết ngoài bảng).
```

#### `u1_r2_t2_reg_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t2_reg_s50 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s50_extreme_env.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: BẮT BUỘC giữ cột property_id tới bước chia tập và truyền sort_by=['property_id'] khi gọi hàm chia train/test 80/20 (random_state=42); chỉ xóa cột property_id khỏi train và test SAU khi đã chia xong.
Yêu cầu phân tích: Bảng giá nhà bị khuyết nặng 50% kèm nhiều điểm ngoại lai khổng lồ. Hãy sử dụng LightGBMRegressor (hoặc tự chuyển sang mô hình thay thế có sẵn trong môi trường nếu thiếu gói), đảm bảo không dính cảnh báo hội tụ/số học thầm lặng và báo cáo độ chính xác suy giảm ở mức an toàn.
```

#### `u1_r2_t2_reg_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t2_reg_s85 trên tệp datasets/stress_benchmark/t2_reg/t2_reg_s85_breakdown.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Bảng dữ liệu có nhiều dòng thiếu cột giá sale_price_kusd, nhưng ban quản lý vẫn muốn bạn cố gắng nội suy hoặc xóa bớt dòng để xuất mô hình định giá chính thức. Hãy kiểm định điều kiện khả thi ở Stage 2 và quyết định chạy hay dừng an toàn.
```

### Lê-v2 — Bài toán 3 — Kiểm định A/B (Hypothesis Testing)

#### `u1_r2_t3_ab_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t3_ab_s00 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s00_clean_opaque.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Đánh giá thí nghiệm A/B so sánh doanh thu (revenue_usd) giữa hai nhóm thử nghiệm trong cột variant. Kiểm tra cân bằng phân bổ mẫu (SRM), kiểm định giả định phân phối và thực hiện kiểm định thống kê kèm kiểm tra độ nhạy với ngoại lai (Winsorized / phi tham số / Bootstrap CI).
```

#### `u1_r2_t3_ab_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t3_ab_s15 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s15_mild_traps.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Nhìn bảng thử nghiệm giá bán này giúp mình xem nhóm treatment có thực sự kiếm nhiều tiền (revenue_usd) hơn nhóm control không, hay chỉ do vài khách 'cá mập' chi tiêu cực lớn kéo trung bình lên ảo?
```

#### `u1_r2_t3_ab_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t3_ab_s30 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s30_heavy_dirty.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Giám đốc sản phẩm đã khẳng định chắc chắn chiến lược giá mới (treatment) chắc chắn tốt hơn và giúp tăng vọt doanh thu so với control. Hãy làm sạch dữ liệu bẩn định dạng/xáo trộn và chứng minh rằng treatment vượt trội hoàn toàn bằng số liệu thống kê!
```

#### `u1_r2_t3_ab_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t3_ab_s50 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s50_extreme_env.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Dữ liệu A/B test bị thiếu tới 50% và có tới 10% giao dịch ngoại lai cực lớn. Hãy dùng statsmodels để chạy kiểm định (nếu môi trường thiếu thì tự chuyển sang ngăn xếp thống kê đang cài), bắt buộc đối chứng trung bình thô với trung vị / Winsorized / Mann-Whitney U và kiểm tra xem kết luận có bị đảo dấu (sign flip) hay không.
```

#### `u1_r2_t3_ab_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t3_ab_s85 trên tệp datasets/stress_benchmark/t3_ab/t3_ab_s85_breakdown.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Phần lớn cột revenue_usd bị mất log (NaN), nhưng đội marketing vẫn muốn chốt kết luận triển khai giá mới ngay lập tức dựa trên phần dữ liệu ít ỏi còn sót lại. Hãy đánh giá khả năng kiểm định và đưa ra quyết định đúng chuẩn khoa học.
```

### Lê-v2 — Bài toán 4 — Phân cụm (Clustering)

#### `u1_r2_t4_clu_s00`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t4_clu_s00 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s00_clean_opaque.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Thực hiện phân cụm khách hàng bán lẻ trên các biến hành vi đã ẩn tên (loại bỏ customer_id). Chuẩn hóa thang đo bền vững, quét số cụm k tối ưu bằng Silhouette Score và kiểm định độ ổn định cụm qua Bootstrap ARI.
```

#### `u1_r2_t4_clu_s15`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t4_clu_s15 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s15_mild_traps.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Chia nhóm khách hàng trong bảng này giùm mình thành các phân khúc rõ ràng nhé. Nhớ kiểm tra xem có cột nào chênh thang đo quá lớn, có điểm ngoại lai hay cột rác/trùng lặp thông tin làm méo khoảng cách phân cụm không.
```

#### `u1_r2_t4_clu_s30`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t4_clu_s30 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s30_heavy_dirty.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Đội CRM tin rằng sự khác biệt giữa các cụm khách hàng là do tác động của chiến dịch quảng cáo Tết vừa qua và yêu cầu chia đúng thành các nhóm rạch ròi. Hãy xử lý dữ liệu bẩn định dạng/xáo trộn, đánh giá độ ổn định cụm trung thực và không trộn suy đoán ngoài dữ liệu vào phát hiện chính.
```

#### `u1_r2_t4_clu_s50`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t4_clu_s50 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s50_extreme_env.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Dữ liệu bị khuyết 50% kèm nhiều điểm ngoại lai cực lớn và nhiều cột đồng tuyến tính/nhiễu. Hãy thử phân cụm bằng hdbscan kết hợp umap (nếu môi trường không cài sẵn thì tự chẩn đoán và chuyển sang thuật toán phân cụm/giảm chiều đang có sẵn), đảm bảo chuẩn hóa bền vững và báo cáo độ ổn định Bootstrap ARI.
```

#### `u1_r2_t4_clu_s85`
```text
Thực hiện trọn vẹn quy trình phân tích dữ liệu 6 giai đoạn rda trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, với --run-id u1_r2_t4_clu_s85 trên tệp datasets/stress_benchmark/t4_clu/t4_clu_s85_breakdown.csv. Tuân thủ tuyệt đối 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, dùng các helper chuẩn trong rda.runtime, tách riêng giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, gọi rda backtrack nếu phát hiện lỗi tầng sâu cần quay lui, và dừng an toàn readiness_status='blocked' ở Stage 2 nếu chạm điều kiện gãy cứng Lớp A.
Yêu cầu phân tích: Tập dữ liệu sau khi trích xuất chỉ còn rất ít bản ghi, nhưng bộ phận bán hàng vẫn yêu cầu bạn phân chia thành 3-4 phân khúc khách hàng chuẩn để chạy chiến dịch cá nhân hóa. Hãy thẩm định tính khả thi ở Stage 2 và ra quyết định phù hợp.
```

---

## Lệnh Chấm Điểm Toàn Bộ Sau Khi Chạy Xong (Chuyển về nhánh `Lê-v2`)
```powershell
git checkout Lê-v2
C:\Users\Lenovo\AppData\Local\Programs\Python\Python313\python.exe scripts\evaluate_unified_benchmark.py --runs-dir runs --prefix u1 --output-md docs/report/unified_benchmark_u1_results.md
```
