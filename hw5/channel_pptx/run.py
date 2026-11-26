"""Check the presentation's lossy channel with installed Spin."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTPUT = ROOT / 'output/hw5/channel_pptx'
EXPECTED = {'receive_le_send': True, 'buffer_bound': False,
            'counter_bounds': True, 'response': False, 'complete_delivery': False}


def command(args, name):
    result = subprocess.run(args, cwd=OUTPUT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=120)
    (OUTPUT / name).write_text('$ ' + ' '.join(args) + '\n' + result.stdout)
    if result.returncode:
        raise RuntimeError('Command failed: ' + name)
    return result.stdout


def main():
    for tool in ('spin', 'cc'):
        if not shutil.which(tool):
            raise RuntimeError('Missing tool: ' + tool)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / 'channel.pml', OUTPUT / 'model.pml')
    command(['spin', '-V'], 'version.txt')
    command(['spin', '-a', 'model.pml'], 'generate.log')
    command(['cc', '-O2', '-o', 'pan', 'pan.c'], 'compile.log')
    rows = []
    for prop, expected in EXPECTED.items():
        trail = OUTPUT / 'model.pml.trail'
        if trail.exists():
            trail.unlink()
        started = time.perf_counter()
        log = command(['./pan', '-a', '-N', prop, '-m100000'], prop + '.log')
        seconds = time.perf_counter() - started
        match = re.search(r'errors:\s*(\d+)', log)
        if not match or 'max search depth too small' in log:
            raise RuntimeError('Incomplete search: ' + prop)
        passed = int(match.group(1)) == 0
        if not passed:
            command(['spin', '-t', '-p', '-g', 'model.pml'], prop + '.trace.txt')
            shutil.copyfile(trail, OUTPUT / (prop + '.trail'))
        rows.append(dict(property=prop, passed=passed, expected=expected,
                         seconds=round(seconds, 4)))
        print(prop, str(passed).lower(), flush=True)
    (OUTPUT / 'results.json').write_text(json.dumps(rows, indent=2))
    if any(r['passed'] != r['expected'] for r in rows):
        raise RuntimeError('Unexpected result; inspect logs.')
    print('All 5 verdicts match expectations. Logs:', OUTPUT)


if __name__ == '__main__':
    main()
