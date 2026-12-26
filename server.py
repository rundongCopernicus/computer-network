"""三人群聊服务端：模块化入口。"""
import socket
import threading

from protocol import HOST, PORT, strip_line
from server_state import clients, clients_lock, send_line, broadcast
from features import (
    nickname,
    time_feature,
    list_feature,
    private_feature,
    length_feature,
    whoami_feature,
    record_feature,
    filter_feature,
    logger_feature,
)


def handle_client(conn, address):
    username = None
    registered = False
    reader = None

    try:
        reader = conn.makefile("r", encoding="utf-8", newline="\n")

        # 第一行：昵称
        line = reader.readline()
        if not line:
            return

        username = nickname.normalize_nickname(strip_line(line))

        ok, error_msg = nickname.register_nickname(
            clients, clients_lock, conn, username
        )
        if not ok:
            logger_feature.log_event(
                "JOIN_REJECTED",
                f"{username!r} from {address}: {error_msg}",
            )
            send_line(conn, error_msg)
            return

        registered = True
        print(f"{username} 已连接：{address}")
        broadcast(f"[系统] {username} 加入了聊天室")
        logger_feature.log_event("JOIN", f"{username} from {address}")

        # 之后一行一条消息
        for line in reader:
            message = strip_line(line)

            if message == "/quit":
                break

            if not message.strip():
                continue

            # /list：只回复请求者
            if message == "/list":
                with clients_lock:
                    names = list(clients.values())
                send_line(conn, list_feature.format_online_list(names))
                continue

            # /whoami：只回复请求者当前昵称
            if message == "/whoami":
                send_line(conn, whoami_feature.format_whoami(username))
                continue

            # /pm（兼容 /msg）：私聊
            if private_feature.is_private_command(message):
                target_name, private_text = private_feature.parse_private_command(message)
                if target_name is None:
                    send_line(conn, "格式：/pm 昵称 内容")
                    continue

                ok, error_msg = length_feature.check_private_length(private_text)
                if not ok:
                    send_line(conn, error_msg)
                    continue

                with clients_lock:
                    target_conn = private_feature.find_target_conn(clients, target_name)

                if target_conn is None:
                    send_line(conn, f"用户 {target_name} 不在线。")
                elif target_conn is conn:
                    send_line(conn, "不能给自己发私聊。")
                else:
                    filtered_private = filter_feature.filter_text(private_text)
                    send_line(
                        target_conn,
                        private_feature.format_to_target(username, filtered_private),
                    )
                    send_line(
                        conn,
                        private_feature.format_to_sender(target_name, filtered_private),
                    )
                    record_feature.append_record(
                        "PRIVATE",
                        f"[{username} -> {target_name}] {filtered_private}",
                    )
                continue

            # 普通消息长度检查
            ok, error_msg = length_feature.check_message_length(message)
            if not ok:
                send_line(conn, error_msg)
                continue

            # 普通消息：敏感词过滤 -> 加时间 -> 广播（不回显本人）-> 记录
            filtered = filter_feature.filter_text(message)
            formatted = time_feature.format_chat_message(username, filtered)
            broadcast(formatted, exclude_conn=conn)
            record_feature.append_record("CHAT", formatted)

    except (OSError, UnicodeDecodeError) as e:
        logger_feature.log_error(
            "CLIENT_ERROR",
            f"user={username}, address={address}, error={e}",
        )
    finally:
        if reader is not None:
            try:
                reader.close()
            except OSError:
                pass

        removed = False
        if registered and username is not None:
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
            logger_feature.log_event("LEAVE", f"{username} from {address}")


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen()
        print(f"聊天室服务端启动：监听 {HOST}:{PORT}")
        logger_feature.log_event("SERVER_START", f"{HOST}:{PORT}")

        while True:
            conn, address = server.accept()
            threading.Thread(
                target=handle_client,
                args=(conn, address),
                daemon=True,
            ).start()


if __name__ == "__main__":
    main()