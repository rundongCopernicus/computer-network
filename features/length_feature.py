"""消息长度限制模块。"""

MAX_MESSAGE_LENGTH = 200


def check_message_length(text):
    """检查普通消息长度。返回 (是否通过, 错误提示)。"""
    if len(text) > MAX_MESSAGE_LENGTH:
        return False, f"消息过长，最多 {MAX_MESSAGE_LENGTH} 个字符。"
    return True, ""


def check_private_length(text):
    """检查私聊内容长度。返回 (是否通过, 错误提示)。"""
    if len(text) > MAX_MESSAGE_LENGTH:
        return False, f"私聊内容过长，最多 {MAX_MESSAGE_LENGTH} 个字符。"
    return True, ""
