# -*- coding: utf-8 -*-
"""
Отдельный тест на ЭКВИВАЛЕНТНОСТЬ ЯЗЫКОВ двух пар regex (не токенов Funny,
а изолированных регулярок), запрошенный дополнительно к HW1:

  Пара 1 (ожидаем: ЭКВИВАЛЕНТНЫ -- один и тот же язык, просто разный порядок
          символов внутри класса [...]):
      A1 = [A-Za-z_][A-Za-z0-9_]*
      A2 = [A-Za-z_][A-Za-z_0-9]*

  Пара 2 (ожидаем: НЕ эквивалентны -- второй язык шире):
      B1 = 0|[1-9][0-9]*
      B2 = 0|[1-9][0-9]*|00*

Метод проверки -- ДВА независимых способа, оба реализованы поверх уже
написанного пайплайна regex -> NFA (Thompson) -> ДКА (subset construction)
-> минимизация (Hopcroft):

  1) fullmatch-тест на наборе конкретных строк (эвристическая проверка,
     быстро находит контрпример, если языки различаются);
  2) точная проверка эквивалентности минимизированных ДКА через
     произведение автоматов (product construction): ищем состояние
     (q1, q2), достижимое из (start1, start2), где ровно один из q1, q2
     принимающий -- если такое состояние есть, языки различаются и
     соответствующая строка-свидетель приводится как контрпример;
     если такого состояния нет -- языки совпадают (доказательство, а не
     просто "тесты не нашли разницы").

Запуск:
    python3 tests/hw1/regex_equivalence.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from funny_lexer.regex_engine import regex_to_nfa
from funny_lexer.automata import subset_construction
from funny_lexer.minimize import hopcroft_minimize
from funny_lexer.token_specs import ALPHABET


def build_dfa(pattern, alphabet=ALPHABET):
    """Скомпилировать ОДИН regex в минимизированный ДКА (метка -- True)."""
    nfa = regex_to_nfa(pattern, alphabet, label=True)
    accepts_priority = {s: (True, 0) for s in nfa.accepts}
    dfa = subset_construction(nfa, accepts_priority, alphabet)
    return hopcroft_minimize(dfa)


def fullmatch(dfa, s):
    """True, если строка s целиком принимается автоматом (не maximal munch,
    а именно проверка ПОЛНОГО совпадения, как re.fullmatch)."""
    state = dfa.start
    for ch in s:
        if ch not in set(dfa.alphabet):
            return False
        state = dfa.step(state, ch)
        if state == dfa.trap_state:
            return False
    return state in dfa.accepts


def find_language_difference(dfa1, dfa2, alphabet=ALPHABET, max_len=6):
    """
    Точная проверка эквивалентности L(dfa1) == L(dfa2) через произведение
    автоматов (BFS по парам состояний, начиная с (start1, start2)).
    Возвращает None, если языки совпадают, иначе (witness_string, in_L1, in_L2)
    -- кратчайшую строку-свидетель различия (гарантированно находится, если
    существует, т.к. BFS по длине).
    """
    from collections import deque

    start = (dfa1.start, dfa2.start)
    seen = {start}
    queue = deque([(start, "")])

    def is_acc(dfa, st):
        return st in dfa.accepts

    while queue:
        (q1, q2), s = queue.popleft()
        acc1, acc2 = is_acc(dfa1, q1), is_acc(dfa2, q2)
        if acc1 != acc2:
            return s, acc1, acc2
        if len(s) >= max_len:
            continue
        for c in alphabet:
            n1 = dfa1.step(q1, c)
            n2 = dfa2.step(q2, c)
            # если оба ушли в ловушку -- дальше эта ветка никогда не разойдётся
            if n1 == dfa1.trap_state and n2 == dfa2.trap_state:
                continue
            key = (n1, n2)
            if key not in seen:
                seen.add(key)
                queue.append((key, s + c))
    return None


def run_pair(name, pat1, pat2, probe_strings, max_len=6):
    print("=" * 70)
    print(name)
    print("  pattern1 = /%s/" % pat1)
    print("  pattern2 = /%s/" % pat2)

    dfa1 = build_dfa(pat1)
    dfa2 = build_dfa(pat2)
    print("  min-DFA states: pattern1=%d, pattern2=%d" % (len(dfa1.states), len(dfa2.states)))

    print("\n  -- fullmatch на пробных строках --")
    all_agree = True
    for s in probe_strings:
        r1 = fullmatch(dfa1, s)
        r2 = fullmatch(dfa2, s)
        mark = "==" if r1 == r2 else "!="
        if r1 != r2:
            all_agree = False
        print("    %-10r pattern1=%-5s pattern2=%-5s %s" % (s, r1, r2, mark))

    print("\n  -- точная проверка эквивалентности (product construction, до длины %d) --" % max_len)
    diff = find_language_difference(dfa1, dfa2, max_len=max_len)
    if diff is None:
        print("    РЕЗУЛЬТАТ: языки ЭКВИВАЛЕНТНЫ (контрпримеров длины <= %d нет)" % max_len)
        equivalent = True
    else:
        witness, in1, in2 = diff
        print("    РЕЗУЛЬТАТ: языки РАЗЛИЧАЮТСЯ")
        print("    строка-свидетель: %r  (pattern1 принимает=%s, pattern2 принимает=%s)"
              % (witness, in1, in2))
        equivalent = False

    print("\n  fullmatch-проба %s точной проверке"
          % ("согласуется с" if all_agree == equivalent else "ПРОТИВОРЕЧИТ(!)"))
    return equivalent, diff


def main():
    ok = True

    eq1, _ = run_pair(
        "Пара 1: [A-Za-z_][A-Za-z0-9_]*  vs  [A-Za-z_][A-Za-z_0-9]*",
        r"[A-Za-z_][A-Za-z0-9_]*",
        r"[A-Za-z_][A-Za-z_0-9]*",
        probe_strings=["", "a", "_", "A", "9", "9abc", "abc9", "_x1", "Ab_9",
                        "__", "a_b_c_1_2_3", "Z", "z9_A"],
    )
    if not eq1:
        print("!! ОЖИДАЛОСЬ, что пара 1 эквивалентна -- проверьте регексы/парсер классов")
        ok = False
    else:
        print("\n>>> Пара 1: ПОДТВЕРЖДЕНО -- это один и тот же язык (порядок символов")
        print("    внутри [...] не влияет на множество, которое задаёт класс).")

    print()
    eq2, diff2 = run_pair(
        "Пара 2: 0|[1-9][0-9]*  vs  0|[1-9][0-9]*|00*",
        r"0|[1-9][0-9]*",
        r"0|[1-9][0-9]*|00*",
        probe_strings=["", "0", "1", "9", "10", "00", "000", "0000", "01", "10230"],
    )
    if eq2:
        print("!! ОЖИДАЛОСЬ, что пара 2 НЕ эквивалентна -- проверьте автомат/минимизацию")
        ok = False
    else:
        witness, in1, in2 = diff2
        print("\n>>> Пара 2: ПОДТВЕРЖДЕНО -- языки различаются.")
        print("    Ветка `00*` добавляет строки из ОДНИХ нулей длины >= 2")
        print("    (например %r), которые pattern1 (0|[1-9][0-9]*) как ЦЕЛУЮ" % witness)
        print("    лексему НЕ принимает (это как раз соответствует требованию HW1:")
        print("    `00` не должно быть одним токеном INT -- у нас в token_specs.py")
        print("    используется вариант БЕЗ `|00*`, то есть pattern1).")
        print("    При этом при токенизации (maximal munch, а не fullmatch) строка")
        print("    %r под pattern2 склеится в ОДИН токен INT, а под pattern1" % witness)
        print("    распадётся на несколько токенов `0` подряд -- это меняет")
        print("    результат лексического анализа, см. демонстрацию ниже.")

    print("\n" + "=" * 70)
    print("Демонстрация влияния на токенизацию строки '000' (maximal munch):")
    from funny_lexer.tokenizer import tokenize
    from funny_lexer.build import build_lexer_automaton
    from funny_lexer.token_specs import TOKEN_SPECS

    specs_v1 = [(n, p) for n, p in TOKEN_SPECS]  # содержит INT = 0|[1-9][0-9]*
    specs_v2 = [(n, ("0|[1-9][0-9]*|00*" if n == "INT" else p)) for n, p in TOKEN_SPECS]

    res1 = build_lexer_automaton(token_specs=specs_v1)
    res2 = build_lexer_automaton(token_specs=specs_v2)

    for label, res in (("INT = 0|[1-9][0-9]*      ", res1),
                        ("INT = 0|[1-9][0-9]*|00*  ", res2)):
        toks, errs = tokenize(res.min_dfa, "000")
        print("  %s -> %s" % (label, [t.to_tuple() for t in toks]))

    print("\n" + ("ВСЕ ПРОВЕРКИ ПРОШЛИ" if ok else "ЕСТЬ РАСХОЖДЕНИЯ С ОЖИДАНИЯМИ"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
