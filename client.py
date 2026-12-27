"""三人群聊客户端：模块化入口。"""
import socket
import threading

from protocol import DEFAULT_CLIENT_HOST, PORT, encode_line
from features.help_feature import get_help_text


def receive_messages(sock):
    # 接收线程逐行读取服务器消息并打印，让主线程可以继续等待键盘输入。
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
    # 命令行入口：输入地址和昵称 -> 连接 -> 启动接收线程 -> 主线程循环发送。
    host = input("服务器IP（本机测试直接回车）：").strip()
    if not host:
        host = DEFAULT_CLIENT_HOST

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
        # 连接后的第一行是昵称；encode_line 负责 UTF-8 编码并添加换行符。
        sock.sendall(encode_line(nickname))

        threading.Thread(
            target=receive_messages,
            args=(sock,),
            daemon=True,
        ).start()

        print("已连接。输入 /help 查看命令，输入 /quit 退出。")

        while True:
            try:
                message = input("> ")
            except (EOFError, KeyboardInterrupt):
                try:
                    sock.sendall(encode_line("/quit"))
                except OSError:
                    pass
                break

            if message == "/quit":
                try:
                    sock.sendall(encode_line("/quit"))
                except OSError:
                    pass
                break

            # 【功能03】本地显示 get_help_text()，随后跳过发送，不会把 /help 发到聊天室。
            if message.strip() == "/help":
                print(get_help_text())
                continue

            # 【功能02】发送前拦截空消息和纯空白消息，直接等待下一次输入。
            if not message.strip():
                continue

            try:
                # 正文及 /list、/whoami、/nick、/pm 等命令交给服务器对应分支处理。
                sock.sendall(encode_line(message))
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
    
