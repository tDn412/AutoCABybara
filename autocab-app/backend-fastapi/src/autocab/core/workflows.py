"""The single list of tasks the worker registers. Add new tasks here.

Task modules are imported inside the function, after the config is loaded: their
decorators create the Hatchet client, which reads HATCHET_CLIENT_* from the environment.
This is the only place where core/ imports a business module.
"""

from typing import Any


def workflows() -> list[Any]:
    """Every task of the worker (Hatchet ``Standalone`` objects)."""
    from autocab.modules.notes.task import note_resend

    return [note_resend]
