"""Project syntax and semantic rules, reusing the HW lexer and expressions.

Supports course-style headers, uses, int[], inferred locals and tuple calls.
Quantifiers are retained/type-checked annotations, not an SMT implementation.
"""
from functools import lru_cache

from funny_lexer.build import build_lexer_automaton
from funny_lexer.source import SourceMap
from funny_lexer.tokenizer import Token, tokenize
from funny_parser.ast import node
from funny_parser.lexer import HW2_TOKEN_SPECS, Lexer
from funny_parser.parser import Parser, ParseError
from funny_semantic.analyzer import SemanticAnalyzer
from funny_semantic.symbols import Symbol
from funny_semantic.types import ERROR


@lru_cache(maxsize=1)
def automaton():
    extra = [('ARROW', r'\=\>'), ('PIPE', r'\|')]
    extra += [('KW_' + w.upper(), w) for w in ('uses', 'forall', 'exists')]
    return build_lexer_automaton(token_specs=extra + HW2_TOKEN_SPECS).min_dfa


class ProjectLexer(Lexer):
    def __init__(self, text):
        self.source = SourceMap(text)
        self.tokens, errors = tokenize(automaton(), text)
        self.diagnostics = []
        for offset, char in errors:
            pos = self.source.position(offset)
            self.diagnostics.append(dict(phase='lexer', message='Unexpected character %r' % char,
                                         position=pos))
            self.tokens.append(Token('INVALID', char, offset, offset + 1))
        self.tokens.sort(key=lambda t: t.start)
        self.tokens.append(Token('EOF', '', len(text), len(text)))
        self.index = 0


class ProjectParser(Parser):
    def __init__(self, text):
        self.lex = ProjectLexer(text)
        self.text, self.last_end = text, 0
        self.diagnostics = list(self.lex.diagnostics)
        self.recovery_events = []

    def program(self):
        functions = []
        try:
            if self.token.kind == 'EOF': self.fail('function declaration')
            while self.token.kind != 'EOF': functions.append(self.function())
        except ParseError:
            pass
        return node('Program', self.lex.source.span(0, len(self.text)), functions=functions)

    def type_annotation(self):
        typ = super().type_annotation()
        while self.match('LBRACKET'):
            self.expect('RBRACKET')
            typ = 'array<' + typ + '>'
        return typ

    def bindings(self, closing=None):
        bindings = []
        if closing is None or self.token.kind != closing:
            bindings.append(self.parameter())
            while self.match('COMMA'): bindings.append(self.parameter())
        return bindings

    def function(self):
        start = self.token.start
        self.match('KW_FUNCTION')
        name = self.expect('IDENT').lexeme
        self.expect('LPAREN')
        params = self.bindings('RPAREN')
        self.expect('RPAREN')
        if self.match('ARROW'):
            expr = self.expr()
            self.match('SEMI')
            return self.make('Predicate', start, name=name, params=params, expr=expr)
        requires = self.expr() if self.match('KW_REQUIRES') else None
        self.expect('KW_RETURNS')
        parens = self.match('LPAREN')
        returns = self.bindings('RPAREN' if parens else None)
        if parens: self.expect('RPAREN')
        if requires is None and self.match('KW_REQUIRES'): requires = self.expr()
        ensures = self.expr() if self.match('KW_ENSURES') else None
        uses = self.bindings() if self.match('KW_USES') else []
        body = self.block()
        return self.make('Function', start, name=name, params=params, returns=returns,
                         requires=requires, ensures=ensures, uses=uses, body=body)

    def primary(self):
        if self.token.kind in ('KW_FORALL', 'KW_EXISTS'):
            token = self.take()
            self.expect('LPAREN')
            binding = self.parameter()
            self.expect('PIPE')
            body = self.expr()
            self.expect('RPAREN')
            return self.make('Quantifier', token.start, quantifier=token.lexeme,
                             binding=binding, body=body)
        return super().primary()

    def statement(self):
        start = self.token.start
        # A parenthesized tuple target or a comma after an identifier.
        tuple_target = self.token.kind == 'LPAREN' or (
            self.token.kind == 'IDENT' and self.lex.tokens[self.lex.index + 1].kind == 'COMMA')
        if tuple_target:
            parens = self.match('LPAREN')
            targets = []
            while True:
                t = self.expect('IDENT')
                targets.append(self.make('Ident', t.start, name=t.lexeme))
                if not self.match('COMMA'): break
            if parens: self.expect('RPAREN')
            self.expect('ASSIGN')
            value = self.expr()
            self.expect('SEMI')
            return self.make('TupleAssign', start, targets=targets, value=value)
        return super().statement()


def parse(text):
    parser = ProjectParser(text)
    try:
        tree = parser.program()
    except RecursionError:
        parser.diagnostics.append(dict(phase='parser', message='Program nesting is too deep',
                                       position=parser.lex.source.position(parser.token.start)))
        tree = node('Program', parser.lex.source.span(0, len(text)), functions=[])
    return dict(ok=not parser.diagnostics, ast=tree, diagnostics=parser.diagnostics)


def tuple_type(types):
    return 'tuple<' + ','.join(types) + '>'


class ProjectAnalyzer(SemanticAnalyzer):
    def binding(self, binding, function):
        name, typ = super().binding(binding, function)
        if typ not in ('int', 'bool', 'array<int>', ERROR):
            self.error(binding, 'JVM project supports int, bool and int[] only')
            typ = ERROR
        return name, typ

    def analyze(self, tree):
        signatures = []
        for f in tree['functions']:
            params = [self.binding(p, f) for p in f['params']]
            returns = ([('$predicate', 'bool')] if f['type'] == 'Predicate' else
                       [self.binding(r, f) for r in f['returns']])
            if not returns:
                self.error(f, 'at least one result is required')
                returns = [('$error', ERROR)]
            if len(returns) > 1 and any(t != 'int' for _, t in returns):
                self.error(f, 'multiple returns use int[] ABI and must all have type int')
            typ = returns[0][1] if len(returns) == 1 else tuple_type([t for _, t in returns])
            f['return_type'] = typ
            if f['name'] == 'length': self.error(f, 'length is a reserved builtin')
            self.declare(f['name'], Symbol(typ, 'func', tuple(t for _, t in params)), f)
            signatures.append((params, returns))
        for f, (params, returns) in zip(tree['functions'], signatures):
            self.symbols.enter()
            self.locals = {}
            for (name, typ), binding in zip(params, f['params']):
                self.declare(name, Symbol(typ, 'param'), binding if isinstance(binding, dict) else f)
            if f['type'] == 'Predicate':
                self.condition(f['expr'], 'predicate')
            else:
                for (name, typ), binding in zip(returns, f['returns']):
                    self.declare(name, Symbol(typ, 'var'), binding if isinstance(binding, dict) else f)
                for binding in f['uses']:
                    name, typ = self.binding(binding, f)
                    self.declare(name, Symbol(typ, 'var'), binding if isinstance(binding, dict) else f)
                    self.locals[name] = typ
                self.predeclare_arrays(f['body'])
                if f['requires'] is not None: self.condition(f['requires'], 'requires')
                self.block(f['body'])
                if f['ensures'] is not None: self.condition(f['ensures'], 'ensures')
            f['locals'] = dict(self.locals)
            self.symbols.exit()
        return self.diagnostics

    def predeclare_arrays(self, body):
        """Infer array locals from first writes before checking any executable read.

        The ABI initializes these at function entry, even when the first textual
        write is later or is in a branch. Scalars still need definite assignment.
        This lookahead only introduces arrays; ordinary validation checks every
        RHS and rejects inconsistent subsequent writes.
        """
        first = {}
        def visit(block):
            for stmt in block['stmts']:
                kind = stmt['type']
                if kind in ('Assign', 'VarDecl'):
                    name = stmt['target']['name'] if kind == 'Assign' else stmt['name']
                    first.setdefault(name, stmt)
                elif kind == 'TupleAssign':
                    for target in stmt['targets']: first.setdefault(target['name'], stmt)
                elif kind == 'Block': visit(stmt)
                elif kind == 'While': visit(stmt['body'])
                elif kind == 'If':
                    visit(stmt['then'])
                    if stmt['else']: visit(stmt['else'])
        visit(body)
        self.predeclared = {}
        changed = True
        while changed:
            changed = False
            for name, stmt in first.items():
                if self.symbols.lookup(name) is not None: continue
                if stmt['type'] == 'TupleAssign': continue
                value = stmt['value']
                typ = stmt.get('annotation')
                if typ is None:
                    if value['type'] == 'ArrayUpdate': typ = 'array<int>'
                    elif value['type'] in ('Ident', 'Call'):
                        symbol = self.symbols.lookup(value['name'])
                        if symbol: typ = symbol.type
                if typ == 'array<int>':
                    self.declare(name, Symbol(typ, 'var'), stmt)
                    self.locals[name] = typ
                    self.predeclared[name] = stmt
                    changed = True

    def block(self, block, new_scope=True):
        # Project locals, including uses/inferred bindings, belong to the function.
        for stmt in block['stmts']: self.statement(stmt)

    def assign(self, target, typ):
        name = target['name']
        symbol = self.symbols.lookup(name)
        if symbol is None:
            if typ.startswith('tuple<'):
                self.error(target, 'tuple call requires multiple assignment targets')
                typ = ERROR
            self.declare(name, Symbol(typ, 'var'), target)
            self.locals[name] = typ
            target['inferred_type'] = typ
        else:
            if symbol.kind in ('param', 'func'):
                self.error(target, 'cannot assign to ' + ('parameter ' if symbol.kind == 'param' else 'function ') + name)
            target['inferred_type'] = symbol.type
            self.check(target, typ, symbol.type, 'assignment')

    def statement(self, n):
        kind = n['type']
        if kind == 'Assign':
            value = n['value']
            # First array-element assignment can infer an empty int[] local.
            if value['type'] == 'ArrayUpdate' and self.symbols.lookup(n['target']['name']) is None:
                typ = self.infer(value['value'])
                if typ != 'int': self.error(value, 'array element must be int')
                self.assign(n['target'], 'array<int>')
            self.assign(n['target'], self.infer(value))
        elif kind == 'TupleAssign':
            typ = self.infer(n['value'])
            if not typ.startswith('tuple<'):
                self.error(n, 'multiple assignment requires a multiple-return call')
                return
            types = typ[6:-1].split(',')
            if len(types) != len(n['targets']):
                self.error(n, 'tuple target count does not match result count')
                return
            names = [t['name'] for t in n['targets']]
            if len(set(names)) != len(names): self.error(n, 'duplicate tuple target')
            for target, typ in zip(n['targets'], types): self.assign(target, typ)
        elif kind == 'VarDecl':
            typ = self.infer(n['value'])
            if n['annotation']:
                self.check(n, typ, n['annotation'], 'initializer')
                typ = n['annotation']
            if typ not in ('int', 'bool', 'array<int>', ERROR):
                self.error(n, 'unsupported local type ' + typ)
            if self.predeclared.get(n['name']) is n:
                self.check(n, typ, self.symbols.lookup(n['name']).type, 'initializer')
            else:
                self.declare(n['name'], Symbol(typ, 'var'), n)
            self.locals[n['name']] = typ
            n['inferred_type'] = typ
        else:
            super().statement(n)

    def expression(self, n):
        if n['type'] == 'BinaryOp':
            left, right = self.infer(n['left']), self.infer(n['right'])
            if left.startswith('tuple<') or right.startswith('tuple<'):
                self.error(n, 'tuple values must be unpacked before use in expressions')
                return ERROR
        if n['type'] == 'Quantifier':
            name, typ = self.binding(n['binding'], n)
            if typ != 'int': self.error(n, 'quantifier variable must be int')
            self.symbols.enter()
            self.declare(name, Symbol(typ, 'var'), n)
            self.condition(n['body'], 'quantifier')
            self.symbols.exit()
            return 'bool'
        return super().expression(n)


def analyze(text):
    result = parse(text)
    if result['ok']:
        result['diagnostics'] = ProjectAnalyzer().analyze(result['ast'])
        result['diagnostics'].sort(key=lambda d: d['position']['offset'])
        result['ok'] = not result['diagnostics']
    return result
