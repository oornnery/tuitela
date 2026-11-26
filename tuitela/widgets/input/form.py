"""Declarative form: a `FormState` built from `FormItem`s and the `Form` widget that draws it.

    class Signup(Model):
        form: FormState = FormState((
            FormItem("email", "E-mail", required=True, validate=check_email),
            FormItem("plan", "Plan", "choice", options=("free", "pro")),
            FormItem("terms", "I accept the terms", "check", required=True),
        ))

    def send(m, values):                    # called with the values of a valid submit
        return m.set(form=m.form.reset()), toast(f"welcome {values['email']}")

    def view(m):
        return Form(m.form, on_submit=send)

Keys: tab/shift+tab (and ↑/↓ outside a multiline text) move between fields, space toggles a check or switch,
↑/↓ or ←/→ (and space) change a choice, ↑/↓ walk the options of a multi and space checks one, ←/→ a number,
enter on the last field or on the button (or ctrl+s anywhere) submits. Errors show once a field was left or
after a submit attempt.

A form in steps: give each item the name of its `page`. The form shows a `Stepper` of the pages and one page at
a time, with Back and Next; Next (enter on the page's last field, ctrl+s) checks the page's fields before going
on, and only the last page submits.

    FormItem("name", "Name", required=True, page="Account")
    FormItem("extras", "Extras", "multi", options=("backups", "support"), maximum=1, page="Plan")
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from itertools import groupby
from typing import Any, get_args

from ...core.keys import PICK_KEYS, Click, Key, Paste
from ...core.state import Field, Model, set_at
from ...layout.box import Box
from ...layout.stack import Spacer
from ...render.buffer import Buffer
from ...render.geometry import Rect
from ...render.node import UNSET, Col, Component, Node, Row, Text, Widget, key_path
from ...render.options import FieldKind
from ...render.text import str_width
from ..data.list import List, ListState
from ..feedback.stepper import Stepper
from .button import Button
from .choice import RadioGroup
from .field import Input, TextArea
from .slider import Slider, slide
from .toggle import Checkbox, Switch

KINDS = get_args(FieldKind)
TEXT_KINDS = ("text", "textarea")
TOGGLE_KINDS = ("check", "switch")
OPTION_KINDS = ("choice", "multi")  # options stacked one per row
TEXTAREA_ROWS = 3
SUBMIT_KEYS = ("ctrl+s",)
NEXT_KEYS = ("tab", "down")
PREV_KEYS = ("shift+tab", "up")
REQUIRED = "required"
SUBMIT = "submit"  # the button's target: (id, "submit")
BACK = "back"  # the Back button's target in a form in steps: (id, "back")
NEXT_LABEL, BACK_LABEL = "Next", "Back"
BUTTON_WIDTH = 12
BUTTON_PAD = 4  # "[ " and " ]" around the label


@dataclass(frozen=True)
class FormItem:
    """One form field. `kind`: "text", "textarea", "check", "switch", "choice" (with `options`), "multi" (a
    checkbox per option; its value is the tuple of the checked ones, between `minimum` and `maximum` of them) or
    "number" (a slider from `minimum` to `maximum`). `validate(value)` returns an error text or None; `value` is
    the start. `page` names the page of a form in steps.

        FormItem("name", "Name", required=True, placeholder="your name", max_length=40)
        FormItem("age", "Age", "number", minimum=18, maximum=99)
        FormItem("extras", "Extras", "multi", options=("backups", "support"), value=("backups",))
    """

    name: str
    label: str
    kind: FieldKind = "text"
    required: bool = False
    validate: Callable[[Any], str | None] | None = field(default=None, compare=False)
    placeholder: str = ""
    password: bool = False
    max_length: int | None = None
    allowed: str | None = None  # regex of ONE accepted character, as in `Field`
    options: tuple[str, ...] = ()
    minimum: float = 0
    maximum: float = 100
    step: float = 1
    hint: str | None = None
    value: Any = None
    page: str = ""

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown form item kind: {self.kind!r} (options: {', '.join(KINDS)})")
        if not isinstance(self.name, str) or not self.name or self.name in (SUBMIT, BACK):
            raise ValueError(f"invalid form item name: {self.name!r}")
        object.__setattr__(self, "options", tuple(self.options))
        if self.kind in ("choice", "multi") and not self.options:
            raise ValueError(f"choice {self.name!r} needs options")
        if self.kind == "number" and self.maximum <= self.minimum:
            raise ValueError(f"number {self.name!r}: maximum must be greater than minimum")

    def start(self) -> Any:
        """The input state at the start: a Field, a bool, an option index, a ListState or a number."""
        match self.kind:
            case "multi":
                chosen = self.value or ()
                return ListState(self.options, chosen=frozenset(i for i, o in enumerate(self.options) if o in chosen))
            case "text" | "textarea":
                return Field(self.value or "", multiline=self.kind == "textarea", max_length=self.max_length,
                             allowed=self.allowed)
            case "check" | "switch":
                return bool(self.value)
            case "choice":
                return self.options.index(self.value) if self.value in self.options else 0
        return min(self.maximum, max(self.minimum, self.minimum if self.value is None else self.value))

    def output(self, state: Any) -> Any:
        """The value an app sees: text, bool, the chosen option (a tuple of them for a multi) or the number."""
        if self.kind in TEXT_KINDS:
            return state.value
        if self.kind == "multi":
            return state.chosen_items
        return self.options[state] if self.kind == "choice" else state

    def check(self, value: Any) -> str | None:
        """Error for this value, or None."""
        if self.kind == "multi" and len(value) < self.minimum:
            return f"choose at least {self.minimum:g}"
        if self.kind == "multi" and len(value) > self.maximum:
            return f"choose at most {self.maximum:g}"
        empty = value is False or value == () or (isinstance(value, str) and not value.strip())
        if empty:
            return REQUIRED if self.required else None
        return self.validate(value) if self.validate is not None else None


class FormState(Model):
    """The form's inputs, focus and validation, drawn by `Form(state, on_submit=...)`.

        FormState((FormItem("name", "Name", required=True), FormItem("news", "Newsletter", "switch")))

    `handles`/`handle` take the `tag` of the click targets of the `Form` that draws it. With items on pages,
    `pages` names them and `page` is the one shown.
    """

    items: tuple[FormItem, ...]
    submit: str = "Submit"  # the button's label
    inputs: tuple = ()  # one state per item (filled from the items)
    focus: int = 0  # item index; len(items) is the main button, len(items) + 1 the Back button
    touched: frozenset[str] = frozenset()  # fields the user has left
    tried: bool = False  # a submit was attempted
    page: int = 0  # the page shown (a form in steps)
    keeps = ("tab",)  # tab walks the fields; `Form` lets it leave at the ends
    hints = (("tab", "next field"), ("ctrl+s", "submit"))

    def __post_init__(self) -> None:
        items = tuple(self.items)
        names = [item.name for item in items]
        if not items or len(set(names)) != len(names):
            raise ValueError(f"FormState needs items with unique names (got {', '.join(names)})")
        _check_pages(items)
        object.__setattr__(self, "items", items)
        if not self.inputs:
            object.__setattr__(self, "inputs", tuple(item.start() for item in items))

    # ------------------------------------------------------------ reading

    @property
    def values(self) -> dict[str, Any]:
        return {item.name: item.output(state) for item, state in zip(self.items, self.inputs, strict=True)}

    @property
    def errors(self) -> dict[str, str]:
        """Every current error (shown or not)."""
        found = {item.name: item.check(value) for item, value in zip(self.items, self.values.values(), strict=True)}
        return {name: error for name, error in found.items() if error is not None}

    @property
    def valid(self) -> bool:
        return not self.errors

    @property
    def current(self) -> FormItem | None:
        """The focused item (None on a button)."""
        return self.items[self.focus] if self.focus < len(self.items) else None

    @property
    def typing(self) -> bool:
        """The focused item takes text (letters are not shortcuts there)."""
        return self._text() is not None

    @property
    def pages(self) -> tuple[str, ...]:
        """The names of the pages, in order (empty: the whole form at once)."""
        return tuple(dict.fromkeys(item.page for item in self.items)) if self.items[0].page else ()

    @property
    def last_page(self) -> bool:
        """The page shown is the last one (or the form has no pages): its main button submits."""
        return self.page >= len(self.pages) - 1

    @property
    def span(self) -> tuple[int, int]:
        """(first, end) indices of the items of the page shown."""
        if not self.pages:
            return 0, len(self.items)
        shown = [i for i, item in enumerate(self.items) if item.page == self.pages[self.page]]
        return shown[0], shown[-1] + 1

    @property
    def order(self) -> tuple[int, ...]:
        """The focus positions of the page shown, in tab order: its fields, Back (after the first page), the main
        button."""
        first, end = self.span
        back = (len(self.items) + 1,) if self.page else ()
        return (*range(first, end), *back, len(self.items))

    def shown_error(self, name: str) -> str | None:
        """The error the view shows: only after the field was left or after a submit attempt."""
        return self.errors.get(name) if self.tried or name in self.touched else None

    def reset(self) -> FormState:
        """The form as it started (same items and button)."""
        return FormState(self.items, submit=self.submit)

    # ------------------------------------------------------------ messages

    def handles(self, msg: Any, tag: Hashable | None = None) -> bool:
        """`tag` names the click targets `(tag, name)` (None: no clicks)."""
        if isinstance(msg, Click):
            return self._clicked(msg.target, tag) is not None
        if isinstance(msg, Paste):
            return self._text() is not None
        name = getattr(msg, "name", None)
        return isinstance(msg, Key) and name is not None and (self._pressed(msg) is not None or
                                                               self._key(name) is not self)

    def handle(self, msg: Any, tag: Hashable | None = None) -> FormState:
        pressed = self._pressed(msg, tag)
        if pressed == BACK:
            return self._turn(self.page - 1)
        if pressed == SUBMIT:
            return self._attempt() if self.last_page else self._next()
        if isinstance(msg, Click):
            return self._click(msg.target, tag)
        if isinstance(msg, Paste):
            text = self._text()
            return self._put(text.handle(msg)) if text is not None else self
        name = getattr(msg, "name", None)
        return self._key(name) if isinstance(msg, Key) and name is not None else self

    def go(self, index: int) -> FormState:
        """Focus the item at `index` (len(items): the main button); the field left becomes touched."""
        left = self.current
        touched = self.touched | {left.name} if left is not None and index != self.focus else self.touched
        return self.set(focus=index, touched=touched)

    def submits(self, msg: Any, tag: Hashable | None = None) -> bool:
        """True when `msg` is a submit attempt (valid or not): the main button pressed on the last page."""
        return self.last_page and self._pressed(msg, tag) == SUBMIT

    # ------------------------------------------------------------ internals

    def _text(self) -> Field | None:
        state = self.inputs[self.focus] if self.focus < len(self.items) else None
        return state if isinstance(state, Field) else None

    def _walk(self, step: int) -> FormState:
        """The focus moved `step` places in the tab order of the page shown (it wraps)."""
        order = self.order
        here = order.index(self.focus) if self.focus in order else 0
        return self.go(order[(here + step) % len(order)])

    def _pressed(self, msg: Any, tag: Hashable | None = None) -> str | None:
        """SUBMIT when `msg` presses the main button (Submit or Next: also enter on the page's last field and
        ctrl+s anywhere), BACK when it presses Back, else None."""
        if isinstance(msg, Click):
            clicked = self._clicked(msg.target, tag)
            return clicked[0] if clicked in ((SUBMIT, None), (BACK, None)) else None
        name = getattr(msg, "name", None) if isinstance(msg, Key) else None
        if self.focus == len(self.items) + 1:
            return BACK if name in PICK_KEYS else None
        item = self.current
        on_last = self.focus == self.span[1] - 1 and item is not None and item.kind != "textarea"
        main = name in SUBMIT_KEYS or (name == "enter" and (item is None or on_last)) or (name == " " and item is None)
        return SUBMIT if main else None

    def _attempt(self) -> FormState:
        """A submit: errors become visible and the focus goes to the first wrong field (on its page)."""
        tried = self.set(tried=True)
        wrong = [i for i, item in enumerate(self.items) if item.name in self.errors]
        if not wrong:
            return tried
        pages = self.pages
        return tried.set(focus=wrong[0], page=pages.index(self.items[wrong[0]].page) if pages else 0)

    def _next(self) -> FormState:
        """Next: the page's errors become visible, and the next page shows when it has none."""
        first, end = self.span
        touched = self.touched | {item.name for item in self.items[first:end]}
        wrong = [i for i in range(first, end) if self.items[i].name in self.errors]
        if wrong:
            return self.set(touched=touched, focus=wrong[0])
        return self.set(touched=touched)._turn(self.page + 1)

    def _turn(self, page: int) -> FormState:
        """The page `page` shown, the focus on its first field."""
        turned = self.set(page=page)
        return turned.set(focus=turned.span[0])

    def _put(self, value: Any) -> FormState:
        """The focused item's input replaced by `value`."""
        return self.set(inputs=set_at(self.inputs, self.focus, value))

    def _key(self, name: str) -> FormState:
        """The form after a key (itself when the key is not for the form)."""
        item, text = self.current, self._text()
        if name in ("tab", "shift+tab"):  # before the field: a multiline field would insert the tab
            return self._walk(1 if name == "tab" else -1)
        if text is not None and text.handles(Key(name)):
            return self._put(text.handle(Key(name)))
        walked = self._walk_options(item, name) if item is not None and item.kind in OPTION_KINDS else None
        if walked is not None:
            return walked
        if name in NEXT_KEYS or name == "enter":
            return self._walk(1)
        if name in PREV_KEYS:
            return self._walk(-1)
        return self._change(item, name) if item is not None else self

    def _walk_options(self, item: Any, name: str) -> FormState | None:
        """The options of a choice or a multi are stacked, so ↑/↓ walk them first (at the first or the last one
        they leave the field); space goes to the next option of a choice and checks the marked one of a multi.
        None: the key is not one of these."""
        state, last = self.inputs[self.focus], len(item.options) - 1
        option = state.index if item.kind == "multi" else state
        step = {"up": -1, "down": 1}.get(name, 0)
        if step and 0 <= option + step <= last:
            return self._put(state.to(option + step) if item.kind == "multi" else option + step)
        if name != " ":
            return None
        return self._put(state.toggle()) if item.kind == "multi" else self._put((option + 1) % len(item.options))

    def _change(self, item: Any, name: str) -> FormState:
        """A key that changes the value of the focused field: space on a toggle, ←/→ on a choice, the keys of
        a slider on a number."""
        value = self.inputs[self.focus]
        if item.kind in TOGGLE_KINDS and name == " ":
            return self._put(not value).set(touched=self.touched | {item.name})
        if item.kind == "choice" and name in ("left", "right"):
            return self._put((value + (1 if name == "right" else -1)) % len(item.options))
        if item.kind == "number":
            moved = slide(value, Key(name), minimum=item.minimum, maximum=item.maximum, step=item.step)
            return self._put(moved) if moved != value else self
        return self

    def _clicked(self, target: Any, tag: Hashable | None) -> tuple[str, Any] | None:
        """(item name, "submit" or "back", extra) for a target of this form: (tag, name) or ((tag, name), extra)."""
        if tag is None or not isinstance(target, tuple) or len(target) != 2:
            return None
        if target[0] == tag and isinstance(target[1], str):
            return target[1], None
        inner = target[0]
        if isinstance(inner, tuple) and len(inner) == 2 and inner[0] == tag and isinstance(inner[1], str):
            return inner[1], target[1]
        return None

    def _click(self, target: Any, tag: Hashable | None) -> FormState:
        clicked = self._clicked(target, tag)
        names = [item.name for item in self.items]
        if clicked is None or clicked[0] not in names:
            return self
        name, extra = clicked
        focused, item = self.go(names.index(name)), self.items[names.index(name)]
        if item.kind in TOGGLE_KINDS:
            return focused._key(" ")
        if extra is not None and item.kind == "multi":
            return focused._put(focused.inputs[focused.focus].to(extra).toggle())
        if extra is not None and item.kind in ("choice", "number"):
            return focused._put(extra)
        return focused


def _check_pages(items: tuple[FormItem, ...]) -> None:
    """Every item has a page or none has, and the items of a page are together."""
    named = [bool(item.page) for item in items]
    if any(named) and not all(named):
        raise ValueError("FormState: give every item a page, or none")
    runs = [page for page, _ in groupby(item.page for item in items)]
    if len(runs) != len(set(runs)):
        raise ValueError(f"FormState: the items of a page must be together (got {', '.join(runs)})")


class Form(Widget):
    """Draws a `FormState`: each field with its label and error, then the submit button. A form in steps shows
    a `Stepper`, the fields of the page shown, Back (after the first page) and Next (Submit on the last page).

        Form(m.signup, on_submit=send)        # send(m, values) on a valid submit

    The whole form is one widget in the App's focus: tab/shift+tab walk its fields and leave it after the
    button (before the first field), so the tab order reads top to bottom. A click on a field focuses it, on a
    toggle or option changes it, on the button submits. The click targets are `(tag, name)` per field,
    `(tag, "submit")` for the main button and `(tag, "back")` for Back, the tag being the `id` if given, else the
    widget.
    """

    __slots__ = ("form_id",)
    default_focus = True  # drawn without an App, the form's own focus shows

    def __init__(self, state: FormState, *, on_submit: Callable | None = None, value: Any = UNSET,
                 key: Hashable | None = None, **layout) -> None:
        form_id = layout.pop("id", None)  # names the targets of the parts; the form itself is no target
        super().__init__(state=state, key=key, value=value, on={"submit": on_submit}, **layout)
        self.form_id = form_id

    def _tag(self) -> Hashable:
        return self.form_id if self.form_id is not None else self

    def _leaves(self, name: str | None) -> bool:
        """tab on the main button or shift+tab on the first field: the key moves the App's focus out of the form."""
        order, focus = self.state.order, self.state.focus
        return (name == "tab" and focus == order[-1]) or (name == "shift+tab" and focus == order[0])

    def handles(self, msg: Any) -> bool:
        return not self._leaves(getattr(msg, "name", None)) and self.state.handles(msg, self._tag())

    def react(self, msg: Any) -> tuple[Any, tuple[tuple[str, Any], ...]]:
        state, tag = self.state, self._tag()
        new = state.handle(msg, tag)
        return new, ((("submit", new.values),) if state.submits(msg, tag) and new.valid else ())

    def _target(self, name: str) -> Hashable:
        return self._tag(), name

    def _input(self, item: FormItem, value: Any, on: bool) -> Node:
        match item.kind:
            case "text":
                return Input(value, placeholder=item.placeholder, password=item.password).pin(on)
            case "textarea":
                return TextArea(value, placeholder=item.placeholder, height=TEXTAREA_ROWS).pin(on)
            case "choice":
                return RadioGroup(item.options, value, id=self._target(item.name)).pin(on)
            case "multi":
                return List(value, multi=True, id=self._target(item.name)).pin(on)
        return Slider(value, minimum=item.minimum, maximum=item.maximum, id=self._target(item.name)).pin(on)

    def _item(self, i: int, item: FormItem) -> Node:
        on = self.focused and self.state.focus == i
        value, error = self.state.inputs[i], self.state.shown_error(item.name)
        target = self._target(item.name)
        if item.kind in TOGGLE_KINDS:
            toggle = (Checkbox(value, item.label) if item.kind == "check" else Switch(value, item.label)).pin(on)
            note = Text(f"✗ {error}", style="$error") if error else Text(item.hint or "", style="$muted")
            return Col(Box(toggle, id=target), note) if error or item.hint else Box(toggle, id=target)
        return FormField(item.label, self._input(item, value, on), hint=item.hint, error=error,
                         required=item.required, id=target,
                         counter=(len(value.value), item.max_length) if item.kind in TEXT_KINDS and item.max_length
                         else None)

    def _buttons(self) -> Row:
        """Back (after the first page) and the main button: Next, or the submit label on the last page."""
        state, end = self.state, len(self.state.items)
        label = state.submit if state.last_page else NEXT_LABEL
        main = Button(label, variant="primary", width=max(BUTTON_WIDTH, str_width(label) + BUTTON_PAD),
                      id=self._target(SUBMIT)).pin(self.focused and state.focus == end)
        if not state.page:
            return Row(main)
        on_back = self.focused and state.focus == end + 1
        back = Button(BACK_LABEL, width=BUTTON_WIDTH, id=self._target(BACK)).pin(on_back)
        return Row(back, main, gap=1)

    def _tree(self) -> Node:
        state = self.state
        head = (Stepper(state.pages, state.page).pin(False),) if state.pages else ()
        fields = (self._item(i, state.items[i]) for i in range(*state.span))
        return Col(*head, *fields, self._buttons(), gap=1)

    def _measure(self, max_w: int) -> tuple[int, int]:
        return self._tree().measure(max_w)

    def _render(self, buf: Buffer, rect: Rect) -> None:
        self._tree().render(buf, rect)


class FormField(Component):
    """Full form field: label, box (border changes with focus or error), hint/error and counter.

        FormField("E-mail", Input(m.email), hint="we never share it", error=m.error, required=True,
                  counter=(len(m.email.value), 60))

    It lights up when the App's focus is on its widget (or when the widget is pinned focused).
    """

    __slots__ = ("counter", "error", "focused", "hint", "label", "required", "widget")

    def __init__(self, label: str, widget: Node, *, hint: str | None = None, error: str | None = None,
                 required: bool = False, counter: tuple[int, int] | None = None,
                 **layout) -> None:
        super().__init__(**layout)
        self.label = label
        self.widget = widget
        self.hint = hint
        self.error = error
        self.focused = False
        self.required = required
        self.counter = counter

    def _lit(self, buf: Buffer) -> bool:
        """The widget inside is pinned focused, or the App's focus is on it (known before drawing it, from its
        state or key)."""
        widget, ctx = self.widget, buf.ctx
        if not isinstance(widget, Widget):
            return False
        if widget.pinned is not None:
            return widget.pinned
        if ctx is None or not widget.wired():
            return False
        path = ctx.paths.get(id(widget.state)) if widget.state is not None else None
        key = path if path is not None else key_path(widget.key) if widget.key is not None else None
        return key is not None and key == ctx.focus

    def _render(self, buf: Buffer, rect: Rect) -> None:
        lit = self._lit(buf)
        if lit != self.focused:
            self.focused, self._built = lit, None
        super()._render(buf, rect)

    def build(self) -> Node:
        color = "$error" if self.error else "$primary" if self.focused else "$border"
        label = Text((self.label, "bold" if self.focused else "$fg"), (" *" if self.required else "", "$error"))
        top = [label, Spacer()]
        if self.counter is not None:
            used, limit = self.counter
            top.append(Text(f"{used}/{limit}", style="$error" if used > limit else "$muted"))
        parts: list[Node] = [Row(*top), Box(self.widget, border=True, border_style=color, padding=(0, 1))]
        if self.error:
            parts.append(Text(f"✗ {self.error}", style="$error"))
        elif self.hint:
            parts.append(Text(self.hint, style="$muted"))
        return Col(*parts)
