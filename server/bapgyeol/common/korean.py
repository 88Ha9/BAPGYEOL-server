"""이름 뒤에 붙는 말."""


def call_name(name):
    """받침이 있는 이름에는 '이'를 붙인다. 초코 → 초코, 콩 → 콩이 (그래서 뒤에 늘 '가'를 붙일 수 있다)"""
    last = ord(name[-1])
    if 0xAC00 <= last <= 0xD7A3 and (last - 0xAC00) % 28:
        return name + "이"
    return name
