"""HW3: публичный API семантического анализа Funny."""
from funny_parser import parse

from .analyzer import SemanticAnalyzer
from .symbols import Symbol, SymbolTable
from .types import ERROR, unify

__all__ = ["analyze", "SemanticAnalyzer", "Symbol", "SymbolTable", "ERROR", "unify"]


def analyze(text):
    result = parse(text)
    if result['ok']:
        result['diagnostics'] = SemanticAnalyzer().analyze(result['ast'])
        result['diagnostics'].sort(key=lambda d: d['position']['offset'])
        result['ok'] = not result['diagnostics']
    return result
