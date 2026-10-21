"""Reference IR interpreter: JVM-style signed int32 and functional arrays."""
from copy import deepcopy


def int32(n):
    return (n + 2**31) % 2**32 - 2**31


def evaluate(operator, args):
    a = args[0]
    if len(args) == 1:
        return not a if operator == 'not' else int32(-a)
    b = args[1]
    if operator == '+': return int32(a + b)
    if operator == '-': return int32(a - b)
    if operator == '*': return int32(a * b)
    if operator == '/':
        if b == 0: raise ZeroDivisionError('integer division by zero')
        return int32((abs(a) // abs(b)) * (-1 if (a < 0) != (b < 0) else 1))
    if operator == '==': return a == b
    if operator == '!=': return a != b
    if operator == '<': return a < b
    if operator == '<=': return a <= b
    if operator == '>': return a > b
    if operator == '>=': return a >= b
    raise ValueError('unknown operator ' + operator)


class ExecutionLimit(RuntimeError):
    pass


class IRInterpreter:
    def __init__(self, program, step_limit=100000):
        self.functions = {f.name: f for f in program.functions}
        self.step_limit = step_limit

    def run(self, function, args=()):
        self.remaining = self.step_limit
        return self.call(function, deepcopy(list(args)))

    def call(self, name, args):
        if name == 'length': return len(args[0])
        f = self.functions[name]
        if len(args) != len(f.params): raise ValueError('wrong argument count for ' + name)
        def normalize(value, typ):
            if typ == 'int':
                if type(value) is not int: raise ValueError('expected int input')
                return int32(value)
            if typ == 'bool':
                if type(value) is not bool: raise ValueError('expected bool input')
                return value
            if not isinstance(value, list): raise ValueError('expected array input')
            return [normalize(x, typ[6:-1]) for x in value]
        env = {p: normalize(a, f.values[p]['type']) for p, a in zip(f.params, args)}
        labels = {i.target: n for n, i in enumerate(f.instructions) if i.op == 'label'}
        pc = 0
        while pc < len(f.instructions):
            self.remaining -= 1
            if self.remaining < 0: raise ExecutionLimit('IR instruction limit exceeded')
            i = f.instructions[pc]
            values = [int32(a.value) if a.kind == 'const' and a.type == 'int' else
                      a.value if a.kind == 'const' else env[a.value] for a in i.args]
            if i.op == 'return': return values[0]
            if i.op == 'goto': pc = labels[i.target]; continue
            if i.op == 'cond':
                target = i.target if values[0] else i.otherwise
                pc = labels[target] if target is not None else pc + 1
                continue
            if i.op in ('assert', 'assume'):
                if not values[0]: raise AssertionError(i.op + ' failed')
            elif i.op == 'copy': env[i.dest] = values[0]
            elif i.op in ('binop', 'unop'): env[i.dest] = evaluate(i.operator, values)
            elif i.op == 'call': env[i.dest] = self.call(i.callee, values)
            elif i.op in ('array_get', 'array_set'):
                base, index = values[:2]
                if index < 0 or index >= len(base): raise IndexError('array index out of bounds')
                if i.op == 'array_get': env[i.dest] = base[index]
                else:
                    updated = list(base)
                    updated[index] = values[2]
                    env[i.dest] = updated
            elif i.op != 'label': raise ValueError('unknown instruction ' + i.op)
            pc += 1
        raise RuntimeError('function ended without return')
