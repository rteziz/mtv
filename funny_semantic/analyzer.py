"""Два прохода по AST: разрешение имён, проверка и аннотация типов."""
from .symbols import Symbol, SymbolTable
from .types import ERROR, unify


class SemanticAnalyzer:
    def __init__(self):
        self.symbols = SymbolTable()
        self.diagnostics = []

    def error(self, node, message):
        self.diagnostics.append({"phase": "semantic", "message": message,
                                 "position": node["span"]["start"]})

    def declare(self, name, symbol, node):
        scope = self.symbols.scopes[-1]
        if name in scope:
            self.error(node, "redeclaration of '%s'" % name)
        else:
            scope[name] = symbol

    def binding(self, binding, function):
        if isinstance(binding, str):
            self.error(function, "explicit type required for '%s'" % binding)
            return binding, ERROR
        return binding['name'], binding['annotation']

    def check(self, node, actual, expected, context):
        if not unify(actual, expected):
            self.error(node, "%s: expected %s, got %s" % (context, expected, actual))
            return False
        return actual != ERROR and expected != ERROR

    def analyze(self, tree):
        signatures = []
        for function in tree['functions']:
            params = [self.binding(p, function) for p in function['params']]
            result = self.binding(function['returns'], function)
            signatures.append((params, result))
            self.declare(function['name'], Symbol(result[1], 'func', tuple(t for _, t in params)), function)
        for function, (params, result) in zip(tree['functions'], signatures):
            self.symbols.enter()
            bindings = list(zip(params, function['params'])) + [(result, function['returns'])]
            for (name, typ), binding in bindings:
                self.declare(name, Symbol(typ, 'var'), binding if isinstance(binding, dict) else function)
            for key in ('requires', 'ensures'):
                if function[key] is not None:
                    self.condition(function[key], key)
            self.block(function['body'], new_scope=False)
            self.symbols.exit()
        return self.diagnostics

    def condition(self, expr, context):
        self.check(expr, self.infer(expr), 'bool', context + ' condition must be bool')

    def block(self, block, new_scope=True):
        if new_scope:
            self.symbols.enter()
        for stmt in block['stmts']:
            self.statement(stmt)
        if new_scope:
            self.symbols.exit()

    def statement(self, node):
        kind = node['type']
        if kind == 'Block':
            self.block(node)
        elif kind == 'VarDecl':
            # Инициализатор проверяется до объявления: var x = x не вводит x заранее.
            actual = self.infer(node['value'])
            typ = node['annotation'] or actual
            if node['annotation']:
                self.check(node['value'], actual, typ, 'initializer')
            elif actual == ERROR:
                self.error(node, "cannot infer type of '%s'" % node['name'])
            node['inferred_type'] = typ
            self.declare(node['name'], Symbol(typ, 'var'), node)
        elif kind == 'Assign':
            target = self.infer(node['target'])
            value = self.infer(node['value'])
            symbol = self.symbols.lookup(node['target']['name'])
            if symbol and symbol.kind == 'func':
                self.error(node['target'], 'cannot assign to function')
            else:
                self.check(node['value'], value, target, 'assignment')
        elif kind == 'If':
            self.condition(node['cond'], 'if')
            self.block(node['then'])
            if node['else'] is not None:
                self.block(node['else'])
        elif kind == 'While':
            self.condition(node['cond'], 'while')
            for expr in node['invariants']:
                self.condition(expr, 'invariant')
            self.block(node['body'])
        elif kind in ('Assert', 'Assume'):
            self.condition(node['expr'], kind.lower())

    def infer(self, node):
        # ArrayUpdate и Assign используют один и тот же узел цели из HW2.
        if 'inferred_type' in node:
            return node['inferred_type']
        typ = self.expression(node)
        node['inferred_type'] = typ
        return typ

    def expression(self, node):
        kind = node['type']
        if kind in ('Int', 'Bool'):
            return kind.lower()
        if kind == 'Ident':
            symbol = self.symbols.lookup(node['name'])
            if symbol is None:
                self.error(node, "use of undeclared '%s'" % node['name'])
                return ERROR
            if symbol.kind == 'func':
                return 'func(' + ','.join(symbol.params) + ')->' + symbol.type
            return symbol.type
        if kind == 'UnaryOp':
            expected = 'bool' if node['op'] == 'not' else 'int'
            return expected if self.check(node, self.infer(node['operand']), expected,
                                          "operator '%s'" % node['op']) else ERROR
        if kind == 'BinaryOp':
            left, right = self.infer(node['left']), self.infer(node['right'])
            op = node['op']
            if op in ('==', '!='):
                if left.startswith('func(') or right.startswith('func('):
                    self.error(node, 'function equality is not supported')
                    return ERROR
                return 'bool' if self.check(node, right, left, 'comparison') else ERROR
            expected = 'bool' if op in ('and', 'or') else 'int'
            a = self.check(node['left'], left, expected, "operator '%s'" % op)
            b = self.check(node['right'], right, expected, "operator '%s'" % op)
            return ('bool' if op in ('<', '>', '<=', '>=', 'and', 'or') else 'int') if a and b else ERROR
        if kind == 'Call':
            args = [self.infer(arg) for arg in node['args']]
            if node['name'] == 'length':
                if args[0] != ERROR and not args[0].startswith('array<'):
                    self.error(node, 'length requires array, got ' + args[0])
                    return ERROR
                return 'int' if args[0] != ERROR else ERROR
            symbol = self.symbols.lookup(node['name'])
            if symbol is None:
                self.error(node, "unknown function '%s'" % node['name'])
                return ERROR
            if symbol.kind != 'func':
                self.error(node, "'%s' is not a function" % node['name'])
                return ERROR
            valid = True
            if len(args) != len(symbol.params):
                self.error(node, "function '%s' expects %d args, got %d" % (node['name'], len(symbol.params), len(args)))
                valid = False
            for i, (actual, expected) in enumerate(zip(args, symbol.params)):
                if not self.check(node['args'][i], actual, expected, "argument %d of '%s'" % (i + 1, node['name'])):
                    valid = False
            return symbol.type if valid else ERROR
        if kind in ('ArrayIndex', 'ArrayUpdate'):
            base = self.infer(node['base'])
            index = self.infer(node['index'])
            valid = self.check(node['index'], index, 'int', 'array index must be int')
            value = self.infer(node['value']) if kind == 'ArrayUpdate' else None
            if base == ERROR:
                return ERROR
            if not base.startswith('array<'):
                self.error(node['base'], 'cannot index ' + base)
                return ERROR
            element = base[6:-1]
            if value is not None:
                valid = self.check(node['value'], value, element, 'array element assignment') and valid
            return (base if kind == 'ArrayUpdate' else element) if valid else ERROR
        raise ValueError('Unknown expression: ' + kind)
