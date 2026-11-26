"""Reproduce HW5: exhaustive Spin runs and bounded Funny/IR cross-checks."""
import itertools
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from funny_ir import compile_source, IRInterpreter

PROPERTIES = ('index_bounds', 'result_bounds', 'postcondition', 'termination', 'response')


def command(args, folder, log):
    """Save exact commands and output; tool failures are not property violations."""
    result = subprocess.run(args, cwd=folder, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=120)
    log.write_text('$ ' + ' '.join(args) + '\n' + result.stdout)
    if result.returncode:
        raise RuntimeError('Command failed; see ' + str(log))
    return result.stdout


def check_funny(name):
    """Check original and optimized IR against an independent Python oracle."""
    source = (ROOT / 'examples/hw5' / (name + '.funny')).read_text()
    compiled = compile_source(source, ['const', 'algebraic', 'dce'])
    if not compiled['ok']:
        raise RuntimeError(str(compiled['diagnostics']))
    runtimes = [IRInterpreter(compiled[key]) for key in ('before', 'after')]
    cases = 0
    for values in itertools.product(range(3), repeat=4):
        for x in (range(3) if name == 'count' else [None]):
            args = [list(values)] + ([x] if name == 'count' else [])
            expected = (sum(values) if name == 'sum' else
                        min(values) if name == 'minimum' else values.count(x))
            for runtime in runtimes:
                if runtime.run(name, args) != expected:
                    raise RuntimeError('Funny disagrees with oracle: ' + repr(args))
            cases += 1
    return cases


def main():
    for tool in ('spin', 'cc'):
        if not shutil.which(tool):
            raise RuntimeError('Missing ' + tool + '; install Spin and a C compiler first.')
    output = ROOT / 'output/hw5'
    output.mkdir(parents=True, exist_ok=True)
    command(['spin', '-V'], output, output / 'version.txt')
    from check_graph import main as check_graph
    check_graph()
    rows = []
    inputs = {}
    for name in ('request_response', 'sum', 'count', 'minimum'):
        protocol = name == 'request_response'
        if not protocol:
            inputs[name] = check_funny(name)
        properties = (('no_error', 'answer_after_request', 'idle_is_clear',
                       'response', 'recurring_answers') if protocol else PROPERTIES)
        for mutation in (range(2) if protocol else range(3)):
            folder = output / (name + '_' + str(mutation))
            folder.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / 'hw5/models' / (name + '.pml'), folder / 'model.pml')
            command(['spin', '-DMUTATION=' + str(mutation), '-a', 'model.pml'],
                    folder, folder / 'generate.log')
            command(['cc', '-O2', '-o', 'pan', 'pan.c'], folder, folder / 'compile.log')
            for prop in properties:
                trail = folder / 'model.pml.trail'
                if trail.exists():
                    trail.unlink()
                start = time.perf_counter()
                log = command(['./pan', '-a', '-N', prop, '-m100000'], folder,
                              folder / (prop + '.log'))
                elapsed = time.perf_counter() - start
                match = re.search(r'errors:\s*(\d+)', log)
                if not match or 'max search depth too small' in log:
                    raise RuntimeError('Incomplete search: ' + str(folder / (prop + '.log')))
                passed = int(match.group(1)) == 0
                expected = not ((mutation == 1 and prop == 'postcondition') or
                                (mutation == 2 and prop in ('termination', 'response')))
                if protocol:
                    expected = mutation == 1 or prop not in ('response', 'recurring_answers')
                if not passed:
                    command(['spin', '-DMUTATION=' + str(mutation), '-t', '-p', '-g', 'model.pml'],
                            folder, folder / (prop + '.trace.txt'))
                    if trail.exists():
                        shutil.copyfile(trail, folder / (prop + '.trail'))
                rows.append(dict(model=name, mutation=mutation, property=prop,
                                 passed=passed, expected=expected, seconds=round(elapsed, 4)))
                print(name, mutation, prop, 'true' if passed else 'false', flush=True)
    (output / 'results.json').write_text(json.dumps(dict(inputs=inputs, checks=rows), indent=2))
    if any(row['passed'] != row['expected'] for row in rows):
        raise RuntimeError('Unexpected verdict; inspect results.json and logs.')
    print('All', len(rows), 'verdicts match expectations; Funny inputs:', inputs)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
