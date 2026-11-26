"""Run homework regression and JVM checks; fail if JDK tools are missing."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def main():
    missing = [name for name in ('java', 'javac', 'javap') if not shutil.which(name)]
    if missing:
        print('JDK required; missing: ' + ', '.join(missing), file=sys.stderr)
        return 2
    commands = [('T0 frontend', ['t0.py', 'test']),
                ('HW1 lexer', ['main.py', 'test']),
                ('HW2–HW6', ['main.py', 'all']),
                ('JVM project', ['-m', 'unittest', 'discover', '-s', 'tests/project', '-t', '.', '-v']),
                ('JVM example matrix', ['demo_project.py'])]
    for title, command in commands:
        print('\n=== ' + title + ' ===', flush=True)
        result = subprocess.run([sys.executable] + command, cwd=ROOT)
        if result.returncode: return result.returncode
    print('\nAll project checks passed. Spin is run separately with python3 hw5/run.py.')
    return 0


if __name__ == '__main__': raise SystemExit(main())
