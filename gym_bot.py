import os
import datetime
import requests
from google import genai

NOTION_TOKEN = os.environ.get('NOTION_TOKEN')
DATABASE_ID = os.environ.get('NOTION_DATABASE_ID')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28"
}

LICH_TAP = {0: "Thân dưới", 1: "Nghỉ", 2: "Thân trên", 3: "Thân trên", 4: "Thân dưới", 5: "Cardio", 6: "Nghỉ"}
now = datetime.datetime.utcnow() + datetime.timedelta(hours=7)
ten_buoi = LICH_TAP.get(now.weekday())

if ten_buoi == "Nghỉ":
    print("Hôm nay nghỉ tập.")
    exit()

# 1. Tìm Kiếm Log tuần trước (Lọc cột Name)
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

print(f"Đang tìm log có chứa chữ '{ten_buoi}'...")
res = requests.post(query_url, headers=HEADERS, json=query_data).json()

# BẮT BỆNH LỖI TỪ NOTION API
if res.get('object') == 'error':
    print(f"❌ Lỗi từ Notion: {res.get('message')}")
    print("-> Nguyên nhân: Sai Database ID HOẶC chưa Connect con GymBot vào Database này.")
    exit()

if 'results' not in res or not res['results']:
    print(f"❌ Kết nối Notion ok, nhưng không tìm thấy log nào có tên '{ten_buoi}'.")
    exit()

last_page = res['results'][0]

# 2. Bốc dữ liệu chữ từ cột "Text" (Chữ T viết hoa y như ảnh)
text_property = last_page['properties'].get('Text', {}).get('rich_text', [])
content_str = "".join([t['plain_text'] for t in text_property])

if not content_str.strip():
    print("Nội dung ở cột Text của tuần trước đang để trống.")
    exit()

# 3. Dùng Gemini dọn sạch
print("Đang nhờ Gemini dọn số rep/tạ...")
client = genai.Client(api_key=GEMINI_API_KEY)
prompt = f"""
Đây là nội dung bài tập lấy từ cột Text của tuần trước:
{content_str}

Hãy tạo template cho ngày hôm nay bằng cách:
- Giữ nguyên tên các bài tập (VD: Incline Machine Press...).
- Xóa toàn bộ số tạ và số rep cũ đi, thay thế bằng định dạng trống: - kg x - rep.
- Chỉ trả về đoạn văn bản sạch, tuyệt đối không giải thích.
"""

response = client.models.generate_content(
    model='gemini-1.5-flash',
    contents=prompt
)
clean_template = response.text.strip()

# 4. Ghi ngược lại lên Notion
print("Đang tạo log mới trên Notion...")
create_url = "https://api.notion.com/v1/pages"
new_page_data = {
    "parent": {"database_id": DATABASE_ID},
    "properties": {
        "Name": {"title": [{"text": {"content": f"{ten_buoi} ({now.day}/{now.month})"}}]},
        "Date": {"date": {"start": now.strftime("%Y-%m-%d")}},
        "Text": {"rich_text": [{"text": {"content": clean_template}}]}
    }
}

create_res = requests.post(create_url, headers=HEADERS, json=new_page_data)

if create_res.status_code == 200:
    print("✅ Đã tự động hóa thành công! Hãy check bảng Notion.")
else:
    print(f"❌ Lỗi khi ghi bài mới lên Notion: {create_res.text}")
