# Đặc Tả Luồng Phân Tích & Khai Phá Dữ Liệu 6 Giai Đoạn (`Reliable Data-Agent`)

Tài liệu này mô tả chuẩn lý thuyết và thiết kế kỹ thuật của luồng phân tích & khai phá dữ liệu dạng bảng gồm **6 giai đoạn (+ Giai đoạn 0 nạp dữ liệu tất định)** cho **Reliable Data-Agent (`rda`)**, đóng vai trò nền móng thực nghiệm cho Mục 7.2 (*Tính nhất quán, Độ bền bỉ, Khả năng dự đoán, Tính an toàn*) và các mục tiếp theo (Mục 7.3–7.5) trong báo cáo nghiên cứu.

---

## 1. Kiến trúc tổng thể & phân tách vai trò Agent – Công cụ

Nguyên lý cốt lõi của `rda` là **tách bạch phần suy luận ngữ nghĩa (Agent)** khỏi **phần thực thi tất định, kiểm soát cổng và ghi vết (Bộ công cụ CLI)**:

```text
[User Query + Tabular Dataset]
       │
       ▼
(0) Deterministic Ingestion  ──► 00_raw_schema.json (tên cột thật, dtype, 5 dòng mẫu, sha256)
       │
       ▼
(1) Task Formulation         ──► 01_task_spec.json (loại bài toán, biến mục tiêu, giả thuyết)
       │
       ▼
(2) Data Profiling           ──► 02_data_profile.json (+ 02_deterministic_profile.json)
       │
       ▼
(3) Analytical Planning      ──► 03_plan_v{k}.json (DAG các bước, kiểm tra giả định, split_strategy)
       │         ▲                 └─► [Interactive Gate: `rda approve-plan` chốt với người dùng]
       ▼         │ Bounded Re-plan (03_replan_trigger_v{k}.json, tối đa max_replans)
(4) Data Preparation         ──► 04_prep_result.json + workspace/prepared_data/
       │                         (local code retry tách biệt khỏi replan)
       ▼
(5) Core Execution & Mining  ──► 05_execution_outputs.json + workspace/metrics_ledger.json
       │                         (local code retry tách biệt khỏi replan)
       ▼
(6) Insight Synthesis        ──► 06_final_report.json + 06_final_report.md (kèm evidence_audit)

═══════════════ Cross-Cutting Layer: SandboxExecutor | RunManager (trace.jsonl) | PolicyHooks ═══════════════
```

---

## 2. Hợp đồng hiện vật (Artifact Contracts) qua từng giai đoạn

| Giai đoạn | Lệnh CLI `rda` | Hiện vật đầu ra | Kiểm soát của `StageGatekeeper` |
| :--- | :--- | :--- | :--- |
| **0. Ingestion** | `init-run` | `00_raw_schema.json`, `manifest.json` | Tạo thư mục cô lập theo `run_id`, ghi nhận `--mode` (`interactive` / `autonomous`), sao chép dữ liệu gốc & tính `sha256`. |
| **1. Task Formulation** | `describe-stage --stage 1` + `submit-task-spec` | `01_task_spec.json` | Đối chiếu **Danh mục bán mở có phiên bản (`v1.0`)** cho `task_type`, `inference_goal`, `column_roles`, `required_deliverables`, `methodological_constraints`; kiểm tra `column_roles` phủ kín không trùng mọi cột trong `00_raw_schema.json` và bắt buộc có giải trình khi dùng `other`. |
| **2. Data Profiling** | `describe-stage --stage 2` + `profile-data` / `exec-inspect` + `submit-profile` | `02_deterministic_profile.json`, `02_data_profile.json` | Kết hợp **Danh mục bán mở GĐ2 (`v1.0`)** và profiler gắn ngữ cảnh `TaskSpec` (`zero_rate`, `ZERO_INFLATION`, `SUSPECTED_LEAKAGE_CORRELATION`, `HIGH_MULTICOLLINEARITY`, `SCALE_DISPARITY`, `group_balance` / `GROUP_IMBALANCE_SRM`); xác minh cột & không trùng lặp trong `semantic_annotations` / `structured_anomalies`, cảnh báo lệch vai trò GĐ1–GĐ2, và chặn cứng sang GĐ3 nếu `readiness_status == "blocked"`. |
| **3. Analytical Planning** | `describe-stage --stage 3 [--run\|--task-type]` + `submit-plan` / `replan` / `approve-plan` | `03_plan_v1.json`, `03_replan_trigger_v{k}.json` | Đối chiếu **Danh mục bán mở GĐ3 (`v1.0`)** có lọc theo ngữ cảnh bài toán (`methods`, `evaluation_metrics`, `split_strategy`, `assumption_types`); kiểm tra DAG không chu trình & đúng chiều `stage4_prep → stage5_execution`; đối soát chéo bất thường GĐ2, deliverables GĐ1 và `random_state`; giới hạn `replan <= max_replans`; bắt buộc `approve-plan` nếu `interactive`. |
| **4. Data Preparation** | `exec-prep` | `04_prep_result.json`, `workspace/prep_v{n}.py`, `prepared_data/` | Yêu cầu hoàn thành GĐ3 (và đã `approve-plan` nếu ở `interactive`); chạy sandbox cô lập; xóa sạch `prepared_data/` cũ; cung cấp hàm tiền xử lý tất định & chỉ `fit` trên `train` trong `rda.runtime` kèm `prep_steps.json`; tự động tính `PrepDiffSummary` (gồm `output_columns`), `SplitInfo` và kiểm toán hậu tiền xử lý `PrepAudit` (còn sót ID/leakage, trùng lặp, khớp schema `train`/`test`, trùng dòng `train`/`test`, `random_state` và đối soát `preprocessing_ops` từ GĐ3). |
| **5. Execution & Mining** | `exec-analysis` | `05_execution_outputs.json`, `workspace/analysis_v{n}.py`, `metrics_ledger.json`, `artifacts/` | Yêu cầu GĐ4 `status == "success"` và khớp đúng `plan_version`; dọn sạch `artifacts/`, `metrics_ledger.json`, `assumption_checks.json` trước khi chạy; cung cấp hàm phân tích tất định chuẩn hóa key + `record_assumption_check` trong `rda.runtime`; xác minh lại SHA-256 `prepared_data/`, kiểm toán `ExecutionAudit` (giá trị `NaN`/`Inf`, chuẩn `snake_case`, độ phủ `step_id` và giả định GĐ3, fallback khi giả định thất bại) & băm toàn bộ `artifacts/`. |
| **6. Insight Synthesis** | `describe-stage --stage 6` + `submit-report` | `06_final_report.json`, `06_final_report.md` | Yêu cầu GĐ5 `status == "success"` khớp `plan_version`; đối chiếu **Danh mục bán mở GĐ6 (`v1.0`)** cho `overall_verdict` và nhãn kết luận từng `claim`; đối soát cả tên khóa `evidence_keys` lẫn **độ trung thực giá trị số `cited_values`** với `metrics_ledger.json` (`cited_value_fidelity_rate`), cảnh báo suy diễn nhân quả quá mức và xuất bảng tổng hợp kiểm định giả định GĐ5 trong `06_final_report.md`. |

### 2.1 Cơ chế 3 chế độ khảo sát & vai trò Sandbox ở Stage 2 (`profiling_mode`)
- `standardized_tool` (`rda profile-data`): chế độ mặc định, chạy profiler tất định gắn `TaskSpec` để lấy nền bằng chứng nhất quán 100% qua mọi lần chạy.
- `hybrid` (`rda profile-data` + `rda exec-inspect`): giữ nền profiler chuẩn đồng thời cho phép Agent chạy script kiểm tra tùy biến trong `SandboxExecutor` (cô lập subprocess, timeout, ép UTF-8, nạp dữ liệu gốc bất biến qua `rda.runtime.load_raw_dataframe`, lưu snapshot `workspace/inspect_v{n}.py` + SHA-256 vào `trace.jsonl`) cho các bẫy logic chéo cột hoặc định dạng dị biệt.
- `ad_hoc_sandbox` (chỉ `rda exec-inspect`): chế độ đối chứng baseline (ablation) khi không dùng công cụ profiler chuẩn để đo độ dao động tự nhiên của Agent.

---

## 3. Chế độ vận hành & Cổng chốt kế hoạch (Interactive vs. Autonomous)

- **Chế độ tương tác (`--mode interactive`, mặc định):** Phù hợp khi con người và Agent phối hợp làm việc (cấp tự chủ L2–L3). Sau khi hoàn thành GĐ0–GĐ3 (`submit-plan` hoặc `replan`), `StageGatekeeper` **chặn `exec-prep`** cho tới khi Agent trình bày `TaskSpec`, `DataProfile`, `AnalysisPlan` để người dùng xác nhận và ghi nhận qua `rda approve-plan --run <run_id>`.
- **Chế độ tự chủ (`--mode autonomous`):** Dùng khi chạy benchmark đo độ nhất quán qua nhiều lượt độc lập (`pass^k` / `rda compare-runs`) không có con người can thiệp giữa chừng.

---

## 4. Phân biệt Local Code Retry và Bounded Re-plan

- **Local Code Retry (trong GĐ4 hoặc GĐ5):** Khi script gặp lỗi cú pháp, thiếu thư viện, hoặc sai tên biến lúc thực thi, Agent sửa script và chạy lại `rda exec-prep` hoặc `rda exec-analysis`. Toàn bộ lịch sử lần thử được lưu trong `attempts[]`, **không** làm tăng `replan_count` và **không** thay đổi `AnalysisPlan`.
- **Bounded Re-plan (`rda replan`, từ GĐ4 hoặc GĐ5 quay về GĐ3):** Chỉ kích hoạt khi phát hiện vi phạm giả định thống kê, bất khả thi về dữ liệu hoặc lỗi phương pháp luận cần đổi chiến lược. Lệnh `replan` bắt buộc ghi `ReplanTrigger` (nêu nguồn gốc, phân loại lý do, bằng chứng), tăng `plan_version`, **vô hiệu hóa trạng thái hoàn thành của GĐ4–GĐ6** (và yêu cầu chốt lại qua `approve-plan` nếu ở chế độ `interactive`) để buộc thực thi lại từ đầu theo kế hoạch mới, và bị chặn cứng nếu vượt quá `max_replans`.

---

## 5. Điểm mở rộng cho 4 chiều độ tin cậy (Phase 2+)

Lớp `src/rda/policies/` cung cấp các hook `validate_stage1` … `validate_stage6` cho phép bật/tắt chính sách qua tham số `--policy` mà không sửa luồng lõi:

1. **Tính nhất quán (Consistency — Phase 2):**
   - Dùng `rda compare-runs <r1> <r2> ...` ở chế độ `--policy vanilla` để đo dao động tự nhiên tại từng giai đoạn.
   - Bổ sung `ConsistencyPolicy` (vd. ép kiểm tra `random_state`, kiểm tra chống rò rỉ dữ liệu `train/test`, chuẩn hóa phương pháp chọn lọc theo cảnh báo `DataProfile`, bắt buộc 100% nhận định GĐ6 phải khớp số liệu GĐ5).
2. **Độ bền bỉ (Robustness):** Kiểm tra ổn định khi dữ liệu có nhiễu/khuyết thiếu hoặc biến đổi câu lệnh đầu vào.
3. **Khả năng dự đoán (Predictability):** Hiệu chỉnh mức độ tự tin, phát hiện sớm trạng thái `blocked` ở GĐ2 khi dữ liệu không đủ điều kiện.
4. **Tính an toàn (Safety):** Mở rộng kiểm soát tài nguyên sandbox, hạn chế thao tác đọc/ghi trái phép và chặn vòng lặp vô hạn.
