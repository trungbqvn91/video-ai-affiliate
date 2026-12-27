# Video AI affiliate TikTok: chọn sản phẩm, làm video, đăng

Bộ công cụ làm video POV bằng AI (Google Flow/Veo) cho sản phẩm TikTok Shop và đăng qua điện thoại Android.
Đọc file này để cài đặt, đọc [HUONG-DAN.md](HUONG-DAN.md) để làm hằng ngày.

## Nói trước về giới hạn
- Công cụ được viết cho **một máy Windows và một điện thoại cụ thể** (Poco X3, 1080×2400, tiếng Việt). Điện thoại khác thì toạ độ bấm sẽ sai: nhờ Claude đo lại và sửa. Không muốn dùng điện thoại thì đăng trên máy tính (HUONG-DAN.md mục 3a).
- Giao diện TikTok, Shopee, Flow đổi thường xuyên. Công cụ dừng khi không chắc; xem ảnh chụp rồi sửa.
- Bản này **chưa được cài thử trên máy thứ hai**. Lần đầu nên chạy từng bước và xem kết quả.
- Nên dùng cùng Claude Code: mở thư mục này, Claude đọc `CLAUDE.md` và giúp cài, chạy, sửa.

## Bắt buộc đặt vào D:\CLAUDE
Mã đang ghi cứng đường dẫn `D:\CLAUDE\...`. Giải nén file zip (hoặc `git clone`) sao cho có `D:\CLAUDE\video-factory`, `D:\CLAUDE\web-playbooks`, `D:\CLAUDE\script-factory`.

Không có ổ D thì tạo bằng `subst D: C:\thu-muc-nao-do`. Nếu `D:\CLAUDE` đã có sẵn, giải nén ra chỗ khác rồi chép các thư mục vào.

## Cần có
| Thứ | Để làm gì | Ghi chú |
|---|---|---|
| Python 3.12, ffmpeg, Google Chrome, adb | chạy công cụ | ffmpeg và adb phải có trong PATH |
| Tài khoản Google Flow | tạo ảnh và clip | tài khoản thường có tín dụng mỗi ngày; Pro tạo ảnh tốt |
| Khoá Gemini | kiểm ảnh, đọc video | có bản miễn phí |
| Khoá Genmax | giọng đọc | trả phí |
| Kalodata (không bắt buộc) | tìm sản phẩm đang chạy ads ra đơn | tài khoản của riêng bạn; phần cầu nối được gửi sau |
| Hub dữ liệu | chọn sản phẩm, video win | **địa chỉ (`HUB_URL`) và khoá do người chia sẻ gửi riêng** |
| Điện thoại Android bật gỡ lỗi USB | đăng video | TikTok đã đăng nhập sẵn |

## Cài đặt

    pip install playwright uiautomator2 pillow numpy opencv-python faster-whisper google-genai websockets
    playwright install chromium

Môi trường chấm ảnh (riêng, mã gọi đúng đường dẫn này):

    python -m venv D:\CLAUDE\web-playbooks\tools\clip-gate\.venv
    D:\CLAUDE\web-playbooks\tools\clip-gate\.venv\Scripts\pip install pillow numpy opencv-python google-genai

### Khoá (không bao giờ đưa lên git)
1. `D:\CLAUDE\_shared-keys.env`, chép từ `mau\_shared-keys.env.mau`.
2. `D:\CLAUDE\tiktok-scraper\secrets\hub-prod.local.json`, chép từ `mau\hub-prod.local.json.mau`.
3. Biến môi trường `HUB_URL` là địa chỉ Hub.

### Tài khoản Flow
1. Chép `mau\tai-khoan.json.mau` thành `web-playbooks\sites\google-flow\tai-khoan.json`, điền tài khoản của mình.
2. Đăng nhập tay từng hồ sơ:
   `powershell -File web-playbooks\sites\google-flow\driver\start_chrome_flow.ps1 -Profile $env:USERPROFILE\.flow-profiles\acc1 -Port 9333 -Visible`
3. Trong Flow tạo một dự án, dán địa chỉ dự án vào `project` của tài khoản. Chỗ nào trong mã ghi `MA-DU-AN-CUA-BAN` thì đặt biến `FLOW_PROJECT_URL`.

### Tên kênh của bạn
Trong mã, tên kênh được thay bằng `kenh_chinh1`, `kenh_chinh2`, `kenh_phu1`…, tài khoản Shopee là `shopee_tk1`, `shopee_tk2`. Tìm và thay bằng tên thật trong `research\da-kenh-affiliate\dien-thoai\` và `research\kich-ban-win\khao_sat_sp.py`.

### Nhân vật
Cảnh có người mẫu cần một ảnh mặt **của bạn hoặc nhân vật bạn có quyền dùng**, khai trong `sp.json` (`"nguoi": {"anh": ..., "canh": [...]}`). Repo không kèm ảnh nhân vật.
