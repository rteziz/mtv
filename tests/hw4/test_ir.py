"""HW4 equivalence, traps, CFG, liveness, coloring and CLI regression tests."""
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from funny_ir import (compile_source, generate_ir, Program, Function, Instruction, Operand,
                      IRInterpreter, allocation, build_cfg, optimize)
from funny_ir.model import const
from funny_semantic import analyze

ROOT = Path(__file__).resolve().parents[2]
ALL = ('const', 'algebraic', 'dce')
COMBINATIONS = [combo for n in range(4) for combo in itertools.combinations(ALL, n)]


def wrap(body, params='x: int', returns='int'):
    return 'function f(%s) returns r: %s { %s }' % (params, returns, body)


class IRTests(unittest.TestCase):
    def compile(self, source, passes=ALL):
        result = compile_source(source, passes)
        self.assertTrue(result['ok'], result['diagnostics'])
        return result

    def equivalent(self, source, cases, fn='f'):
        for passes in COMBINATIONS:
            result = self.compile(source, passes)
            for args, expected in cases:
                with self.subTest(passes=passes, args=args):
                    before = IRInterpreter(result['before']).run(fn, args)
                    after = IRInterpreter(result['after']).run(fn, args)
                    self.assertEqual(before, expected)
                    self.assertEqual(after, expected)

    def test_arithmetic_and_metrics(self):
        source = (ROOT / 'examples/hw4/arithmetic.funny').read_text()
        self.equivalent(source, [([x], x + 12) for x in range(-20, 21)])
        m = self.compile(source)['metrics']
        self.assertEqual(m['before']['f'], {'instructions': 10, 'temporaries': 5})
        self.assertEqual(m['after']['f'], {'instructions': 4, 'temporaries': 2})
        self.assertEqual(m['colors']['f'], 1)
        branch = (ROOT / 'examples/hw4/branch.funny').read_text()
        self.equivalent(branch, [([x], x + 12 if x > 0 else 0) for x in range(-5, 6)])

    def test_loop_branch_calls(self):
        source = (ROOT / 'examples/hw4/control.funny').read_text()
        self.equivalent(source, [([n], sum(i if i % 2 == 0 else 1 for i in range(n))) for n in range(15)], 'use')

    def test_short_circuit(self):
        for expr, expected in [('false and 1 / 0 > 0', False), ('true or 1 / 0 > 0', True),
                               ('x > 0 and x < 3', True), ('x < 0 or x == 1', True)]:
            self.equivalent(wrap('r = %s;' % expr, returns='bool'), [([1], expected)])
        self.equivalent(wrap('r = x > 0 and (x < 3 or x == 10);', returns='bool'),
                        [([x], x > 0 and (x < 3 or x == 10)) for x in range(-3, 13)])

    def test_shadowing_and_reassignment(self):
        self.equivalent(wrap('var a = x; { var a = a + 2; r = a; } r = r + a;'), [([5], 12)])
        self.equivalent(wrap('var a = 2; var b = a; a = x; r = a + b;'), [([7], 9)])
        self.equivalent(wrap('var a = 1; if (x > 0) { a = 8; } r = a;'), [([-1], 1), ([1], 8)])
        self.equivalent(wrap('r = 0; while (x > 0) { r = r + x; x = x - 1; }'), [([4], 10), ([0], 0)])

    def test_recursive_calls(self):
        self.equivalent(wrap('if (x <= 1) { r = 1; } else { r = x * f(x - 1); }'), [([0], 1), ([6], 720)])

    def test_functional_arrays(self):
        self.equivalent((ROOT / 'examples/hw4/arrays.funny').read_text(), [([[3, 9], 7], 10)], 'update')
        self.equivalent(wrap('var b = a; a[0] = 5; r = a == b;', 'a: array<int>', 'bool'), [([[1]], False), ([[5]], True)])
        source = 'function f(a: array<array<int>>) returns r: int { var b = a[0]; b[0] = 7; var c = a[0]; r = c[0] + b[0]; }'
        self.equivalent(source, [([[[3]]], 10)])

    def test_int32_and_division(self):
        cases = [('r = 2147483647 + 1;', -2147483648), ('r = -7 / 2;', -3),
                 ('r = -2147483648 / -1;', -2147483648), ('r = 2147483647 * 2;', -2),
                 ('r = -(-2147483648);', -2147483648)]
        for body, expected in cases:
            self.equivalent(wrap(body), [([0], expected)])

    def test_traps_survive_dce_and_zero_multiply(self):
        for body, exc in [('var dead = 1 / 0; r = 1;', ZeroDivisionError),
                          ('r = (1 / 0) * 0;', ZeroDivisionError),
                          ('assert false; r = 1;', AssertionError),
                          ('assume false; r = 1;', AssertionError),
                          ('var dead = a[2]; r = 1;', IndexError),
                          ('a[-1] = 4; r = 1;', IndexError)]:
            source = wrap(body, 'a: array<int>')
            for passes in COMBINATIONS:
                result = self.compile(source, passes)
                for which in ('before', 'after'):
                    with self.assertRaises(exc): IRInterpreter(result[which]).run('f', [[1]])
        source = 'function bad() returns r: int { assert false; r = 1; }' + wrap('var unused = bad(); r = 1;')
        result = self.compile(source)
        with self.assertRaises(AssertionError): IRInterpreter(result['after']).run('f', [1])

    def test_annotations_errors_and_initialization(self):
        for source in [wrap('r = true;'), wrap('r = missing;'), 'function {', wrap('if (x > 0) { r = 1; }')]:
            result = compile_source(source, ALL)
            self.assertFalse(result['ok'])
            self.assertNotIn('before', result)
            self.assertTrue(result['diagnostics'])
        from funny_parser import parse
        with self.assertRaises(ValueError): generate_ir(parse(wrap('r = x;'))['ast'])
        result = analyze(wrap('r = x + 1;'))
        program = generate_ir(result['ast'])
        self.assertEqual(IRInterpreter(program).run('f', [2]), 3)

    def test_flags_and_immutability(self):
        result = self.compile(wrap('var dead = x + 0; r = 2 * 3;'), ())
        snapshot = result['before'].to_dict()
        self.assertEqual(snapshot, result['after'].to_dict())
        optimize(result['before'], ALL)
        self.assertEqual(snapshot, result['before'].to_dict())
        with self.assertRaises(ValueError): optimize(result['before'], ['wrong'])
        for flag in ALL:
            self.assertNotEqual(self.compile(wrap('var dead = x + 0; r = 2 * 3;'), [flag])['after'].to_dict(), snapshot)

    def test_cfg_edges_and_fallthrough(self):
        x = Operand('var', 'x', 'int')
        f = Function('f', ['x'], 'int', {'x': {'kind': 'var', 'type': 'int'}}, [
            Instruction('cond', args=[x], target='L'), Instruction('copy', dest='x', args=[const(2)]),
            Instruction('label', target='L'), Instruction('return', args=[x])])
        blocks = build_cfg(f)
        self.assertEqual([b.successors for b in blocks], [['B1', 'B2'], ['B2'], []])
        self.assertTrue(all(b.reachable for b in blocks))
        f.instructions = [Instruction('goto', target='L'), Instruction('return', args=[const(0)]),
                          Instruction('label', target='L'), Instruction('return', args=[const(1)])]
        self.assertEqual([b.reachable for b in build_cfg(f)], [True, False, True])

    def test_liveness_and_coloring_star(self):
        values = {n: {'kind': 'temp' if n.startswith('t') else 'var', 'type': 'int'} for n in ('x', 't3', 't4', 'r')}
        operand = lambda n: Operand(values[n]['kind'], n, 'int')
        f = Function('star', ['x'], 'int', values, [
            Instruction('binop', 't3', [operand('x'), const(6)], '+'),
            Instruction('binop', 't4', [operand('t3'), const(6)], '+'),
            Instruction('copy', 'r', [operand('t4')]),
            Instruction('cond', args=[operand('x')], target='L1', otherwise='L2'),
            Instruction('label', target='L1'), Instruction('return', args=[operand('r')]),
            Instruction('label', target='L2'), Instruction('return', args=[const(0)])])
        result = allocation(f, registers=1)
        self.assertEqual(result['graph']['x'], ['r', 't3', 't4'])
        self.assertEqual(result['color_count'], 2)
        self.assertEqual(result['spills'], ['r', 't3', 't4'])
        self.assertEqual(result['blocks'][0]['liveness'][0]['live_out'], ['t3', 'x'])
        for n, neighbors in result['graph'].items():
            for m in neighbors: self.assertNotEqual(result['colors'][n], result['colors'][m])

    def test_coloring_all_examples(self):
        for path in (ROOT / 'examples/hw4').glob('*.funny'):
            result = self.compile(path.read_text())
            for a in result['analysis'].values():
                for n, neighbors in a['graph'].items():
                    for m in neighbors: self.assertNotEqual(a['colors'][n], a['colors'][m])

    def test_json_roundtrip(self):
        result = self.compile(wrap('r = x * 2 + 1;'))
        restored = Program.from_dict(json.loads(json.dumps(result['after'].to_dict())))
        self.assertEqual(restored.text(), result['after'].text())
        self.assertEqual(IRInterpreter(restored).run('f', [5]), 11)

    def test_cli_artifacts_and_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            command = [sys.executable, str(ROOT / 'main.py'), 'ir', '-', '--format=json',
                       '--opt=const,algebraic,dce', '--out-dir', folder, '--run', 'f', '--args', '[5]', '--verify']
            run = subprocess.run(command, input=wrap('r = x + 0;'), text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(json.loads(run.stdout)['execution']['verified'])
            self.assertEqual(len(list(Path(folder).iterdir())), 8)
        for options, source, code in [([], wrap('r = true;'), 1), (['--opt=nope'], wrap('r = 1;'), 2),
                                      (['--verify'], wrap('r = 1;'), 2)]:
            run = subprocess.run([sys.executable, str(ROOT / 'main.py'), 'ir', '-'] + options,
                                 input=source, text=True, capture_output=True)
            self.assertEqual(run.returncode, code, run.stderr)


if __name__ == '__main__':
    unittest.main()
