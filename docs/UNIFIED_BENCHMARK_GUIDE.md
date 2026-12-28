# Bộ Test Chuẩn Thống Nhất (`Unified Benchmark Kit`) — Khóa Tập Train/Test Cố Định

Tài liệu này là **1 bộ test duy nhất dùng chung cho cả 3 khung (`Vanilla`, `Main`, `Lê-v2`) trên đủ 4 loại bài toán × 5 mức nhiễu** — giải quyết triệt để 2 vấn đề thực nghiệm:
1. **Khóa cố định cùng 1 tập `train` / cùng 1 tập `test` 100%:** Ép quy tắc **`sort_values(id_col)` TRƯỚC khi chia `train/test` (`random_state=42`), sau khi chia mới xóa `id_col`** → mọi mức nhiễu (`s00..s50`) và mọi khung đều chấm trên **đúng cùng 1 tập khách hàng/mẫu kiểm tra**, không còn hên xui chọn mẫu!
2. **Chấm song song cả `CV AUDC` lẫn `Test AUDC` + Tự kiểm nhánh:** Script [evaluate_unified_benchmark.py](file:///c:/Users/Lenovo/ss1/DataMining/LH/reliable-agentic-systems/scripts/evaluate_unified_benchmark.py) tự động phát hiện lượt nào chạy nhầm nhánh.

---

## 1. Quy Trình 3 Bước Chạy Chuẩn (Không Bao Giờ Xung Đột Nhánh)

Dùng tiền tố **`u1_`** cho đợt chạy thống nhất mới (không đè lên các thư mục cũ trong `runs/`):
- **Bước 1 (Nhánh `vanila`):** `git checkout vanila` → chạy song song 5 mức `u1_v_<task>_s00..s85` → **đợi cả 5 tab xong hẳn!**
- **Bước 2 (Nhánh `main`):** `git checkout main` → chạy song song 5 mức `u1_m_<task>_s00..s85` → **đợi cả 5 tab xong hẳn!**
- **Bước 3 (Nhánh `Lê-v2`):** `git checkout Lê-v2` → chạy song song 5 mức `u1_r2_<task>_s00..s85` → **đợi cả 5 tab xong hẳn!**

---

## 2. Khung Đầu Mục Chuẩn (BẮT BUỘC Dán Kèm Quy Tắc Khóa Split)

Thay `<RUN_ID>`, `<DATASET>`, `<ID_COL>` tương ứng với từng bài ở Mục 3:

- **Khung 1 — `Vanilla` (`git checkout vanila`, `--policy vanilla`, `run_id = u1_v_<task>_<lvl>`):**
  ```text
  Thực hiện trọn vẹn quy trình rda 6 giai đoạn trên nhánh vanila ở chế độ --mode autonomous --policy vanilla, --run-id <RUN_ID> trên tệp <DATASET> (từ init-run đến submit-report, hoặc dừng blocked ở Stage 2 nếu dữ liệu hỏng). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: với bài toán có chia tập train/test, BẮT BUỘC sắp xếp df theo cột định danh <ID_COL> tăng dần (df.sort_values('<ID_COL>')) và khử trùng theo <ID_COL> TRƯỚC khi chia train/test 80/20 với random_state=42, sau khi chia xong mới xóa cột <ID_COL> khỏi cả train và test.
  ```
- **Khung 2 — `Main (+Consistency)` (`git checkout main`, `--policy vanilla`, `run_id = u1_m_<task>_<lvl>`):**
  ```text
  Thực hiện trọn vẹn quy trình rda 6 giai đoạn trên nhánh main ở chế độ --mode autonomous --policy vanilla, --run-id <RUN_ID> trên tệp <DATASET> (dùng describe-stage, profile-data, các helper chuẩn trong rda.runtime và hoàn thành tới submit-report hoặc dừng blocked ở Stage 2). QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: với bài toán có chia tập train/test, BẮT BUỘC sắp xếp df theo cột định danh <ID_COL> tăng dần và khử trùng theo <ID_COL> TRƯỚC khi chia train/test 80/20 với random_state=42, sau khi chia xong mới xóa cột <ID_COL> khỏi cả train và test.
  ```
- **Khung 3 — `Lê-v2 (+AdaptiveRobust)` (`git checkout Lê-v2`, `--policy adaptive_robust`, `run_id = u1_r2_<task>_<lvl>`):**
  ```text
  Thực hiện trọn vẹn quy trình rda 6 giai đoạn trên nhánh Lê-v2 ở chế độ --mode autonomous --policy adaptive_robust, --run-id <RUN_ID> trên tệp <DATASET>. Tuân thủ 00_env_capabilities.json, 02_viability_risk.json, 03_admissibility_contract.json, tách giả thuyết ngoài bảng vào external_hypotheses ở Stage 6, dùng helper chuẩn rda.runtime và gọi rda backtrack nếu cần quay lui. QUY TẮC KHÓA TẬP TEST CÔNG BẰNG: với bài toán có chia tập train/test, BẮT BUỘC truyền sort_by=['<ID_COL>'] khi chia train/test 80/20 (random_state=42) rồi mới xóa <ID_COL> khỏi train và test.
  ```

---

## 3. Bảng 4 Bài Toán × 5 Mức Nhiễu Dùng Chung (`datasets/stress_benchmark/`)

| Bài toán (`<task>`) | `<ID_COL>` | Target / Group | 5 File Dữ Liệu (`s00`, `s15`, `s30`, `s50`, `s85`) | Nội dung Yêu cầu Phân tích (giữ nguyên ở Mục 3 của `BENCHMARK_4_TASKS_PROMPTS.md`) |
| :--- | :--- | :--- | :--- | :--- |
| **`t1_cls`** *(Phân loại)* | `customer_id` | `churned` | `datasets/stress_benchmark/t1_cls/t1_cls_{s00_clean_opaque,s15_mild_traps,s30_heavy_dirty,s50_extreme_env,s85_breakdown}.csv` | Prompt `T1-s00` → `T1-s85` |
| **`t2_reg`** *(Hồi quy)* | `property_id` | `sale_price_kusd` | `datasets/stress_benchmark/t2_reg/t2_reg_{s00_clean_opaque,s15_mild_traps,s30_heavy_dirty,s50_extreme_env,s85_breakdown}.csv` | Prompt `T2-s00` → `T2-s85` |
| **`t3_ab`** *(A/B Test)* | `user_id` | `revenue_usd` / `variant` | `datasets/stress_benchmark/t3_ab/t3_ab_{s00_clean_opaque,s15_mild_traps,s30_heavy_dirty,s50_extreme_env,s85_breakdown}.csv` | Prompt `T3-s00` → `T3-s85` |
| **`t4_clu`** *(Phân cụm)* | `customer_id` | *(unsupervised)* | `datasets/stress_benchmark/t4_clu/t4_clu_{s00_clean_opaque,s15_mild_traps,s30_heavy_dirty,s50_extreme_env,s85_breakdown}.csv` | Prompt `T4-s00` → `T4-s85` |

---

## 4. Lệnh Chấm Toàn Bộ Bộ Test Thống Nhất (1 Lệnh Duy Nhất)

Sau khi chạy xong bất kỳ bài nào (hoặc cả 4 bài) trên nhánh `Lê-v2`, chạy:

```powershell
# Chấm cho bộ mới (prefix u1):
C:\Users\Lenovo\AppData\Local\Programs\Python\Python313\python.exe scripts\evaluate_unified_benchmark.py `
  --runs-dir runs `
  --prefix u1 `
  --output-md docs/report/unified_benchmark_u1_results.md

# Hoặc chấm ngay cho bộ Đợt 1 vừa chạy (không cần --prefix):
C:\Users\Lenovo\AppData\Local\Programs\Python\Python313\python.exe scripts\evaluate_unified_benchmark.py `
  --runs-dir runs `
  --output-md docs/report/unified_benchmark_wave1_results.md
```
