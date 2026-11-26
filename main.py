#!/usr/bin/env python3
import sys
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio
from window import TarrySoberWindow


class TarrySoberApp(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id="org.misstarryaperture.soberdiscordrpc",
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )

    def do_activate(self):
        win = self.props.active_window
        if not win:
            win = TarrySoberWindow(application=self)
        win.present()


def main():
    app = TarrySoberApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
