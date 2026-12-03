# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ và tên: Dang Khac Hoang Minh
- MSSV: 2A202604082
- Link repo và commit code đã chạy: [K5-L3B-Track3-DAY18-DangKhacHoangMinh-2A202604082-MemorySystems4Agent](https://github.com/dangkhacm-a11y/K5-L3B-Track3-DAY18-DangKhacHoangMinh-2A202604082-MemorySystems4Agent), commit `d19fedb` (bản triển khai và log benchmark).
- Môi trường: Python 3.12, Windows, PowerShell.
- Lệnh kiểm chứng: `python lab/tools/check_frozen.py`, `python lab/tools/test_lab.py -q`, `python lab/src/benchmark.py`.

## Thiết kế CP1–CP3

`BaselineAgent` lưu message trong RAM theo `thread_id`; không ghi hồ sơ nên thread mới không nhớ fact cũ. `AdvancedAgent` dùng ba lớp: message gần đây theo thread, file `User.md` theo user và summary để nén phần lịch sử xa. User ID chứa dấu phân cách đường dẫn bị từ chối và đường dẫn sau resolve phải nằm dưới thư mục profile.

`estimate_tokens` dùng 1 token xấp xỉ 4 ký tự sau khi bỏ khoảng trắng đầu/cuối. Đây là estimator chung, không phải tokenizer hay hóa đơn LLM. Hồ sơ Markdown lưu các fact đã nhận diện theo field. Bộ trích xuất loại câu hỏi, nhận diện correction địa điểm/nghề nghiệp, và bỏ các câu đùa hoặc địa điểm đi họp. Summary giữ ghi chú đầu cùng các ghi chú gần nhất, còn `keep_messages` message gần nhất được giữ nguyên. Mỗi lần nén chỉ tăng counter khi có lịch sử cũ được chuyển vào summary.

## Benchmark CP4

### Standard

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 3227 | 14465 | 0.000 | 1.00 | 0 | 0 |
| Advanced | 3724 | 27579 | 1.000 | 5.00 | 553 | 0 |

### Long-context stress

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2904 | 23161 | 0.000 | 1.00 | 0 | 0 |
| Advanced | 3171 | 13692 | 1.000 | 5.00 | 395 | 25 |

Recall chuẩn hóa NFC và `casefold`; đủ chuỗi kỳ vọng được 1, có một phần được 0.5, không có được 0, danh sách kỳ vọng rỗng được 0. Quality heuristic từ 0–5: 3 điểm nhân recall, 1 điểm nếu câu trả lời không rỗng và tối đa 420 ký tự, 1 điểm nếu không trả lời theo mẫu thiếu thông tin. Điểm này chỉ kiểm tra hình thức/chuỗi, không đánh giá ý nghĩa. Prompt cộng context giữ lại và user hiện tại đúng một lần; token agent cộng user và assistant của tất cả thread. Mỗi suite/agent dùng state tạm mới; recall dùng thread mới riêng. Lần benchmark thứ hai cho cùng kết quả. Log lưu tại `lab/results/benchmark.txt`.

Advanced tốn prompt hơn Baseline ở Standard vì hồ sơ được đưa vào context nhưng thread ngắn chưa kích hoạt compact. Ở Stress, Advanced xử lý 13,692 prompt token so với 23,161 của Baseline, compact 25 lần và tăng hồ sơ 395 byte. Agent token đầu ra/lượt của Advanced vẫn cao hơn do câu trả lời recall có nội dung. Đây là số đo theo estimator offline.

## Phân tích và kiểm thử CP5

Correction từ backend engineer sang MLOps engineer và từ Đà Nẵng sang Huế/Stress Đà Nẵng được kiểm tra theo trạng thái hiện tại; câu đùa về product manager và nơi họp không được xem là fact. Advanced đọc cùng file hồ sơ sau khi tạo instance mới. Các test cá nhân kiểm tra CRUD hồ sơ và tách user, trigger compact/giữ summary, recall qua instance mới so với Baseline, và giảm prompt load ở thread dài.

Kết quả: checker báo `FROZEN OK: 39/39`; autograder 27 passed; test cá nhân 4 passed; toàn bộ test 51 passed. Các log thật nằm trong `lab/results/pytest-core.txt` và `lab/results/pytest-student.txt`. Một lỗi phát hiện trong quá trình làm là câu nói “đang làm việc ở Đà Nẵng” có thể bị hiểu nhầm thành nghề; bộ trích xuất hiện chỉ chấp nhận candidate có tên vai trò nghề nghiệp rõ ràng. Benchmark xác nhận recall 1.000 trên hai suite, nhưng heuristic vẫn có thể bỏ sót cách diễn đạt ngoài mẫu.

## Bonus và tự đánh giá

Không thực hiện bonus live/provider. Chưa tự chấm rubric điểm thành phần vì cần đối chiếu hướng dẫn chấm của lớp; phần bắt buộc đã chạy kiểm tra như trên.

## AI, tài liệu tham khảo và khó khăn

Codex hỗ trợ triển khai code, test và báo cáo; nguồn chuẩn là `docs/contracts.md`, `docs/CHECKPOINTS.md`, scaffold và test autograder trong repo. Không gọi API/provider live. Kết quả được tự kiểm bằng frozen checker, toàn bộ test và hai lần chạy benchmark. Mô phỏng offline và khớp chuỗi không chứng minh chất lượng ngữ nghĩa của LLM thật.
