#!/usr/bin/env python3
"""Build portable and Debian packages without installing anything on the host."""
import gzip
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
VERSION = '1.0.0'
DIST = ROOT / 'server'
FILES = ('quick-screenshot', 'quick_capture.py', 'integration.py', 'install.py')


def build():
    DIST.mkdir(exist_ok=True)
    archive = DIST / f'quick-screenshot-{VERSION}-linux-any.tar.gz'
    # Stable metadata makes the portable payload reproducible.
    with archive.open('wb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode='w') as tar:
            for name in FILES:
                content = (ROOT / 'src' / name).read_bytes()
                info = tarfile.TarInfo(f'quick-screenshot-{VERSION}/{name}')
                info.size = len(content)
                info.mode = 0o755 if name == 'quick-screenshot' else 0o644
                tar.addfile(info, io.BytesIO(content))
    if shutil.which('dpkg-deb'):
        with tempfile.TemporaryDirectory() as scratch:
            stage = Path(scratch) / 'stage'
            app = stage / 'usr/lib/quick-screenshot'
            app.mkdir(parents=True)
            for name in FILES:
                shutil.copy2(ROOT / 'src' / name, app / name)
                (app / name).chmod(0o755 if name == 'quick-screenshot' else 0o644)
            binary = stage / 'usr/bin'
            binary.mkdir(parents=True)
            (binary / 'quick-screenshot').symlink_to('../lib/quick-screenshot/quick-screenshot')
            desktop_dir = stage / 'usr/share/applications'
            desktop_dir.mkdir(parents=True)
            import sys
            sys.path.insert(0, str(ROOT / 'src'))
            from integration import desktop_entry
            (desktop_dir / 'local.quickcapture.Screenshot.desktop').write_text(desktop_entry('/usr/bin/quick-screenshot'))
            control = stage / 'DEBIAN'
            control.mkdir()
            (control / 'control').write_text(
                f'Package: quick-screenshot\nVersion: {VERSION}\nArchitecture: all\n'
                'Maintainer: Quick Screenshot Project\nSection: graphics\nPriority: optional\n'
                'Depends: python3 (>= 3.9), python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, xdg-desktop-portal\n'
                'Description: Linux screenshot tool with region selection and clipboard support\n'
                ' Uses a GTK overlay on X11 and the desktop screenshot portal on Wayland.\n')
            subprocess.run(['dpkg-deb', '--root-owner-group', '--build', str(stage),
                            str(DIST / f'quick-screenshot_{VERSION}_all.deb')], check=True)
    shutil.copy2(ROOT / 'install.sh', DIST / 'install.sh')
    artifacts = [DIST / 'install.sh', archive]
    deb = DIST / f'quick-screenshot_{VERSION}_all.deb'
    if deb.exists():
        artifacts.append(deb)
    (DIST / 'SHA256SUMS').write_text(''.join(
        f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n' for path in artifacts))
    print(f'Server files: {DIST}')


if __name__ == '__main__':
    build()
