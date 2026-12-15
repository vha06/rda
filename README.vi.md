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

### Stage 3 — Lập kế hoạch phân tích & Cổng duyệt (`rda describe-stage --stage 3` + `rda submit-plan` → `rda approve-plan` / `rda replan`)
- **Công việc thực hiện:**
  1. Agent chạy `rda describe-stage --stage 3 --run <run_id>` (hoặc `--task-type <type>`) để đọc **Danh mục bán mở Giai đoạn 3 (`v1.1`)** đã được tự động lọc gọn theo đúng loại bài toán của Stage 1 cùng **Playbook ghép mặc định**.
  2. Agent phân rã bài toán thành đồ thị thực thi không chu trình **DAG** (`03_plan_v{k}.json`), gồm các bước (`stage4_prep` / `stage5_execution`), `preprocessing_ops` ánh xạ từ Stage 2, danh sách phương pháp nguyên tử (`selected_methods`), `evaluation_metrics`, `assumptions_to_check` (`assumption_type` + phương án dự phòng), `split_strategy` (+ `split_details`), và `random_state` cố định. Mọi lựa chọn `"other"` đều bắt buộc giải trình/`custom_*`.
  3. `StageGatekeeper` chặn lỗi phụ thuộc ngược giai đoạn (`stage4_prep` phụ thuộc `stage5_execution`), và `VanillaPolicy` kiểm tra chéo với Stage 1 & Stage 2 (`STAGE2_ANOMALY_UNADDRESSED`, `STAGE1_DELIVERABLE_UNCOVERED`, `SEED_NOT_FIXED`, `STEP_METHOD_MISMATCH`, `CATALOG_EXTENSION_USED`).
  - **Cổng tương tác (`--mode interactive`, mặc định):** Agent dừng tại đây để trình bày tóm tắt `TaskSpec`, `DataProfile` và `AnalysisPlan` cho người dùng; `StageGatekeeper` khóa cứng Stage 4 cho đến khi có `rda approve-plan`.
  - **Chế độ tự chủ (`--mode autonomous`):** Tự động đi tiếp để phục vụ chạy lặp đo độ nhất quán (`pass^k`).
- **Ý nghĩa:** Đây là điểm phát sinh dao động phương pháp lớn nhất. Kết hợp danh mục phương pháp nguyên tử được lọc theo ngữ cảnh, đối soát tự động với Stage 1–2 và cổng duyệt với người dùng giúp giảm mạnh độ lệch giữa các lần chạy mà vẫn giữ lối mở `other` có kiểm soát.

<details>
<summary><strong>Tham chiếu Danh mục Bán mở Stage 3 (v1.1) — Bấm để mở rộng Playbook & 4 danh mục</strong></summary>

> Danh sách chuẩn do `rda describe-stage --stage 3 [--run <run_id> | --task-type <type>]` cung cấp cho `03_plan_v{k}.json`. Nếu chọn `other` phải đi kèm `justification` / `custom_methods` / `custom_metrics` / `split_strategy_justification`.

**Playbook ghép mặc định (Stage 1 + Stage 2 → Stage 3)**
1. Luôn đưa các `structured_anomalies` nghiêm trọng từ Stage 2 vào bước tiền xử lý Stage 4 (`DeduplicateRows`, `DropIdAndLeakage`, `NormalizeCategories`, `SimpleImputer`, `StandardScaler`/`RobustScaler`).
2. Giữ ranh giới Stage 4–Stage 5: làm sạch & chia tập ở Stage 4, còn thử nghiệm độ nhạy (`WinsorizedMeanSensitivity`, `OutlierExclusionSensitivity`, `LogTransformSensitivity`) chạy ở Stage 5.
3. Với `hypothesis_testing` có `treatment_or_group`: mở đầu bằng `ChiSquareSRM` + `CovariateBalanceCheck`; outcome nhị phân dùng `TwoProportionZTest`/`FisherExactTest`; outcome liên tục bị lệch/nhiều số 0 dùng `ShapiroWilk` + `LeveneTest` → `WelchTTest` + `MannWhitneyU` + `BootstrapCI`.
4. Với `classification`: dùng `stratified_train_test_cv` (`StratifiedTrainTestSplit`) trước khi `fit` biến đổi; khi có `target_imbalance` luôn ghép `roc_auc`, `pr_auc` và `f1_score`.
5. Với `regression`: dùng `random_train_test_cv` hoặc `time_based_split`; chạy `VIFCheck` nếu có `high_multicollinearity` và đánh giá bằng `rmse`, `mae`, `r2`.
6. Với `clustering`: chuẩn hóa (`StandardScaler`/`RobustScaler`) khi có `scale_disparity`, chọn `k` qua `SilhouetteAnalysis` và kiểm tra ổn định với `full_sample_with_bootstrap` (`bootstrap_ari`).
7. Chỉ dùng `other` khi không có lựa chọn cố định nào phù hợp, luôn kèm giải trình và cố định `random_state=42` cho các bước ngẫu nhiên.

**1. Phương pháp nguyên tử (`selected_methods` / `steps[*].method`)**

| Mã ID | Nhóm | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `DeduplicateRows` | Tiền xử lý & Chia tập | Khi Stage 2 báo `duplicate_rows > 0`. | Xóa các bản ghi trùng lặp chính xác ở Stage 4 kèm ghi nhận biến động số dòng. |
| `DropIdAndLeakage` | Tiền xử lý & Chia tập | Tập dữ liệu có cột `identifier`, `drop_candidate`, hoặc `potential_leakage`. | Loại bỏ cột định danh và cột rò rỉ hậu kiểm trước khi chia tập/huấn luyện. |
| `NormalizeCategories` | Tiền xử lý & Chia tập | Khi Stage 2 phát hiện `STRING_WHITESPACE_OR_CASING` hoặc `type_or_format_mismatch`. | Cắt khoảng trắng, chuẩn hóa chữ hoa/thường và hợp nhất nhãn phân loại. |
| `SimpleImputer` | Tiền xử lý & Chia tập | Đặc trưng có `missing_values` cần điền khuyết (chỉ `fit` trên tập `train` nếu học có giám sát). | Điền trung vị cho biến số và giá trị phổ biến nhất cho biến phân loại. |
| `StandardScaler` | Tiền xử lý & Chia tập | Mô hình dựa trên khoảng cách/tuyến tính có `scale_disparity` (chỉ `fit` trên `train`). | Chuẩn hóa Z-score về trung bình 0 và phương sai 1. |
| `RobustScaler` | Tiền xử lý & Chia tập | Khi có `scale_disparity` đi kèm lệch phân phối nặng hoặc nhiều ngoại lai. | Chuẩn hóa thang đo theo trung vị và khoảng tứ phân vị IQR. |
| `OneHotEncoder` | Tiền xử lý & Chia tập | Biến danh nghĩa ít/vừa nhãn cần mã hóa sang số (`fit` trên `train` nếu có giám sát). | Mã hóa nhị phân one-hot kèm `handle_unknown='ignore'`. |
| `StratifiedTrainTestSplit` | Tiền xử lý & Chia tập | Bài toán phân loại có giám sát (đặc biệt khi `target_imbalance`), đặt `random_state=42`. | Chia tập `train`/`test` giữ nguyên tỷ lệ lớp nhãn mục tiêu. |
| `RandomTrainTestSplit` | Tiền xử lý & Chia tập | Bài toán hồi quy không phụ thuộc thứ tự thời gian, đặt `random_state=42`. | Chia ngẫu nhiên đều thành tập huấn luyện và tập kiểm tra giữ lại. |
| `TimeBasedSplit` | Tiền xử lý & Chia tập | Có cột `time_index` dự đoán tương lai từ dữ liệu quá khứ. | Chia theo mốc thời gian sao cho tập test luôn xảy ra sau tập train. |
| `ChiSquareSRM` | Giả định & Cân bằng | Mọi thử nghiệm A/B hoặc nghiên cứu đối chứng có `treatment_or_group`. | Kiểm định Chi-square goodness-of-fit phát hiện lệch tỷ lệ phân bổ nhánh (SRM). |
| `CovariateBalanceCheck` | Giả định & Cân bằng | Kiểm tra các biến nền trước can thiệp có cân bằng giữa các nhánh hay không. | So sánh phân bố biến nền giữa các nhóm qua Chi-square hoặc Mann-Whitney. |
| `ShapiroWilk` | Giả định & Cân bằng | Trước khi tin dùng kiểm định tham số cỡ mẫu nhỏ hoặc giả định chuẩn phần dư. | Kiểm định độ lệch chuẩn hóa (normality) của mẫu số hoặc phần dư. |
| `LeveneTest` | Giả định & Cân bằng | Khi so sánh biến liên tục giữa hai hay nhiều nhóm. | Kiểm tra tính đồng nhất phương sai để chọn Welch hay pooled variance. |
| `VIFCheck` | Giả định & Cân bằng | Khi Stage 2 báo `high_multicollinearity` giữa các biến dự báo tuyến tính/logistic. | Đo hệ số phóng đại phương sai VIF trước khi diễn giải hệ số mô hình. |
| `TwoProportionZTest` | Kiểm định & Độ nhạy | So sánh tỷ lệ chuyển đổi/nhị phân giữa hai nhánh đủ cỡ mẫu. | Kiểm định Z tiệm cận cho chênh lệch hai tỷ lệ độc lập. |
| `ChiSquareTest` | Kiểm định & Độ nhạy | Kiểm tra tính độc lập giữa các biến phân loại hoặc từ 2 nhóm trở lên. | Kiểm định Chi-square trên bảng tần số chéo. |
| `FisherExactTest` | Kiểm định & Độ nhạy | Bảng 2x2 tần số nhỏ hoặc chạy đối chứng song hành với `TwoProportionZTest`. | Tính p-value chính xác siêu bội cho bảng ngẫu nhiên 2x2. |
| `WelchTTest` | Kiểm định & Độ nhạy | So sánh trung bình hai nhóm không cần giả định phương sai bằng nhau. | Kiểm định t Welch hai mẫu với phương sai khác biệt. |
| `MannWhitneyU` | Kiểm định & Độ nhạy | Phân phối lệch nặng, nhiều số 0, thứ bậc hoặc nhiều ngoại lai. | Kiểm định phi tham số dựa trên thứ hạng, bền vững trước đuôi dài. |
| `BootstrapCI` | Kiểm định & Độ nhạy | Ước lượng khoảng tin cậy cho trung bình lệch hoặc mức nâng tương đối (`random_state=42`). | Tính khoảng tin cậy bằng phương pháp lấy mẫu lại bootstrap. |
| `PermutationTest` | Kiểm định & Độ nhạy | Kiểm chứng độ nhạy phi phân phối cho chênh lệch trung bình/trung vị (`random_state=42`). | Hoán vị ngẫu nhiên nhãn nhóm để ước lượng p-value thực nghiệm hai phía. |
| `WinsorizedMeanSensitivity` | Kiểm định & Độ nhạy | Biến liên tục có giá trị cực đoan (chạy tại Stage 5). | Đánh giá lại khác biệt nhóm sau khi chặn ngưỡng phân vị (vd. bách phân vị 99). |
| `OutlierExclusionSensitivity` | Kiểm định & Độ nhạy | Kiểm chứng xem kết luận có phụ thuộc vào vài điểm ngoại lai hay không (Stage 5). | So sánh kết quả chính khi có và không có các quan sát ngoại lai. |
| `LogTransformSensitivity` | Kiểm định & Độ nhạy | Biến tài chính/thời lượng dương lệch phải nặng hoặc nhiều số 0 (Stage 5). | Chạy kiểm định đối chiếu trên thang đo `log1p`. |
| `HolmBonferroni` | Kiểm định & Độ nhạy | Khi kiểm định đồng thời nhiều chỉ số hoặc nhiều phân nhóm con. | Hiệu chỉnh p-value theo quy tắc bậc thang Holm-Bonferroni kiểm soát FWER. |
| `LogisticRegression` | Mô hình có giám sát | Mô hình tuyến tính dễ diễn giải làm baseline cho phân loại. | Hồi quy logistic điều chuẩn xuất xác suất và log-odds dễ giải thích. |
| `RandomForestClassifier` | Mô hình có giám sát | Phân loại phi tuyến bắt tương tác biến bảng (`random_state=42`). | Tập hợp cây quyết định bagging bền vững với thang đo đơn điệu và ngoại lai. |
| `GradientBoostingClassifier` | Mô hình có giám sát | Mô hình cây tăng cường cho tập nhỏ–vừa (`n_rows < 10,000`; `random_state=42`). | Bộ phân loại Gradient Boosting học tuần tự giảm sai số phần dư. |
| `HistGradientBoostingClassifier` | Mô hình có giám sát | Bộ phân loại boosting mặc định cho tập trung–lớn (`n_rows >= 10,000`, theo khuyến nghị chính thức của scikit-learn; `random_state=42`). Vẫn giữ Stage 4 `0` missing khi đối chiếu đa mô hình. | Bộ phân loại Gradient Boosting dựa trên histogram (cảm hứng LightGBM) chạy nhanh ở quy mô lớn. |
| `RidgeRegression` | Mô hình có giám sát | Hồi quy tuyến tính dễ diễn giải, ổn định khi có đa cộng tuyến. | Hồi quy OLS có phạt L2 giúp co hệ số các biến tương quan cao. |
| `RandomForestRegressor` | Mô hình có giám sát | Hồi quy phi tuyến dữ liệu bảng bền với phân phối lệch (`random_state=42`). | Mô hình rừng ngẫu nhiên dự đoán giá trị liên tục không cần giả định tuyến tính. |
| `HistGradientBoostingRegressor` | Mô hình có giám sát | Mô hình hồi quy cây boosting mặc định bên cạnh `RidgeRegression` và `RandomForestRegressor` (`random_state=42`; tối ưu cho `n_rows >= 10,000`). | Bộ hồi quy Gradient Boosting dựa trên histogram cho dữ liệu bảng có cấu trúc. |
| `PermutationImportance` | Mô hình có giám sát | Khi Stage 1 yêu cầu `feature_importance_ranking` (`random_state=42`). | Đo mức sụt giảm hiệu năng trên tập test/CV khi xáo trộn từng đặc trưng. |
| `DescriptiveSummaryStats` | Phân cụm & EDA | Tính bảng mô tả theo tầng, trung vị/IQR, tương quan Spearman/Pearson trong EDA. | Tổng hợp mô tả phân phối và tương quan phi nhân quả. |
| `KMeans` | Phân cụm & EDA | Phân nhóm dữ liệu số đã chuẩn hóa thành k cụm hình cầu (`random_state=42`). | Thuật toán phân cụm theo tâm cụm k-means. |
| `HierarchicalClustering` | Phân cụm & EDA | Đối chiếu cấu trúc cụm theo liên kết phân cấp với KMeans. | Phân cụm phân cấp tích tụ (vd. Ward linkage) không phụ thuộc hạt giống tâm. |
| `SilhouetteAnalysis` | Phân cụm & EDA | Chọn số cụm tối ưu k và đánh giá độ tách biệt/liên kết cụm. | Đánh giá Silhouette, Davies-Bouldin và Calinski-Harabasz theo các mức k. |
| `PCA` | Phân cụm & EDA | Khám phá cấu trúc đa cộng tuyến hoặc các trục phương sai chính sau chuẩn hóa. | Phép chiếu trực giao tuyến tính tóm tắt phương sai giải thích được. |
| `other` | Mở rộng tùy biến | Chỉ dùng khi không có phương pháp Stage 3 nào phù hợp (vd. `CoxPH`, `LightGBM`, `DBSCAN`); bắt buộc giải trình. | Phương pháp chuyên biệt ghi trong `custom_methods` hoặc `custom_method_name` kèm `justification`. |

**2. Thước đo đánh giá (`evaluation_metrics`)**

| Mã ID | Phạm vi | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `roc_auc` | Phân loại | Đánh giá khả năng phân tách độc lập ngưỡng cho phân loại nhị phân. | Diện tích dưới đường cong ROC. |
| `pr_auc` | Phân loại | Bắt buộc nên dùng khi `target_imbalance` làm ROC-AUC lạc quan giả tạo. | Diện tích dưới đường cong Precision-Recall. |
| `f1_score` | Phân loại | Cân bằng precision và recall tại ngưỡng quyết định khi lớp lệch. | Trung bình điều hòa giữa Precision và Recall. |
| `precision` | Phân loại | Khi chi phí báo nhầm dương tính giả cao. | Tỷ lệ dự đoán dương tính là đúng thực tế. |
| `recall` | Phân loại | Khi bỏ sót ca dương tính (vd. churn/gian lận) gây tốn kém. | Tỷ lệ ca dương tính thật được phát hiện đúng. |
| `accuracy` | Phân loại | Chỉ dùng khi các lớp cân bằng (không dùng đơn lẻ nếu có `target_imbalance`). | Tỷ lệ dự đoán đúng trên toàn bộ mẫu. |
| `rmse` | Hồi quy | Thước đo hồi quy tiêu chuẩn nhấn mạnh sai số lớn. | Căn bậc hai sai số toàn phương trung bình. |
| `mae` | Hồi quy | Thước đo hồi quy bền vững khi biến mục tiêu có đuôi dài/ngoại lai. | Sai số tuyệt đối trung bình trên đúng đơn vị gốc. |
| `r2` | Hồi quy | Định lượng tỷ lệ phương sai giải thích được trên tập kiểm tra giữ lại. | Hệ số xác định R^2. |
| `p_value` | Kiểm định / EDA | Mọi kiểm định giả thuyết thống kê và kiểm tra SRM/cân bằng. | Xác suất quan sát thống kê cực đoan ít nhất bằng thực tế dưới H0. |
| `effect_size_abs` | Kiểm định / EDA | Định lượng độ lớn thực tiễn (chênh lệch tuyệt đối tỷ lệ hoặc trung bình). | Hiệu số trực tiếp giữa nhóm can thiệp và đối chứng. |
| `effect_size_rel` | Kiểm định giả thuyết | Báo cáo mức tăng trưởng tương đối (%) so với nhóm chuẩn. | Tỷ lệ thay đổi tương đối (`(treatment - control) / control`). |
| `confidence_interval` | Kiểm định / Hồi quy | Đính kèm biên độ bất định cùng ước lượng điểm. | Khoảng tin cậy 95% quanh hiệu ứng ước lượng. |
| `silhouette_score` | Phân cụm | Thước đo chính đánh giá độ tách biệt/gắn kết cụm để chọn k. | Điểm Silhouette trung bình trong đoạn `[-1, 1]`. |
| `davies_bouldin` | Phân cụm | Thước đo phụ kiểm tra chất lượng cụm (càng nhỏ càng tách biệt). | Tỷ số tương đồng trung bình giữa mỗi cụm với cụm gần nhất. |
| `calinski_harabasz` | Phân cụm | Tiêu chí tỷ số phương sai đánh giá độ cô đặc cụm lồi (càng cao càng tốt). | Tỷ lệ phân tán giữa các cụm trên phân tán nội cụm. |
| `bootstrap_ari` | Phân cụm | Kiểm chứng độ ổn định cụm qua nhiều lần lấy mẫu bootstrap/đổi seed. | Chỉ số Rand hiệu chỉnh (ARI) trung bình đo mức lặp lại phân cụm. |
| `other` | Mở rộng tùy biến | Chỉ dùng khi cần thước đo đặc thù ngoài danh sách (vd. `Brier score`, `NDCG`, `C-index`). | Thước đo bổ sung liệt kê trong `custom_metrics`. |

**3. Chiến lược chia tập & Xác thực (`split_strategy`)**

| Mã ID | Chiến lược | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `stratified_train_test_cv` | Chia tập phân tầng + CV | Phân loại có giám sát (đặc biệt khi lớp mục tiêu lệch). | Giữ lại tập test phân tầng trước, sau đó chạy `StratifiedKFold` chỉ trên tập train. |
| `random_train_test_cv` | Chia ngẫu nhiên + CV | Hồi quy không phụ thuộc thời gian hoặc phân loại cân bằng. | Giữ lại tập test ngẫu nhiên (`random_state=42`) và chạy `KFold` trên tập train. |
| `time_based_split` | Chia theo mốc thời gian | Dữ liệu có `time_index` không được rò rỉ tương lai vào quá khứ. | Tách train trước mốc cắt thời gian và test hoàn toàn sau mốc cắt. |
| `group_kfold` | Chia tách theo thực thể nhóm | Thực thể (`user`/`account`) lặp nhiều dòng không được xuất hiện ở cả train lẫn test. | Chia tập tách rời hoàn toàn giữa các nhóm thực thể. |
| `full_sample_inference` | Suy luận trên toàn bộ mẫu sạch | Kiểm định A/B hoặc EDA khám phá không huấn luyện mô hình dự báo ngoài mẫu. | Phân tích toàn bộ tập đã làm sạch kèm kiểm tra cân bằng và SRM. |
| `full_sample_with_bootstrap` | Toàn mẫu + Bootstrap ổn định | Phân cụm hoặc khám phá cấu trúc không giám sát cần kiểm định độ ổn định. | Huấn luyện cụm trên dữ liệu đã chuẩn hóa và đo ARI qua các mẫu bootstrap. |
| `other` | Chiến lược tùy biến (Mở rộng) | Chỉ dùng khi cần sơ đồ xác thực đặc thù; bắt buộc ghi `split_strategy_justification`. | Quy trình chia tập/xác thực tùy chỉnh có giải trình. |

**4. Nhóm giả định cần kiểm chứng (`assumptions_to_check[*].assumption_type`)**

| Mã ID | Giả định | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `sample_ratio_mismatch` | Lệch tỷ lệ mẫu (SRM) | Thử nghiệm A/B và nghiên cứu phân nhóm ngẫu nhiên. | Kiểm tra tỷ lệ phân bổ thực tế so với kỳ vọng bằng Chi-square. |
| `covariate_balance` | Cân bằng biến nền trước can thiệp | Kiểm tra các nhánh thử nghiệm có cân bằng biến nền hay không. | Xác minh biến nền không gây nhiễu phân bổ nhóm. |
| `normality` | Phân phối chuẩn / Phần dư chuẩn | Kiểm định trung bình tham số hoặc hồi quy OLS. | Kiểm tra độ chuẩn (`ShapiroWilk`, độ lệch) kèm phương án phi tham số dự phòng. |
| `homogeneity_of_variance` | Đồng nhất phương sai | So sánh chỉ số liên tục giữa nhiều nhóm. | Kiểm tra bằng `LeveneTest` với phương án dự phòng Welch/rank test. |
| `no_target_leakage` | Không rò rỉ mục tiêu & train/test | Mọi bài toán dự báo hoặc dữ liệu có cảnh báo `suspected_leakage`. | Xác nhận đã loại bỏ biến hậu kiểm và chỉ `fit` biến đổi trên tập train. |
| `multicollinearity` | Đa cộng tuyến thấp | Khi Stage 2 báo `HIGH_MULTICOLLINEARITY` hoặc dùng mô hình tuyến tính/khoảng cách. | Kiểm tra VIF/tương quan và dự phòng bằng Ridge hoặc chọn biến. |
| `class_imbalance` | Độ cân bằng lớp mục tiêu | Phân loại có lớp thiểu số bị lệch. | Dùng chia tập phân tầng, trọng số lớp và thước đo `PR-AUC`/`F1`. |
| `feature_scale_uniformity` | Đồng đều thang đo đặc trưng | Khi Stage 2 báo `SCALE_DISPARITY` trước `KMeans`, `PCA` hoặc hồi quy điều chuẩn. | Dùng `StandardScaler` hoặc `RobustScaler` tránh một cột lấn át khoảng cách. |
| `cluster_stability` | Độ ổn định phân cụm | Mọi bài toán phân cụm để chắc chắn cụm không do nhiễu khởi tạo ngẫu nhiên. | Kiểm chứng độ lặp lại cụm qua `bootstrap_ari` và phương pháp liên kết khác. |
| `other` | Giả định khác (Mở rộng) | Chỉ dùng cho giả định chuyên biệt ngoài danh sách (vd. proportional hazards, tính dừng). | Kiểm tra giả định tùy biến kèm `justification`. |

</details>

### Stage 4 — Tiền xử lý & Chuẩn bị dữ liệu (`rda exec-prep`)
- **Công việc thực hiện:** Agent viết `prep.py` (ưu tiên dùng các hàm chuẩn tất định chống rò rỉ trong `rda.runtime` như `deduplicate_rows`, `drop_columns`, `normalize_string_columns`, `stratified_train_test_split`, `fit_impute_train_test`, `fit_scale_train_test`, `fit_encode_onehot_train_test`, hoặc tự viết logic đặc thù kèm `record_prep_step`) và thực thi trong `SandboxExecutor`. Trước mỗi lần chạy, `prepared_data/` được làm sạch; khi chạy xong, `rda` tự tính `PrepDiffSummary` (biến động dòng/cột, `output_columns`, SHA-256 file dữ liệu), `SplitInfo`, `prep_steps`, và thực hiện kiểm toán tự động **`PrepAudit`** (`LEAKAGE_COLUMN_REMAINING`, `ID_COLUMN_REMAINING`, `DUPLICATES_REMAINING`, `TRAIN_TEST_SCHEMA_MISMATCH`, `TRAIN_TEST_OVERLAP`, `SPLIT_SEED_MISSING`, `STAGE3_PREP_OP_UNEXECUTED`) lưu vào `04_prep_result.json`.
- **Ý nghĩa:** Thu hẹp khoảng trống *lệch giữa kế hoạch Stage 3 và code Stage 4 (Plan–Execution Drift)*: các hàm chuẩn hóa giúp nhiều lần chạy ra cùng một dữ liệu sạch bit-for-bit, kỷ luật chỉ `fit` trên `train` chặn rò rỉ dữ liệu, và `PrepAudit` phát hiện tự động nếu còn sót cột ID/leakage hay trùng dòng `train`/`test`.

<details>
<summary><strong>Hàm tiền xử lý chuẩn hóa Stage 4 (<code>rda.runtime</code>) &amp; Kiểm toán tự động PrepAudit — Bấm để mở rộng</strong></summary>

**1. Bộ hàm chuẩn tất định & chống rò rỉ trong `rda.runtime` (tự ghi vết vào `prep_steps.json`)**

| Hàm / Mã thao tác (`PrepOpId`) | Vai trò & Đảm bảo chống rò rỉ / nhất quán |
| :--- | :--- |
| `deduplicate_rows(df)` (`drop_duplicates`) | Xóa dòng trùng chính xác, đặt lại chỉ mục tất định và ghi chênh lệch số dòng. |
| `drop_columns(df, cols, op=...)` (`drop_column` / `flag_leakage_exclude`) | Loại cột định danh hoặc nghi rò rỉ và lưu vết danh sách cột đã bỏ. |
| `normalize_string_columns(df, cols, case="lower")` (`normalize_strings`) | Cắt khoảng trắng thừa, gom khoảng trắng kép, chuẩn hóa hoa/thường và giữ nguyên `NaN`. |
| `stratified_train_test_split` / `random_train_test_split` (`train_test_split`) | Chia tập với `random_state=42`, reset index và trả về `split_meta` chuẩn. |
| `fit_impute_train_test` (`impute`) | Chỉ học median/mean/mode từ `train_df` rồi áp dụng cho cả `train_df` và `test_df`. |
| `fit_scale_train_test` (`scale_features`) | Chỉ `fit` `StandardScaler` / `RobustScaler` trên `train_df` rồi chuẩn hóa 2 tập. |
| `fit_encode_onehot_train_test` (`encode_categorical`) | Chỉ `fit` `OneHotEncoder(handle_unknown='ignore')` trên `train_df`, cố định thứ tự cột. |
| `record_prep_step(op, columns, details, justification)` (`other`) | Lối mở ghi vết cho phép biến đổi pandas tùy biến (bắt buộc `justification` nếu chọn `other`). |

**2. Kiểm toán toàn vẹn dữ liệu tự động (`PrepAudit` + `validate_stage4`)**
- `LEAKAGE_COLUMN_REMAINING`: cảnh báo nếu vẫn còn sót cột nghi rò rỉ trong `prepared_data/`.
- `ID_COLUMN_REMAINING`: cảnh báo nếu còn sót cột ID dù Stage 1 bật `exclude_identifiers`.
- `DUPLICATES_REMAINING`: cảnh báo nếu vẫn còn dòng trùng dù Stage 3 đã lên kế hoạch khử trùng lặp.
- `TRAIN_TEST_SCHEMA_MISMATCH` & `TRAIN_TEST_OVERLAP`: cảnh báo nếu `train`/`test` lệch cột hoặc có dòng trùng rò rỉ giữa hai tập.
- `SPLIT_SEED_MISSING` & `STAGE3_PREP_OP_UNEXECUTED`: cảnh báo nếu thiếu `random_state` trong `split_meta.json` hoặc bỏ sót thao tác `preprocessing_ops` đã chốt ở Stage 3.

</details>

### Stage 5 — Thực thi Phân tích & Khai phá (`rda exec-analysis`)
- **Công việc thực hiện:** Trước khi chạy `analysis.py` trong `SandboxExecutor`, `rda exec-analysis` tự động xóa sạch `artifacts/`, `metrics_ledger.json` và `assumption_checks.json` cũ. Agent chạy kiểm định, phân cụm hoặc huấn luyện mô hình trên đúng dữ liệu đã hash ở Stage 4 — ưu tiên dùng các helper tất định trong `rda.runtime` (`run_srm_check`, `run_binary_ab_tests`, `run_continuous_ab_tests`, `evaluate_binary_classifier`, `evaluate_regressor`, `evaluate_kmeans_clustering`) hoặc tự viết code tùy biến kèm `record_metric(...)`, `record_table(...)` và `record_assumption_check(...)`. Khi chạy xong, `rda` xác minh lại mã SHA-256 của `prepared_data/` và chạy **`ExecutionAudit`** (`PREP_HASH_MISMATCH`, `NON_FINITE_METRIC_VALUE`, `NON_CANONICAL_METRIC_KEY`, `METRIC_LEDGER_BLOATED`, `STAGE3_STEP_UNCOVERED`, `STAGE3_ASSUMPTION_UNCHECKED`, `FAILED_ASSUMPTION_NO_FALLBACK`) lưu vào `05_execution_outputs.json`.
  - **Local Code Retry vs. Bounded Re-plan:** Lỗi cú pháp/kỹ thuật được sửa cục bộ ngay trong Stage 4/5 (`attempts[]`) mà không đổi kế hoạch; ngược lại, khi phát hiện giả định thống kê bị vi phạm (vd. dữ liệu lệch nặng làm méo t-test), Agent ghi nhận `status="failed"` kèm `fallback_triggered` hoặc gọi `rda replan` kèm `ReplanTrigger` (bị giới hạn bởi `max_replans`), làm mới lại Stage 4–6 theo kế hoạch mới.
- **Ý nghĩa:** Tránh sót artifact cũ giữa các lần thử lại, triệt tiêu hiện tượng tự đặt tên chỉ số lung tung (`Metric key Jaccard`), gắn kiểm định giả định với phương án dự phòng tường minh, và đảm bảo mọi số liệu Stage 5 đều khớp đúng dữ liệu Stage 4.

<details>
<summary><strong>Hàm phân tích chuẩn hóa Stage 5 (<code>rda.runtime</code>) &amp; Kiểm toán tự động ExecutionAudit — Bấm để mở rộng</strong></summary>

**1. Bộ hàm phân tích &amp; kiểm tra giả định tất định trong `rda.runtime`**

| Hàm hỗ trợ | Kết quả chuẩn hóa &amp; Kiểm tra giả định đi kèm |
| :--- | :--- |
| `run_srm_check(df, group_col, ...)` | Ghi `n_total`, `n_<group>`, `srm_chi2_stat`, `srm_chi2_p_value` + kiểm tra `sample_ratio_mismatch` (`ChiSquareSRM`). |
| `run_binary_ab_tests(...)` | Ghi `<out>_<ctrl>_rate`, `<out>_<treat>_rate`, `<out>_abs_diff`, `<out>_rel_lift`, `<out>_z_p_value`, `<out>_fisher_p_value`. |
| `run_continuous_ab_tests(..., random_state=42)` | Tự chạy `ShapiroWilk` (`normality`) &amp; `LeveneTest` (`homogeneity_of_variance`); xuất Welch, Mann-Whitney U, Bootstrap CI 95% và Winsorized Welch. |
| `evaluate_binary_classifier(..., cv=5, random_state=42)` | Stratified CV trên `train` + đánh giá `test` (`cv_roc_auc_mean`, `test_roc_auc`, `test_pr_auc`, `test_f1`, `test_precision`, `test_recall`). |
| `evaluate_regressor(..., cv=5, random_state=42)` | KFold CV RMSE trên `train` + đánh giá `test` (`cv_rmse_mean`, `test_rmse`, `test_mae`, `test_r2`). |
| `evaluate_kmeans_clustering(X, k_range=..., random_state=42)` | Quét `k` (lưu bảng `clustering_k_sweep`), ghi `cluster_stability` bootstrap ARI và các chỉ số nội tại. |
| `record_assumption_check(assumption_type, status, method, ...)` | Lối mở ghi kiểm tra giả định tùy biến (bắt buộc `justification` nếu chọn `other`). |

**2. Kiểm toán tự động hậu thực thi (`ExecutionAudit` + `validate_stage5`)**
- `PREP_HASH_MISMATCH`: dữ liệu trong `prepared_data/` bị thay đổi so với Stage 4 (`04_prep_result.json`).
- `NON_FINITE_METRIC_VALUE` &amp; `NON_CANONICAL_METRIC_KEY`: phát hiện chỉ số `NaN`/`Inf` hoặc tên khóa không chuẩn `snake_case`.
- `METRIC_LEDGER_BLOATED`: cảnh báo nếu ghi >50 chỉ số đơn lẻ (khuyến nghị gom bảng qua `record_table()`).
- `STAGE3_STEP_UNCOVERED` &amp; `STAGE3_ASSUMPTION_UNCHECKED`: kiểm tra các `step_id` và `assumptions_to_check` từ Stage 3 đã được phủ đủ hay chưa.
- `FAILED_ASSUMPTION_NO_FALLBACK`: cảnh báo giả định `failed` nhưng thiếu `fallback_triggered`.

</details>

### Stage 6 — Tổng hợp nhận định & Kiểm toán bằng chứng (`rda describe-stage --stage 6` + `rda submit-report`)
- **Công việc thực hiện:**
  1. Agent gọi `rda describe-stage --stage 6` để xem **Danh mục bán mở Giai đoạn 6 (`v1.0`)**.
  2. Tổng hợp `ExecutionOutputs` thành báo cáo `FinalReport` (`06_final_report.json` và `06_final_report.md`), gán `overall_verdict` (`supported`, `partially_supported`, `not_supported`, `inconclusive`, `other`), bộ nhãn kết luận có cấu trúc cho từng `AnalyticalClaim` (`claim_type`, `support_level`, `effect_direction`, `confidence_level`), khóa dẫn chứng `evidence_keys` + giá trị chính xác `cited_values`, mục `limitations` trung thực và `recommendations`.
  3. `rda` tự động kiểm toán **cả sự tồn tại của khóa (`evidence_coverage_rate`) lẫn độ chính xác của giá trị số trích dẫn (`cited_value_fidelity_rate` theo ngưỡng sai số làm tròn)**, xuất thêm bảng tổng hợp giả định Stage 5 + cột `Match` trong Markdown, và cảnh báo `CITED_VALUE_MISMATCH`, `MISSING_EVIDENCE_KEYS`, `CLAIM_WITHOUT_EVIDENCE`, `CAUSAL_OVERCLAIM_WARNING` (khi quy kết nhân quả trên dữ liệu quan sát), `EMPTY_LIMITATIONS_WITH_FAILED_ASSUMPTIONS`, `CATALOG_EXTENSION_USED`.
- **Ý nghĩa:** Chặn đứng hiện tượng "ảo giác thống kê" (trích dẫn sai hoặc phóng đại số liệu so với Stage 5), đo được độ nhất quán ở chính tầng kết luận cuối cùng (`overall_verdict_agreement`, `claim_conclusions_jaccard`), và khép kín chuỗi truy vết từ dữ liệu thô tới quyết định.

<details>
<summary><strong>Tham chiếu Danh mục Bán mở Stage 6 (v1.0) &amp; Kiểm toán Giá trị Số — Bấm để mở rộng</strong></summary>

> Bộ nhãn kết luận chuẩn do `rda describe-stage --stage 6` cung cấp cho `06_final_report.json`. Nếu chọn `other` phải đi kèm giải trình (`overall_verdict_justification` hoặc `justification`).

**1. Kết luận tổng thể (`overall_verdict`)**

| Mã ID | Nhãn | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `supported` | Giả thuyết / Mục tiêu được ủng hộ | Các kiểm định chính đạt giả định/độ nhạy hoặc mô hình đạt tiêu chí tập kiểm tra rõ ràng. | Bằng chứng thực nghiệm chính ủng hộ nhất quán giả thuyết hoặc mục tiêu dự báo. |
| `partially_supported` | Ủng hộ một phần | Chỉ số chính đạt nhưng chỉ số phụ chưa rõ, hoặc kiểm tra độ nhạy làm giảm độ chắc chắn. | Một số khía cạnh có bằng chứng tin cậy, khía cạnh khác trung tính hoặc kèm điều kiện giới hạn. |
| `not_supported` | Không được ủng hộ | Kiểm định cho kết quả âm/không ý nghĩa hoặc mô hình không vượt baseline. | Bằng chứng thực nghiệm cho thấy không có hiệu ứng hoặc trái chiều giả thuyết. |
| `inconclusive` | Chưa đủ cơ sở kết luận | Cỡ mẫu nhỏ, vi phạm SRM nghiêm trọng, cụm không ổn định hoặc kết quả mâu thuẫn. | Dữ liệu hoặc giả định bị vi phạm ngăn cản việc rút ra kết luận chắc chắn. |
| `other` | Kết luận tùy biến (Mở rộng) | Chỉ dùng khi không có nhãn chuẩn nào phản ánh đúng kết quả báo cáo. | Khung kết luận chuyên biệt ngoài danh sách; bắt buộc ghi `overall_verdict_justification`. |

**2. Loại nhận định (`claims[*].claim_type`)**

| Mã ID | Nhãn | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `primary_finding` | Phát hiện chính | Nhận định cốt lõi trả lời trực tiếp mục tiêu chính Stage 1. | Kết quả chính về biến mục tiêu, hiệu năng mô hình hoặc cấu trúc phân cụm. |
| `secondary_finding` | Phát hiện phụ | Nhận định về KPI phụ (vd. `revenue_usd` đi cùng tỷ lệ chuyển đổi) hoặc xếp hạng biến. | Kết quả bổ trợ trên biến phụ hoặc tầm quan trọng đặc trưng. |
| `assumption_and_quality` | Kiểm định giả định &amp; Chất lượng dữ liệu | Báo cáo tình trạng SRM, cân bằng biến nền, chuẩn hóa, phương sai hoặc rò rỉ. | Bằng chứng về tính hợp lệ của giả định thực nghiệm và chất lượng dữ liệu. |
| `sensitivity_check` | Phân tích độ nhạy &amp; Độ bền | Chứng minh kết luận chính có giữ vững qua các phép thử độ bền hay không. | Đối chiếu dưới winsorize, loại ngoại lai, kiểm định phi tham số hoặc lấy mẫu lại. |
| `subgroup_finding` | Phát hiện theo phân nhóm | Nhận định riêng cho một tầng dữ liệu như `device_type` hay `contract_type`. | Khác biệt hiệu ứng hoặc phân tích chi tiết theo từng phân khúc. |
| `other` | Loại nhận định khác (Mở rộng) | Chỉ dùng khi không có thẻ `claim_type` chuẩn nào phù hợp. | Vai trò nhận định chuyên biệt ngoài danh sách; bắt buộc ghi `justification`. |

**3. Mức độ ủng hộ bằng chứng (`claims[*].support_level`)**

| Mã ID | Nhãn | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `strong_support` | Ủng hộ mạnh | p-value thấp hoặc hiệu năng tập kiểm tra cao và ổn định qua phép thử độ nhạy. | Bằng chứng định lượng rõ ràng, nhất quán giữa phân tích chính và độ nhạy. |
| `moderate_or_tentative` | Ủng hộ vừa phải / Dè dặt | Tín hiệu đúng hướng hoặc cận ngưỡng nhưng còn nhiễu hay vướng lưu ý giả định. | Có xu hướng nhưng cần thận trọng khi diễn giải vì cỡ hiệu ứng nhỏ hoặc sai lệch nhẹ. |
| `no_significant_effect` | Không có hiệu ứng có ý nghĩa | Khoảng tin cậy chứa 0 hoặc p-value vượt xa ngưỡng ý nghĩa. | Kết quả null cho thấy dữ liệu chưa ghi nhận khác biệt đáng kể. |
| `inconclusive_or_conflicting` | Chưa rõ / Mâu thuẫn | Kiểm định tham số và phi tham số cho kết quả trái ngược do ngoại lai/lệch chuẩn. | Thiếu đồng thuận giữa các phương pháp hoặc giả định thống kê bị phá vỡ. |
| `refuted` | Bị bác bỏ / Bằng chứng ngược chiều | Kết quả có ý nghĩa theo chiều ngược lại hoặc giả định nền tảng thất bại rõ rệt. | Bằng chứng thực nghiệm bác bỏ trực tiếp giả thuyết ban đầu. |
| `other` | Mức ủng hộ tùy biến (Mở rộng) | Chỉ dùng khi không có mức `support_level` chuẩn nào phù hợp. | Đánh giá bằng chứng chuyên biệt ngoài danh sách; bắt buộc ghi `justification`. |

**4. Chiều hiệu ứng (`claims[*].effect_direction`) &amp; 5. Độ tin cậy (`claims[*].confidence_level`)**

| Trường | Mã ID | Khi nào sử dụng | Mô tả |
| :--- | :--- | :--- | :--- |
| `effect_direction` | `positive` | Hiệu số ước lượng hoặc tương quan mang dấu dương / tăng trưởng. | Tác động dương, nâng tỷ lệ/trung bình hoặc cải thiện chỉ số mục tiêu. |
| `effect_direction` | `negative` | Hiệu số ước lượng hoặc tương quan mang dấu âm / suy giảm. | Tác động âm, giảm chỉ số hoặc quan hệ nghịch biến. |
| `effect_direction` | `neutral_or_none` | Chênh lệch gần bằng 0 hoặc không có khác biệt thực chất. | Tác động trung tính, không phân biệt được với 0. |
| `effect_direction` | `not_applicable` | Chỉ số tổng hợp như ROC-AUC mô hình, điểm Silhouette phân cụm hoặc p-value SRM. | Thước đo không mang chiều tăng/giảm (hiệu năng mô hình, chẩn đoán cụm/SRM). |
| `confidence_level` | `high` | Phân tích chính và độ nhạy đồng thuận cao, toàn vẹn dữ liệu đã xác minh. | Độ tin cậy cao, đủ cỡ mẫu và thỏa mãn kiểm định giả định. |
| `confidence_level` | `medium` | Kết quả hợp lý nhưng có một số giới hạn phụ được ghi nhận rõ. | Độ tin cậy trung bình, có lưu ý nhẹ về phân phối lệch hoặc phân tầng nhỏ. |
| `confidence_level` | `low` | Tín hiệu khám phá ban đầu, vi phạm giả định hoặc phương sai lớn. | Độ tin cậy thấp, cần thu thập thêm dữ liệu hoặc kiểm chứng lại. |

</details>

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
| **1** | `rda describe-stage` | In danh mục lựa chọn bán mở có phiên bản và tiêu chí chọn (`--stage 1\|2\|3\|6`; hỗ trợ `--run` / `--task-type` ở Stage 3) |
| **1** | `rda submit-task-spec` | Kiểm định và lưu `01_task_spec.json` (xác minh phân hoạch cột và quy tắc danh mục) |
| **2** | `rda profile-data` | Tính `02_deterministic_profile.json` cùng các cảnh báo chất lượng dữ liệu tự động |
| **2** | `rda exec-inspect` | Chạy script khảo sát tự do trong sandbox (phục vụ chế độ đối chứng baseline) |
| **2** | `rda submit-profile` | Lưu chú giải ngữ nghĩa và trạng thái sẵn sàng dữ liệu (`02_data_profile.json`) |
| **3** | `rda submit-plan` | Kiểm tra DAG hợp lệ và lưu kế hoạch ban đầu `03_plan_v1.json` |
| **3** | `rda approve-plan` | Ghi nhận sự xác nhận của người dùng cho kế hoạch hiện hành trước GĐ4 ở chế độ `interactive` |
| **3** | `rda replan` | Ghi nhận `ReplanTrigger`, tăng phiên bản plan và vô hiệu hóa trạng thái GĐ4–6 |
| **4** | `rda exec-prep` | Chạy script tiền xử lý trong sandbox, tự động tính `PrepDiffSummary`, `SplitInfo` & `PrepAudit` |
| **5** | `rda exec-analysis` | Chạy script phân tích/khai phá trong sandbox, xác minh mã băm Stage 4, thu `metrics_ledger.json`, `assumption_checks`, `ExecutionAudit` & artifacts |
| **6** | `rda submit-report` | Đối chiếu `evidence_keys` và kiểm toán trung thực giá trị số `cited_values` với Stage 5, kiểm tra kết luận nhân quả và xuất `06_final_report.md` |
| **Eval** | `rda compare-runs` | So sánh 2+ lượt chạy độc lập qua từng giai đoạn (Jaccard, hash, phương sai/CV số liệu) |

---

## Sử dụng cùng AI Agent

1. Nạp hoặc tham chiếu Agent Skill tại [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) (hoặc gõ lệnh `/rda` trong khung chat) — kèm tài liệu tham chiếu schema & quy ước đặt tên tại [`.agents/skills/reliable-data-agent/references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) — để Agent làm việc đúng quy trình 6 giai đoạn và hợp đồng CLI `rda`.
2. Trong các script GĐ4 & GĐ5, sử dụng các helper tất định từ [`src/rda/runtime.py`](src/rda/runtime.py):
   - **Stage 4 (Tiền xử lý):** `load_raw_dataframe()`, `deduplicate_rows()`, `drop_columns()`, `normalize_string_columns()`, `stratified_train_test_split()`, `random_train_test_split()`, `fit_impute_train_test()`, `fit_scale_train_test()`, `fit_encode_onehot_train_test()`, `record_prep_step()`, `save_prepared_dataframe()`, `save_train_test()`
   - **Stage 5 (Phân tích & Khai phá):** `load_prepared_data()`, `record_metric()`, `record_table()`, `record_assumption_check()`, `canonicalize_model_name()`, `run_srm_check()`, `run_binary_ab_tests()`, `run_continuous_ab_tests()`, `run_vif_check()`, `evaluate_binary_classifier()`, `evaluate_regressor()`, `run_permutation_importance()`, `evaluate_kmeans_clustering()`, `load_run_context()`

---

## Thực nghiệm Đối chứng & Nhánh lưu trữ Baseline

- Phiên bản nền Phase 1 được lưu trữ nguyên bản tại nhánh `vanila` (`be6caa9`) để phục vụ các thí nghiệm đối chứng (ablation studies).
- Trong thực nghiệm chạy mù đối chứng 3 mốc (`3 × vanila` → `3 × Hà v1` → `3 × Hà v2`) trên bộ dữ liệu thực tế Kaggle *Credit Risk Dataset* (`32,581 × 12`, xem chi tiết tại [`docs/report/credit_risk_vanila_vs_ha_experiment.md`](docs/report/credit_risk_vanila_vs_ha_experiment.md)):
  - **Stage 3 (`Selected methods Jaccard`):** tăng `0.5946 → 0.7659 → 0.844` (`+41.9%` so với `vanila`), đồng thuận `1.0` ở `split_strategy` và `assumptions`.
  - **Stage 4 (`Prepared shape` & `Output hash agreement`):** tăng `0.3333 → 0.6667 → 1.0`, đạt `0` giá trị thiếu và **trùng khớp SHA-256 bit-for-bit** cho `train.parquet` / `test.parquet` / `split_meta.json` trên cả `3/3` lượt ở `Hà v2`.
  - **Stage 5 (`Metric key Jaccard` & Ổn định số liệu):** nhảy từ `0.1001 → 0.1393 → 0.6169` (gấp **6.2×** `vanila`), thu được `24` metric số dùng chung `3/3` (`18/24` đạt `Std = 0.0, CV = 0.0`), `max_vif = 3.796917` (`CV = 0.0`), và `HistGradientBoosting` đạt `test ROC-AUC = 0.945359` (`CV = 0.0`).
  - **Stage 6 (Trung thực bằng chứng):** `Cited evidence Jaccard` nhảy `0.0809 → 0.1076 → 0.5021` (gấp **6.2×**), kiểm toán đạt `100%` độ trung thực số liệu (`107/107` ở `v1`, `122/122` ở `v2`, `0` sai lệch).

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
- [`docs/report/credit_risk_vanila_vs_ha_experiment.md`](docs/report/credit_risk_vanila_vs_ha_experiment.md) — Báo cáo thực nghiệm đối chứng tính nhất quán (`vanila` vs. nâng cấp Stage 1–6 trên Credit Risk Dataset)
- [`.agents/skills/reliable-data-agent/SKILL.md`](.agents/skills/reliable-data-agent/SKILL.md) — Hướng dẫn vận hành chuẩn (lệnh `/rda`) và [`references/schemas_and_conventions.md`](.agents/skills/reliable-data-agent/references/schemas_and_conventions.md) tài liệu tra cứu schema
- `src/rda/` — Mã nguồn chính (`cli.py`, `runtime.py`, `catalogs/`, `schemas/`, `core/`, `tools/`, `policies/`, `eval/`)
- `tests/` — Bộ kiểm thử tự động (`pytest`)

---

## Tiến độ phát triển

- [x] **Phase 1 (Hoàn thành — lưu trữ trên nhánh `vanila` @ `be6caa9`):** Bộ gói Python & CLI `rda` 6 giai đoạn (+ GĐ0), `StageGatekeeper`, `SandboxExecutor`, `VanillaPolicy`, `compare-runs`, 3 tập dữ liệu pilot và bộ test nền.
- [x] **Phase 2A (Hoàn thành — Nâng cấp Tính nhất quán Stage 1–6):** Chế độ `interactive`/`autonomous` kèm cổng duyệt kế hoạch Stage 3, Agent Skill `/rda`, Danh mục bán mở có phiên bản (`v1.0` cho Stage 1, 2, 6; `v1.1` cho Stage 3 với `HistGradientBoosting`), profiler gắn với ngữ cảnh tác vụ & sandbox `hybrid`, các helper tất định Stage 4–5 trong `rda.runtime` (gồm `canonicalize_model_name`, `run_vif_check`, `run_permutation_importance`), `PrepAudit` / `ExecutionAudit`, kiểm toán trung thực giá trị số `cited_value_fidelity_rate`, mở rộng `compare-runs` (bổ sung bảng thống kê metric xuất hiện `>=2` lượt), bộ test `pytest` (`31/31` passed) và báo cáo thực nghiệm 3 mốc (`docs/report/credit_risk_vanila_vs_ha_experiment.md`).
- [ ] **Phase 2B (Tiếp theo):** Hoàn thiện `ConsistencyPolicy` (xử lý dao động đặt tên `step_id` và gắn nhãn `claim_type` ở Stage 6).
- [ ] **Phase 3 (Dự kiến):** Mở rộng chính sách cho *Độ bền bỉ (Robustness)*, *Khả năng dự đoán (Predictability)* và *Tính an toàn (Safety)*.
