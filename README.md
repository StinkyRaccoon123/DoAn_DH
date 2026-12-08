# DoAn_DH · Theo dõi phương tiện hai góc quay

Ứng dụng desktop Windows để xem video **Mặt trước** và **Mặt sau**, kiểm tra xe nào được ghép cùng ID giữa hai góc và xuất kết quả CSV. App dùng Python và PySide6. Phần AI phát hiện, theo dõi và ghép ID, sau đó giao video tham chiếu, khung bao và mốc thời gian cho giao diện.

## Chạy nhanh trên Windows

Cần **Python 3.12**. Mở PowerShell trong thư mục `DoAn_DH`, nơi có `README.md` và `requirements.txt`. Chạy ba lệnh sau khi cài lần đầu.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m ui --demo
```

Hai video mô phỏng và kết quả mẫu có sẵn trong repo. Khi cửa sổ mở, app chọn xe mẫu đầu tiên để bạn xem cách cùng một ID xuất hiện ở hai góc.

Các lần sau dùng một trong các lệnh dưới đây.

| Lệnh PowerShell | Kết quả |
| --- | --- |
| `.\.venv\Scripts\python.exe -m ui` | Mở app để chọn video hoặc bộ kết quả. |
| `.\.venv\Scripts\python.exe -m ui --demo` | Mở hai video mô phỏng và bảng kết quả có sẵn. |
| `.\.venv\Scripts\python.exe -m ui --result ".\ui\sample"` | Mở trực tiếp thư mục kết quả mẫu. Thay đường dẫn để xem kết quả của một lần phân tích khác. |
| `.\.venv\Scripts\python.exe -m ui --help` | Xem các tham số dòng lệnh. |

## Sử dụng giao diện

![Ứng dụng đang đối chiếu cùng một xe trên video mặt trước và mặt sau](docs/assets/giao-dien-mau.png)

1. **Mở nguồn.** Bấm **Dữ liệu mẫu** để thử nhanh. Với dữ liệu thật, dùng **Chọn thư mục…**, **Chọn hai video…** hoặc **Mở kết quả…**.
2. **Phát video.** Mỗi góc có nút **Phát** và thanh tua riêng. Tên tệp, thời điểm đang xem, frame và FPS nguồn nằm ở viền khung khi có dữ liệu.
3. **Phát đồng bộ.** Nếu bộ kết quả có độ lệch thời gian của hai clip, dùng **Phát đồng bộ** và thanh tua chung bên dưới hai khung. Khi hiện **Chưa căn đồng bộ**, vẫn có thể phát hoặc tua từng góc.
4. **Tìm và đối chiếu xe.** Nhập ID hoặc loại xe trong ô tìm kiếm, chẳng hạn `P01-0018` hoặc `xe tai`. Dùng các nút trạng thái để lọc. Bấm một dòng để tạm dừng và chuyển từng góc đến đúng mốc xe xuất hiện.
5. **Xuất kết quả.** Bấm **Xuất CSV** và chọn nơi lưu. App xuất toàn bộ cặp video đang mở, kể cả khi bảng đang lọc.

Trong dữ liệu mẫu, `P01-0018` xuất hiện ở **00:02.120** tại mặt trước và **00:04.080** tại mặt sau. Chế độ đối chiếu theo ID hiển thị hai mốc riêng đó. Chế độ phát đồng bộ dùng một dòng thời gian chung cho cả cảnh.

## Làm việc với video thật

### Chọn hai video

- **Chọn thư mục…** để app tự gợi ý cặp theo hậu tố, ví dụ `truoc1.mp4` và `sau1.mp4`. Có thể đặt nhiều cặp trong cùng thư mục.
- **Chọn hai video…** để gán góc thủ công, lần lượt chọn tệp mặt trước rồi tệp mặt sau. Cách này dùng được khi tên tệp không theo quy ước.
- Nếu nhận video dưới dạng ZIP, giải nén trước. Luồng hiện tại dùng hai tệp MP4 đã ghi. Hai camera thật có thể ghi MP4 cho luồng này. Xem và phân tích trực tiếp từ camera cần thêm kết nối hai luồng camera và đồng bộ kết quả AI theo thời điểm.

### Mở kết quả AI có sẵn

Chọn **Mở kết quả…** và trỏ đến thư mục mà chương trình AI xuất. Thư mục cần có các tệp sau.

| Tệp | Dùng để |
| --- | --- |
| `manifest.json` | Xác định mã cặp, đường dẫn video và thông tin đồng bộ. |
| `tracks.json` | Nạp danh sách xe, ID, loại xe, thời điểm và trạng thái ghép. |
| `front_boxes.jsonl` và `rear_boxes.jsonl` | Vẽ khung bao theo từng frame ở mỗi góc. |

Nếu video đã đổi chỗ, app cho chọn lại tệp tương ứng. Khi chọn riêng hai MP4, app có thể phát ngay. Khung bao, ID và CSV có sau khi bạn mở hoặc chạy phân tích.

### Chạy AI từ nút Phân tích

1. Mở **Cấu hình AI**. Ở mục **Chương trình**, chọn tệp thực thi AI hoặc `python.exe` trong môi trường Python của phần AI.
2. Nếu chương trình là một script Python, điền đường dẫn tới script vào dòng đầu của **Đối số trước**. Mỗi đối số bổ sung nằm trên một dòng.
3. Chọn **Áp dụng**, mở cặp MP4 rồi bấm **Phân tích**. App tự chuyển hai đường dẫn, mã cặp và thư mục đầu ra cho chương trình AI.
4. Theo dõi tiến độ ở cuối cửa sổ. Có thể bấm **Dừng phân tích** trong lúc chương trình chạy. Khi xử lý xong, app đọc kết quả trong `runs/`. Có thể mở lại thư mục đó sau bằng **Mở kết quả…**.

Chương trình AI cần nhận các đối số `--front`, `--rear`, `--pair-id` và `--output-dir`. Hai bên dùng định dạng đầu ra phiên bản 1 trong [tài liệu thiết kế và tích hợp AI](docs/thiet-ke-va-tich-hop.md).

## Đọc CSV

CSV lưu bằng UTF-8. Các cột thời gian tính bằng mili giây kể từ đầu từng clip. Khi một góc chưa có quan sát, ID track và thời gian của góc đó để trống.

```csv
pair_id,vehicle_id,vehicle_type,front_track_id,rear_track_id,front_time_ms,rear_time_ms,status
P01,P01-0018,car,18,7,2120,4080,matched
P01,,truck,19,,3280,,front_only
```

| Trạng thái | Ý nghĩa |
| --- | --- |
| `matched` | AI đã xác nhận liên kết. App dùng cùng ID và màu khung ở hai góc. |
| `front_only` | Kết quả chỉ có quan sát mặt trước. |
| `rear_only` | Kết quả chỉ có quan sát mặt sau. |
| `needs_review` | AI chưa xác nhận liên kết. App hiển thị ID nội bộ theo từng góc. |

## Kiểm thử và xử lý sự cố

Chạy bộ kiểm thử từ gốc repo sau khi đã cài thư viện.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Bộ kiểm thử dùng MP4 mẫu để kiểm tra phát và tua, đối chiếu ID, tìm và lọc, xuất CSV, cùng tiến trình AI giả lập.

| Hiện tượng | Cách xử lý |
| --- | --- |
| Báo thiếu `PySide6` | Cài lại bằng lệnh `pip install -r requirements.txt` qua Python trong `.venv`. |
| App không tìm được cặp theo tên | Kiểm tra đủ `truocN.mp4` và `sauN.mp4`, hoặc dùng **Chọn hai video…**. |
| App phát video nhưng bảng ID đang trống | Mở thư mục kết quả AI hoặc dùng **Dữ liệu mẫu** để thử giao diện. |
| **Phát đồng bộ** đang mờ | Kiểm tra hai clip có phát được và kết quả có độ lệch thời gian. Dùng nút phát riêng trong lúc chưa có offset. |
| **Phân tích** mở hộp cấu hình | Chọn chương trình hoặc môi trường Python mà phần AI đã bàn giao. |

## Mã nguồn và tài liệu

- [ui/](ui/) chứa giao diện, bộ phát video, bộ đọc và xuất kết quả.
- [ui/sample/](ui/sample/) chứa hai MP4 mô phỏng và dữ liệu mẫu.
- [tests/](tests/) chứa các bài kiểm thử.
- [Kế hoạch giao diện](docs/ke-hoach-giao-dien.md), [Use case và luồng xử lý](docs/use-case-va-luong.md), [Thiết kế và tích hợp AI](docs/thiet-ke-va-tich-hop.md).
- [Kế hoạch triển khai AI](docs/ke-hoach-ai.md) · Chuẩn bị dữ liệu, chạy detector/tracker, ghép ID giữa hai góc và bàn giao kết quả cho app.

## Thành viên nhóm

- Vo Duc Duy
- Nguyen Ho Gia Hung
