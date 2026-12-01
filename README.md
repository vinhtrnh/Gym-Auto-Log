 # 🏋️ Gym Log Bot — Hướng dẫn setup
 
Bot tự động tạo template tập gym lên Notion mỗi sáng, dùng Gemini AI để phân tích log tuần trước.

---

## Bước 1 — Tạo Notion Database

1. Mở [notion.so](https://notion.so) → New page → chọn **Table** (Database)
2. Đặt tên: `Gym Log`
3. Thêm 2 property:
   - `Name` (Title) — đã có sẵn
   - `Ngày` → type **Date**
4. Xong, **copy URL** của database — phần ID là chuỗi 32 ký tự sau tên và trước `?v=`:
   ```
   https://notion.so/yourname/xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx?v=...
                              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
                              Đây là NOTION_DB_ID
   ```

---

## Bước 2 — Lấy Notion Integration Token

1. Vào [notion.so/my-integrations](https://www.notion.so/my-integrations)
2. Click **+ New integration** → đặt tên `Gym Bot`
3. Copy **Internal Integration Token** (bắt đầu bằng `ntn_...`)
4. Quay lại database → click **...** (góc trên phải) → **Connections** → Add `Gym Bot`

---

## Bước 3 — Tạo GitHub Repo

1. Tạo repo mới (public hoặc private đều được)
2. Upload 2 file:
   ```
   gym_bot.py
   .github/workflows/gym_bot.yml
   ```

---

## Bước 4 — Thêm Secrets vào GitHub

Vào repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**

Thêm 3 secrets:

| Secret name     | Giá trị                            |
|-----------------|-------------------------------------|
| `GEMINI_API_KEY`| Key Gemini của mày                 |
| `NOTION_TOKEN`  | Token từ bước 2 (`ntn_...`)        |
| `NOTION_DB_ID`  | ID database từ bước 1              |

---

## Bước 5 — Test chạy thử

1. Vào tab **Actions** trên GitHub repo
2. Chọn workflow **Gym Log Bot**
3. Click **Run workflow** → **Run workflow**
4. Xem logs — nếu thấy `✅ Đã tạo Notion page:` là thành công

---

## Lịch chạy tự động

| Ngày       | Buổi tập         | Giờ chạy  |
|------------|------------------|-----------|
| Thứ 2      | Thân trên A      | 5:30 AM   |
| Thứ 3      | Thân dưới        | 5:30 AM   |
| Thứ 4      | Nghỉ             | —         |
| Thứ 5      | Thân trên B      | 5:30 AM   |
| Thứ 6      | Thân dưới        | 5:30 AM   |
| Thứ 7      | Tay & Vai + Báo cáo tuần | 5:30 AM |
| Chủ nhật   | Nghỉ             | —         |

---

## Workflow hoạt động như thế nào?

```
Mỗi sáng 5:30 AM
       ↓
GitHub Actions khởi động
       ↓
Script kiểm tra hôm nay là thứ mấy
       ↓
Tìm log tuần trước cùng buổi trong Notion
       ↓
Gửi cho Gemini phân tích
       ↓
Gemini tạo template trống (giữ tạ, xoá rep)
       ↓
Tạo page mới trên Notion — mày chỉ cần điền rep
       ↓
Thứ 7: tạo thêm Weekly Report so sánh cả tuần
```

---

## Lỗi thường gặp

**`404 Not Found` từ Notion**
→ Chưa connect Integration vào database (xem bước 2)

**`Invalid API key` từ Gemini**  
→ Kiểm tra lại `GEMINI_API_KEY` trong Secrets

**Workflow không tự chạy**  
→ GitHub Actions cron có thể delay 15-30 phút, bình thường
→ Repo phải có ít nhất 1 commit gần đây (GitHub tắt cron sau 60 ngày inactive)

---

## Tuỳ chỉnh lịch tập

Sửa dict `SCHEDULE` trong `gym_bot.py`:
```python
SCHEDULE = {
    0: "Thứ 2 - Thân trên A",   # Monday
    1: "Thứ 3 - Thân dưới",     # Tuesday
    3: "Thứ 5 - Thân trên B",   # Thursday
    4: "Thứ 6 - Thân dưới",     # Friday
    5: "Thứ 7 - Tay & Vai",     # Saturday
}
```
