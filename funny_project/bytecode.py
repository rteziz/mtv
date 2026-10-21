"""Small JVM class-file emitter (no Java source translation of Funny).

Class-file version 49 uses JVM type-inference verification, avoiding fabricated
StackMapTable entries. Java 8+ accepts this format. All jumps use goto_w; a
conditional jump is an inverted short branch over a goto_w.
"""
import re
import struct


def u2(n): return struct.pack('>H', n)
def u4(n): return struct.pack('>I', n)


def descriptor(typ):
    if typ == 'int': return 'I'
    if typ == 'bool': return 'Z'
    if typ == 'array<int>': return 'LImmutableIntArray;'
    if typ.startswith('tuple<'): return '[I'
    raise ValueError('unsupported JVM type ' + typ)


def method_descriptor(f):
    return '(' + ''.join(descriptor(f.values[p]['type']) for p in f.params) + ')' + descriptor(f.return_type)


class Pool:
    def __init__(self):
        self.items, self.indices = [], {}

    def add(self, key, data):
        if key not in self.indices:
            if len(self.items) >= 65534: raise ValueError('JVM constant pool limit exceeded')
            self.items.append(data)
            self.indices[key] = len(self.items)
        return self.indices[key]

    def utf(self, s):
        # Names/descriptors and generated diagnostic strings are ASCII.
        raw = s.encode('ascii')
        if len(raw) > 65535: raise ValueError('JVM UTF constant too long')
        return self.add(('utf', s), b'\x01' + u2(len(raw)) + raw)

    def cls(self, s): return self.add(('class', s), b'\x07' + u2(self.utf(s)))
    def string(self, s): return self.add(('string', s), b'\x08' + u2(self.utf(s)))
    def integer(self, n): return self.add(('int', n), b'\x03' + struct.pack('>i', n))

    def method(self, owner, name, desc):
        owner_id = self.cls(owner)
        nt = self.add(('nt', name, desc), b'\x0c' + u2(self.utf(name)) + u2(self.utf(desc)))
        return self.add(('method', owner, name, desc), b'\x0a' + u2(owner_id) + u2(nt))


INVERSE = {0x99: 0x9a, 0x9a: 0x99, 0x9f: 0xa0, 0xa0: 0x9f,
           0xa1: 0xa2, 0xa2: 0xa1, 0xa3: 0xa4, 0xa4: 0xa3}


class Code:
    def __init__(self, pool):
        self.pool, self.data, self.labels, self.fixups = pool, bytearray(), {}, []
        self.serial = 0

    def emit(self, *bytes_): self.data.extend(bytes_)

    def label(self, name):
        if name in self.labels: raise ValueError('duplicate JVM label ' + name)
        self.labels[name] = len(self.data)

    def fresh(self):
        self.serial += 1
        return '$jvm%d' % self.serial

    def jump(self, target, condition=None):
        if condition is not None: self.emit(INVERSE[condition], 0, 8)
        offset = len(self.data)
        self.emit(0xc8, 0, 0, 0, 0)
        self.fixups.append((offset, target))

    def integer(self, n):
        n = (n + 2**31) % 2**32 - 2**31
        if -1 <= n <= 5: self.emit(0x03 + n)
        elif -128 <= n <= 127: self.emit(0x10, n & 255)
        elif -32768 <= n <= 32767: self.emit(0x11, *struct.pack('>h', n))
        else: self.emit(0x13, *u2(self.pool.integer(n)))

    def local(self, slot, typ, store=False):
        reference = descriptor(typ).startswith(('L', '['))
        opcode = (0x3a if reference else 0x36) if store else (0x19 if reference else 0x15)
        if slot <= 255: self.emit(opcode, slot)
        else: self.emit(0xc4, opcode, *u2(slot))

    def invoke(self, owner, name, desc, opcode=0xb8):
        self.emit(opcode, *u2(self.pool.method(owner, name, desc)))

    def finish(self):
        for offset, target in self.fixups:
            if target not in self.labels: raise ValueError('missing JVM label ' + target)
            self.data[offset + 1:offset + 5] = struct.pack('>i', self.labels[target] - offset)
        if not 0 < len(self.data) < 65536: raise ValueError('JVM method code exceeds 65535 bytes')
        return bytes(self.data)


def compile_method(f, owner, pool, signatures):
    if len(f.params) > 255: raise ValueError('JVM permits at most 255 parameter slots')
    names = f.params + [name for name in f.values if name not in f.params]
    slots = {name: index for index, name in enumerate(names)}
    if len(slots) > 65535: raise ValueError('JVM local variable limit exceeded')
    c = Code(pool)

    def load(a):
        if a.kind == 'const': c.integer(int(a.value))
        else: c.local(slots[a.value], a.type)

    for i in f.instructions:
        op = i.op
        if op == 'label':
            c.label(i.target)
            continue
        if op == 'goto':
            c.jump(i.target)
            continue
        if op == 'cond':
            load(i.args[0]); c.jump(i.target, 0x9a)
            if i.otherwise: c.jump(i.otherwise)
            continue
        if op == 'copy': load(i.args[0])
        elif op == 'empty_array':
            c.integer(0); c.emit(0xbc, 10)
            c.invoke('ImmutableIntArray', 'of', '([I)LImmutableIntArray;')
        elif op == 'tuple':
            c.integer(len(i.args)); c.emit(0xbc, 10)
            for index, arg in enumerate(i.args):
                c.emit(0x59); c.integer(index); load(arg); c.emit(0x4f)
        elif op == 'tuple_get':
            for a in i.args: load(a)
            c.emit(0x2e)
        elif op in ('array_get', 'array_set'):
            for a in i.args: load(a)
            c.invoke('ImmutableIntArray', 'get' if op == 'array_get' else 'with',
                     '(I)I' if op == 'array_get' else '(II)LImmutableIntArray;', 0xb6)
        elif op == 'unop':
            load(i.args[0])
            if i.operator == '-': c.emit(0x74)
            else: c.integer(1); c.emit(0x82)
        elif op == 'binop':
            for a in i.args: load(a)
            if i.operator in ('+', '-', '*', '/'):
                c.emit({'+': 0x60, '-': 0x64, '*': 0x68, '/': 0x6c}[i.operator])
            elif i.args[0].type == 'array<int>':
                c.invoke('FunnySupport', 'arrayEquals', '(LImmutableIntArray;LImmutableIntArray;)Z')
                if i.operator == '!=': c.integer(1); c.emit(0x82)
            else:
                yes, end = c.fresh(), c.fresh()
                c.jump(yes, {'==': 0x9f, '!=': 0xa0, '<': 0xa1, '>=': 0xa2, '>': 0xa3, '<=': 0xa4}[i.operator])
                c.integer(0); c.jump(end); c.label(yes); c.integer(1); c.label(end)
        elif op == 'call':
            for a in i.args: load(a)
            if i.callee == 'length': c.invoke('ImmutableIntArray', 'length', '()I', 0xb6)
            else: c.invoke(owner, i.callee, signatures[i.callee])
        elif op in ('assert', 'assume'):
            load(i.args[0])
            success = c.fresh()
            c.jump(success, 0x9a)
            c.emit(0xbb, *u2(pool.cls('java/lang/AssertionError')), 0x59)
            pos = (i.span or {}).get('start', {})
            message = '%s failed in %s at %s:%s' % (op, f.name, pos.get('line', '?'), pos.get('col', '?'))
            c.emit(0x13, *u2(pool.string(message)))
            c.invoke('java/lang/AssertionError', '<init>', '(Ljava/lang/Object;)V', 0xb7)
            c.emit(0xbf); c.label(success)
            continue
        elif op == 'return':
            load(i.args[0])
            c.emit(0xb0 if descriptor(f.return_type).startswith(('L', '[')) else 0xac)
            continue
        else: raise ValueError('unsupported JVM instruction ' + op)
        if i.dest: c.local(slots[i.dest], f.values[i.dest]['type'], store=True)
    # A conservative bound: no IR instruction needs more than 255 call arguments
    # or four tuple-construction operands; locals all occupy one JVM slot.
    return c.finish(), 260, len(slots)


def emit_class(program, name):
    if not re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]*', name):
        raise ValueError('class name must be an unqualified ASCII JVM identifier')
    if name in ('ImmutableIntArray', 'FunnySupport', 'FunnyRunner'):
        raise ValueError('class name conflicts with the runtime')
    pool = Pool()
    this, parent = pool.cls(name), pool.cls('java/lang/Object')
    code_name = pool.utf('Code')
    signatures = {f.name: method_descriptor(f) for f in program.functions}
    methods = []

    def method(method_name, desc, code, stack, locals_):
        payload = u2(stack) + u2(locals_) + u4(len(code)) + code + u2(0) + u2(0)
        methods.append(u2(0x0009) + u2(pool.utf(method_name)) + u2(pool.utf(desc)) + u2(1)
                       + u2(code_name) + u4(len(payload)) + payload)

    for f in program.functions:
        method(f.name, signatures[f.name], *compile_method(f, name, pool, signatures))
    bridge = Code(pool)
    bridge.emit(0x13, *u2(pool.string(name)), 0x2a)
    bridge.invoke('FunnyRunner', 'launch', '(Ljava/lang/String;[Ljava/lang/String;)V')
    bridge.emit(0xb1)
    method('main', '([Ljava/lang/String;)V', bridge.finish(), 2, 1)
    if len(methods) > 65535: raise ValueError('JVM method count limit exceeded')
    return (b'\xca\xfe\xba\xbe' + u2(0) + u2(49) + u2(len(pool.items) + 1)
            + b''.join(pool.items) + u2(0x0031) + u2(this) + u2(parent)
            + u2(0) + u2(0) + u2(len(methods)) + b''.join(methods) + u2(0))
