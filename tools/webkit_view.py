"""An invisible WebKitGTK view of a URL (nothing appears on screen): the
engine the real app window uses. Started by _sandbox.Browser(webkit=True)."""

import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, WebKit2  # noqa: E402

win = Gtk.OffscreenWindow()
view = WebKit2.WebView()
view.set_size_request(1600, 1000)
win.add(view)
win.show_all()
view.load_uri(sys.argv[1])
Gtk.main()
