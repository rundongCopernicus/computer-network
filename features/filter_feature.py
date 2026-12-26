"""敏感词过滤模块：把敏感词替换为星号。"""

BANNED_WORDS = ("广告", "代写", "违禁词")


def filter_text(text):
    """将文本中的敏感词替换为等长星号。"""
    result = text
    for word in BANNED_WORDS:
        if word:
            result = result.replace(word, "*" * len(word))
    return result

