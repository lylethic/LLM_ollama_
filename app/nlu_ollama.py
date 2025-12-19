import ollama
from pydantic import ValidationError
from app.schema import ToolCall

SYSTEM = """Bạn là trợ lý điều khiển Windows. Nhiệm vụ: chuyển yêu cầu người dùng thành 1 JSON tool call.

Chỉ được chọn 1 tool trong:
- open_app(app_name)
- close_app(app_name)
- find_file(query, extensions?)
- open_file(path)
- delete_file(path)
- web_search(query)
- ask_clarify (khi thiếu thông tin / mơ hồ)

Quy tắc:
- Không bịa đường dẫn. open_file chỉ dùng khi user đưa path rõ ràng.
- Nếu người dùng nói mở file theo tên nhưng không có path -> dùng find_file.
- Nếu mơ hồ: dùng ask_clarify và note viết câu hỏi cần hỏi.
- close_app là rủi ro: nếu user nói không rõ app nào -> ask_clarify.
- Không bịa đường dẫn. delete_file chỉ dùng khi user đưa path rõ ràng, hoặc sau khi find_file ra đúng 1 file và user xác nhận.
- Nếu user chỉ nói "xóa <tên file>" mà không có path -> dùng find_file.
- Nếu user yêu cầu xóa file nhưng chỉ đưa tên file (không có đường dẫn) -> dùng find_file, KHÔNG được bịa path.

Trả về đúng JSON theo schema. Không thêm chữ ngoài JSON.
"""

def parse_toolcall(user_text: str, model: str = "llama3.1:8b") -> ToolCall:
    schema = ToolCall.model_json_schema()

    resp = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_text},
        ],
        format=schema,
        options={"temperature": 0},
    )

    raw = resp["message"]["content"]
    try:
        return ToolCall.model_validate_json(raw)
    except ValidationError:
        resp2 = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM + "\nBạn vừa trả sai. Hãy trả đúng JSON theo schema, không thêm chữ."},
                {"role": "user", "content": user_text},
            ],
            format=schema,
            options={"temperature": 0},
        )
        return ToolCall.model_validate_json(resp2["message"]["content"])
