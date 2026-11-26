"""Compile/run the project example matrix, including expected failures."""
import argparse
import json
from pathlib import Path
import subprocess

from funny_project.compiler import compile_source, build_runtime

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', default=str(ROOT / 'output/project-examples'))
    parser.add_argument('--runtime-jar')
    args = parser.parse_args()
    output = Path(args.out_dir)
    classpath = build_runtime(output, args.runtime_jar)
    examples = ROOT / 'examples/project'
    rows = []
    for index, case in enumerate(json.loads((examples / 'cases.json').read_text())):
        name = 'Example%d' % index
        result = compile_source((examples / case['file']).read_text(), name,
                                ('const', 'algebraic', 'dce'), case.get('runtime_asserts', False))
        row = dict(case, ok=False)
        if 'compile_error' in case:
            row['diagnostics'] = result['diagnostics']
            row['ok'] = not result['ok'] and any(case['compile_error'] in d['message'] for d in result['diagnostics'])
        elif not result['ok']:
            row['diagnostics'] = result['diagnostics']
        else:
            (output / (name + '.class')).write_bytes(result['bytecode'])
            command = ['java', '-Xverify:all', '-cp', classpath, name, case.get('function', 'main')]
            command += [json.dumps(a) for a in case['args']]
            try:
                run = subprocess.run(command, capture_output=True, text=True, timeout=15)
                row.update(exit_code=run.returncode, stdout=run.stdout, stderr=run.stderr)
                if 'exception' in case:
                    row['ok'] = run.returncode != 0 and case['exception'] in run.stderr and 'VerifyError' not in run.stderr
                elif run.returncode == 0:
                    row['ok'] = json.loads(run.stdout) == case['result']
            except (subprocess.TimeoutExpired, ValueError) as error:
                row['error'] = str(error)
        rows.append(row)
        print(('%s %s %s' % ('PASS' if row['ok'] else 'FAIL', case['file'], case.get('args', 'compile error'))))
    payload = dict(ok=all(r['ok'] for r in rows), cases=len(rows), results=rows)
    (output / 'results.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print('%d/%d cases passed' % (sum(r['ok'] for r in rows), len(rows)))
    return 0 if payload['ok'] else 1


if __name__ == '__main__': raise SystemExit(main())
