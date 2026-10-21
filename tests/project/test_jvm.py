"""Independent project tests. Original homework fixtures are not rewritten."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from funny_project.compiler import compile_source, build_runtime
from funny_project.frontend import analyze

ROOT = Path(__file__).resolve().parents[2]
PASSES = ('const', 'algebraic', 'dce')


@unittest.skipUnless(shutil.which('java') and shutil.which('javac'), 'JDK required')
class JVMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.temp.name)
        cls.classpath = build_runtime(cls.out)
        cls.serial = 0

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def compile(self, source, passes=PASSES, checks=False):
        type(self).serial += 1
        name = 'Case%d' % self.serial
        result = compile_source(source, name, passes, checks)
        self.assertTrue(result['ok'], result['diagnostics'])
        (self.out / (name + '.class')).write_bytes(result['bytecode'])
        return name

    def run_jvm(self, name, function='main', args=(), exception=None):
        result = subprocess.run(['java', '-Xverify:all', '-cp', self.classpath, name, function]
                                + [json.dumps(a) for a in args], text=True, capture_output=True, timeout=15)
        if exception:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(exception, result.stderr)
            self.assertNotIn('VerifyError', result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def example(self, name, checks=False, passes=PASSES):
        return self.compile((ROOT / 'examples/project' / (name + '.funny')).read_text(), passes, checks)

    def test_examples_before_and_after(self):
        examples = [('arithmetic', [5], 17), ('growarray', [], [42, 0, 0, 17]),
                    ('copy', [[3, 7]], 102), ('tuple', [17], 52), ('factorial', [6], 720),
                    ('reverse', [[1, -3, 9, 0], 4], [0, 9, -3, 1]), ('booleans', [10], True)]
        for passes in ((), PASSES):
            for name, args, expected in examples:
                with self.subTest(name=name, passes=passes):
                    self.assertEqual(self.run_jvm(self.example(name, passes=passes), args=args), expected)

    def test_sqrt_with_contracts(self):
        name = self.example('sqrt', checks=True)
        for n in (0, 1, 2, 4, 8, 9, 27, 100, 9999, 2147395599):
            self.assertEqual(self.run_jvm(name, args=[n]), math.isqrt(n))
        self.run_jvm(name, args=[-1], exception='AssertionError')

    def test_array_initialization_growth_copy_and_zeroes(self):
        source = '''main(a: int[]) returns r: int uses empty: int[] {
            b = a;
            b[4] = 17;
            inferred[2] = 9;
            r = length(empty) + length(b) + b[1] + b[2] + b[3]
                + b[4] + a[0] + length(inferred) + inferred[0];
        }'''
        name = self.compile(source)
        self.assertEqual(self.run_jvm(name, args=[[42]]), 67)
        empty = self.compile('main() returns a: int[] {}')
        self.assertEqual(self.run_jvm(empty), [])
        default = self.compile('main() returns r: int { r = length(a); a[0] = 42; }')
        self.assertEqual(self.run_jvm(default), 0)

    def test_tuple_order_recursion_and_simultaneous_assignment(self):
        source = '''pair(n: int) returns (a: int, b: int, c: int) {
            if (n <= 0) { a = 1; b = 2; c = 3; }
            else { a,b,c = pair(n-1); a = a+1; }
        }
        main(n: int) returns r: int { a,b,c = pair(n); b,a,c = pair(a); r = a*100+b*10+c; }'''
        name = self.compile(source)
        self.assertEqual(self.run_jvm(name, 'pair', [3]), [4, 2, 3])
        self.assertEqual(self.run_jvm(name, args=[3]), 253)
        abi = subprocess.run(['javap', '-p', '-s', str(self.out / (name + '.class'))],
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(abi.returncode, 0, abi.stderr)
        self.assertIn('public final class', abi.stdout)
        self.assertIn('public static int[] pair(int);', abi.stdout)
        self.assertIn('(I)[I', abi.stdout)

    def test_jvm_exceptions_preserved_by_optimizations(self):
        programs = [('main() returns r: int { dead = 1 / 0; r = 1; }', 'ArithmeticException'),
                    ('main() returns r: int uses a: int[] { r = a[0]; }', 'ArrayIndexOutOfBoundsException'),
                    ('main() returns a: int[] { a[-1] = 4; }', 'ArrayIndexOutOfBoundsException'),
                    ('main() returns r: int { r = (1/0) * 0; }', 'ArithmeticException')]
        for passes in ((), PASSES):
            for source, exception in programs:
                self.run_jvm(self.compile(source, passes), exception=exception)

    def test_assert_and_assume_flag(self):
        disabled, enabled = self.example('assertions'), self.example('assertions', checks=True)
        for value in (0, 100):
            self.assertEqual(self.run_jvm(disabled, args=[value]), value + 1)
            self.run_jvm(enabled, args=[value], exception='AssertionError')
        self.assertEqual(self.run_jvm(enabled, args=[5]), 6)
        # Disabled annotations must not even evaluate a trapping subexpression.
        source = 'main() returns r: int { assert 1 / 0 > 0; r = 7; }'
        self.assertEqual(self.run_jvm(self.compile(source)), 7)
        self.run_jvm(self.compile(source, checks=True), exception='ArithmeticException')

    def test_int32_short_circuit_array_equality_and_booleans(self):
        source = '''main(a: int[], b: int[], flag: bool) returns r: bool {
            r = (flag or 1/0 > 0) and a == b and not(a != b)
                and 2147483647 + 1 == -2147483648
                and -7 / 2 == -3 and -2147483648 / -1 == -2147483648;
        }'''
        for passes in ((), PASSES):
            name = self.compile(source, passes)
            self.assertTrue(self.run_jvm(name, args=[[1, 2], [1, 2], True]))
            self.assertFalse(self.run_jvm(name, args=[[1, 2], [1], True]))
            self.run_jvm(name, args=[[], [], False], exception='ArithmeticException')

    def test_many_inputs_in_one_jvm(self):
        # Independent Java oracle across 601 inputs; not the HW Python interpreter.
        source = '''main(n: int) returns r: int { i = 0; r = 0;
            while (i < n) { if (i < 5) { r = r + i; } else { r = r + 2; } i = i + 1; }
        }'''
        before, after = self.compile(source, ()), self.compile(source)
        java = '''public class BatchCheck { public static void main(String[] args) {
            for (int n=-300; n<=300; n++) { int expected=0;
                for(int i=0;i<n;i++) expected += i<5 ? i : 2;
                if (%s.main(n)!=expected || %s.main(n)!=expected) throw new AssertionError(n);
            } System.out.println(601);
        }}''' % (before, after)
        path = self.out / 'BatchCheck.java'; path.write_text(java)
        build = subprocess.run(['javac', '-cp', str(self.out), '-d', str(self.out), str(path)],
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(build.returncode, 0, build.stderr)
        run = subprocess.run(['java', '-Xverify:all', '-cp', str(self.out), 'BatchCheck'],
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), '601')

    def test_wide_local_slots(self):
        body = ' '.join('v%d = x + %d;' % (i, i) for i in range(270))
        body += ' r = ' + ' + '.join('v%d' % i for i in range(270)) + ';'
        name = self.compile('main(x: int) returns r: int {' + body + '}')
        self.assertEqual(self.run_jvm(name, args=[1]), sum(range(1, 271)))

    def test_long_branch(self):
        source = 'main(x:int) returns r:int {r=0;if(x>0){' + 'r=r+1;' * 2500 + '}else{r=-1;}}'
        name = self.compile(source, passes=())
        self.assertEqual(self.run_jvm(name, args=[1]), 2500)
        self.assertEqual(self.run_jvm(name, args=[0]), -1)

    def test_external_jar_classpath(self):
        # Exercise the external-JAR route using our own runtime, not an alleged
        # copy of the unavailable official artifact.
        import zipfile
        jar = self.out / 'abi-runtime.jar'
        with zipfile.ZipFile(jar, 'w') as archive:
            archive.write(self.out / 'ImmutableIntArray.class', 'ImmutableIntArray.class')
        separate = self.out / 'external'
        cp = build_runtime(separate, jar)
        self.assertFalse((separate / 'ImmutableIntArray.class').exists())
        result = compile_source('main() returns a:int[] {a[2]=9;}', 'External')
        self.assertTrue(result['ok'], result['diagnostics'])
        (separate / 'External.class').write_bytes(result['bytecode'])
        run = subprocess.run(['java', '-Xverify:all', '-cp', cp, 'External', 'main'],
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), [0, 0, 9])

    def test_cli_pipeline(self):
        out = self.out / 'cli'
        run = subprocess.run([sys.executable, str(ROOT / 'project.py'), 'run',
                              str(ROOT / 'examples/project/tuple.funny'), '--out-dir', str(out),
                              '--class-name', 'TupleCLI', '--args', '[17]'], capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), 52)
        self.assertTrue((out / 'TupleCLI.class').exists())
        self.assertIn('digraph', (out / 'cfg.dot').read_text())


class SemanticTests(unittest.TestCase):
    def test_rejects_bad_programs_with_positions(self):
        programs = [
            'main(x: int) returns r: int { x = 1; r = x; }',
            'main(a: int[]) returns r: int { a[0] = 1; r = 0; }',
            'main() returns r: int { r = true; }',
            'main() returns r: int { r = unknown; }',
            'main(x: int, x: int) returns r: int { r = x; }',
            'main() returns a: int, b: bool { a = 1; b = true; }',
            'pair() returns a:int,b:int {a=1;b=2;} main() returns r:int {r=pair();}',
            'pair() returns a:int,b:int {a=1;b=2;} main() returns r:int {a,b,c=pair();r=a;}',
            'pair() returns a:int,b:int {a=1;b=2;} main() returns r:bool {r=pair()==pair();}',
            'main(x:int) returns r:int {r=main(true);}',
            'main() returns r:int { x,y=1; r=0; }',
            'main() returns r:int {r=1}',
        ]
        for source in programs:
            with self.subTest(source=source):
                result = analyze(source)
                self.assertFalse(result['ok'])
                for d in result['diagnostics']:
                    self.assertGreaterEqual(d['position']['line'], 1)
                    self.assertGreaterEqual(d['position']['col'], 1)

    def test_initialization_and_quantifier_limit(self):
        for source in ('main(n:int) returns r:int { if(n>0){r=1;} }',
                       'main() returns r:int uses x:int {r=x;}'):
            self.assertFalse(compile_source(source)['ok'])
        reverse = (ROOT / 'examples/project/reverse.funny').read_text()
        self.assertTrue(compile_source(reverse)['ok'])
        checked = compile_source(reverse, runtime_asserts=True)
        self.assertFalse(checked['ok'])
        self.assertIn('quantified', checked['diagnostics'][0]['message'])


if __name__ == '__main__': unittest.main()
