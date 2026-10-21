"""Independent block-local constant, algebraic and dead-definition passes."""
from copy import deepcopy
from .model import Instruction, const
from .cfg import build_cfg, liveness
from .runtime import evaluate, int32

PASSES = {'const', 'algebraic', 'dce'}


def pure(i):
    # Calls, checks, division and array operations may have observable effects/traps.
    return i.op in ('copy', 'unop') or (i.op == 'binop' and i.operator != '/')


def copy_of(i, value):
    return Instruction('copy', dest=i.dest, args=[value], span=i.span)


def simplify(i):
    if i.op != 'binop': return i
    a, b = i.args
    def number(x, n): return x.kind == 'const' and x.type == 'int' and int32(x.value) == n
    if i.operator == '+' and number(a, 0): return copy_of(i, b)
    if i.operator in ('+', '-') and number(b, 0): return copy_of(i, a)
    if i.operator in ('*', '/') and number(b, 1): return copy_of(i, a)
    if i.operator == '*' and number(a, 1): return copy_of(i, b)
    if i.operator == '*' and (number(a, 0) or number(b, 0)): return copy_of(i, const(0))
    return i


def optimize(program, passes=()):
    enabled = set(passes)
    if enabled - PASSES: raise ValueError('unknown optimizations: ' + ', '.join(sorted(enabled - PASSES)))
    result = deepcopy(program)
    for f in result.functions:
        changed = True
        while changed and enabled:
            before = deepcopy(f.instructions)
            blocks = liveness(build_cfg(f))
            output = []
            for block in blocks:
                constants, code = {}, []
                for original in block.instructions:
                    i = deepcopy(original)
                    if 'const' in enabled:
                        i.args = [constants.get(a.value, a) if a.kind != 'const' else
                                  const(int32(a.value), 'int') if a.type == 'int' else a for a in i.args]
                        if i.op in ('binop', 'unop') and all(a.kind == 'const' for a in i.args):
                            try: i = copy_of(i, const(evaluate(i.operator, [a.value for a in i.args])))
                            except ZeroDivisionError: pass
                    if 'algebraic' in enabled: i = simplify(i)
                    if i.dest:
                        constants.pop(i.dest, None)
                        if i.op == 'copy' and i.args[0].kind == 'const': constants[i.dest] = i.args[0]
                    code.append(i)
                if 'dce' in enabled:
                    # Successor uses protect definitions needed outside this block.
                    live, kept = set(block.live_out), []
                    for i in reversed(code):
                        if i.dest and i.dest not in live and pure(i): continue
                        if i.dest: live.discard(i.dest)
                        live |= i.uses()
                        kept.append(i)
                    code = list(reversed(kept))
                output.extend(code)
            f.instructions = output
            changed = f.instructions != before
    return result
