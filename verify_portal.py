#!/usr/bin/python3
"""Run with dbus-run-session: exercise the asynchronous API without a real screenshot."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from quick_capture import QuickCapture, Gio, GLib, GdkPixbuf

XML = '''<node><interface name="org.freedesktop.portal.Screenshot">
<method name="Screenshot"><arg type="s" direction="in"/>
<arg type="a{sv}" direction="in"/><arg type="o" direction="out"/></method>
</interface></node>'''


def main():
    # Only a private bus is acceptable for a fake portal service.
    if 'DBUS_SESSION_BUS_ADDRESS' not in __import__('os').environ:
        raise SystemExit('Run: dbus-run-session -- /usr/bin/python3 verify_portal.py')
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    response = bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus',
        'org.freedesktop.DBus', 'RequestName',
        GLib.Variant('(su)', ('org.freedesktop.portal.Desktop', 4)),
        None, Gio.DBusCallFlags.NONE, 1000, None)
    assert response.unpack()[0] == 1
    app = QuickCapture()
    notifications, stored = [], []
    app.notify = lambda *args: notifications.append(args)
    app.store_image = lambda image: stored.append((image.get_width(), image.get_height()))
    loop = GLib.MainLoop()
    state = {'code': 0, 'uri': None}

    def method(connection, sender, _object, _interface, _method, parameters, invocation):
        parent, options = parameters.unpack()
        assert parent == '' and options['interactive'] is True
        token = options['handle_token']
        sender_path = sender[1:].replace('.', '_')
        request = f'/org/freedesktop/portal/desktop/request/{sender_path}/{token}'
        invocation.return_value(GLib.Variant('(o)', (request,)))
        def respond():
            results = {} if state['uri'] is None else {'uri': GLib.Variant('s', state['uri'])}
            connection.emit_signal(sender, request, 'org.freedesktop.portal.Request',
                                   'Response', GLib.Variant('(ua{sv})', (state['code'], results)))
            return GLib.SOURCE_REMOVE
        GLib.idle_add(respond)

    node = Gio.DBusNodeInfo.new_for_xml(XML)
    registration = bus.register_object('/org/freedesktop/portal/desktop', node.interfaces[0], method, None, None)

    def wait_done():
        if app.portal_subscription is None:
            loop.quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def request():
        app.capture_portal()
        GLib.timeout_add(10, wait_done)
        watchdog = GLib.timeout_add_seconds(5, lambda: (loop.quit(), False)[1])
        loop.run()
        GLib.source_remove(watchdog)
        assert app.portal_subscription is None and app.portal_timeout is None

    with tempfile.TemporaryDirectory() as scratch:
        image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 16, 12)
        image.fill(0x4080C0FF)
        path = Path(scratch) / 'fake.png'
        image.savev(str(path), 'png', [], [])
        state['uri'] = path.as_uri()
        request()
        assert stored == [(16, 12)] and not notifications
        state.update(code=1, uri=None)
        request()
        assert len(stored) == 1 and not notifications
        state['code'] = 2
        request()
        assert len(notifications) == 1
        state.update(code=0, uri=None)
        request()
        assert len(notifications) == 2
    bus.unregister_object(registration)
    app.writer.shutdown(wait=True)
    print('PASS: private D-Bus portal success, cancellation, rejection, missing URI; subscriptions cleaned.')


if __name__ == '__main__':
    main()
