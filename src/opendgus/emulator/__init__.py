"""Emulator: a headless DGUS II device (engine.Device) and a Tk front end (dwinemu)."""

__all__ = ["Ctl", "Device", "format_number"]


def __getattr__(name):
    # The controller uses the Thumb core without loading the display renderer.
    if name in __all__:
        from . import engine
        return getattr(engine, name)
    raise AttributeError(name)
