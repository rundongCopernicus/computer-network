"""基础三人群聊服务端 V1。"""
import socket
import threading

HOST = "0.0.0.0"
PORT = 5000

# {socket 连接: 昵称}
clients = {}
clients_lock = threading.Lock()
broadcast_lock = threading.Lock()


def broadcast(text):
    data = (text + "\n").encode("utf-8")
    with broadcast_lock:
        with clients_lock:
            receivers = list(clients.keys())
        for receiver in receivers:
            try:
                receiver.sendall(data)
            except OSError:
                pass


def handle_client(conn, address):
    username = None
    reader = None

    try:
        reader = conn.makefile("r", encoding="utf-8", newline="\n")

        # 第一行读取昵称
        line = reader.readline()
        if not line:
            return
        username = line.rstrip("\r\n").strip()

        if not username:
            conn.sendall("昵称不能为空，连接关闭。\n".encode("utf-8"))
            return

        with clients_lock:
            if username in clients.values():
                conn.sendall("该昵称已被使用，请换一个昵称。\n".encode("utf-8"))
                return
            clients[conn] = username

        print(f"{username} 已连接：{address}")
        broadcast(f"[系统] {username} 加入了聊天室")

        # 之后一行是一条消息
        for line in reader:
            message = line.rstrip("\r\n")
            if message == "/quit":
                break
            if message.strip():
                broadcast(f"[{username}] {message}")

    except (OSError, UnicodeDecodeError):
        pass
    finally:
        if reader is not None:
            try:
                reader.close()
            except OSError:
                pass

        removed = False
        if username is not None:
            with clients_lock:
                if clients.get(conn) == username:
                    del clients[conn]
                    removed = True

        try:
            conn.close()
        except OSError:
            pass

        if removed:
            print(f"{username} 已离开")
            broadcast(f"[系统] {username} 离开了聊天室")


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen()
        print(f"聊天室服务端启动：监听 {HOST}:{PORT}")

        while True:
            conn, address = server.accept()
            threading.Thread(
                target=handle_client,
                args=(conn, address),
                daemon=True,
            ).start()


if __name__ == "__main__":
    main()