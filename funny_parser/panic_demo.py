"""Отдельная проверка реального восстановления после ошибки заголовка."""
import json
from .parser import Parser
from .ast import without_spans


def run(source):
    parser = Parser(source)
    tree = parser.program()
    print("Вход:", source)
    print(source)
    if parser.diagnostics:
        first = parser.diagnostics[0]
        position = first["position"]
        print(" " * (position["col"] - 1) + "^")
        print("Ошибка %d:%d: %s" % (position["line"], position["col"], first["message"]))
    for event in parser.recovery_events:
        print("ПАНИКА: восстановление на уровне", event["context"])
        print("Пропущены токены:", " → ".join(event["skipped"]))
        print("Остановка на якоре:", event["anchor"])
    print("AST:", json.dumps(without_spans(tree), ensure_ascii=False))
    passed = (
        len(parser.diagnostics) == 1
        and parser.diagnostics[0].get("expected") == "RPAREN"
        and parser.diagnostics[0]["found"] == "returns"
        and parser.diagnostics[0]["position"] == {"offset": 12, "line": 1, "col": 13}
        and parser.recovery_events == [{"context": "program", "skipped": ["returns", "r", "{", "}"], "anchor": "EOF"}]
        and tree["functions"] == []
        and parser.token.kind == "EOF"
    )
    print("PASS: ошибка обнаружена, паника завершилась на EOF." if passed else "FAIL: результат отличается от ожидаемого.")
    return passed
