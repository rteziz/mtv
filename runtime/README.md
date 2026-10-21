# JVM-рантайм Funny

`ImmutableIntArray.java` — локальная реализация API из спецификации, не официальный
JAR курса. `of`/`copyOf` копируют вход, `with` возвращает новый массив с расширением
и нулевым заполнением, `get` проверяет индекс средствами JVM.

`FunnyRunner.java` вызывает сгенерированные методы и печатает результат;
`FunnySupport.java` сравнивает массивы по содержимому. Они используют только
описанный API ImmutableIntArray.

Из корня: `python3 project.py run examples/project/growarray.funny`.
Рантайм собирается автоматически в `output/jvm/`. Для официального JAR:
`python3 project.py run examples/project/growarray.funny --runtime-jar /path/to/funny-runtime.jar`.
Подробности — [README компилятора](../funny_project/README.md).
