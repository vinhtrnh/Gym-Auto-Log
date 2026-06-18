import gkeepapi
import google.generativeai as genai
import datetime
import os

# Lấy thông tin từ két sắt của GitHub
GOOGLE_EMAIL = os.environ['GOOGLE_EMAIL']
GOOGLE_APP_PASSWORD = os.environ['GOOGLE_APP_PASSWORD']
GEMINI_API_KEY = os.environ['GEMINI_API_KEY']

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-1.5-flash')

LICH_TAP = {
    0: "Thứ 2 - Thân Trên A", 1: "Thứ 3 - Thân Dưới", 2: "Thứ 4 - Nghỉ",
    3: "Thứ 5 - Thân trên B", 4: "Thứ 6 - Thân dưới", 5: "Thứ 7 - Tay&Vai", 6: "Chủ nhật - Nghỉ"
}

now = datetime.datetime.now()
thu_may = now.weekday()
ten_buoi_tap = LICH_TAP.get(thu_may)

if "Nghỉ" in ten_buoi_tap:
    print("Hôm nay ngày nghỉ.")
    exit()

keep = gkeepapi.Keep()
try:
    keep.login(GOOGLE_EMAIL, GOOGLE_APP_PASSWORD)
except Exception as e:
    print(f"Lỗi đăng nhập: {e}")
    exit()

notes = list(keep.find(query=ten_buoi_tap))
if not notes:
    print("Không tìm thấy log tuần trước.")
    exit()

notes.sort(key=lambda x: x.timestamps.updated, reverse=True)
content_last_week = notes[0].text

# Đã dặn AI giữ nguyên các bài như Incline Machine Press hay Lat Pulldowns, chỉ xóa số tạ/rep
prompt = f"""
Đây là log tập gym tuần trước:
---
{content_last_week}
---
Hãy dọn sạch nó để làm template cho ngày hôm nay:
- Giữ nguyên tên bài tập, thứ tự.
- Xóa bỏ toàn bộ số rep,  thay bằng khoảng trống hoặc dấu gạch ngang (VD: Lat Pulldowns: - kg x - rep).
- Chỉ trả về nội dung template sạch.
- Format clean và xuống dòng sau mỗi set
"""

cleaned_template = model.generate_content(prompt).text
title_today = f"{ten_buoi_tap} ({now.day}/{now.month})"
keep.createNote(title_today, cleaned_template)
keep.sync()
print("Đã tạo ghi chú mới!")
