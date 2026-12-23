"""Pick a row of a small table: ↑/↓ and enter or a click on a row; a click on a header sorts."""

from tuitela import Footer, Model, Quit, Table, TableState, Update, markup, run_inline

REGIONS = TableState(("region", "city", "latency"),
                     (("us-east", "Virginia", "12 ms"), ("eu-west", "Dublin", "84 ms"),
                      ("sa-east", "São Paulo", "131 ms"), ("ap-south", "Mumbai", "190 ms")))


class Pick(Model):
    rows: TableState = REGIONS
    chosen: tuple | None = None
    cancelled: bool = False


update = Update()


def pick(m: Pick, chosen: tuple) -> Pick:
    raise Quit(m.set(chosen=chosen))


@update.key("esc", "q", "ctrl+c", help="cancel")
def cancel(m: Pick) -> Pick:
    raise Quit(m.set(cancelled=True))


def view(m: Pick):
    if m.cancelled:
        yield markup("[bold]?[/] Region [$muted]cancelled[/]")
        return
    if m.chosen is not None:
        yield markup(f"[bold]?[/] Region [$primary]{m.chosen[0]}[/] [$muted]({m.chosen[1]})[/]")
        return
    yield markup("[bold $primary]?[/] Deploy to which region?")
    yield Table(m.rows, on_pick=pick)
    yield Footer()


def demo() -> None:
    chosen = run_inline(Pick(), update, view).chosen
    print(f"deploying to {chosen[0]}" if chosen else "nothing deployed")
