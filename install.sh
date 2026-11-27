#!/usr/bin/env bash
set -euo pipefail

die() { printf 'Quick Screenshot: %s\n' "$*" >&2; exit 1; }
[[ $(uname -s) == Linux ]] || die 'Only Linux is supported.'
base=${QUICK_SCREENSHOT_URL:-https://100800.ru/quick-screenshot}
skip_deps=0
no_setup=0
dry_run=0
portable=0
version=1.0.0
while (($#)); do
    case "$1" in
        --base-url) (($# >= 2)) || die '--base-url requires a URL'; base=$2; shift 2 ;;
        --skip-deps) skip_deps=1; shift ;;
        --no-setup) no_setup=1; shift ;;
        --portable) portable=1; shift ;;
        --dry-run) dry_run=1; shift ;;
        --help) printf '%s\n' 'install.sh --base-url https://HOST/quick-screenshot [--portable] [--skip-deps] [--no-setup] [--dry-run]'; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done
[[ -r /etc/os-release ]] || die '/etc/os-release is missing.'
. /etc/os-release
family=''
for distro in "${ID:-}" ${ID_LIKE:-}; do
    case "$distro" in
        debian|ubuntu|linuxmint|pop|kali|raspbian|neon) family=apt; break ;;
        fedora|rhel|centos|rocky|almalinux|ol) family=dnf; break ;;
        opensuse*|suse|sles) family=zypper; break ;;
        arch|manjaro|endeavouros|cachyos) family=pacman; break ;;
        alpine) family=apk; break ;;
        void) family=xbps; break ;;
    esac
done
[[ -n $family || $skip_deps == 1 ]] || die "Unsupported distribution: ${ID:-unknown}. Install Python 3.9+, PyGObject, Cairo, GTK3 and an XDG screenshot portal; retry with --skip-deps --portable."
artifact="quick-screenshot-${version}-linux-any.tar.gz"
if [[ $family == apt && $portable == 0 ]]; then artifact="quick-screenshot_${version}_all.deb"; fi
printf 'Distribution: %s; package manager: %s; artifact: %s\n' "${PRETTY_NAME:-$ID}" "${family:-manual}" "$artifact"
if [[ $dry_run == 1 ]]; then exit 0; fi
[[ $EUID != 0 ]] || die 'Run without sudo; only dependency/package installation uses sudo.'
[[ $base == https://* && $base != *'?'* && $base != *'#'* && $base != *[[:space:]]* ]] || die 'Provide an HTTPS directory using --base-url or QUICK_SCREENSHOT_URL.'
base=${base%/}
command -v curl >/dev/null || die 'Install curl using your package manager first.'
command -v sha256sum >/dev/null || die 'sha256sum is required.'
temp_dir=$(mktemp -d)
trap 'rm -rf -- "$temp_dir"' EXIT
download() { curl --fail --silent --show-error --location --retry 3 --connect-timeout 15 --max-time 300 --proto '=https' --proto-redir '=https' "$base/$1" -o "$temp_dir/$1"; }
download SHA256SUMS
download "$artifact"
checksum=$(awk -v file="$artifact" '$2 == file && length($1) == 64 && $1 !~ /[^0-9a-f]/ {print $1}' "$temp_dir/SHA256SUMS")
[[ ${#checksum} == 64 ]] || die "Missing or ambiguous checksum for $artifact"
printf '%s  %s\n' "$checksum" "$temp_dir/$artifact" | sha256sum --check --status || die 'Checksum mismatch; installation aborted.'
privileged() { command -v sudo >/dev/null || die 'sudo is required to install packages.'; sudo "$@"; }
if [[ $artifact == *.deb ]]; then
    privileged apt-get install -y "$temp_dir/$artifact"
    if [[ $no_setup == 0 ]]; then /usr/bin/quick-screenshot --setup; fi
else
    if [[ $skip_deps == 0 ]]; then
        case "$family" in
            apt) privileged apt-get update; privileged apt-get install -y python3 python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 xdg-desktop-portal ;;
            dnf) privileged dnf install -y python3 python3-gobject python3-cairo gtk3 xdg-desktop-portal ;;
            zypper) privileged zypper --non-interactive install python3 python3-gobject python3-gobject-Gdk python3-gobject-cairo python3-cairo typelib-1_0-Gtk-3_0 xdg-desktop-portal ;;
            pacman) privileged pacman -S --needed --noconfirm python python-gobject python-cairo gtk3 xdg-desktop-portal ;;
            apk) privileged apk add python3 py3-gobject3 py3-cairo gtk+3.0 xdg-desktop-portal ;;
            xbps) privileged xbps-install -S -y python3 python3-gobject python3-cairo gtk+3 xdg-desktop-portal ;;
        esac
    fi
    /usr/bin/python3 -c "import sys; assert sys.version_info >= (3,9); import gi, cairo; gi.require_version('Gtk','3.0'); gi.require_foreign('cairo'); from gi.repository import Gtk" || die 'Python 3.9+ / GTK3 / Cairo dependencies are unavailable.'
    # Validate all archive members before extracting the verified release.
    /usr/bin/python3 - "$temp_dir/$artifact" "$temp_dir" <<'PY'
import pathlib, sys, tarfile
with tarfile.open(sys.argv[1], 'r:gz') as archive:
    for member in archive.getmembers():
        path = pathlib.PurePosixPath(member.name)
        if path.is_absolute() or '..' in path.parts or not (member.isfile() or member.isdir()):
            raise SystemExit('Unsafe archive member: ' + member.name)
    archive.extractall(sys.argv[2])
PY
    args=()
    if [[ $no_setup == 1 ]]; then args+=(--no-setup); fi
    /usr/bin/python3 "$temp_dir/quick-screenshot-$version/install.py" "${args[@]}"
fi
printf '%s\n' 'Quick Screenshot installed. Run quick-screenshot to capture; log in again for autostart.'
