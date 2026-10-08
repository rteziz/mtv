"""Типы и проверка совместимости для HW3."""

ERROR = "error"


def unify(left, right):
    """Типы канонические: равенство строк проверяет и вложенные array<T>."""
    return left == right or ERROR in (left, right)
