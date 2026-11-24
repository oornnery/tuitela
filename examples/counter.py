from tuitela import App, Model, Panel, Update, center, col, markup, quit


class Counter(Model):
    count: int = 0


update = Update()


@update.key("+", "up", help="add")
def inc(m: Counter) -> Counter:
    return m.set(count=m.count + 1)


@update.key("-", "down", help="subtract")
def dec(m: Counter) -> Counter:
    return m.set(count=m.count - 1)


update.key("q", "esc", help="quit")(quit)


def view(m: Counter):
    color = "$success" if m.count >= 0 else "$error"
    return center(
        Panel(
            col(
                markup(f"value: [bold {color}]{m.count}[/]"),
                update.help(),
                gap=1,
            ),
            title="Counter",
            focused=True,
            padding=(1, 3),
        )
    )


if __name__ == "__main__":
    final = App(Counter(), update, view).run()
    print(f"ended at {final.count}")
