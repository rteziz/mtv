"""Lower the successfully annotated HW3 AST without parsing source again."""
from .model import Operand, Instruction, Function, Program, const


class Lowerer:
    def __init__(self):
        self.label_id = 0

    def label(self):
        self.label_id += 1
        return 'L%d' % self.label_id

    def emit(self, op, node=None, **fields):
        self.code.append(Instruction(op, span=node.get('span') if node else None, **fields))

    def value(self, name, typ, kind='var'):
        self.values[name] = {'type': typ, 'kind': kind}
        return Operand(kind, name, typ)

    def temp(self, typ):
        self.temp_id += 1
        return self.value('t%d' % self.temp_id, typ, 'temp')

    def declare(self, name, typ):
        self.var_id += 1
        value = self.value('v%d_%s' % (self.var_id, name), typ)
        self.scopes[-1][name] = value
        return value

    def lookup(self, name):
        return next(scope[name] for scope in reversed(self.scopes) if name in scope)

    def expression(self, n):
        k, typ = n['type'], n['inferred_type']
        if k in ('Int', 'Bool'): return const(n['value'], typ)
        if k == 'Ident':
            if typ.startswith('func('):
                raise ValueError('first-class function values are not supported by IR')
            return self.lookup(n['name'])
        dest = self.temp(typ)
        if k == 'BinaryOp' and n['op'] in ('and', 'or'):
            left = self.expression(n['left'])
            rhs, shortcut, end = self.label(), self.label(), self.label()
            yes, no = (rhs, shortcut) if n['op'] == 'and' else (shortcut, rhs)
            self.emit('cond', n, args=[left], target=yes, otherwise=no)
            self.emit('label', target=shortcut)
            self.emit('copy', n, dest=dest.value, args=[const(n['op'] == 'or')])
            self.emit('goto', target=end)
            self.emit('label', target=rhs)
            self.emit('copy', n, dest=dest.value, args=[self.expression(n['right'])])
            self.emit('label', target=end)
        elif k == 'BinaryOp':
            self.emit('binop', n, dest=dest.value, operator=n['op'],
                      args=[self.expression(n['left']), self.expression(n['right'])])
        elif k == 'UnaryOp':
            self.emit('unop', n, dest=dest.value, operator=n['op'], args=[self.expression(n['operand'])])
        elif k == 'Call':
            self.emit('call', n, dest=dest.value, callee=n['name'], args=[self.expression(a) for a in n['args']])
        elif k in ('ArrayIndex', 'ArrayUpdate'):
            args = [self.expression(n['base']), self.expression(n['index'])]
            if k == 'ArrayUpdate': args.append(self.expression(n['value']))
            self.emit('array_get' if k == 'ArrayIndex' else 'array_set', n, dest=dest.value, args=args)
        else:
            raise ValueError('unsupported expression ' + k)
        return dest

    def block(self, n, nested=True):
        if nested: self.scopes.append({})
        for s in n['stmts']:
            k = s['type']
            if k == 'Block': self.block(s)
            elif k == 'VarDecl':
                value = self.expression(s['value'])
                dest = self.declare(s['name'], s['inferred_type'])
                self.emit('copy', s, dest=dest.value, args=[value])
            elif k == 'Assign':
                self.emit('copy', s, dest=self.lookup(s['target']['name']).value, args=[self.expression(s['value'])])
            elif k in ('Assert', 'Assume'):
                self.emit(k.lower(), s, args=[self.expression(s['expr'])])
            elif k == 'If':
                yes, no, end = self.label(), self.label(), self.label()
                self.emit('cond', s, args=[self.expression(s['cond'])], target=yes, otherwise=no)
                self.emit('label', target=yes)
                self.block(s['then'])
                self.emit('goto', target=end)
                self.emit('label', target=no)
                if s['else'] is not None: self.block(s['else'])
                self.emit('label', target=end)
            elif k == 'While':
                head, body, end = self.label(), self.label(), self.label()
                self.emit('label', target=head)
                for invariant in s['invariants']:
                    self.emit('assert', invariant, args=[self.expression(invariant)])
                self.emit('cond', s, args=[self.expression(s['cond'])], target=body, otherwise=end)
                self.emit('label', target=body)
                self.block(s['body'])
                self.emit('goto', target=head)
                self.emit('label', target=end)
            else: raise ValueError('unsupported statement ' + k)
        if nested: self.scopes.pop()

    def function(self, f):
        self.code, self.values, self.scopes = [], {}, [{}]
        self.temp_id = self.var_id = 0
        params = [self.declare(p['name'], p['annotation']).value for p in f['params']]
        result = self.declare(f['returns']['name'], f['returns']['annotation'])
        if f['requires'] is not None:
            self.emit('assert', f['requires'], args=[self.expression(f['requires'])])
        self.block(f['body'], nested=False)
        if f['ensures'] is not None:
            self.emit('assert', f['ensures'], args=[self.expression(f['ensures'])])
        self.emit('return', f, args=[result])
        return Function(f['name'], params, result.type, self.values, self.code)


def generate_ir(ast):
    """Requires an AST from HW3 with ok=True; rejects missing/error annotations."""
    expressions = {'Int', 'Bool', 'Ident', 'UnaryOp', 'BinaryOp', 'Call', 'ArrayIndex', 'ArrayUpdate', 'VarDecl'}
    def validate(n):
        if isinstance(n, dict):
            if n.get('type') == 'Error' or (n.get('type') in expressions and n.get('inferred_type') in (None, 'error')):
                raise ValueError('IR requires a successfully annotated HW3 AST')
            for child in n.values(): validate(child)
        elif isinstance(n, list):
            for child in n: validate(child)
    validate(ast)
    return Program([*map(Lowerer().function, ast['functions'])])
