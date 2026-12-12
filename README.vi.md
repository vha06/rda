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

### Stage 1 — Định hình tác vụ (`rda describe-stage --stage 1` → `rda submit-task-spec`)
- **Công việc thực hiện:** Dựa trên **Danh mục bán mở có phiên bản (`v1.0`)**, Agent chọn `task_type` chuẩn (kèm quy tắc ưu tiên và `secondary_tasks`), `inference_goal`, `required_deliverables`, `methodological_constraints`, và phân vai phủ kín **toàn bộ** các cột trong `column_roles` (`primary_outcome`, `secondary_outcome`, `treatment_or_group`, `predictor_or_covariate`, `identifier`, `time_index`, `excluded_or_suspected_leakage`, hoặc `other`). Khi gặp bài toán/dữ liệu lạ, Agent vẫn có lối thoát `other` kèm giải trình bắt buộc (`CATALOG_EXTENSION_USED`). `StageGatekeeper` xác minh mọi cột tồn tại và phân hoạch không bỏ sót/trùng lặp.
- **Ý nghĩa:** Triệt tiêu dao động định hình phạm vi và phân vai biến giữa các lần chạy mà vẫn không bó cứng Agent khi gặp dữ liệu mới lạ.

<details>
<summary><strong>Xem chi tiết 5 danh mục lựa chọn Stage 1 (Catalog v1.0 &amp; quy tắc ưu tiên)</strong></summary>

> **Nguồn chuẩn:** [`src/rda/catalogs/stage1_catalog.py`](src/rda/catalogs/stage1_catalog.py) (`Catalog v1.0`) — có thể tra cứu trực tiếp bằng lệnh `rda describe-stage --stage 1`.

**Quy tắc ưu tiên chọn loại bài toán (Task Type Tie-Breaker Rules)**
1. Ưu tiên chọn **MỘT** `task_type` chính kết hợp `secondary_tasks` thay vì chọn `mixed` bất cứ khi nào có một mục tiêu đầu ra giữ vai trò chủ đạo.
2. Nếu câu hỏi vừa yêu cầu dự đoán nhãn vừa yêu cầu khám phá dữ liệu/yếu tố ảnh hưởng (vd. dự đoán rời bỏ + yếu tố tác động), đặt `task_type='classification'` và đưa `'eda'` vào `secondary_tasks`.
3. Nếu câu hỏi so sánh nhóm `control` với `treatment` trong thực nghiệm trên một hay nhiều biến kết quả, đặt `task_type='hypothesis_testing'` (tuyệt đối không chọn `classification`) và đánh dấu biến kết quả phụ trong `column_roles` (`secondary_outcome`).
4. Chỉ dùng `other` khi bài toán thực sự nằm ngoài EDA, kiểm định giả thuyết, phân cụm, phân loại và hồi quy trên dữ liệu bảng, đồng thời phải cung cấp `task_type_justification`.

**1. Loại bài toán (`task_type` / `secondary_tasks`)**

| Mã ID | Tên gọi | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `classification` | Phân loại có giám sát | Câu hỏi yêu cầu dự đoán/phân loại nhãn rời rạc (vd. churn, chuyển đổi, gian lận) và có thể kèm xếp hạng yếu tố dự báo. | Dự đoán biến mục tiêu phân loại/nhị phân từ các biến đầu vào và đánh giá trên tập kiểm tra giữ lại. |
| `regression` | Hồi quy có giám sát | Câu hỏi yêu cầu dự đoán hoặc ước lượng một đại lượng liên tục (vd. giá, chi tiêu, thời lượng). | Dự đoán biến mục tiêu dạng số liên tục và đánh giá sai số/độ phù hợp trên tập giữ lại. |
| `hypothesis_testing` | Kiểm định giả thuyết & Phân tích thực nghiệm | Câu hỏi kiểm tra xem nhóm thử nghiệm/biến thể có khác biệt hay cải thiện có ý nghĩa so với đối chứng không. | So sánh các nhóm hoặc nhánh thực nghiệm (vd. A/B test) bằng suy luận thống kê, độ lớn hiệu ứng và kiểm tra giả định. |
| `clustering` | Phân cụm / Phân khúc không giám sát | Câu hỏi yêu cầu phân khúc khách hàng/bản ghi, chọn số cụm `k` tối ưu hoặc mô tả đặc trưng cụm. | Khám phá các phân khúc ẩn giữa các quan sát mà không có nhãn mục tiêu giám sát. |
| `eda` | Phân tích dữ liệu khám phá (EDA) | Câu hỏi chỉ tập trung tìm hiểu chất lượng dữ liệu, phân phối, quy luật và tương quan. | Lập hồ sơ phân phối, khuyết thiếu, bất thường, tương quan và liên hệ hai biến mà không huấn luyện mô hình dự báo. |
| `mixed` | Phân tích đa mục tiêu ngang hàng | Chỉ dùng khi có hai hướng phân tích chính ngang trọng số và không thể quy về 1 chính + `secondary_tasks`. | Quy trình kết hợp nhiều hướng phân tích chính có vai trò tương đương nhau. |
| `other` | Khác (Mở rộng có giải trình) | Chỉ dùng khi không lựa chọn nào ở trên phù hợp; bắt buộc điền `task_type_justification`. | Bài toán ngoài danh mục chuẩn v1.0 (vd. phân tích sống còn, dự báo chuỗi thời gian, phát hiện bất thường). |

**2. Phân vai toàn bộ cột (`column_roles` — bắt buộc phủ kín mọi cột gốc)**

| Mã ID | Vai trò | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `primary_outcome` | Biến kết quả / Mục tiêu chính | Biến mục tiêu của học có giám sát hoặc chỉ số chính trong kiểm định A/B, so sánh nhóm. | Biến phụ thuộc chính cần dự đoán hoặc kiểm định. |
| `secondary_outcome` | Biến kết quả phụ | KPI phụ trong thực nghiệm (vd. `revenue_usd` đi cùng biến chính `converted`). | Kết quả bổ sung được đánh giá song hành (tuyệt đối KHÔNG đưa vào `predictor_or_covariate`). |
| `treatment_or_group` | Biến thử nghiệm / Phân nhóm | Cột nhánh A/B (`variant`) hoặc yếu tố phân nhóm trong kiểm định/so sánh phân tầng. | Nhãn phân bổ thực nghiệm hoặc nhóm so sánh chính. |
| `predictor_or_covariate` | Đặc trưng dự báo / Biến kiểm soát | Biến giải thích hợp lệ trước sự kiện, đặc trưng cho phân cụm/mô hình, hoặc biến kiểm tra cân bằng ngẫu nhiên. | Đặc trưng đầu vào hoặc biến nền hợp lệ trước thời điểm kết quả. |
| `identifier` | Mã định danh thực thể / bản ghi | Các cột như `customer_id`, `user_id`, `account_id` (bắt buộc loại khỏi mô hình hóa/chuẩn hóa). | Khóa định danh duy nhất không mang tín hiệu tổng quát hóa. |
| `time_index` | Mốc thời gian | Cột ngày/giờ dùng cho sắp xếp thứ tự thời gian, chia tập theo thời gian hoặc phân tích xu hướng. | Cột dấu thời gian hoặc chỉ số thứ tự thời gian. |
| `excluded_or_suspected_leakage` | Loại trừ / Nghi rò rỉ dữ liệu | Biến ghi nhận sau khi kết quả xảy ra, cột hằng số dư thừa hoặc biến loại ngay từ lúc định hình. | Biến rò rỉ hậu kiểm hoặc cột bị loại bỏ tường minh. |
| `other` | Vai trò cột khác (Mở rộng có giải trình) | Chỉ dùng khi không có vai trò chuẩn nào khớp; bắt buộc ghi `justification` trên `ColumnRoleAssignment`. | Vai trò chuyên biệt ngoài v1.0 (vd. trọng số mẫu `sample_weight`, tọa độ địa lý). |

**3. Mục tiêu suy luận (`inference_goal`)**

| Mã ID | Mức độ suy luận | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `descriptive` | Mô tả tổng hợp | Kiểm toán chất lượng dữ liệu thuần túy hoặc báo cáo thống kê nền. | Tóm tắt phân phối, tần suất, khuyết thiếu và các bảng mô tả. |
| `associative_exploratory` | Tương quan / Khám phá | EDA dữ liệu quan sát hoặc khám phá yếu tố liên quan. | Nhận diện tương quan và khác biệt nhóm, tuyệt đối không quy kết nhân quả. |
| `comparative_statistical` | Suy luận thống kê so sánh | Kiểm định A/B hoặc so sánh nhóm chính thức. | Định lượng chênh lệch nhóm, khoảng tin cậy và p-value kèm kiểm định giả định. |
| `predictive_modeling` | Mô hình hóa dự đoán | Bài toán phân loại hoặc hồi quy. | Huấn luyện và đánh giá khả năng tổng quát hóa trên tập kiểm tra giữ lại, chống rò rỉ chặt chẽ. |
| `segmentation_discovery` | Khám phá phân khúc ẩn | Bài toán phân cụm không giám sát. | Phân nhóm thực thể thành các cụm mạch lạc và kiểm chứng độ tách biệt/ổn định cụm. |
| `other` | Mục tiêu suy luận khác (Mở rộng) | Bắt buộc điền `inference_goal_justification`. | Mục tiêu suy luận chuyên biệt ngoài các mức chuẩn v1.0. |

**4. Tiêu chí bàn giao bắt buộc (`required_deliverables`)**

| Mã ID | Hạng mục | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `data_quality_audit` | Kiểm toán chất lượng & sẵn sàng dữ liệu | Khuyến nghị cho mọi bài toán. | Thống kê khuyết thiếu, trùng lặp, ngoại lai, chuỗi bẩn và rủi ro lược đồ. |
| `assumption_verification` | Kiểm định giả định thống kê / mô hình | Kiểm định giả thuyết, mô hình tuyến tính/tham số, phân cụm. | Kiểm tra tường minh phân phối chuẩn, đồng nhất phương sai, đa cộng tuyến hoặc rò rỉ. |
| `randomization_srm_check` | Kiểm tra ngẫu nhiên hóa & SRM | Thực nghiệm A/B và thử nghiệm ngẫu nhiên. | Kiểm định lệch tỷ lệ mẫu (SRM) và cân bằng biến nền giữa các nhánh. |
| `primary_effect_estimation` | Ước lượng hiệu ứng chính & độ bất định | Kiểm định giả thuyết và phân tích so sánh. | Báo cáo chênh lệch tuyệt đối/tương đối và khoảng tin cậy. |
| `statistical_significance_test` | Kiểm định ý nghĩa thống kê | Bài toán kiểm định giả thuyết. | Chạy kiểm định tham số/phi tham số phù hợp kèm hiệu chỉnh đa kiểm định nếu cần. |
| `sensitivity_robustness_check` | Phân tích độ nhạy & độ bền | Dữ liệu lệch nặng/có ngoại lai, A/B test, hoặc phân cụm. | Đánh giá độ ổn định kết luận khi bỏ ngoại lai, winsorize, đổi phương pháp hoặc đổi seed. |
| `heldout_test_evaluation` | Đánh giá trên tập test giữ lại | Phân loại và hồi quy có giám sát. | Báo cáo chỉ số tổng quát hóa trên tập test chưa chạm (kèm CV trên tập train). |
| `feature_importance_ranking` | Xếp hạng tầm quan trọng đặc trưng | Khi câu hỏi yêu cầu xác định yếu tố đóng góp chính. | Định lượng và xếp hạng mức đóng góp qua hệ số hoặc permutation importance. |
| `cluster_stability_validation` | Chọn số cụm & kiểm chứng độ ổn định | Bài toán phân cụm. | Chọn `k` theo chỉ số nội tại và kiểm tra độ ổn định cụm qua nhiều lần lấy mẫu/seed. |
| `subgroup_analysis` | Phân tích phân nhóm / phân tầng | Khi có biến phân tầng và cần kiểm tra tính đồng nhất hiệu ứng. | Kiểm tra hiệu ứng/hiệu năng theo từng tầng (vd. `device_type`, `contract_type`). |
| `other` | Hạng mục tùy biến mở rộng | Chỉ dùng khi cần hạng mục đặc thù ngoài danh sách. | Liệt kê cụ thể các hạng mục bổ sung trong `custom_deliverables`. |

**5. Ràng buộc phương pháp luận (`methodological_constraints`)**

| Mã ID | Ràng buộc | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `prevent_target_leakage` | Chống rò rỉ mục tiêu | Mô hình hóa có giám sát và quy trình dự báo. | Loại bỏ biến hậu kiểm và chỉ `fit` bộ điền khuyết/chuẩn hóa/mã hóa trên tập `train`. |
| `exclude_identifiers` | Loại bỏ mã định danh | Mọi tác vụ có cột ID. | Tuyệt đối không đưa cột định danh vào chuẩn hóa, phân cụm, tương quan hay mô hình. |
| `check_statistical_assumptions` | Kiểm tra giả định thống kê | Kiểm định giả thuyết và suy luận tham số. | Xác minh chuẩn, đồng phương sai hoặc cỡ mẫu trước khi tin dùng kiểm định tham số. |
| `handle_class_imbalance` | Xử lý mất cân bằng lớp | Phân loại có nhãn mục tiêu lệch. | Dùng chia tập phân tầng, trọng số lớp và thước đo nhạy mất cân bằng (PR-AUC, F1, Recall). |
| `require_sensitivity_analysis` | Bắt buộc phân tích độ nhạy | Phân phối đuôi nặng, nhiều ngoại lai hoặc phân cụm nhạy tham số. | Đối chiếu lại kết luận qua winsorize, loại ngoại lai hoặc kiểm định phi tham số. |
| `fix_random_seed` | Cố định hạt giống ngẫu nhiên | Mọi tác vụ có bước ngẫu nhiên. | Đặt `random_state` cố định (vd. `42`) cho chia tập, bootstrap, hoán vị và mô hình. |
| `no_causal_claim_without_experiment` | Không kết luận nhân quả từ dữ liệu quan sát | EDA, phân loại và phân cụm trên dữ liệu quan sát. | Giới hạn diễn giải ở mức tương quan/liên hệ trừ khi có thực nghiệm ngẫu nhiên hóa. |
| `other` | Ràng buộc tùy biến mở rộng | Chỉ dùng khi cần ràng buộc chuyên biệt ngoài danh sách. | Ghi cụ thể các ràng buộc bổ sung trong `custom_constraints`. |

</details>

### Stage 2 — Khảo sát & Lập hồ sơ dữ liệu (`rda describe-stage --stage 2` + `rda profile-data` / `rda exec-inspect` → `rda submit-profile`)
- **Công việc thực hiện:**
  1. Agent gọi `rda describe-stage --stage 2` (hoặc `--json-out`) để đọc **Danh mục bán mở Giai đoạn 2 (`v1.0`)**.
  2. Ở chế độ chuẩn, `rda profile-data` chạy profiler tất định **gắn ngữ cảnh `TaskSpec` từ GĐ1** để sinh `02_deterministic_profile.json` (thống kê mô tả gồm cả `zero_rate`, tương quan cao, cân bằng lớp mục tiêu & cân bằng nhóm kèm kiểm định SRM chi-square, cùng cảnh báo tự động như `POSSIBLE_ID_COLUMN`, `DUPLICATE_ROWS`, `HIGH_MISSINGNESS`, `STRING_WHITESPACE_OR_CASING`, `ZERO_INFLATION`, `SUSPECTED_LEAKAGE_CORRELATION`, `HIGH_MULTICOLLINEARITY`, `SCALE_DISPARITY`, `CLASS_IMBALANCE`, `GROUP_IMBALANCE_SRM`). Ngoài ra vẫn hỗ trợ `rda exec-inspect` cho kiểm tra định dạng tùy chỉnh hoặc chạy đối chứng baseline.
  3. Agent gắn vai trò ngữ nghĩa cho từng cột (`semantic_annotations`), ghi danh sách bất thường chuẩn hóa `structured_anomalies` (kèm `recommended_action`) và chốt `readiness_status` (`ready`, `ready_with_cleaning`, `blocked`) vào `02_data_profile.json`. Mọi lựa chọn `"other"` bắt buộc có `justification` và được đánh dấu `CATALOG_EXTENSION_USED`; `StageGatekeeper` cảnh báo nếu vai trò bị lệch giữa GĐ1–GĐ2 và **chặn cứng sang GĐ3** khi `readiness_status == "blocked"`.
- **Ý nghĩa:** Dữ liệu thực tế luôn ẩn chứa nhiều bẫy ngầm (ID dạng số, chuỗi bẩn hoa/thường, biến 0-inflated, rò rỉ hậu kiểm, chênh lệch thang đo hay lệch tỷ lệ mẫu SRM). Gắn kiểm tra tất định theo ngữ cảnh với danh mục bất thường–hành động chuẩn giúp phát hiện sớm mà vẫn mở lối cho ngoại lệ có giải trình.

<details>
<summary><strong>Cơ chế Sandbox ở Stage 2 (<code>rda exec-inspect</code>) — Vai trò, 3 chế độ & Cách chạy thử</strong></summary>

Ở Stage 2, bước "khám dữ liệu" có thể thực hiện theo **3 chế độ (`profiling_mode`)**:

| Chế độ (`profiling_mode`) | Lệnh CLI sử dụng | Khi nào nên dùng | Vai trò trong nghiên cứu RDA |
| :--- | :--- | :--- | :--- |
| `standardized_tool` (Mặc định) | `rda profile-data` | Hầu hết các tác vụ chuẩn: dùng profiler tất định gắn `TaskSpec` để không bỏ sót bẫy cơ bản. | **Nhóm chuẩn hóa RDA:** đảm bảo tính tất định 100% ở bước lấy bằng chứng dữ liệu giữa các lần chạy. |
| `hybrid` | `rda profile-data` **+** `rda exec-inspect` | Cần kiểm tra thêm bẫy nghiệp vụ đặc thù mà profiler cố định chưa phủ hết (vd. giá trị vô lý, trộn định dạng ngày, mâu thuẫn chéo giữa 2 cột). | **Lối mở an toàn:** giữ khung bằng chứng chuẩn nhưng không trói tay Agent trước dữ liệu lạ. |
| `ad_hoc_sandbox` | Chỉ `rda exec-inspect` | Khi chạy thực nghiệm đối chứng (ablation), không dùng profiler có sẵn mà để Agent tự viết code EDA. | **Nhóm đối chứng Baseline:** đo mức dao động tự nhiên của Agent khi tự khám phá dữ liệu không có công cụ chuẩn. |

**Sandbox (`SandboxExecutor`) làm gì khi chạy `rda exec-inspect`?**
1. **Cô lập tiến trình & giới hạn thời gian:** Chạy script Python trong subprocess riêng (`cwd = runs/<run_id>/workspace`), ép UTF-8 và áp dụng timeout mặc định `120s` (tùy chỉnh qua `--timeout`).
2. **Nạp dữ liệu gốc bất biến:** Script đọc dữ liệu qua `from rda.runtime import load_raw_dataframe` (từ biến môi trường `RDA_RAW_DATA_PATH`), tách biệt hoàn toàn với thư mục `prepared_data/` của Stage 4.
3. **Lưu vết kiểm toán (Audit Trail):** Tự động sao chép snapshot script thành `workspace/inspect_v{n}.py`, băm SHA-256, ghi lại `exit_code`, thời gian chạy và nhật ký vào `trace.jsonl`.

**Chạy thử nhanh trên một run đã có Stage 0 & Stage 1 (`runs/<run_id>/`):**

1. Tạo file `runs/<run_id>/workspace/tmp/check_logic.py` để kiểm tra điều kiện chéo giữa các cột (ví dụ trên tập A/B `ab_pricing_experiment.csv`):

```python
from rda.runtime import load_raw_dataframe

df = load_raw_dataframe()
bad_rev = df[(df["converted"] == 0) & (df["revenue_usd"] > 0)]
neg_dur = df[df["session_duration_sec"] < 0]
print("converted==0 nhung revenue>0:", len(bad_rev))
print("session_duration_sec < 0:", len(neg_dur))
```

2. Chạy script trong sandbox của `rda`:

```bash
rda exec-inspect --run <run_id> --script runs/<run_id>/workspace/tmp/check_logic.py
```

3. Khi nộp hồ sơ cuối cùng ở Stage 2 (`rda submit-profile`), đặt `"profiling_mode": "hybrid"` (nếu chạy sau `profile-data`) hoặc `"ad_hoc_sandbox"` (nếu chỉ chạy `exec-inspect`), và ghi nhận các phát hiện vừa kiểm chứng vào `structured_anomalies`.

</details>

<details>
<summary><strong>Tham chiếu Danh mục Bán mở Stage 2 (v1.0) — Bấm để mở rộng 4 danh mục</strong></summary>

> Danh sách các lựa chọn chuẩn do `rda describe-stage --stage 2` cung cấp để ổn định phân loại ngữ nghĩa cột, loại bất thường và hành động xử lý ở Giai đoạn 2 (`02_data_profile.json`). Nếu chọn `other` phải đi kèm `justification`.

**1. Vai trò ngữ nghĩa của cột (`semantic_annotations[*].semantic_role`)**

| Mã ID | Vai trò | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | Mã định danh | Cột chỉ dùng để nối bảng, khử trùng lặp hoặc tra cứu bản ghi. | Định danh duy nhất hoặc bán duy nhất (vd. `user_id`, `row_id`, `account_id`) loại khỏi mô hình hóa. |
| `target` | Biến mục tiêu / Kết quả chính | Nhãn mục tiêu trong học có giám sát hoặc KPI chính trong kiểm định giả thuyết. | Biến phụ thuộc hoặc chỉ số kết quả chính cần đánh giá. |
| `continuous_feature` | Đặc trưng liên tục | Tuổi, số tiền, thời lượng, số đếm hoặc đại lượng đo liên tục/tỷ lệ. | Đại lượng số trên thang đo liên tục phù hợp tính toán số học và chuẩn hóa. |
| `categorical_feature` | Đặc trưng phân loại danh nghĩa | Nhãn nhánh A/B (`variant`), kênh, vùng miền, loại thiết bị hoặc chuỗi rời rạc. | Biến rời rạc đại diện cho các nhóm, nhánh thử nghiệm hoặc phân loại không thứ tự. |
| `ordinal_feature` | Đặc trưng thứ bậc | Hạng thành viên, mức đánh giá (1–5), trình độ hoặc mức độ nghiêm trọng. | Biến rời rạc có thứ tự xếp hạng rõ ràng nhưng khoảng cách không nhất thiết đều nhau. |
| `datetime` | Mốc thời gian | Thời điểm sự kiện, ngày đăng ký hoặc kỳ quan sát. | Cột ngày/giờ dùng để sắp xếp, chia cửa sổ hoặc tách tập theo thời gian. |
| `potential_leakage` | Cột nghi rò rỉ dữ liệu | Cột có tương quan cực cao với mục tiêu hoặc phát sinh sau thời điểm kết quả. | Biến hậu kiểm, biến thay thế mục tiêu hoặc phái sinh tất định từ nhãn mục tiêu. |
| `drop_candidate` | Ứng viên loại bỏ | Cột hằng số, khuyết thiếu quá lớn (`>90%`) hoặc trùng lặp dư thừa thông tin. | Cột dư thừa, gần như không đổi hoặc thiếu thông tin nên loại bỏ. |
| `other` | Vai trò ngữ nghĩa khác (Mở rộng) | Chỉ dùng khi không có vai trò cố định nào phù hợp; bắt buộc ghi `justification`. | Ngữ nghĩa chuyên biệt ngoài danh sách chuẩn (vd. văn bản tự do, tọa độ địa lý, JSON). |

**2. Loại bất thường dữ liệu (`structured_anomalies[*].anomaly_type`)**

| Mã ID | Loại bất thường | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `missing_values` | Giá trị khuyết thiếu | Khi `missing_pct > 0` cần điền khuyết, tạo cờ thiếu hoặc loại cột. | Có giá trị rỗng, `null` hoặc `NaN` ở một hoặc nhiều cột. |
| `duplicate_rows` | Dòng trùng lặp | Khi `duplicate_rows > 0` làm sai lệch cỡ mẫu, chia tập hoặc sai số chuẩn. | Phát hiện các bản ghi giống hệt nhau trong tập dữ liệu. |
| `constant_or_near_constant` | Cột hằng số / gần hằng số | Cột không mang lại thông tin phân biệt giữa các bản ghi. | Cột chỉ có `<= 1` giá trị khác rỗng hoặc phương sai gần bằng 0. |
| `skewness` | Độ lệch phân phối nặng | Phân phối đuôi dài (`revenue`, `latency`, độ dài phiên) dễ làm méo kiểm định trung bình. | Cột số có độ bất đối xứng lớn (vd. `\|skewness\| > 2.0`). |
| `outliers` | Ngoại lai cực đoan | Tỷ lệ giá trị nằm ngoài rào IQR lớn (`>5%`) cần winsorize hoặc dùng thước đo bền. | Nhiều quan sát vượt ra ngoài ngưỡng `1.5*IQR`. |
| `zero_inflation` | Tập trung quá nhiều số 0 | Chỉ số bán liên tục (`chi tiêu`, `click`, `chuyển đổi`) có khối lượng 0 áp đảo. | Tỷ lệ giá trị bằng 0 rất cao (vd. `zero_rate >= 0.30`) làm méo trung bình/phương sai. |
| `suspected_leakage` | Nghi ngờ rò rỉ mục tiêu | Khi một đặc trưng bám sát bất thường hoặc bắt nguồn từ biến mục tiêu. | Đặc trưng có tương quan cực cao (`\|r\| >= 0.90`) hoặc phụ thuộc hậu kiểm với mục tiêu. |
| `high_multicollinearity` | Đa cộng tuyến cao | Cần lưu ý khi chạy hồi quy tuyến tính/logistic hoặc đánh giá tầm quan trọng biến. | Cặp biến đầu vào có tương quan tuyến tính mạnh (`\|r\| >= 0.85`). |
| `scale_disparity` | Chênh lệch thang đo lớn | Ảnh hưởng mô hình dựa trên khoảng cách (`K-Means`, `KNN`) hoặc có điều chuẩn. | Độ lệch chuẩn giữa các cột số chênh lệch nhiều bậc độ lớn (`>= 100` lần). |
| `group_imbalance_srm` | Lệch phân bổ nhóm / SRM | Thực nghiệm A/B hoặc nghiên cứu so sánh có tỷ lệ phân nhóm bất thường. | Kích thước các nhóm thử nghiệm lệch có ý nghĩa thống kê so với phân bổ cân bằng (`chi-square p < 0.001`). |
| `target_imbalance` | Mất cân bằng lớp mục tiêu | Phân loại cần chia tập phân tầng, trọng số lớp hoặc dùng PR-AUC/F1. | Lớp chiếm ưu thế có tỷ lệ quá cao (vd. `>= 80%`), dễ gây ảo giác accuracy. |
| `type_or_format_mismatch` | Sai lệch kiểu / định dạng | Phát hiện qua `exec-inspect` khi kiểu dữ liệu gốc không khớp ngữ nghĩa thật. | Số lưu dưới dạng chuỗi, lẫn định dạng ngày, mã lính canh (vd. `-999`) hoặc dư khoảng trắng. |
| `other` | Bất thường khác (Mở rộng) | Chỉ dùng khi không có loại cố định nào khớp; bắt buộc ghi `justification`. | Bất thường đặc thù miền dữ liệu ngoài danh sách chuẩn. |

**3. Hành động xử lý khuyến nghị (`structured_anomalies[*].recommended_action`)**

| Mã ID | Hành động khuyến nghị | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `drop_column` | Loại bỏ cột | Cột hằng số, khuyết thiếu quá nặng hoặc trùng lặp dư thừa. | Loại bỏ hoàn toàn cột trước khi mô hình hóa hoặc kiểm định. |
| `drop_duplicates` | Xóa dòng trùng lặp | Dòng trùng lặp làm phình cỡ mẫu hoặc rò rỉ giữa `train` và `test`. | Khử trùng lặp ở GĐ4 kèm đối soát chênh lệch số dòng. |
| `impute` | Điền khuyết giá trị | Đặc trưng có ích nhưng bị thiếu ở mức vừa phải. | Điền giá trị (vd. trung vị/mode trong `train`/CV, kèm cờ báo thiếu nếu cần). |
| `log_or_power_transform` | Biến đổi Log / Lũy thừa | Chỉ số lệch phải nặng hoặc mô hình giả định tuyến tính/chuẩn. | Áp dụng `log1p`, Box-Cox hoặc Yeo-Johnson để ổn định phương sai và giảm lệch. |
| `winsorize_or_clip` | Winsorize / Cắt ngưỡng ngoại lai | Giá trị cực đoan hợp lệ nhưng kéo lệch quá mức trung bình hay hồi quy. | Chặn giá trị biên theo phân vị (chỉ `fit` ngưỡng trên tập `train`). |
| `robust_or_nonparametric` | Dùng phương pháp bền / phi tham số | Phân phối lệch nặng, nhiều số 0 hoặc ngoại lai không muốn biến đổi. | Chọn Mann-Whitney U, Spearman, hồi quy Huber/quantile hoặc mô hình cây. |
| `scale_features` | Chuẩn hóa thang đo đặc trưng | Chênh lệch thang đo khi dùng K-Means, PCA, SVM hoặc hồi quy điều chuẩn. | Dùng `StandardScaler` hoặc `RobustScaler` (`fit` trên tập `train` ở GĐ4). |
| `encode_categorical` | Mã hóa biến phân loại / thứ bậc | Biến danh nghĩa hoặc thứ bậc cần chuyển sang số cho thuật toán. | Áp dụng one-hot, ordinal hoặc target encoding nhất quán giữa các tập. |
| `flag_leakage_exclude` | Đánh dấu rò rỉ & Loại trừ | Cột có dấu hiệu `suspected_leakage` đối với biến mục tiêu. | Loại bỏ tường minh khỏi tập đặc trưng đầu vào và kiểm tra độ nhạy nếu cần. |
| `reconcile_srm_or_reweight` | Đối soát SRM / Kiểm tra phân bổ | Khi có `group_imbalance_srm` rõ rệt trong thử nghiệm A/B hoặc nhóm so sánh. | Kiểm tra quy trình chia nhánh, cân bằng biến nền hoặc tạm dừng kết luận nhân quả. |
| `stratify_or_rebalance` | Chia tập phân tầng / Cân bằng lớp | Khi gặp `target_imbalance` trong phân loại có giám sát. | Dùng stratified split, class weight và thước đo nhạy lớp thiểu số (PR-AUC, F1). |
| `keep_and_document` | Giữ nguyên & Ghi chú | Biến thiên cấu trúc bình thường (vd. nhiều số 0 tự nhiên ở chi tiêu chuyển đổi). | Giữ nguyên cột và phân phối, chỉ ghi nhận làm bối cảnh phân tích. |
| `block_and_escalate` | Chặn luồng & Báo người dùng | Hỏng dữ liệu nghiêm trọng, mất cột mục tiêu/nhóm hoặc SRM nặng chưa rõ nguyên nhân. | Đặt `readiness_status='blocked'` và yêu cầu người dùng xác nhận/bổ sung trước GĐ3. |
| `other` | Hành động khác (Mở rộng) | Chỉ dùng khi các hành động cố định không bao phủ được bước xử lý; bắt buộc `justification`. | Biện pháp xử lý chuyên biệt ngoài danh sách chuẩn. |

**4. Trạng thái sẵn sàng dữ liệu (`readiness_status`)**

| Mã ID | Trạng thái | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `ready` | Sẵn sàng lập kế hoạch | Lược đồ sạch, không có lỗi chặn luồng và cột nhóm/mục tiêu hợp lệ. | Dữ liệu ổn định, hầu như không cần làm sạch thêm. |
| `ready_with_cleaning` | Sẵn sàng kèm làm sạch | Có khuyết thiếu, trùng lặp, lệch phân phối, lệch thang đo hoặc cần loại cột rò rỉ. | Có thể đi tiếp sang GĐ3 với điều kiện GĐ4 xử lý đúng các bất thường đã ghi nhận. |
| `blocked` | Bị chặn (Cần người dùng xử lý) | Thiếu/hỏng cột mục tiêu hoặc nhóm, SRM nghiêm trọng hoặc số dòng hợp lệ quá ít. | Cổng chặn cứng không cho sang GĐ3/GĐ4 cho tới khi khắc phục sự cố dữ liệu. |

</details>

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

## Danh sách 14 lệnh CLI `rda`

| Giai đoạn | Lệnh | Chức năng |
| :--- | :--- | :--- |
| **0** | `rda init-run` | Khởi tạo `runs/<run_id>/`, chọn `--mode interactive\|autonomous`, băm SHA-256 và xuất `00_raw_schema.json` |
| **—** | `rda status` | Xem `manifest.json`, các giai đoạn đã xong, phiên bản plan/duyệt và số lần retry/replan |
| **1** | `rda describe-stage` | In danh mục lựa chọn bán mở có phiên bản và tiêu chí chọn (`--stage 1`) |
| **1** | `rda submit-task-spec` | Kiểm định và lưu `01_task_spec.json` (xác minh phân hoạch cột và quy tắc danh mục) |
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
