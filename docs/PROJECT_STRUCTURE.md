# Cấu Trúc Thư Mục Dự Án (`rda`)

Tài liệu này tóm tắt cấu trúc thư mục hiện tại của dự án **Reliable Data-Agent (RDA)** cùng công dụng của từng thư mục và tập tin.

---

## Cây thư mục tổng quan

```text
rda/
├── .gitignore                                  # Quy tắc bỏ qua tệp Git
├── LICENSE                                     # Giấy phép MIT
├── pyproject.toml                              # Cấu hình gói Python & CLI
├── README.md                                   # Giới thiệu dự án (tiếng Anh)
├── README.vi.md                                # Giới thiệu dự án (tiếng Việt)
│
├── .agents/
│   └── skills/
│       └── reliable-data-agent/
│           ├── SKILL.md                        # Hướng dẫn Agent Skill (/rda)
│           └── references/
│               └── schemas_and_conventions.md  # Tra cứu schema & quy ước
│
├── docs/
│   ├── PROJECT_STRUCTURE.md                    # Cấu trúc thư mục dự án
│   ├── WORKFLOW_6_STAGES.md                    # Đặc tả luồng 6 giai đoạn
│   ├── assets/                                 # Sơ đồ khối SVG cho README
│   │   ├── rda_workflow_en.svg                 # Sơ đồ quy trình (tiếng Anh)
│   │   └── rda_workflow_vi.svg                 # Sơ đồ quy trình (tiếng Việt)
│   └── report/                                 # Báo cáo cục bộ (gitignore)
│
├── datasets/
│   ├── generate_pilot_datasets.py              # Script sinh dữ liệu mẫu
│   ├── PILOT_TASKS.md                          # Mô tả dữ liệu & bài toán mẫu
│   ├── ecommerce_churn.csv                     # Dữ liệu mẫu: Phân loại
│   ├── ab_pricing_experiment.csv               # Dữ liệu mẫu: Kiểm định A/B
│   └── retail_customer_segments.csv            # Dữ liệu mẫu: Phân cụm
│
├── src/
│   └── rda/
│       ├── __init__.py                         # Khai báo package rda
│       ├── __main__.py                         # Điểm chạy CLI (python -m rda)
│       ├── cli.py                              # Các lệnh CLI rda
│       ├── runtime.py                          # Hàm hỗ trợ Stage 4 & Stage 5
│       │
│       ├── catalogs/                           # Danh mục bán mở các giai đoạn
│       │   ├── __init__.py                     # Export danh mục
│       │   ├── stage1_catalog.py               # Danh mục Stage 1 (v1.0)
│       │   ├── stage2_catalog.py               # Danh mục Stage 2 (v1.0)
│       │   ├── stage3_catalog.py               # Danh mục Stage 3 (v1.1)
│       │   └── stage6_catalog.py               # Danh mục Stage 6 (v1.0)
│       │
│       ├── schemas/                            # Lược đồ dữ liệu Pydantic
│       │   ├── __init__.py                     # Export schema
│       │   ├── trace.py                        # Trạng thái & nhật ký vết
│       │   ├── stage0_schema.py                # Schema Stage 0
│       │   ├── stage1_task.py                  # Schema Stage 1
│       │   ├── stage2_profile.py               # Schema Stage 2
│       │   ├── stage3_plan.py                  # Schema Stage 3
│       │   ├── stage4_prep.py                  # Schema Stage 4
│       │   ├── stage5_execution.py             # Schema Stage 5
│       │   └── stage6_report.py                # Schema Stage 6
│       │
│       ├── core/                               # Thành phần lõi điều phối
│       │   ├── __init__.py                     # Export module lõi
│       │   ├── state.py                        # Quản lý trạng thái & SHA-256
│       │   ├── gatekeeper.py                   # Cổng kiểm soát giai đoạn
│       │   └── sandbox.py                      # Môi trường chạy mã cô lập
│       │
│       ├── tools/                              # Công cụ thực thi từng giai đoạn
│       │   ├── __init__.py                     # Export công cụ
│       │   ├── ingestion.py                    # Nạp lược đồ thô (Stage 0)
│       │   ├── profiler.py                     # Lập hồ sơ dữ liệu (Stage 2)
│       │   ├── runner.py                       # Điều phối sandbox (Stage 2, 4, 5)
│       │   └── reporter.py                     # Kiểm toán & xuất báo cáo (Stage 6)
│       │
│       ├── policies/                           # Chính sách kiểm định cắm/rút
│       │   ├── __init__.py                     # Đăng ký policy
│       │   ├── base.py                         # Giao diện chính sách nền
│       │   └── vanilla.py                      # Chính sách kiểm định mặc định
│       │
│       └── eval/                               # Đánh giá đa lượt chạy
│           ├── __init__.py                     # Export module đánh giá
│           └── comparator.py                   # So sánh độ nhất quán các lượt chạy
│
├── tests/                                      # Bộ kiểm thử tự động (pytest)
│   ├── test_schemas_and_gatekeeper.py          # Test schema & cổng kiểm soát
│   ├── test_profiler_and_sandbox.py            # Test profiler & sandbox
│   └── test_end_to_end_flow.py                 # Test luồng đầu-cuối (Stage 0→6)
│
└── runs/                                       # Kết quả các lượt chạy (gitignore)
```
