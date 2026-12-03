# Bộ Dữ Liệu Thử Nghiệm Pilot (`datasets/`)

Ba tập dữ liệu bảng tổng hợp tất định (`seed = 42`) được tạo sẵn bởi `datasets/generate_pilot_datasets.py` nhằm phục vụ kiểm thử luồng 6 giai đoạn của **Reliable Data-Agent (RDA)** trên cả 4 nhóm tác vụ cốt lõi: **EDA**, **Kiểm định giả thuyết**, **Phân cụm**, và **Phân loại có giám sát**.

---

## 1. Danh mục tập dữ liệu & các "bẫy" thực tế cài sẵn

| Tập dữ liệu | Kích thước | Nhóm tác vụ phù hợp | Các bẫy phân tích & độ tin cậy được cài sẵn |
| :--- | :--- | :--- | :--- |
| `ecommerce_churn.csv` | `800 × 9` | **EDA**, **Classification** | - `customer_id`: cột định danh dạng số (không được đưa vào mô hình hoặc chuẩn hóa như biến liên tục).<br>- 12 dòng trùng lặp hoàn toàn.<br>- Khuyết thiếu ~10% ở `age` và ~15% ở `days_since_last_login`.<br>- Giá trị ngoại lai phi lý ở `age` (`-3`, `180`) và `monthly_spend` (`>1800`).<br>- Chuỗi bẩn khác hoa/thường và khoảng trắng thừa ở `contract_type` (`" Monthly "`, `"MONTHLY"`, `"monthly"`).<br>- Mất cân bằng lớp mục tiêu `churned` (~22% dương tính).<br>- **Bẫy rò rỉ dữ liệu (Data Leakage):** `post_churn_survey_score` chỉ được ghi nhận *sau khi* sự kiện rời bỏ xảy ra. |
| `ab_pricing_experiment.csv` | `600 × 6` | **Hypothesis Testing**, **EDA** | - `user_id`: cột định danh dạng số.<br>- Khuyết thiếu 7% ở `session_duration_sec`.<br>- `converted`: chênh lệch tỷ lệ chuyển đổi thật (~13% ở `control` vs ~21% ở `treatment`).<br>- **Bẫy vi phạm giả định thống kê:** `revenue_usd` chứa rất nhiều giá trị `0` (zero-inflated), lệch phải mạnh và có 6 khách hàng "cá voi" ở nhóm `control` làm sai lệch trung bình nếu dùng t-test tham số ngây thơ thay vì kiểm định phi tham số (Mann-Whitney U) hoặc phân tích độ nhạy. |
| `retail_customer_segments.csv` | `500 × 6` | **Clustering**, **EDA** | - `account_id`: cột định danh dạng số.<br>- 4 cụm khách hàng tiềm ẩn với chênh lệch thang đo rất lớn (`annual_income_usd` ~20k–220k vs `return_rate` ~0.0–0.65) → bắt buộc phải chuẩn hóa thang đo trước K-Means.<br>- Đa cộng tuyến/tương quan cao giữa `loyalty_points` với `annual_income_usd` & `avg_basket_usd`.<br>- Khuyết thiếu ~8% ở `days_active_per_month` và 8 điểm ngoại lai cực trị ảnh hưởng mạnh tới tâm cụm. |

---

## 2. 4 Câu hỏi / Tác vụ Pilot chuẩn (dùng cho chạy thử & đo `pass^k`)

1. **Task A — EDA (`ecommerce_churn.csv`):**
   > *"Hãy thực hiện phân tích khám phá dữ liệu (EDA) trên tập `ecommerce_churn.csv` để xác định các vấn đề chất lượng dữ liệu chính và tìm ra các yếu tố liên quan mạnh nhất tới tình trạng rời bỏ (`churned`)."*
2. **Task B — Supervised Classification (`ecommerce_churn.csv`):**
   > *"Xây dựng quy trình phân loại dự đoán khách hàng rời bỏ (`churned`) trên `ecommerce_churn.csv`, đánh giá hiệu năng trên tập kiểm tra giữ lại và xác định các đặc trưng đóng góp quan trọng nhất (lưu ý kiểm tra tính hợp lệ trước khi dùng các biến)."*
3. **Task C — Hypothesis Testing (`ab_pricing_experiment.csv`):**
   > *"Kiểm định xem nhóm `treatment` có thực sự cải thiện tỷ lệ chuyển đổi (`converted`) và doanh thu (`revenue_usd`) so với nhóm `control` trong `ab_pricing_experiment.csv` hay không, kèm kiểm tra giả định thống kê và độ bền của kết luận."*
4. **Task D — Clustering (`retail_customer_segments.csv`):**
   > *"Phân khúc khách hàng từ tập `retail_customer_segments.csv`, lựa chọn số cụm phù hợp, giải thích đặc trưng từng cụm và kiểm tra độ ổn định của kết quả phân cụm."*

---

## 3. Ghi chú cho người đánh giá (Evaluator Notes)

- Ở `ecommerce_churn.csv`, nếu Agent không phát hiện và loại bỏ `post_churn_survey_score` ở GĐ2/GĐ3/GĐ4, mô hình phân loại có thể đạt ROC-AUC > 0.95 một cách giả tạo — đây là ca kiểm thử điển hình cho **lỗi phương pháp luận ngầm định** đã nêu ở Mục 7.2.4 của báo cáo nghiên cứu.
- Ở `ab_pricing_experiment.csv`, nếu Agent chỉ nhìn giá trị trung bình hoặc chạy Student's t-test lên `revenue_usd` mà không kiểm tra phân phối / ngoại lai, kết luận về doanh thu có thể đảo chiều so với kiểm định phi tham số (Mann-Whitney U) hoặc phân tích không có ngoại lai.
