"""聊天记录保存模块：使用 pathlib 与 threading.Lock 持久化到文件。"""
from pathlib import Path
import threading
import time

# 项目根目录下的 chat_records.txt
RECORD_FILE = Path(__file__).resolve().parent.parent / "chat_records.txt"
_record_lock = threading.Lock()


def append_record(category, content):
    """追加一条聊天记录到文件，服务重启后仍保留。"""
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{now}] [{category}] {content}\n"
 

    with _record_lock:                                  
        RECORD_FILE.parent.mkdir(parents=True, exist_ok=True)
        with RECORD_FILE.open("a", encoding="utf-8") as f:
            f.write(line)


def read_all_records():
    """读取全部聊天记录，供后续查询或验证使用。"""
    if not RECORD_FILE.exists():
        return []

    with _record_lock:
        with RECORD_FILE.open("r", encoding="utf-8") as f:
            return [line.rstrip("\r\n") for line in f if line.strip()]