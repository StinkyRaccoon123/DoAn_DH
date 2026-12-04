# Thiết kế giao diện và tích hợp AI

[← Về README](../README.md) · [Kế hoạch](ke-hoach-giao-dien.md) · [Use case và luồng xử lý](use-case-va-luong.md)

## Thiết kế màn hình

![Bản phác app với hai góc quay, cùng ID xe và bảng kết quả bên dưới](assets/giao-dien-mau.png)

*Bản phác dùng dữ liệu minh họa. Khi tích hợp, hai khung phát video nguồn của cặp đang mở.*

| Vùng | Nội dung và hành vi |
| --- | --- |
| Thanh thao tác | Tên cặp, **Chọn video**, **Phân tích**, **Mở kết quả**. Hiển thị tiến độ hoặc lỗi của lần chạy hiện tại. |
| Hai khung video | **Mặt trước** bên trái và **Mặt sau** bên phải. Khung bao chỉ hiện ID và loại xe. Timestamp, frame và FPS nguồn nằm ở viền nếu có dữ liệu. |
| Thanh phát | Phát, tạm dừng, tua. Một thanh thời gian chung khi đã có offset. Khi chọn một ID, hiện rõ app đang ở chế độ **Đối chiếu theo xe**. |
| Bảng kết quả | ID chung, loại xe, mốc ở hai góc và trạng thái. Bấm ID để làm nổi bật xe và tua đến hai mốc tương ứng. Một góc thiếu quan sát hiện trạng thái riêng. |
| Xuất kết quả | Nút **Xuất CSV** dùng dữ liệu của cả cặp. Các số đếm trong bảng phân theo trạng thái ghép để tránh gọi hai track chưa ghép là hai xe duy nhất. |

## Kiến trúc

```mermaid
flowchart LR
    USER["Người dùng"] --> UI
    VIDEO["Cặp video nguồn"] --> PLAYER
    VIDEO --> AI

    subgraph APP["Ứng dụng desktop"]
        UI["Cửa sổ chính"]
        PLAYER["Phát hai video và vẽ khung"]
        READER["Bộ đọc kết quả"]
        BRIDGE["Kết nối tiến trình AI"]
        CSV["Xuất CSV"]
        UI --> PLAYER
        UI --> BRIDGE
        UI --> CSV
        READER --> UI
        READER --> PLAYER
        READER --> CSV
    end

    BRIDGE <-->|"Yêu cầu và trạng thái"| AI["Phát hiện, theo dõi, ghép ID"]
    AI --> RESULT["Thư mục kết quả"]
    SAMPLE["Kết quả mẫu"] --> READER
    RESULT --> READER
    CSV --> FILE["Tệp CSV"]
```

### Luồng gọi AI

```mermaid
sequenceDiagram
    actor USER as Người dùng
    participant UI as Giao diện
    participant AI as Chương trình AI
    participant RESULT as Thư mục kết quả

    USER->>UI: Bấm Phân tích
    UI->>AI: Gửi mã cặp, hai đường dẫn MP4 và vị trí lưu
    loop Trong lúc xử lý
        AI-->>UI: Báo bước chạy và tiến độ nếu có
    end
    alt Hoàn tất
        AI->>RESULT: Ghi đủ bộ kết quả
        AI-->>UI: Báo completed và đường dẫn
        UI->>RESULT: Đọc và kiểm tra dữ liệu
        UI-->>USER: Hiển thị video và bảng ID
    else Xử lý lỗi
        AI-->>UI: Báo failed và lý do
        UI-->>USER: Hiện lỗi và cho thử lại
    end
```

Chương trình AI báo `running`, `completed` hoặc `failed`. Chỉ nạp kết quả sau khi AI báo đã ghi đủ tệp. Nếu chưa có phần trăm, giao diện hiển thị bước đang chạy. Mỗi lần thử lại dùng kết quả riêng để tránh đọc lẫn kết quả cũ.

## Hợp đồng dữ liệu đề xuất

| Tệp | Dữ liệu cần có |
| --- | --- |
| `manifest.json` | `schema_version`, `pair_id`, đường dẫn và thời lượng hai video, độ lệch thời gian nếu đã xác định. |
| `tracks.json` | `vehicle_id`, `vehicle_type`, `status`, hai quan sát `front` và `rear` có `track_id` và `t_ms`. Góc thiếu quan sát dùng `null`. |
| `front_boxes.jsonl`, `rear_boxes.jsonl` | Bản ghi theo frame đã phân tích gồm `t_ms` và `boxes`. Mỗi box có `track_id` và `xywh`. |

- **ID.** ID track chỉ có nghĩa trong một góc của cặp. Trạng thái `matched` bắt buộc có ID chung và hai quan sát. Các trạng thái `front_only`, `rear_only` và `needs_review` hiển thị nhãn riêng theo góc khi chưa xác nhận liên kết.
- **Thời gian.** `t_ms` là mốc trình chiếu tính từ đầu clip. Khi có offset, tính `t_chung_ms = t_ms + offset_ms`. Mặt trước lấy offset bằng `0`, mặt sau có thể dương, âm hoặc `null` nếu chưa biết. Mốc trong bảng và CSV luôn tính theo clip nguồn.
- **Khung bao.** `xywh` là tọa độ trái trên, chiều rộng và chiều cao theo tỷ lệ `0..1` của ảnh đúng chiều hiển thị. Giao diện vẽ theo vùng ảnh thật sau khi trừ phần viền. Nếu AI trả kết quả ở một số frame, hai bên chốt khoảng hiệu lực theo timestamp để khung cũ tự biến mất.

Ví dụ một xe trong `tracks.json`.

```json
{
  "vehicle_id": "P01-0018",
  "vehicle_type": "car",
  "status": "matched",
  "front": { "track_id": "18", "t_ms": 12400 },
  "rear": { "track_id": "7", "t_ms": 16800 }
}
```

Ví dụ bản ghi tương ứng trong `front_boxes.jsonl`.

```json
{"t_ms":12400,"boxes":[{"track_id":"18","xywh":[0.43,0.28,0.20,0.46]}]}
```

## CSV

Xuất UTF-8. Mỗi xe đã ghép có một dòng. Những track chưa ghép vẫn được xuất, với cột trống khi thiếu quan sát. Kết quả hợp lệ nhưng rỗng có thể xuất CSV chỉ gồm dòng tiêu đề.

```csv
pair_id,vehicle_id,vehicle_type,front_track_id,rear_track_id,front_time_ms,rear_time_ms,status
P01,P01-0018,car,18,7,12400,16800,matched
P01,P01-0019,truck,19,,15100,,front_only
P01,,car,,9,,21200,rear_only
```
