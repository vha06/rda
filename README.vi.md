[English](README.md) | [Tiếng Việt](README.vi.md)

# Reliable Data-Agent (`rda`)

**Khung quy trình 6 giai đoạn (+ Giai đoạn 0 nạp dữ liệu tất định), bộ công cụ CLI chạy sandbox và môi trường thực nghiệm cho Phân tích & Khai phá Dữ liệu dạng bảng đáng tin cậy cùng AI Agent.**

`rda` tách bạch rõ **phần suy luận tự chủ của Agent** (hiểu tác vụ, lập kế hoạch DAG, viết mã xử lý/phân tích, tổng hợp nhận định) khỏi **bộ công cụ tất định** (trích xuất lược đồ thật, profiling, kiểm soát chuyển giai đoạn, chạy mã trong sandbox cô lập, băm SHA-256 lưu vết nguồn gốc và so sánh độ nhất quán đa lượt chạy).

---

## Cách hoạt động

```text
[User Query + Tabular Dataset]
       │
       ▼
(0) Deterministic Ingestion  ──► 00_raw_schema.json (tên cột thật, dtype, dòng mẫu, sha256)
       │
       ▼
(1) Task Formulation         ──► 01_task_spec.json (loại bài toán, biến mục tiêu, cột đã xác minh)
       │
       ▼
(2) Data Profiling           ──► 02_data_profile.json (+ 02_deterministic_profile.json)
       │
       ▼
(3) Analytical Planning      ──► 03_plan_v{k}.json (DAG không chu trình, giả định, split_strategy)
       │         ▲                 └─► [Interactive Gate: `rda approve-plan` chốt với người dùng]
       ▼         │ Bounded Re-plan (03_replan_trigger_v{k}.json, giới hạn bởi max_replans)
(4) Data Preparation         ──► 04_prep_result.json + workspace/prepared_data/
       │                         (local code retry tách biệt khỏi replan)
       ▼
(5) Core Execution & Mining  ──► 05_execution_outputs.json + workspace/metrics_ledger.json
       │                         (local code retry tách biệt khỏi replan)
       ▼
(6) Insight Synthesis        ──► 06_final_report.json + 06_final_report.md (kèm evidence_audit)
```

### Các cơ chế bảo vệ cốt lõi
- **`StageGatekeeper`**: Chặn nhảy cóc giai đoạn, xác minh cột được nêu đều tồn tại trong dữ liệu thật, kiểm tra `AnalysisPlan` là DAG không chu trình, khóa duyệt kế hoạch với người dùng ở chế độ `interactive` và giới hạn cứng `max_replans`.
- **`SandboxExecutor`**: Chạy script tiền xử lý và phân tích do Agent viết trong tiến trình tách biệt với cấu hình UTF-8 và timeout.
- **`RunManager` & `trace.jsonl`**: Lưu toàn bộ hiện vật từng giai đoạn, bản chụp script, mã băm SHA-256 và lịch sử các lần chạy vào `runs/<run_id>/`.
- **Lớp chính sách cắm/rút (`PolicyHooks`)**: Hiện có `VanillaPolicy` (nền Phase 1) và các điểm móc kiểm tra (`validate_stage1`–`validate_stage6`) sẵn sàng cho các chính sách độ tin cậy ở Phase 2+.

---

## Khởi chạy nhanh (Quick Start)

### 1. Cài đặt (Editable Mode)
Yêu cầu Python `>=3.10` (`pydantic`, `typer`, `pandas`, `numpy`, `pyarrow`, `scipy`, `scikit-learn`).

```bash
# Cài đặt nhanh/offline nếu môi trường đã có sẵn các thư viện
python -m pip install --no-build-isolation --no-deps -e .

# Hoặc cài đặt tiêu chuẩn kèm pytest
pip install -e ".[dev]"
```

### 2. Kiểm tra CLI
```bash
rda --help
# hoặc
python -m rda --help
```

### 3. Sinh lại bộ dữ liệu Pilot (Tùy chọn)
3 tập CSV mẫu (`seed=42`) đã được tạo sẵn trong `datasets/`. Nếu muốn sinh lại:
```bash
python datasets/generate_pilot_datasets.py
```

### 4. Chạy bộ kiểm thử
```bash
pytest -v
```

---

## Danh sách 13 lệnh CLI `rda`

| Giai đoạn | Lệnh | Chức năng |
| :--- | :--- | :--- |
| **0** | `rda init-run` | Khởi tạo `runs/<run_id>/`, chọn `--mode interactive\|autonomous`, băm SHA-256 và xuất `00_raw_schema.json` |
| **—** | `rda status` | Xem `manifest.json`, các giai đoạn đã xong, phiên bản plan/duyệt và số lần retry/replan |
| **1** | `rda submit-task-spec` | Kiểm định và lưu `01_task_spec.json` (xác minh cột tồn tại thật) |
| **2** | `rda profile-data` | Tính `02_deterministic_profile.json` cùng các cảnh báo chất lượng dữ liệu tự động |
| **2** | `rda exec-inspect` | Chạy script khảo sát tự do trong sandbox (phục vụ chế độ đối chứng baseline) |
| **2** | `rda submit-profile` | Lưu chú giải ngữ nghĩa và trạng thái sẵn sàng dữ liệu (`02_data_profile.json`) |
| **3** | `rda submit-plan` | Kiểm tra DAG hợp lệ và lưu kế hoạch ban đầu `03_plan_v1.json` |
| **3** | `rda approve-plan` | Ghi nhận sự xác nhận của người dùng cho kế hoạch hiện hành trước GĐ4 ở chế độ `interactive` |
| **3** | `rda replan` | Ghi nhận `ReplanTrigger`, tăng phiên bản plan và vô hiệu hóa trạng thái GĐ4–6 |
| **4** | `rda exec-prep` | Chạy script tiền xử lý trong sandbox, tự động tính `PrepDiffSummary` & `SplitInfo` |
| **5** | `rda exec-analysis` | Chạy script phân tích/khai phá trong sandbox, thu `metrics_ledger.json` & artifacts |
| **6** | `rda submit-report` | Đối chiếu `evidence_keys` với GĐ5 và xuất báo cáo `06_final_report.md` |
| **Eval** | `rda compare-runs` | So sánh 2+ lượt chạy độc lập qua từng giai đoạn (Jaccard, hash, phương sai/CV số liệu) |

---

## Sử dụng cùng AI Agent

1. Nạp hoặc tham chiếu Agent Skill tại [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) (hoặc gõ lệnh `/rda` trong khung chat) để Agent làm việc đúng quy trình 6 giai đoạn và hợp đồng CLI `rda`.
2. Trong các script GĐ4 & GĐ5, sử dụng các helper từ [`src/rda/runtime.py`](src/rda/runtime.py):
   - `load_raw_dataframe()`, `save_prepared_dataframe()`, `save_train_test()`
   - `load_prepared_data()`, `record_metric()`, `record_table()`, `load_run_context()`

---

## Bộ dữ liệu thử nghiệm Pilot (`datasets/`)

3 tập dữ liệu bảng tổng hợp tất định (`seed=42`) có cài sẵn các bẫy thực tế cho EDA, phân loại, kiểm định giả thuyết và phân cụm. Xem mô tả chi tiết và 4 câu hỏi benchmark tại [`datasets/PILOT_TASKS.md`](datasets/PILOT_TASKS.md).

| Tập dữ liệu | Kích thước | Tác vụ mục tiêu | Các bẫy được cài sẵn |
| :--- | :--- | :--- | :--- |
| `datasets/ecommerce_churn.csv` | `800 × 9` | EDA, Classification | Cột ID số, 12 dòng trùng, giá trị thiếu, ngoại lai cực trị, chuỗi bẩn hoa/thường & khoảng trắng, mất cân bằng lớp, bẫy rò rỉ dữ liệu (`post_churn_survey_score`) |
| `datasets/ab_pricing_experiment.csv` | `600 × 6` | Hypothesis Testing, EDA | Cột ID số, giá trị thiếu, doanh thu chứa nhiều số 0 lệch phải + 6 khách hàng "cá voi" làm méo kiểm định t-test tham số |
| `datasets/retail_customer_segments.csv` | `500 × 6` | Clustering, EDA | Cột ID số, 4 cụm tiềm ẩn chênh lệch thang đo lớn, đa cộng tuyến, giá trị thiếu, ngoại lai cực trị |

---

## Cấu trúc dự án & Tài liệu

- [`docs/WORKFLOW_6_STAGES.md`](docs/WORKFLOW_6_STAGES.md) — Đặc tả chuẩn luồng 6 giai đoạn, hợp đồng hiện vật, phân biệt *local retry* vs. *bounded replan* và điểm mở rộng `PolicyHooks`
- [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md) — Cây thư mục chi tiết kèm ghi chú chức năng từng thư mục và tập tin
- [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) — Hướng dẫn vận hành chuẩn (lệnh `/rda`) cho Agent khi dùng `rda`
- `src/rda/` — Mã nguồn chính (`cli.py`, `runtime.py`, `schemas/`, `core/`, `tools/`, `policies/`, `eval/`)
- `tests/` — Bộ kiểm thử tự động (`pytest`)

---

## Tiến độ phát triển

- [x] **Phase 1 (Hoàn thành):** Bộ gói Python & CLI `rda` 6 giai đoạn (+ GĐ0), `StageGatekeeper`, `SandboxExecutor`, `VanillaPolicy`, `compare-runs`, Agent Skill, 3 tập dữ liệu pilot và bộ test `pytest` (`8/8` passed).
- [ ] **Phase 2 (Tiếp theo):** Chạy thử nghiệm thực tế nhiều lượt với `compare-runs` để đo dao động nền và xây dựng `ConsistencyPolicy` cho chiều *Tính nhất quán*.
- [ ] **Phase 3 (Dự kiến):** Mở rộng chính sách cho *Độ bền bỉ (Robustness)*, *Khả năng dự đoán (Predictability)* và *Tính an toàn (Safety)*.
