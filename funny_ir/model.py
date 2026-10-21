"""Version 1 typed, non-SSA three-address IR. JSON is the backend contract."""
from dataclasses import dataclass, field, asdict
import json


@dataclass(frozen=True)
class Operand:
    kind: str
    value: object
    type: str


def const(value, typ=None):
    typ = typ or ('bool' if type(value) is bool else 'int')
    if typ == 'int': value = (value + 2**31) % 2**32 - 2**31
    return Operand('const', value, typ)


@dataclass
class Instruction:
    op: str
    dest: str = None
    args: list = field(default_factory=list)
    operator: str = None
    target: str = None
    otherwise: str = None
    callee: str = None
    span: dict = None

    def uses(self):
        return {a.value for a in self.args if a.kind != 'const'}

    def text(self):
        a = [json.dumps(x.value) if x.kind == 'const' else x.value for x in self.args]
        prefix = self.dest + ' = ' if self.dest else ''
        if self.op == 'label': return self.target + ':'
        if self.op == 'goto': return 'goto ' + self.target
        if self.op == 'cond': return 'if %s goto %s else %s' % (a[0], self.target, self.otherwise)
        if self.op == 'copy': return prefix + a[0]
        if self.op == 'binop': return prefix + (' %s ' % self.operator).join(a)
        if self.op == 'unop': return prefix + self.operator + ' ' + a[0]
        if self.op == 'call': return prefix + 'call %s(%s)' % (self.callee, ', '.join(a))
        return prefix + self.op + ' ' + ', '.join(a)


@dataclass
class Function:
    name: str
    params: list
    return_type: str
    values: dict
    instructions: list


@dataclass
class Program:
    functions: list
    version: int = 1

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        if data.get('version') != 1:
            raise ValueError('unsupported IR version')
        functions = []
        for f in data['functions']:
            instructions = []
            for raw in f['instructions']:
                row = dict(raw)
                row['args'] = [Operand(**a) for a in row['args']]
                instructions.append(Instruction(**row))
            functions.append(Function(f['name'], f['params'], f['return_type'], f['values'], instructions))
        return cls(functions)

    def text(self):
        return '\n\n'.join('function %s(%s) -> %s\n%s' % (
            f.name, ', '.join(f.params), f.return_type,
            '\n'.join(('' if i.op == 'label' else '  ') + i.text() for i in f.instructions))
            for f in self.functions) + '\n'
