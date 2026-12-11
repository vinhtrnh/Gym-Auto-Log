import os
import datetime
import time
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
    6: "Nghỉ" # Chủ Nhật nghỉ tập -> Dùng làm ngày tổng kết
}

now = datetime.datetime.utcnow() + datetime.timedelta(hours=7)
ten_buoi = LICH_TAP.get(now.weekday())

# Hàm hỗ trợ lấy tiêu đề an toàn, tránh lỗi trang trống (Untitled)
def get_page_title_safe(page) -> str:
    title_list = page['properties'].get('Name', {}).get('title', [])
    if not title_list:
        return ""
    return title_list[0].get('plain_text', '')

# Hàm đọc nội dung của một Page
def get_page_content(page_id: str, page_meta) -> str:
    try:
        url = f"https://api.notion.com/v1/blocks/{page_id}/children?page_size=100"
        r = requests.get(url, headers=HEADERS)
        r.raise_for_status()
        blocks = r.json().get('results', [])
        lines = []
        for b in blocks:
            btype = b['type']
            rich = b.get(btype, {}).get('rich_text', [])
            text = "".join(t['plain_text'] for t in rich)
            if text.strip(): lines.append(text)
        content = "\n".join(lines)
        
        if not content.strip():
            text_prop = page_meta['properties'].get('Text', {}).get('rich_text', [])
            content = "".join([t['plain_text'] for t in text_prop])
        return content
    except:
        return ""

# Hàm chuyển chữ thành Paragraph Blocks
def text_to_blocks(text: str) -> list:
    blocks = []
    for line in text.split('\n'):
        blocks.append({
            "object": "block",
            "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": line}}]}
        })
    return blocks

# 🛠️ HÀM BỌC THÉP VƯỢT RÀO 100 BLOCKS CỦA NOTION 🛠️
def create_notion_page_safe(database_id, title_str, date_str, text_content):
    blocks = text_to_blocks(text_content)
    
    # 1. Tạo trang với tối đa 100 blocks đầu tiên
    create_url = "https://api.notion.com/v1/pages"
    new_page_data = {
        "parent": {"database_id": database_id},
        "properties": {
            "Name": {"title": [{"text": {"content": title_str}}]},
            "Date": {"date": {"start": date_str}}
        },
        "children": blocks[:100] # Giới hạn đúng 100 để không bị văng lỗi
    }
    
    res = requests.post(create_url, headers=HEADERS, json=new_page_data)
    if res.status_code != 200:
        print(f"❌ Lỗi tạo page: {res.text}")
        raise SystemExit(1)
        
    page_data = res.json()
    page_id = page_data['id']
    page_url = page_data.get('url')
    
    # 2. Thuật toán Cắt lát: Đẩy tiếp phần còn thừa (nếu báo cáo dài hơn 100 dòng)
    remaining_blocks = blocks[100:]
    while remaining_blocks:
        chunk = remaining_blocks[:100] # Lấy tiếp từng cục 100 dòng
        remaining_blocks = remaining_blocks[100:]
        append_url = f"https://api.notion.com/v1/blocks/{page_id}/children"
        append_res = requests.patch(append_url, headers=HEADERS, json={"children": chunk})
        if append_res.status_code != 200:
            print(f"⚠️ Bị kẹt lúc nhồi thêm text phụ: {append_res.text}")
            raise SystemExit(1)
            
    print(f"✅ Đã tạo/nhồi text thành công! Mở Notion xem đi fen: {page_url}")

# Chống tạo trùng: hôm nay có trang rồi thì dừng
keyword = "BÁO CÁO" if now.weekday() == 6 else ten_buoi
check = requests.post(
    f"https://api.notion.com/v1/databases/{DATABASE_ID}/query",
    headers=HEADERS, timeout=30,
    json={"filter": {"and": [
        {"property": "Date", "date": {"equals": now.strftime("%Y-%m-%d")}},
        {"property": "Name", "title": {"contains": keyword}},
    ]}},
)
check.raise_for_status()
if check.json()["results"]:
    print("Hôm nay có trang rồi, bỏ qua.")
    exit()

# ═════════════════════════════════════════════════════════════════════════════
# TRƯỜNG HỢP 1: CHỦ NHẬT - CHẠY BÁO CÁO TỔNG KẾT TUẦN
# ═════════════════════════════════════════════════════════════════════════════
if now.weekday() == 6:
    print("📊 Hôm nay Chủ Nhật — Bắt đầu quét dữ liệu để lập báo cáo chiến thuật...")
    
    query_url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
    query_data = {"sorts": [{"property": "Date", "direction": "descending"}], "page_size": 25}
    res = requests.post(query_url, headers=HEADERS, json=query_data).json()
    
    pages = res.get('results', [])
    gym_pages = [p for p in pages if get_page_title_safe(p) and "Tổng kết" not in get_page_title_safe(p)]

    grouped_workouts = {}
    for p in gym_pages:
        p_name = get_page_title_safe(p)
        buoi_loai = None
        for b_id, b_name in LICH_TAP.items():
            if b_name != "Nghỉ" and b_name in p_name:
                buoi_loai = b_name
                break
        
        if buoi_loai:
            if buoi_loai not in grouped_workouts:
                grouped_workouts[buoi_loai] = []
            grouped_workouts[buoi_loai].append(p)

    comparison_data = ""
    for buoi_name, buoi_pages in grouped_workouts.items():
        if len(buoi_pages) >= 1:
            buoi_pages.reverse() 
            
            this_week_page = buoi_pages[-1]
            this_week_date = this_week_page['properties'].get('Date', {}).get('date', {}).get('start', 'N/A')
            this_week_text = get_page_content(this_week_page['id'], this_week_page)
            
            last_week_text = ""
            last_week_date = "Không có dữ liệu"
            if len(buoi_pages) >= 2:
                last_week_page = buoi_pages[-2]
                last_week_date = last_week_page['properties'].get('Date', {}).get('date', {}).get('start', 'N/A')
                last_week_text = get_page_content(last_week_page['id'], last_week_page)

            comparison_data += f"\n=== BUỔI TẬP: {buoi_name} ===\n"
            comparison_data += f"[Tuần Trước - Ngày {last_week_date}]:\n{last_week_text}\n"
            comparison_data += f"[Tuần Này - Ngày {this_week_date}]:\n{this_week_text}\n"
            comparison_data += "---------------------------------------\n"

    if not comparison_data.strip():
        print("❌ Không đủ dữ liệu tuần này và tuần trước để tiến hành phân tích.")
        raise SystemExit(1)

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""Bạn là một chuyên gia huấn luyện thể hình (PT AI) chuyên sâu về Progressive Overload. 
Hãy đọc dữ liệu đối chiếu giữa tuần này và tuần trước của tôi dưới đây:

{comparison_data}

Nhiệm vụ của bạn: Hãy viết một bản báo cáo tổng kết ngắn gọn, súc tích và có tính định hướng thực chiến cao theo cấu trúc:
1. Đánh giá nhanh từng buổi tập: Chỉ rõ bài nào đã tăng được tạ hoặc rep so với tuần trước. Bài nào bị chững.
2. Đưa ra chỉ thị cụ thể cho tuần sau: Ví dụ bài nào cần tăng tạ, bài nào cần giữ tạ thêm rep.
3. Viết theo văn phong mạnh mẽ, thúc đẩy động lực, ngắn gọn bằng gạch đầu dòng."""

    max_retries = 3
    report_text = ""
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
            report_text = response.text.strip()
            print("✅ Gemini đã phân tích xong báo cáo tuần!")
            break
        except Exception as e:
            print(f"⚠️ Google báo lỗi lần {attempt + 1}: {e}")
            if attempt < max_retries - 1:
                print("⏳ Máy chủ kẹt mạng, kiên nhẫn chờ 30 giây rồi chọc lại...")
                time.sleep(30)
            else:
                print("❌ Đầu hàng! Google sập quá 3 lần.")
                raise SystemExit(1)

    # Tạo trang báo cáo bất chấp độ dài
    title = f"🏆 [BÁO CÁO] Tổng kết & Chiến thuật tuần này ({now.day}/{now.month})"
    create_notion_page_safe(DATABASE_ID, title, now.strftime("%Y-%m-%d"), report_text)
    exit()

# ═════════════════════════════════════════════════════════════════════════════
# TRƯỜNG HỢP 2: CÁC NGÀY TRONG TUẦN - CHẠY TẠO TEMPLATE HÀNG NGÀY
# ═════════════════════════════════════════════════════════════════════════════
if ten_buoi == "Nghỉ":
    print("Hôm nay ngày nghỉ giữa tuần, không có lịch tập.")
    exit()

print(f"📅 {now.strftime('%d/%m/%Y')} — Buổi hôm nay: {ten_buoi}")

query_url = f"https://api.notion.com/v1/databases/{DATABASE_ID}/query"
query_data = {
    "filter": {"property": "Name", "title": {"contains": ten_buoi}},
    "sorts": [{"property": "Date", "direction": "descending"}],
    "page_size": 5
}
res = requests.post(query_url, headers=HEADERS, json=query_data).json()

if not res.get('results'):
    print(f"❌ Không tìm thấy mẫu cho {ten_buoi}.")
    raise SystemExit(1)

last_page = None
today_str = now.strftime("%Y-%m-%d")
for page in res['results']:
    page_date = page['properties'].get('Date', {}).get('date', {})
    if page_date and page_date.get('start', '') != today_str:
        last_page = page
        break

if not last_page: last_page = res['results'][0]

content_str = get_page_content(last_page['id'], last_page)

if not content_str.strip():
    print("❌ Không có nội dung để dọn dẹp template.")
    raise SystemExit(1)

client = genai.Client(api_key=GEMINI_API_KEY)
prompt = f"""Đây là log tập gym tuần trước:\n{content_str}\n
Nhiệm vụ: Tạo template cho buổi tập hôm nay bằng cách:
- Giữ nguyên tên bài tập, nhóm cơ, số set, lưu ý kỹ thuật.
- Giữ nguyên số kg (đừng thay đổi).
- Xóa số reps cũ, thay bằng: reps.
- Format mỗi set: Set X: YYkg x reps.
- Chỉ trả về nội dung sạch, không giải thích thêm."""

max_retries = 3
clean_template = ""
for attempt in range(max_retries):
    try:
        response = client.models.generate_content(model='gemini-3.5-flash-lite', contents=prompt)
        clean_template = response.text.strip()
        print("✅ Gemini đã tạo template xong!")
        break
    except Exception as e:
        print(f"⚠️ Google báo lỗi lần {attempt + 1}: {e}")
        if attempt < max_retries - 1:
            print("⏳ Máy chủ kẹt mạng, kiên nhẫn chờ 30 giây rồi chọc lại...")
            time.sleep(30)
        else:
            print("❌ Đầu hàng! Google sập quá 3 lần.")
            raise SystemExit(1)

# Tạo trang template tập hàng ngày bất chấp độ dài
title = f"{ten_buoi} ({now.day}/{now.month})"
create_notion_page_safe(DATABASE_ID, title, now.strftime("%Y-%m-%d"), clean_template)
