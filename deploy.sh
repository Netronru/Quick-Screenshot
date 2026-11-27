#!/usr/bin/env bash
set -euo pipefail
[[ $# == 3 ]] || { printf 'Usage: bash deploy.sh USER@HOST /absolute/web/directory https://HOST/quick-screenshot\n' >&2; exit 1; }
ssh_target=$1
remote_directory=$2
public_url=${3%/}
# Keep remote shell operands constrained; authentication remains with SSH.
[[ $ssh_target =~ ^[a-zA-Z0-9_.@:-]+$ && $ssh_target != -* ]] || exit 1
[[ $remote_directory =~ ^/[a-zA-Z0-9_./-]+$ && $remote_directory != *..* ]] || exit 1
[[ $public_url == https://* && $public_url != *[[:space:]]* ]] || exit 1
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
python3 "$script_dir/build.py"
ssh "$ssh_target" "mkdir -p '$remote_directory'"
# Transfer payloads first, manifest and installer last.
scp "$script_dir/server/quick-screenshot-1.0.0-linux-any.tar.gz" "$script_dir/server/quick-screenshot_1.0.0_all.deb" "$ssh_target:$remote_directory/"
scp "$script_dir/server/SHA256SUMS" "$script_dir/server/install.sh" "$ssh_target:$remote_directory/"
printf 'Checking public files...\n'
scratch_dir=$(mktemp -d)
trap 'rm -rf -- "$scratch_dir"' EXIT
for name in install.sh SHA256SUMS quick-screenshot-1.0.0-linux-any.tar.gz quick-screenshot_1.0.0_all.deb; do
    curl -fsSL --proto '=https' --proto-redir '=https' "$public_url/$name" -o "$scratch_dir/$name"
    cmp "$script_dir/server/$name" "$scratch_dir/$name"
done
printf '\nInstallation command:\n'
printf "curl -fsSL --proto '=https' '%s/install.sh' | bash -s -- --base-url '%s'\n" "$public_url" "$public_url"
