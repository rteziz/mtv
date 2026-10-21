"""Project compilation API and reproducible Java 8-compatible runtime build."""
import os
from pathlib import Path
import subprocess

from funny_ir import check_initialization, metrics
from funny_ir.optimize import optimize
from .frontend import analyze
from .lower import generate_ir
from .bytecode import emit_class

ROOT = Path(__file__).resolve().parents[1]


def compile_source(source, class_name='Main', passes=(), runtime_asserts=False):
    result = analyze(source)
    if not result['ok']: return result
    try:
        before = generate_ir(result['ast'], runtime_asserts)
        check_initialization(before)
        after = optimize(before, passes)
        bytecode = emit_class(after, class_name)
    except (ValueError, RecursionError) as error:
        result['ok'] = False
        result['diagnostics'].append(dict(phase='codegen', message=str(error),
                                          position=result['ast']['span']['start']))
        return result
    result.update(before=before, after=after, bytecode=bytecode,
                  metrics=dict(before=metrics(before), after=metrics(after)))
    return result


def build_runtime(output, runtime_jar=None):
    """Use an official JAR if supplied, otherwise compile the local ABI clone."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    sources = [ROOT / 'runtime' / (n + '.java') for n in ('FunnySupport', 'FunnyRunner')]
    command = ['javac', '-encoding', 'UTF-8', '-source', '8', '-target', '8', '-d', str(output)]
    if runtime_jar:
        runtime_jar = Path(runtime_jar).resolve()
        if not runtime_jar.is_file(): raise ValueError('runtime JAR not found: ' + str(runtime_jar))
        command += ['-classpath', str(runtime_jar)]
    else:
        sources.append(ROOT / 'runtime/ImmutableIntArray.java')
    completed = subprocess.run(command + list(map(str, sources)), text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if completed.returncode: raise RuntimeError('runtime compilation failed:\n' + completed.stderr)
    # Put an explicit official JAR first, even if an old local runtime class exists.
    return os.pathsep.join(([str(runtime_jar)] if runtime_jar else []) + [str(output.resolve())])
