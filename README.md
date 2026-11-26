# Funny — финальный JVM-проект и HW1–HW6

Python 3.7+, JDK 8+ в PATH. Команды выполняются из корня проекта.
Режим HW: main.py; режим JVM-проекта: project.py; фронтенд T0: t0.py.

```bash
python3 t0.py test
python3 main.py test
python3 main.py all
python3 -m unittest discover -s tests/project -t . -v
python3 project.py run examples/project/growarray.funny
python3 project.py run examples/project/tuple.funny --args '[17]'
```

Ответы примеров: `[42, 0, 0, 17]` и `52`. Поддержаны неизменяемые параметры,
функциональные расширяемые массивы, множественные целочисленные результаты,
рекурсия и проверки по флагу `--runtime-asserts`.

[Инструкция JVM](funny_project/README.md), [отчёт T0](docs/t0/REPORT.md),
[отчёт T1](docs/t1/REPORT.md). README компонентов находятся рядом с кодом,
тесты — в tests/hwN, tests/t0 и tests/project.

Официальные тесты и JAR курса не предоставлены. По умолчанию используется
локальная реализация описанного API рантайма; официальный файл подключается
через --runtime-jar. SMT-доказательства не реализованы. Фактические исполнения
проверялись на Java 21; совместимость с Java 8 задана форматом class/target,
но отдельного запуска на JVM 8 не было.

Учебные материалы study/, временные файлы и результаты не включаются в Git.

## Полная проверка

```bash
python3 check_project.py
python3 hw5/run.py
```

Вторая команда требует Spin и C-компилятор. [Финальный отчёт](docs/final/REPORT.md),
[HW5](hw5/README.md), [HW6](hw6/README.md), [карта тестов](tests/README.md).
Отчёты лабораторных находятся в docs/hw1–hw6, по одному REPORT.md на работу.
