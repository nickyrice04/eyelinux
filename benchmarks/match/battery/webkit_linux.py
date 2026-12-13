#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Optional foreground GTK4 window with a private WebKit 6 session. No browser profile."""
import json
import os
from pathlib import Path
import sys


def show(page, kind):
    import gi
    gi.require_version('Gtk', '4.0')
    gi.require_version('WebKit', '6.0')
    from gi.repository import GLib, Gtk, WebKit
    Gtk.init()
    loop = GLib.MainLoop()
    content = WebKit.UserContentManager()
    ok = False

    def receive(controller, value):
        nonlocal ok
        data = value.to_json(0)
        if not data or len(data) > 8192:
            loop.quit()
            return
        row = json.loads(data)
        if row.get('kind') != kind:
            loop.quit()
            return
        print(json.dumps(row, allow_nan=False), flush=True)
        if row['final']:
            ok = row['ok']
            loop.quit()

    content.connect('script-message-received::bench', receive)
    if not content.register_script_message_handler('bench', None):
        raise RuntimeError('message handler unavailable')
    session = WebKit.NetworkSession.new_ephemeral()
    if not session.is_ephemeral():
        raise RuntimeError('need a nonpersistent session')
    view = WebKit.WebView(network_session=session, user_content_manager=content)
    view.get_settings().set_media_playback_requires_user_gesture(False)
    window = Gtk.Window(title='EyeLinux battery test')
    window.set_default_size(1440, 810)
    window.set_child(view)
    window.connect('close-request', lambda *_: loop.quit())
    GLib.timeout_add(59000, loop.quit)
    window.present()
    view.load_uri(page.as_uri()+'#'+kind+'-55')
    loop.run()
    window.destroy()
    return ok


if __name__ == '__main__':
    if (sys.platform != 'linux' or os.geteuid() == 0 or not os.environ.get('WAYLAND_DISPLAY')
            or len(sys.argv) != 2 or sys.argv[1] not in ('web','video')):
        raise SystemExit('Use short.py from the existing Linux Wayland session')
    page = Path(__file__).resolve().parents[3]/'build/match/battery90/web/work.html'
    if page.is_symlink() or page.read_bytes() != Path(__file__).with_name('work.html').read_bytes():
        raise SystemExit('wrong fixture')
    raise SystemExit(0 if show(page, sys.argv[1]) else 1)
