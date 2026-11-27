# Quick-Screenshot

A small Linux screenshot tool. Press **Win+Shift+S**, select an area or a monitor,
and get the image in your clipboard and Pictures/Screenshots.

## Install

Run from your desktop terminal, without sudo:

```bash
curl -fsSL https://100800.ru/quick-screenshot/install.sh | bash
```

The installer detects your distribution, installs dependencies and configures
an application launcher, autostart and the keyboard shortcut. It asks for sudo
only when installing system packages. Log in again to enable autostart.

| Distribution family | Installation |
| --- | --- |
| Debian, Ubuntu, Mint, Pop!_OS and derivatives | Native `.deb` through apt |
| Fedora, RHEL, Rocky, AlmaLinux | Portable Python payload; dependencies through dnf |
| Arch, Manjaro, EndeavourOS, CachyOS | Portable payload; dependencies through pacman |
| openSUSE, SLES | Portable payload; dependencies through zypper |
| Alpine | Portable payload; dependencies through apk |
| Void | Portable payload; dependencies through xbps |

Requires Python 3.9+, GTK3, PyGObject and Cairo. Package availability depends on
your OS release and enabled repositories. Immutable distributions, NixOS and
Gentoo need manual dependency setup; use `--portable --skip-deps` afterwards.

## Desktop support

Keyboard setup is included for GNOME, KDE Plasma, XFCE, Cinnamon and MATE.
If Win+Shift+S is already assigned, check your desktop keyboard settings.
Other desktops can run the app with a manually assigned shortcut.

On X11, Quick-Screenshot uses its own area and monitor selection overlay.
On Wayland, it requests an interactive screenshot through the desktop portal.
Selection options and permission prompts depend on the desktop's portal backend,
which must be installed and configured for your session.

Screenshots are saved under your XDG Pictures directory in `Screenshots/` and
copied to the clipboard. The background process retains clipboard contents.

## Commands

```bash
quick-screenshot                 # Capture a screenshot
quick-screenshot --resident      # Keep the app ready in the background
quick-screenshot --setup         # Configure desktop integration again
quick-screenshot --version
```

Installer options:

```bash
bash install.sh --dry-run
bash install.sh --portable
bash install.sh --portable --skip-deps
bash install.sh --no-setup
bash install.sh --base-url https://your-server.example/quick-screenshot
```

Portable installations use `~/.local/bin/quick-screenshot`; make sure
`~/.local/bin` is in PATH. Choose one installation format at a time.
If replacing an older local Quick Capture installation, disable its autostart
and shortcut first, then log in again so its resident process is no longer running.

## Uninstall

Debian package:

```bash
quick-screenshot --remove-setup
sudo apt remove quick-screenshot
```

Portable installation:

```bash
~/.local/bin/quick-screenshot --uninstall
```

Saved screenshots are retained. Already running processes end when you log out.

## Build and verify

No Python packages from PyPI are required. Install the runtime dependencies
from your distribution. Building the Debian package also needs `dpkg-deb`.

```bash
python3 build.py
/usr/bin/python3 verify.py
dbus-run-session -- /usr/bin/python3 verify_portal.py
```

Build outputs are written to `server/`: the installer, a Debian package,
a portable archive and `SHA256SUMS`. Publish these together over HTTPS.
`deploy.sh` uploads to an existing public directory over SSH.

The installer verifies SHA-256 and checks archive paths before extraction.
Checksums are served over HTTPS; they are not independent digital signatures.

Verification covers portable installation, updates and removal in an isolated
profile, desktop entry validation, tamper rejection, distribution detection,
PNG saving and portal success/cancellation/error responses on a private D-Bus.
Desktop sessions and every supported distribution have not all been tested in VMs.

## Project layout

- `src/quick_capture.py` — screenshot UI, clipboard, image saving and portal support
- `src/integration.py` — desktop launchers, autostart and keyboard integration
- `src/install.py` — per-user portable installation and removal
- `install.sh` — distribution detection, downloads and package installation
- `build.py` — portable and Debian package builder
