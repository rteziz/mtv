"""P09: explicit least fixed points on all four states (including s3)."""
import json
from pathlib import Path


def closure(graph, target, universal=False):
    current = set(target)
    steps = [sorted(current)]
    while True:
        following = current | {
            state for state, successors in graph.items()
            if (set(successors) <= current if universal else bool(set(successors) & current))
        }
        steps.append(sorted(following))
        if following == current:
            return steps
        current = following


def main():
    results = {}
    for fixed in (False, True):
        graph = {'s0': ['s1'], 's1': ['s2'] if fixed else ['s1', 's2'],
                 's2': ['s0'], 's3': ['s3']}
        reachable = {'s0'}
        while True:
            expanded = reachable | {v for s in reachable for v in graph[s]}
            if expanded == reachable:
                break
            reachable = expanded
        ef_ack = closure(graph, {'s2'})
        af_ack = closure(graph, {'s2'}, universal=True)
        ef_error = closure(graph, {'s3'})
        ag_safe = sorted(set(graph) - set(ef_error[-1]))
        assert ef_ack[-1] == ['s0', 's1', 's2']
        assert af_ack[-1] == (['s0', 's1', 's2'] if fixed else ['s2'])
        assert ag_safe == ['s0', 's1', 's2']
        results['fixed' if fixed else 'original'] = dict(
            graph=graph, reachable=sorted(reachable), EF_ack=ef_ack,
            AF_ack=af_ack, EF_error=ef_error, AG_not_error=ag_safe)
    path = Path(__file__).resolve().parents[1] / 'output/hw5/graph.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2))
    print('P09 fixed points checked:', path)


if __name__ == '__main__':
    main()
