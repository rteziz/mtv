"""Basic blocks, fixed-point liveness, interference, deterministic coloring."""
from dataclasses import dataclass, field
from itertools import combinations
import json


@dataclass
class Block:
    name: str
    instructions: list
    successors: list = field(default_factory=list)
    predecessors: list = field(default_factory=list)
    live_in: set = field(default_factory=set)
    live_out: set = field(default_factory=set)
    reachable: bool = False


def build_cfg(function):
    code = function.instructions
    if not code: return []
    labels = {i.target: n for n, i in enumerate(code) if i.op == 'label'}
    leaders = {0}
    for n, i in enumerate(code):
        if i.op == 'label': leaders.add(n)
        if i.op in ('cond', 'goto', 'return') and n + 1 < len(code): leaders.add(n + 1)
        for target in (i.target, i.otherwise) if i.op in ('cond', 'goto') else ():
            if target is not None: leaders.add(labels[target])
    starts = sorted(leaders)
    blocks = [Block('B%d' % n, code[a:b]) for n, (a, b) in enumerate(zip(starts, starts[1:] + [len(code)]))]
    targets = {i.target: b.name for b in blocks for i in b.instructions if i.op == 'label'}
    by_name = {b.name: b for b in blocks}
    for n, b in enumerate(blocks):
        last = b.instructions[-1]
        if last.op in ('cond', 'goto'):
            successors = {targets[t] for t in (last.target, last.otherwise) if t is not None}
            if last.op == 'cond' and last.otherwise is None and n + 1 < len(blocks):
                successors.add(blocks[n + 1].name)
            b.successors = sorted(successors)
        elif last.op != 'return' and n + 1 < len(blocks): b.successors = [blocks[n + 1].name]
        for s in b.successors: by_name[s].predecessors.append(b.name)
    pending = [blocks[0].name]
    while pending:
        b = by_name[pending.pop()]
        if not b.reachable:
            b.reachable = True
            pending.extend(b.successors)
    return blocks


def liveness(blocks):
    by_name = {b.name: b for b in blocks}
    use, defs = {}, {}
    for b in blocks:
        u, d = set(), set()
        for i in b.instructions:
            u |= i.uses() - d
            if i.dest: d.add(i.dest)
        use[b.name], defs[b.name] = u, d
        b.live_in, b.live_out = set(), set()
    changed = True
    while changed:
        changed = False
        for b in reversed(blocks):
            out = set().union(*(by_name[s].live_in for s in b.successors))
            inside = use[b.name] | (out - defs[b.name])
            if (inside, out) != (b.live_in, b.live_out):
                b.live_in, b.live_out = inside, out
                changed = True
    return blocks


def allocation(function, registers=None):
    blocks = liveness(build_cfg(function))
    names = set(function.params) | {a for i in function.instructions for a in i.uses()} | {i.dest for i in function.instructions if i.dest}
    graph = {name: set() for name in sorted(names)}
    def clique(names):
        for a, b in combinations(sorted(names), 2):
            graph[a].add(b); graph[b].add(a)
    points = {}
    for b in blocks:
        live = set(b.live_out)
        points[b.name] = []
        for i in reversed(b.instructions):
            out = set(live)
            clique(out)
            if i.dest:
                for other in out - {i.dest}:
                    graph[i.dest].add(other); graph[other].add(i.dest)
                live.discard(i.dest)
            live |= i.uses()
            clique(live)
            points[b.name].append({'live_in': sorted(live), 'live_out': sorted(out)})
        points[b.name].reverse()
    colors = {}
    for name in sorted(graph, key=lambda n: (-len(graph[n]), n)):
        used = {colors[n] for n in graph[name] if n in colors}
        color = 0
        while color in used: color += 1
        colors[name] = color
    return {'blocks': [{'name': b.name, 'successors': b.successors, 'predecessors': b.predecessors,
                        'reachable': b.reachable, 'instructions': [i.text() for i in b.instructions],
                        'live_in': sorted(b.live_in), 'live_out': sorted(b.live_out),
                        'liveness': points[b.name]} for b in blocks],
            'graph': {n: sorted(adj) for n, adj in graph.items()}, 'colors': colors,
            'color_count': max(colors.values(), default=-1) + 1,
            'spills': sorted(n for n, c in colors.items() if registers is not None and c >= registers)}


def cfg_dot(program):
    lines = ['digraph CFG {', 'node [shape=box];']
    for f in program.functions:
        for b in build_cfg(f):
            label = b.name + '\n' + '\n'.join(i.text() for i in b.instructions)
            lines.append('%s [label=%s];' % (json.dumps(f.name + '_' + b.name), json.dumps(label)))
            for s in b.successors:
                lines.append('%s -> %s;' % (json.dumps(f.name + '_' + b.name), json.dumps(f.name + '_' + s)))
    return '\n'.join(lines + ['}']) + '\n'


def interference_dot(analyses):
    lines = ['graph Interference {']
    for fn, data in analyses.items():
        for n, adjacent in data['graph'].items():
            key = json.dumps(fn + ':' + n)
            lines.append('%s [label=%s];' % (key, json.dumps('%s:%s (c%d)' % (fn, n, data['colors'][n]))))
            for other in adjacent:
                if n < other: lines.append('%s -- %s;' % (key, json.dumps(fn + ':' + other)))
    return '\n'.join(lines + ['}']) + '\n'
