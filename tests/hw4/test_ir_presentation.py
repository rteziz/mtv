"""Отдельная регрессия сквозного f(x) со слайдов 14–20 HW4.

Оригинал слайда:
    function f(x) returns r {
        let a = 2 * 3;
        let b = a * 1;
        r = x + a + b;
        if (x > 0) { return r; }
        return 0;
    }

Проверяем два входа: адаптацию под действующий синтаксис Funny (HW3 → IR)
и вручную заданный типизированный IR с двумя return, как на слайде.
Сравнение выделено в отдельную binop согласно контракту нашего IR.
7 → 3 — размер арифметического фрагмента; полный IR содержит 11 → 7 операций.
У функции f(x) результат x+12 только при x>0, иначе 0; арифметика — int32.
"""
import itertools
import json
import shutil
import subprocess
from pathlib import Path
import sys
import unittest

# Позволяет запускать тест отдельной командой из любой рабочей папки.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from funny_ir import (Function, Instruction, IRInterpreter, Operand, Program,
                      allocation, build_cfg, check_initialization,
                      compile_source, metrics, optimize, cfg_dot, interference_dot)
from funny_ir.model import const

PASSES = ('const', 'algebraic', 'dce')
COMBINATIONS = [combo for n in range(4)
                for combo in itertools.combinations(PASSES, n)]

# Ожидания заданы независимо от evaluate()/int32() интерпретатора.
# Отрицательные x и 0 отличают реальную программу слайда от ошибочной подписи
# «всегда x+12»; последние случаи проверяют переполнение знакового int32.
CASES = (
    (-2147483648, 0), (-100, 0), (-12, 0), (-1, 0), (0, 0),
    (1, 13), (5, 17), (100, 112),
    (2147483635, 2147483647),
    (2147483636, -2147483648),
    (2147483647, -2147483637),
)


def presentation_ir():
    """IR исходной программы слайда: 7 арифметических операций и два выхода."""
    values = {name: {'kind': 'var', 'type': 'int'}
              for name in ('x', 'a', 'b', 'r')}
    values.update({name: {'kind': 'temp', 'type': 'int'}
                   for name in ('t1', 't2', 't3', 't4')})
    values['t5'] = {'kind': 'temp', 'type': 'bool'}

    def operand(name):
        info = values[name]
        return Operand(info['kind'], name, info['type'])

    function = Function('f', ['x'], 'int', values, [
        # Арифметический фрагмент слайда 18: ровно 7 инструкций, 4 темпа.
        Instruction('binop', 't1', [const(2), const(3)], '*'),
        Instruction('copy', 'a', [operand('t1')]),
        Instruction('binop', 't2', [operand('a'), const(1)], '*'),
        Instruction('copy', 'b', [operand('t2')]),
        Instruction('binop', 't3', [operand('x'), operand('a')], '+'),
        Instruction('binop', 't4', [operand('t3'), operand('b')], '+'),
        Instruction('copy', 'r', [operand('t4')]),
        # Наш cond читает bool: сравнение нельзя подменять условием «x != 0».
        Instruction('binop', 't5', [operand('x'), const(0)], '>'),
        Instruction('cond', args=[operand('t5')], target='L1', otherwise='L2'),
        Instruction('label', target='L1'),
        Instruction('return', args=[operand('r')]),
        Instruction('label', target='L2'),
        Instruction('return', args=[const(0)]),
    ])
    return Program([function])


def arithmetic_metrics(program):
    """Метрики именно фрагмента слайда 18; общие метрики считаются отдельно."""
    function = program.functions[0]
    code = [i for i in function.instructions
            if i.op == 'copy' or (i.op == 'binop' and i.operator in ('+', '-', '*', '/'))]
    names = {name for i in code
             for name in i.uses() | ({i.dest} if i.dest else set())}
    return {'instructions': len(code),
            'temporaries': sum(function.values[n]['kind'] == 'temp' for n in names)}


class PresentationIRTests(unittest.TestCase):
    def test_source_through_hw3_and_ir_all_passes(self):
        """Вариант для текущего синтаксиса проходит весь фронтенд без assert."""
        source = (ROOT / 'examples/hw4/presentation.funny').read_text(encoding='utf-8')
        for passes in COMBINATIONS:
            result = compile_source(source, passes)
            self.assertTrue(result['ok'], result['diagnostics'])
            if not passes:
                self.assertEqual(result['before'].to_dict(), result['after'].to_dict())
            for x, expected in CASES:
                with self.subTest(passes=passes, x=x):
                    for version in ('before', 'after'):
                        self.assertEqual(IRInterpreter(result[version]).run('f', [x]), expected)

    def test_two_return_ir_execution_all_passes(self):
        """Точная схема двух return сохраняет обе ветви при любых флагах."""
        before = presentation_ir()
        check_initialization(before)
        snapshot = before.to_dict()
        for passes in COMBINATIONS:
            after = optimize(before, passes)
            for x, expected in CASES:
                with self.subTest(passes=passes, x=x):
                    self.assertEqual(IRInterpreter(before).run('f', [x]), expected)
                    self.assertEqual(IRInterpreter(after).run('f', [x]), expected)
        self.assertEqual(before.to_dict(), snapshot, 'Оптимизатор изменил исходный IR')

    def test_arithmetic_7_to_3_instructions_and_4_to_2_temps(self):
        """Воспроизводим числа слайда 18, не скрывая остальные инструкции IR."""
        before = presentation_ir()
        after = optimize(before, PASSES)
        self.assertEqual(arithmetic_metrics(before), {'instructions': 7, 'temporaries': 4})
        self.assertEqual(arithmetic_metrics(after), {'instructions': 3, 'temporaries': 2})
        self.assertEqual(metrics(before)['f'], {'instructions': 11, 'temporaries': 5})
        self.assertEqual(metrics(after)['f'], {'instructions': 7, 'temporaries': 3})
        self.assertEqual(
            [i.text() for i in after.functions[0].instructions[:3]],
            ['t3 = x + 6', 't4 = t3 + 6', 'r = t4'])

    def test_cfg_has_three_blocks_and_two_returns(self):
        """Вход ветвится к двум выходам, ни один return не имеет преемников."""
        for program in (presentation_ir(), optimize(presentation_ir(), PASSES)):
            blocks = build_cfg(program.functions[0])
            self.assertEqual(len(blocks), 3)
            self.assertEqual([b.successors for b in blocks], [['B1', 'B2'], [], []])
            self.assertTrue(all(b.reachable for b in blocks))
            self.assertEqual([b.instructions[-1].op for b in blocks], ['cond', 'return', 'return'])

    def test_liveness_two_colors_and_spill(self):
        """x жив до сравнения; r — до return; t5 добавляет конфликт с r."""
        function = optimize(presentation_ir(), PASSES).functions[0]
        analysis = allocation(function, registers=2)
        self.assertEqual(analysis['color_count'], 2)
        self.assertEqual(analysis['spills'], [])
        self.assertEqual(analysis['graph'], {
            'x': ['r', 't3', 't4'], 'r': ['t5', 'x'],
            't3': ['x'], 't4': ['x'], 't5': ['r'],
        })
        self.assertEqual(analysis['blocks'][0]['liveness'][:3], [
            {'live_in': ['x'], 'live_out': ['t3', 'x']},
            {'live_in': ['t3', 'x'], 'live_out': ['t4', 'x']},
            {'live_in': ['t4', 'x'], 'live_out': ['r', 'x']},
        ])
        for name, neighbors in analysis['graph'].items():
            for neighbor in neighbors:
                self.assertNotEqual(analysis['colors'][name], analysis['colors'][neighbor])
        limited = allocation(function, registers=1)
        self.assertTrue(limited['spills'])
        self.assertEqual(limited['spills'], sorted(n for n, c in limited['colors'].items() if c >= 1))


def save_demo_graphs(before, after, out_dir=None):
    """Сохраняем графы именно IR с двумя return; SVG/PNG рисует Graphviz."""
    out = Path(out_dir) if out_dir else ROOT / 'output/hw4/presentation_slide'
    out.mkdir(parents=True, exist_ok=True)
    renderer = shutil.which('dot')
    # Отдельная папка сохраняет различие между IR слайда и адаптацией исходника.
    for name, program in (('before', before), ('after', after)):
        analyses = {f.name: allocation(f, registers=2) for f in program.functions}
        (out / ('ir_' + name + '.txt')).write_text(program.text(), encoding='utf-8')
        (out / ('analysis_' + name + '.json')).write_text(
            json.dumps(analyses, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        for prefix, content in (('cfg', cfg_dot(program)),
                                ('igraph', interference_dot(analyses))):
            path = out / (prefix + '_' + name + '.dot')
            path.write_text(content, encoding='utf-8')
            # DOT сохраняется и без установленного Graphviz.
            if renderer:
                for extension in ('svg', 'png'):
                    subprocess.run([renderer, '-T' + extension, str(path),
                                    '-o', str(path.with_suffix('.' + extension))], check=True)
    return out.resolve()


def print_demo():
    """Показываем преподавателю исходник, оба IR и честные метрики подсчёта."""
    before = presentation_ir()
    after = optimize(before, PASSES)
    analysis = allocation(after.functions[0], registers=2)
    output = save_demo_graphs(before, after)
    print('F(X) FROM HW4 SLIDES: IR WITH TWO RETURNS')
    print('Original: f(x) = int32(x + 12) for x > 0, otherwise 0.\n')
    print('SOURCE FROM SLIDE:\n' + (ROOT / 'examples/hw4/presentation_original.txt').read_text(encoding='utf-8'))
    print('IR BEFORE:\n' + before.text())
    print('IR AFTER:\n' + after.text())
    print(json.dumps({
        'arithmetic_fragment': {'before': arithmetic_metrics(before), 'after': arithmetic_metrics(after)},
        'full_ir': {'before': metrics(before)['f'], 'after': metrics(after)['f']},
        'basic_blocks': len(analysis['blocks']),
        'colors': analysis['color_count'], 'spills_with_2_registers': analysis['spills'],
        'graph': analysis['graph'],
        'cases': [{'x': x, 'result': IRInterpreter(after).run('f', [x]), 'expected': expected}
                  for x, expected in CASES],
    }, ensure_ascii=False, indent=2))
    print('\nGRAPH FILES: ' + str(output))
    print('cfg_before / cfg_after / igraph_before / igraph_after (.dot; .svg and .png with Graphviz)')
    sys.stdout.flush()


if __name__ == '__main__':
    if '--demo' in sys.argv:
        sys.argv.remove('--demo')
        print_demo()
    unittest.main(verbosity=2)
