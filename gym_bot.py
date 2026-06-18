import os
import datetime
import requests
from google import genai

# Cấu hình các key bảo mật
NOTION_TOKEN = os.environ.get('NOTION_TOKEN')
DATABASE_ID = os.environ.get('NOTION_DATABASE_ID')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28"
}

# Lịch tập tự động nhận biết ngày
LICH_TAP = {0: "Thân dưới", 1: "Nghỉ", 2: "Thân trên", 3: "Thân trên", 4: "Thân dưới", 5: "Cardio", 6: "Nghỉ"}

# Đặt chuẩn múi giờ Việt Nam (UTC + 7)
now = datetime.datetime.utcnow() + datetime.timedelta(hours=7)
ten_buoi = LICH_TAP.get(now.weekday())

if ten_buoi == "Nghỉ":
    print("Hôm nay nghỉ tập, hệ thống dừng.")
    exit()

# 1. Tìm Kiếm Log tuần trước dựa theo cột NAME có chứa tên buổi tập (VD: "Thân trên B")
query_url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
query_data = {
    "filter": {
        "property": "Name",
        "title": {
            "contains": ten_buoi
        }
    },
    "sorts": [{"property": "Date", "direction": "descending"}],
    "page_size": 1
}
res = requests.post(query_url, headers=HEADERS, json=query_data).json()

# Kiểm tra dữ liệu trả về xem có trang cũ không
if 'results' not in res or not res['results']:
    print(f"Không tìm thấy log nào có tên chứa '{ten_buoi}' trong cột Name để làm mẫu.")
    exit()

last_page = res['results'][0]

# 2. Bốc dữ liệu chữ từ duy nhất cột "TEXT" của tuần trước
text_property = last_page['properties'].get('TEXT', {}).get('rich_text', [])
content_str = "".join([t['plain_text'] for t in text_property])

if not content_str.strip():
    print("Nội dung ở cột TEXT của tuần trước đang để trống, không có dữ liệu để dọn.")
    exit()

# 3. Đưa cho Gemini xử lý tách tạ và rep cũ
client = genai.Client(api_key=GEMINI_API_KEY)
prompt = f"""
Đây là nội dung bài tập lấy từ cột TEXT của tuần trước:
{content_str}

Hãy tạo template cho ngày hôm nay bằng cách:
- Giữ nguyên tên các bài tập (VD: Lat Pulldowns, Incline Machine Press...).
- Xóa toàn bộ số tạ và số rep cũ đi, thay thế bằng định dạng trống: - kg x - rep.
- Chỉ trả về đoạn văn bản sạch sau khi dọn, tuyệt đối không giải thích hay thêm bớt từ ngữ nào khác ngoài danh sách bài tập.
"""

response = client.models.generate_content(
    model='gemini-1.5-flash',
    contents=prompt
)
clean_template = response.text.strip()

# 4. Tiến hành tạo trang mới điền thẳng dữ liệu vào đúng 3 cột: Name, Date, TEXT
create_url = "https://api.notion.com/v1/pages"
new_page_data = {
    "parent": {"database_id": DATABASE_ID},
    "properties": {
        "Name": {"title": [{"text": {"content": f"{ten_buoi} ({now.day}/{now.month})"}}]},
        "Date": {"date": {"start": now.strftime("%Y-%m-%d")}},
        "TEXT": {"rich_text": [{"text": {"content": clean_template}}]}
    }
}

create_res = requests.post(create_url, headers=HEADERS, json=new_page_data)

if create_res.status_code == 200:
    print("Đã tự động hóa thành công! Ô log trống đã được ghi thẳng vào cột TEXT trên Notion.")
else:
    print(f"Lỗi khi đẩy dữ liệu lên Notion: {create_res.text}")
