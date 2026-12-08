# Kế hoạch triển khai AI cho hệ thống theo dõi xe

[← Về README](../README.md) · [Thiết kế và hợp đồng giao diện](thiet-ke-va-tich-hop.md) · [Bộ kết quả mẫu](../ui/sample/)

## 1. Mục tiêu và phạm vi

Chương trình AI nhận **hai MP4 đã ghi của cùng một cặp camera**, phát hiện và theo dõi xe trong từng góc, rồi xác định các track thuộc cùng một xe. Khi xác nhận được liên kết, chương trình cấp **một ID chung** để giao diện hiển thị ở cả hai góc. Ví dụ track `18` ở mặt trước và track `7` ở mặt sau cùng mang ID `P01-0018`.

| Phần việc | Yêu cầu bản đầu |
| --- | --- |
| Đầu vào | Hai đường dẫn MP4, mã cặp, thư mục kết quả và cấu hình của cặp camera. Xử lý một cặp mỗi lần chạy. |
| Phát hiện | Dùng YOLOv10s của thầy làm baseline. Xuất khung bao theo frame cho các loại xe mà checkpoint hỗ trợ. |
| Theo dõi | Giữ ID nội bộ trong từng video. Mỗi góc có trạng thái tracker độc lập. |
| Ghép hai góc | Gán ID chung cho liên kết đủ bằng chứng. Xuất trạng thái rõ ràng cho track chỉ có ở một góc hoặc liên kết còn mơ hồ. |
| Bàn giao cho app | Một lệnh chạy được, bộ kết quả phiên bản 1, tiến độ và thông báo khi lỗi. App hiện có sẽ phát video, vẽ nhãn, tua theo ID và xuất CSV. |

**Mốc đầu tiên** là một cặp MP4 thật và một lượt chạy từ lệnh AI đến CSV trong app. OCR biển số, bổ sung lớp xe máy, huấn luyện Re-ID và nhận luồng camera trực tiếp là các nhánh mở rộng tùy yêu cầu và kết quả thử nghiệm.

## 2. Kiểm tra dữ liệu và checkpoint trước khi làm

1. **Lấy một cặp MP4 đã giải nén.** Mục lục `dataset_dot2.zip` có 7 tệp `truocN.mp4` và 7 tệp `sauN.mp4`. Tệp đang có là phần cuối của bộ nén nhiều phần. Cùng hậu tố chỉ là gợi ý ghép tệp. Hãy mở hai clip để kiểm tra chúng có quay cùng lượt xe hay không.
2. **Ghi thông số từng clip.** Lưu tên, độ dài, FPS danh nghĩa, độ phân giải, chiều ảnh và nguồn timestamp. Kiểm tra camera đứng yên hay di chuyển, có cùng vùng nhìn hay xe đi lần lượt qua hai góc, có đường rẽ hoặc đổi làn ở giữa hay không.
3. **Đánh dấu một đoạn đối chiếu bằng tay.** Ghi một số xe chắc chắn xuất hiện ở cả hai góc, thời điểm thấy rõ từng xe và những ca chỉ có một góc. Chọn thêm đoạn có hai xe giống nhau, che khuất hoặc đi sát nhau nếu video có.
4. **Chạy thử checkpoint trên vài frame thật.** Metadata của `best_ep32.pt` ghi YOLOv10s với các lớp `bus`, `car`, `license_plate`, `truck`. Dùng tên lớp thật khi lọc. `license_plate` chỉ cho vị trí biển số. Nếu cần xe máy hoặc đọc ký tự, phải bổ sung thành phần tương ứng. Giá trị `imgsz: 1024` trong cấu hình huấn luyện là mốc bắt đầu để thử inference. [Tài liệu YOLOv10](https://docs.ultralytics.com/models/yolov10/)

**Kết quả cần có sau bước này** là một cặp video đọc được, vài mốc xe đối chiếu bằng tay, sơ đồ đơn giản về vùng nhìn camera và môi trường Python đã tải được checkpoint từ nguồn của thầy.

## 3. Kiến trúc và luồng xử lý

```mermaid
flowchart LR
    F["MP4 mặt trước"] --> FT["Đọc PTS · YOLO · ByteTrack trước"]
    R["MP4 mặt sau"] --> RT["Đọc PTS · YOLO · ByteTrack sau"]
    FT --> S["Tóm tắt các track theo từng góc"]
    RT --> S
    C["Cấu hình cặp camera<br/>Offset, vùng và hướng di chuyển"] --> M["Tạo ứng viên và ghép một-một"]
    S --> M
    M --> O["Gán ID chung hoặc trạng thái chưa ghép"]
    O --> V["Kiểm tra và ghi JSON/JSONL"]
    V --> UI["App mở kết quả và xuất CSV"]
```

Cấu trúc mã gợi ý nếu hai bạn làm trong cùng repo. Tên bên dưới là phần cần triển khai.

```text
ai/
  run.py                  # Điểm vào CLI và điều phối một cặp video
  video.py                # Đọc frame, timestamp và thông tin clip
  tracking.py             # YOLO, tracker riêng mỗi góc và tóm tắt track
  matching.py             # Ghép ID giữa hai góc
  output.py               # Kiểm tra và ghi bộ kết quả
  configs/
    p01.yaml              # Các thông số đã chốt cho cặp P01
  tests/                  # Kiểm tra timestamp, ghép ID và đầu ra
```

Dùng môi trường Python riêng cho AI. Sau khi checkpoint chạy được, ghi lại phiên bản Python, PyTorch, Ultralytics và thư viện giải mã. Dùng bộ cài PyTorch tương ứng với CPU hoặc GPU trên máy chạy. Để giữ bản đầu đơn giản, chạy hai góc tuần tự và đo thời gian, RAM hoặc VRAM trước khi tối ưu. [Bộ chọn cài đặt PyTorch](https://pytorch.org/get-started/locally/)

## 4. Triển khai từng bước

### A. Đọc video và chuẩn hóa thời gian

- Dùng decoder như **PyAV** để lấy timestamp trình chiếu của frame. Tính thời gian từ `frame.pts * frame.time_base`, trừ gốc trình chiếu của clip, rồi ghi `t_ms` là số nguyên mili giây. Chỉ dùng FPS để suy ra timestamp khi đã xác minh clip có tốc độ frame cố định và có kiểm tra đối chiếu. [PyAV Time](https://pyav.org/docs/stable/api/time.html)
- Chọn quy ước frame theo **thứ tự trình chiếu**, sau khi áp dụng thông tin xoay của video. Nếu đưa khung vào mô hình bằng resize hoặc letterbox, đổi tọa độ về ảnh hiển thị trước khi xuất. Kiểm tra một frame gần đầu, giữa và cuối clip trên app để phát hiện lệch thời gian hoặc lệch hướng ảnh.
- **Căn đồng hồ hai clip** bằng sự kiện chung nhìn được ở hai góc hoặc dữ liệu đồng bộ của camera. Dùng `t_chung_ms = t_clip_ms + offset_ms`. Mặt trước lấy `0`. Nếu cùng một tín hiệu xuất hiện ở mặt trước lúc 8.000 ms và mặt sau lúc 6.400 ms, offset mặt sau là **+1.600 ms**. Nếu chưa có căn cứ, ghi `rear.offset_ms: null`. Khoảng thời gian một xe mất để đi giữa hai góc được đo riêng sau khi căn đồng hồ.
- Nếu có offset, kiểm tra thêm một mốc gần cuối clip. Sai lệch tăng dần cần được ghi nhận và xử lý trước khi dùng một offset cố định cho cả clip. Khi xuất `pts_origin_us`, đối chiếu với mốc frame mà app nhận để tránh trừ gốc hai lần.

### B. Detect và track trong mỗi video

1. **Chạy detector trên một clip ngắn trước.** Kiểm tra lớp dự đoán, xe xa, xe bị che và khung ở mép ảnh. Bản đầu xử lý từng frame để dễ kiểm tra. Benchmark rồi mới quyết định giảm kích thước đầu vào hoặc bỏ bớt frame.
2. **Dùng ByteTrack làm baseline.** Mỗi camera dùng tracker riêng và đặt lại trạng thái khi sang cặp mới. Khi chạy inference kèm tracker, kiểm tra ngưỡng confidence của detector và `track_low_thresh` trong đúng tệp cấu hình đang chạy để giữ các phát hiện điểm thấp cần cho bước khôi phục track. Lưu lại cấu hình đã dùng. [ByteTrack](https://arxiv.org/abs/2110.06864) · [Cấu hình tracking của Ultralytics](https://docs.ultralytics.com/modes/track/)
3. **Tạo hồ sơ ngắn cho mỗi track.** Lưu ID nội bộ, lớp xe ổn định qua các frame, mốc đầu/cuối, hướng, vùng vào/ra và vài quan sát rõ. Chọn một frame có khung thật làm mốc `t_ms` để bấm ID trong app sẽ thấy đúng xe. Kiểm tra track bị tách hoặc đổi ID trong cùng góc trước khi đánh giá ghép giữa hai góc.
4. Lưu bản ghi khung bao theo thời gian trong từng clip. Nếu frame được phân tích mà rỗng, ghi `boxes: []` để giao diện xóa khung cũ.

### C. Ghép cùng một xe giữa hai camera

Chọn baseline theo bố trí xác nhận ở mục 2. Với cảnh giao thông, vị trí, thời gian chuyển tiếp và đặc trưng của xe là các tín hiệu thường dùng để giới hạn ứng viên. [CityFlow](https://openaccess.thecvf.com/content_CVPR_2019/html/Tang_CityFlow_A_City-Scale_Benchmark_for_Multi-Target_Multi-Camera_Vehicle_Tracking_and_CVPR_2019_paper.html) · [Hệ thống theo dõi nhiều camera của AI City Challenge](https://openaccess.thecvf.com/content/CVPR2022W/AICity/papers/Li_Multi-Camera_Vehicle_Tracking_System_for_AI_City_Challenge_2022_CVPRW_2022_paper.pdf)

| Bố trí đã xác nhận | Cách tạo ứng viên |
| --- | --- |
| Hai góc cùng nhìn một phần đường | Sau khi căn thời gian, so xe cùng xuất hiện trong vùng chung. Khi cần so vị trí chính xác, dùng các điểm mốc thật để hiệu chuẩn về cùng mặt đường. |
| Xe ra khỏi góc trước rồi mới vào góc sau | Đánh dấu vùng xe rời mặt trước và đi vào mặt sau. Ghép ứng viên theo hướng, làn hoặc tuyến và khoảng thời gian di chuyển đo từ các xe đã đối chiếu. |
| Chưa biết vùng giao nhau hoặc độ lệch | Ghi nhận hạn chế dữ liệu, căn lại camera nếu tìm được mốc chung. Tạm giữ các liên kết mơ hồ ở trạng thái cần kiểm tra. |

1. **Lọc ứng viên trước khi chấm điểm.** Loại liên kết sai hướng, sai tuyến hoặc vượt cửa sổ thời gian đã xác nhận. Dùng loại xe và màu để hỗ trợ. Hai xe giống nhau cần thêm bằng chứng.
2. **So sánh trên nhiều frame rõ của mỗi track.** Bắt đầu bằng dấu hiệu sẵn có từ dữ liệu. Thử embedding Re-ID đã kiểm tra trên góc trước/sau nếu baseline còn ghép nhầm. Nếu có OCR, chỉ dùng kết quả biển số đủ rõ và nhất quán để củng cố hoặc loại một liên kết.
3. **Ghép một-một.** Mỗi track trước hoặc sau chỉ tham gia một liên kết được xác nhận. Với nhiều ứng viên, dùng tối ưu gán cặp như `scipy.optimize.linear_sum_assignment` và cho phép track không được ghép. Chỉ xác nhận khi điểm đạt ngưỡng và đủ cách biệt so với ứng viên cạnh tranh. Hiệu chỉnh ngưỡng trên cặp đã gán nhãn tay. [SciPy Linear Assignment](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html)
4. **Cấp ID theo từng cặp.** Dùng quy ước như `P01-0018` cho liên kết đã xác nhận. Nếu hai ứng viên gần nhau, giữ track cần kiểm tra và ghi lý do trong log. Giữ riêng track chỉ xuất hiện ở một góc.

### D. Ghi kết quả để giao diện mở được

Soát số dòng, phạm vi khung, thứ tự thời gian và tính nhất quán của ID. Xuất một thư mục cho mỗi lần chạy, tránh ghi lẫn với kết quả cũ. Ghi `manifest.json` sau khi ba tệp dữ liệu còn lại đã sẵn sàng, rồi trả mã thoát `0`. Nếu có lỗi, gửi trạng thái `failed` và trả mã khác `0`.

## 5. Cấu hình đề xuất

Mẫu YAML dưới đây là **cấu hình cần triển khai**. Các trường `null` về vùng, offset và ngưỡng chỉ điền sau khi có clip thật để đo.

```yaml
runtime:
  device: auto               # Chương trình tự chọn GPU khả dụng hoặc CPU
detector:
  weights: "Ref/best_ep32.pt" # Đường dẫn mẫu, sửa theo vị trí trên máy AI
  image_size: 1024
  every_n_frames: 1
  vehicle_classes: [bus, car, truck]
  confidence: null           # Chốt cùng ngưỡng thấp của tracker và kết quả thử
tracker:
  config: "bytetrack.yaml"
pair:
  layout: unknown            # overlap hoặc sequential sau khi khảo sát
  front_offset_ms: 0
  rear_offset_ms: null
  front_exit_polygon: null   # Danh sách điểm x,y theo tỉ lệ 0..1 nếu cần
  rear_entry_polygon: null
matching:
  min_travel_ms: null        # Đo trên cặp camera cụ thể
  max_travel_ms: null
  min_score: null
  min_margin: null           # Chênh lệch với ứng viên cạnh tranh
output:
  box_hold_ms: 100
```

- Khi cấu hình thiếu tham số cần thiết để ghép, vẫn có thể phát hiện và theo dõi từng góc. Các liên kết chưa xác nhận giữ trạng thái phù hợp. Ghi rõ tham số còn thiếu trong thông báo từng lần chạy.
- Chốt quy ước đọc đường dẫn tương đối trong YAML. Khi gọi từ app, dùng đường dẫn tuyệt đối cho script, cấu hình và checkpoint nếu chúng nằm ở các repo hoặc thư mục khác nhau.
- `box_hold_ms` quyết định khung được giữ bao lâu giữa hai bản ghi. Thử mức mặc định trước, rồi chỉnh theo khoảng cách giữa các frame đã phân tích. Xác minh trong app khung biến mất sau khi xe rời hình.

## 6. Lệnh chạy và hợp đồng với app

### CLI cần cung cấp

Sau khi triển khai `ai/run.py`, chạy thử một cặp từ PowerShell tại gốc repo. Dùng Python thuộc môi trường AI.

```powershell
& 'D:\path-to-ai-env\Scripts\python.exe' .\ai\run.py `
  --config .\ai\configs\p01.yaml `
  --front .\datasets\truoc1.mp4 --rear .\datasets\sau1.mp4 `
  --pair-id P01 --output-dir .\runs\p01-thu
```

Trong **Cấu hình AI** của app, nhập `python.exe` của môi trường AI vào **Chương trình**. Ở **Đối số trước**, nhập đường dẫn tuyệt đối tới `run.py`, sau đó `--config` và đường dẫn tuyệt đối tới YAML, mỗi mục một dòng. App tự nối `--front`, `--rear`, `--pair-id` và `--output-dir`. App tạo sẵn thư mục đầu ra rỗng khi gọi AI. Entry point cần chấp nhận thư mục đã tồn tại và còn rỗng.

Thông báo tiến độ ghi **UTF-8, mỗi sự kiện một dòng JSON** trên stdout và flush khi gửi. Ghi log chẩn đoán vào stderr. Ví dụ hai sự kiện trong một lần chạy thành công.

```jsonl
{"status":"running","stage":"Tracking rear","progress":55}
{"status":"completed"}
```

Khi chạy lỗi, có thể gửi `{"status":"failed","message":"Unable to open rear video"}` rồi thoát khác `0`. Dùng tiến độ là số nguyên từ 0 đến 100 hoặc bỏ trường này khi chưa có ước lượng.

### Bốn tệp đầu ra bắt buộc

| Tệp | Quy ước app đang dùng |
| --- | --- |
| `manifest.json` | `schema_version: 1`, `pair_id` và hai đối tượng `front`, `rear`. Mỗi đối tượng có `media_path`. Có thể có `offset_ms`, `duration_ms`, `fps`, `pts_origin_us`. Đường dẫn tương đối tính từ thư mục kết quả. Mặc định mặt trước là `0`, mặt sau là `null`. Có thể thêm `box_hold_ms` ở cấp manifest. |
| `tracks.json` | Mảng bản ghi với `vehicle_id`, `vehicle_type`, `status`, `front` và `rear`. Mỗi quan sát có `track_id` và `t_ms`. Góc thiếu quan sát dùng `null`. |
| `front_boxes.jsonl`, `rear_boxes.jsonl` | Mỗi dòng có `t_ms` **tăng dần**, `boxes` và `frame_index` nếu có. Mỗi box có `track_id` và `xywh` chuẩn hóa theo ảnh hiển thị, với `x+w` và `y+h` không vượt 1. |

- **`matched`** cần ID chung, cả hai quan sát và khung của từng track tại mốc đối chiếu. ID chung phải duy nhất trong cặp.
- **`front_only` / `rear_only`** chỉ có quan sát ở góc tương ứng. Giao diện vẫn xuất được một dòng CSV cho track đó.
- **`needs_review`** dùng khi có dữ kiện nhưng chưa đủ để xác nhận. Có thể có một hoặc hai quan sát. Nếu nhiều ứng viên cạnh tranh, giữ danh sách ứng viên trong log và chỉ đưa mỗi track nội bộ vào một bản ghi kết quả. Không lặp cùng `track_id` trong cùng một góc giữa các dòng.
- Đầu ra hợp lệ khi không có xe gồm `tracks.json` là `[]` và hai tệp JSONL hợp lệ có thể trống hoặc có các dòng `boxes: []`. Dữ liệu hỏng hoặc video không đọc được cần báo lỗi rõ.

Ví dụ một bản ghi đã ghép khớp với bộ mẫu trong repo.

```json
{
  "vehicle_id": "P01-0018",
  "vehicle_type": "car",
  "status": "matched",
  "front": {"track_id": "18", "t_ms": 2120},
  "rear": {"track_id": "7", "t_ms": 4080}
}
```

## 7. Kiểm thử và tiêu chí bàn giao

| Kiểm tra | Cách đánh giá |
| --- | --- |
| Phát hiện theo lớp | Kiểm tra frame có nhãn, ghi xe bỏ sót và khung nhầm theo từng loại. Tính precision, recall và mAP nếu có bộ nhãn khung bao. |
| Track từng góc | So lại vài lượt xe xuyên suốt clip. Ghi các lần đổi ID, tách track và xe mất khi bị che. |
| Ghép hai góc | So danh sách ghép với các cặp xe xác nhận bằng tay. Tính precision = số cặp ghép đúng / số cặp dự đoán đã ghép, và recall = số cặp ghép đúng / số cặp thật trong tập đánh giá. Báo riêng ghép nhầm, bỏ sót và ca mơ hồ. |
| Tình huống khó | Thử hai xe cùng loại gần nhau, xe thiếu một góc, occlusion, offset chưa biết, video khác FPS và đầu vào không đọc được. Dùng đoạn kiểm tra độc lập với đoạn đã dùng để chỉnh ngưỡng. |
| Tốc độ và tài nguyên | Ghi thời gian cho các bước decode, detect, track và ghép, cùng kích thước đầu vào và cấu hình máy. Dùng số đo để quyết định giảm kích thước ảnh hoặc tốc độ lấy frame. |
| Tích hợp | App chạy được lệnh AI trên một cặp thật, nạp đủ bốn tệp, bấm ID thấy cùng xe ở hai góc, giữ được trạng thái chưa ghép và xuất CSV đúng. |

Kiểm tra nhanh file đầu ra bằng **bộ đọc thật của app**. Chạy lệnh này trong repo giao diện sau khi đã có kết quả và thay đường dẫn khi cần.

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from ui.data import read_bundle; b = read_bundle(Path('runs/p01-thu')); print(b.pair.pair_id, len(b.tracks))"
```

### Thứ tự làm đề xuất

| Mốc | Bàn giao |
| --- | --- |
| **1 · Dữ liệu và môi trường** | Một cặp thật, vài xe gán nhãn bằng tay, thông tin bố trí camera và YOLO chạy được trên một clip. |
| **2 · Tracking riêng hai góc** | Hai tệp khung theo timestamp và danh sách track dùng được. Tua thử đúng vị trí xe trên app bằng dữ liệu này. |
| **3 · Ghép ID** | Baseline một-một đã kiểm tra, có mẫu ghép đúng và mẫu chưa ghép. Ghi ngưỡng đã chọn và các ca còn nhầm. |
| **4 · Nối với giao diện** | Lệnh CLI và cấu hình chạy được, đủ bốn tệp đầu ra, báo tiến độ/lỗi và một lượt chạy thật đến CSV trên máy demo. |
| **5 · Hoàn thiện** | Chạy các cặp còn lại đã xác minh, lưu cấu hình theo cặp và báo cáo kết quả. Hướng dẫn người làm UI cách chạy lại. |

**Bộ bàn giao cuối** gồm mã AI, danh sách phiên bản thư viện, cấu hình một cặp đã thử, lệnh chạy, bộ kết quả mẫu thật và bảng tổng hợp chất lượng ghép ID. Với yêu cầu quay thật, dùng hai camera ghi MP4 để kiểm chứng bản đầu. Nếu cần trực tiếp, chốt thêm nguồn hai luồng, timestamp chung và cách gửi khung bao cùng ID trong lúc phát.
