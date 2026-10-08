"""Standalone T0 CLI: tokens, AST and inferred types; no IR/JVM dependency."""
import argparse
import json
from pathlib import Path
import sys
import unittest

from funny_project.frontend import ProjectLexer, parse, analyze

ROOT = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description='Funny T0: lexer, AST, type inference')
    parser.add_argument('command', choices=('tokens', 'ast', 'types', 'test'))
    parser.add_argument('file', nargs='?', help='source file or - for stdin')
    args = parser.parse_args(argv)
    if args.command == 'test':
        suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests/t0'), top_level_dir=str(ROOT))
        return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1
    if not args.file: parser.error('source file is required')
    try:
        source = sys.stdin.read() if args.file == '-' else Path(args.file).read_text(encoding='utf-8')
    except OSError as error:
        print(str(error), file=sys.stderr)
        return 2
    if args.command == 'tokens':
        lexer = ProjectLexer(source)
        result = dict(ok=not lexer.diagnostics, diagnostics=lexer.diagnostics,
                      tokens=[dict(kind=t.kind, lexeme=t.lexeme,
                                   position=lexer.source.position(t.start)) for t in lexer.tokens])
    else:
        result = (parse if args.command == 'ast' else analyze)(source)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    for d in result['diagnostics']:
        print('%s:%s:%s: %s' % (args.file, d['position']['line'], d['position']['col'], d['message']), file=sys.stderr)
    return 0 if result['ok'] else 1


if __name__ == '__main__': raise SystemExit(main())
