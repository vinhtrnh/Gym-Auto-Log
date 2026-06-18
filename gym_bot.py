import os
import datetime
import requests
from google import genai

NOTION_TOKEN   = os.environ.get('NOTION_TOKEN')
DATABASE_ID    = os.environ.get('NOTION_DATABASE_ID')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Content-Type": "application/json",
    "Notion-Version": "2022-06-28"
}

LICH_TAP = {
    0: "Thân trên A",
    1: "Thân dưới",
    2: "Nghỉ",
    3: "Thân trên B",
    4: "Thân dưới",
    5: "Tay Vai",
    6: "Nghỉ"
}

now = datetime.datetime.utcnow() + datetime.timedelta(hours=7)
ten_buoi = LICH_TAP.get(now.weekday())

if ten_buoi == "Nghỉ":
    print("Hôm nay nghỉ tập.")
    exit()

print(f"📅 {now.strftime('%d/%m/%Y')} — Buổi hôm nay: {ten_buoi}")

# ── 1. Tìm page tuần trước theo Name ────────────────────────────────────────
query_url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
query_data = {
    "filter": {
        "property": "Name",
        "title": {"contains": ten_buoi}
    },
    "sorts": [{"property": "Date", "direction": "descending"}],
    "page_size": 5
}

print(f"Đang tìm log có chứa '{ten_buoi}'...")
res = requests.post(query_url, headers=HEADERS, json=query_data).json()

if res.get('object') == 'error':
    print(f"❌ Lỗi Notion: {res.get('message')}")
    exit()

if not res.get('results'):
    print(f"❌ Không tìm thấy log nào có tên '{ten_buoi}'.")
    exit()

# Lấy page cũ nhất không phải hôm nay
last_page = None
today_str = now.strftime("%Y-%m-%d")
for page in res['results']:
    page_date = page['properties'].get('Date', {}).get('date', {})
    if page_date and page_date.get('start', '') != today_str:
        last_page = page
        break

if not last_page:
    last_page = res['results'][0]

page_id = last_page['id']
page_date = last_page['properties'].get('Date', {}).get('date', {}).get('start', 'N/A')
print(f"✅ Tìm thấy log ngày {page_date} — đang đọc nội dung...")

# ── 2. Fetch body của page (blocks) ─────────────────────────────────────────
def get_page_blocks(page_id: str) -> str:
    url = f"https://api.notion.com/v1/blocks/{page_id}/children?page_size=100"
    r = requests.get(url, headers=HEADERS)
    r.raise_for_status()
    blocks = r.json().get('results', [])

    lines = []
    for b in blocks:
        btype = b['type']
        rich = b.get(btype, {}).get('rich_text', [])
        text = "".join(t['plain_text'] for t in rich)
        if text.strip():
            lines.append(text)
    return "\n".join(lines)

content_str = get_page_blocks(page_id)

if not content_str.strip():
    print("⚠️ Body page trống — thử đọc cột Text property...")
    text_prop = last_page['properties'].get('Text', {}).get('rich_text', [])
    content_str = "".join([t['plain_text'] for t in text_prop])

if not content_str.strip():
    print("❌ Không có nội dung để dọn. Hãy điền log vào body page (không phải cột Text).")
    exit()

print(f"✅ Đọc được {len(content_str)} ký tự — đang nhờ Gemini tạo template...")

# ── 3. Gemini tạo template trống ─────────────────────────────────────────────
client = genai.Client(api_key=GEMINI_API_KEY)

prompt = f"""Đây là log tập gym tuần trước:

{content_str}

Nhiệm vụ: Tạo template cho buổi tập hôm nay bằng cách:
- Giữ nguyên tên bài tập, nhóm cơ, số set, lưu ý kỹ thuật
- Giữ nguyên số kg (đừng thay đổi)
- Xóa số reps cũ, thay bằng: ___ reps
- Format mỗi set: Set X: YYkg x ___ reps
- Chỉ trả về nội dung sạch, không giải thích thêm"""

response = client.models.generate_content(
    model='gemini-1.5-flash',
    contents=prompt
)
clean_template = response.text.strip()
print("✅ Gemini đã tạo template xong")

# ── 4. Tạo page mới trên Notion (dùng body, không dùng cột Text) ─────────────
print("Đang tạo log mới trên Notion...")

def text_to_blocks(text: str) -> list:
    """Chuyển plain text thành Notion paragraph blocks."""
    blocks = []
    for line in text.split('\n'):
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": [{"type": "text", "text": {"content": line}}]
            }
        })
    return blocks

create_url = "https://api.notion.com/v1/pages"
new_page_data = {
    "parent": {"database_id": DATABASE_ID},
    "properties": {
        "Name": {"title": [{"text": {"content": f"{ten_buoi} ({now.day}/{now.month})"}}]},
        "Date": {"date": {"start": now.strftime("%Y-%m-%d")}}
    },
    "children": text_to_blocks(clean_template)
}

create_res = requests.post(create_url, headers=HEADERS, json=new_page_data)
if create_res.status_code == 200:
    page_url = create_res.json().get('url', '')
    print(f"✅ Tạo thành công! Mở Notion để điền rep.")
    print(f"🔗 {page_url}")
else:
    print(f"❌ Lỗi tạo page: {create_res.text}")
