import json
from pathlib import Path
import subprocess
import sys
import unittest
from funny_semantic import analyze, unify

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / 'tests/hw3/fixtures'

class SemanticTests(unittest.TestCase):
    def test_fixtures(self):
        for path in sorted(CASES.glob('*.funny')):
            with self.subTest(name=path.stem):
                result = analyze(path.read_text())
                if path.name.startswith('pos_'):
                    self.assertTrue(result['ok'], result['diagnostics'])
                    self.assertEqual(result['ast'], json.loads((CASES/'expected'/(path.stem+'.json')).read_text()))
                else:
                    self.assertFalse(result['ok'])
                    self.assertTrue(all(d['phase']=='semantic' for d in result['diagnostics']))
                    actual = ''.join('error: %s at %d:%d\n' % (d['message'], d['position']['line'], d['position']['col']) for d in result['diagnostics'])
                    self.assertEqual(actual, (CASES/'expected'/(path.stem+'.err')).read_text())
                def walk(value):
                    if isinstance(value, dict):
                        if value.get('type') in {'Int','Bool','Ident','BinaryOp','UnaryOp','Call','ArrayIndex','ArrayUpdate'}:
                            self.assertIn('inferred_type', value)
                        for child in value.values(): walk(child)
                    elif isinstance(value, list):
                        for child in value: walk(child)
                walk(result['ast'])

    def test_exact_positions_no_cascade(self):
        source='function f() returns r: int {\n  r = y + 1 + z;\n}'
        result=analyze(source)
        self.assertEqual([d['position'] for d in result['diagnostics']], [
            {'offset':source.index('y'), 'line':2, 'col':7},
            {'offset':source.index('z'), 'line':2, 'col':15}])

    def test_unification(self):
        self.assertTrue(unify('array<array<int>>', 'array<array<int>>'))
        self.assertFalse(unify('array<int>', 'array<bool>'))
        self.assertFalse(unify('bool', 'int'))

    def test_cli(self):
        for command in (['semantic', '-'], ['parse', '-', '--semantic']):
            for source, code in [('function f() returns r: int { r = 1; }',0),
                                 ('function f() returns r: int { r = true; }',1),
                                 ('function {',1)]:
                run=subprocess.run([sys.executable,str(ROOT/'main.py')]+command,input=source,text=True,capture_output=True,timeout=15)
                self.assertEqual(run.returncode,code,run.stderr)
                self.assertEqual(json.loads(run.stdout)['ok'],code==0)
                self.assertEqual(bool(run.stderr),bool(code))

if __name__ == '__main__':
    unittest.main()
