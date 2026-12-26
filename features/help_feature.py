# 功能：提供 /help 命令的本地帮助文本。
# 靠什么实现：常量字符串 + get_help_text()。
# 谁调用：client.py → main()，不发给服务器。

"""客户端帮助模块：/help 本地显示内容。"""

HELP_TEXT = """可用命令：
  /help            显示本帮助
  /list            查看当前在线昵称
  /rename          修改自己的昵称
  /msg 昵称 内容   给指定在线用户发私聊
  /quit            退出聊天室"""


def get_help_text():
    """返回客户端本地显示的帮助文本。"""
    return HELP_TEXT
