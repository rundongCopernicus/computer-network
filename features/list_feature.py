# 功能：把在线昵称列表拼成可读的一行。
# 靠什么实现：", ".join(names)。
# 谁调用：server.py → handle_client() 的 /list 分支。

"""在线名单模块：格式化在线昵称列表。"""


def format_online_list(names):
    """把昵称列表格式化为 [在线用户] A01, B01, C01。"""
    return "[在线用户] " + ", ".join(names)