"""Compute FIRST/FOLLOW and LL(1) prediction-set conflicts for grammar.txt."""

def analyze(path):
    rules = {}
    for line in path.read_text().splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        lhs, rhs = line.split('->')
        rules[lhs.strip()] = [p.strip().split() for p in rhs.split('|')]
    first = {name: set() for name in rules}

    def sequence(symbols):
        result = set()
        for symbol in symbols:
            values = first[symbol] if symbol in rules else {symbol}
            result.update(values - {'EPS'})
            if 'EPS' not in values:
                return result
        result.add('EPS')
        return result

    changed = True
    while changed:
        changed = False
        for name, productions in rules.items():
            old = set(first[name])
            for production in productions:
                first[name].update(sequence(production))
            changed |= first[name] != old
    follow = {name: set() for name in rules}
    follow['program'].add('$')
    changed = True
    while changed:
        changed = False
        for name, productions in rules.items():
            for production in productions:
                for index, symbol in enumerate(production):
                    if symbol not in rules:
                        continue
                    old = set(follow[symbol])
                    tail = sequence(production[index + 1:])
                    follow[symbol].update(tail - {'EPS'})
                    if 'EPS' in tail:
                        follow[symbol].update(follow[name])
                    changed |= follow[symbol] != old
    conflicts = []
    for name, productions in rules.items():
        seen = set()
        for production in productions:
            prediction = sequence(production)
            if 'EPS' in prediction:
                prediction = (prediction - {'EPS'}) | follow[name]
            for symbol in seen & prediction:
                conflicts.append((name, symbol))
            seen.update(prediction)
    return {'first': first, 'follow': follow, 'conflicts': conflicts}


if __name__ == '__main__':
    from pathlib import Path
    import json
    import sys
    result = analyze(Path(__file__).resolve().parents[2] / 'grammar.txt')
    print(json.dumps(result, default=sorted, indent=2))
    sys.exit(bool(result['conflicts']))
