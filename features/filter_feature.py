"""服务器事件日志模块：使用 logging 记录登录、退出和异常。"""
import logging
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent / "server_events.log"

_logger = logging.getLogger("chatroom_server")
_logger.setLevel(logging.INFO)

if not _logger.handlers:
    _handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    _handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    )
    _logger.addHandler(_handler)
    _logger.propagate = False


def log_event(category, content):
    """记录普通服务器事件，例如 JOIN、LEAVE、START、REJECT。"""
    _logger.info("[%s] %s", category, content)


def log_error(category, content):
    """记录错误或异常。"""
    _logger.error("[%s] %s", category, content)