# Cấu Trúc Thư Mục Dự Án (`reliable-agentic-systems`)

Tài liệu này tóm tắt cấu trúc thư mục hiện tại của dự án **Reliable Data-Agent (RDA)** cùng chức năng và ý nghĩa nghiên cứu của từng thư mục và tập tin.

---

## Cây thư mục tổng quan

```text
reliable-agentic-systems/
├── .gitignore                                  # Loại trừ tệp tạm Python, thư mục runs/, dữ liệu tải thêm trong datasets/ và báo cáo cá nhân trong docs/report/
├── pyproject.toml                              # Cấu hình gói Python `reliable-data-agent` và lệnh CLI `rda`
├── README.md                                   # Giới thiệu bài nghiên cứu (tiếng Anh)
├── README.vi.md                                # Giới thiệu bài nghiên cứu (tiếng Việt)
│
├── .agents/
│   └── skills/
│       └── reliable-data-agent/
│           ├── SKILL.md                        # Agent Skill (`/rda`) hướng dẫn tác tử thao tác đúng luồng 6 giai đoạn với CLI `rda`
│           └── references/
│               └── schemas_and_conventions.md  # Bảng tra cứu nhanh schema JSON, enum hợp lệ và quy ước đặt tên chuẩn (chống drift)
│
├── docs/
│   ├── PROJECT_STRUCTURE.md                    # Tài liệu cấu trúc thư mục & ghi chú chức năng từng thành phần (tệp này)
│   ├── WORKFLOW_6_STAGES.md                    # Đặc tả lý thuyết và hợp đồng kỹ thuật của luồng 6 giai đoạn (+ Stage 0)
│   └── report/                                 # (Đã gitignore) Thư mục lưu báo cáo thực nghiệm nội bộ trên máy cá nhân
│
├── datasets/
│   ├── generate_pilot_datasets.py              # Script tất định (seed=42) sinh 3 tập dữ liệu bảng thử nghiệm pilot
│   ├── PILOT_TASKS.md                          # Mô tả 3 tập dữ liệu, các bẫy phân tích cài sẵn & 4 tác vụ benchmark
│   ├── ecommerce_churn.csv                     # Tập dữ liệu churn (800×9) cho EDA & Classification (có bẫy leakage, duplicate, dirty string)
│   ├── ab_pricing_experiment.csv               # Tập dữ liệu A/B test (600×6) cho Hypothesis Testing (có bẫy zero-inflated & whales)
│   └── retail_customer_segments.csv            # Tập dữ liệu phân khúc (500×6) cho Clustering (có bẫy lệch thang đo & đa cộng tuyến)
│
├── src/
│   └── rda/
│       ├── __init__.py                         # Khai báo package `rda` và phiên bản
│       ├── __main__.py                         # Cho phép chạy CLI qua `python -m rda`
│       ├── cli.py                              # Giao diện dòng lệnh Typer gồm 14 lệnh cho toàn bộ vòng đời 6 giai đoạn + describe-stage + approve-plan + compare-runs
│       ├── runtime.py                          # Thư viện helper tất định để Agent tiền xử lý chống rò rỉ (GĐ4) và chạy phân tích chuẩn hóa key, ghi `assumption_checks`/metrics/tables (GĐ5)
│       │
│       ├── catalogs/                           # Danh mục lựa chọn bán mở có phiên bản (Semi-Open Extensible Catalogs)
│       │   ├── __init__.py                     # Export các danh mục và type alias chuẩn
│       │   ├── stage1_catalog.py               # Danh mục v1.0 cho Stage 1 (TaskType, ColumnRole, InferenceGoal, Deliverables, Constraints + lối thoát `other`)
│       │   ├── stage2_catalog.py               # Danh mục v1.0 cho Stage 2 (SemanticRole, AnomalyType, RecommendedAction, ReadinessStatus + lối thoát `other`)
│       │   ├── stage3_catalog.py               # Danh mục v1.1 cho Stage 3 có lọc theo task_type (MethodId, EvaluationMetricId, SplitStrategyId, AssumptionTypeId + `other`)
│       │   └── stage6_catalog.py               # Danh mục v1.0 cho Stage 6 (OverallVerdict, ClaimType, SupportLevel, EffectDirection, ConfidenceLevel + `other`)
│       │
│       ├── schemas/                            # Hợp đồng lược đồ Pydantic v2 cho toàn bộ hiện vật trung gian & nhật ký vết
│       │   ├── __init__.py                     # Export tập trung các model schema
│       │   ├── trace.py                        # `RunManifest`, `TraceEvent`, `StageName` cho quản lý trạng thái và vết thực thi
│       │   ├── stage0_schema.py                # `RawSchemaSnapshot`, `RawColumnInfo` cho Giai đoạn 0 (Nạp lược đồ thô)
│       │   ├── stage1_task.py                  # `TaskSpec`, `ColumnRoleAssignment` cho Giai đoạn 1 (Định hình tác vụ theo danh mục bán mở v1.0)
│       │   ├── stage2_profile.py               # `DeterministicProfile`, `DataProfile`, `DataWarning`, `SemanticColumnNote`, `StructuredAnomaly` cho Giai đoạn 2 (theo danh mục bán mở v1.0)
│       │   ├── stage3_plan.py                  # `AnalysisPlan`, `PlanStep`, `AssumptionCheck`, `ReplanTrigger` cho Giai đoạn 3 (theo danh mục bán mở v1.0)
│       │   ├── stage4_prep.py                  # `PrepResult`, `PrepDiffSummary`, `PrepAudit`, `PrepStepRecord`, `SplitInfo`, `AttemptRecord` cho Giai đoạn 4
│       │   ├── stage5_execution.py             # `ExecutionOutputs`, `ExecutionAudit`, `AssumptionCheckResult`, `MetricsLedger`, `MetricEntry` cho Giai đoạn 5
│       │   └── stage6_report.py                # `FinalReport`, `AnalyticalClaim` cho Giai đoạn 6 (theo danh mục bán mở v1.0 & kiểm toán giá trị số)
│       │
│       ├── core/                               # Tầng lõi quản lý trạng thái, kiểm soát chuyển giai đoạn và sandbox
│       │   ├── __init__.py                     # Export các thành phần core
│       │   ├── state.py                        # `RunManager`: khởi tạo `runs/<run_id>/`, tính SHA-256, lưu JSON an toàn và ghi `trace.jsonl`
│       │   ├── gatekeeper.py                   # `StageGatekeeper`: chặn nhảy cóc giai đoạn, kiểm tra tên cột thật, DAG không chu trình, cổng duyệt kế hoạch (interactive) và trần replan
│       │   └── sandbox.py                      # `SandboxExecutor`: chạy script Python của Agent trong subprocess cô lập có UTF-8 và timeout
│       │
│       ├── tools/                              # Các công cụ thực thi nghiệp vụ cho từng giai đoạn
│       │   ├── __init__.py                     # Export các module tool
│       │   ├── ingestion.py                    # Trích xuất `RawSchemaSnapshot` tất định từ file CSV/Parquet (GĐ0)
│       │   ├── profiler.py                     # Tính thống kê mô tả, tương quan, cân bằng lớp và phát hiện cảnh báo dữ liệu tự động (GĐ2)
│       │   ├── runner.py                       # Điều phối chạy sandbox cho `exec-inspect` (GĐ2), `exec-prep` (GĐ4) và `exec-analysis` (GĐ5)
│       │   └── reporter.py                     # Kiểm toán đối chiếu `evidence_keys` GĐ6 với `metrics_ledger` GĐ5 và xuất `06_final_report.md` (GĐ6)
│       │
│       ├── policies/                           # Lớp chính sách có thể cắm/rút (Policy Hooks) phục vụ thực nghiệm đối chứng & mở rộng Phase 2+
│       │   ├── __init__.py                     # Registry tra cứu policy theo tên (`get_policy`)
│       │   ├── base.py                         # `BasePolicy` và `PolicyResult` định nghĩa các điểm kiểm tra cho GĐ1–GĐ6
│       │   └── vanilla.py                      # `VanillaPolicy`: chính sách nền Phase 1 (chỉ cảnh báo mềm, không áp đặt ràng buộc nhất quán)
│       │
│       └── eval/                               # Công cụ đánh giá và so sánh độ nhất quán giữa nhiều lượt chạy
│           ├── __init__.py                     # Export module đánh giá
│           └── comparator.py                   # `compare_runs`: đối chiếu đa lượt chạy qua từng giai đoạn (Jaccard, shape, hash, CV số liệu)
│
├── tests/                                      # Bộ kiểm thử tự động bằng `pytest`
│   ├── test_schemas_and_gatekeeper.py          # Kiểm thử ràng buộc schema cột thật, phát hiện chu trình DAG, chặn nhảy giai đoạn và trần replan
│   ├── test_profiler_and_sandbox.py            # Kiểm thử profiler phát hiện bẫy trên `ecommerce_churn.csv` và kiểm thử sandbox (lỗi/timeout/UTF-8)
│   └── test_end_to_end_flow.py                 # Kiểm thử thông suốt luồng 0→6 (bao gồm retry, replan, exec-inspect và compare-runs)
│
└── runs/                                       # (Sinh ra khi chạy thực tế, đã gitignore) Lưu toàn bộ hiện vật & trace theo từng `run_id`
```
