# 功能：保存在线连接表，提供单发和广播，并用锁保护多线程访问。
# 靠什么实现：clients 字典 + threading.Lock() + sendall()。
# 谁调用：server.py、features/nickname.py（通过参数传入）。

"""服务端共享状态模块：在线用户表、锁、单发和广播。"""
import threading

from protocol import encode_line

# {socket 连接: 昵称}
clients = {}
clients_lock = threading.Lock()
send_lock = threading.Lock()


def send_line(conn, text):
    """向单个客户端发送一行文本。"""
    data = encode_line(text)
    with send_lock:
        try:
            conn.sendall(data)
        except OSError:
            pass


def broadcast(text, exclude_conn=None):
    """
    向当前所有在线客户端广播一行文本。
    exclude_conn 不为 None 时，跳过该连接（用于群聊不回显发送者本人）。
    """
    data = encode_line(text)

    with send_lock:
        with clients_lock:
            receivers = [
                conn for conn in clients.keys() if conn is not exclude_conn
            ]

        for receiver in receivers:
            try:
                receiver.sendall(data)
            except OSError:
                pass