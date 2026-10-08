"""Символы и стек лексических областей видимости."""
from dataclasses import dataclass


@dataclass
class Symbol:
    type: str
    kind: str
    params: tuple = ()


class SymbolTable:
    def __init__(self):
        self.scopes = [{}]

    def enter(self):
        self.scopes.append({})

    def exit(self):
        self.scopes.pop()

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None
