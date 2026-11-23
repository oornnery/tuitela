from tela import App, Model, Panel, Update, center, col, markup, quit


class Counter(Model):
    count: int = 0


update = Update()


@update.key("+", "up", help="soma")
def inc(m: Counter) -> Counter:
    return m.set(count=m.count + 1)


@update.key("-", "down", help="subtrai")
def dec(m: Counter) -> Counter:
    return m.set(count=m.count - 1)


update.key("q", "esc", help="sai")(quit)


def view(m: Counter):
    color = "$success" if m.count >= 0 else "$error"
    return center(
        Panel(
            col(
                markup(f"valor: [bold {color}]{m.count}[/]"),
                update.help(),
                gap=1,
            ),
            title="Contador",
            focused=True,
            padding=(1, 3),
        )
    )


if __name__ == "__main__":
    final = App(Counter(), update, view).run()
    print(f"terminou em {final.count}")
