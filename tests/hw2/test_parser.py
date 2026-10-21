"""HW2 regression, grammar, snapshots and bounded recovery tests."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from funny_parser import parse
from funny_parser.ast import without_spans
from funny_parser.lexer import Lexer

ROOT = Path(__file__).resolve().parents[2]


def wrapped(body):
    return 'function f(a, x) returns r { ' + body + ' }'


def expression(text):
    result = parse(wrapped('r = ' + text + ';'))
    assert result['ok'], result['diagnostics']
    return without_spans(result['ast'])['functions'][0]['body']['stmts'][0]['value']


class ParserTests(unittest.TestCase):
    def test_positive_programs(self):
        programs = [
            'function f() returns r {}',
            wrapped('r = x;'), wrapped('r = x + 2;'),
            wrapped('if (x > 0) { r = x; } else { r = 0; }'),
            wrapped('while (true) { r = 1; }'),
            wrapped('r = a[0]; a[1] = r;'),
            'function f(x) returns r requires x > 0 ensures r >= x { r = x; }',
            wrapped('{ assert true; assume not false; }'),
            wrapped('r = f(); r = f(a, x);'),
            wrapped('while (x > 0) invariant x >= 0 invariant true { x = x - 1; }'),
            (ROOT / 'examples/demo.funny').read_text(),
        ]
        for program in programs:
            with self.subTest(program=program):
                result = parse(program)
                self.assertTrue(result['ok'], result['diagnostics'])
                json.dumps(result)

    def test_negative_fixtures(self):
        cases = json.loads((ROOT / 'tests/hw2/expected/errors.json').read_text())
        for case in cases:
            with self.subTest(name=case['name']):
                result = parse(case['input'])
                self.assertFalse(result['ok'])
                first = result['diagnostics'][0]
                self.assertEqual(first['position'], case['position'])
                self.assertEqual(first['found'], case['found'])
                self.assertEqual(first['phase'], case['phase'])

    def test_unclosed_params_panic(self):
        from funny_parser.parser import Parser
        source = (ROOT / 'tests/hw2/fixtures/neg_unclosed_params.funny').read_text()
        self.assertEqual(source, 'function f( returns r { }')
        parser = Parser(source)
        tree = parser.program()
        self.assertEqual(len(parser.diagnostics), 1)
        self.assertEqual(parser.diagnostics[0]['expected'], 'RPAREN')
        self.assertEqual(parser.diagnostics[0]['found'], 'returns')
        self.assertEqual(parser.diagnostics[0]['position'], {'offset': 12, 'line': 1, 'col': 13})
        self.assertEqual(parser.recovery_events, [{
            'context': 'program', 'skipped': ['returns', 'r', '{', '}'], 'anchor': 'EOF'}])
        self.assertEqual(tree['functions'], [])
        self.assertEqual(parser.token.kind, 'EOF')
        # На следующей функции паника должна остановиться, не поглотив её.
        parser = Parser(source + '\nfunction good() returns r {}')
        tree = parser.program()
        self.assertEqual([f['name'] for f in tree['functions']], ['good'])
        self.assertEqual(parser.recovery_events[0]['anchor'], 'KW_FUNCTION')

    def test_panic_cli(self):
        result = subprocess.run([sys.executable, 'main.py', 'test-panic'],
                                cwd=str(ROOT), capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        for expected in ['Ошибка 1:13', 'ПАНИКА', 'returns → r → { → }', 'EOF', 'PASS']:
            self.assertIn(expected, result.stdout)

    def test_snapshot(self):
        source = (ROOT / 'tests/hw2/fixtures/pos_snapshot.funny').read_text()
        result = parse(source)
        self.assertTrue(result['ok'], result['diagnostics'])
        expected = json.loads((ROOT / 'tests/hw2/expected/snapshot.json').read_text())
        self.assertEqual(without_spans(result['ast']), expected)

    def test_precedence(self):
        value = expression('1 + 2 * 3 - 4 / 2')
        self.assertEqual(value['op'], '-')
        self.assertEqual(value['left']['op'], '+')
        self.assertEqual(value['left']['right']['op'], '*')
        self.assertEqual(value['right']['op'], '/')
        value = expression('not x < 2 and true or false')
        self.assertEqual(value['op'], 'or')
        self.assertEqual(value['left']['op'], 'and')
        self.assertEqual(value['left']['left']['op'], 'not')
        self.assertEqual(value['left']['left']['operand']['op'], '<')
        self.assertEqual(expression('8 - 3 - 1')['left']['op'], '-')
        self.assertEqual(expression('--x')['operand']['op'], '-')
        self.assertEqual(expression('(1 + 2) * 3')['left']['op'], '+')
        self.assertFalse(parse(wrapped('r = 1 < 2 < 3;'))['ok'])

    def test_array_copy_sugar(self):
        result = parse(wrapped('a[x] = a[0] + 1;'))
        self.assertTrue(result['ok'])
        stmt = result['ast']['functions'][0]['body']['stmts'][0]
        self.assertEqual(stmt['target']['name'], 'a')
        self.assertEqual(stmt['value']['type'], 'ArrayUpdate')
        self.assertEqual(stmt['value']['base']['name'], 'a')
        self.assertEqual(stmt['value']['index']['name'], 'x')
        self.assertEqual(stmt['value']['value']['left']['type'], 'ArrayIndex')

    def test_positions_and_eof(self):
        text = '// comment\r\n\tfunction f() returns r {\r\n r = @;\r\n}'
        result = parse(text)
        lexical = next(d for d in result['diagnostics'] if d['phase'] == 'lexer')
        self.assertEqual(lexical['position'], {'offset': text.index('@'), 'line': 3, 'col': 6})
        lexer = Lexer('\r\n\tfoo\rbar\nbaz')
        self.assertEqual([(t.lexeme, t.line, t.col) for t in lexer.tokens],
                         [('foo', 2, 2), ('bar', 3, 1), ('baz', 4, 1), ('', 4, 4)])
        while lexer.peek().kind != 'EOF':
            lexer.next_token()
        self.assertIs(lexer.next_token(), lexer.peek())
        tree = parse('function f() returns r { r = 2; }')['ast']
        stmt = tree['functions'][0]['body']['stmts'][0]
        self.assertEqual(stmt['span']['start']['col'], 26)
        self.assertEqual(stmt['span']['end']['col'], 32)

    def test_keyword_boundaries(self):
        tokens = Lexer('requires requiresx and android true truex').tokens
        self.assertEqual([t.kind for t in tokens],
                         ['KW_REQUIRES', 'IDENT', 'KW_AND', 'IDENT', 'KW_TRUE', 'IDENT', 'EOF'])

    def test_recovery_preserves_following_code(self):
        result = parse((ROOT / 'examples/errors.funny').read_text())
        self.assertEqual(len(result['diagnostics']), 2)
        functions = result['ast']['functions']
        self.assertEqual([f['name'] for f in functions], ['bad', 'good'])
        self.assertEqual([s['type'] for s in functions[0]['body']['stmts']],
                         ['Error', 'Assert', 'Error', 'Assume'])
        for prefix in ['function broken( ', 'function broken() returns r { r = 1; ']:
            result = parse(prefix + 'function next() returns r {}')
            self.assertFalse(result['ok'])
            self.assertEqual(result['ast']['functions'][-1]['name'], 'next')

    def test_malformed_constructs(self):
        bodies = ['if x > 0 {}', 'r = (1 + 2;', 'r = a[1;', 'r == 1;',
                  'r = 1', 'else {}', 'r = ;', 'r = f(,);', 'a[0][1] = 2;',
                  'r = 01;', 'r = 1 @ + 2;', 'assert ;']
        for body in bodies:
            with self.subTest(body=body):
                self.assertFalse(parse(wrapped(body))['ok'])
        self.assertFalse(parse('function f() returns (r) {}')['ok'])
        self.assertFalse(parse('function f() returns r requires {}')['ok'])

    def test_recovery_timeout(self):
        # A subprocess makes a nontermination regression fail within a deadline.
        script = '''
import random
from funny_parser import parse
rng = random.Random(1729)
words = ['function', 'returns', 'r', '{', '}', '(', ')', ';', '=', 'if', '@', '1', '[', 'not']
for _ in range(200):
    parse(' '.join(rng.choice(words) for _ in range(60)))
result = parse('function f() returns r { r = ' + '(' * 2000 + '1; }')
assert not result['ok']
'''
        result = subprocess.run([sys.executable, '-c', script], cwd=str(ROOT),
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cli(self):
        for source, code in [('function f() returns r {}', 0), ('', 1)]:
            result = subprocess.run([sys.executable, 'main.py', 'parse', '-'],
                                    cwd=str(ROOT), input=source, capture_output=True,
                                    text=True, timeout=15)
            self.assertEqual(result.returncode, code)
            self.assertEqual(json.loads(result.stdout)['ok'], code == 0)
            self.assertEqual(bool(result.stderr), code != 0)

    def test_resource_limits(self):
        for value in ['1' * 1001, ' + '.join(['1'] * 500)]:
            result = parse(wrapped('r = ' + value + ';'))
            self.assertFalse(result['ok'])
            json.dumps(result)

    def test_grammar_is_ll1(self):
        from tests.hw2.grammar_check import analyze
        report = analyze(ROOT / 'grammar.txt')
        self.assertEqual(report['conflicts'], [])
        self.assertIn('SEMI', report['follow']['expr'])
        self.assertIn('KW_FUNCTION', report['first']['program'])


if __name__ == '__main__':
    unittest.main()
