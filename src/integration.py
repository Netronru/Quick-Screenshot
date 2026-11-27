#!/usr/bin/python3
"""Per-user desktop integration. Never run this helper as root."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

DESKTOP = 'local.quickcapture.Screenshot.desktop'
MARKER = 'X-QuickScreenshot-Managed=true'
GNOME_PATH = '/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/quick-screenshot/'


def data_home():
    return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share'))


def config_home():
    return Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config'))


def desktop_entry(command, resident=False):
    # Escape according to the Desktop Entry Exec specification, including % codes.
    quoted = '"' + str(command).replace('\\', '\\\\').replace('"', '\\"').replace('`', '\\`').replace('$', '\\$').replace('%', '%%') + '"'
    return ('[Desktop Entry]\nType=Application\nName=Quick Screenshot\n'
            'Comment=Capture an area or a monitor\nIcon=applets-screenshooter\n'
            f'Exec={quoted}' + (' --resident' if resident else '') + '\n'
            'Terminal=false\nCategories=Utility;Graphics;\n' + MARKER + '\n'
            'X-KDE-GlobalAccel-CommandShortcut=true\n')


def write_managed(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and MARKER not in path.read_text():
        # Preserve an earlier local installation as a reviewable backup.
        backup = path.with_suffix(path.suffix + '.before-quick-screenshot')
        if backup.exists():
            raise RuntimeError(f'Backup already exists: {backup}')
        shutil.copy2(path, backup)
    path.write_text(text)


def gnome_shortcut(remove=False):
    from gi.repository import Gio
    schema = 'org.gnome.settings-daemon.plugins.media-keys'
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(schema, True) is None:
        raise RuntimeError('GNOME media-keys schema is unavailable')
    parent = Gio.Settings.new(schema)
    paths = parent.get_strv('custom-keybindings')
    own = Gio.Settings.new_with_path(schema + '.custom-keybinding', GNOME_PATH)
    if remove:
        parent.set_strv('custom-keybindings', [p for p in paths if p != GNOME_PATH])
        for key in ('name', 'command', 'binding'):
            own.reset(key)
    else:
        # Detect custom shortcuts before changing anything.
        for path in paths:
            if path == GNOME_PATH:
                continue
            other = Gio.Settings.new_with_path(schema + '.custom-keybinding', path)
            binding = other.get_string('binding').lower().replace('<meta>', '<super>')
            if binding in ('<super><shift>s', '<shift><super>s'):
                raise RuntimeError('Win+Shift+S is already used by ' + other.get_string('name'))
        own.set_string('name', 'Quick Screenshot')
        own.set_string('command', COMMAND)
        own.set_string('binding', '<Super><Shift>s')
        if GNOME_PATH not in paths:
            parent.set_strv('custom-keybindings', paths + [GNOME_PATH])
    Gio.Settings.sync()


def xfce_shortcut(remove=False):
    base = ['xfconf-query', '-c', 'xfce4-keyboard-shortcuts', '-p', '/commands/custom/<Super><Shift>s']
    old = subprocess.run(base, capture_output=True, text=True)
    if remove:
        if old.returncode == 0 and old.stdout.strip() == COMMAND:
            subprocess.run(base + ['-r'], check=True)
    else:
        if old.returncode == 0 and old.stdout.strip() != COMMAND:
            raise RuntimeError('Win+Shift+S is already assigned: ' + old.stdout.strip())
        args = ['-s', COMMAND] if old.returncode == 0 else ['-n', '-t', 'string', '-s', COMMAND]
        subprocess.run(base + args, check=True)


def cinnamon_shortcut(remove=False):
    from gi.repository import Gio
    schema = 'org.cinnamon.desktop.keybindings'
    parent = Gio.Settings.new(schema)
    names = parent.get_strv('custom-list')
    name = 'quick-screenshot'
    def binding(item):
        return Gio.Settings.new_with_path(schema + '.custom-keybinding',
                    f'/org/cinnamon/desktop/keybindings/custom-keybindings/{item}/')
    own = binding(name)
    if remove:
        parent.set_strv('custom-list', [n for n in names if n != name])
        for key in ('name', 'command', 'binding'):
            own.reset(key)
    else:
        for other in names:
            if other == name:
                continue
            keys = [k.lower().replace('<meta>', '<super>') for k in binding(other).get_strv('binding')]
            if any(k in ('<super><shift>s', '<shift><super>s') for k in keys):
                raise RuntimeError('Win+Shift+S is already assigned in Cinnamon')
        own.set_string('name', 'Quick Screenshot')
        own.set_string('command', COMMAND)
        own.set_strv('binding', ['<Super><Shift>s'])
        if name not in names:
            parent.set_strv('custom-list', names + [name])
    Gio.Settings.sync()


def mate_shortcut(remove=False):
    from gi.repository import Gio
    commands = Gio.Settings.new('org.mate.Marco.keybinding-commands')
    keys = Gio.Settings.new('org.mate.Marco.global-keybindings')
    free = None
    for i in range(1, 13):
        command_key, binding_key = f'command-{i}', f'run-command-{i}'
        value = commands.get_string(command_key)
        key = keys.get_string(binding_key)
        if value == COMMAND:
            if remove:
                commands.reset(command_key)
                keys.reset(binding_key)
                Gio.Settings.sync()
            return
        if not remove and key.lower().replace('<meta>', '<super>') in ('<super><shift>s', '<shift><super>s'):
            raise RuntimeError('Win+Shift+S is already assigned in MATE')
        if free is None and not value and key in ('', 'disabled'):
            free = (command_key, binding_key)
    if remove:
        return
    if free is None:
        raise RuntimeError('No free MATE custom command slot')
    commands.set_string(free[0], COMMAND)
    keys.set_string(free[1], '<Super><Shift>s')
    Gio.Settings.sync()


def kde_shortcut(remove=False):
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    def call(method, signature, values):
        return bus.call_sync('org.kde.kglobalaccel', '/kglobalaccel',
                             'org.kde.KGlobalAccel', method, GLib.Variant(signature, values),
                             None, Gio.DBusCallFlags.NONE, 10000, None).unpack()
    if remove:
        call('unregister', '(ss)', (DESKTOP, '_launch'))
        return
    action = [DESKTOP, '_launch', 'Quick Screenshot', 'Launch Quick Screenshot']
    key = 0x10000000 | 0x02000000 | ord('S')  # Qt Meta | Shift | S
    current = call('shortcut', '(as)', (action,))[0]
    if current:
        return  # Preserve a shortcut customized by the user.
    if not call('isGlobalShortcutAvailable', '(is)', (key, DESKTOP))[0]:
        raise RuntimeError('Win+Shift+S is already assigned in KDE')
    call('doRegister', '(as)', (action,))
    actual = call('setShortcut', '(asaiu)', (action, [key], 4 | 2))[0]
    if key not in actual:
        raise RuntimeError('KDE did not accept Win+Shift+S')


def setup(command, remove=False, no_shortcut=False):
    global COMMAND
    # Settings command strings are parsed as shell-like argv by the desktops.
    import shlex
    COMMAND = shlex.quote(str(command))
    paths = [data_home() / 'applications' / DESKTOP,
             config_home() / 'autostart' / 'quick-screenshot.desktop',
             data_home() / 'kglobalaccel' / DESKTOP]
    if not remove:
        write_managed(paths[0], desktop_entry(command))
        write_managed(paths[1], desktop_entry(command, resident=True))
        if 'KDE' in os.environ.get('XDG_CURRENT_DESKTOP', '').upper():
            write_managed(paths[2], desktop_entry(command))
    if not no_shortcut:
        desktop = os.environ.get('XDG_CURRENT_DESKTOP', '').upper()
        try:
            if 'GNOME' in desktop or 'UNITY' in desktop:
                gnome_shortcut(remove)
            elif 'XFCE' in desktop:
                xfce_shortcut(remove)
            elif 'KDE' in desktop:
                kde_shortcut(remove)
            elif 'CINNAMON' in desktop:
                cinnamon_shortcut(remove)
            elif 'MATE' in desktop:
                mate_shortcut(remove)
            elif not remove:
                raise RuntimeError('Set Win+Shift+S in your desktop keyboard settings')
            if not remove and any(x in desktop for x in ('GNOME', 'UNITY', 'XFCE', 'KDE', 'CINNAMON', 'MATE')):
                print('Win+Shift+S: configured (or existing user shortcut preserved).')
        except Exception as error:
            print(f'Shortcut setup requires attention: {error}\nCommand: {COMMAND}', file=sys.stderr)
    if remove:
        for path in paths:
            if path.exists() and MARKER in path.read_text():
                path.unlink()
                backup = path.with_suffix(path.suffix + '.before-quick-screenshot')
                if backup.exists():
                    backup.replace(path)
    if not remove:
        print('Desktop launcher and autostart installed. Log in again to start the background process.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--command', required=True, type=Path)
    parser.add_argument('--remove', action='store_true')
    parser.add_argument('--no-shortcut', action='store_true')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Run desktop setup as the desktop user, without sudo')
    setup(args.command, args.remove, args.no_shortcut)
