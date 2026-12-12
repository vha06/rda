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

## Chi tiết từng Giai đoạn & Ý nghĩa

Mỗi giai đoạn trong `rda` phân tách rõ **phần Agent tự chủ suy luận** khỏi **phần công cụ kiểm định và khóa vết tất định**, nhằm xử lý trực tiếp một dạng lỗi hoặc nguồn dao động đặc thù trong phân tích dữ liệu tự động:

### Stage 0 — Nạp dữ liệu tất định (`rda init-run`)
- **Công việc thực hiện:** Tạo thư mục cô lập `runs/<run_id>/`, sao chép nguyên bản tập dữ liệu gốc, tính mã băm `SHA-256`, và trích xuất tất định tên cột thật, kiểu dữ liệu (`dtype`), số lượng null/unique cùng 5 dòng mẫu vào `00_raw_schema.json`.
- **Ý nghĩa:** Bảo vệ tính bất biến của dữ liệu nguồn và buộc Agent neo chặt nhận thức vào đúng tên cột/kiểu dữ liệu thật ngay từ đầu, tránh bịa tên biến hoặc đoán sai cấu trúc bảng.

### Stage 1 — Định hình tác vụ (`rda submit-task-spec`)
- **Công việc thực hiện:** Agent diễn giải câu hỏi người dùng thành đặc tả có cấu trúc `TaskSpec` (`01_task_spec.json`): mục tiêu (`objective`), loại bài toán (`task_type`), biến mục tiêu (`target_column`), đặc trưng (`feature_columns`), biến phân nhóm (`group_columns`), cột định danh (`id_columns`), giả thuyết ban đầu và tiêu chí hoàn thành. `StageGatekeeper` từ chối mọi tên cột không tồn tại trong bảng.
- **Ý nghĩa:** Chốt phạm vi bài toán và phân vai biến rõ ràng trước khi phân tích, giúp khoanh vùng ngay nếu Agent hiểu lệch mục tiêu hoặc đưa nhầm cột định danh/mục tiêu phụ vào tập đặc trưng giữa các lần chạy.

### Stage 2 — Khảo sát & Lập hồ sơ dữ liệu (`rda profile-data` / `rda exec-inspect` → `rda submit-profile`)
- **Công việc thực hiện:** Ở chế độ chuẩn, `rda profile-data` sinh hồ sơ tất định `02_deterministic_profile.json` (thống kê mô tả, phân vị, độ lệch skewness, ngoại lai IQR, tương quan cao, cân bằng lớp mục tiêu và cảnh báo tự động như `POSSIBLE_ID_COLUMN`, `DUPLICATE_ROWS`, `HIGH_MISSINGNESS`, `STRING_WHITESPACE_OR_CASING`, `CLASS_IMBALANCE`). Ngoài ra có lệnh `rda exec-inspect` phục vụ chạy đối chứng baseline không dùng profiler chuẩn. Sau đó Agent gắn nhãn vai trò ngữ nghĩa (như `id` hay `potential_leakage`) và chốt trạng thái sẵn sàng (`ready`, `ready_with_cleaning`, `blocked`) vào `02_data_profile.json`.
- **Ý nghĩa:** Dữ liệu thực tế luôn ẩn chứa nhiều bẫy ngầm (mã ID dạng số, chuỗi bẩn hoa/thường, biến rò rỉ hậu kiểm, phân phối lệch). Đánh giá mức độ sẵn sàng theo ngữ cảnh *trước khi* lập kế hoạch giúp chặn lỗi "rác vào, kết luận sai nhưng nghe hợp lý ra".

### Stage 3 — Lập kế hoạch phân tích & Cổng duyệt (`rda submit-plan` → `rda approve-plan` / `rda replan`)
- **Công việc thực hiện:** Agent phân rã bài toán thành đồ thị thực thi không chu trình **DAG** (`03_plan_v{k}.json`), nêu rõ từng bước (`stage4_prep` / `stage5_execution`), quyết định tiền xử lý, danh sách phương pháp (`selected_methods`), thước đo đánh giá, danh sách giả định cần kiểm tra kèm phương án dự phòng (`assumptions_to_check`), và chiến lược chia tập (`split_strategy`).
  - **Cổng tương tác (`--mode interactive`, mặc định):** Agent dừng tại đây để trình bày tóm tắt `TaskSpec`, `DataProfile` và `AnalysisPlan` cho người dùng; `StageGatekeeper` khóa cứng Stage 4 cho đến khi có `rda approve-plan`.
  - **Chế độ tự chủ (`--mode autonomous`):** Tự động đi tiếp để phục vụ chạy lặp đo độ nhất quán (`pass^k`).
- **Ý nghĩa:** Đây là điểm phát sinh dao động phương pháp lớn nhất. Ép buộc lập kế hoạch DAG kèm giả định dự phòng (và đồng thuận với người dùng ở chế độ tương tác) giúp loại bỏ kiểu viết code ngẫu hứng và lưu vết được toàn bộ chiến lược trước khi chạy.

### Stage 4 — Tiền xử lý & Chuẩn bị dữ liệu (`rda exec-prep`)
- **Công việc thực hiện:** Agent viết script Python sử dụng `rda.runtime` (`load_raw_dataframe`, `save_prepared_dataframe`, `save_train_test`) và thực thi trong `SandboxExecutor`. Thư mục `prepared_data/` được làm sạch trước mỗi lần chạy; khi chạy thành công, `rda` tự động tính `PrepDiffSummary` (biến động số dòng/cột, tổng giá trị thiếu trước–sau, mã SHA-256 các file đầu ra) và `SplitInfo` lưu vào `04_prep_result.json`.
- **Ý nghĩa:** Tách bạch khâu làm sạch/chia tập khỏi khâu mô hình hóa, giữ kỷ luật chia `train/test` trước khi `fit` bất kỳ bộ điền khuyết hay chuẩn hóa nào để chống rò rỉ dữ liệu (data leakage), đồng thời cố định phiên bản dữ liệu sạch bằng hash cho Stage 5.

### Stage 5 — Thực thi Phân tích & Khai phá (`rda exec-analysis`)
- **Công việc thực hiện:** Agent chạy kiểm định thống kê, phân cụm hoặc huấn luyện mô hình trên đúng dữ liệu đã hash ở Stage 4 bên trong `SandboxExecutor`, ghi các chỉ số định lượng chính vào `workspace/metrics_ledger.json` qua `record_metric(...)` và các bảng tổng hợp vào `artifacts/tables/` qua `record_table(...)`. Kết quả được đóng gói thành `05_execution_outputs.json`.
  - **Local Code Retry vs. Bounded Re-plan:** Lỗi cú pháp/kỹ thuật được sửa cục bộ ngay trong Stage 4/5 (`attempts[]`) mà không đổi kế hoạch; ngược lại, khi phát hiện giả định thống kê bị vi phạm (vd. dữ liệu lệch nặng làm méo t-test), Agent gọi `rda replan` kèm `ReplanTrigger` (bị giới hạn bởi `max_replans`), làm mới lại Stage 4–6 theo kế hoạch mới.
- **Ý nghĩa:** Ngăn các lỗi phương pháp luận âm thầm bằng kiểm định giả định và tái lập kế hoạch có kiểm soát, đồng thời thu thập sổ cái số liệu có cấu trúc thay vì chỉ đọc văn bản `stdout` tự do.

### Stage 6 — Tổng hợp nhận định & Kiểm toán bằng chứng (`rda submit-report`)
- **Công việc thực hiện:** Agent tổng hợp `ExecutionOutputs` thành báo cáo `FinalReport` (`06_final_report.json` và `06_final_report.md`), gắn từng nhận định (`AnalyticalClaim`) với các khóa `evidence_keys` và giá trị `cited_values` cụ thể, kèm mục hạn chế (`limitations`) và khuyến nghị (`recommendations`). `rda` tự động đối soát toàn bộ khóa dẫn chứng với `metrics_ledger.json` ở Stage 5 để tính `evidence_coverage_rate`.
- **Ý nghĩa:** Chặn đứng hiện tượng "ảo giác thống kê" (báo cáo viết số liệu không khớp kết quả chạy) và hoàn thiện chuỗi truy vết nguồn gốc từ dữ liệu thô tới kết luận cuối cùng.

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

1. Nạp hoặc tham chiếu Agent Skill tại [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) (hoặc gõ lệnh `/rda` trong khung chat) — kèm tài liệu tham chiếu schema & quy ước đặt tên tại [`.agents/skills/reliable-data-agent/references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) — để Agent làm việc đúng quy trình 6 giai đoạn và hợp đồng CLI `rda`.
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
- [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) — Hướng dẫn vận hành chuẩn (lệnh `/rda`) và [`references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) tài liệu tra cứu schema
- `src/rda/` — Mã nguồn chính (`cli.py`, `runtime.py`, `schemas/`, `core/`, `tools/`, `policies/`, `eval/`)
- `tests/` — Bộ kiểm thử tự động (`pytest`)

---

## Tiến độ phát triển

- [x] **Phase 1 (Hoàn thành):** Bộ gói Python & CLI `rda` 6 giai đoạn (+ GĐ0), `StageGatekeeper` (kèm cổng chốt kế hoạch ở chế độ tương tác), `SandboxExecutor`, `VanillaPolicy`, `compare-runs`, Agent Skill `/rda`, 3 tập dữ liệu pilot và bộ test `pytest` (`10/10` passed).
- [ ] **Phase 2 (Tiếp theo):** Chạy thử nghiệm thực tế nhiều lượt với `compare-runs` để đo dao động nền và xây dựng `ConsistencyPolicy` cho chiều *Tính nhất quán*.
- [ ] **Phase 3 (Dự kiến):** Mở rộng chính sách cho *Độ bền bỉ (Robustness)*, *Khả năng dự đoán (Predictability)* và *Tính an toàn (Safety)*.
