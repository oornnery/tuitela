"""Todo list: add, rename, check, delete (with undo), clear the done ones (with confirmation), mouse and themes
(ctrl+t)."""

from tuitela import App, Field, Footer, Input, List, ListState, Model, Panel, Text, Update, fx, insert_at, remove_at


class Todo(Model):
    title: str
    done: bool = False


class Todos(Model):
    todos: ListState = ListState((Todo("learn tuitela"), Todo("write a todo app", done=True)))
    draft: Field = Field()
    renaming: int | None = None  # the place of the task being renamed; the mark may move meanwhile
    removed: tuple[int, Todo] | None = None  # the last task deleted and its place: what undo brings back

    @property
    def editing(self) -> bool:
        return self.renaming is not None

    @property
    def done(self) -> int:
        return sum(t.done for t in self.todos.items)


def save(m: Todos, title: str):
    if not title.strip():
        return m
    if m.renaming is not None:
        renamed = m.todos.items[m.renaming].set(title=title.strip())
        return m.set(todos=m.todos.replace(renamed, m.renaming), draft=Field(), renaming=None), fx.focus("todos")
    return m.set(todos=m.todos.add(Todo(title.strip())), draft=Field()), fx.toast("task added", "success")


def cancel(m: Todos):
    return m.set(draft=Field(), renaming=None), fx.focus("todos")


def toggle(m: Todos, todo: Todo) -> Todos:
    return m.set(todos=m.todos.replace(todo.set(done=not todo.done)))


def remove_done(m: Todos) -> Todos:
    return m.set(todos=m.todos.with_items(tuple(t for t in m.todos.items if not t.done)))


update = Update()  # app shortcuts; the focused widget gets each key first


@update.key("e", help="rename", when="todos")
def rename(m: Todos):
    return m.set(draft=Field(m.todos.current.title), renaming=m.todos.index), fx.focus("draft")


@update.key("n", help="new")
def new(m: Todos):
    return m, fx.focus("draft")


@update.key("x", help="delete", when="todos", unless="editing")
def delete(m: Todos):
    i, todo = m.todos.index, m.todos.current
    left = m.set(todos=m.todos.with_items(remove_at(m.todos.items, i)), removed=(i, todo))
    return left, fx.toast(f"deleted: {todo.title} (u brings it back)")


@update.key("u", help="undo", when="removed", unless="editing")
def undo(m: Todos) -> Todos:
    if m.removed is None:
        return m
    i, todo = m.removed
    return m.set(todos=m.todos.with_items(insert_at(m.todos.items, i, todo)).to(i), removed=None)


@update.key("c", help="clear done", when="done", unless="editing")
def clear_done(m: Todos):
    tasks = "task" if m.done == 1 else "tasks"
    return m, fx.confirm(f"Remove {m.done} done {tasks}?", yes="Remove", danger=True, on_yes=remove_done)


def item(t: Todo) -> Text:
    if t.done:
        return Text(("✓ ", "$success"), (t.title, "strike $muted"))
    return Text(("○ ", "$muted"), t.title)


def view(m: Todos):
    with Panel(title="Tasks", subtitle=f"{m.done}/{len(m.todos)} done", grow=1):
        yield List(m.todos, render=item, on_pick=toggle, empty="nothing to do: n adds a task")
    with Panel(title="rename" if m.editing else "new task"):
        yield Input(m.draft, placeholder="new task", on_submit=save, on_cancel=cancel)
    yield Footer()


if __name__ == "__main__":
    final = App(Todos(), update, view).run()
    print(f"{final.done}/{len(final.todos)} tasks done")
