"""CLI for the Funny frontend and HW4 middle-end (standard library only)."""
import argparse
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent


def dump(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Funny T1: frontend, IR and JVM')
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('parse', 'semantic', 'ir'):
        p = sub.add_parser(name)
        p.add_argument('file', help='source path or - for stdin')
        if name == 'parse': p.add_argument('--semantic', action='store_true')
        if name == 'ir':
            p.add_argument('--opt', default='', help='comma-separated const,algebraic,dce; default: disabled')
            p.add_argument('--format', choices=['text', 'json'], default='text')
            p.add_argument('--dump-ir', action='store_true')
            p.add_argument('--dump-ir-opt', action='store_true')
            p.add_argument('--cfg-dot')
            p.add_argument('--igraph-dot')
            p.add_argument('--out-dir', help='save IR, JSON, metrics and DOT artifacts')
            p.add_argument('--registers', type=int, help='register budget for spill reporting')
            p.add_argument('--run', metavar='FUNCTION', help='execute IR function')
            p.add_argument('--args', default='[]', help='JSON array of function arguments')
            p.add_argument('--verify', action='store_true', help='compare execution before/after (requires --run)')
    for name in ('test-ir', 'test-parser', 'test-semantic', 'test-panic', 'test', 'all'):
        sub.add_parser(name)
    for name in ('build', 'export', 'tokenize'):
        p = sub.add_parser(name)
        p.add_argument('--hw2', action='store_true')
        if name == 'tokenize': p.add_argument('file')
        if name == 'export': p.add_argument('--out-dir')
    args = parser.parse_args(argv)
    if args.command.startswith('test') or args.command == 'all':
        if args.command == 'test-panic':
            from funny_parser.panic_demo import run
            return 0 if run((ROOT / 'tests/hw2/fixtures/neg_unclosed_params.funny').read_text()) else 1
        if args.command == 'test':
            from funny_lexer.build import build_lexer_automaton
            from funny_lexer.tests_runner import load_test_cases, run_test_cases, print_report
            built = build_lexer_automaton()
            ok = True
            for dfa in (built.dfa, built.min_dfa):
                results, passed, total = run_test_cases(dfa, load_test_cases(ROOT / 'tests/hw1/cases.json'))
                print_report(results, passed, total)
                ok &= passed == total
            return 0 if ok else 1
        from tests.suites import load_hw_tests
        suite = load_hw_tests(args.command)
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    try:
        if args.command in ('build', 'export', 'tokenize'):
            from funny_lexer.build import build_lexer_automaton
            from funny_lexer.export import export_json, export_csv
            from funny_parser.lexer import HW2_TOKEN_SPECS
            built = build_lexer_automaton(token_specs=HW2_TOKEN_SPECS if args.hw2 else None)
            if args.command == 'build':
                dump({'nfa': built.nfa_state_count, 'dfa': built.dfa_state_count, 'min_dfa': built.min_dfa_state_count})
            elif args.command == 'export':
                out = Path(args.out_dir or ('out/hw2' if args.hw2 else 'out'))
                out.mkdir(parents=True, exist_ok=True)
                for name, dfa in [('dfa_full', built.dfa), ('dfa_min', built.min_dfa)]:
                    export_json(dfa, out / (name + '.json')); export_csv(dfa, out / (name + '.csv'))
            else:
                from funny_lexer.tokenizer import tokenize
                source = sys.stdin.read() if args.file == '-' else Path(args.file).read_text(encoding='utf-8')
                tokens, errors = tokenize(built.min_dfa, source)
                dump({'tokens': [t.to_tuple() for t in tokens], 'errors': errors})
                return int(bool(errors))
            return 0
        source = sys.stdin.read() if args.file == '-' else Path(args.file).read_text(encoding='utf-8')
        if args.command != 'ir':
            from funny_parser import parse
            from funny_semantic import analyze
            result = (analyze if args.command == 'semantic' or args.semantic else parse)(source)
            dump(result)
        else:
            from funny_ir import compile_source, cfg_dot, interference_dot, IRInterpreter
            if args.registers is not None and args.registers < 1: parser.error('--registers must be positive')
            if args.verify and not args.run: parser.error('--verify requires --run FUNCTION')
            enabled = [p.strip() for p in args.opt.split(',') if p.strip()]
            from funny_ir.optimize import PASSES
            if set(enabled) - PASSES: parser.error('unknown optimization: ' + args.opt)
            result = compile_source(source, enabled, args.registers)
            if result['ok']:
                before, after = result['before'], result['after']
                payload = dict(result, before=before.to_dict(), after=after.to_dict())
                if args.run:
                    inputs = json.loads(args.args)
                    if not isinstance(inputs, list): raise ValueError('--args must be a JSON array')
                    value = IRInterpreter(after).run(args.run, inputs)
                    payload['execution'] = {'function': args.run, 'args': inputs, 'result': value}
                    if args.verify:
                        original = IRInterpreter(before).run(args.run, inputs)
                        if original != value: raise ValueError('execution mismatch before/after')
                        payload['execution']['verified'] = True
                files = {'ir_before.txt': before.text(), 'ir_after.txt': after.text(),
                         'ir_before.json': json.dumps(before.to_dict(), ensure_ascii=False, indent=2) + '\n',
                         'ir_after.json': json.dumps(after.to_dict(), ensure_ascii=False, indent=2) + '\n',
                         'analysis.json': json.dumps(result['analysis'], ensure_ascii=False, indent=2) + '\n',
                         'metrics.json': json.dumps(result['metrics'], indent=2) + '\n',
                         'cfg.dot': cfg_dot(after), 'igraph.dot': interference_dot(result['analysis'])}
                if args.out_dir:
                    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
                    for name, content in files.items(): (out / name).write_text(content, encoding='utf-8')
                for path, content in [(args.cfg_dot, files['cfg.dot']), (args.igraph_dot, files['igraph.dot'])]:
                    if path:
                        target = Path(path); target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(content, encoding='utf-8')
                if args.format == 'json': dump(payload)
                else:
                    if args.dump_ir or not args.dump_ir_opt: print('IR before:\n' + before.text())
                    if args.dump_ir_opt or not args.dump_ir: print('IR after:\n' + after.text())
                    print('Metrics:'); dump(result['metrics'])
                    if 'execution' in payload: dump(payload['execution'])
            else: dump(result)
        for d in result['diagnostics']:
            p = d['position']
            print('error: %s at %d:%d' % (d['message'], p['line'], p['col']), file=sys.stderr)
        return 0 if result['ok'] else 1
    except OSError as error:
        print(str(error), file=sys.stderr); return 2
    except (ValueError, KeyError, ZeroDivisionError, IndexError, AssertionError, RuntimeError, RecursionError) as error:
        print('error: %s' % error, file=sys.stderr); return 1


if __name__ == '__main__':
    sys.exit(main())
