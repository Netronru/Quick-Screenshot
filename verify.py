#!/usr/bin/python3
"""Isolated lifecycle checks; no installation or settings changes to the real user."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def run(argv, env=None, success=True):
    result = subprocess.run(argv, env=env, capture_output=True, text=True)
    if (result.returncode == 0) != success:
        raise AssertionError(f'{argv}: {result.returncode}\n{result.stdout}\n{result.stderr}')
    return result


def main():
    run(['/usr/bin/python3', str(ROOT / 'build.py')])
    with tempfile.TemporaryDirectory() as scratch:
        temp = Path(scratch)
        env = dict(os.environ, HOME=str(temp / 'home'), XDG_DATA_HOME=str(temp / 'data'),
                   XDG_CONFIG_HOME=str(temp / 'config'), XDG_CURRENT_DESKTOP='')
        Path(env['HOME']).mkdir()
        fakebin = temp / 'bin'
        fakebin.mkdir()
        # Only transport is stubbed. Extraction and the actual installer run unchanged.
        curl = fakebin / 'curl'
        curl.write_text('#!/usr/bin/python3\nimport pathlib, shutil, sys\n'
                        f'root = pathlib.Path({str(ROOT / "server")!r})\n'
                        'args=sys.argv[1:]\nurl=next(a for a in args if a.startswith("https://"))\n'
                        'shutil.copyfile(root / url.rsplit("/",1)[-1], args[args.index("-o")+1])\n')
        curl.chmod(0o755)
        env['PATH'] = str(fakebin) + ':' + os.environ['PATH']
        bootstrap = ['bash', str(ROOT / 'install.sh'), '--base-url', 'https://test.invalid/releases',
                     '--portable', '--skip-deps', '--no-setup']
        run(bootstrap, env)
        command = Path(env['HOME']) / '.local/bin/quick-screenshot'
        assert '1.0.0' in run([str(command), '--version'], env).stdout
        run(bootstrap, env)  # Update the active symlink without clobbering another executable.
        assert command.is_symlink()
        app = Path(env['XDG_DATA_HOME']) / 'quick-screenshot/current'
        # Integration writes valid files to the test profile only; no live shortcut changes.
        run(['/usr/bin/python3', str(app / 'integration.py'), '--command', str(command), '--no-shortcut'], env)
        desktop = Path(env['XDG_DATA_HOME']) / 'applications/local.quickcapture.Screenshot.desktop'
        run(['desktop-file-validate', str(desktop)])
        run(['/usr/bin/python3', str(app / 'integration.py'), '--command', str(command), '--remove', '--no-shortcut'], env)
        assert not desktop.exists()
        run(['/usr/bin/python3', str(app / 'install.py'), '--uninstall', '--no-setup'], env)
        assert not command.exists() and not command.is_symlink()
        assert not app.parent.exists()

        # A modified payload must fail before any installed application appears.
        broken_server = temp / 'broken'
        broken_server.mkdir()
        archive = ROOT / 'server/quick-screenshot-1.0.0-linux-any.tar.gz'
        (broken_server / archive.name).write_bytes(archive.read_bytes() + b'tampered')
        (broken_server / 'SHA256SUMS').write_bytes((ROOT / 'server/SHA256SUMS').read_bytes())
        curl.write_text(curl.read_text().replace(str(ROOT / 'server'), str(broken_server)))
        failed = run(bootstrap, env, success=False)
        assert 'Checksum mismatch' in failed.stderr
        assert not command.exists()

        # Exercise the actual distro detector with isolated os-release fixtures.
        installer = (ROOT / 'install.sh').read_text()
        for distro, like, manager in [('ubuntu', 'debian', 'apt'), ('pop', 'ubuntu debian', 'apt'),
                                     ('fedora', '', 'dnf'), ('rocky', 'rhel', 'dnf'),
                                     ('opensuse-tumbleweed', 'suse', 'zypper'), ('manjaro', 'arch', 'pacman'),
                                     ('alpine', '', 'apk'), ('void', '', 'xbps')]:
            fixture = temp / 'os-release'
            fixture.write_text(f'ID={distro}\nID_LIKE="{like}"\n')
            script = temp / 'detector.sh'
            script.write_text(installer.replace('/etc/os-release', str(fixture)))
            assert f'package manager: {manager};' in run(['bash', str(script), '--dry-run'], env).stdout
        print('PASS: portable install/update/uninstall; desktop entry; tamper rejection; 8 distro detection fixtures.')
    # Check disk saving using a synthetic image, without capturing the screen or clipboard.
    import sys
    sys.path.insert(0, str(ROOT / 'src'))
    from quick_capture import QuickCapture, GdkPixbuf
    with tempfile.TemporaryDirectory() as scratch:
        image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 16, 16)
        image.fill(0x40A0C0FF)
        path = Path(scratch) / 'Screenshots/test.png'
        QuickCapture.save_image(image, path)
        assert GdkPixbuf.Pixbuf.new_from_file(str(path)).get_width() == 16
        assert not path.with_suffix('.png.part').exists()
    print('PASS: synthetic PNG save and temporary-file cleanup.')


if __name__ == '__main__':
    main()
