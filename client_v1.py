"""基础三人群聊客户端 V1。"""
import socket
import threading

PORT = 5000


def receive_messages(sock):
    reader = None
    try:
        reader = sock.makefile("r", encoding="utf-8", newline="\n")
        for line in reader:
            print(line.rstrip("\r\n"))
    except (OSError, UnicodeDecodeError):
        pass
    finally:
        if reader is not None:
            try:
                reader.close()
            except OSError:
                pass


def main():
    host = input("服务器IP（本机测试直接回车）：").strip()
    if not host:
        host = "127.0.0.1"

    nickname = input("请输入昵称：").strip()
    if not nickname:
        print("昵称不能为空。")
        return

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, PORT))
    except OSError as e:
        print(f"连接失败：{e}")
        return

    try:
        sock.sendall((nickname + "\n").encode("utf-8"))

        t = threading.Thread(
            target=receive_messages,
            args=(sock,),
            daemon=True,
        )
        t.start()

        print("已连接。输入消息发送，输入 /quit 退出。")

        while True:
            try:
                message = input("> ")
            except (EOFError, KeyboardInterrupt):
                try:
                    sock.sendall(b"/quit\n")
                except OSError:
                    pass
                break

            if message == "/quit":
                try:
                    sock.sendall(b"/quit\n")
                except OSError:
                    pass
                break

            if not message.strip():
                continue

            try:
                sock.sendall((message + "\n").encode("utf-8"))
            except OSError as e:
                print(f"发送失败：{e}")
                break
    finally:
        try:
            sock.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()