# Báo cáo kiểm thử và giới hạn

Bản 1.0.0 — phạm vi: luồng chính "thêm nguồn → chọn bài → sắp xếp → xuất USB" (theo thỏa thuận thu gọn).

## Đã kiểm tra thành công (45 bài kiểm thử tự động + kiểm tra thủ công)

| Hạng mục | Kết quả |
|---|---|
| Quét thư mục; đọc ZIP, 7Z qua 7-Zip không giải nén cả file | Đạt |
| File nén có mật khẩu (ZIP, 7Z, 7Z mã hóa cả tên file): báo cần mật khẩu, báo sai mật khẩu, quét đúng khi nhập đúng | Đạt |
| Đọc danh sách file RAR thật (7-Zip) | Đạt (chỉ liệt kê; xem giới hạn) |
| Tên tiếng Việt, ký tự đặc biệt (`[ ] ( ) : ? *`), thiếu tag → dùng tên file | Đạt |
| Tìm kiếm không phân biệt hoa thường và dấu tiếng Việt; 30.000 bài: nạp 0,26 s, tìm 0,016 s | Đạt |
| Nhiều bài trùng tên ở các nguồn khác nhau được phân biệt và xuất đúng nội dung từng nguồn | Đạt |
| Quét gia tăng (chỉ bài mới); bài bị xóa khỏi nguồn được đánh dấu thiếu; hủy quét an toàn | Đạt |
| Nguồn bị di chuyển/xóa: báo thiếu, bài vẫn nằm trong danh sách, xuất bỏ qua và liệt kê lý do | Đạt |
| File nén và thư mục nguồn không bị thay đổi sau quét và xuất (so sánh mã băm) | Đạt |
| Danh sách xuất tự lưu và mở lại đúng thứ tự; chỉ còn một danh sách xuất (không còn tạo/đổi tên/nhân bản/xóa danh sách) | Đạt |
| Chèn, xóa, đưa lên đầu/xuống cuối/lên/xuống nhiều bài giữ thứ tự tương đối | Đạt |
| Xuất đúng thứ tự và đánh số liên tục; bài lặp lại; xuất 1.200 bài đúng thứ tự và đúng nội dung từng file | Đạt |
| Hủy khi đang xuất: `PLAY` cũ còn nguyên, không còn thư mục dở dang | Đạt |
| Mô phỏng rút USB giữa chừng (lỗi I/O): `PLAY` cũ còn nguyên; thư mục tạm dở dang được dọn ở lần xuất sau | Đạt (mô phỏng) |
| Mô phỏng hết dung lượng; kiểm tra trước khi xuất (dung lượng, đích trong nguồn, FAT32 > 4 GB) | Đạt (mô phỏng) |
| Khôi phục nếu bị ngắt giữa hai lần đổi tên thư mục | Đạt |
| Nghe thử bài trong file 7z (giải nén tạm, phát, tua, dọn tạm) | Đạt |
| USB chứa file exe được chọn sẵn làm đích; vẫn đổi được | Đạt (kiểm tra bằng danh sách ổ giả lập) |
| Mở từ USB (giả lập): tự thêm file nén và thư mục nhạc, bỏ qua `PLAY` và thư mục phần mềm, không hỏi; gỡ nguồn rồi mở lại không bị thêm lại | Đạt (USB giả lập bằng thư mục) |
| Tự cập nhật đường dẫn nguồn khi USB đổi ký tự ổ | Đạt (giả lập) |
| Cây Nguồn › thư mục con (cả file nén); kéo hoặc chuột phải cả thư mục vào Danh sách xuất (nhấp đúp chỉ mở/đóng, không tự thêm), thứ tự tự nhiên, không trùng bài; thư mục có ký tự `% _ [ ]` | Đạt (kiểm tra bằng mã, chưa kéo chuột thật) |
| Quét file nén: ghi ngay danh sách bài theo tên file, đọc tag ở nền; hủy giữa chừng vẫn dùng được và lần sau đọc tiếp; không đếm bài hai lần | Đạt |
| Mở lại từ USB khi nguồn đã có (hoặc dở dang): dòng trạng thái không bị kẹt; nguồn chưa quét xong được quét tiếp; nguồn 0 bài hiện lý do | Đạt |
| Thanh tiến độ và nút Hủy ở giai đoạn dò nhạc trên USB; hủy thì không tự thêm nguồn | Đạt |
| Xuất ngay khi còn đọc tag ở nền (tự tạm dừng việc đọc) | Đạt |
| Nhấp đúp thư mục ở cây chỉ mở/đóng, không tự thêm bài; thêm bằng kéo thả hoặc chuột phải | Đạt |
| Xuất nhiều nhóm (60 bài, giải nén nền): đúng thứ tự và nội dung; lỗi giữa chừng và hủy dọn sạch thư mục tạm, không còn luồng chạy ngầm, `PLAY` cũ còn nguyên | Đạt |
| Chọn USB ngay trong cột Danh sách xuất; đổi USB thì danh sách = nội dung `PLAY` (hỏi trước khi thay danh sách đang soạn; USB chưa có `PLAY` thì giữ danh sách); hộp thoại xuất lấy sẵn USB đang chọn; sau khi xuất danh sách đồng bộ theo `PLAY` | Đạt (USB giả lập) |
| Nhận diện thư mục `PLAY` xuất bằng bản cũ (không có danh mục) theo dung lượng + tên bài, ghi danh mục; file lạ không bị đụng tới | Đạt |
| Cập nhật nhanh: chỉ thêm vào cuối (chỉ chép bài mới, file cũ không bị ghi lại); bỏ/chèn/đổi thứ tự (đánh số lại đúng, đúng nội dung); không có gì đổi thì không chép; từ chối khi `PLAY` chưa có danh mục | Đạt |
| Cập nhật nhanh bị hủy hoặc lỗi ghi giữa chừng: các bài trên USB giữ nguyên | Đạt (mô phỏng) |
| Cập nhật nhanh bị ngắt đúng lúc đổi tên: lần sau làm nốt theo nhật ký | Đạt (mô phỏng) |
| Mở từ USB: tự nạp danh sách xuất từ nội dung `PLAY`; nút Lấy từ USB; hộp thoại xuất hiện lựa chọn cập nhật nhanh và chạy được | Đạt (USB giả lập bằng thư mục) |
| Danh sách xuất đánh dấu ✓ đã có trong PLAY / ＋ chưa xuất / ✗ chỉ có trong PLAY (kể cả file lạ, PLAY cũ không danh mục); không ghi gì vào PLAY | Đạt (USB giả lập bằng thư mục; màu chỉ xem qua ảnh chụp ngầm) |
| Hiển thị: dòng đang chọn nổi rõ ở danh sách xuất, bảng, cây (kiểm tra bằng ảnh chụp); cột Tên đủ rộng, Album và Nguồn ẩn mặc định | Đạt |
| Bản zip và bản exe một file (onefile) chạy khi PATH chỉ có `System32`; selftest thoát mã 0; cửa sổ mở được (zip khoảng 4 giây, onefile khoảng 6 giây) | Đạt |
| Nhận diện đuôi các định dạng yêu cầu (MP3, AAC, M4A, OGG, Opus, WMA, FLAC, ALAC, WAV, AIFF, PCM, DSD, AMR, MIDI, AC3, DTS…) | Đạt |
| Exe đóng gói chạy khi PATH chỉ có `System32` (không Python, không 7-Zip hệ thống); dữ liệu nằm cạnh exe; cửa sổ mở được | Đạt |

## Giới hạn và điều chưa kiểm chứng

- **Chưa thử trên loa thật nào (kể cả JBL PartyBox On-The-Go).** Thứ tự phát trên thiết bị phụ thuộc firmware của loa. Phần mềm ghi tuần tự vào thư mục trống để thứ tự tên và thứ tự ghi trùng nhau, nhưng bạn cần tự nghe thử trên loa.
- **Chưa ghi thử lên USB thật.** Xuất được kiểm thử trên thư mục giả lập USB. Việc rút USB và hết dung lượng chỉ được mô phỏng bằng lỗi I/O.
- **RAR:** chưa có công cụ tạo RAR nên chưa quét thử một file RAR chứa nhạc (chỉ kiểm tra liệt kê). RAR có mật khẩu và nhiều phần dựa vào 7-Zip, chưa kiểm thử.
- **Định dạng:** kiểm thử đọc tag và thời lượng chỉ với WAV (có/không tag). MP3, FLAC, M4A, OGG, Opus, WMA, DSD, AC3 dựa vào thư viện `mutagen`; MIDI, AMR, PCM thô không có tag nên dùng tên file và thời lượng "—". Ảnh bìa chưa hỗ trợ.
- **Phát thử** bằng bộ giải mã của Windows/Qt: định dạng hiếm (DTS, DSD, APE…) có thể không nghe thử được dù vẫn xuất được.
- **Chưa làm (đã thỏa thuận hoãn):** hàng đợi riêng với Repeat/Shuffle, phát hiện bài trùng, hồ sơ thiết bị tùy biến, sao lưu/khôi phục bằng nút (có thể chép thư mục `Data`), giao diện sáng.
- Phần mềm kiểm tra định dạng loa hỗ trợ bằng danh sách mặc định chung (mp3, wav, flac, m4a, aac, ogg, wma), chỉ để cảnh báo; không phải thông số của riêng thiết bị nào.
- Quét lần đầu một file 7Z/RAR dạng solid lớn có thể chậm.
- Giao diện đã kiểm tra bằng ảnh chụp và test tự động, chưa kiểm tra thao tác kéo thả bằng chuột thật.
- **Cập nhật nhanh và thứ tự ghi trên USB:** chỉ thêm bài vào cuối thì thứ tự ghi vẫn đúng. Khi bỏ, chèn hoặc đổi thứ tự, tên file đúng số nhưng thứ tự ghi trong bảng thư mục USB có thể không khớp; loa phát theo thứ tự ghi có thể phát lệch (hộp thoại có cảnh báo; chọn Xuất lại toàn bộ để chắc chắn). Chưa kiểm chứng trên USB và loa thật.
- **Cập nhật nhanh cần file danh mục** `.usbmm_manifest.json` do phần mềm ghi trong `PLAY`. Thư mục `PLAY` xuất từ phiên bản/cách khác không có danh mục nên cần xuất toàn bộ một lần. Nạp danh sách từ USB chỉ khớp được các bài có nguồn trong thư viện (khớp theo tên nguồn, đường dẫn trong nguồn và dung lượng).
- **Tốc độ xuất:** việc giải nén nhóm kế tiếp ở nền và ép ghi song song được đo trên ổ SSD (100 bài, 165 MB): chênh lệch nằm trong mức nhiễu của máy (khoảng 4 giây cho cả hai cách). Lợi ích trên USB thật chưa được đo; tốc độ ghi của chính USB vẫn là giới hạn chính.
- **Quét file nén:** bước đọc tag (ca sĩ, thời lượng) phải giải nén tạm; với RAR/7Z dạng solid lớn trên USB chậm bước này khá lâu (danh sách bài hiện ngay, xuất không phải chờ). Quét RAR chứa nhạc thật chưa được kiểm thử.
- **Bản onefile** giải nén vào thư mục tạm mỗi lần mở (mở chậm hơn bản zip vài giây). Exe chưa ký số nên Windows SmartScreen có thể cảnh báo ở lần mở đầu.
