"""`update.mount`: a sub-model with its own Update gets its keys (footer and clicks too), timers and scoped cmds."""

from __future__ import annotations

from tuitela import App, Field, Footer, Input, Model, Text, Update, col, confirm, focus, work
from tuitela.core.keys import Press
from tuitela.testing import Tester


class Player(Model):
    volume: int = 0
    seconds: int = 0
    playing: bool = False


class Main(Model):
    players: tuple[Player, ...] = (Player(), Player())
    at: int = 0
    note: Field = Field()

    @property
    def path(self) -> tuple:
        return ("players", self.at)


def louder(p: Player) -> Player:
    return p.set(volume=p.volume + 1)


def ask_reset(p: Player):
    return p, confirm("Reset?", on_yes=reset)


def reset(p: Player) -> Player:
    assert isinstance(p, Player)  # the dialog's callback works on the sub-model
    return p.set(volume=0)


def measure(p: Player):
    return p, work(volume_of, on_done=measured)


def volume_of() -> int:
    return 7


def measured(p: Player, volume: int) -> Player:
    return p.set(volume=volume)


def tick(p: Player) -> Player:
    return p.set(seconds=p.seconds + 1)


player = Update()
player.key("+", help="louder")(louder)
player.key("r", help="reset")(ask_reset)
player.key("m", help="measure")(measure)
player.key(" ", help="play")(Player.set)
player.every(1, when="playing")(tick)


def view(m: Main):
    return col(Input(m.note), Text(f"vol {m.players[m.at].volume}"), Footer())


def app(path=Main.path) -> Tester:
    update = Update()
    update.mount(path, player)
    return Tester(App(Main(), update, view), (80, 4), cmds=True)


def test_keys_show_in_the_footer_and_clicks_on_them_work_while_a_field_has_the_focus():
    t = app()
    assert "+ louder · r reset · m measure · space play" in t.screen()
    assert t.focus == ("note",)
    t.click(Press("+"))
    assert t.model.players[0].volume == 1 and t.model.note.value == ""


def test_dialog_and_job_callbacks_work_on_the_sub_model():
    t = app()
    t.app.model = t.model.set(note=Field(), at=1)
    t.click(Press("+")).click(Press("r"))
    t.press("y")
    assert t.model.players[1].volume == 0
    t.click(Press("m"))
    assert t.model.players == (Player(), Player(volume=7))


def test_timers_run_on_the_sub_model_while_their_condition_holds():
    t = app("players.0")
    assert t.app.update.timers(t.model) == []
    t.app.model = t.model.set(players=(Player(playing=True), Player()))
    t.tick().tick()
    assert t.model.players[0].seconds == 2 and t.model.players[1].seconds == 0


def test_a_dynamic_path_follows_the_model():
    t = app()
    t.click(Press("+"))
    t.app.model = t.model.set(at=1)
    t.click(Press("+")).click(Press("+"))
    assert [p.volume for p in t.model.players] == [1, 2]


def test_focus_inside_a_mount_is_relative_to_the_sub_model():
    update = Update()
    sub = Update()
    sub.key("f2")(focus_name)
    update.mount("form", sub)
    t = Tester(App(Form(), update, form_view), (40, 4))
    t.press("tab", "f2")
    assert t.focus == ("form", "name")


class Inner(Model):
    name: Field = Field()
    city: Field = Field()


class Form(Model):
    form: Inner = Inner()


def focus_name(f: Inner):
    return f, focus("name")


def form_view(m: Form):
    return col(Input(m.form.name), Input(m.form.city))


def test_keys_that_share_a_help_text_show_as_one_footer_entry():
    update = Update()
    update.key("+", help="volume")(louder)
    update.key("-", help="volume")(louder)
    update.mount("players.0", player)
    assert update.bindings(Main())[-1] == ("+/-", "volume")
    assert update.bindings(Main())[0] == ("+", "louder")  # the mounted Update's shortcuts come first
