# Проверки по этапам

Все команды запускаются из корня проекта. Файлы ожидаемых результатов
перенесены без изменения содержимого; в коде тестов обновлены пути и импорты.

| Этап | Расположение | Запуск |
|---|---|---|
| HW1 | `hw1/cases.json`, `hw1/regex_equivalence.py` | `python3 main.py test` |
| HW2 | `hw2/`, исходники в `fixtures/`, эталоны в `expected/` | `python3 main.py test-parser` |
| HW3 | `hw3/`, примеры и эталоны в `fixtures/` | `python3 main.py test-semantic` |
| HW4 | `hw4/`, включая презентацию | `python3 main.py test-ir` |
| HW5 | Проверки моделей запускает код `hw5/run.py` | `python3 hw5/run.py` |
| HW6 | `hw6/test_hw6.py`, массовые примеры в `hw6/check_examples.py` от корня | `python3 main.py test-hw6` |
| T0 | `t0/`, без зависимостей от IR/JVM | `python3 t0.py test` |
| JVM | `project/` | `python3 -m unittest discover -s tests/project -t . -v` |

`python3 main.py all` и `python3 run_tests.py` запускают HW2–HW4/HW6.
`python3 check_project.py` запускает T0, HW1, HW2–HW4/HW6, JVM и матрицу
исполняемых примеров. Spin требует внешних инструментов и запускается отдельно.

Дополнительные команды:

```bash
python3 tests/hw1/regex_equivalence.py
python3 tests/hw2/grammar_check.py
python3 tests/hw4/test_ir_presentation.py
```

Общий выбор unittest-групп находится в `suites.py`. Отдельные группы оформлены
Python-пакетами, поэтому discovery не зависит от того, какие другие тесты уже
были импортированы. Для T0 Git включает только необходимый набор тестов/фикстур.
