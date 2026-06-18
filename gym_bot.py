import os
import datetime
import requests
from google import genai

# Cấu hình
NOTION_TOKEN = os.environ.get('NOTION_TOKEN')
DATABASE_ID = os.environ.get('NOTION_DATABASE_ID')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28"
}

# Lịch tập
LICH_TAP = {0: "Thân dưới", 1: "Nghỉ", 2: "Thân trên", 3: "Thân trên", 4: "Thân dưới", 5: "Cardio", 6: "Nghỉ"}
now = datetime.datetime.now()
ten_buoi = LICH_TAP.get(now.weekday())

if ten_buoi == "Nghỉ":
    print("Hôm nay nghỉ tập.")
    exit()

# 1. Tìm Log tuần trước trên Notion
query_url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
query_data = {
    "filter": {"property": "Type", "select": {"equals": ten_buoi}},
    "sorts": [{"property": "Date", "direction": "descending"}],
    "page_size": 1
}
res = requests.post(query_url, headers=HEADERS, json=query_data).json()

if not res['results']:
    print(f"Không tìm thấy mẫu cho {ten_buoi}. Hãy tạo tay 1 bài trên Notion trước.")
    exit()

last_page_id = res['results'][0]['id']

# 2. Lấy nội dung (blocks) của bài tuần trước
blocks_url = f"https://api.notion.com/v1/blocks/{last_page_id}/children"
blocks = requests.get(blocks_url, headers=HEADERS).json().get('results', [])

# Gom nội dung text lại để gửi Gemini
content_str = ""
for b in blocks:
    if b['type'] == 'paragraph' and b['paragraph']['rich_text']:
        content_str += b['paragraph']['rich_text'][0]['plain_text'] + "\n"

# 3. Dùng Gemini dọn sạch số liệu
client = genai.Client(api_key=GEMINI_API_KEY)
prompt = f"Đây là log tập gym:\n{content_str}\n\nHãy giữ nguyên tên bài tập, xóa hết số tạ và số rep, thay bằng '- kg x - rep'. Trả về danh sách bài tập sạch, không giải thích."
response = client.models.generate_content(model='gemini-1.5-flash', contents=prompt)
clean_template = response.text.strip().split('\n')

# 4. Tạo trang mới trên Notion cho hôm nay
create_url = "https://api.notion.com/v1/pages"
new_page_data = {
    "parent": {"database_id": DATABASE_ID},
    "properties": {
        "Name": {"title": [{"text": {"content": f"{ten_buoi} ({now.day}/{now.month})"}}]},
        "Date": {"date": {"start": now.strftime("%Y-%m-%d")}},
        "Type": {"select": {"name": ten_buoi}}
    },
    "children": [{"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"text": {"content": line}}]}} for line in clean_template if line]
}

requests.post(create_url, headers=HEADERS, json=new_page_data)
print("Đã tạo Log gym mới trên Notion!")
