"""EUCHRE - the trick-taking card game at a round table with three AI players (or friends online)."""

__all__ = ["EuchreGame"]


def __getattr__(name: str):  # noqa: ANN202 - the game (and Qt) load only when asked for: the rules stay light
    if name == "EuchreGame":
        from app.arcade.games.euchre.game import EuchreGame

        return EuchreGame
    raise AttributeError(name)
