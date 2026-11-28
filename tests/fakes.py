"""A fake gsettings runner: maps an args tuple to the stdout gsettings would print."""


def fake_runner(table):
    def run(args):
        return table.get(tuple(args))

    return run
