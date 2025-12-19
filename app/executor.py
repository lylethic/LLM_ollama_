from __future__ import annotations

import os
import subprocess
from pathlib import Path, PurePosixPath
from typing import List, Optional
from send2trash import send2trash

import win32com.client


# =========================
# Config / Safety
# =========================

ALLOWED_APPS = {
    "chrome": {"path": r"C:\Program Files\Google\Chrome\Application\chrome.exe"},
    "notepad": {"path": r"C:\Windows\System32\notepad.exe"},
    "calculator": {"path": r"C:\Windows\System32\calc.exe"},
    "vscode": {"path": None},
    "zalo": {"path": None},
    "word": {"path": None},
    "visual_studio": {"path": None},  # Visual Studio tím (C#)
}

PROCESS_NAME = {
    "chrome": "chrome.exe",
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "vscode": "Code.exe",
    "visual_studio": "devenv.exe",
    "zalo": "Zalo.exe",
    "word": "WINWORD.EXE",
}

START_MENU_DIRS = [
    Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
    Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
]

APP_ALIASES = {
    "vs code": "vscode",
    "visual studio code": "vscode",
    "vscode": "vscode",
    "code": "vscode",
    "microsoft word": "word",
    "ms word": "word",
    "winword": "word",
    "visual studio": "visual_studio",
    "visualstudio": "visual_studio",
    "microsoft visual studio": "visual_studio",
}


# =========================
# Helpers
# =========================

from pathlib import Path
import os

def _known_folder_fallback(name: str) -> str:
    # OneDrive có thể dùng Desktop/Documents/Downloads nằm trong OneDrive
    user = Path(os.environ.get("USERPROFILE", str(Path.home())))
    one = os.environ.get("OneDrive")
    candidates = []

    # Desktop OneDrive
    if one:
        candidates += [
            str(Path(one) / "Desktop"),
            str(Path(one) / "Máy tính"),
            str(Path(one) / "Documents"),
            str(Path(one) / "Downloads"),
        ]

    # Desktop local
    candidates += [
        str(user / "Desktop"),
        str(user / "Documents"),
        str(user / "Downloads"),
    ]

    # trả candidate đầu tiên tồn tại cho đúng folder
    for c in candidates:
        if Path(c).exists():
            if name.lower() in Path(c).name.lower() or name in c:
                return c

    # nếu không match theo name thì trả user folder
    return str(user / name)

SAFE_DIRS = []

# ưu tiên OneDrive nếu có
one = os.environ.get("OneDrive")
user = Path(os.environ.get("USERPROFILE", str(Path.home())))

for p in [
    (Path(one) / "Desktop") if one else None,
    (Path(one) / "Máy tính") if one else None,
    (Path(one) / "Documents") if one else None,
    (Path(one) / "Downloads") if one else None,
    user / "Desktop",
    user / "Documents",
    user / "Downloads",
]:
    if p and p.exists():
        SAFE_DIRS.append(str(p))

def _norm_app_key(app_name: str) -> str:
    t = (app_name or "").strip().lower()
    # VS Code
    if "visual studio" in t and "code" in t:
        return "vscode"
    if t in {"vs code", "vscode", "visual studio code"}:
        return "vscode"
    # Visual Studio tím
    if "visual studio" in t and "code" not in t:
        return "visual_studio"
    return APP_ALIASES.get(t, t)


def _extract_exe(record) -> Optional[str]:
    if isinstance(record, dict):
        p = record.get("path")
        return p if isinstance(p, str) and p.strip() else None
    if isinstance(record, str):
        return record
    return None


def _is_safe_path(path: Path) -> bool:
    sp = str(path.resolve())
    return any(sp.startswith(str(Path(d).resolve())) for d in SAFE_DIRS)

def _resolve_virtual_path(raw_path: str) -> Path:
    r"""
    Map các path ảo kiểu LLM hay bịa:
      /Desktop/abc.txt  -> <Desktop thật>\abc.txt
      /Documents/x.docx -> <Documents thật>\x.docx
      /Downloads/a.zip  -> <Downloads thật>\a.zip
    Nếu không map được thì trả về Path(raw_path) như cũ.
    """
    s = (raw_path or "").strip().replace("\\", "/")
    if not s:
        return Path(raw_path)

    # Chỉ xử lý dạng "/Desktop/xxx" hoặc "Desktop/xxx"
    if s.startswith("/"):
        s2 = s[1:]
    else:
        s2 = s

    parts = PurePosixPath(s2).parts
    if not parts:
        return Path(raw_path)

    top = parts[0].lower()
    rest = parts[1:]  # phần sau Desktop/...

    # Chọn folder thật trong SAFE_DIRS
    def pick_safe_folder(kind: str) -> Optional[Path]:
        kind = kind.lower()
        for d in SAFE_DIRS:
            p = Path(d)
            name = p.name.lower()
            # Desktop có thể là "Desktop" hoặc "Máy tính" (OneDrive)
            if kind == "desktop":
                if name in {"desktop", "máy tính"}:
                    return p
            elif kind == "documents":
                if name == "documents":
                    return p
            elif kind == "downloads":
                if name == "downloads":
                    return p
        return None

    if top in {"desktop", "documents", "downloads"}:
        base = pick_safe_folder(top)
        if base and rest:
            return (base / Path(*rest)).resolve()
        if base and not rest:
            return base.resolve()

    return Path(raw_path).resolve()

def resolve_app_path(app_query: str) -> str | None:
    shell = win32com.client.Dispatch("WScript.Shell")
    q = (app_query or "").strip().lower()
    if not q:
        return None

    for base in START_MENU_DIRS:
        if not base.exists():
            continue
        for lnk in base.rglob("*.lnk"):
            name = lnk.stem.lower()

            if q == "visual_studio":
                # bỏ qua VS Code
                if "visual studio" in name and "code" in name:
                    continue
                if "visual studio" not in name:
                    continue

            elif q == "vscode":
                # bắt buộc có "code"
                if "visual studio" not in name or "code" not in name:
                    continue

            else:
                if q not in name:
                    continue

            try:
                sc = shell.CreateShortcut(str(lnk))
                target = sc.TargetPath
                if target and target.lower().endswith(".exe"):
                    return target
            except Exception:
                pass
    return None


# =========================
# Public actions (tools)
# =========================

def open_app(app_name: str) -> str:
    key = _norm_app_key(app_name)
    if not key:
        return "Không có tên ứng dụng."

    record = ALLOWED_APPS.get(key)
    if record is None:
        record = {"path": None}
        ALLOWED_APPS[key] = record

    exe = _extract_exe(record)

    if not exe:
        exe = resolve_app_path(key) or resolve_app_path(app_name)

        if not exe and key == "word":
            exe = resolve_app_path("word") or resolve_app_path("microsoft word") or resolve_app_path("winword")

        if not exe:
            return f"Không tìm thấy ứng dụng '{app_name}'. (Không resolve được đường dẫn .exe)"

        record["path"] = exe

    try:
        if not Path(exe).exists():
            return f"Đường dẫn không tồn tại: {exe}"
    except Exception:
        return "Đường dẫn .exe không hợp lệ."

    try:
        subprocess.Popen([exe])
        return f"Đã mở {app_name}"
    except Exception as e:
        return f"Lỗi khi mở '{app_name}': {e}"


def close_app(app_name: str) -> str:
    key = _norm_app_key(app_name)
    proc = PROCESS_NAME.get(key)
    if not proc:
        return f"Không biết process của '{app_name}'."

    try:
        r = subprocess.run(["taskkill", "/IM", proc, "/F"], capture_output=True, text=True)
        if r.returncode != 0:
            return f"Không đóng được '{app_name}'. Có thể app không chạy."
        return f"Đã đóng {app_name}"
    except Exception as e:
        return f"Lỗi khi đóng '{app_name}': {e}"


def find_file(query: str, extensions: Optional[List[str]] = None) -> List[str]:
    q = (query or "").strip().lower()
    if not q:
        return []

    exts = [e.lower().lstrip(".") for e in (extensions or [])]
    results: List[str] = []

    for d in SAFE_DIRS:
        base = Path(d)
        if not base.exists():
            continue
        try:
            for p in base.rglob("*"):
                if not p.is_file():
                    continue
                if q in p.name.lower():
                    if exts and p.suffix.lower().lstrip(".") not in exts:
                        continue
                    results.append(str(p))
                    if len(results) >= 10:
                        return results
        except Exception:
            continue

    return results


def open_file(path: str) -> str:
    try:
        p = Path(path).resolve()
    except Exception:
        return "Đường dẫn file không hợp lệ."

    if not _is_safe_path(p):
        return "Không cho phép mở file ngoài thư mục an toàn (Desktop/Documents/Downloads + SAFE_DIRS)."

    if not p.exists():
        return "File không tồn tại."

    try:
        os.startfile(str(p))
        return f"Đã mở file: {p.name}"
    except Exception as e:
        return f"Lỗi khi mở file: {e}"


def open_url(url: str, browser: str = "default") -> str:
    url = (url or "").strip()
    if not url:
        return "URL rỗng."

    if browser == "default":
        os.startfile(url)
        return f"Đã mở: {url}"

    BROWSER_PATHS = {
        "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        "edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    }
    exe = BROWSER_PATHS.get(browser.lower())
    if not exe or not Path(exe).exists():
        os.startfile(url)
        return f"Đã mở bằng trình duyệt mặc định (không tìm thấy {browser})."

    subprocess.Popen([exe, url])
    return f"Đã mở bằng {browser}: {url}"


def youtube_search(query: str, browser: str = "default") -> str:
    import urllib.parse
    q = (query or "").strip()
    if not q:
        return "Không có nội dung để tìm trên YouTube."
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)
    return open_url(url, browser=browser)


def youtube_play_first(query: str, browser: str = "default") -> str:
    q = (query or "").strip()
    if not q:
        return "Không có nội dung để tìm trên YouTube."

    try:
        from yt_dlp import YoutubeDL

        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "noplaylist": True,
            "extract_flat": True,
        }

        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{q}", download=False)
            entries = info.get("entries") or []
            if not entries:
                return f"Không tìm thấy video phù hợp cho: {q}"

            v = entries[0]
            video_id = v.get("id")
            title = v.get("title") or "Video"
            if not video_id:
                return f"Không lấy được video_id cho: {q}"

            url = f"https://www.youtube.com/watch?v={video_id}"
            msg = open_url(url, browser=browser)
            return f"{msg}\n(Tự chọn: {title})"

    except Exception as e:
        return f"Lỗi khi tự chọn video YouTube: {e}"


def web_search(query: str) -> str:
    q = (query or "").strip()
    if not q:
        return "Không có nội dung để tìm."

    try:
        import urllib.parse
        url = "https://www.google.com/search?q=" + urllib.parse.quote(q)
        os.startfile(url)
        return f"Đã mở trình duyệt tìm: {q}"
    except Exception as e:
        return f"Lỗi khi mở trình duyệt: {e}"
    
def delete_file(path: str) -> str:
    """
    Xóa file theo path nhưng chỉ cho phép trong SAFE_DIRS.
    Xóa vào Recycle Bin (an toàn).
    """
    try:
       p = _resolve_virtual_path(path)
    except Exception:
        return "Đường dẫn file không hợp lệ."

    if not _is_safe_path(p):
        return "Không cho phép xóa file ngoài thư mục an toàn (SAFE_DIRS)."

    if not p.exists():
        return "File không tồn tại."

    if p.is_dir():
        return "Hiện chỉ hỗ trợ xóa FILE, chưa hỗ trợ xóa thư mục."

    try:
        send2trash(str(p))
        return f"Đã đưa vào Thùng rác: {p.name}"
    except Exception as e:
        return f"Lỗi khi xóa file: {e}"

