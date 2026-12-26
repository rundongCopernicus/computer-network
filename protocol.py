"""公共协议：监听地址、端口、按行编码与去行尾。"""

HOST = "0.0.0.0"
DEFAULT_CLIENT_HOST = "127.0.0.1"
PORT = 5000
MAX_MESSAGE_LENGTH = 200
ENCODING = "utf-8"


def encode_line(text):
    """UTF-8 文本 + 换行符，转成字节发送。"""
    return (text + "\n").encode(ENCODING)


def strip_line(line):
    """去掉 readline() 读到的行尾换行符。"""
    return line.rstrip("\r\n")


# 功能：统一端口、编码、按行发送与去换行符。
# 靠什么实现：常量 + encode_line() / strip_line()。
# 谁调用：server.py、client.py、server_state.py。