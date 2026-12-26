"""私聊模块：解析 /pm（兼容 /msg）命令、查找目标连接、生成私聊文本。"""


def is_private_command(message):
    """判断是否是 /pm 或 /msg 命令。"""
    return (
        message == "/pm"
        or message.startswith("/pm ")
        or message == "/msg"
        or message.startswith("/msg ")
    )


def parse_private_command(message):                              
    """解析 /pm 昵称 内容（兼容 /msg 昵称 内容）。"""
    parts = message.split(" ", 2)
    if len(parts) < 3:
        return None, None

    cmd = parts[0]
    if cmd not in ("/pm", "/msg"):
        return None, None

    target_name = parts[1].strip()
    text = parts[2].strip()
    if not target_name or not text:
        return None, None

    return target_name, text


def find_target_conn(clients, target_name):
    for conn, name in clients.items():
        if name == target_name:
            return conn
    return None


def format_to_target(sender_name, text):
    return f"[私聊] [{sender_name}] {text}"


def format_to_sender(target_name, text):
    return f"[私聊->{target_name}] {text}"
