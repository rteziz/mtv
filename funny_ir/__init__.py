"""HW4 public API: source -> annotated AST -> IR -> optimization -> allocation."""
from .model import Operand, Instruction, Function, Program
from .lower import generate_ir
from .optimize import optimize
from .cfg import build_cfg, liveness, allocation, cfg_dot, interference_dot
from .runtime import IRInterpreter


def metrics(program):
    return {f.name: {'instructions': sum(i.op != 'label' for i in f.instructions),
                     'temporaries': len({n for i in f.instructions for n in i.uses() | ({i.dest} if i.dest else set())
                                         if f.values[n]['kind'] == 'temp'})}
            for f in program.functions}


def check_initialization(program):
    """HW3 does not check definite assignment. Reject undefined IR reads here."""
    for f in program.functions:
        blocks = build_cfg(f)
        reachable = [b for b in blocks if b.reachable]
        universe = set(f.values)
        incoming = {b.name: set(universe) for b in reachable}
        outgoing = {b.name: set(universe) for b in reachable}
        changed = True
        while changed:
            changed = False
            for b in reachable:
                preds = [outgoing[p] for p in b.predecessors if p in outgoing]
                ins = set.intersection(*preds) if preds else set(f.params)
                if b is blocks[0]: ins &= set(f.params)
                outs = ins | {i.dest for i in b.instructions if i.dest}
                if (ins, outs) != (incoming[b.name], outgoing[b.name]):
                    incoming[b.name], outgoing[b.name] = ins, outs
                    changed = True
        for b in reachable:
            assigned = set(incoming[b.name])
            for i in b.instructions:
                missing = i.uses() - assigned
                if missing: raise ValueError('possibly uninitialized values in %s: %s' % (f.name, ', '.join(sorted(missing))))
                if i.dest: assigned.add(i.dest)


def compile_source(source, passes=(), registers=None):
    from funny_semantic import analyze
    result = analyze(source)
    if not result['ok']:
        return {'ok': False, 'diagnostics': result['diagnostics']}
    try:
        before = generate_ir(result['ast'])
        check_initialization(before)
        after = optimize(before, passes)
    except ValueError as error:
        return {'ok': False, 'diagnostics': [{'phase': 'ir', 'message': str(error),
                                             'position': result['ast']['span']['start']}]}
    analyses = {f.name: allocation(f, registers) for f in after.functions}
    return {'ok': True, 'diagnostics': [], 'before': before, 'after': after,
            'analysis': analyses, 'metrics': {'before': metrics(before), 'after': metrics(after),
                'colors': {n: a['color_count'] for n, a in analyses.items()},
                'spills': {n: len(a['spills']) for n, a in analyses.items()}}}
