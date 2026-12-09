"""Minimal parser/evaluator for the restricted Molang condition grammar used by the pack.

Supports the subset actually present in Gloamguise block files:
  numbers, quoted strings, q.block_state('x'), &&, ||, !, comparisons, parentheses.
"""
import re

TOKEN = re.compile(r"""
    \s*(?:
      (?P<num>-?\d+(?:\.\d+)?)
    | (?P<str>'[^']*'|"[^"]*")
    | (?P<op>&&|\|\||==|!=|>=|<=|>|<|\(|\)|!|,)
    | (?P<id>[A-Za-z_][A-Za-z0-9_.:]*)
    )""", re.X)


def tokenize(s):
    pos, out = 0, []
    while pos < len(s):
        m = TOKEN.match(s, pos)
        if not m or m.end() == pos:
            if s[pos:].strip() == '':
                break
            raise ValueError('bad token at %d: %r' % (pos, s[pos:pos + 40]))
        pos = m.end()
        if m.group('num') is not None:
            out.append(('num', float(m.group('num'))))
        elif m.group('str') is not None:
            out.append(('str', m.group('str')[1:-1]))
        elif m.group('op') is not None:
            out.append(('op', m.group('op')))
        else:
            out.append(('id', m.group('id')))
    return out


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def eat(self, kind=None, val=None):
        k, v = self.peek()
        if kind and k != kind:
            raise ValueError('expected %s got %s:%s' % (kind, k, v))
        if val is not None and v != val:
            raise ValueError('expected %s got %s' % (val, v))
        self.i += 1
        return v

    def parse(self):
        n = self.expr()
        if self.i != len(self.t):
            raise ValueError('trailing tokens at %d: %r' % (self.i, self.t[self.i:self.i + 5]))
        return n

    def expr(self):
        n = self.and_()
        while self.peek() == ('op', '||'):
            self.eat()
            n = ('or', n, self.and_())
        return n

    def and_(self):
        n = self.cmp()
        while self.peek() == ('op', '&&'):
            self.eat()
            n = ('and', n, self.cmp())
        return n

    def cmp(self):
        n = self.unary()
        k, v = self.peek()
        if k == 'op' and v in ('==', '!=', '>=', '<=', '>', '<'):
            self.eat()
            n = ('cmp', v, n, self.unary())
        return n

    def unary(self):
        if self.peek() == ('op', '!'):
            self.eat()
            return ('not', self.unary())
        return self.atom()

    def atom(self):
        k, v = self.peek()
        if (k, v) == ('op', '('):
            self.eat()
            n = self.expr()
            self.eat('op', ')')
            return n
        if k in ('num', 'str'):
            self.eat()
            return ('const', v)
        if k == 'id':
            self.eat()
            if self.peek() == ('op', '('):
                self.eat('op', '(')
                args = []
                if self.peek() != ('op', ')'):
                    args.append(self.arg())
                    while self.peek() == ('op', ','):
                        self.eat()
                        args.append(self.arg())
                self.eat('op', ')')
                return ('call', v, args)
            return ('const', v)
        raise ValueError('unexpected token %s:%s' % (k, v))

    def arg(self):
        k, v = self.peek()
        if k in ('num', 'str', 'id'):
            self.eat()
            return ('const', v)
        raise ValueError('bad arg %s:%s' % (k, v))


_CACHE = {}


def parse(s):
    if s not in _CACHE:
        _CACHE[s] = Parser(tokenize(s)).parse()
    return _CACHE[s]


def state_of(node):
    if node[0] == 'call' and node[1] == 'q.block_state':
        return node[2][0][1]
    return None


def eval_node(n, env):
    t = n[0]
    if t == 'const':
        return n[1]
    if t == 'or':
        return bool(eval_node(n[1], env)) or bool(eval_node(n[2], env))
    if t == 'and':
        return bool(eval_node(n[1], env)) and bool(eval_node(n[2], env))
    if t == 'not':
        return not eval_node(n[1], env)
    if t == 'cmp':
        op, a, b = n[1], eval_node(n[2], env), eval_node(n[3], env)
        if a is None or b is None:
            return False
        if op == '==':
            return a == b
        if op == '!=':
            return a != b
        try:
            if op == '>=':
                return a >= b
            if op == '<=':
                return a <= b
            if op == '>':
                return a > b
            if op == '<':
                return a < b
        except TypeError:
            return False
        return False
    if t == 'call':
        if n[1] == 'q.block_state':
            return env.get(state_of(n))
        return None
    raise ValueError(t)


def states_used(n, acc=None):
    acc = set() if acc is None else acc
    if n[0] == 'call' and n[1] == 'q.block_state':
        acc.add(n[2][0][1])
    for x in n[1:]:
        if isinstance(x, tuple):
            states_used(x, acc)
    return acc


def render(n):
    """Parse then re-render a canonical (parenthesised) form, for generator output."""
    t = n[0]
    if t == 'const':
        v = n[1]
        if isinstance(v, float):
            return str(int(v)) if v == int(v) else str(v)
        return repr(str(v))
    if t == 'call':
        return "%s(%s)" % (n[1], ','.join("'%s'" % a[1] for a in n[2]))
    if t == 'not':
        return '(!%s)' % render(n[1])
    if t == 'cmp':
        return "(%s%s%s)" % (render(n[2]), n[1], render(n[3]))
    if t in ('and', 'or'):
        joiner = '&&' if t == 'and' else '||'
        return '(%s%s%s)' % (render(n[1]), joiner, render(n[2]))
    raise ValueError(t)
