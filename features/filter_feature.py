"""服务器聊天日志模块。"""
import threading
import time

LOG_FILE = "chat_history.log"
_log_lock = threading.Lock()


def log_event(category, content):
    """追加一条日志，格式：[时间] [类型] 内容。"""
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{now}] [{category}] {content}\n"

    with _log_lock:
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass
        