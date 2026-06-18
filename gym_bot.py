"""
Gym Log Bot - Tự động tạo template tập gym lên Notion
Dùng Gemini để parse log tuần trước và tạo template trống
"""

import os
import json
import re
from datetime import datetime, timedelta
import requests

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
NOTION_TOKEN   = os.environ["NOTION_TOKEN"]
NOTION_DB_ID   = os.environ["NOTION_DB_ID"]

# Lịch tập theo weekday (0=Thứ 2, 6=Chủ Nhật)
SCHEDULE = {
    0: "Thứ 2 - Thân trên A",
    1: "Thứ 3 - Thân dưới",
    3: "Thứ 5 - Thân trên B",
    4: "Thứ 6 - Thân dưới",
    5: "Thứ 7 - Tay & Vai",
}

HEADERS = {
    "Authorization": f"Bearer {NOTION_TOKEN}",
    "Notion-Version": "2022-06-28",
    "Content-Type": "application/json",
}

# ─── Gemini helper ──────────────────────────────────────────────────────────

def call_gemini(prompt: str) -> str:
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
    )
    body = {"contents": [{"parts": [{"text": prompt}]}]}
    r = requests.post(url, json=body, timeout=60)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]

# ─── Notion helpers ──────────────────────────────────────────────────────────

def get_last_week_log(session_name: str) -> str | None:
    """Tìm log của buổi cùng tên ở tuần trước."""
    # Notion date filter cần format YYYY-MM-DD
    nine_days_ago = (datetime.now() - timedelta(days=9)).strftime("%Y-%m-%d")
    url = f"https://api.notion.com/v1/databases/{NOTION_DB_ID}/query"

    # Query theo date range, sau đó filter tên thủ công (tránh Notion title filter quirks)
    body = {
        "filter": {
            "property": "Ngày",
            "date": {"after": nine_days_ago},
        },
        "sorts": [{"property": "Ngày", "direction": "descending"}],
        "page_size": 20,
    }
    r = requests.post(url, headers=HEADERS, json=body)
    r.raise_for_status()
    results = r.json().get("results", [])

    # Tìm page có tên chứa tên buổi tập (filter thủ công)
    keyword = session_name.split(" - ")[1].lower()  # vd: "thân trên b"
    for page in results:
        title_list = page["properties"].get("Name", {}).get("title", [])
        title = title_list[0]["plain_text"].lower() if title_list else ""
        if keyword in title:
            return get_page_content(page["id"])

    return None


def get_page_content(page_id: str) -> str:
    """Lấy toàn bộ text content của 1 Notion page."""
    url = f"https://api.notion.com/v1/blocks/{page_id}/children?page_size=100"
    r = requests.get(url, headers=HEADERS)
    r.raise_for_status()
    blocks = r.json().get("results", [])
    lines = []
    for b in blocks:
        btype = b["type"]
        rich = b.get(btype, {}).get("rich_text", [])
        text = "".join(t["plain_text"] for t in rich)
        if text:
            lines.append(text)
    return "\n".join(lines)


def create_notion_page(title: str, content_blocks: list) -> str:
    """Tạo page mới trong database."""
    url = "https://api.notion.com/v1/pages"
    today = datetime.now().strftime("%Y-%m-%d")
    body = {
        "parent": {"database_id": NOTION_DB_ID},
        "properties": {
            "Name": {"title": [{"text": {"content": title}}]},
            "Ngày": {"date": {"start": today}},
        },
        "children": content_blocks,
    }
    r = requests.post(url, headers=HEADERS, json=body)
    r.raise_for_status()
    return r.json()["url"]


# ─── Block builders ──────────────────────────────────────────────────────────

def heading2(text: str) -> dict:
    return {"object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": text}}]}}

def heading3(text: str) -> dict:
    return {"object": "block", "type": "heading_3",
            "heading_3": {"rich_text": [{"type": "text", "text": {"content": text}}]}}

def paragraph(text: str, bold: bool = False) -> dict:
    annotations = {"bold": bold}
    return {
        "object": "block", "type": "paragraph",
        "paragraph": {"rich_text": [{"type": "text", "text": {"content": text},
                                      "annotations": annotations}]},
    }

def callout(text: str, emoji: str = "💡") -> dict:
    return {
        "object": "block", "type": "callout",
        "callout": {
            "icon": {"type": "emoji", "emoji": emoji},
            "rich_text": [{"type": "text", "text": {"content": text}}],
        },
    }

def divider() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}


# ─── Core logic ──────────────────────────────────────────────────────────────

def parse_log_to_template(session_name: str, last_week_log: str | None) -> list:
    """
    Dùng Gemini để:
    1. Nếu có log tuần trước → tạo template trống (xoá số rep) + gợi ý tạ
    2. Nếu không có → tạo template buổi tập mới
    """
    today_str = datetime.now().strftime("%d/%m/%Y")

    if last_week_log:
        prompt = f"""Bạn là trợ lý phân tích gym log. Nhiệm vụ:

LOG TUẦN TRƯỚC của buổi "{session_name}":
{last_week_log}

Hãy tạo ra 2 phần, trả về JSON với format sau:
{{
  "suggestion": "Nhận xét ngắn 1-2 câu về hiệu suất tuần trước và gợi ý tạ/chiến thuật cho hôm nay",
  "exercises": [
    {{
      "group": "I. NGỰC (Chest)",
      "items": [
        {{
          "name": "1. Incline Machine Press",
          "weight": "37.5 kg",
          "note": "Kiểm soát pha âm, không để tạ chạm khung.",
          "sets": [
            {{"label": "Set 1", "placeholder": "__ kg x __reps"}},
            {{"label": "Set 2", "placeholder": "__ kg x __reps"}}
          ]
        }}
      ]
    }}
  ]
}}

Quy tắc:
- Giữ nguyên tên bài, nhóm cơ, số set, kg tạ đề xuất (có thể tăng nhẹ nếu tuần trước làm tốt)
- "placeholder" luôn là "__ kg x __reps" (trống để điền)
- "weight" là kg gợi ý (giữ hoặc tăng nhẹ)
- "note" giữ nguyên từ log cũ nếu có, nếu không để ""
- Trả về JSON thuần túy, không markdown, không giải thích thêm"""
    else:
        prompt = f"""Tạo template gym log cho buổi "{session_name}" hôm nay ({today_str}).
Trả về JSON:
{{
  "suggestion": "Buổi tập mới! Hãy bắt đầu với tạ nhẹ để warm-up.",
  "exercises": []
}}
Trả về JSON thuần túy."""

    raw = call_gemini(prompt)
    # Strip markdown code fences nếu có
    raw = re.sub(r"```(?:json)?|```", "", raw).strip()
    data = json.loads(raw)
    return data


def build_blocks_from_parsed(session_name: str, parsed: dict) -> list:
    """Chuyển parsed JSON → Notion blocks."""
    today_str = datetime.now().strftime("%d/%m/%Y")
    blocks = []

    # Header
    blocks.append(callout(f"📅 {today_str}  |  {session_name}", "🏋️"))

    # Suggestion từ Gemini
    if parsed.get("suggestion"):
        blocks.append(callout(parsed["suggestion"], "🤖"))

    blocks.append(divider())

    exercises = parsed.get("exercises", [])
    if not exercises:
        blocks.append(paragraph("Chưa có dữ liệu tuần trước. Hãy điền thủ công buổi đầu!"))
        return blocks

    for group in exercises:
        blocks.append(heading2(group["group"]))
        for item in group["items"]:
            blocks.append(heading3(item["name"]))
            if item.get("weight"):
                blocks.append(paragraph(f"💪 Tạ gợi ý: {item['weight']}", bold=True))
            for s in item["sets"]:
                blocks.append(paragraph(f"  {s['label']}: {s['placeholder']}"))
            if item.get("note"):
                blocks.append(callout(item["note"], "📝"))
        blocks.append(divider())

    return blocks


def build_weekly_report(logs: dict) -> list:
    """Dùng Gemini tổng hợp toàn tuần, trả về blocks."""
    if not logs:
        return [paragraph("Không tìm thấy log tuần này.")]

    log_text = "\n\n---\n\n".join(
        f"[{name}]\n{content}" for name, content in logs.items()
    )

    prompt = f"""Bạn là HLV gym phân tích log tập luyện. Đây là log của cả tuần:

{log_text}

Hãy viết BÁO CÁO TUẦN theo format (văn bản thuần, không markdown):

📊 TỔNG KẾT TUẦN
- Số buổi tập: X
- Nhóm cơ đã tập: ...

💪 ĐIỂM MẠNH
- [liệt kê 2-3 điểm tốt nhất, ví dụ bài nào tăng rep/tạ]

⚠️ CẦN CẢI THIỆN  
- [liệt kê 1-2 điểm]

🎯 CHIẾN THUẬT TUẦN SAU
- [gợi ý cụ thể: bài nào tăng tạ, bài nào giữ nguyên, bài nào cần kỹ thuật]

Ngắn gọn, súc tích, thực chiến."""

    report_text = call_gemini(prompt)
    blocks = [callout("📊 BÁO CÁO TUẦN", "📊")]
    for line in report_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("📊") or line.startswith("💪") or line.startswith("⚠️") or line.startswith("🎯"):
            blocks.append(heading2(line))
        else:
            blocks.append(paragraph(line))
    return blocks


def get_this_week_logs() -> dict:
    """Lấy tất cả log từ đầu tuần đến hôm nay."""
    monday = datetime.now() - timedelta(days=datetime.now().weekday())
    monday_str = monday.strftime("%Y-%m-%d")    url = f"https://api.notion.com/v1/databases/{NOTION_DB_ID}/query"
    body = {
        "filter": {"property": "Ngày", "date": {"after": monday_str}},
        "sorts": [{"property": "Ngày", "direction": "ascending"}],
    }
    r = requests.post(url, headers=HEADERS, json=body)
    r.raise_for_status()
    results = r.json().get("results", [])
    logs = {}
    for page in results:
        name_list = page["properties"].get("Name", {}).get("title", [])
        name = name_list[0]["plain_text"] if name_list else "Không tên"
        logs[name] = get_page_content(page["id"])
    return logs


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    today = datetime.now()
    weekday = today.weekday()
    today_str = today.strftime("%d/%m/%Y")

    print(f"[Bot] {today_str} - Weekday: {weekday}")

    # Thứ 7 (weekday=5): tạo weekly report
    if weekday == 5:
        print("[Bot] Thứ 7 → Tạo Weekly Report...")
        logs = get_this_week_logs()
        report_blocks = build_weekly_report(logs)
        title = f"📊 Weekly Report - Tuần {today.isocalendar()[1]}/{today.year}"
        url = create_notion_page(title, report_blocks)
        print(f"[Bot] ✅ Đã tạo Weekly Report: {url}")
        return

    # Ngày nghỉ
    if weekday not in SCHEDULE:
        print(f"[Bot] Weekday {weekday} không có trong lịch → nghỉ.")
        return

    session_name = SCHEDULE[weekday]
    print(f"[Bot] Buổi hôm nay: {session_name}")

    # Lấy log tuần trước
    last_week = get_last_week_log(session_name)
    if last_week:
        print(f"[Bot] ✅ Tìm thấy log tuần trước ({len(last_week)} ký tự)")
    else:
        print("[Bot] ⚠️ Không tìm thấy log tuần trước → tạo template mới")

    # Gemini parse + tạo template
    parsed = parse_log_to_template(session_name, last_week)
    blocks = build_blocks_from_parsed(session_name, parsed)

    # Push lên Notion
    title = f"{session_name} - {today_str}"
    url = create_notion_page(title, blocks)
    print(f"[Bot] ✅ Đã tạo Notion page: {url}")


if __name__ == "__main__":
    main()
