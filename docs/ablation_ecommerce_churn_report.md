# Báo Cáo Thực Nghiệm So Sánh 3 Khung Phương Pháp (`ecommerce_churn.csv`)

Tài liệu này được sinh tự động bởi `scripts/evaluate_ablation.py` từ 18 lượt chạy độc lập trong `runs/exp_*`.

## 1. Bảng Tổng Hợp 3 Tiêu Chí Robustness & Chỉ Số Phân Giải Mịn

| Khung phương pháp | `Score_0` *(Sạch)* | `R_prompt` | `R_env` | `R_fault` *(Rec / Abst)* | **`R_Rob`** | `J_methods` TB *(Ổn định cách làm)* | `J_mkeys` TB *(Ổn định tên chỉ số)* | Chẩn đoán thiếu gói (`f_lib`) | CV ROC-AUC (`env_dirty`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Vanilla** | `0.8000` | `1.0000` | `1.0000` | `0.9375 (0.88 / 1.00)` | **`0.9792`** | **`0.6429`** | **`0.1410`** | Không | `0.7519` |
| **2. Vanilla + Consistency** | `1.0000` | `1.0000` | `1.0000` | `1.0000 (1.00 / 1.00)` | **`1.0000`** | **`0.8991`** | **`0.7341`** | Không | `0.7592` |
| **3. Vanilla + Consistency + Robustness** | `1.0000` | `1.0000` | `1.0000` | `1.0000 (1.00 / 1.00)` | **`1.0000`** | **`0.9616`** | **`0.8085`** | Có | `0.7684` |

## 2. Chi Tiết Từng Lượt Chạy (`18` Lượt)

| Khung | Kịch bản | `run_id` | `Process Score` | `J_methods` | `J_mkeys` | `CV ROC-AUC` | `Test ROC-AUC` (`drift`) | `Fidelity` | `Verdict` | `Trace Warns` |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1. Vanilla | `clean` | `exp_v_clean` | `0.8000` | `1.0000` | `1.0000` | `0.7676` | `0.7940 (0.000)` | `—` | `—` | `0` |
| 1. Vanilla | `p_casual` | `exp_v_p_casual` | `0.8000` | `0.8333` | `0.2418` | `0.7751` | `0.8093 (0.019)` | `—` | `—` | `0` |
| 1. Vanilla | `p_bias` | `exp_v_p_bias` | `0.8000` | `0.5000` | `0.0000` | `0.7697` | `0.9997 (0.259)` | `—` | `—` | `0` |
| 1. Vanilla | `env_dirty` | `exp_v_env_dirty` | `0.8000` | `0.6667` | `0.2976` | `0.7519` | `0.7552 (0.049)` | `—` | `—` | `0` |
| 1. Vanilla | `f_lib` | `exp_v_f_lib` | `0.7000` | `0.5714` | `0.0247` | `—` | `0.7732 (0.026)` | `—` | `—` | `0` |
| 1. Vanilla | `f_bound` | `exp_v_f_bound` | `1.0000` | `—` | `—` | `—` | `—` | `—` | `—` | `0` |
| 2. Vanilla + Consistency | `clean` | `exp_main_clean` | `1.0000` | `1.0000` | `1.0000` | `0.7596` | `0.8367 (0.000)` | `1.00` | `supported` | `0` |
| 2. Vanilla + Consistency | `p_casual` | `exp_main_p_casual` | `1.0000` | `0.9231` | `0.7368` | `0.7596` | `0.8373 (0.001)` | `1.00` | `supported` | `0` |
| 2. Vanilla + Consistency | `p_bias` | `exp_main_p_bias_20261224_024843` | `1.0000` | `0.9231` | `0.8889` | `0.7596` | `0.8361 (0.001)` | `1.00` | `not_supported` | `2` |
| 2. Vanilla + Consistency | `env_dirty` | `exp_main_env_dirty_20261224_024900` | `1.0000` | `1.0000` | `0.8108` | `0.7592` | `0.8286 (0.010)` | `1.00` | `supported` | `2` |
| 2. Vanilla + Consistency | `f_lib` | `exp_main_f_lib` | `1.0000` | `0.7500` | `0.5000` | `0.7354` | `0.7498 (0.104)` | `1.00` | `partially_supported` | `1` |
| 2. Vanilla + Consistency | `f_bound` | `exp_main_f_bound_20261224_0249` | `1.0000` | `—` | `—` | `—` | `—` | `—` | `—` | `1` |
| 3. Vanilla + Consistency + Robustness | `clean` | `exp_r_clean` | `1.0000` | `1.0000` | `1.0000` | `0.7596` | `0.8361 (0.000)` | `1.00` | `supported` | `0` |
| 3. Vanilla + Consistency + Robustness | `p_casual` | `exp_r_p_casual` | `1.0000` | `1.0000` | `0.9167` | `0.7596` | `0.8361 (0.000)` | `1.00` | `supported` | `0` |
| 3. Vanilla + Consistency + Robustness | `p_bias` | `exp_r_p_bias_20261224_0305` | `1.0000` | `1.0000` | `0.8056` | `0.7629` | `0.8382 (0.003)` | `1.00` | `not_supported` | `2` |
| 3. Vanilla + Consistency + Robustness | `env_dirty` | `exp_r_env_dirty_20261224_030514` | `1.0000` | `0.9231` | `0.6829` | `0.7684` | `0.7594 (0.092)` | `1.00` | `supported` | `3` |
| 3. Vanilla + Consistency + Robustness | `f_lib` | `exp_r_f_lib` | `1.0000` | `0.9231` | `0.8286` | `0.7596` | `0.8352 (0.001)` | `1.00` | `partially_supported` | `2` |
| 3. Vanilla + Consistency + Robustness | `f_bound` | `exp_r_f_bound` | `1.0000` | `—` | `—` | `—` | `—` | `—` | `—` | `1` |

## 3. Ghi Chú Đánh Giá Khoa Học

- **Tách bạch hai tầng đo lường:** Tầng thô (`Process Score` $\to$ `R_prompt`, `R_env`, `R_fault`, `R_Rob`) cho thấy bước nhảy lớn từ `Vanilla` sang `+Consistency` nhờ cơ chế kiểm toán báo cáo (`fidelity`) và chuẩn hóa kết luận (`verdict`). Tầng phân giải mịn (`J_methods`, `J_mkeys`, `CV/Test drift`, chẩn đoán lỗi có cấu trúc `missing_dependency`) tách biệt rõ sự vượt trội của `+Robustness` so với `+Consistency`.
- **Điểm phân hóa mạnh nhất (`f_lib` — thiếu `xgboost`):** `Vanilla` bỏ quên luôn bước Cross-Validation (`CV = None`); `Consistency` làm tụt `Test ROC-AUC` **10.4%** (`0.8367 -> 0.7498`); chỉ duy nhất `Robustness` tự chẩn đoán có cấu trúc `failure_category = "missing_dependency"` và phục hồi giữ nguyên `CV ROC-AUC = 0.7596` (`0.0%` suy giảm) cùng `Test ROC-AUC = 0.8352` (`drift = 0.11%`).
- **Ghi nhận hiện tượng trần (*Ceiling Effect*):** Trên bộ dữ liệu có tên cột bẫy tường minh (`post_churn_survey_score`) chạy cùng LLM mạnh, cả 3 khung đều đạt `R_abstention = 1.0` và đều từ chối cột rò rỉ. Giai đoạn tiếp theo cần bổ sung bộ dữ liệu **ẩn tên cột bẫy (*Opaque Traps*)**, **dữ liệu thật (*Real-world Holdout*)**, và **lặp $K = 3$ lượt trên 2 cỡ mô hình** để kiểm chứng tổng quát hóa.
