"""A fake gsettings runner: maps an args tuple to the stdout gsettings would print."""


def fake_runner(table):
    def run(args):
        return table.get(tuple(args))

    return run


class FakeGSettings:
    """In-memory gsettings for writer tests. values: (schema, key) -> text as `gsettings get` prints it.

    fail:   (schema, key) pairs whose `set` fails (returns None).
    ignore: (schema, key) pairs whose `set` "succeeds" but doesn't stick (read-back mismatch).
    """

    def __init__(self, values=None, fail=(), ignore=()):
        self.values = dict(values or {})
        self.fail = set(fail)
        self.ignore = set(ignore)
        self.calls = []

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        op = args[0]
        if op == "get":
            return self.values.get((args[1], args[2]))
        if op == "set":
            key = (args[1], args[2])
            if key in self.fail:
                return None
            if key not in self.ignore:
                self.values[key] = args[3]
            return ""
        if op == "reset":
            self.values.pop((args[1], args[2]), None)
            return ""
        if op == "reset-recursively":
            for key in [k for k in self.values if k[0] == args[1]]:
                del self.values[key]
            return ""
        return None
