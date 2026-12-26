# 功能：识别 /msg 命令、解析目标昵称和内容、按昵称查目标连接、生成私聊显示格式。
# 靠什么实现：startswith()、split(" ", 2)、遍历 clients.items()。
# 谁调用：server.py → handle_client() 的 /msg 分支。

"""私聊模块：解析 /msg 命令、查找目标连接、生成私聊文本。"""


def is_private_command(message):
    """判断是否是 /msg 命令。"""
    return message == "/msg" or message.startswith("/msg ")


def parse_private_command(message):
    """
    解析 /msg 昵称 内容。
    返回 (目标昵称, 私聊内容)；格式不对返回 (None, None)。
    """
    parts = message.split(" ", 2)
    if len(parts) < 3:
        return None, None

    target_name = parts[1].strip()
    text = parts[2].strip()
    if not target_name or not text:
        return None, None

    return target_name, text


def find_target_conn(clients, target_name):
    """按昵称查找目标连接，找不到返回 None。"""
    for conn, name in clients.items():
        if name == target_name:
            return conn
    return None


def format_to_target(sender_name, text):
    """目标用户看到的私聊格式。"""
    return f"[私聊] [{sender_name}] {text}"


def format_to_sender(target_name, text):
    """发送者看到的私聊回显格式。"""
    return f"[私聊->{target_name}] {text}"