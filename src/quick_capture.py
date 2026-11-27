#!/usr/bin/python3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import sys
import os
import uuid

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_foreign('cairo')
import cairo
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk


APP_ID = 'local.quickcapture.Screenshot'
STYLE = b"""
.capture-window { background-color: #101317; }
.capture-toolbar {
    background-color: rgba(25, 29, 35, 0.82);
    border: 1px solid rgba(255, 255, 255, 0.22);
    border-radius: 14px;
    padding: 5px;
    color: #ffffff;
}
.capture-toolbar label { color: #ffffff; }
.capture-toolbar button {
    background-image: none;
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    box-shadow: none;
    color: #ffffff;
    padding: 6px 10px;
}
.capture-toolbar button:hover,
.capture-toolbar button:focus {
    background-color: rgba(255, 255, 255, 0.17);
    border-color: rgba(255, 255, 255, 0.22);
}
.capture-toolbar .fullscreen {
    background-color: rgba(255, 255, 255, 0.10);
}
.capture-toolbar .fullscreen:hover {
    background-color: rgba(255, 255, 255, 0.24);
}
"""


def monitor_geometry(monitor):
    rect = monitor.get_geometry()
    return rect.x, rect.y, rect.width, rect.height


class CaptureOverlay(Gtk.Window):
    def __init__(self, screenshot, display, finish):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.screenshot = screenshot
        self.display = display
        self.finish = finish
        self.start = None
        self.end = None
        self.grabbed = False
        self.seat = display.get_default_seat()
        self.width = screenshot.get_width()
        self.height = screenshot.get_height()
        self.surface = Gdk.cairo_surface_create_from_pixbuf(screenshot, 1)

        self.get_style_context().add_class('capture-window')
        self.move(0, 0)
        self.set_default_size(self.width, self.height)
        self.connect('key-press-event', self.on_key)
        self.connect('destroy', self.on_destroy)

        self.layer = Gtk.Fixed()
        self.add(self.layer)
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(self.width, self.height)
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK |
                               Gdk.EventMask.BUTTON_RELEASE_MASK |
                               Gdk.EventMask.POINTER_MOTION_MASK)
        self.canvas.connect('draw', self.draw)
        self.canvas.connect('button-press-event', self.on_press)
        self.canvas.connect('button-release-event', self.on_release)
        self.canvas.connect('motion-notify-event', self.on_motion)
        self.layer.put(self.canvas, 0, 0)
        self.build_controls()

    def build_controls(self):
        _, pointer_x, pointer_y = self.seat.get_pointer().get_position()
        active_monitor = self.display.get_monitor_at_point(pointer_x, pointer_y)
        x, y, width, _ = monitor_geometry(active_monitor)
        right = x + width - 20

        toolbar = Gtk.Box(spacing=4)
        toolbar.get_style_context().add_class('capture-toolbar')
        hint = Gtk.Label(label='Drag to capture an area')
        hint.set_margin_start(9)
        hint.set_margin_end(8)
        toolbar.pack_start(hint, False, False, 0)

        fullscreen = Gtk.Button(label='Fullscreen Screenshot')
        fullscreen.set_image(Gtk.Image.new_from_icon_name('video-display-symbolic', Gtk.IconSize.BUTTON))
        fullscreen.set_always_show_image(True)
        fullscreen.get_style_context().add_class('fullscreen')
        fullscreen.connect('clicked', self.toggle_monitor_picker)
        toolbar.pack_start(fullscreen, False, False, 0)

        close = Gtk.Button.new_from_icon_name('window-close-symbolic', Gtk.IconSize.BUTTON)
        close.set_tooltip_text('Cancel (Esc)')
        close.get_accessible().set_name('Cancel')
        close.connect('clicked', lambda *_: self.finish(None))
        toolbar.pack_start(close, False, False, 0)
        toolbar.show_all()
        _, toolbar_size = toolbar.get_preferred_size()
        self.layer.put(toolbar, right - toolbar_size.width, y + 18)

        self.picker = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.picker.get_style_context().add_class('capture-toolbar')
        title = Gtk.Label(label='Choose a monitor')
        title.set_margin_top(5)
        title.set_margin_bottom(5)
        self.picker.pack_start(title, False, False, 0)
        monitors = sorted(monitor_geometry(self.display.get_monitor(i))
                          for i in range(self.display.get_n_monitors()))
        for i, rect in enumerate(monitors, 1):
            self.add_monitor_choice(f'Monitor {i}', rect)
        if len(monitors) > 1:
            caption = 'Both monitors' if len(monitors) == 2 else 'All monitors'
            self.add_monitor_choice(caption, (0, 0, self.width, self.height))
        self.picker.show_all()
        _, picker_size = self.picker.get_preferred_size()
        self.picker.set_no_show_all(True)
        self.picker.hide()
        self.layer.put(self.picker, right - picker_size.width, y + 27 + toolbar_size.height)

    def add_monitor_choice(self, caption, rect):
        button = Gtk.Button(label=caption)
        button.connect('clicked', lambda *_: self.finish(rect))
        self.picker.pack_start(button, False, False, 0)

    def toggle_monitor_picker(self, _button):
        self.picker.set_visible(not self.picker.get_visible())
        if self.picker.get_visible():
            self.picker.get_children()[1].grab_focus()

    def open(self):
        self.show_all()
        self.display.sync()
        status = self.seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL_POINTING |
                                Gdk.SeatCapabilities.KEYBOARD, True)
        self.grabbed = status == Gdk.GrabStatus.SUCCESS
        return self.grabbed

    def on_destroy(self, _window):
        if self.grabbed:
            self.seat.ungrab()
            self.grabbed = False

    def on_key(self, _widget, event):
        if event.keyval != Gdk.KEY_Escape:
            return False
        if self.picker.get_visible():
            self.picker.hide()
        else:
            self.finish(None)
        return True

    def on_press(self, _widget, event):
        if event.button != 1:
            return False
        self.picker.hide()
        self.start = self.end = self.point(event)
        self.invalidate_selection(None, self.selection())
        return True

    def on_motion(self, _widget, event):
        if self.start is not None:
            point = self.point(event)
            if point != self.end:
                previous = self.selection()
                self.end = point
                self.invalidate_selection(previous, self.selection())
        return True

    def on_release(self, _widget, event):
        if event.button != 1 or self.start is None:
            return False
        previous = self.selection()
        self.end = self.point(event)
        rect = self.selection()
        self.start = self.end = None
        if rect[2] >= 2 and rect[3] >= 2:
            self.finish(rect)
        else:
            self.invalidate_selection(previous, None)
        return True

    def point(self, event):
        return (min(max(round(event.x_root), 0), self.width),
                min(max(round(event.y_root), 0), self.height))

    def selection(self):
        x1, x2 = sorted((self.start[0], self.end[0]))
        y1, y2 = sorted((self.start[1], self.end[1]))
        return x1, y1, x2 - x1, y2 - y1

    def invalidate_selection(self, previous, current):
        dirty = cairo.Region()
        interiors = []
        for rect in (previous, current):
            if rect is None:
                continue
            x, y, width, height = rect
            dirty.union(cairo.RectangleInt(x - 2, y - 2, width + 4, height + 4))
            if width > 4 and height > 4:
                interiors.append(cairo.Region(
                    cairo.RectangleInt(x + 2, y + 2, width - 4, height - 4)))

        if len(interiors) == 2:
            interiors[0].intersect(interiors[1])
            dirty.subtract(interiors[0])
        dirty.intersect(cairo.RectangleInt(0, 0, self.width, self.height))
        self.canvas.queue_draw_region(dirty)

    def draw(self, _widget, context):
        context.set_source_surface(self.surface, 0, 0)
        context.paint()
        context.set_source_rgba(0.03, 0.04, 0.06, 0.58)
        context.paint()

        if self.start is not None:
            x, y, width, height = self.selection()
            context.save()
            context.rectangle(x, y, width, height)
            context.clip()
            context.set_source_surface(self.surface, 0, 0)
            context.paint()
            context.restore()
            context.set_source_rgb(0.81, 0.96, 0.93)
            context.set_line_width(2)
            context.rectangle(x, y, width, height)
            context.stroke()
        return False


class QuickCapture(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.overlay = None
        self.portal_subscription = None
        self.portal_timeout = None
        self.portal_bus = None
        self.writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix='screenshot-save')

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        provider = Gtk.CssProvider()
        provider.load_from_data(STYLE)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_command_line(self, command_line):
        if '--resident' not in command_line.get_arguments():
            self.activate()
        return 0

    def do_activate(self):
        if self.overlay is not None or self.portal_subscription is not None:
            return
        display = Gdk.Display.get_default()
        if os.environ.get('XDG_SESSION_TYPE') == 'wayland' or 'Wayland' in type(display).__name__:
            self.capture_portal()
            return
        root = Gdk.get_default_root_window()
        if root is None:
            self.notify('Screenshot unavailable', 'Quick Capture requires the X11 desktop session.')
            return
        image = Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())
        if image is None:
            self.notify('Screenshot unavailable', 'Could not read the desktop image.')
            return
        self.overlay = CaptureOverlay(image, display, self.finish)
        if not self.overlay.open():
            self.finish(None)
            self.notify('Screenshot unavailable', 'Close any open system menu and try again.')

    def clear_portal(self):
        if self.portal_subscription is not None:
            self.portal_bus.signal_unsubscribe(self.portal_subscription)
            self.portal_subscription = None
        if self.portal_timeout is not None:
            GLib.source_remove(self.portal_timeout)
            self.portal_timeout = None

    def capture_portal(self):
        try:
            bus = self.portal_bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            token = 'quickcapture_' + uuid.uuid4().hex
            sender = bus.get_unique_name()[1:].replace('.', '_')
            request_path = f'/org/freedesktop/portal/desktop/request/{sender}/{token}'
            self.portal_subscription = bus.signal_subscribe(
                'org.freedesktop.portal.Desktop', 'org.freedesktop.portal.Request',
                'Response', request_path, None, Gio.DBusSignalFlags.NONE,
                self.portal_response)
            self.portal_timeout = GLib.timeout_add_seconds(180, self.portal_expired)
            bus.call('org.freedesktop.portal.Desktop', '/org/freedesktop/portal/desktop',
                     'org.freedesktop.portal.Screenshot', 'Screenshot',
                     GLib.Variant('(sa{sv})', ('', {
                         'handle_token': GLib.Variant('s', token),
                         'interactive': GLib.Variant('b', True)})),
                     GLib.VariantType.new('(o)'), Gio.DBusCallFlags.NONE,
                     30000, None, self.portal_started)
        except GLib.Error as error:
            self.clear_portal()
            self.notify('Screenshot unavailable', str(error))

    def portal_started(self, bus, result):
        try:
            bus.call_finish(result)
        except GLib.Error as error:
            self.clear_portal()
            self.notify('Screenshot unavailable', 'Check your desktop screenshot portal: ' + str(error))

    def portal_expired(self):
        self.portal_timeout = None
        self.clear_portal()
        self.notify('Screenshot unavailable', 'The desktop screenshot portal did not respond.')
        return GLib.SOURCE_REMOVE

    def portal_response(self, _bus, _sender, _path, _interface, _signal, parameters):
        self.clear_portal()
        response, results = parameters.unpack()
        if response == 1:
            return
        if response != 0:
            self.notify('Screenshot unavailable', 'The desktop portal rejected the screenshot request.')
            return
        try:
            uri = results['uri']
            file = Gio.File.new_for_uri(uri)
            if not file.is_native():
                raise ValueError('The screenshot portal returned a non-local image.')
            image = GdkPixbuf.Pixbuf.new_from_file(file.get_path())
            self.store_image(image)
        except (GLib.Error, KeyError, ValueError) as error:
            self.notify('Screenshot unavailable', str(error))

    def finish(self, rect):
        overlay, self.overlay = self.overlay, None
        overlay.destroy()
        if rect is None:
            return
        image = overlay.screenshot.new_subpixbuf(*rect).copy()
        self.store_image(image)

    def store_image(self, image):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_image(image)
        pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        directory = (Path(pictures) if pictures else Path.home() / 'Pictures') / 'Screenshots'
        timestamp = datetime.now().strftime('%Y-%m-%d %H-%M-%S.%f')
        path = directory / f'Quick Capture {timestamp}.png'
        task = self.writer.submit(self.save_image, image, path)
        task.add_done_callback(lambda result: GLib.idle_add(self.report_save, result))

    @staticmethod
    def save_image(image, path):
        temporary = path.with_suffix('.png.part')
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            image.savev(str(temporary), 'png', ['compression'], ['3'])
            temporary.replace(path)
        finally:
            if temporary.exists():
                temporary.unlink()

    def report_save(self, result):
        error = result.exception()
        if error is None:
            self.notify('Screenshot captured', 'Copied to clipboard and saved in Pictures/Screenshots.')
        else:
            self.notify('Screenshot copied', f'Could not save to disk: {error}')
        return GLib.SOURCE_REMOVE

    def notify(self, title, body):
        notification = Gio.Notification.new(title)
        notification.set_body(body)
        self.send_notification('capture-result', notification)


if __name__ == '__main__':
    if sys.platform != 'linux':
        raise SystemExit('Quick Screenshot supports Linux only.')
    if '--version' in sys.argv:
        print('Quick Screenshot 1.0.0')
        raise SystemExit(0)
    raise SystemExit(QuickCapture().run(sys.argv))
