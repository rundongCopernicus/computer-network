# 功能：给普通聊天消息加当前时间。
# 靠什么实现：time.strftime("%H:%M:%S") 拼接消息。
# 谁调用：server.py → handle_client() 普通消息分支。

"""消息时间模块：给普通聊天消息加时间戳。"""
import time


def format_chat_message(username, message):
    """格式化为 [HH:MM:SS] [昵称] 消息。"""
    now = time.strftime("%H:%M:%S")
    return f"[{now}] [{username}] {message}"