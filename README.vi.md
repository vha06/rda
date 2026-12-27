[English](README.md) | [Tiếng Việt](README.vi.md)

# Reliable Data-Agent (`rda`)

[![Python >=3.10](https://img.shields.io/badge/Python-%3E%3D3.10-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f.svg)](LICENSE)
[![Agent Skill: /rda](https://img.shields.io/badge/Agent%20Skill-%2Frda-0e7490)](.agents/skills/reliable-data-agent/SKILL.md)
[![Process-Level Reliability](https://img.shields.io/badge/Focus-Process--Level%20Reliability-0f2942)](#tại-sao-cần-rda)

**Khung quy trình 6 giai đoạn (+ Giai đoạn 0 nạp dữ liệu tất định), bộ công cụ CLI chạy sandbox và Agent Skill (`/rda`) cho Phân tích & Khai phá Dữ liệu dạng bảng đáng tin cậy cùng AI Agent.**

`rda` tách bạch rõ **phần suy luận tự chủ của Agent** (hiểu tác vụ, lập kế hoạch DAG, viết mã xử lý/phân tích, tổng hợp nhận định) khỏi **bộ công cụ tất định** (trích xuất lược đồ thật, profiling, kiểm soát chuyển giai đoạn, chạy mã trong sandbox cô lập, băm SHA-256 lưu vết nguồn gốc và so sánh độ nhất quán đa lượt chạy).

### Mục lục
- [Tại sao cần RDA?](#tại-sao-cần-rda)
- [Cách hoạt động](#cách-hoạt-động)
- [Giai đoạn & Ý nghĩa](#giai-đoạn--ý-nghĩa)
- [Hướng dẫn cài đặt](#hướng-dẫn-cài-đặt)
- [Cách sử dụng cùng AI Agent](#cách-sử-dụng-cùng-ai-agent)
- [Danh sách 14 lệnh CLI `rda`](#danh-sách-14-lệnh-cli-rda)
- [Thực nghiệm Đối chứng](#thực-nghiệm-đối-chứng)
- [Cấu trúc dự án](#cấu-trúc-dự-án)
- [Phạm vi, Hạn chế & Hướng phát triển](#phạm-vi-hạn-chế--hướng-phát-triển)
- [Đóng góp & Phản hồi](#đóng-góp--phản-hồi)
- [Tác giả, Giấy phép & Trích dẫn](#tác-giả-giấy-phép--trích-dẫn)
- [Tài liệu tham khảo](#tài-liệu-tham-khảo)

---

## Tại sao cần RDA?

- **Thách thức của Tác tử Dữ liệu tự chủ:** Các AI Agent dựa trên LLM có thể phân rã tác vụ, gọi công cụ và thực thi mã ở mức tự chủ L2–L3 (*Zhu et al., 2025*). Tuy nhiên, dữ liệu thực tế thường được thu thập cho vận hành chứ chưa sẵn sàng cho AI (*Data Readiness*: định dạng lẫn lộn, ngữ nghĩa ngầm, trùng lặp, bẫy rò rỉ hậu kiểm).
- **Sai lệch tích lũy khi chạy tự do:** Khi không có khung quy trình, mỗi quyết định trung gian (chọn biến, chia tập, xử lý dữ liệu, chọn mô hình) đều có thể dao động mạnh qua các lần chạy — dẫn tới kết luận nghe có vẻ hợp lý nhưng **khác nhau giữa các lần thực thi**, **thiếu hậu thuẫn số liệu** và **khó truy vết**.
- **Tiếp cận của RDA — Độ tin cậy cấp quy trình (*Process-Level Reliability*):** Thay vì chỉ kiểm tra báo cáo ở bước cuối, `rda` thiết kế cơ chế kiểm soát, xác minh và lưu vết ngay trong 6 giai đoạn phân tích, bám theo 4 chiều Độ tin cậy Tác tử (*Rabanser et al., 2026*: **Tính nhất quán**, **Độ bền vững**, mở rộng sang **Khả năng dự đoán** & **Tính an toàn**) cùng hai trụ cột nền tảng cho phân tích dữ liệu: **Tính bám sát bằng chứng (*Groundedness*)** và **Khả năng truy vết (*Traceability*)**.

---

## Cách hoạt động

![Sơ đồ khối quy trình 6 giai đoạn của RDA](docs/assets/rda_workflow_vi.svg)

### Đầu vào & Đầu ra từng giai đoạn

- **`Stage 0` (Nạp dữ liệu):** Dữ liệu bảng thô (`CSV`/`Parquet`) + yêu cầu người dùng → `00_raw_schema.json` (tên cột thật, `dtype`, 5 dòng mẫu, `SHA-256`).
- **`Stage 1` (Định hình tác vụ):** `00_raw_schema.json` + câu hỏi → `01_task_spec.json` (`task_type`, biến mục tiêu, phân hoạch đủ vai trò cột).
- **`Stage 2` (Khảo sát dữ liệu):** Dữ liệu thô + `01_task_spec.json` → `02_deterministic_profile.json` và `02_data_profile.json` (bất thường, ngữ nghĩa, `readiness_status`).
- **`Stage 3` (Lập kế hoạch):** `01_task_spec.json` + `02_data_profile.json` → `03_plan_v{k}.json` (DAG không chu trình, phương pháp, giả định, `split_strategy`); có thể lặp lại qua `03_replan_trigger_v{k}.json` khi `rda replan`.
- **`Stage 4` (Tiền xử lý):** Dữ liệu thô + `03_plan_v{k}.json` (đã duyệt ở `interactive`) → `04_prep_result.json` + `workspace/prepared_data/` (`train`/`test`/`split_meta`, `PrepAudit`, `SHA-256`).
- **`Stage 5` (Thực thi & Khai phá):** `workspace/prepared_data/` + `03_plan_v{k}.json` → `05_execution_outputs.json` + `workspace/metrics_ledger.json` (`assumption_checks`, `ExecutionAudit`, bảng/biểu đồ).
- **`Stage 6` (Tổng hợp & Kiểm toán):** `05_execution_outputs.json` + `metrics_ledger.json` → `06_final_report.json` + `06_final_report.md` (kèm `evidence_audit` & `cited_value_fidelity_rate`).

### Các cơ chế bảo vệ cốt lõi
- **`StageGatekeeper`**: Chặn nhảy cóc giai đoạn, xác minh cột được nêu đều tồn tại trong dữ liệu thật, kiểm tra `AnalysisPlan` là DAG không chu trình, khóa duyệt kế hoạch với người dùng ở chế độ `interactive` và giới hạn cứng `max_replans`.
- **`SandboxExecutor`**: Chạy script tiền xử lý và phân tích do Agent viết trong tiến trình tách biệt với cấu hình UTF-8 và timeout.
- **`RunManager` & `trace.jsonl`**: Lưu toàn bộ hiện vật từng giai đoạn, bản chụp script, mã băm SHA-256 và lịch sử các lần chạy vào `runs/<run_id>/`.
- **Lớp chính sách cắm/rút (`PolicyHooks`)**: Kiểm tra tính nhất quán xuyên suốt các giai đoạn (`validate_stage1`–`validate_stage6`) và cho phép cắm thêm các chính sách độ tin cậy tùy biến khi mở rộng hệ thống.

---

## Giai đoạn & Ý nghĩa

Mỗi giai đoạn tách bạch **phần Agent suy luận** khỏi **phần công cụ kiểm định và khóa vết tất định**, để xử lý từng nguồn dao động và lỗi đặc thù trong phân tích dữ liệu tự động:

### `Stage 0` — Nạp dữ liệu tất định

**Lệnh:** `rda init-run`

- Tạo thư mục cô lập `runs/<run_id>/`, sao chép nguyên bản dữ liệu nguồn và tính mã băm `SHA-256`.
- Trích xuất tất định tên cột thật, `dtype`, null/unique cùng 5 dòng mẫu vào `00_raw_schema.json`.

> **Ý nghĩa:** Giữ bất biến dữ liệu nguồn và buộc Agent neo chặt vào đúng lược đồ thật ngay từ đầu, tránh bịa tên biến.

---

### `Stage 1` — Định hình tác vụ

**Lệnh:** `rda describe-stage --stage 1` → `rda submit-task-spec`

- Theo **Danh mục bán mở (`v1.0`)**, Agent chọn `task_type`, `inference_goal`, `required_deliverables`, `methodological_constraints` và phân vai phủ kín **mọi cột** trong `column_roles` (vẫn giữ lối thoát `other` kèm giải trình).
- `StageGatekeeper` xác minh mọi cột đều tồn tại và phân hoạch không sót/trùng lặp.

> **Ý nghĩa:** Triệt tiêu dao động phạm vi và vai trò biến giữa các lần chạy mà vẫn không bó cứng dữ liệu lạ.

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

---

### `Stage 2` — Khảo sát & Lập hồ sơ dữ liệu

**Lệnh:** `rda describe-stage --stage 2` + `rda profile-data` / `rda exec-inspect` → `rda submit-profile`

- Chạy `rda profile-data` gắn ngữ cảnh `TaskSpec` để phát hiện tự động các bẫy dữ liệu (thiếu, trùng, chuỗi bẩn, `zero_inflation`, rò rỉ hậu kiểm, đa cộng tuyến, lệch thang đo, SRM); hỗ trợ thêm sandbox `rda exec-inspect` (`hybrid` / `ad_hoc_sandbox`).
- Agent gắn nhãn ngữ nghĩa, bất thường và hành động theo **Danh mục bán mở (`v1.0`)**, chốt `readiness_status` (`blocked` sẽ chặn cứng sang Stage 3).

> **Ý nghĩa:** Phát hiện sớm các bẫy ngầm trong dữ liệu thật theo cùng một thước đo, đồng thời vẫn mở lối kiểm tra tùy biến có giải trình.

<details>
<summary><strong>Cơ chế Sandbox ở Stage 2 (<code>rda exec-inspect</code>) — Vai trò, 3 chế độ & Cách chạy thử</strong></summary>

Ở Stage 2, bước "khám dữ liệu" có thể thực hiện theo **3 chế độ (`profiling_mode`)**:

| Chế độ (`profiling_mode`) | Lệnh CLI sử dụng | Khi nào nên dùng | Lợi ích khi sử dụng |
| :--- | :--- | :--- | :--- |
| `standardized_tool` (Mặc định) | `rda profile-data` | Hầu hết các tác vụ chuẩn: dùng profiler tất định gắn `TaskSpec` để không bỏ sót bẫy cơ bản. | Đảm bảo bằng chứng dữ liệu nhất quán 100% giữa các lần chạy. |
| `hybrid` | `rda profile-data` **+** `rda exec-inspect` | Cần kiểm tra thêm bẫy nghiệp vụ đặc thù mà profiler cố định chưa phủ hết (vd. giá trị vô lý, trộn định dạng ngày, mâu thuẫn chéo giữa 2 cột). | Giữ khung kiểm tra chuẩn đồng thời linh hoạt trước dữ liệu đặc thù. |
| `ad_hoc_sandbox` | Chỉ `rda exec-inspect` | Khi người dùng muốn Agent tự viết hoàn toàn script khám phá dữ liệu riêng trong sandbox cô lập. | Tự do kiểm tra tùy biến mà vẫn giữ lưu vết SHA-256 và giới hạn thời gian. |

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

---

### `Stage 3` — Lập kế hoạch phân tích & Cổng duyệt

**Lệnh:** `rda describe-stage --stage 3` + `rda submit-plan` → `rda approve-plan` / `rda replan`

- Theo **Danh mục bán mở (`v1.1`)** đã lọc theo `task_type` và **Playbook**, Agent lập **DAG không chu trình** (`03_plan_v{k}.json`) gồm bước Stage 4/5, `preprocessing_ops`, phương pháp nguyên tử, thước đo, giả định + dự phòng, `split_strategy` và `random_state` cố định.
- Ở `--mode interactive`, luồng dừng chờ người dùng duyệt qua `rda approve-plan`; ở `--mode autonomous`, hệ thống tự động chạy xuyên suốt không cần dừng duyệt.

> **Ý nghĩa:** Kiểm soát điểm phát sinh dao động phương pháp lớn nhất bằng danh mục chuẩn, kiểm tra chéo Stage 1–2 và cổng duyệt con người trước khi thực thi.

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

---

### `Stage 4` — Tiền xử lý & Chuẩn bị dữ liệu

**Lệnh:** `rda exec-prep`

- Chạy `prep.py` trong `SandboxExecutor` bằng các hàm tất định chống rò rỉ trong `rda.runtime` (khử trùng, bỏ cột ID/rò rỉ, chuẩn hóa chuỗi, chia tập và chỉ `fit` impute/scale/encode trên `train`).
- Tự động tính chênh lệch dòng/cột, băm `SHA-256` và chạy kiểm toán **`PrepAudit`** (sót ID/rò rỉ, trùng dòng, lệch schema hoặc chồng lấn `train`/`test`).

> **Ý nghĩa:** Giảm *Plan–Execution Drift*, chặn rò rỉ dữ liệu và giúp nhiều lần chạy hội tụ về cùng một dữ liệu sạch tái lập được.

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

---

### `Stage 5` — Thực thi Phân tích & Khai phá

**Lệnh:** `rda exec-analysis`

- Xóa artifact cũ rồi chạy `analysis.py` trong sandbox trên đúng dữ liệu đã hash ở Stage 4 bằng các helper tất định (`rda.runtime`), ghi sổ `metrics_ledger.json` và `assumption_checks`.
- Xác minh lại `SHA-256` cùng **`ExecutionAudit`**; tách rõ *local code retry* (lỗi cú pháp) khỏi *bounded replan* (`rda replan` khi vi phạm giả định).

> **Ý nghĩa:** Ngăn sót kết quả cũ, chuẩn hóa tên khóa chỉ số và gắn chặt mọi kiểm định giả định với phương án dự phòng tường minh.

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

---

### `Stage 6` — Tổng hợp nhận định & Kiểm toán bằng chứng

**Lệnh:** `rda describe-stage --stage 6` + `rda submit-report`

- Theo **Danh mục bán mở (`v1.0`)**, Agent lập `FinalReport` (`overall_verdict`, nhãn `claim`, `evidence_keys`, `cited_values`, `limitations`, `recommendations`).
- `rda` tự kiểm toán độ phủ khóa (`evidence_coverage_rate`), đối chiếu số học trực tiếp với Stage 5 (`cited_value_fidelity_rate`), cảnh báo suy diễn nhân quả (`CAUSAL_OVERCLAIM_WARNING`) và xuất `06_final_report.md`.

> **Ý nghĩa:** Chặn ảo giác số liệu, ổn định kết luận cuối cùng giữa các lần chạy và khép kín chuỗi truy vết từ dữ liệu thô đến khuyến nghị.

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

## Hướng dẫn cài đặt

### 1. Tải mã nguồn & Cài đặt (Editable Mode)
Yêu cầu Python `>=3.10` (`pydantic`, `typer`, `pandas`, `numpy`, `pyarrow`, `scipy`, `scikit-learn`).

```bash
git clone https://github.com/vha06/rda.git
cd rda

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

### 3. Dữ liệu mẫu để chạy thử (Tùy chọn)
3 tập CSV mẫu (`seed=42`) đã được tạo sẵn trong `datasets/`. Nếu muốn sinh lại:
```bash
python datasets/generate_pilot_datasets.py
```

### 4. Chạy bộ kiểm thử
```bash
pytest -v
```

---

## Cách sử dụng cùng AI Agent

### 1. Kích hoạt Agent Skill (`/rda`)
- Bộ skill nằm sẵn tại [`.agents/skills/reliable-data-agent/`](.agents/skills/reliable-data-agent/SKILL.md) (gồm hướng dẫn quy trình `SKILL.md` và tài liệu tra cứu schema `references/schemas_and_conventions.md`).
- Khi mở repo này trên các AI Coding Agent hỗ trợ Agent Skills (như **Antigravity**, **Claude Code**, **Cursor**, **Codex CLI**, v.v.), Agent sẽ tự nhận diện skill `/rda`. Để dùng trên dự án khác, chỉ cần sao chép thư mục `.agents/skills/reliable-data-agent/` và cài đặt CLI `rda` trong môi trường Python.

### 2. Hai chế độ vận hành
- **`interactive` (Mặc định khi làm việc cùng người dùng):** Agent chạy từ `Stage 0` đến `Stage 3`, trình bày tóm tắt `TaskSpec`, `DataProfile` và kế hoạch `AnalysisPlan` rồi **dừng chờ bạn xác nhận** (`rda approve-plan`) trước khi chạy mã tiền xử lý và mô hình hóa.
- **`autonomous`:** Chạy xuyên suốt `Stage 0 → Stage 6` không dừng duyệt — phù hợp cho đánh giá lặp nhiều lượt (`rda compare-runs`).

### 3. Ví dụ Prompt mẫu
```text
Sử dụng skill /rda để phân tích tập dữ liệu datasets/ecommerce_churn.csv:
xác định các yếu tố ảnh hưởng đến khả năng rời bỏ (churn), xây dựng và đánh giá
mô hình dự đoán rủi ro rời bỏ, đồng thời đề xuất khuyến nghị vận hành.
```

Sau khi hoàn tất, toàn bộ kết quả và hồ sơ kiểm toán của phiên chạy được lưu cô lập trong `runs/<run_id>/`:
- `06_final_report.md` & `06_final_report.json`: Báo cáo phân tích cuối cùng kèm kết quả kiểm toán bằng chứng.
- `workspace/metrics_ledger.json`: Sổ cái toàn bộ chỉ số định lượng xuất từ Stage 5 (nguồn đối chiếu 100% số liệu).
- `trace.jsonl` & `manifest.json`: Nhật ký vết thực thi, mã băm `SHA-256` và bản chụp toàn bộ script đã chạy.

### 4. Đo độ nhất quán giữa nhiều lượt chạy (Tùy chọn)
```bash
rda compare-runs --runs run_01 run_02 run_03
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
| **2** | `rda exec-inspect` | Chạy script khảo sát dữ liệu tùy biến trong sandbox cô lập |
| **2** | `rda submit-profile` | Lưu chú giải ngữ nghĩa và trạng thái sẵn sàng dữ liệu (`02_data_profile.json`) |
| **3** | `rda submit-plan` | Kiểm tra DAG hợp lệ và lưu kế hoạch ban đầu `03_plan_v1.json` |
| **3** | `rda approve-plan` | Ghi nhận sự xác nhận của người dùng cho kế hoạch hiện hành trước GĐ4 ở chế độ `interactive` |
| **3** | `rda replan` | Ghi nhận `ReplanTrigger`, tăng phiên bản plan và vô hiệu hóa trạng thái GĐ4–6 |
| **4** | `rda exec-prep` | Chạy script tiền xử lý trong sandbox, tự động tính `PrepDiffSummary`, `SplitInfo` & `PrepAudit` |
| **5** | `rda exec-analysis` | Chạy script phân tích/khai phá trong sandbox, xác minh mã băm Stage 4, thu `metrics_ledger.json`, `assumption_checks`, `ExecutionAudit` & artifacts |
| **6** | `rda submit-report` | Đối chiếu `evidence_keys` và kiểm toán trung thực giá trị số `cited_values` với Stage 5, kiểm tra kết luận nhân quả và xuất `06_final_report.md` |
| **Eval** | `rda compare-runs` | So sánh 2+ lượt chạy độc lập qua từng giai đoạn (Jaccard, hash, phương sai/CV số liệu) |

---

## Thực nghiệm Đối chứng

### 4 chỉ số đo lường tính nhất quán & kiểm toán ($k$ lượt chạy)
1. **Tỷ lệ đồng thuận tuyệt đối (*Exact Agreement*):** $\text{Agreement} = \frac{\max_v \text{count}(v)}{k} \in [1/k, 1]$ — áp dụng cho quyết định đơn trị (loại tác vụ, biến mục tiêu, chia tập, kích thước & SHA-256 Stage 4, mô hình cuối cùng, kết luận chung).
2. **Jaccard trung bình theo cặp (*Mean Pairwise Jaccard*):** $\bar{J} = \frac{1}{\binom{k}{2}} \sum_{i < j} \frac{|A_i \cap A_j|}{|A_i \cup A_j|} \in [0, 1]$ — áp dụng cho quyết định tập hợp (tập đặc trưng, bất thường Stage 2, phương pháp Stage 3, khóa chỉ số & bằng chứng trích dẫn).
3. **Hệ số biến thiên (*Coefficient of Variation — CV*):** $CV = \frac{s}{|\bar{x}|} \times 100\%$ — áp dụng cho chỉ số định lượng (ROC-AUC, PR-AUC, F1, độ quan trọng đặc trưng, số dòng train/test); `0%` là trùng khớp tuyệt đối.
4. **Độ trung thực & Độ phủ bằng chứng (*Fidelity & Coverage*):** $\text{Fidelity} = \frac{N_{\text{khớp}}}{N_{\text{kiểm tra}}}$ (sai số làm tròn $\le 0{,}1\%$) — đối chiếu số trích dẫn với `metrics_ledger.json` Stage 5; `Coverage` là tỷ lệ nhận định gắn khóa bằng chứng hợp lệ.

### Đối chiếu 3 lượt chạy mù (`k = 3`): `Raw Agent` vs. `RDA`

- **Bộ dữ liệu:** [Hotel Booking Demand (Kaggle)](https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand) — `hotel_bookings.csv` (`119.390 × 32`)
- **Yêu cầu phân tích (Prompt dùng chung cho cả 2 nhóm):**
  > *"Phân tích các yếu tố ảnh hưởng đến khả năng hủy đặt phòng khách sạn (`is_canceled`) từ tập dữ liệu `hotel_bookings.csv`, xây dựng và đánh giá mô hình dự đoán rủi ro hủy phòng cho các đơn đặt phòng mới, đồng thời rút ra nhận định và khuyến nghị vận hành quản trị đặt phòng."*

| Tiêu chí | Raw Agent | Chỉ số nhất quán | RDA | Chỉ số nhất quán |
| :--- | :--- | :--- | :--- | :--- |
| **Cấu trúc tệp** | 45 / 30 / 39 tệp (3 kiểu) | `Jaccard = 0,031` | 00→06 chuẩn (3/3) | **`Jaccard = 1,0`** |
| **Mốc cắt / Chia tập** | `<03 · <05 · <01/2017` | `3/3 khác nhau` | Stratified 80/20 (3/3) | **`Agreement = 1,0`** |
| **Số dòng Train / Test** | 78,7–97,2k / 22,2–40,7k | `CV 10,6% / 29,1%` | 69.704 / 17.426 (3/3) | **`CV = 0,0%`** |
| **Mã hóa nhiều nhãn** | top 25 · 25/30/15 · Target | `3 cách khác nhau` | `top_k = 15` trên train | **`Agreement = 1,0`** |
| **Tập đặc trưng** | 45 / 45 / 41 biến | `Jaccard = 0,498` | 29 biến sạch (3/3) | **`Jaccard = 1,0`** |
| **Biến thể mô hình** | 7 biến thể khác nhau | `Jaccard = 0,315` | LR · RF · HGB (3/3) | **`Jaccard = 1,0`** |
| **Mô hình cuối cùng** | HGB-TW · Ens(2) · Ens(3) | `3/3 khác nhau` | HGB (3/3 lượt) | **`Agreement = 1,0`** |
| **HGB AUC / F1** | 0,860–0,870 / 0,669–0,687 | `CV 0,63% / 1,32%` | 0,9156 / 0,7219 (3/3) | **`CV = 0,0%`** |
| **RF AUC / F1** | 0,842–0,867 / 0,644–0,678 | `CV 1,60% / 2,56%` | 0,9149 / 0,7045 (3/3) | **`CV 0,025% / 0,21%`** |
| **Top-1..4 Importance** | Top-1: 0,114 / 0,132 / 0,086 | `CV 10,1–21,0%` | `country_PRT` #1 (3/3) | **`CV 0,08–0,46%`** |
| **Kiểm toán & truy vết** | Không hash, kiểm thủ công | `Thủ công` | SHA-256 · 111/111 số | **`Fidelity = 100%`** |

> **Lưu ý:** Giá trị ROC-AUC tuyệt đối được đo trên hai giao thức chia tập khác nhau (`Raw Agent` tự chọn chia theo thời gian Out-of-Time, còn `RDA` dùng `Stratified 80/20`), vì vậy bảng trên chỉ tập trung so sánh **độ nhất quán và khả năng kiểm toán qua 3 lượt chạy độc lập**.

#### Tóm tắt kết luận từ các báo cáo sinh ra sau 3 lần thực thi độc lập

- **Kết luận từ 3 báo cáo `Raw Agent`** *(Phân tán · Không đồng nhất)*
  - Đề xuất **3 mô hình cuối khác nhau** (`HGB-TW`, `Ensemble 2`, `Ensemble 3`) với Champion F1 dao động **0,671–0,740** (`CV = 4,87%`).
  - Dùng 3 mốc cắt thời gian khác nhau, giữ nguyên trùng lặp trên train (tỷ lệ hủy gốc `37,0%`), trọng số Top-1..4 biến động mạnh (`CV 10,1–21,0%`).
- **Kết luận từ 3 báo cáo `RDA`** *(Hội tụ 3/3 · Kiểm toán 100%)*
  - Cả 3/3 chọn **HistGradientBoosting** trên `87.130` đơn sạch (tỷ lệ hủy `27,28%`), đạt đúng **ROC-AUC = 0,9156 | PR-AUC = 0,8023 | F1 = 0,7219** (`CV = 0,0%`).
  - Cả 3/3 khớp Top-3 yếu tố rủi ro (**#1 `country_PRT`**, #2 chỗ đỗ xe, #3 Online TA), City Hotel hủy cao hơn Resort (`29,8%` vs. `23,3%`), bỏ biến vòng đời vẫn giữ `AUC ≈ 0,908`.

---

## Cấu trúc dự án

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

---

## Phạm vi, Hạn chế & Hướng phát triển

### Phạm vi áp dụng
- Tối ưu cho **dữ liệu có cấu trúc dạng bảng** (`CSV`, `Parquet`) ở cấp độ quy trình thực thi tác tử.
- Không can thiệp huấn luyện hay tinh chỉnh (*fine-tune*) LLM nền tảng, và không nhằm thay thế hạ tầng kỹ thuật dữ liệu doanh nghiệp (ETL/Data Warehouse).

### Hạn chế hiện tại
1. **Quy mô thực nghiệm:** Thực nghiệm đối chứng hiện dừng ở `k = 3` lượt chạy độc lập trên một dòng LLM, chủ yếu tập trung vào phân loại và phân cụm.
2. **Độ phủ thuật toán Stage 3:** Danh mục phương pháp hiện tập trung vào nhóm thuật toán nền tảng của `scikit-learn`, chưa tích hợp sẵn các thư viện/kỹ thuật chuyên sâu như `XGBoost`/`LightGBM`, `DBSCAN`, `TargetEncoder` hay quy tắc chia *Out-of-Time* tự động.
3. **Ưu tiên Độ tin cậy trước tối ưu điểm số:** Giai đoạn hiện tại tập trung cải thiện tính nhất quán và khả năng kiểm toán quy trình, chưa đi sâu tối ưu hóa độ chính xác mô hình đầu ra.
4. **Đánh đổi chi phí & thời gian:** Quy trình 6 giai đoạn kèm kiểm toán có thể làm tăng số token và thời gian thực thi, nhưng mức đánh đổi định lượng này chưa được đo đạc đầy đủ.

### Hướng phát triển tiếp theo
- Mở rộng đánh giá lên `k = 5`, bổ sung bài toán hồi quy và kiểm chứng chéo trên nhiều dòng LLM khác nhau.
- Mở rộng Playbook Stage 3 (`XGBoost`/`LightGBM`, `DBSCAN`, chia *Out-of-Time*) và tinh chỉnh cơ chế tiền xử lý Stage 2–4.
- Tiếp tục nghiên cứu chuyên sâu hai chiều **Tính nhất quán (*Consistency*)** và **Độ bền vững (*Robustness*)**, tiến tới mở rộng sang **Khả năng dự đoán (*Predictability*)**, **Tính an toàn (*Safety*)** và tối ưu hóa độ chính xác đầu ra.

---

## Đóng góp & Phản hồi

Dự án rất hoan nghênh mọi góp ý, trải nghiệm dùng thử và đóng góp từ cộng đồng:
- **Báo lỗi & Góp ý:** Mở [GitHub Issue](https://github.com/vha06/rda/issues) khi gặp lỗi cài đặt, tình huống dữ liệu đặc biệt hoặc có ý tưởng cải thiện quy trình.
- **Chia sẻ ca thử nghiệm:** Đóng góp thêm bộ dữ liệu/prompt thực tế để kiểm chứng tính nhất quán và độ bền vững của khung RDA.
- **Đóng góp mã nguồn:** Gửi Pull Request để mở rộng phương pháp trong danh mục Stage 3, hàm hỗ trợ tiền xử lý trong `src/rda/runtime.py`, hoặc chính sách kiểm định trong `src/rda/policies/`.

---

## Tác giả, Giấy phép & Trích dẫn

- **Nhóm nghiên cứu:** Chu Việt Hà, Bùi Quang Lê
- **Giấy phép:** Phát hành dưới giấy phép [MIT License](LICENSE).

Nếu bạn sử dụng hoặc tham khảo khung phương pháp luận `RDA` trong nghiên cứu hoặc dự án của mình, bạn có thể trích dẫn:

```bibtex
@software{chu2026rda,
  author  = {Chu, Viet Ha and Bui, Quang Le},
  title   = {Reliable Data-Agent (RDA): Process-Level Reliability Framework for Agentic Tabular Data Analysis and Mining},
  year    = {2026},
  url     = {https://github.com/vha06/rda},
  license = {MIT}
}
```

---

## Tài liệu tham khảo

1. Rabanser, S., Kapoor, S., Kirgis, P., Liu, K., Utpala, S., & Narayanan, A. (2026). *Towards a Science of AI Agent Reliability*. International Conference on Machine Learning (ICML 2026). [arXiv:2602.16666](https://arxiv.org/abs/2602.16666)
2. Zhu, Y., et al. (2025). *A Survey of Data Agents: Emerging Paradigm or Overstated Hype?* [arXiv:2510.23587](https://arxiv.org/abs/2510.23587)
3. Fu, Y., Wang, D., Ying, W., Zhang, X., Liu, H., & Pei, J. (2025). *Autonomous Data Agents: A New Opportunity for Smart Data*. [arXiv:2509.18710](https://arxiv.org/abs/2509.18710)
4. Yao, S., Shinn, N., Razavi, P., & Narasimhan, K. (2024). *τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains*. [arXiv:2406.12045](https://arxiv.org/abs/2406.12045)
5. António, N., de Almeida, A., & Nunes, L. (2019). *Hotel booking demand datasets*. Data in Brief, 22, 41–49. [doi:10.1016/j.dib.2018.11.126](https://doi.org/10.1016/j.dib.2018.11.126)
