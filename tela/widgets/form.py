"""Declarative form: a `FormState` built from `FormItem`s and the `Form` widget that draws it.

    class Signup(Model):
        form: FormState = FormState((
            FormItem("email", "E-mail", required=True, validate=lambda v: None if "@" in v else "invalid e-mail"),
            FormItem("plan", "Plan", "choice", options=("free", "pro")),
            FormItem("terms", "I accept the terms", "check", required=True),
        ), id="signup")

    update = Update()

    @update.on((Key, Click))                # before the bind: a valid submit gives the values
    def send(m, msg):
        values = m.form.submitted(msg)
        return (m.set(form=m.form.reset()), toast(f"welcome {values['email']}")) if values else None

    update.bind("form")                     # typing, focus, toggles, choices and clicks
    App(Signup(), update, lambda m: Form(m.form)).run()

Keys: tab/shift+tab (and ↑/↓ outside a multiline text) move between fields, space toggles a check or switch,
↑/↓ or ←/→ (and space) change a choice, ←/→ a number, enter on the last field or on the button (or
ctrl+s anywhere) submits.
Errors show once a field was left or after a submit attempt; `submitted(msg)` gives the values of a valid submit.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from typing import Any

from ..core.keys import Click, Key, Paste
from ..core.state import Field, Model, set_at
from ..layout.box import Box
from ..layout.stack import col, row
from ..render.node import Component, Node, Text
from ..render.text import str_width
from .choices import RadioGroup
from .controls import Slider, slide
from .forms import Button, Checkbox, FormField, Input, Switch, TextArea

KINDS = ("text", "textarea", "check", "switch", "choice", "number")
TEXT_KINDS = ("text", "textarea")
TOGGLE_KINDS = ("check", "switch")
TEXTAREA_ROWS = 3
SUBMIT_KEYS = ("ctrl+s",)
NEXT_KEYS = ("tab", "down")
PREV_KEYS = ("shift+tab", "up")
REQUIRED = "required"
SUBMIT = "submit"  # the button's target: (id, "submit")
BUTTON_WIDTH = 12
BUTTON_PAD = 4  # "[ " and " ]" around the label


@dataclass(frozen=True)
class FormItem:
    """One form field. `kind`: "text", "textarea", "check", "switch", "choice" (with `options`) or "number"
    (a slider from `minimum` to `maximum`). `validate(value)` returns an error text or None; `value` is the start.

        FormItem("name", "Name", required=True, placeholder="your name", max_length=40)
        FormItem("age", "Age", "number", minimum=18, maximum=99)
    """

    name: str
    label: str
    kind: str = "text"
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

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown form item kind: {self.kind!r} (options: {', '.join(KINDS)})")
        if not isinstance(self.name, str) or not self.name or self.name == SUBMIT:
            raise ValueError(f"invalid form item name: {self.name!r}")
        object.__setattr__(self, "options", tuple(self.options))
        if self.kind == "choice" and not self.options:
            raise ValueError(f"choice {self.name!r} needs options")
        if self.kind == "number" and self.maximum <= self.minimum:
            raise ValueError(f"number {self.name!r}: maximum must be greater than minimum")

    def start(self) -> Any:
        """The input state at the start: a Field, a bool, an option index or a number."""
        match self.kind:
            case "text" | "textarea":
                return Field(self.value or "", multiline=self.kind == "textarea", max_length=self.max_length,
                             allowed=self.allowed)
            case "check" | "switch":
                return bool(self.value)
            case "choice":
                return self.options.index(self.value) if self.value in self.options else 0
        return min(self.maximum, max(self.minimum, self.minimum if self.value is None else self.value))

    def output(self, state: Any) -> Any:
        """The value an app sees: text, bool, the chosen option or the number."""
        if self.kind in TEXT_KINDS:
            return state.value
        return self.options[state] if self.kind == "choice" else state

    def check(self, value: Any) -> str | None:
        """Error for this value, or None."""
        empty = value is False or (isinstance(value, str) and not value.strip())
        if empty:
            return REQUIRED if self.required else None
        return self.validate(value) if self.validate is not None else None


class FormState(Model):
    """The form's inputs, focus and validation. Use with `update.bind(name)`; `id` makes clicks work.

        FormState((FormItem("name", "Name", required=True), FormItem("news", "Newsletter", "switch")), id="f")
    """

    items: tuple[FormItem, ...]
    id: Hashable | None = None
    submit: str = "Submit"  # the button's label
    inputs: tuple = ()  # one state per item (filled from the items)
    focus: int = 0  # item index; len(items) is the button
    touched: frozenset[str] = frozenset()  # fields the user has left
    tried: bool = False  # a submit was attempted

    def __post_init__(self) -> None:
        items = tuple(self.items)
        names = [item.name for item in items]
        if not items or len(set(names)) != len(names):
            raise ValueError(f"FormState needs items with unique names (got {', '.join(names)})")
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
        """The focused item (None on the submit button)."""
        return self.items[self.focus] if self.focus < len(self.items) else None

    @property
    def typing(self) -> bool:
        """The focused item takes text (letters are not shortcuts there)."""
        return self._text() is not None

    def shown_error(self, name: str) -> str | None:
        """The error the view shows: only after the field was left or after a submit attempt."""
        return self.errors.get(name) if self.tried or name in self.touched else None

    def submitted(self, msg: Any) -> dict[str, Any] | None:
        """The values when `msg` submits a valid form, else None. Check it before `bind` handles the message."""
        return self.values if self._submits(msg) and self.valid else None

    def reset(self) -> FormState:
        """The form as it started (same items and id)."""
        return FormState(self.items, self.id, self.submit)

    # ------------------------------------------------------------ messages

    def handles(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._clicked(msg.target) is not None
        if isinstance(msg, Paste):
            return self._text() is not None
        name = getattr(msg, "name", None)
        return isinstance(msg, Key) and name is not None and (self._submits(msg) or self._key(name) is not self)

    def handle(self, msg: Any) -> FormState:
        if self._submits(msg):
            return self._attempt()
        if isinstance(msg, Click):
            return self._click(msg.target)
        if isinstance(msg, Paste):
            return self._edit(lambda f: f.handle(msg)) if self._text() is not None else self
        name = getattr(msg, "name", None)
        return self._key(name) if isinstance(msg, Key) and name is not None else self

    def go(self, index: int) -> FormState:
        """Focus the item at `index` (len(items): the button); the field left becomes touched."""
        index %= len(self.items) + 1
        left = self.current
        touched = self.touched | {left.name} if left is not None and index != self.focus else self.touched
        return self.set(focus=index, touched=touched)

    # ------------------------------------------------------------ internals

    def _text(self) -> Field | None:
        state = self.inputs[self.focus] if self.focus < len(self.items) else None
        return state if isinstance(state, Field) else None

    def _submits(self, msg: Any) -> bool:
        if isinstance(msg, Click):
            return self._clicked(msg.target) == (SUBMIT, None)
        name = getattr(msg, "name", None) if isinstance(msg, Key) else None
        item = self.current
        on_last = self.focus == len(self.items) - 1 and item is not None and item.kind != "textarea"
        return name in SUBMIT_KEYS or (name == "enter" and (item is None or on_last)) or (name == " " and item is None)

    def _attempt(self) -> FormState:
        """A submit: errors become visible and the focus goes to the first wrong field."""
        tried = self.set(tried=True)
        wrong = [i for i, item in enumerate(self.items) if item.name in self.errors]
        return tried.set(focus=wrong[0]) if wrong else tried

    def _edit(self, change: Callable[[Any], Any]) -> FormState:
        return self.set(inputs=set_at(self.inputs, self.focus, change(self.inputs[self.focus])))

    def _key(self, name: str) -> FormState:
        """The form after a key (itself when the key is not for the form)."""
        item, text = self.current, self._text()
        if name in ("tab", "shift+tab"):  # before the field: a multiline field would insert the tab
            return self.go(self.focus + (1 if name == "tab" else -1))
        if text is not None and text.handles(Key(name)):
            return self._edit(lambda f: f.handle(Key(name)))
        if item is not None and item.kind == "choice":
            # the options are stacked, so ↑/↓ walk them first; at the first or last one they leave the field
            option, last = self.inputs[self.focus], len(item.options) - 1
            step = {"up": -1, "down": 1}.get(name, 0)
            if step and 0 <= option + step <= last:
                return self._edit(lambda i: i + step)
            if name == " ":
                return self._edit(lambda i: (i + 1) % len(item.options))
        if name in NEXT_KEYS or name == "enter":
            return self.go(self.focus + 1)
        if name in PREV_KEYS:
            return self.go(self.focus - 1)
        if item is None:
            return self
        if item.kind in TOGGLE_KINDS and name == " ":
            return self._edit(lambda on: not on).set(touched=self.touched | {item.name})
        if item.kind == "choice" and name in ("left", "right"):
            return self._edit(lambda i: (i + (1 if name == "right" else -1)) % len(item.options))
        if item.kind == "number":
            moved = slide(self.inputs[self.focus], Key(name), minimum=item.minimum, maximum=item.maximum,
                          step=item.step)
            return self._edit(lambda _: moved) if moved != self.inputs[self.focus] else self
        return self

    def _clicked(self, target: Any) -> tuple[str, Any] | None:
        """(item name or "submit", extra) for a target of this form: (id, name) or ((id, name), option/value)."""
        if self.id is None or not isinstance(target, tuple) or len(target) != 2:
            return None
        if target[0] == self.id and isinstance(target[1], str):
            return target[1], None
        inner = target[0]
        if isinstance(inner, tuple) and len(inner) == 2 and inner[0] == self.id and isinstance(inner[1], str):
            return inner[1], target[1]
        return None

    def _click(self, target: Any) -> FormState:
        clicked = self._clicked(target)
        names = [item.name for item in self.items]
        if clicked is None or clicked[0] not in names:
            return self
        name, extra = clicked
        focused, item = self.go(names.index(name)), self.items[names.index(name)]
        if item.kind in TOGGLE_KINDS:
            return focused._key(" ")
        if extra is not None and item.kind in ("choice", "number"):
            return focused._edit(lambda _: extra)
        return focused


class Form(Component):
    """Draws a `FormState`: each field with its label and error, then the submit button.
    Targets (with the state's `id`, or `id=` here): `(id, name)` per field, `(id, "submit")` for the button.

        Form(m.form, focused=ctx.focused)
    """

    __slots__ = ("focused", "form_id", "state")

    def __init__(self, state: FormState, *, focused: bool = True, **layout) -> None:
        form_id = layout.pop("id", state.id)
        super().__init__(**layout)
        self.state, self.focused, self.form_id = state, focused, form_id

    def _target(self, name: str) -> Hashable | None:
        return None if self.form_id is None else (self.form_id, name)

    def _input(self, item: FormItem, value: Any, on: bool) -> Node:
        match item.kind:
            case "text":
                return Input(value, placeholder=item.placeholder, password=item.password, focused=on)
            case "textarea":
                return TextArea(value, placeholder=item.placeholder, focused=on, height=TEXTAREA_ROWS)
            case "choice":
                return RadioGroup(item.options, value, focused=on, id=self._target(item.name))
        return Slider(value, minimum=item.minimum, maximum=item.maximum, focused=on, id=self._target(item.name))

    def _item(self, i: int, item: FormItem) -> Node:
        on = self.focused and self.state.focus == i
        value, error = self.state.inputs[i], self.state.shown_error(item.name)
        target = self._target(item.name)
        if item.kind in TOGGLE_KINDS:
            toggle = (Checkbox(item.label, value, focused=on) if item.kind == "check"
                      else Switch(value, item.label, focused=on))
            note = Text(f"✗ {error}", style="$error") if error else Text(item.hint or "", style="$muted")
            return col(Box(toggle, id=target), note) if error or item.hint else Box(toggle, id=target)
        return FormField(item.label, self._input(item, value, on), hint=item.hint, error=error, focused=on,
                         required=item.required, id=target,
                         counter=(len(value.value), item.max_length) if item.kind in TEXT_KINDS and item.max_length
                         else None)

    def build(self) -> Node:
        on = self.focused and self.state.current is None
        label = self.state.submit
        button = Button(label, variant="primary", focused=on, width=max(BUTTON_WIDTH, str_width(label) + BUTTON_PAD),
                         id=self._target(SUBMIT))
        return col(*(self._item(i, item) for i, item in enumerate(self.state.items)), row(button), gap=1)
