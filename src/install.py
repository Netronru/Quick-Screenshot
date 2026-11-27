#!/usr/bin/python3
"""Install the portable payload for the current Linux desktop user."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile

from integration import data_home, setup


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--uninstall', action='store_true')
    parser.add_argument('--no-setup', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'linux' or os.geteuid() == 0:
        parser.error('Run as your Linux desktop user, without sudo.')
    directory = data_home() / 'quick-screenshot'
    binary = Path.home() / '.local/bin/quick-screenshot'
    marker = directory / '.quick-screenshot-managed'
    command = directory / 'current/quick-screenshot'
    if args.uninstall:
        if not marker.is_file():
            parser.error(f'Not a managed installation: {directory}')
        if not args.no_setup:
            setup(binary, remove=True)
        if binary.is_symlink() and binary.readlink() == command:
            binary.unlink()
        shutil.rmtree(directory)
        print('Quick Screenshot removed. Saved screenshots were retained.')
        return
    if directory.exists() and not marker.is_file():
        parser.error(f'Refusing to overwrite an unmanaged directory: {directory}')
    if binary.exists() or binary.is_symlink():
        if not binary.is_symlink() or binary.readlink() != command:
            parser.error(f'Refusing to overwrite {binary}')
    directory.mkdir(parents=True, exist_ok=True)
    marker.touch()
    release = Path(tempfile.mkdtemp(prefix='release-', dir=directory))
    source = Path(__file__).resolve().parent
    for name in ('quick-screenshot', 'quick_capture.py', 'integration.py', 'install.py'):
        shutil.copy2(source / name, release / name)
    (release / 'quick-screenshot').chmod(0o755)
    pending = directory / 'current.new'
    pending.unlink(missing_ok=True)
    pending.symlink_to(release.name, target_is_directory=True)
    pending.replace(directory / 'current')
    binary.parent.mkdir(parents=True, exist_ok=True)
    if not binary.is_symlink():
        binary.symlink_to(command)
    if not args.no_setup:
        setup(binary)
    print(f'Installed: {binary}')
    print('If ~/.local/bin is absent from PATH, log in again or invoke this full path.')


if __name__ == '__main__':
    main()
