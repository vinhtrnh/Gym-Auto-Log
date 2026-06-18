import gkeepapi
from google import genai # Dùng thư viện mới theo yêu cầu của Google
import datetime
import os

# Tự động dọn sạch khoảng trắng và dấu xuống dòng thừa nếu lỡ copy sai vào Secret
GOOGLE_EMAIL = os.environ.get('GOOGLE_EMAIL', '').strip()
GOOGLE_APP_PASSWORD = os.environ.get('GOOGLE_APP_PASSWORD', '').replace(" ", "").strip()
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '').strip()

# Khởi tạo Gemini theo chuẩn SDK mới
client = genai.Client(api_key=GEMINI_API_KEY)

LICH_TAP = {
    0: "Thứ 2 - Thân Trên A", 1: "Thứ 3 - Thân Dưới", 2: "Thứ 4 - Nghỉ",
    3: "Thứ 5 - Thân trên B", 4: "Thứ 6 - Thân dưới", 5: "Thứ 7 - Tay Vai", 6: "Chủ nhật - Nghỉ"
}

now = datetime.datetime.now()
thu_may = now.weekday()
ten_buoi_tap = LICH_TAP.get(thu_may)

if "Nghỉ" in ten_buoi_tap:
    print("Hôm nay ngày nghỉ.")
    exit()

keep = gkeepapi.Keep()
try:
    # Sử dụng hàm authenticate thay thế cho login bị deprecated
    keep.authenticate(GOOGLE_EMAIL, GOOGLE_APP_PASSWORD)
except Exception as e:
    print(f"Lỗi đăng nhập: {e}")
    exit()

notes = list(keep.find(query=ten_buoi_tap))
if not notes:
    print(f"Không tìm thấy log tuần trước cho buổi: {ten_buoi_tap}")
    exit()

notes.sort(key=lambda x: x.timestamps.updated, reverse=True)
content_last_week = notes[0].text

prompt = f"""
Đây là log tập gym tuần trước của tôi:
---
{content_last_week}
---
Hãy dọn sạch nó để làm template cho ngày hôm nay theo nguyên tắc sau:
- Giữ nguyên tên bài tập (VD: Lat Pulldowns, Incline Machine Press...), thứ tự và định dạng.
- Xóa bỏ toàn bộ số rep, số tạ của tuần trước (VD: xóa 65kg, 37.5kg...), thay bằng khoảng trống hoặc dấu gạch ngang (VD: - kg x - rep).
- Chỉ trả về nội dung template sạch, không nói thêm lời nào.
"""

# Gọi API theo chuẩn mới
response = client.models.generate_content(
    model='gemini-1.5-flash',
    contents=prompt,
)
cleaned_template = response.text

title_today = f"{ten_buoi_tap} ({now.day}/{now.month})"
keep.createNote(title_today, cleaned_template)
keep.sync()
print("Đã tạo ghi chú mới thành công!")
