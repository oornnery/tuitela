"""Counter: the smallest tuitela app. + and - (or the buttons) change the value; ctrl+t themes; q quits."""

from tuitela import App, Button, Footer, Model, Panel, center, col, markup, row


class Counter(Model):
    count: int = 0


def inc(m: Counter) -> Counter:
    """add"""
    return m.set(count=m.count + 1)


def dec(m: Counter) -> Counter:
    """subtract"""
    return m.set(count=m.count - 1)


def view(m: Counter):
    color = "$success" if m.count >= 0 else "$error"
    buttons = row(Button("−", on_click=dec), Button("+", on_click=inc, variant="primary"), gap=2)
    card = Panel(col(markup(f"value: [bold {color}]{m.count}[/]"), buttons, gap=1), title="Counter", padding=(1, 3))
    return col(center(card, grow=1), Footer())


if __name__ == "__main__":
    final = App(Counter(), view, keys={"+": inc, "-": dec}).run()
    print(f"ended at {final.count}")
