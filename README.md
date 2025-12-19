# 📁 Cấu trúc dự án Chatbot AI Desktop (Python + Ollama)

## 1. Tổng quan dự án

Dự án Chatbot AI Desktop là một ứng dụng chạy trên Windows, cho phép người dùng ra lệnh bằng ngôn ngữ tự nhiên để:

- Mở / đóng ứng dụng

- Tìm, mở, xóa file trên máy tính

- Tìm kiếm web / YouTube và tự động phát video

- Thực hiện các hành động an toàn trên Desktop

Dự án áp dụng mô hình Rule-first + LLM Tool Calling:

- Rule-first: xử lý nhanh các lệnh rõ ràng (mở file, tìm nhạc, xóa file…) mà không cần gọi LLM

- LLM Tool Calling (Ollama): xử lý các câu lệnh mơ hồ, phức tạp

## 2. Cấu trúc thư mục

```
llm_tool_calling/
│
├─ app/
│   ├─ main.py
│   ├─ router.py
│   ├─ executor.py
│   ├─ nlu_ollama.py
│   ├─ schema.py
│   └─ __init__.py
│
├─ .venv/
│   └─ ... (môi trường ảo Python)
│
├─ requirements.txt
└─ README.md

```

## 3. Mô tả chi tiết từng file

### 🔹 app/main.py – Vòng lặp chính của chatbot

Vai trò:

- Là entry point của ứng dụng

- Nhận input từ người dùng

- Điều phối luồng xử lý: Rule → Executor → (Fallback) LLM

Chức năng chính:

- Hiển thị giao diện dòng lệnh

- Gọi router.route() để quyết định hướng xử lý

- Gọi các hàm trong executor.py

Quản lý trạng thái người dùng:

- last_found: danh sách file đã tìm

- last_action: hành động đang chờ (open / delete)

- Yêu cầu xác nhận với các hành động nguy hiểm (delete_file, close_app)

- Fallback sang web_search khi LLM lỗi hoặc tool không xử lý được

### Luồng xử lý tổng quát:

```
User input
   ↓
router.route()
   ↓
Rule-based tool
   ↓
executor thực thi
   ↓
Kết quả trả về cho user

```

### 🔹 app/router.py – Bộ định tuyến thông minh (Rule-first)

Vai trò:
Quyết định nên xử lý lệnh bằng rule hay gọi LLM.

Các RouteType chính:

- YOUTUBE_SEARCH

- WEB_SEARCH

- FIND_FILE

- OPEN_FILE_PATH

- FALLBACK_TO_LLM

Chức năng chính:

Phân tích câu lệnh bằng heuristic (regex, keyword)

Nhận diện:

- Mở file theo tên

- Xóa file theo tên

- Tìm nhạc / video YouTube

- Tìm file trong máy

- Tránh để LLM bịa đường dẫn

- Tăng tốc độ & giảm chi phí gọi LLM

Ví dụ rule:

- "mở Token_user_OBD.txt" → FIND_FILE

- "xóa file OBD_AntiF.docx" → FIND_FILE

- "mở nhạc đường một chiều trên ytb" → YOUTUBE_SEARCH

### 🔹 app/executor.py – Thực thi hành động trên Windows

Vai trò:
Thực hiện hành động thật trên hệ điều hành.

🔐 Cơ chế an toàn

- Chỉ thao tác trong SAFE_DIRS

- Tự động phát hiện Desktop OneDrive

- Không cho phép truy cập thư mục hệ thống

Các nhóm chức năng:
📂 File operations

- find_file() – tìm file theo tên

- open_file() – mở file

- delete_file() – xóa file (đưa vào Recycle Bin)

- \_resolve_virtual_path() – map /Desktop/... → Desktop thật

🖥️ App operations

- open_app() – mở ứng dụng

- close_app() – đóng ứng dụng theo process name

🌐 Web & Media

- web_search() – tìm Google

- youtube_search() – mở trang tìm kiếm YouTube

- youtube_play_first() – tự chọn video đầu tiên và phát

### 🔹 app/schema.py – Schema Tool Calling

Vai trò:
Định nghĩa cấu trúc JSON mà LLM phải trả về.

Dùng Pydantic để đảm bảo:

- Đúng tool name

- Đúng kiểu dữ liệu

- Không bịa trường không tồn tại

Ví dụ schema:

```
{
  "tool": "find_file",
  "args": {"query": "Token_user_OBD.txt"},
  "confidence": 0.95
}
```

### 🔹 app/nlu_ollama.py – Kết nối Ollama (LLM Tool Calling)

Vai trò:

- Gửi yêu cầu đến Ollama (chạy local)

- Nhận structured JSON tool call

- Retry nếu LLM trả sai format

Đặc điểm:

- Không dùng API trả phí

- Chạy offline hoàn toàn

- Kiểm soát hành vi LLM bằng SYSTEM PROMPT

## 4. Triết lý thiết kế

✔ Rule-first

> Tránh phụ thuộc LLM

> Tăng tốc

> Giảm lỗi “bịa”

✔ Safety-first

> SAFE_DIRS

> Không thao tác ngoài vùng cho phép

✔ Extensible

> Dễ thêm tool mới (rename_file, copy_file, screenshot…)

> Dễ nâng cấp router bằng rule hoặc ML

## 5. Công nghệ sử dụng

```
Python 3.10+

Ollama (Local LLM)

Pydantic

pywin32

yt-dlp

send2trash
```
