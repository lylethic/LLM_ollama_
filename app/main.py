from app.nlu_ollama import parse_toolcall
from app import executor
from app.router import route, RouteType

RISKY_TOOLS = {"close_app", "delete_file"}

def should_fallback_to_web(tool: str, out: str) -> bool:
    # Không redirect web cho các hành động nguy hiểm (tránh UX tệ)
    if tool in {"delete_file", "close_app"}:
        return False

    if tool.startswith("Tool chưa hỗ trợ"):
        return True

    o = (out or "").lower()
    signals = [
        "không tìm thấy",
        "không biết",
        "chưa hỗ trợ",
        "không nằm trong allowlist",
        "không cho phép",
        "file không tồn tại",
        "lỗi",
        "error",
    ]
    return any(s in o for s in signals)

def confirm(tool: str, args: dict) -> bool:
    ans = input(f"[XÁC NHẬN] Thực hiện {tool} với {args}? (y/n): ").strip().lower()
    return ans in {"y", "yes"}


def run():
    print("Chatbot AI Desktop (Ollama Tool Calling) — gõ 'q' để thoát")
    last_found = []
    last_action = "open"  # "open" | "delete"

    while True:
        user = input("Bạn: ").strip()
        if user.lower() in {"exit", "quit", "q"}:
            break

        if user.isdigit() and last_found:
            idx = int(user) - 1
            if 0 <= idx < len(last_found):
                chosen = last_found[idx]
                if last_action == "delete":
                    # xác nhận trước khi xóa
                    if not confirm("delete_file", {"path": chosen}):
                        print("Bot: Ok, mình không xóa.")
                        continue
                    out = executor.delete_file(path=chosen)
                else:
                    out = executor.open_file(chosen)

                print("Bot:", out)
                continue

        # RULE-FIRST ROUTER (không cần LLM)
        decision = route(user)

        if decision.type == RouteType.YOUTUBE_SEARCH:
            out = executor.youtube_play_first(**decision.args)
            print("Bot:", out)
            continue

        if decision.type == RouteType.WEB_SEARCH:
            out = executor.web_search(**decision.args)
            print("Bot:", out)
            continue

        if decision.type == RouteType.FIND_FILE:
            files = executor.find_file(**decision.args)
            if not files:
                print("Bot:", "Không tìm thấy file.")
                continue

            last_found = files

            if len(files) == 1:
                out = executor.open_file(files[0])
                print("Bot:", f"Mình tìm thấy 1 file, mở luôn nhé.\n{out}")
                continue

            lines = "\n".join([f"{i+1}) {p}" for i, p in enumerate(files)])
            print("Bot:", "Mình tìm thấy:\n" + lines + "\n\nGõ số (1,2,3...) để mở file tương ứng.")
            continue

        if decision.type == RouteType.OPEN_FILE_PATH:
            out = executor.open_file(**decision.args)
            print("Bot:", out)
            continue

        if decision.type == RouteType.DELETE_FILE_NAME:
            files = executor.find_file(**decision.args)
            if not files:
                print("Bot:", "Không tìm thấy file để xóa.")
                continue

            last_found = files
            last_action = "delete"

            if len(files) == 1:
                path = files[0]
                if not confirm("delete_file", {"path": path}):
                    print("Bot: Ok, mình không xóa.")
                    continue
                out = executor.delete_file(path=path)
                print("Bot:", out)
                continue

            lines = "\n".join([f"{i+1}) {p}" for i, p in enumerate(files)])
            print("Bot:", "Mình tìm thấy các file có thể xóa:\n" + lines)
            print("Bot:", "Gõ số (1,2,3...) để chọn file muốn xóa.")
            continue

        # FALLBACK TO LLM TOOL CALLING
        try:
            tc = parse_toolcall(user)
        except Exception:
            out = executor.web_search(query=user)
            print("Bot:", "(Không kết nối được Ollama. Mình mở tìm kiếm web giúp bạn.)")
            print("Bot:", out)
            continue

        tool, args = tc.tool, tc.args

        if tool == "ask_clarify":
            print("Bot:", tc.note or "Bạn nói rõ hơn giúp mình nhé.")
            continue

        if tool in RISKY_TOOLS and not confirm(tool, args):
            print("Bot: Ok, mình không thực hiện.")
            continue

        if tool == "open_app":
            out = executor.open_app(**args)
        elif tool == "close_app":
            out = executor.close_app(**args)
        elif tool == "find_file":
            files = executor.find_file(**args)
            last_found = files
            if not files:
                out = "Không tìm thấy file."
            elif len(files) == 1:
                out = executor.open_file(files[0])
            else:
                lines = "\n".join([f"{i+1}) {p}" for i, p in enumerate(files)])
                out = "Mình tìm thấy:\n" + lines + "\n\nGõ số (1,2,3...) để mở file tương ứng."
        elif tool == "open_file":
            out = executor.open_file(**args)
        elif tool == "web_search":
            out = executor.web_search(**args)
        elif tool == "delete_file":
            out = executor.delete_file(**args)
        else:
            out = f"Tool chưa hỗ trợ: {tool}"

        # redirect to web_search if fail
        if should_fallback_to_web(tool, out):
            web_out = executor.web_search(query=user)
            print("Bot:", out)
            print("Bot:", "(Mình chưa xử lý được lệnh này nên mình tìm trên Google giúp bạn.)")
            print("Bot:", web_out)
        else:
            print("Bot:", out)


if __name__ == "__main__":
    run()
