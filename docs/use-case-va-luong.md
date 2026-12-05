# Use case và luồng xử lý

[← Về README](../README.md) · [Kế hoạch](ke-hoach-giao-dien.md) · [Thiết kế và tích hợp AI](thiet-ke-va-tich-hop.md)

## Sơ đồ use case

**Người dùng** thao tác trên app. **Chương trình AI** nhận yêu cầu phân tích và trả trạng thái, đường dẫn kết quả.

```mermaid
flowchart LR
    USER["Người dùng"]
    AI["Chương trình AI"]

    subgraph APP["Ứng dụng theo dõi phương tiện"]
        UC01(["UC01 · Chọn cặp video"])
        UC02(["UC02 · Chạy phân tích"])
        UC03(["UC03 · Mở lại kết quả"])
        UC04(["UC04 · Phát và tua hai góc"])
        UC05(["UC05 · Đối chiếu theo ID"])
        UC06(["UC06 · Xuất CSV"])
    end

    USER --- UC01
    USER --- UC02
    USER --- UC03
    USER --- UC04
    USER --- UC05
    USER --- UC06
    UC02 --- AI
```

## Mô tả use case

| Mã | Luồng chính | Trường hợp khác |
| --- | --- | --- |
| **UC01** | Chọn thư mục. App gợi ý cặp theo hậu tố, ví dụ `truoc1.mp4` và `sau1.mp4`. Người dùng xác nhận. | Chọn tay hai tệp nếu tên khác quy ước. Báo góc bị thiếu hoặc video không phát được. |
| **UC02** | Bấm **Phân tích**. App gửi cặp video đến AI, hiện bước đang chạy và tự mở khi có kết quả. | AI chưa cấu hình, báo lỗi hoặc trả dữ liệu thiếu thì app hiển thị lý do và cho thử lại. |
| **UC03** | Bấm **Mở kết quả**, chọn thư mục đã phân tích. App kiểm tra định dạng và nạp lại đúng cặp video. | Nếu video đã đổi vị trí, cho chọn lại tệp tương ứng. Phân biệt kết quả hợp lệ nhưng rỗng với tệp bị thiếu. |
| **UC04** | Phát, tạm dừng hoặc tua. Khi có offset, thanh thời gian chung điều khiển hai góc. | Nếu thiếu offset, app báo **Chưa căn đồng bộ**. Tại thời điểm ngoài thời lượng một clip, góc đó hiện trạng thái tương ứng. |
| **UC05** | Bấm ID trong bảng. Cả hai khung tạm dừng và tìm tới mốc quan sát riêng của xe. | Nếu chỉ có dữ liệu một góc, app hiển thị xe ở góc đó và báo **Chưa có kết quả ghép** ở góc còn lại. |
| **UC06** | Bấm **Xuất CSV**, chọn vị trí lưu. App xuất kết quả của toàn cặp và báo số dòng đã lưu. | Hủy hộp thoại giữ nguyên kết quả. Khi ghi tệp thất bại, app báo lỗi và cho chọn vị trí khác. |

## Luồng từ video đến kết quả

```mermaid
flowchart TD
    START(["Mở ứng dụng"]) --> SOURCE{"Nguồn kết quả"}
    SOURCE -->|"Phân tích video"| PAIR["Chọn MP4 mặt trước và mặt sau"]
    PAIR --> VALID{"Cặp video hợp lệ?"}
    VALID -->|"Chưa"| PAIRERR["Báo tệp thiếu hoặc lỗi phát"]
    PAIRERR --> PAIR
    VALID -->|"Có"| RUN["Gọi AI và hiển thị tiến độ"]
    RUN --> DONE{"AI hoàn tất?"}
    DONE -->|"Lỗi"| RUNERR["Hiện lỗi, cho thử lại"]
    RUNERR --> RUN
    SOURCE -->|"Đã có kết quả"| LOAD["Mở thư mục kết quả"]
    DONE -->|"Có"| READ["Kiểm tra kết quả và hai video"]
    LOAD --> READ
    READ --> RESULT{"Dữ liệu hợp lệ?"}
    RESULT -->|"Chưa"| FIX["Báo lỗi hoặc chọn lại video"]
    FIX --> SOURCE
    RESULT -->|"Có"| VIEW["Hiển thị hai góc và bảng phương tiện"]
    VIEW --> REVIEW["Chọn ID để đối chiếu hai mốc"]
    VIEW --> EXPORT["Xuất CSV theo cặp"]
    REVIEW --> EXPORT
```

**Ví dụ với dữ liệu mẫu** · Bấm `P01-0018`, app mở mặt trước ở `00:02.120` và mặt sau ở `00:04.080`. Hai mốc dùng để xem đúng lúc xe xuất hiện. Chế độ phát đồng bộ dùng mốc thời gian chung của cả cảnh.
