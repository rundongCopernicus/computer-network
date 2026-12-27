# 三人群聊聊天室（Python TCP Socket）

基于 Python 标准库 `socket` + `threading` 的三人群聊项目，包含命令行客户端和 `tkinter` 图形界面客户端。

## 功能

- 多人在线群聊，服务端广播
- 昵称判空、长度限制（20 字符）、重复昵称拒绝
- 消息时间显示 `[HH:MM:SS]`
- 普通消息与私聊长度限制（200 字符）
- `/help` 本地帮助
- `/list` 查看在线昵称
- `/whoami` 查看当前昵称
- `/nick 新昵称` 运行中修改昵称
- `/pm 昵称 内容` 私聊，兼容 `/msg`
- 群聊不回显发送者本人
- 敏感词替换
- `chat_records.txt` 保存聊天记录，重启仍在
- `server_events.log` 使用 `logging` 记录服务器事件
- GUI 客户端：浅色三栏 IM 界面，点击头像直接私聊

## 目录结构

```text
chatroom_03/
  server.py
  client.py
  client_gui.py
  protocol.py
  server_state.py
  server_v1.py
  client_v1.py
  step1_server.py
  step1_client.py
  test_chatroom.py
  features/
  README.md
  个人开发记录.md
