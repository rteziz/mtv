"""Project AST -> HW4 TAC with explicit empty arrays and tuple operations."""
from funny_ir.lower import Lowerer
from funny_ir.model import Function, Program, const


class ProjectLowerer(Lowerer):
    def __init__(self, runtime_asserts=False):
        super().__init__()
        self.runtime_asserts = runtime_asserts

    def block(self, n, nested=True):
        for s in n['stmts']:
            k = s['type']
            if k == 'VarDecl':
                self.emit('copy', s, dest=self.lookup(s['name']).value, args=[self.expression(s['value'])])
            elif k == 'TupleAssign':
                value = self.expression(s['value'])
                for index, target in enumerate(s['targets']):
                    self.emit('tuple_get', s, dest=self.lookup(target['name']).value, args=[value, const(index)])
            elif k in ('Assert', 'Assume') and not self.runtime_asserts:
                continue
            elif k == 'While' and not self.runtime_asserts:
                super().block(dict(stmts=[dict(s, invariants=[])]), nested=False)
            else:
                super().block(dict(stmts=[s]), nested=False)

    def expression(self, n):
        if n['type'] == 'Quantifier':
            raise ValueError('quantified annotations need an SMT backend; runtime checking is not supported')
        return super().expression(n)

    def function(self, f):
        self.code, self.values, self.scopes = [], {}, [{}]
        self.temp_id = self.var_id = 0
        params = [self.declare(p['name'], p['annotation']).value for p in f['params']]
        if f['type'] == 'Predicate':
            self.emit('return', f, args=[self.expression(f['expr'])])
        else:
            results = [self.declare(r['name'], r['annotation']) for r in f['returns']]
            for name, typ in f['locals'].items(): self.declare(name, typ)
            for name, value in list(self.scopes[0].items()):
                if value.value not in params and value.type == 'array<int>':
                    self.emit('empty_array', f, dest=value.value)
            if self.runtime_asserts and f['requires'] is not None:
                self.emit('assert', f['requires'], args=[self.expression(f['requires'])])
            self.block(f['body'], nested=False)
            if self.runtime_asserts and f['ensures'] is not None:
                self.emit('assert', f['ensures'], args=[self.expression(f['ensures'])])
            if len(results) == 1:
                value = results[0]
            else:
                value = self.temp(f['return_type'])
                self.emit('tuple', f, dest=value.value, args=results)
            self.emit('return', f, args=[value])
        return Function(f['name'], params, f['return_type'], self.values, self.code)


def generate_ir(ast, runtime_asserts=False):
    lowerer = ProjectLowerer(runtime_asserts)
    return Program([lowerer.function(f) for f in ast['functions']])
