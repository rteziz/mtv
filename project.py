"""CLI for the JVM project; main.py preserves the original homework dialect."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from funny_project.compiler import compile_source, build_runtime
from funny_project.frontend import ProjectLexer, parse, analyze
from funny_ir import cfg_dot


def main(argv=None):
    parser = argparse.ArgumentParser(description='Funny project: source -> JVM .class -> Java')
    parser.add_argument('command', choices=['tokens', 'ast', 'check', 'ir', 'compile', 'run'])
    parser.add_argument('file', help='.funny source or - for stdin')
    parser.add_argument('--class-name', default='Main')
    parser.add_argument('--out-dir', default='output/jvm')
    parser.add_argument('--opt', default='const,algebraic,dce')
    parser.add_argument('--runtime-asserts', action='store_true')
    parser.add_argument('--runtime-jar', help='official funny-runtime.jar; otherwise use bundled source implementation')
    parser.add_argument('--function', default='main')
    parser.add_argument('--args', default='[]', help='JSON list of function arguments')
    parser.add_argument('--timeout', type=float, default=15, help='JVM run timeout in seconds')
    args = parser.parse_args(argv)
    try:
        source = sys.stdin.read() if args.file == '-' else Path(args.file).read_text(encoding='utf-8')
        if args.command == 'tokens':
            lexer = ProjectLexer(source)
            result = dict(ok=not lexer.diagnostics, diagnostics=lexer.diagnostics,
                          tokens=[dict(kind=t.kind, lexeme=t.lexeme, position=lexer.source.position(t.start))
                                  for t in lexer.tokens])
        elif args.command in ('ast', 'check'):
            result = (parse if args.command == 'ast' else analyze)(source)
        else:
            result = compile_source(source, args.class_name,
                                    [x.strip() for x in args.opt.split(',') if x.strip()], args.runtime_asserts)
        if not result['ok']:
            for d in result['diagnostics']:
                pos = d['position']
                print('%s:%s:%s: %s: %s' % (args.file, pos['line'], pos['col'], d['phase'], d['message']), file=sys.stderr)
            return 1
        if args.command in ('tokens', 'ast', 'check'):
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == 'ir':
            print('IR before:\n' + result['before'].text())
            print('IR after:\n' + result['after'].text())
            print(json.dumps(result['metrics'], indent=2))
        else:
            out = Path(args.out_dir)
            out.mkdir(parents=True, exist_ok=True)
            classpath = build_runtime(out, args.runtime_jar)
            class_file = out / (args.class_name + '.class')
            class_file.write_bytes(result['bytecode'])
            for name, program in [('before', result['before']), ('after', result['after'])]:
                (out / ('ir_' + name + '.txt')).write_text(program.text(), encoding='utf-8')
                (out / ('ir_' + name + '.json')).write_text(json.dumps(program.to_dict(), indent=2), encoding='utf-8')
            (out / 'cfg.dot').write_text(cfg_dot(result['after']), encoding='utf-8')
            if args.command == 'compile':
                print(json.dumps(dict(class_file=str(class_file.resolve()), classpath=classpath,
                                      runtime='official JAR' if args.runtime_jar else 'local ABI implementation'), indent=2))
            else:
                values = json.loads(args.args)
                if not isinstance(values, list): raise ValueError('--args must be a JSON list')
                def argument(value):
                    if type(value) is int or type(value) is bool: return json.dumps(value)
                    if isinstance(value, list) and all(type(x) is int for x in value): return json.dumps(value)
                    raise ValueError('arguments must be int, bool or lists of integers')
                command = ['java', '-Xverify:all', '-cp', classpath, args.class_name, args.function]
                command += [argument(v) for v in values]
                return subprocess.run(command, timeout=args.timeout).returncode
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print('error: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
