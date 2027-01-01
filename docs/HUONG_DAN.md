# USB Music Manager — Hướng dẫn sử dụng

Phần mềm giúp bạn **chọn bài từ nhiều nguồn (file ZIP / RAR / 7Z, thư mục), sắp xếp thứ tự tùy ý, rồi xuất ra USB**
thành các file thật được đánh số `001 - …`, `002 - …`, `003 - …` để loa phát đúng thứ tự bạn muốn.

> Đây không phải phần mềm chính thức của JBL hay bất kỳ hãng loa nào.

## 1. Chạy phần mềm

- Mở `USBMusicManager.exe` trong thư mục `USBMusicManager` (không cần cài đặt, không cần Python, không cần Internet, không cần quyền Admin).
- Có thể chép **cả thư mục** `USBMusicManager` vào USB hoặc ổ cứng và chạy ở đó.
- Dữ liệu (thư viện, danh sách đã lưu) nằm trong thư mục `Data` cạnh file exe. Chép cả thư mục là mang theo được toàn bộ.
- **Khi chạy từ USB** (cách đơn giản nhất): chép thư mục `USBMusicManager` vào USB cùng nhạc của bạn, mở phần mềm — nó **tự tìm và thêm** các file nén (ZIP/RAR/7Z) và các thư mục có nhạc trên USB, quét xong là thấy ngay cây thư mục, danh sách bài và Danh sách xuất. Chọn bài, bấm *Xuất ra USB*, xong.
  - Hộp thoại xuất tự chọn sẵn chính USB đó; bạn vẫn đổi sang USB khác được.
  - Thư mục `PLAY` (nơi xuất ra) và thư mục của phần mềm không bao giờ bị lấy làm nguồn nhạc.
  - Nguồn nào bạn đã *Gỡ khỏi thư viện* sẽ không bị tự thêm lại.
  - Nếu USB đổi ký tự ổ (E: thành F:) khi cắm sang máy khác, đường dẫn nguồn trên USB được tự cập nhật, danh sách vẫn giữ nguyên.
  - Chỉ tìm trong 4 cấp thư mục đầu; nhạc để lẻ ngay ở gốc USB không được tự thêm (hãy đặt vào một thư mục).

## 2. Quy trình dùng cơ bản

1. **Thêm nguồn nhạc**: bấm *＋ Thêm file nén…* hoặc *＋ Thêm thư mục…*, hoặc kéo thả file/thư mục vào cửa sổ. Có thể chọn nhiều file nén cùng lúc.
   Phần mềm chỉ đọc danh sách bài trong file nén, **không giải nén cả file**. Lần sau thêm nhạc mới, chỉ bài mới được quét thêm.
   Với file nén, danh sách bài hiện **ngay** (tên bài lấy từ tên file); sau đó phần mềm đọc tiếp ca sĩ, album, thời lượng ở nền (có thanh tiến độ, bấm *Hủy* nếu không cần; lần quét sau sẽ đọc tiếp). File RAR/7Z dạng solid lớn đọc bước này khá lâu.
   Chuột phải vào tiêu đề bảng để bật/tắt cột (Album và Nguồn ẩn mặc định).
2. **Tìm bài**: gõ vào ô tìm kiếm (không cần gõ dấu, không phân biệt hoa thường). Bấm tiêu đề cột để sắp xếp.
3. **Chọn bài vào Danh sách xuất**: chọn một hoặc nhiều bài (Ctrl / Shift) rồi nhấp đúp, bấm *Thêm vào danh sách xuất ➜*, hoặc kéo thả sang bên phải. Một bài có thể thêm nhiều lần.
   - **Cả thư mục / cả file nén một lần**: ở cây bên trái thư viện (Nguồn › thư mục con), **kéo cả thư mục (hoặc cả nguồn) sang Danh sách xuất**, hoặc bấm chuột phải vào nó → *Thêm cả thư mục này…* (nhấp đúp chỉ mở/đóng thư mục, không thêm bài). Toàn bộ bài bên trong (kể cả thư mục con) được thêm theo thứ tự tên tự nhiên (Bài 2 trước Bài 10). Bấm vào một thư mục để chỉ xem bài của thư mục đó.
4. **Sắp xếp thứ tự**: kéo thả trong danh sách, hoặc dùng các nút ⤒ ↑ ↓ ⤓ (chọn nhiều bài vẫn giữ thứ tự tương đối giữa chúng). ✕ chỉ xóa khỏi danh sách, **không xóa file nhạc**.
5. **Nghe thử**: nhấp đúp bài trong danh sách (phát tiếp bài sau), hoặc chọn bài ở thư viện rồi bấm *▶ Nghe thử*. Có tua, âm lượng, thời gian đã phát / còn lại.
6. **Xuất ra USB**: bấm *💾 Xuất ra USB…*, kiểm tra danh sách xem trước (đúng thứ tự thiết bị sẽ thấy), cảnh báo nếu có, rồi bấm *Xuất ra USB*.
   Sau khi xong, hãy "Safely Remove / Eject" USB rồi mới rút.
   Xuất xong, danh sách bên phải tự đồng bộ theo đúng các file đang có trong `PLAY`.

Danh sách xuất bên phải **chính là nội dung thư mục `PLAY` trên USB** và được tự động lưu (chỉ có một danh sách).
- **Chọn USB ngay phía trên danh sách** (ô thiết bị; bấm ⟳ để quét lại, USB mới cắm cũng tự hiện sau vài giây). Danh sách bên dưới là các bài đang có trong `PLAY` của USB đang chọn. Đổi sang USB khác thì danh sách đổi theo (nếu bạn đang soạn dở, phần mềm hỏi trước khi thay).
- Khi mở phần mềm từ USB mà danh sách đang trống, phần mềm tự nạp các bài đang có trong `PLAY`. Muốn nạp lại: bấm *⬇ Lấy từ USB*. Thư mục `PLAY` xuất bằng bản cũ cũng được nhận diện (theo dung lượng và tên bài) nếu nguồn nhạc có trong thư viện.
- **Đánh dấu từng bài so với `PLAY` của USB đang chọn** (chỉ đọc, không thay đổi gì trong `PLAY`): `✓` (xanh) đã có trong `PLAY`; `＋` (vàng) có trong danh sách nhưng chưa xuất; `✗` (đỏ, khung nhỏ bên dưới danh sách) có trong `PLAY` nhưng không nằm trong danh sách, kể cả file lạ không phải do phần mềm tạo. Dòng chú thích dưới danh sách cho biết số lượng từng loại. Bài `✗` sẽ bị bỏ khi cập nhật nhanh hoặc xuất lại toàn bộ (file lạ thì cập nhật nhanh không đụng tới).
- **Thêm/bớt bài mà không xuất lại toàn bộ:** thêm hoặc xóa bài trong danh sách rồi bấm *Xuất ra USB*. Nếu thư mục `PLAY` đã được xuất bằng phần mềm, hộp thoại cho chọn **⚡ Cập nhật nhanh** (chỉ chép bài mới, xóa bài đã bỏ, đánh số lại) hoặc **Xuất lại toàn bộ**.
  - Chỉ thêm bài vào cuối: thứ tự ghi trên USB vẫn đúng, hộp thoại báo ✔.
  - Có bỏ/chèn/đổi thứ tự: tên file vẫn đúng số, nhưng thứ tự ghi trên USB có thể không khớp. Loa phát theo thứ tự ghi (không theo tên) có thể phát lệch; khi đó chọn *Xuất lại toàn bộ*.
  - Cập nhật bị hủy hoặc lỗi giữa chừng thì các bài cũ trên USB vẫn nguyên. Nếu bị ngắt đúng lúc đổi số, lần sau phần mềm tự làm nốt.
  - Thư mục `PLAY` có thêm file ẩn `.usbmm_manifest.json` (danh mục các bài đã xuất); loa bỏ qua file này.

## 3. Xuất USB hoạt động thế nào (an toàn dữ liệu)

- Chỉ các bài trong danh sách được ghi vào thư mục `PLAY` (đổi tên được) trên USB. Nhạc gốc **không bao giờ bị sửa hay xóa**.
- Phần mềm ghi vào thư mục tạm `PLAY.__tmp`, kiểm tra kích thước từng file, **chỉ khi xong hết mới thay thế** `PLAY` cũ. Nếu hết dung lượng, rút USB, hoặc bấm Hủy giữa chừng thì `PLAY` cũ vẫn nguyên vẹn và phần dở dang bị dọn đi (nếu USB bị rút, phần dọn sẽ được làm ở lần xuất sau).
- File được ghi **tuần tự** vào thư mục mới trống, để cả thứ tự theo tên lẫn thứ tự ghi trong bảng thư mục USB đều trùng với thứ tự bạn đặt (nhiều loa phát theo thứ tự ghi chứ không theo tên).
- Với bài nằm trong file nén, phần mềm giải nén nhóm bài kế tiếp ở nền trong lúc đang ghi nhóm hiện tại, và ép dữ liệu xuống USB song song với việc ghi file kế tiếp, để xuất nhanh hơn. Tốc độ ghi của chính USB vẫn là giới hạn chính.
- Giữ nguyên định dạng và dữ liệu âm thanh (không chuyển đổi). Tag (tên bài, ca sĩ…) giữ như file gốc.
- Tên file: `{số} - {tên bài}{đuôi}`; ký tự không hợp lệ được làm sạch. Mặc định **bỏ dấu tiếng Việt** trong tên file cho loa/đầu máy cũ hiển thị tốt (tắt được).
- Trước khi xuất, phần mềm kiểm tra: ổ đích còn tồn tại, dung lượng trống, hệ thống file (FAT32 không ghi được file > 4 GB), nguồn còn hay đã bị di chuyển/xóa, đích có nằm trong nguồn nhạc hay không, định dạng có thể loa không hỗ trợ.
- Bài nào không xuất được (nguồn thiếu, file nén lỗi…) được **liệt kê kèm lý do** sau khi xuất; các bài còn lại được đánh số liên tục.

## 4. File nén

- Hỗ trợ ZIP, RAR, 7Z (kể cả file có mật khẩu và file nhiều phần: thêm **phần đầu**, ví dụ `.part1.rar`, `.7z.001`, `.zip` kèm `.z01`).
- Mật khẩu chỉ nhớ trong phiên làm việc, **không lưu xuống ổ đĩa**; lần mở sau sẽ hỏi lại khi cần quét lại hoặc xuất.
- Nguồn bị di chuyển: mở *🗂 Nguồn nhạc* → chọn nguồn → *Chỉ định lại đường dẫn…*. Các danh sách đã lưu vẫn giữ nguyên.
- *Gỡ khỏi thư viện* chỉ xóa mục trong phần mềm, không xóa file gốc.

## 5. Định dạng nhạc được nhận diện

MP3, AAC, M4A/M4B (kể cả ALAC), OGG/OGA, Opus, WMA, FLAC, ALAC, WAV, AIFF/AIF/AIFC, PCM,
DSD (DSF, DFF), AMR/AWB, MIDI (MID, MIDI, KAR), AC3/E-AC3, DTS/DTS-HD, và APE, WV, MP2, MKA, TTA, MPC, SPX, CAF, AU, WEBA, RA.

Thông tin bài hát (tên, ca sĩ, album, thời lượng) đọc được với phần lớn định dạng có tag chuẩn.
Với định dạng không có hoặc không đọc được tag (ví dụ MIDI, PCM thô, AMR), phần mềm dùng **tên file làm tên bài**.
Việc loa có phát được định dạng đó hay không do loa quyết định; phần mềm chỉ cảnh báo, không chuyển đổi.

## 6. Kiểm tra thứ tự trên loa của bạn

Mỗi loa/đầu máy có thể sắp xếp khác nhau. Nên thử một lần: xuất vài bài, cắm vào loa và nghe có đúng thứ tự không.
Phần mềm **không tuyên bố** loa nào chắc chắn đúng thứ tự khi chưa thử trên chính loa đó.

## 7. Sao lưu

Chép thư mục `Data` (hoặc cả thư mục `USBMusicManager`) là sao lưu toàn bộ thư viện và danh sách. Khôi phục bằng cách chép lại khi phần mềm đang đóng.

## 8. Giới hạn hiện tại

Xem `docs/BAO_CAO_KIEM_THU.md`.
