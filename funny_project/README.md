# Funny → JVM: инструкция проекта

Этот режим реализует обязательный путь из предоставленного `project_spec.md`:
исходник → AST/типы → TAC/CFG/оптимизации → настоящий `.class` → Java.
Фронтенд проекта и старые HW имеют разные правила, поэтому используются разные CLI:
`project.py` для сдаваемого JVM-проекта, `main.py` для воспроизведения HW1–HW6.

## Быстрый запуск

Нужны Python 3.7+ и JDK 8+ (`java`, `javac`, `javap` в PATH). Python-пакеты,
Maven, Gradle, ASM и загрузки из сети не нужны. Команды выполняются из корня:

```bash
python3 project.py run examples/project/growarray.funny
# [42, 0, 0, 17]
python3 project.py run examples/project/tuple.funny --args '[17]'
# 52
python3 project.py run examples/project/reverse.funny --args '[[1,2,3],3]'
# [3, 2, 1]
python3 project.py run examples/project/sqrt.funny --args '[27]' --runtime-asserts
# 5
python3 check_project.py
```

Для отдельной сборки и запуска уже готового класса:

```bash
python3 project.py compile examples/project/tuple.funny --class-name Tuple --out-dir output/tuple
java -Xverify:all -cp output/tuple Tuple main 17
java -Xverify:all -cp output/tuple Tuple divide 17 3
javap -c -s output/tuple/Tuple.class
```

Результаты: `52` и `[5, 2]`. Имя функции идёт первым аргументом Java-запуска.
Каждая Funny-функция — `public static` метод с исходным именем. Дополнительный
`main(String[])` служит CLI-мостом; он не заменяет Funny-метод `main(int)`.
Модуль — один `public final` класс; общие классы рантайма собираются отдельно.
CLI сохраняет также `ir_before/after.txt/json` и `cfg.dot`.

## Официальный и локальный рантайм

Вложение спецификации содержит только относительный адрес JAR; самого JAR и
адреса репозитория не было. Поэтому `runtime/ImmutableIntArray.java` — наша
совместимая реализация описанного API, а не предоставленный курсом бинарник.
Её `of`/`copyOf` копируют вход, `with` создаёт новое значение, расширяет длину
и заполняет промежутки нулями. `get` запрещает чтение за границами.

При получении официального файла:

```bash
python3 project.py run examples/project/growarray.funny --runtime-jar /path/to/funny-runtime.jar
python3 demo_project.py --runtime-jar /path/to/funny-runtime.jar
```

В этом режиме наша реализация `ImmutableIntArray` не компилируется. JAR идёт
первым в classpath; `FunnyRunner` и `FunnySupport` используют только API из
спецификации. Путь запуска печатается командой `compile`. В Windows разделитель
classpath — `;`, в macOS/Linux — `:`; CLI выбирает его автоматически.

## Синтаксис и семантика

```text
divide(a: int, b: int) returns q: int, r: int {
    q = a / b;
    r = a - q * b;
}
main(n: int) returns answer: int uses buffer: int[] {
    (q, r) = divide(n, 3);
    buffer[3] = q;
    answer = q * 10 + r;
}
```

- Допустимы заголовки без `function` и с ним; `requires` перед/после `returns`;
  `ensures`, `uses`, циклы с `invariant`, определения предикатов `name(...) => expr`.
- `int[]` и `array<int>` обозначают один тип. Также поддержан `bool` → JVM `boolean`.
  Вложенные массивы и `array<bool>` в JVM-режиме отклоняются.
- Параметры и результаты требуют типов. Локальные объявляются в `uses`, через
  `var` или выводятся по первому присваиванию. Локальные имеют область функции;
  повторное явное объявление одного имени отклоняется.
- Все локальные и возвращаемые массивы инициализируются пустыми при входе.
  Выводимый массив определяется по первому присваиванию/обновлению; массивы
  можно читать до первого обновления, поскольку они уже пустые. Для скаляров
  проверяется определённость присваивания по CFG.
- Писать в параметр нельзя, включая `a[i] = v`. Нужно `b = a; b[i] = v;`.
  Привязка `b` получает новый массив, значение `a` сохраняется.
- Несколько результатов — только `int`, упаковка в JVM `int[]` в порядке `returns`.
  Поддержаны `x,y = f(...)` и `(x,y) = f(...)`. Число и типы результатов проверяются;
  вызов вычисляется один раз до присваивания целям. Один результат-массив
  возвращается как `ImmutableIntArray`, а не как кортежный `int[]`.
- Арифметика — знаковые int32 с переполнением как в JVM; `/` округляет к нулю.
  `and/or` используют короткое замыкание. Равенство массивов структурное.
- Ошибки деления и индексации выбрасывают настоящие `ArithmeticException` и
  `ArrayIndexOutOfBoundsException`. Слишком большие расширения массива могут
  завершиться `OutOfMemoryError`, как обычное выделение памяти JVM.

Полная грамматика курса и официальные эталоны не приложены. Эти формы покрывают
полученную спецификацию и оба примера памятки; полное совпадение с неизвестными
автотестами не заявляется. Формат AST проекта документирован кодом
`funny_project/frontend.py`; это не заявление об идентичности эталонным дампам курса.

## Контракты и бонус

Без `--runtime-asserts` контракты и assert/assume разбираются и проверяются по
типам, но не вычисляются. С флагом requires, ensures, инварианты, assert/assume
превращаются в проверки с `AssertionError`; инвариант проверяется перед каждой
проверкой условия цикла, включая выход.

Кванторы forall/exists хранятся и типизируются в AST. Их runtime-проверка не
реализована: с флагом программа с таким исполняемым условием отклоняется явно.
Без флага `reverse.funny` запускается, но его кванторное постусловие не доказывается.
Z3/SMT, VC и доказательство эквивалентности оптимизаций не реализованы.
Кванторные определения предикатов, которые потребовали бы генерировать метод,
также отклоняются бэкендом. Полноценный SMT-бонус не заявляется.

## Проверки и примеры

`python3 check_project.py` проверяет наличие JDK, запускает HW1, HW2–HW6,
`tests/project/`, T0 и матрицу `examples/project/cases.json`. Исходные тесты и эталоны
HW не изменены. Spin по-прежнему запускается отдельно: `python3 hw5/run.py`.

`python3 demo_project.py` проверяет 31 сценарий из 18 исходников: ответы,
массивы, кортежи, рекурсию, контракты, ошибки компиляции и исключения.
Сохраняет реальные stdout/stderr и вердикты в `output/project-examples/results.json`.
Ожидаемая ошибка считается успехом только при совпадении ожидаемого класса/сообщения.

JVM-тесты дополнительно сравнивают неоптимизированный и оптимизированный код
с независимым Java-расчётом на 601 входе, проверяют int32, короткое замыкание,
кортежный ABI через javap, более 255 локальных слотов и длинный переход.
Все исполнения проходят с `java -Xverify:all`.
Общий прогон также прошёл в отдельной копии исходников без output, `.class`
и кешей; результаты находятся в `output/project-check/results.json`, полные
логи — рядом.

## Сквозная демонстрация

```bash
python3 project.py tokens examples/project/sqrt.funny
python3 project.py ast examples/project/sqrt.funny
python3 project.py check examples/project/sqrt.funny
python3 project.py ir examples/project/sqrt.funny --runtime-asserts
python3 project.py compile examples/project/sqrt.funny --class-name Sqrt --runtime-asserts
javap -c output/jvm/Sqrt.class
java -Xverify:all -cp output/jvm Sqrt main 27
python3 project.py check examples/project/parameter_error.funny
python3 project.py run examples/project/division_zero.funny --args '[0]'
```

Для sqrt явно ограничен вход, чтобы квадраты в контрактах не переполняли int32.
Изменение проверки `n > 0` в `assertions.funny` даёт короткую демонстрацию живой правки.

## Устройство генератора

`frontend.py` расширяет лексер/выражения HW, `lower.py` добавляет к TAC операции
пустого массива, упаковки и распаковки кортежа. CFG, проверки инициализации и
оптимизации берутся из `funny_ir`. `bytecode.py` записывает constant pool,
дескрипторы методов, атрибуты Code и инструкции JVM напрямую.

Каждому значению выделен отдельный локальный слот, параметры занимают начальные
слоты. Используется консервативный max_stack=260; число аргументов ограничено 255.
Большие номера слотов используют wide, переходы — goto_w с инверсией условной
ветки. Ограничения размеров методов/constant pool диагностируются.
Формат класса — версия 49, принимаемая Java 8+, с выводом типов верификатором
вместо StackMapTable. Рантайм собирается с target 8. Фактический запуск проверен
на установленной Java 21; отдельная JVM 8 в этой сессии не запускалась.

Основа формата и инструкций — официальная спецификация JVM:
[Class File Format](https://docs.oracle.com/javase/specs/jvms/se8/html/jvms-4.html),
[Instruction Set](https://docs.oracle.com/javase/specs/jvms/se8/html/jvms-6.html).

## Отчёты и исходные требования

[Отчёт T0](../docs/t0/REPORT.md), [T1](../docs/t1/REPORT.md),
[финальный отчёт](../docs/final/REPORT.md). Предоставленная спецификация
лежит локально в [study/project/project_spec.md](../study/project/project_spec.md).
Учебные материалы и спецификация исключены из текущего T0-коммита.
