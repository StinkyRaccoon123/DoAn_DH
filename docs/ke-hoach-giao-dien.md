# Kế hoạch phát triển giao diện

[← Về README](../README.md) · [Use case và luồng xử lý](use-case-va-luong.md) · [Thiết kế và tích hợp AI](thiet-ke-va-tich-hop.md)

## Mục tiêu và phạm vi

Xây dựng app desktop Windows cho một cặp video ghi sẵn **Mặt trước – Mặt sau**. Người dùng chọn cặp, xem kết quả nhận diện và theo dõi, bấm ID để đối chiếu hai góc, sau đó xuất CSV.

| Phần | Trách nhiệm |
| --- | --- |
| **Giao diện** | Chọn video, gọi phân tích và hiển thị tiến độ, phát và tua hai góc, vẽ khung từ dữ liệu AI, hiển thị bảng ID và xuất CSV. |
| **AI** | Phát hiện và theo dõi xe từng góc, ghép ID giữa hai video, cung cấp mốc thời gian, khung bao và kết quả kiểm chứng trên mẫu thật. |
| **Hai bên** | Chốt định dạng đầu ra và một bộ kết quả mẫu. Kiểm thử một lượt từ hai MP4 đầu vào đến CSV trên máy demo. |

Bản đầu ưu tiên luồng chọn video, xem hai góc, đối chiếu ID và xuất CSV. Tìm kiếm, bộ lọc theo loại xe và ảnh cắt của xe có thể thêm sau khi luồng chính ổn định.

## Công cụ

| Hạng mục | Đề xuất |
| --- | --- |
| App Windows | Python, **PySide6 + Qt Widgets**. Dùng `QTableView` cho bảng xe. |
| Hai video và khung bao | **Qt Multimedia** với `QMediaPlayer` và `QGraphicsVideoItem`. Thử phát, tua và đọc timestamp frame trên máy demo từ đầu. |
| Kết nối AI | Dùng `QProcess` nếu chương trình AI cung cấp lệnh chạy. Giao diện có chế độ mở kết quả mẫu để kiểm thử độc lập. |
| Xuất, kiểm thử, đóng gói | Module `csv`, `pytest` và `pytest-qt`. Thử `pyside6-deploy` để chạy bản đóng gói trên Windows. |

## Lộ trình

Ước tính **10 ngày làm việc cho phần giao diện**, sau khi có cặp video thử và hai bên thống nhất bộ dữ liệu mẫu.

| Mốc | Công việc | Kết quả |
| --- | --- | --- |
| **Ngày 1** | Chốt bố cục, use case và hợp đồng đầu ra. Chuẩn bị cặp MP4 thử, có cả xe đã ghép và xe chưa ghép. | Hai bên dùng chung một bộ mẫu để làm và kiểm tra. |
| **Ngày 2–3** | Làm bộ chọn cặp, cửa sổ hai video, phát, tạm dừng và tua. Kiểm tra codec trên máy demo. | Hai MP4 phát được, mỗi góc có trạng thái riêng. |
| **Ngày 4–5** | Vẽ khung, tạo bảng ID, đối chiếu mốc theo từng xe và xuất CSV mẫu. | Luồng xem → chọn ID → xuất CSV chạy được với kết quả mẫu. |
| **Ngày 6–7** | Kết nối chương trình AI, hiển thị tiến độ và mở lại kết quả. Xử lý thiếu tệp, lỗi AI và kết quả rỗng. | Có thể chạy phân tích hoặc tải lại một lần chạy cũ. |
| **Ngày 8–10** | Thử một cặp video thật, kiểm tra độ lệch, khung bao và CSV. Đóng gói và kiểm thử trên máy demo. | Bản Windows, hướng dẫn chạy, bộ dữ liệu thử và CSV mẫu. |

## Tiêu chí nghiệm thu

| Kiểm tra | Đạt khi |
| --- | --- |
| Chọn và phát cặp video | Ghép được theo tên hoặc chọn thủ công. Thiếu một góc, sai tệp và codec lỗi có thông báo riêng. |
| Phát đồng bộ | Với cặp có offset đã biết, thanh tua đưa cả hai góc tới đúng mốc tương ứng. Nếu chưa có offset, vẫn xem từng góc và đối chiếu theo ID được. |
| Đối chiếu ID | Chọn một dòng đã ghép, hai góc tìm đến mốc riêng của xe và hiện cùng nhãn, cùng màu. Xe thiếu một góc hiện đúng trạng thái. |
| Vẽ khung bao | Khung bám đúng vị trí ở các frame mẫu khi tua và thay đổi kích thước cửa sổ. Khung cũ hết hiệu lực khi xe rời hình. |
| Kết quả và CSV | Mở lại được kết quả, phân biệt rỗng với lỗi, số dòng và trạng thái CSV khớp dữ liệu của cặp đang mở. |
| Bản demo | Chạy trọn luồng trên máy Windows dùng để trình bày, có ít nhất một ID đã ghép và một trường hợp chưa ghép để đối chiếu. |

**Phụ thuộc kiểm thử** · Cần một cặp `truocN.mp4` và `sauN.mp4` đã giải nén để kiểm tra codec, mốc thời gian và đồng bộ thật. Tệp tham chiếu hiện có là phần cuối của bộ nén nhiều phần. Phần giao diện có thể bắt đầu với video và kết quả mẫu.
