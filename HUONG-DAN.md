# Làm hằng ngày: chọn sản phẩm → làm video → đăng

Mọi lệnh chạy trong `D:\CLAUDE\video-factory`, thêm `python -X utf8` phía trước.
`<run>` là thư mục làm việc của một sản phẩm, ví dụ `runs\01-01-giay`.

## 1. Chọn sản phẩm (từ Hub)
    python -X utf8 research\kich-ban-win\chon_sp.py --top 12

Đọc bảng xếp hạng của Hub, bỏ sản phẩm đã làm và ngành cấm, Gemini chấm độ dễ làm bằng AI (đặt biến `GEMINI_API_KEY`, hoặc thêm `--khong-ai`).

`chon_ads.py`, `chon_ket_hop.py`, `ra_don.py` cần Kalodata: **chỉ dùng được khi bạn có tài khoản Kalodata riêng** và được người chia sẻ gửi thêm phần cầu nối. Chưa có thì bỏ qua.

Ưu tiên: video gần đây còn ra đơn, đang chạy ads, bao bì ít chữ, tay cầm thao tác dễ.
Bỏ: đồ chơi, ngành TikTok cấm, sản phẩm sức khoẻ.

**Khảo sát trước khi làm ảnh** (`khao_sat_sp.py <run> <product_id>`, điện thoại đang cắm). Đủ cả 4 mới làm:
gắn giỏ được trên đúng tài khoản; listing ghi kích thước (đồ gia dụng, nội thất, trang trí); đánh giá chấp nhận được; còn hàng.

## 2. Làm video (3 video mỗi sản phẩm)
1. Xem video win của SP: `research\kich-ban-win\quet_video_sp.py <product_id> --tu-khoa "tên"`.
2. Viết `sp.json` theo [mau/sp.json](mau/sp.json): ảnh tham chiếu, mô tả, 6 cảnh, lời và caption của 3 video.
   - A theo video win (cảnh đầu học theo cảnh đầu của họ), B theo khung kịch bản, C góc khác.
3. `research\san-xuat\tao_run.py <run> sp.json`
4. `research\san-xuat\lam_ngay.py <run> anh`, **xem bằng mắt** `sp1\to.jpg`: chữ méo, tay thừa ngón, sai sản phẩm, người cụt đầu.
5. `lam_ngay.py <run> chon sp1:A1,B2,C1,D1,E1,F1`
6. `lam_ngay.py <run> clip` (tốn tín dụng; xem số dư bằng `tin_dung.py`)
7. `lam_ngay.py <run> video`, xem lại video.
8. `lam_ngay.py <run> kiem`. Mã thoát khác 0 thì **không đăng**.

Ảnh miễn phí, clip tốn tín dụng: lọc kỹ ở bước ảnh.

## 3. Đăng video
Có hai đường, chọn đường hợp với máy của bạn.

### 3a. Đăng trên máy tính (không cần điện thoại)
Vào TikTok Studio trên trình duyệt, tải video lên, dán caption, gắn sản phẩm (nếu tài khoản của bạn hiện mục này trên web), bật nhãn AI rồi đăng hoặc hẹn giờ. Làm tay được ngay; muốn tự động thì nhờ Claude viết công cụ Playwright. Repo này không kèm công cụ đăng trên máy tính.

### 3b. Đăng qua điện thoại (công cụ có sẵn)
**Toạ độ bấm trong mã được đo trên Poco X3 (1080×2400, tiếng Việt). Điện thoại của bạn gần như chắc chắn khác độ phân giải hoặc giao diện.** Đừng chạy ngay: nhờ Claude chạy từng bước, chụp màn hình, so với mã rồi sửa toạ độ cho máy của bạn. Các tệp cần xem: `tiktok\dang_tiktok_dt.py`, `tk_tiktok.py`, `dang_shopee.py` và `runs\kenh1-0712\bat_ai.py`.
    cd research\da-kenh-affiliate\dien-thoai
    python -X utf8 hang_doi.py them --nen tiktok --tk <tài khoản> --video X.mp4 --caption cap.txt --pid <product_id> --ten "tên trên chip sản phẩm"
    python -X utf8 chay_hang_doi.py

- Lần đầu trên máy mới **đừng** dùng `chay_hang_doi.py`: chạy `hang_doi.py chuan-bi`, xem ảnh, rồi `hang_doi.py duyet`.
- Công cụ dừng khi sai tài khoản, lệch caption, không bật được nhãn AI. Thấy captcha thì tự giải bằng tay.
- **Không sửa `hang_doi.json` khi đang đăng**: thay đổi sẽ bị ghi đè.
- Shopee: `dang_shopee.py chuan-bi --tk chinh --video ... --caption ... --anh <thư mục>` rồi `dang_shopee.py dang --anh <thư mục>`. Đối chiếu trang cá nhân sau khi đăng.

## Luật nội dung (vi phạm là mất giỏ, trừ điểm kênh)
- Bật nhãn **"Nội dung do AI tạo"** cho mọi video.
- **Không dùng nguyên ảnh hay khung hình của người khác** (ảnh shop, ảnh review, video khác), kể cả làm nền mờ. Ảnh shop chỉ để AI tham chiếu. Không cắt logo/nhãn từ ảnh shop dán vào.
- Lời và chữ khớp trang sản phẩm. Không nói giá chính xác, "số 1", "tốt nhất", "rẻ nhất", cam kết y tế.
- Đồ chơi, nội thất, đồ gia dụng: ghi kích thước D×R×C ở caption và chữ màn hình.
- Nhiều video cùng sản phẩm: mỗi video thông tin mới. Không đăng cùng nội dung lên nhiều kênh.
- Tối đa 5 hashtag. Caption phải có hashtag đầu tiên là `#TTSEcampus` (chiến dịch của người viết); không tham gia thì sửa dòng kiểm này trong `tao_run.py` và `hang_doi.py`.
- Cắt biểu tượng Gemini ở góc phải dưới (công cụ ghép đã làm sẵn).
- Kiểm thông báo vi phạm kênh mỗi ngày. Video mất giỏ mà sản phẩm còn hàng nghĩa là bị phạt.

Quy định TikTok thay đổi: kiểm lại ở trung tâm chính sách trước khi tin danh sách này.

## Làm lại sản phẩm đang ra đơn
Đủ sản phẩm mới trước, tín dụng dư mới làm lại: dùng lại clip cũ, đổi cảnh mở đầu và lời theo video đang có lượt xem cao. Không hiệu quả thì dừng.
