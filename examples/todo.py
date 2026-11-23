"""Lista de tarefas: adiciona, edita, marca, remove, limpa as feitas (com confirmação), mouse e temas."""

from __future__ import annotations

from tela import (
    App,
    Box,
    Click,
    Confirmed,
    Field,
    Input,
    Key,
    ListView,
    Model,
    Panel,
    Progress,
    Scroll,
    Selection,
    Text,
    Update,
    col,
    confirm,
    markup,
    pick_theme,
    quit,
    remove_at,
    row,
    set_at,
    spacer,
    toast,
)


class Todo(Model):
    title: str
    done: bool = False


INITIAL = (Todo("aprender o tela"), Todo("fazer um TODO app", done=True))


class Todos(Model):
    todos: tuple[Todo, ...] = INITIAL
    sel: Selection = Selection(count=len(INITIAL))
    mode: str = "list"  # "list", "add" ou "edit"
    draft: Field = Field()

    @property
    def done(self) -> int:
        return sum(t.done for t in self.todos)

    @property
    def current(self) -> Todo | None:
        return self.todos[self.sel.index] if self.todos else None

    def with_todos(self, todos: tuple[Todo, ...], index: int | None = None) -> Todos:
        sel = self.sel.resize(len(todos))
        return self.set(todos=todos, sel=sel if index is None else sel.to(index))


update = Update()
listing = lambda m: m.mode == "list"  # noqa: E731
typing = lambda m: m.mode != "list"  # noqa: E731


# ---------------------------------------------------------------- lista


@update.key("up", "k", "down", "j", help="move", when=listing)
def move(m: Todos, key: Key) -> Todos:
    return m.set(sel=m.sel.handle(key))


@update.key(" ", "x", "enter", help="marca", when=listing)
def toggle(m: Todos) -> Todos:
    t = m.current
    return m.with_todos(set_at(m.todos, m.sel.index, t.set(done=not t.done))) if t else m


@update.key("a", help="nova", when=listing)
def add(m: Todos) -> Todos:
    return m.set(mode="add", draft=Field())


@update.key("e", help="edita", when=listing)
def rename(m: Todos) -> Todos:
    return m.set(mode="edit", draft=Field(m.current.title)) if m.current else m


@update.key("d", help="remove", when=listing)
def delete(m: Todos):
    if not m.current:
        return m
    return m.with_todos(remove_at(m.todos, m.sel.index)), toast(f"removida: {m.current.title}", "warning")


@update.key("c", help="limpa feitas", when=listing)
def clear_done(m: Todos):
    if not m.done:
        return m, toast("nenhuma tarefa feita", "info")
    return m, confirm(f"Remover {m.done} tarefa(s) feita(s)?", yes="Remover", danger=True, tag="clear")


@update.on(Confirmed, tag="clear")
def confirmed_clear(m: Todos) -> Todos:
    return m.with_todos(tuple(t for t in m.todos if not t.done))


@update.key("t", help="tema", when=listing)
def theme(m: Todos):
    return m, pick_theme()


update.key("q", help="sai", when=listing)(quit)


@update.on(Click, target=("todos", int))
def click(m: Todos, msg: Click) -> Todos:
    i = msg.target[1]
    return toggle(m) if i == m.sel.index else m.set(sel=m.sel.to(i))


@update.on(Scroll)
def wheel(m: Todos, msg: Scroll) -> Todos:
    return m.set(sel=m.sel.move(msg.delta))


# ---------------------------------------------------------------- campo de texto


@update.key("enter", help="salva", when=typing)
def save(m: Todos):
    title = m.draft.value.strip()
    if not title:
        return m
    if m.mode == "add":
        return m.with_todos(m.todos + (Todo(title),), len(m.todos)).set(mode="list"), toast("tarefa criada", "success")
    return m.with_todos(set_at(m.todos, m.sel.index, m.current.set(title=title))).set(mode="list")


@update.key("esc", help="cancela", when=typing)
def cancel(m: Todos) -> Todos:
    return m.set(mode="list")


@update.on(Key, when=typing)
def type_key(m: Todos, key: Key) -> Todos:
    return m.set(draft=m.draft.handle(key))


# ---------------------------------------------------------------- view


def item(t: Todo) -> Text:
    if t.done:
        return Text(("✓ ", "$success"), (t.title, "strike $muted"))
    return Text(("○ ", "$muted"), t.title)


def view(m: Todos):
    total = len(m.todos)
    header = row(markup("[bold $primary]✓ tela[/] [$muted]· tarefas"), spacer(),
                 Text(f"{m.done}/{total} feitas", style="$muted"))
    body = (ListView(m.todos, m.sel.index, render=item, focused=m.mode == "list", id="todos")
            if m.todos else Text("nada a fazer; aperte a para adicionar", style="$muted"))
    footer = (update.help(m, wrap=False) if m.mode == "list"
              else Panel(Input(m.draft, placeholder="título da tarefa"), title="nova" if m.mode == "add" else "editar",
                         focused=True))
    return Box(col(
        header,
        Progress(m.done / total if total else 0, style="$success", label=True),
        Panel(body, title="Tarefas", focused=m.mode == "list", grow=1),
        footer,
        gap=1,
    ), padding=(1, 2))


if __name__ == "__main__":
    final = App(Todos(), update, view).run()
    print(f"{final.done}/{len(final.todos)} tarefas feitas")
