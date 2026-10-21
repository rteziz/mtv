# HW3 — семантический анализ Funny

Проект использует существующий лексер на ДКА и рекурсивный парсер HW2.
Python 3.7+, внешних зависимостей нет. Команды запускаются из корня проекта.

## Запуск

Из этой папки:

```sh
python3 main.py semantic tests/hw3/fixtures/pos_call.funny
python3 main.py parse tests/hw3/fixtures/pos_call.funny --semantic
python3 main.py test-semantic
python3 main.py test
```

`semantic` выводит JSON с полями `ast`, `diagnostics`, `ok` в stdout.
Ошибки также выводятся в stderr с файлом, строкой и столбцом.
Коды завершения: 0 — успешно, 1 — ошибки программы, 2 — ошибка чтения файла.
Вместо имени файла можно передать `-` для чтения stdin.
`parse` без флага оставляет прежний режим HW2 (без проверки типов).
Старые команды `build`, `export`, `tokenize`, `test-parser`, `test-panic`, `all`
сохранены; `test-semantic` запускает HW3, `all` и `run_tests.py` — unittest HW2–HW4/HW6.

## Что поддерживается

- Типы `int`, `bool`, `array<T>`, в том числе вложенные массивы.
- Функции с явно типизированными параметрами и именованным результатом.
- Прямые вызовы функций, рекурсия и взаимная рекурсия.
- `var x: int = 1;` и бонусный вывод типа: `var x = 1;`.
- Арифметика `+ - * /`, унарный минус — только `int`.
- `and or not` — только `bool`; `< <= > >=` — только `int`.
- `== !=` — одинаковые типы данных (включая массивы).
- `if`, `while`, `assert`, `assume`, `requires`, `ensures`, `invariant` требуют `bool`.
- Чтение `a[i]`, запись `a[i] = value`, `length(a)`; индекс имеет тип `int`.
- Область каждого блока; вложенное объявление может перекрывать внешнее.
  Параметры, результат и объявления верхнего блока функции находятся в одной области.
- Несколько ошибок за один проход, с подавлением каскадных ошибок.

```text
function add(a: int, b: int) returns r: int {
  r = a + b;
}
function main() returns r: int {
  var x = 2;
  var ready: bool = true;
  if (ready) { r = add(x, 3); } else { r = 0; }
}
```

Возврат — присваивание именованному результату `r`, как в HW2, без `return`.
Аннотации параметров/результата обязательны в семантическом режиме.
Старые программы HW2 без аннотаций по-прежнему разбираются командой `parse`.

## Файлы и формат AST

- `funny_semantic/`: отдельный пакет HW3:
  - `__init__.py`: публичная функция `analyze(text)`.
  - `analyzer.py`: обход AST, проверки и диагностика.
  - `symbols.py`: символы и стек областей видимости.
  - `types.py`: тип ошибки и `unify()`: сравнение канонических строк типов, включая вложенные массивы.
  Импорт остаётся прежним: `from funny_semantic import analyze`.
  Тесты — в `tests/hw3/`, примеры и эталоны — в `tests/hw3/fixtures/`.
- `funny_parser/parser.py`: прежний парсер с аннотациями и `var`.
- `funny_parser/lexer.py`: адаптер HW1 с дополнительными токенами `var` и `:`.
- `funny_lexer/`: исходный лексер HW1 без изменений.
- `tests/hw3/fixtures/`: 34 файловых сценария с положительными и отрицательными примерами.
- `tests/hw3/fixtures/expected/`: эталонные AST и ошибки с позициями.
- `docs/hw3/REPORT.md`: краткий отчёт и ограничения; `grammar_hw3.txt`: расширение грамматики.

У каждого выражения после анализа есть `inferred_type`, например `int`,
`array<int>` или `error`. Поле `type` из HW2 сохраняет вид узла (`BinaryOp`,
`Ident` и т. д.). `span.start/end` содержит `offset` (с нуля), `line` и `col`
(с единицы); конец диапазона исключительный. Параметры с аннотацией представлены
узлами `Binding` с `name` и `annotation`. Локальная переменная — `VarDecl` с
`name`, `annotation` (null, если выведена), `value`, `inferred_type`.

Пример готового дерева: `study/hw3/ast_example.json`. Для HW4 нужно проверять `ok`:
дерево с ошибками не предназначено для генерации кода. При синтаксических или
лексических ошибках семантический проход не запускается.

## Тесты семантического анализа HW3

Все примеры лежат в `tests/hw3/fixtures/`, каждый случай — отдельный файл `.funny`.
Ожидаемые ошибки лежат в `tests/hw3/fixtures/expected/neg_*.err`, положительные
аннотированные AST — в `tests/hw3/fixtures/expected/pos_*.json`.

### Запуск

Только проверки семантики:

```sh
python3 main.py test-semantic
```

Только семантические тесты (включая все 34 файловых примера):

```sh
python3 -m unittest discover -s tests/hw3 -t . -v
```

Один отрицательный пример:

```sh
python3 main.py semantic tests/hw3/fixtures/neg_wrong_arg_type.funny
```

Только сообщения об ошибках, без большого JSON AST:

```sh
python3 main.py semantic tests/hw3/fixtures/neg_multiple_errors.funny > /dev/null
python3 main.py semantic tests/hw3/fixtures/neg_no_cascade.funny > /dev/null
```

Для отрицательного примера код завершения **1 ожидаем**: программа содержит
ошибку. Сам автоматический тест проходит, если получена именно ожидаемая
диагностика. Тестовый прогон при успехе завершается кодом 0.

### 10 обязательных положительных примеров

| Файл | Что проверяет |
|---|---|
| `pos_types_ok.funny` | `int`, арифметика и унарный минус |
| `pos_bool.funny` | `bool`, `and`, `or`, `not`, сравнение |
| `pos_call.funny` | Вызов функции с правильной сигнатурой |
| `pos_array.funny` | Чтение, запись массива и `length` |
| `pos_nested.funny` | Вложенные блоки и доступ к внешним именам |
| `pos_shadowing.funny` | Перекрытие имени во вложенной области |
| `pos_while.funny` | Условие цикла, инвариант и обновление переменной |
| `pos_requires_ensures.funny` | Логические предусловие и постусловие |
| `pos_mutual_recursion.funny` | Взаимные вызовы функций, два прохода |
| `pos_var_infer.funny` | Вывод типов локальных переменных |

Дополнительно: `pos_nested_array.funny` проверяет вложенные массивы,
`pos_array_compare.funny` — сравнение массивов.
Всего 12 положительных примеров. Для каждого проверяются `ok: true`, пустая
диагностика и совпадение AST с эталоном.

### 12 обязательных отрицательных примеров

Ниже приведены фактические сообщения нашей реализации. Формулировка
`assignment: expected int, got bool` означает то же, что `cannot assign bool to int`
из задания. После текста в эталоне обязательно указано `at строка:столбец`.

| Файл | Отдельная проверка | Ожидаемая диагностика | Число ошибок |
|---|---|---|---|
| `neg_undeclared.funny` | Необъявленное имя | `use of undeclared 'y'` | 1 |
| `neg_redecl.funny` | Повторное объявление | `redeclaration of 'x'` | 1 |
| `neg_type_mismatch.funny` | Несовместимое присваивание | `assignment: expected int, got bool` | 1 |
| `neg_cond_type.funny` | Нелогическое условие `if` | `if condition must be bool: expected bool, got int` | 1 |
| `neg_while_cond.funny` | Нелогическое условие `while` | `while condition must be bool: expected bool, got int` | 1 |
| `neg_wrong_argc.funny` | Неверное количество аргументов | `function 'add' expects 2 args, got 1` | 1 |
| `neg_wrong_arg_type.funny` | Неверный тип аргумента | `argument 1 of 'g': expected int, got bool` | 1 |
| `neg_unknown_func.funny` | Неизвестная функция | `unknown function 'foo'` | 1 |
| `neg_array_index.funny` | Неверный тип индекса | `array index must be int: expected int, got bool` | 1 |
| `neg_not_array.funny` | Индексация целого числа | `cannot index int` | 1 |
| `neg_multiple_errors.funny` | Продолжение анализа после ошибок | Неизвестное `y`, неверный инициализатор, неверное присваивание | 3 |
| `neg_no_cascade.funny` | Подавление каскада в `y + 1 + z` | Неизвестные `y` и `z` | 2 |

### Дополнительные отрицательные примеры

| Файл | Что проверяет |
|---|---|
| `neg_array_element.funny` | Тип записываемого элемента массива |
| `neg_contract.funny` | Нелогические `requires` и `ensures` |
| `neg_forward_local.funny` | Использование локальной переменной до объявления |
| `neg_infer_conflict.funny` | Присваивание другого типа после вывода типа |
| `neg_infer_failure.funny` | Невозможность вывести тип из ошибочного инициализатора |
| `neg_missing_annotations.funny` | Отсутствующие аннотации параметра и результата |
| `neg_not_callable.funny` | Вызов переменной как функции |
| `neg_param_redecl.funny` | Повторное имя параметра |
| `neg_scope.funny` | Использование переменной после выхода из её блока |

Всего 22 отрицательных примера. В `tests/hw3/test_semantic.py` каждый файл
проверяется отдельным `subTest`: при сбое выводится название конкретного случая.
Проверяется `ok: false`, фаза `semantic`, точное совпадение всех сообщений,
их порядка, количества, строк и столбцов с `.err`. Поэтому лишняя каскадная
ошибка тоже приводит к провалу теста. Эталоны при запуске не перезаписываются.

Дополнительно проверяются наличие `inferred_type` у выражений, точные позиции
с `offset` для примера без каскада, унификация типов и работа обеих команд CLI.

## Документация

- `docs/hw1/REPORT.md`, `docs/hw2/REPORT.md`, `docs/hw3/REPORT.md`: отчёты по этапам.
- `funny_parser/README.md`, `study/hw2/GUIDE.md`: материалы предыдущего этапа HW2.
- `study/hw2/PANIC_TEST.md`: проверка восстановления после синтаксической ошибки.
- `study/hw3/SEMANTICS_AND_DEFENSE.pdf`: конспект для защиты; пути и
  номера строк в PDF относятся к версии до выделения пакета `funny_semantic`.

Сгенерированные таблицы `out/` можно заново получить командой
`python3 main.py export`. Они не нужны для запуска и тестов.

Унификация сравнивает канонические строки типов с учётом элементов и
вложенности массивов, а не значения элементов. Дополнительные тесты проверяют различия
типов элементов и глубины, совместимость с `error`, присваивания и аргументы функций.

### Сравнение массивов

Фикстуры в `test_fixtures` проверяют операторы `==` и `!=` на обычных и вложенных
массивах: одинаковые типы дают `bool`, разные типы элементов, глубина или
сравнение массива со скаляром дают ровно одну ошибку с позицией.
Проверяется совместимость типов, а не равенство значений при исполнении.

Отдельные примеры: `pos_array_compare.funny` и `neg_array_compare.funny`.

```sh
python3 -m unittest tests.hw3.test_semantic.SemanticTests.test_fixtures -v
python3 main.py semantic tests/hw3/fixtures/pos_array_compare.funny
python3 main.py semantic tests/hw3/fixtures/neg_array_compare.funny > /dev/null
```

В отрицательном примере две ошибки: одна для `==`, другая для `!=`.

## Связь с режимом проекта

HW3 сохраняет исходные правила лабораторной: локальные объявляются через var.
Типизация по первому присваиванию и запрет записи в параметры для проекта
добавлены отдельно в `funny_project/frontend.py`. Это разные режимы, и тесты
лабораторной не подменяют проверки проекта.
