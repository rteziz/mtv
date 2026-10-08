"""HW2 token stream using the HW1 automaton builder and tokenizer."""
from functools import lru_cache

from funny_lexer.build import build_lexer_automaton
from funny_lexer.source import SourceMap
from funny_lexer.token_specs import TOKEN_SPECS
from funny_lexer.tokenizer import Token, tokenize


HW2_KEYWORDS = ("requires", "ensures", "true", "false", "and", "or", "not", "var")

HW2_TOKEN_SPECS = [("COLON", ":")]
for name, pattern in TOKEN_SPECS:
    if name == "IDENT":
        HW2_TOKEN_SPECS.extend(("KW_" + word.upper(), word)
                               for word in HW2_KEYWORDS)
    HW2_TOKEN_SPECS.append((name, pattern))


@lru_cache(maxsize=1)
def automaton():
    return build_lexer_automaton(token_specs=HW2_TOKEN_SPECS).min_dfa


class Lexer:
    def __init__(self, text):
        self.source = SourceMap(text)
        self.tokens, errors = tokenize(automaton(), text)
        self.diagnostics = []
        for offset, char in errors:
            pos = self.source.position(offset)
            self.diagnostics.append({
                "phase": "lexer", "message": "Недопустимый символ %r" % char,
                "position": pos, "found": char,
            })
            self.tokens.append(Token("INVALID", char, offset, offset + 1,
                                     pos["line"], pos["col"]))
        self.tokens.sort(key=lambda token: token.start)
        pos = self.source.position(len(text))
        self.tokens.append(Token("EOF", "", len(text), len(text),
                                 pos["line"], pos["col"]))
        self.index = 0

    def peek(self):
        return self.tokens[self.index]

    def next_token(self):
        token = self.peek()
        if token.kind != "EOF":
            self.index += 1
        return token
