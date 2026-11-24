"""Todo list: add, rename, check, clear the done ones (with confirmation), mouse and themes (ctrl+t)."""

from tuitela import App, Field, Footer, Input, List, ListState, Model, Panel, Text, Update, col, confirm, focus, toast


class Todo(Model):
    title: str
    done: bool = False


class Todos(Model):
    todos: ListState = ListState((Todo("learn tuitela"), Todo("write a todo app", done=True)))
    draft: Field = Field()
    editing: bool = False

    @property
    def done(self) -> int:
        return sum(t.done for t in self.todos.items)


def save(m: Todos, title: str):
    if not title.strip():
        return m
    if m.editing:
        renamed = m.todos.replace(m.todos.current.set(title=title.strip()))
        return m.set(todos=renamed, draft=Field(), editing=False), focus("todos")
    return m.set(todos=m.todos.add(Todo(title.strip())), draft=Field()), toast("task added", "success")


def cancel(m: Todos):
    return m.set(draft=Field(), editing=False), focus("todos")


def toggle(m: Todos, todo: Todo) -> Todos:
    return m.set(todos=m.todos.replace(todo.set(done=not todo.done)))


def remove_done(m: Todos) -> Todos:
    return m.set(todos=m.todos.keep(pending))


def pending(t: Todo) -> bool:
    return not t.done


update = Update()  # app shortcuts; the focused widget gets each key first


@update.key("e", help="rename", when="todos")
def rename(m: Todos):
    return m.set(draft=Field(m.todos.current.title), editing=True), focus("draft")


@update.key("c", help="clear done", when="done")
def clear_done(m: Todos):
    return m, confirm(f"Remove {m.done} done task(s)?", yes="Remove", danger=True, on_yes=remove_done)


def item(t: Todo) -> Text:
    if t.done:
        return Text(("✓ ", "$success"), (t.title, "strike $muted"))
    return Text(("○ ", "$muted"), t.title)


def view(m: Todos):
    return col(
        Panel(List(m.todos, render=item, on_select=toggle, empty="nothing to do"),
              title=f"Tasks · {m.done}/{len(m.todos)} done", grow=1),
        Panel(Input(m.draft, placeholder="new task", on_submit=save, on_cancel=cancel),
              title="rename" if m.editing else "new task"),
        Footer(),
    )


if __name__ == "__main__":
    final = App(Todos(), update, view).run()
    print(f"{final.done}/{len(final.todos)} tasks done")
