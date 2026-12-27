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


def rename_nickname(conn, current_name, raw_new_name):
    """规范化并原子修改昵称，返回（是否成功，错误提示，当前昵称）。"""
    # 【功能06】去掉首尾空白后检查昵称，最多 20 个字符，与正文的 200 字符限制不同。
    new_name = nickname.normalize_nickname(raw_new_name)
    if not new_name:
        return False, "昵称不能为空。", current_name
    if len(new_name) > nickname.MAX_NICKNAME_LENGTH:
        return False, "昵称过长，最多 20 个字符。", current_name
    if new_name == current_name:
        return False, "昵称未变化。", current_name

    # 【功能07】clients 保存“连接 -> 昵称”；加锁后检查重名并更新，避免同时抢占同一昵称。
    with clients_lock:
        if clients.get(conn) != current_name or new_name in clients.values():
            return False, "该昵称已被使用，请换一个昵称。", current_name
        clients[conn] = new_name
    return True, "", new_name


def handle_client(conn, address):
    # 每个连接由一个线程处理：接收昵称 -> 注册 -> 循环处理消息/命令 -> 断开清理。
    # conn 是当前客户端连接，address 是客户端地址，username 保存该连接的当前昵称。
    username = None
    registered = False
    reader = None

    try:
        # TCP 是字节流；这里按 UTF-8 逐行读取，用换行符区分昵称、命令和消息。
        reader = conn.makefile("r", encoding="utf-8", newline="\n")

        # 第一行：昵称
        line = reader.readline()
        if not line:
            return

        username = nickname.normalize_nickname(strip_line(line))

        # 【功能06、07】首次登录检查空昵称、20 字符上限和重名，通过后才加入在线表。
        ok, error_msg = nickname.register_nickname(
            clients, clients_lock, conn, username
        )
        if not ok:
            # 【功能12】登录失败写入 server_events.log，JOIN_REJECTED 表示注册被拒绝。
            logger_feature.log_event(
                "JOIN_REJECTED",
                f"{username!r} from {address}: {error_msg}",
            )
            send_line(conn, error_msg)
            return

        registered = True
        print(f"{username} 已连接：{address}")
        broadcast(f"[系统] {username} 加入了聊天室")
        # 【功能12】事件日志记录加入、离开、改名、启动和异常，便于查看服务器运行情况。
        logger_feature.log_event("JOIN", f"{username} from {address}")

        # 之后一行一条消息
        for line in reader:
            message = strip_line(line)

            if message == "/quit":
                break

            # 【功能02】空字符串或全是空白的消息直接跳过，不广播，也不保存记录。
            if not message.strip():
                continue

            # 【功能05】/list：锁内复制在线昵称，send_line(conn, ...) 只回复发起者。
            # continue 表示本条命令已处理，避免继续进入下面的群聊广播。
            if message == "/list":
                with clients_lock:
                    names = list(clients.values())
                send_line(conn, list_feature.format_online_list(names))
                continue

            # 【功能10】/whoami：只回复当前连接的昵称；成功改名后 username 也会更新。
            if message == "/whoami":
                send_line(conn, whoami_feature.format_whoami(username))
                continue

            # 【功能06、07】/nick：提取新昵称，调用上方函数检查长度和重名，通过后广播改名通知。
            if message == "/nick" or message.startswith("/nick "):
                raw_new_name = message[len("/nick"):].strip()
                if not raw_new_name:
                    send_line(conn, "格式：/nick 新昵称")
                    continue
                old_name = username
                ok, error_msg, username = rename_nickname(conn, username, raw_new_name)
                if not ok:
                    send_line(conn, error_msg)
                    continue
                broadcast(f"[系统] {old_name} 改名为 {username}")
                logger_feature.log_event("RENAME", f"{old_name} -> {username} from {address}")
                continue

            # 【功能08】/pm（兼容 /msg）：private_feature 拆分出目标昵称和私聊正文。
            if private_feature.is_private_command(message):
                target_name, private_text = private_feature.parse_private_command(message)
                if target_name is None:
                    send_line(conn, "格式：/pm 昵称 内容")
                    continue

                # 【功能04】私聊正文最多 200 个字符，命令和目标昵称不计入正文长度。
                ok, error_msg = length_feature.check_private_length(private_text)
                if not ok:
                    send_line(conn, error_msg)
                    continue

                # 【功能08】根据昵称查找目标连接，后面只向指定连接发送私聊。
                with clients_lock:
                    target_conn = private_feature.find_target_conn(clients, target_name)

                if target_conn is None:
                    send_line(conn, f"用户 {target_name} 不在线。")
                elif target_conn is conn:
                    send_line(conn, "不能给自己发私聊。")
                else:
                    # 【功能15】发送前将敏感词换成等长星号；收发双方和记录使用同一份过滤结果。
                    filtered_private = filter_feature.filter_text(private_text)
                    send_line(
                        target_conn,
                        private_feature.format_to_target(username, filtered_private),
                    )
                    # 【功能08】给发送者返回确认，其他在线用户不会收到这条私聊。
                    send_line(
                        conn,
                        private_feature.format_to_sender(target_name, filtered_private),
                    )
                    # 【功能11】以 PRIVATE 类别追加到 chat_records.txt，重启后旧记录仍保留。
                    record_feature.append_record(
                        "PRIVATE",
                        f"[{username} -> {target_name}] {filtered_private}",
                    )
                continue

            # 【功能04】服务器检查群聊正文长度：超过 200 个字符则提示发送者并跳过。
            ok, error_msg = length_feature.check_message_length(message)
            if not ok:
                send_line(conn, error_msg)
                continue

            # 普通消息：敏感词过滤 -> 加时间 -> 广播（不回显本人）-> 记录
            # 【功能15】群聊也过滤敏感词，具体词表见 features/filter_feature.py。
            filtered = filter_feature.filter_text(message)
            # 【功能01】time_feature 用当前时间拼成：[HH:MM:SS] [昵称] 消息正文。
            formatted = time_feature.format_chat_message(username, filtered)
            # 【功能09】排除发送者连接，只转发给其他人；GUI 会在本地显示自己发出的群聊。
            broadcast(formatted, exclude_conn=conn)
            # 【功能11】record_feature 以追加模式保存 CHAT 记录，不覆盖之前的聊天内容。
            # 这里负责持久保存；登录时自动加载历史是另一件事，当前分支没有做。
            record_feature.append_record("CHAT", formatted)

    except (OSError, UnicodeDecodeError) as e:
        # 【功能12】把网络或解码异常写入事件日志，记录昵称和地址，便于定位问题。
        logger_feature.log_error(
            "CLIENT_ERROR",
            f"user={username}, address={address}, error={e}",
        )
    finally:
        # 正常退出或异常断开都执行：关闭资源、移除在线昵称，再通知其他人该用户离线。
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
    # 服务端入口：绑定地址、监听端口，每接受一个连接就启动一个客户端处理线程。
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen()
        print(f"聊天室服务端启动：监听 {HOST}:{PORT}")
        # 【功能12】启动成功后记录监听地址，日志保存到项目内 server_events.log。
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
