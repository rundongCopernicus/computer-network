# 功能：昵称去空格、判空、重复昵称检测、原子注册到在线表。
# 靠什么实现：strip() + clients_lock 内检查 clients.values() 再写入 clients[conn]。
# 谁调用：server.py → handle_client()。

"""昵称处理模块：规范化、长度与重复检测、注册。"""

MAX_NICKNAME_LENGTH = 20


def normalize_nickname(raw):
    """去掉昵称前后空白。"""
    return raw.strip()


def register_nickname(clients, clients_lock, conn, nickname):
    """
    原子检查并注册昵称。
    检查顺序：空昵称 -> 长度 -> 重复昵称。
    返回 (是否成功, 错误提示)。
    """
    if not nickname:
        return False, "昵称不能为空，连接关闭。"

    if len(nickname) > MAX_NICKNAME_LENGTH:
        return False, f"昵称过长，最多 {MAX_NICKNAME_LENGTH} 个字符，连接关闭。"

    with clients_lock:
        if nickname in clients.values():
            return False, "该昵称已被使用，请换一个昵称。"
        clients[conn] = nickname

    return True, ""