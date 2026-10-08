"""T0 checks use original HW fixtures plus project frontend examples."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from funny_lexer.build import build_lexer_automaton
from funny_lexer.tests_runner import load_test_cases, run_test_cases
from funny_parser import parse as legacy_parse
from funny_parser.ast import without_spans
from funny_semantic import analyze as legacy_analyze
from funny_project.frontend import parse, analyze, ProjectLexer

ROOT = Path(__file__).resolve().parents[2]


class T0Tests(unittest.TestCase):
    def test_original_lexer_cases(self):
        built = build_lexer_automaton()
        for dfa in (built.dfa, built.min_dfa):
            rows, passed, total = run_test_cases(dfa, load_test_cases(ROOT / 'tests/hw1/cases.json'))
            self.assertEqual(passed, total, rows)

    def test_original_ast_snapshot(self):
        result = legacy_parse((ROOT / 'tests/hw2/fixtures/pos_snapshot.funny').read_text())
        self.assertTrue(result['ok'], result['diagnostics'])
        self.assertEqual(without_spans(result['ast']), json.loads((ROOT / 'tests/hw2/expected/snapshot.json').read_text()))

    def test_original_syntax_errors(self):
        for case in json.loads((ROOT / 'tests/hw2/expected/errors.json').read_text()):
            with self.subTest(name=case['name']):
                result = legacy_parse(case['input'])
                self.assertFalse(result['ok'])
                first = result['diagnostics'][0]
                for key in ('position', 'found', 'phase'): self.assertEqual(first[key], case[key])

    def test_original_type_fixtures_unchanged(self):
        for path in sorted((ROOT / 'tests/hw3/fixtures').glob('*.funny')):
            with self.subTest(name=path.name):
                result = legacy_analyze(path.read_text())
                expected = path.parent / 'expected' / path.stem
                if path.name.startswith('pos_'):
                    self.assertTrue(result['ok'], result['diagnostics'])
                    self.assertEqual(result['ast'], json.loads(expected.with_suffix('.json').read_text()))
                else:
                    self.assertFalse(result['ok'])
                    actual = ''.join('error: %s at %d:%d\n' %
                                     (d['message'], d['position']['line'], d['position']['col'])
                                     for d in result['diagnostics'])
                    self.assertEqual(actual, expected.with_suffix('.err').read_text())

    def test_project_tokens(self):
        lexer = ProjectLexer('main(x: int) returns r: int { r = x + 1; }')
        self.assertFalse(lexer.diagnostics)
        self.assertEqual([t.kind for t in lexer.tokens], ['IDENT','LPAREN','IDENT','COLON','IDENT',
                         'RPAREN','KW_RETURNS','IDENT','COLON','IDENT','LBRACE','IDENT','ASSIGN',
                         'IDENT','PLUS','INT','SEMI','RBRACE','EOF'])

    def test_project_inference_and_desugaring(self):
        result = analyze('main(a:int[]) returns r:int { b=a; b[0]=42; x=1+2*3; r=x; }')
        self.assertTrue(result['ok'], result['diagnostics'])
        f = result['ast']['functions'][0]
        self.assertEqual(f['locals'], {'b':'array<int>', 'x':'int'})
        update = f['body']['stmts'][1]
        self.assertEqual(update['target']['name'], 'b')
        self.assertEqual(update['value']['type'], 'ArrayUpdate')
        self.assertEqual(update['value']['base']['name'], 'b')
        expr = f['body']['stmts'][2]['value']
        self.assertEqual((expr['op'], expr['right']['op']), ('+', '*'))

    def test_project_errors_have_positions(self):
        cases = [('main() returns r:int {r=;}', parse),
                 ('main() returns r:int {r=true;}', analyze),
                 ('main(x) returns r:int {r=1;}', analyze)]
        for source, check in cases:
            result = check(source)
            self.assertFalse(result['ok'])
            for d in result['diagnostics']:
                self.assertGreaterEqual(d['position']['line'], 1)
                self.assertGreaterEqual(d['position']['col'], 1)

    def test_standalone_cli(self):
        for command in ('tokens', 'ast', 'types'):
            run = subprocess.run([sys.executable, str(ROOT / 't0.py'), command,
                                  str(ROOT / 'examples/t0/arrays.funny')],
                                 capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(json.loads(run.stdout)['ok'])


if __name__ == '__main__': unittest.main()
