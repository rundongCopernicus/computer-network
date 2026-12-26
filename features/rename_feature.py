"""昵称修改模块：/rename 新昵称。"""


def rename_nickname(clients, clients_lock, conn, current_name, raw_new_name):
    """
    检查并修改昵称。
    返回 (是否成功, 错误提示, 新昵称或当前昵称)。
    """
    new_name = raw_new_name.strip()

    if not new_name:
        return False, "新昵称不能为空。", current_name

    if new_name == current_name:
        return False, "新昵称与当前昵称相同。", current_name

    with clients_lock:
        if new_name in clients.values():
            return False, "该昵称已被使用。", current_name
        if conn not in clients:
            return False, "当前连接不在在线表中。", current_name
        clients[conn] = new_name

    return True, "", new_name