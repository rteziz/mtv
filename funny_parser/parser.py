"""LL(1)-парсер Funny: нисходящий рекурсивный спуск без откатов.

Грамматика уже факторизована и не содержит левой рекурсии; этот модуль
не преобразует грамматику автоматически. FIRST/FOLLOW и конфликты LL(1)
проверяются отдельно в tests/hw2/grammar_check.py. Здесь выбор правил
выражен условиями, а повторения — циклами. ε означает пустую цепочку.
"""
from .ast import node
from .lexer import Lexer


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, text):
        """Подготовить поток токенов и состояние нисходящего разбора.
        Стек вызовов методов служит стеком синтаксического анализатора.
        """
        self.lex = Lexer(text)
        self.text = text
        self.last_end = 0
        self.diagnostics = list(self.lex.diagnostics)
        self.recovery_events = []  # Фактические шаги паники для учебного вывода.

    @property
    def token(self):
        """Один токен предпросмотра (lookahead): «1» в LL(1).
        Просмотр не потребляет вход и позволяет выбрать альтернативу правила.
        """
        return self.lex.peek()

    def take(self):
        """Потребить терминал и продвинуться слева направо по входу.
        Конец токена сохраняется для диапазона будущего узла AST.
        """
        token = self.lex.next_token()
        self.last_end = token.end
        return token

    def match(self, kind):
        """Потребить токен, только если он подходит.
        Используется для необязательных частей и продолжений. Само отсутствие
        совпадения ещё не доказывает допустимость ε: контекст проверяется далее.
        """
        if self.token.kind == kind:
            return self.take()
        return None

    def fail(self, expected):
        """Записать синтаксическую ошибку с позицией и передать управление
        обработчику восстановления через ParseError. Вход здесь не пропускается.
        """
        token = self.token
        found = token.lexeme if token.kind != "EOF" else "<EOF>"
        self.diagnostics.append({
            "phase": "parser", "message": "Ожидалось %s, получено %r" % (expected, found),
            "position": self.lex.source.position(token.start),
            "expected": expected, "found": found,
        })
        raise ParseError()

    def expect(self, kind):
        """Сопоставить обязательный терминал правой части правила с входом.
        При совпадении потребить токен, иначе сообщить об ошибке.
        """
        if self.token.kind != kind:
            self.fail(kind)
        return self.take()

    def make(self, kind, start, **fields):
        """Семантическое действие: собрать узел абстрактного дерева (AST).
        Дочерние узлы уже разобраны; служебные нетерминалы и пунктуация
        отдельными узлами не сохраняются. span — полуоткрытый диапазон текста.
        """
        return node(kind, self.lex.source.span(start, self.last_end), **fields)

    def program(self):
        """Начальный символ: program → function functions EOF.
        Повторение functions → function functions | ε реализовано циклом.
        Требуется хотя бы одна функция. После ошибки синхронизируемся
        на следующей function или EOF, сохраняя уже разобранные функции.
        """
        functions = []
        if self.token.kind == "EOF":
            try:
                self.fail("хотя бы одна function")
            except ParseError:
                pass
        while self.token.kind != "EOF":
            before = self.lex.index
            try:
                functions.append(self.function())
            except ParseError:
                recovery_start = self.lex.index
                # Если правило не прочитало ничего, принудительно продвигаемся.
                if self.lex.index == before:
                    self.take()
                while self.token.kind not in {"KW_FUNCTION", "EOF"}:
                    self.take()
                self.recovery_events.append({
                    "context": "program",
                    "skipped": [t.lexeme for t in self.lex.tokens[recovery_start:self.lex.index]],
                    "anchor": self.token.kind,
                })
            except RecursionError:
                self.diagnostics.append({
                    "phase": "parser", "message": "Слишком большая вложенность программы",
                    "position": self.lex.source.position(self.token.start),
                    "found": self.token.lexeme,
                })
                while self.token.kind != "EOF":
                    self.take()
        return node("Program", self.lex.source.span(0, len(self.text)), functions=functions)

    def function(self):
        """Разобрать правило объявления функции слева направо.
        Терминалам соответствуют expect/match, нетерминалам — вызовы методов.
        params может быть пустым; requires и ensures необязательны.
        Это нисходящий разбор: от конструкции функции к её частям.
        """
        start = self.expect("KW_FUNCTION").start
        name = self.expect("IDENT").lexeme
        self.expect("LPAREN")
        params = []
        # FIRST непустых params = {IDENT}; пустые параметры допустимы перед ).
        if self.token.kind == "IDENT":
            params.append(self.parameter())
            while self.match("COMMA"):
                params.append(self.parameter())
        self.expect("RPAREN")
        self.expect("KW_RETURNS")
        returns = self.parameter()
        requires = self.expr() if self.match("KW_REQUIRES") else None
        ensures = self.expr() if self.match("KW_ENSURES") else None
        body = self.block()
        return self.make("Function", start, name=name, params=params, returns=returns,
                         requires=requires, ensures=ensures, body=body)

    def type_annotation(self):
        token = self.expect("IDENT")
        if token.lexeme in {"int", "bool"}:
            return token.lexeme
        if token.lexeme == "array":
            self.expect("LT")
            element = self.type_annotation()
            self.expect("GT")
            return "array<" + element + ">"
        self.diagnostics.append({"phase": "parser", "message": "Unknown type: " + token.lexeme,
                                 "position": self.lex.source.position(token.start)})
        raise ParseError()

    def parameter(self):
        token = self.expect("IDENT")
        # Старый формат HW2 остаётся доступным в режиме parse.
        if not self.match("COLON"):
            return token.lexeme
        annotation = self.type_annotation()
        return self.make("Binding", token.start, name=token.lexeme, annotation=annotation)

    def block(self):
        """block → "{" statement* "}"; повторение операторов — цикл.
        На ошибке применяется режим паники: пропускаем токены до границы
        оператора/блока/функции. Это выбранные якоря синхронизации,
        а не вычисление полного FOLLOW для каждого нетерминала во время работы.
        """
        start = self.expect("LBRACE").start
        statements = []
        while self.token.kind not in {"RBRACE", "EOF", "KW_FUNCTION"}:
            before = self.lex.index
            stmt_start = self.token.start
            try:
                statements.append(self.statement())
            except ParseError:
                while self.token.kind not in {"SEMI", "RBRACE", "EOF", "KW_FUNCTION"}:
                    self.take()
                # ; завершает повреждённый оператор; } оставляем самому block().
                self.match("SEMI")
                statements.append(self.make("Error", stmt_start))
            # Цикл должен либо потребить вход, либо закончиться.
            if self.lex.index == before:
                break
        self.expect("RBRACE")
        return self.make("Block", start, stmts=statements)

    def statement(self):
        """Выбрать альтернативу оператора по одному текущему токену.
        FIRST альтернатив различаются: {, if, while, assert, assume, IDENT.
        Поэтому не нужны пробные разборы и откаты (backtracking).
        После выбора разбираются части правила и создаётся узел оператора.
        """
        start = self.token.start
        kind = self.token.kind
        if kind == "KW_VAR":
            self.take()
            name = self.expect("IDENT").lexeme
            annotation = self.type_annotation() if self.match("COLON") else None
            self.expect("ASSIGN")
            value = self.expr()
            self.expect("SEMI")
            return self.make("VarDecl", start, name=name, annotation=annotation, value=value)
        if kind == "LBRACE":
            return self.block()
        if kind == "KW_IF":
            self.take()
            self.expect("LPAREN")
            cond = self.expr()
            self.expect("RPAREN")
            # Обязательные блоки устраняют неоднозначность «висячего else».
            then = self.block()
            otherwise = self.block() if self.match("KW_ELSE") else None
            return self.make("If", start, cond=cond, then=then, **{"else": otherwise})
        if kind == "KW_WHILE":
            self.take()
            self.expect("LPAREN")
            cond = self.expr()
            self.expect("RPAREN")
            invariants = []
            while self.match("KW_INVARIANT"):
                invariants.append(self.expr())
            body = self.block()
            return self.make("While", start, cond=cond, invariants=invariants, body=body)
        if kind in {"KW_ASSERT", "KW_ASSUME"}:
            self.take()
            expr = self.expr()
            self.expect("SEMI")
            return self.make("Assert" if kind == "KW_ASSERT" else "Assume", start, expr=expr)
        if kind == "IDENT":
            name = self.take().lexeme
            target = self.make("Ident", start, name=name)
            # Общий IDENT уже прочитан: хвост цели — [expr] или ε.
            index = None
            if self.match("LBRACKET"):
                index = self.expr()
                self.expect("RBRACKET")
            self.expect("ASSIGN")
            value = self.expr()
            # Раскрытие сахара: a[i] = v → a = ArrayUpdate(a, i, v).
            # Сам массив здесь не копируется: фиксируется операция в AST.
            if index is not None:
                value = self.make("ArrayUpdate", start, base=target, index=index, value=value)
            self.expect("SEMI")
            return self.make("Assign", start, target=target, value=value)
        self.fail("оператор: IDENT, if, while, assert, assume или '{'")

    def binary(self, subparser, operators):
        """Разобрать цепочку операндов одного уровня приоритета.
        После устранения левой рекурсии A → A op B | B получаем
        A → B tail; tail → op B tail | ε. Здесь tail реализован циклом.
        subparser разбирает более сильный уровень. Накопление дерева в left
        сохраняет левую ассоциативность: a - b - c → (a - b) - c.
        """
        left = subparser()
        while self.token.kind in operators:
            op = self.take().lexeme
            right = subparser()
            # Старое дерево становится левой веткой нового узла.
            left = self.make("BinaryOp", left["span"]["start"]["offset"],
                             op=op, left=left, right=right)
        return left

    def expr(self):
        """expr → and_expr ("or" and_expr)*.
        Самый слабый уровень выражений; or левоассоциативен.
        """
        return self.binary(self.and_expr, {"KW_OR"})

    def and_expr(self):
        """and_expr → not_expr ("and" not_expr)*.
        and сильнее or: его дерево собирается до возврата на уровень or.
        """
        return self.binary(self.not_expr, {"KW_AND"})

    def not_expr(self):
        """not_expr → "not" not_expr | cmp_expr.
        Префиксная рекурсия потребляет not до повторного вызова, поэтому
        она не левая. Сравнение сильнее not: not x < 2 = not (x < 2).
        """
        if self.token.kind == "KW_NOT":
            token = self.take()
            operand = self.not_expr()
            return self.make("UnaryOp", token.start, op="not", operand=operand)
        return self.comparison()

    def comparison(self):
        """cmp_expr → add_expr (cmp_op add_expr)?.
        Один if вместо цикла запрещает цепочки сравнений a < b < c.
        Второе сравнение останется во входе и вызовет ошибку у вызывающего
        метода. Арифметические операнды разбираются с более высоким приоритетом.
        """
        left = self.add_expr()
        if self.token.kind in {"EQEQ", "NEQ", "LT", "LE", "GT", "GE"}:
            op = self.take().lexeme
            right = self.add_expr()
            return self.make("BinaryOp", left["span"]["start"]["offset"],
                             op=op, left=left, right=right)
        return left

    def add_expr(self):
        """add_expr → mul_expr (("+" | "-") mul_expr)*.
        Левая рекурсия заменена циклом binary. Операндом суммы может быть
        целое произведение, поэтому 2 + 3 * 4 разбирается как 2 + (3 * 4).
        """
        return self.binary(self.mul_expr, {"PLUS", "MINUS"})

    def mul_expr(self):
        """mul_expr → unary (("*" | "/") unary)*.
        Умножение и деление левоассоциативны, сильнее сложения,
        но слабее унарного минуса и первичных выражений.
        """
        return self.binary(self.unary, {"STAR", "SLASH"})

    def unary(self):
        """unary → "-" unary | primary.
        Минус потребляется перед рекурсией: вход сокращается, левой рекурсии нет.
        Повторные минусы вкладываются справа: --x → -(-x).
        """
        if self.token.kind == "MINUS":
            token = self.take()
            operand = self.unary()
            return self.make("UnaryOp", token.start, op="-", operand=operand)
        return self.primary()

    def primary(self):
        """Разобрать первичное выражение: литерал, имя, вызов, индекс, скобки.
        Факторизация: IDENT ident_tail вместо трёх правил с началом IDENT.
        После общего имени выбирается хвост: (args), [expr] или ε.
        Скобки вызывают полный expr и позволяют изменить группировку.
        """
        token = self.token
        start = token.start
        if self.match("INT"):
            if len(token.lexeme) > 1000:
                self.diagnostics.append({
                    "phase": "parser", "message": "Целое число длиннее 1000 цифр",
                    "position": self.lex.source.position(start), "found": "INT",
                })
                raise ParseError()
            value = int(token.lexeme)
            return self.make("Int", start, value=value)
        if token.kind in {"KW_TRUE", "KW_FALSE"}:
            self.take()
            return self.make("Bool", start, value=token.kind == "KW_TRUE")
        if self.match("LPAREN"):
            result = self.expr()
            self.expect("RPAREN")
            # Скобки влияют на группировку и span, но отдельного узла AST нет.
            result["span"] = self.lex.source.span(start, self.last_end)
            return result
        if token.kind in {"IDENT", "KW_LENGTH"}:
            self.take()
            if token.kind == "KW_LENGTH":
                self.expect("LPAREN")
                arg = self.expr()
                self.expect("RPAREN")
                return self.make("Call", start, name="length", args=[arg])
            if self.match("LPAREN"):
                args = []
                if self.token.kind != "RPAREN":
                    args.append(self.expr())
                    while self.match("COMMA"):
                        args.append(self.expr())
                self.expect("RPAREN")
                return self.make("Call", start, name=token.lexeme, args=args)
            base = self.make("Ident", start, name=token.lexeme)
            if self.match("LBRACKET"):
                index = self.expr()
                self.expect("RBRACKET")
                return self.make("ArrayIndex", start, base=base, index=index)
            return base
        self.fail("выражение: INT, true, false, IDENT, length или '('")


def parse(text):
    """Публичный запуск: токенизация → рекурсивный спуск → AST и диагностика.
    Затем итеративно проверяется глубина AST для безопасного JSON-вывода.
    Это ограничение ресурсов, а не правило LL(1). При ошибках дерево
    может быть частичным: перед следующим этапом нужно проверить ok.
    """
    parser = Parser(text)
    tree = parser.program()
    pending = [(tree, 0)]
    while pending:
        value, depth = pending.pop()
        if isinstance(value, dict):
            if depth > 128:
                parser.diagnostics.append({
                    "phase": "parser", "message": "Глубина AST превышает 128",
                    "position": value["span"]["start"], "found": value["type"],
                })
                tree = node("Program", parser.lex.source.span(0, len(text)), functions=[])
                break
            pending.extend((item, depth + 1) for key, item in value.items()
                           if key != "span")
        elif isinstance(value, list):
            pending.extend((item, depth) for item in value)
    parser.diagnostics.sort(key=lambda diagnostic: diagnostic["position"]["offset"])
    return {"ast": tree, "diagnostics": parser.diagnostics,
            "ok": not parser.diagnostics}
