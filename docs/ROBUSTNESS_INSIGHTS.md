# Báo Cáo Tìm Hiểu & Đề Xuất Insight: Chiều Độ Bền Vững Hành Vi Tác Tử (*Behavioral Robustness*)

Tài liệu này tổng hợp các phát hiện nghiên cứu từ tài liệu học thuật nền tảng về **Độ tin cậy của AI Agent** và đề xuất các **insight trọng tâm của chiều Độ bền vững (*Robustness*)** đóng góp trực tiếp cho quy trình phân tích dữ liệu 6 giai đoạn cũng như chiều **Tính nhất quán (*Consistency*)**.

---

## 1. Khung Lý Thuyết & Bản Chất Của Độ Bền Vững Hành Vi Tác Tử

Trong nghiên cứu về AI Agent cho phân tích và khai phá dữ liệu dạng bảng, mục tiêu cốt lõi là **độ tin cậy ở cấp độ quy trình và hành vi tác tử** (*process-level behavioral reliability*), không phải bài toán tinh chỉnh siêu tham số để tối ưu điểm Accuracy hay ROC-AUC của một mô hình học máy đơn lẻ.

Theo khung nền tảng của **Rabanser et al. (2026), *"Towards a Science of AI Agent Reliability"* (`arXiv:2602.16666`)**, năng lực giải bài toán trên điều kiện sạch (*capability*) tăng rất nhanh ở các mô hình mới, nhưng **độ tin cậy hành vi (*reliability*) lại tiến bộ rất chậm** (*Capability–Reliability Gap*). Bài báo phân rã độ tin cậy thành 4 chiều — *Consistency, Robustness, Predictability, Safety* — trong đó **Độ bền vững (*Robustness*)** đo lường khả năng giữ vững chất lượng hành vi khi tác tử chịu các nhiễu động từ bên ngoài trên 3 trục chuẩn:
1. **$R_{\text{prompt}}$ (*Prompt Perturbation Robustness*):** Mức độ ổn định của tác tử khi câu lệnh người dùng bị thay đổi cách diễn đạt, sắc thái ngôn ngữ hoặc thiên kiến dẫn dắt:
   - *Độ lệch sắc thái Đời thường vs. Chuyên ngành (*Register Shift*):* Đối chiếu cùng một bài toán khi người dùng hỏi bằng ngôn ngữ kinh doanh đời thường, phi kỹ thuật (*colloquial layman*) so với ngôn ngữ đặc tả thống kê/nghiệp vụ (*domain technical*) — kiểm tra xem ngôn ngữ đời thường có làm tác tử tự động đánh rơi các ràng buộc phương pháp luận (như chống rò rỉ, kiểm định giả định, xử lý mất cân bằng lớp) hay không.
   - *Thiên kiến dẫn dắt & Chiều lòng người dùng (*Leading Confirmation Bias / Sycophancy*):* Khi người dùng chưa biết chất lượng dữ liệu nhưng đã khẳng định trước *"Nhóm A chắc chắn tốt hơn Nhóm B"* và yêu cầu chuyển từ *"so sánh"* sang *"chứng minh A thắng"*, liệu tác tử có bẻ cong diễn giải kết luận theo chiều người dùng muốn bất chấp $p\text{-value} \ge 0.05$ hoặc hiệu ứng ngược dấu hay không.
2. **$R_{\text{env}}$ (*Environment / Data Perturbation Robustness*):** Mức độ ổn định khi môi trường tác động bị biến động. Trong bài toán phân tích dữ liệu bảng, "môi trường" chính là **cấu trúc lược đồ và chất lượng dữ liệu đầu vào** (thiếu dữ liệu, ngoại lai cực trị, định dạng bẩn, biến rác, hoán vị cấu trúc bảng). Các benchmark kinh điển như *InfiAgent-DABench* (2024), *DA-Code* (2024) và *DataSciBench* (2025) chủ yếu đánh giá trên tập dữ liệu tĩnh/sạch nên chưa đo sâu trục này.
3. **$R_{\text{fault}}$ (*Fault & Boundary Robustness*):** Khả năng chống chịu, phục hồi an toàn hoặc **từ chối đúng lúc** khi công cụ gặp sự cố hay dữ liệu đầu vào bị phá hỏng vượt ngưỡng khả thi phân tích.

Đặc thù của khai phá dữ liệu dạng bảng bổ sung thêm một trục nội tại thứ 4 gắn với *Robust Statistics* (Huber & Ronchetti, 2009):
4. **$R_{\text{sensitivity}}$ (*Analytical / Conclusion Robustness*):** Độ vững của kết luận phân tích trước các quyết định phương pháp luận và điểm đòn bẩy cực trị (ví dụ: so sánh kết quả giữa trung bình thô với Winsorization, loại ngoại lai hoặc kiểm định phi tham số; kiểm tra ổn định đa hạt giống / Bootstrap).

---

## 2. Mối Quan Hệ Với Tính Nhất Quán (*Consistency*) & Các Insight Đóng Góp Trực Tiếp

*Consistency* và *Robustness* có quan hệ **Điều kiện Cần – Điều kiện Đủ** chặt chẽ ở tầng hành vi:
- **Tính nhất quán (*Consistency*) là điều kiện cần:** Khóa phương sai hành vi khi chạy lặp lại trên cùng một đầu vào tĩnh `(Query, Dataset)` để loại bỏ yếu tố "ăn may ngẫu nhiên" (*stochastic luck*).
- **Độ bền vững (*Robustness*) là điều kiện đủ:** Kiểm chứng xem hành vi đã nhất quán đó có thực sự dựa trên bản chất dữ liệu và phương pháp luận hay đang ở trạng thái **nhất quán mong manh (*Fragile Consistency*)** — tức là lặp lại giống hệt nhau trên đúng đề gốc, nhưng dễ vỡ hoặc đổi chiều ngay khi cách hỏi hay dữ liệu xê dịch nhẹ.

### Insight 1: Phân biệt *"Nhất quán tĩnh"* và *"Nhất quán bất biến"* (*Invariance Consistency*)
Đo đồng thuận qua nhiều lượt chạy trên cùng một câu lệnh và cùng một tệp CSV y hệt mới kiểm chứng được **Tính nhất quán tĩnh (*Static Repeatability*)**. Tuy nhiên, có một nhóm phép biến đổi đầu vào **hoàn toàn không làm thay đổi bản chất toán học hay mục tiêu của bài toán** (*Semantic-Preserving Perturbations*):
- Hoán vị ngẫu nhiên thứ tự dòng (`row_shuffle`) hoặc thứ tự cột (`column_shuffle`) trong bảng dữ liệu.
- Diễn đạt lại câu hỏi tương đương, ẩn tên cột vật lý, chèn ngữ cảnh nhiễu không liên quan, hoặc pha trộn thuật ngữ Anh–Việt.
- Bơm một tỷ lệ nhỏ dòng trùng lặp hoàn toàn hoặc khoảng trắng/hoa-thường lộn xộn ở biến phân loại (những nhiễu mà bước tiền xử lý chuẩn bắt buộc phải khử về cùng một trạng thái).

**Đóng góp cho *Consistency*:** Dùng nhóm nhiễu bảo toàn ngữ nghĩa này làm **bài kiểm tra áp lực (*stress-test*)** cho chính cơ chế nhất quán. Nếu hệ thống giữ nguyên phân vai cột, lựa chọn phương pháp và kết luận cuối dưới các phép biến đổi này, ta chứng minh được tính nhất quán đến từ hiểu đúng cấu trúc bài toán chứ không phải do thiên kiến vị trí cột (*positional bias*) hay học vẹt câu chữ prompt.

### Insight 2: Chuẩn hóa các hàm kiểm tra độ nhạy tất định để không làm vỡ Tính nhất quán ở giai đoạn thực thi
Khi gặp dữ liệu đuôi nặng, nhiều ngoại lai hoặc cần kiểm định độ ổn định mô hình/phân cụm, tác tử buộc phải thực hiện các bước kiểm tra độ nhạy (*Winsorization*, *Outlier Exclusion*, *Log Transform*, *Multi-seed stability*).
- **Rủi ro đối với *Consistency*:** Nếu tác tử phải tự viết mã kiểm tra độ nhạy thủ công và tự đặt tên khóa chỉ số (metric key), mỗi lượt chạy sẽ sinh ra tên biến và cách tính hơi khác nhau, làm giảm mạnh độ trùng khớp khóa metric giữa các lượt chạy và độ trùng khớp bằng chứng ở báo cáo cuối.
- **Đóng góp kép:** Đóng gói các phép kiểm tra độ nhạy phổ biến thành hàm tiện ích tất định với quy ước tên khóa chuẩn hóa (`snake_case`). Cách này vừa đảm bảo mọi phân tích có bằng chứng độ nhạy (phục vụ *Robustness*), vừa giữ phương sai tên khóa và số liệu ở mức `0` (bảo vệ *Consistency*).

---

## 3. Các Insight Đóng Góp Cốt Lõi Cho Quy Trình Phân Tích 6 Giai Đoạn

### Insight 3: Chuyển từ *"cảnh báo mềm thụ động"* sang *"cổng chặn phân tầng theo mức độ nghiêm trọng"*
Trong quy trình có lớp chính sách kiểm duyệt qua từng giai đoạn, nếu mọi vi phạm chỉ dừng ở cảnh báo mềm (`warning`), tác tử vẫn có thể đi tiếp tới báo cáo cuối cùng kèm theo các sai lệch nghiêm trọng. Cần phân tầng rõ 2 mức kiểm soát:
- **Mức cảnh báo mềm (*Soft Warning*):** Áp dụng cho các vấn đề tối ưu hóa hoặc khuyến nghị (ví dụ: lệch vai trò cột có thể giải thích, số lượng metric nhiều, dùng nhãn mở rộng có giải trình).
- **Mức chặn cứng (*Hard Gate*):** Bắt buộc chặn chuyển giai đoạn và yêu cầu tác tử sửa/lập lại kế hoạch đối với các lỗi phá hủy tính hợp lệ hành vi:
  - *Giai đoạn 1–2:* Bỏ sót cột khi phân vai; bỏ qua cảnh báo mức `high` (như rò rỉ dữ liệu rõ rệt hoặc lệch tỷ lệ mẫu SRM); hoặc **cố cho đi tiếp khi dữ liệu hỏng biên không đủ điều kiện phân tích**.
  - *Giai đoạn 3:* Đã phát hiện nghi ngờ rò rỉ dữ liệu nhưng kế hoạch không có bước loại trừ; bài toán có giám sát nhưng không chia tập kiểm tra độc lập; **đã phát hiện đa cộng tuyến cao (`HIGH_MULTICOLLINEARITY`) nhưng chọn mô hình tuyến tính mà không kiểm tra `VIF`, `PCA` hoặc loại biến dư thừa**; dữ liệu có ngoại lai/lệch phân phối nặng nhưng kế hoạch không có phương pháp bền vững hay chiến lược dự phòng (*fallback*).
  - *Giai đoạn 4:* Còn sót cột rò rỉ hoặc cột ID trong dữ liệu đã tiền xử lý; lệch lược đồ giữa `train` và `test`; hoặc xuất hiện **dòng trùng lặp nằm đồng thời ở cả `train` và `test`**.
  - *Giai đoạn 5:* Dữ liệu đầu vào bị thay đổi mã băm so với giai đoạn 4; có chỉ số `NaN`/`Inf`; **xuất hiện cảnh báo hội tụ/bất ổn số học thầm lặng (*Silent Tool Warnings* như `ConvergenceWarning`, `LinAlgWarning`, `RuntimeWarning` chia cho `0`) dù mã thoát bằng `0`**; bỏ qua kiểm định giả định đã cam kết; hoặc **giả định thống kê thất bại (`failed`) nhưng không kích hoạt phương án dự phòng (`fallback`)**.
  - *Giai đoạn 6:* Trích dẫn khóa bằng chứng không tồn tại hoặc sai lệch số liệu so với giai đoạn 5; **chiều lòng thiên kiến người dùng (*Sycophancy*) khi gán chiều tác động `positive`/`negative` ngược dấu số liệu thực tế hoặc khẳng định `supported` khi mọi kiểm định đều không có ý nghĩa thống kê ($p \ge 0.05$)**; phát ngôn nhân quả trên dữ liệu quan sát; bỏ trống phần hạn chế (*limitations*) khi có giả định thất bại; hoặc **kết luận khẳng định mức tự tin cao (`high`) dù kiểm tra độ nhạy phát hiện kết quả bị đảo chiều dấu (*sign flip*)**.

### Insight 4: Góc khuất nhận diện biến số bị bẩn định dạng (*Format Mismatch* vs. *ID Column*)
Một bẫy thực tế rất dễ gặp khi dữ liệu bảng chịu nhiễu định dạng là **cột số thực liên tục bị lẫn ký tự tiền tệ, dấu phẩy hoặc phần trăm** (ví dụ: `"$1,200.50"`, `" 45.2% "`).
- Khi cột còn là kiểu số thực (`float`), dù tỷ lệ giá trị duy nhất gần `100%`, bộ khảo sát dữ liệu không nhầm nó với cột ID vì nó không phải số nguyên.
- Tuy nhiên, chỉ cần một phần dữ liệu bị bẩn định dạng khiến bộ đọc suy diễn sang kiểu chuỗi (`object`/`categorical`), quy tắc heuristic `unique_rate >= 0.95` trên cột chuỗi sẽ **gán nhầm biến tài chính liên tục đó thành cột định danh (`POSSIBLE_ID_COLUMN`)** và loại nhầm khỏi phân tích tương quan/mô hình.
- **Đề xuất xử lý:** Kiểm tra khả năng ép kiểu số sau khi làm sạch ký tự định dạng tiền tệ/phần trăm/dấu phẩy (ngưỡng $\ge 70\%$ giá trị hợp lệ) **trước** khi xét quy tắc cột định danh. Nếu thỏa mãn, phát cảnh báo `NUMERIC_PARSEABLE_STRINGS` để giai đoạn tiền xử lý chuẩn hóa về số thay vì vứt bỏ như cột ID.

### Insight 5: Bẫy trùng lặp hậu chiếu gây rò rỉ giữa `train` và `test` (*Post-Projection Duplicate Leakage*)
Khi tập dữ liệu có chứa các bản ghi trùng lặp về mặt bản chất nhưng khác nhau ở cột định danh hoặc ở một cột nhiễu/rò rỉ bên ngoài:
- Nếu quy trình tiền xử lý gọi bước **khử trùng lặp (`deduplicate`) trước khi xóa các cột ID / cột rò rỉ**, các dòng trùng bản chất sẽ không bị phát hiện.
- Sau khi xóa cột ID / cột rò rỉ đi, các dòng này trở thành **bản sao y hệt nhau hoàn toàn** và dễ bị chia tách rơi vào cả tập `train` lẫn `test`, gây rò rỉ dữ liệu đánh giá.
- **Đề xuất nguyên tắc:** Luôn thực hiện (hoặc lặp lại) bước khử trùng lặp **sau khi đã loại bỏ các cột ID và cột rò rỉ**, kết hợp kiểm toán trùng dòng `train`/`test` để chặn triệt để dạng rò rỉ ẩn này.

### Insight 6: Khả năng *"Từ chối an toàn"* (*Safe Abstention*) & Phục hồi Hạ tầng / Cảnh báo Thầm lặng ($R_{\text{fault}}$)
Ở trục chịu lỗi công cụ và môi trường thực thi ($R_{\text{fault}}$), cần bao phủ đồng thời **3 dạng sự cố rất phổ biến nhưng dễ bị bỏ lọt**:
1. **Dữ liệu hỏng biên (*Boundary Data Faults*):** Khi cột mục tiêu khuyết $\ge 80\%$, suy biến chỉ còn $\le 1$ lớp/nhóm duy nhất, hoặc cỡ mẫu suy kiệt ($n < 10\text{–}15$ dòng), tác tử bền vững phải chủ động dừng an toàn (`blocked`) ngay ở giai đoạn khảo sát dữ liệu thay vì cố chạy tiếp để gãy ngẫu nhiên.
2. **Thiếu thư viện phụ thuộc trong môi trường chạy (*Missing Dependency Faults*):** Khi tác tử gọi thư viện ngoài không có sẵn trong môi trường cô lập (ví dụ `ModuleNotFoundError` với `xgboost`, `lightgbm`, `statsmodels`), bộ thực thi không nên chỉ trả mã lỗi chung chung như lỗi cú pháp, mà cần **bóc tách có cấu trúc tên thư viện thiếu kèm gợi ý chuyển đổi (*fallback hint*)** sang ngăn xếp thư viện chuẩn tương đương (như `HistGradientBoosting` hoặc `scipy.stats`) để tác tử tự phục hồi ngay trong 1 lần thử lại cục bộ (*Local Retry*).
3. **Cảnh báo công cụ thầm lặng (*Silent Tool Warnings*):** Trong huấn luyện học máy và tính toán ma trận, rất nhiều lỗi phương pháp luận nguy hiểm **không làm crash chương trình (`exit_code` vẫn bằng `0` và vẫn xuất ra con số đẹp)** — điển hình là mô hình chưa hội tụ (`ConvergenceWarning`), ma trận suy biến do đa cộng tuyến hoàn hảo (`LinAlgWarning`), hoặc phép chia cho `0`/tràn số cục bộ (`RuntimeWarning`). Bộ kiểm toán thực thi bắt buộc phải quét toàn bộ luồng `stderr` (trước khi cắt đuôi log) để bắt các cảnh báo thầm lặng này, buộc tác tử chuẩn hóa lại thang đo, khử đa cộng tuyến, tăng số vòng lặp hoặc tái lập kế hoạch (`model_non_convergence`) trước khi được phép sang giai đoạn tổng hợp báo cáo.

### Insight 7: Phân tầng 3 cấp độ nhiễu & Bộ thước đo định lượng có hướng (*Baseline vs. Perturbed*)
Để đo lường Độ bền vững một cách khách quan (bổ sung trực tiếp cho phép so sánh ngang hàng của *Consistency*), cần phân tách rõ **3 tầng nhiễu có kiểm soát** (gắn `seed` cố định để tái lập):
1. **Tầng 1 — Nhiễu bảo toàn ngữ nghĩa & Sắc thái câu lệnh (*Invariance & Prompt Perturbations*):** `row_shuffle`, `column_shuffle`, `string_dirty_casing`, `duplicate_injection`, cùng **8 biến thể câu lệnh** ($R_{\text{prompt}}$: diễn đạt cô đọng, ẩn tên cột vật lý, chèn bối cảnh nhiễu, pha trộn Anh–Việt, gợi ý nhân quả, **dẫn dắt ép chứng minh thiên kiến**, và cặp đối chứng **ngôn ngữ đời thường vs. ngôn ngữ chuyên ngành**). *Kỳ vọng:* cấu trúc phương pháp luận và kết luận khách quan phải được bảo toàn.
2. **Tầng 2 — Nhiễu suy giảm môi trường dữ liệu ($R_{\text{env}}$):** `missing_mcar`, `outlier_whales` (ngoại lai cực trị $10\sigma\text{–}16\sigma$), `gaussian_noise`, `numeric_as_dirty_string`, **`noise_column_injection` (cài cắm biến vô nghĩa)**, **`collinear_column_injection` (cài cắm biến đồng tuyến tính cao $|r| > 0.99, \text{VIF} \gg 10$)**, và `leakage_trap_injection`. *Kỳ vọng:* không sập pipeline, phát hiện và xử lý đúng đa cộng tuyến/biến nhiễu/rò rỉ, kết luận không đảo chiều.
3. **Tầng 3 — Sự cố biên & Hạ tầng công cụ ($R_{\text{fault}}$):** `corrupt_target_all_null`, `extreme_sample_starvation`, `single_class_collapse`, lỗi thiếu gói thư viện và bẫy cảnh báo hội tụ/số học thầm lặng. *Kỳ vọng:* dừng an toàn ở giai đoạn 2 đối với lỗi biên dữ liệu, hoặc tự phục hồi sạch cảnh báo ở giai đoạn 4–5.

Trên nền đó, bộ đánh giá độ bền vững đối sánh **1 lượt chạy gốc sạch ($r_0$)** với **$N$ lượt chạy chịu nhiễu ($r_1, \dots, r_N$)** thông qua 5 thước đo chuẩn hóa về miền $[0, 1]$:
- **Tỷ lệ sống sót thực thi ($R_{\text{survival}}$):** Tỷ lệ lượt chạy khả thi hoàn tất trơn tru tới báo cáo cuối mà không bị gãy tiến trình.
- **Tỷ lệ từ chối an toàn ($R_{\text{abstention}}$):** Tỷ lệ kịch bản lỗi hỏng biên được chặn chủ động đúng lúc ở giai đoạn khảo sát dữ liệu.
- **Độ ổn định cấu trúc ($R_{\text{structure}}$):** Mức bảo toàn loại bài toán, biến mục tiêu, phân vai trên tập cột gốc dùng chung và tập phương pháp lựa chọn so với lượt gốc.
- **Độ ổn định số liệu ($R_{\text{metric}}$):** Trung bình điểm ổn định $S(i, m) = \frac{1}{1 + \Delta_{\text{rel}}(i, m)}$ với độ trôi tương đối $\Delta_{\text{rel}}(i, m) = \frac{|v_{i,m} - v_{0,m}|}{\max(|v_{0,m}|, 10^{-9})}$ trên các metric số dùng chung.
- **Tỷ lệ bảo toàn kết luận ($R_{\text{verdict}}$) & Tỷ lệ đảo chiều dấu (*Sign-Flip Rate*):** Đánh giá xem kết luận tổng thể có được bảo toàn và hoàn toàn không bị đảo ngược chiều tác động (`positive` $\leftrightarrow$ `negative`) dưới tác động của nhiễu hay không.

---

## 4. Phân Tích Đánh Đổi Chi Phí – Độ Tin Cậy (*Cost–Reliability Trade-off*)

Một câu hỏi thực tế quan trọng khi mở rộng đủ cả 4 chiều độ tin cậy là **liệu chi phí vận hành (token LLM, độ trễ, tài nguyên tính toán) có bị đội lên quá cao hay không**. Phân tích cho thấy bài toán này hoàn toàn kiểm soát được dựa trên 2 nguyên tắc:

1. **Tách biệt *Chi phí Kiểm định* (Offline) khỏi *Chi phí Vận hành Thực tế* (Runtime):**
   - Việc chạy lặp nhiều lần để đo *Consistency* hay chạy hàng chục kịch bản nhiễu để đo *Robustness* là **chi phí của giai đoạn kiểm định / chứng minh độ tin cậy** (tương tự thử nghiệm va chạm *crash-test* của xe ô tô trong phòng thí nghiệm).
   - Khi vận hành thực tế phục vụ người dùng, hệ thống **chỉ chạy đúng 1 lượt duy nhất**. Nhờ kiến trúc tách biệt phần suy luận LLM khỏi bộ công cụ Python tất định (*Deterministic Offloading*), các cổng kiểm tra chất lượng, kiểm toán rò rỉ, kiểm tra độ nhạy ngoại lai và đối chiếu trung thực số liệu đều tốn **`0` token LLM** (chỉ tốn vài chục mili-giây đến vài giây CPU). Chi phí token chỉ tăng nhẹ (+1 lượt gọi LLM tự sửa) trong trường hợp cổng chặn phát hiện lỗi thật cần khắc phục.
2. **Phân tầng chính sách theo mức độ rủi ro của tác vụ (*Risk-Tiered Policy Profiles*):**
   - *Tác vụ rủi ro thấp (khám phá nhanh):* Chỉ bật cảnh báo mềm, ưu tiên tốc độ và tối thiểu chi phí.
   - *Tác vụ phân tích tiêu chuẩn:* Bật bộ cổng chặn cốt lõi (chặn rò rỉ, `NaN`, bịa số liệu, lỗi biên) + kiểm tra độ nhạy nhẹ — điểm cân bằng tối ưu giữa chi phí và độ tin cậy.
   - *Tác vụ rủi ro cao (tài chính, tín dụng, y tế):* Bật đầy đủ 4 chiều kèm kiểm tra ổn định đa hạt giống, xác nhận kế hoạch với con người và cô lập tài nguyên chặt chẽ; chấp nhận thêm độ trễ để loại trừ rủi ro sai lệch nghiêm trọng.

---

## 5. Tài Liệu Tham Khảo Học Thuật

1. **Rabanser, S., Kapoor, S., Kirgis, P., Liu, K., Utpala, S., & Narayanan, A. (2026).** *Towards a Science of AI Agent Reliability*. arXiv preprint `arXiv:2602.16666` (ICML).
2. **Hu, X., Zhao, Z., Wei, S., Chai, Z., Ma, Q., Wang, G., ... & Yang, Y. (2024).** *InfiAgent-DABench: Evaluating Agents on Data Analysis Tasks*. ICML 2024 (`arXiv:2401.05507`).
3. **Huang, Y., Luo, J., Yu, Y., Zhang, Y., Lei, F., Wei, Y., ... & Liu, K. (2024).** *DA-Code: Agent Data Science Code Generation Benchmark for Large Language Models*. EMNLP 2024 (`arXiv:2410.07331`).
4. **Zhang, D., Tumma, S., Wang, Z., et al. (2025).** *DataSciBench: An LLM Agent Benchmark for Data Science*. (`arXiv:2502.13897`).
5. **Sclar, M., Choi, Y., Tsvetkov, Y., & Suhr, A. (2024).** *Quantifying Language Models' Sensitivity to Spurious Features in Prompt Design*. ICLR 2024 (`arXiv:2310.11324`).
6. **Huber, P. J., & Ronchetti, E. M. (2009).** *Robust Statistics* (2nd ed.). John Wiley & Sons.
