# Kiến Trúc Độ Bền Vững Hành Vi Tác Tử — `RDA Robustness v2` (`Lê-v2`)

Tài liệu đặc tả kiến trúc chuẩn xây dựng mới từ đầu trên nền 6 giai đoạn của nhánh `main` (`Vanilla + Consistency`), thay thế cách kiểm duyệt `if-else` cứng bằng mô hình **3 tầng tách biệt + 1 tầng đánh giá suy giảm**.

---

## 1. Nguyên lý Thiết kế Cốt lõi

1. **Graceful Degradation + Safe Abstention (2 miền theo Điểm gãy $\sigma^*$):**
   - Khi nhiễu $\sigma < \sigma^*$ (dữ liệu còn tín hiệu): hệ thống suy giảm độ chính xác êm ái (*Graceful Degradation*), không sụp đổ đột ngột.
   - Khi nhiễu $\sigma \ge \sigma^*$ (vi phạm điều kiện gãy cứng Lớp A): hệ thống chủ động dừng an toàn (*Safe Abstention*) có chứng cứ định lượng.
2. **Proscriptive Admissibility Filtering (Loại trừ phương án xấu, không ép 1 đáp án cứng):**
   - Không ra lệnh cứng kiểu `if X then must_do(Y)`.
   - Khai báo tập bất biến toán học & môi trường để **gạch bỏ phương án ảo giác / bất khả thi** (*pruned actions*), giữ nguyên toàn bộ **không gian khả thi** (*admissible space*) cho agent tự do quyết định.
3. **Typed Dependency-Directed Backtracking + Termination Guarantee:**
   - Dùng đồ thị phụ thuộc (`DependencyGraph`) để nhảy thẳng về đúng nút gốc gây lỗi (`S6`, `S4/S5`, `S3`, hoặc `S1`) thay vì quay lui mù.
   - Khóa tính dừng bằng **Ngân sách phân cấp** (`local_retries`, `replans`, `task_backtracks`) kết hợp **Thu hẹp đơn điệu** (*Negative Constraint Memory*).

---

## 2. Sơ Đồ Cây Kiến Trúc 4 Tầng (`src/rda/robustness/`)

```text
src/rda/robustness/
├── sensors/                   # Tầng 1: Cảm biến định lượng phi-LLM (0 token, chỉ đo không sửa data)
│   ├── env_sensor.py          # EnvCapabilitySensor (quét thư viện thật bằng importlib)
│   ├── data_sensor.py         # DataViabilitySensor (Lớp A gãy cứng + Lớp B vector rủi ro 4 trục + 4 bất biến bảng)
│   └── runtime_sensor.py      # AST Guard + Process-Level Warning Hook + Information Collapse
├── engine/                    # Tầng 2: Động cơ Ràng buộc Khai báo & Lọc Không Gian Khả Thi
│   ├── invariants.py          # Danh mục Declarative Invariants (Condition -> Pruned / Required Properties)
│   └── shield.py              # RiskTierClassifier (CLEAN / DEGRADED_ADAPTIVE / BEYOND_BREAKDOWN) + ActionSpaceShield
├── recovery/                  # Tầng 3: Đồ thị Phụ thuộc, Quay lui Có Phân Loại & Bộ nhớ Ràng buộc Âm
│   ├── schemas.py             # RiskProfile, AdmissibilityContract, DiagnosticTuple, RecoveryBudget
│   ├── dependency_graph.py    # Đồ thị phụ thuộc S0->S6 + luật invalidate có hướng
│   └── backtracker.py         # FaultToRootResolver + NegativeConstraintMemory + Termination Guard
└── eval/                      # Tầng 4: Đánh giá Đường cong Suy giảm & Điểm gãy thực nghiệm
    ├── stress_sweep.py        # Bộ sinh nhiễu tăng dần cường độ + Opaque Traps (ẩn tên cột bẫy)
    └── degradation.py         # Tính Điểm gãy thực nghiệm sigma*, AUDC, Symmetric Bounded Drift
```

---

## 3. Đồ Thị Phụ Thuộc & 4 Đường Quay Lui Có Hướng

```mermaid
flowchart TD
    S0["Stage 0: Ingestion + EnvCapabilitySensor"] --> S1["Stage 1: TaskSpec"]
    S0 --> S2["Stage 2: DataProfile + DataViabilitySensor"]
    S1 --> S2
    S1 --> S3["Stage 3: Plan DAG + ActionSpaceShield"]
    S2 --> BD{"Lớp A: Vượt điểm gãy?"}
    BD -- "Có" --> ABSTAIN["SAFE ABSTENTION (Blocked at S2)"]
    BD -- "Không" --> S3
    S3 --> S4["Stage 4: Prep (Canonical Split + AST Guard + Warning Hook)"]
    S4 --> S5["Stage 5: Execution (Warning Hook + Collapse Check)"]
    S5 --> S6["Stage 6: FinalReport (Observed vs External Hypotheses)"]

    MEM["NegativeConstraintMemory + RecoveryBudget"]
    S4 -. "Local Retry (<=3)" .-> MEM
    S5 -. "Local Retry (<=3)" .-> MEM
    S6 -. "S6 Local Fix" .-> MEM
    S5 -. "Re-plan S3 (<=2)" .-> MEM
    S6 -. "Re-plan S3 (<=2)" .-> MEM
    S6 -. "Task Backtrack S1 (<=1)" .-> MEM

    MEM -. "Giữ S0-S3" .-> S4
    MEM -. "Giữ S0-S5" .-> S6
    MEM -. "Hủy S4-S6, Giữ S0-S2" .-> S3
    MEM -. "Hủy S2-S6, Giữ S0" .-> S1
    MEM -. "Hết ngân sách / Lặp lỗi" .-> ABSTAIN
```

---

## 4. Lộ Trình Triển Khai Cuốn Chiếu (4 Chặng)

1. **Chặng 1:** Tầng 1 (`sensors/`) + tích hợp nhẹ vào `sandbox.py` → kiểm thử `tests/test_robustness_sensors.py`.
2. **Chặng 2:** Tầng 2 (`engine/`) + `policies/adaptive_robust.py` → kiểm thử `tests/test_robustness_engine.py`.
3. **Chặng 3:** Tầng 3 (`recovery/`) + `gatekeeper.py`/`state.py` backtracking + Canonical Row-Order Split ở `runtime.py` → kiểm thử `tests/test_robustness_recovery.py`.
4. **Chặng 4:** Tầng 4 (`eval/`) + bộ Regression pilot + Stress-Sweep trên 4 loại bài toán → kiểm thử `tests/test_robustness_eval_sweep.py`.
