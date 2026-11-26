"""Check real Funny IR against independent specifications; not a theorem prover."""
import argparse
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from funny_ir import compile_source, IRInterpreter

NAMES = ('count', 'minimum', 'copy_positive', 'max3')
PASSES = ('const', 'algebraic', 'dce')


def compile_examples():
    compiled = {}
    for name in NAMES:
        source = (ROOT / 'examples' / 'hw6' / (name + '.funny')).read_text(encoding='utf-8')
        result = compile_source(source, PASSES)
        if not result['ok']:
            raise AssertionError('%s: %s' % (name, result['diagnostics']))
        compiled[name] = {stage: IRInterpreter(result[stage]) for stage in ('before', 'after')}
    return compiled


def check_examples():
    compiled = compile_examples()
    counts = dict.fromkeys(NAMES, 0)
    rejected = 0

    def check(name, args, expected):
        saved = deepcopy(args)
        for stage, interpreter in compiled[name].items():
            actual = interpreter.run(name, args)
            if actual != expected:
                raise AssertionError('%s/%s args=%r: %r != %r' %
                                     (name, stage, args, actual, expected))
            if args != saved:
                raise AssertionError('input array was mutated: ' + name)
        counts[name] += 1

    arrays = [list(a) for n in range(5) for a in product((-1, 0, 2), repeat=n)]
    arrays += [[-2147483648], [2147483647],
               [2147483647, -2147483648, 0, 2147483647],
               [2] * 32, [-1] * 32, list(range(-16, 17))]
    for a in arrays:
        for x in (-2147483648, -1, 0, 2, 2147483647):
            check('count', [a, x], sum(1 for value in a if value == x))
        if a:
            check('minimum', [a], min(a))
        positive = [value for value in a if value > 0]
        for extra in (0, 2):
            b = [-100 - k for k in range(len(a) + extra)]
            check('copy_positive', [a, b], positive + b[len(positive):])
        # Even the same Python object in both argument positions has value semantics.
        check('copy_positive', [a, a], positive + a[len(positive):])
    for xyz in product((-2147483648, -1, 0, 1, 2147483647), repeat=3):
        check('max3', list(xyz), max(xyz))
    for name, args in [('minimum', [[]]), ('copy_positive', [[1, 2], [0]])]:
        for interpreter in compiled[name].values():
            try:
                interpreter.run(name, args)
            except AssertionError:
                rejected += 1
            else:
                raise AssertionError('invalid precondition accepted: ' + name)
    # Direct bridge to the original HW5 sources on their complete finite input domain.
    hw5_cases = 0
    for name in ('count', 'minimum'):
        original = compile_source((ROOT / 'examples' / 'hw5' / (name + '.funny')).read_text())
        if not original['ok']:
            raise AssertionError(original['diagnostics'])
        old = IRInterpreter(original['before'])
        for a in product(range(3), repeat=4):
            inputs = [[list(a), x] for x in range(3)] if name == 'count' else [[list(a)]]
            for args in inputs:
                expected = args[0].count(args[1]) if name == 'count' else min(args[0])
                if old.run(name, args) != expected:
                    raise AssertionError('HW5 reference failed: ' + name)
                check(name, args, expected)
                hw5_cases += 1
    return {'ok': True, 'cases': counts, 'total_cases': sum(counts.values()),
            'ir_executions': 2 * sum(counts.values()),
            'rejected_precondition_executions': rejected,
            'hw5_comparison_cases': hw5_cases,
            'optimizations': list(PASSES),
            'scope': 'Finite examples only; manual proofs: docs/hw6/REPORT.md'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='also save the JSON report')
    args = parser.parse_args(argv)
    try:
        result = check_examples()
        text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding='utf-8')
        print(text, end='')
        return 0
    except (AssertionError, ValueError, RuntimeError, OSError, IndexError) as error:
        print('HW6 check failed: %s' % error, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
