#!/usr/bin/env bash
# Write the LANOS image to a USB stick.
#
# Refuses anything that is not an unmounted, USB-attached whole disk and asks for
# confirmation. USB SSD sticks often report themselves as non-removable, so the
# transport is checked instead of the removable flag.
#
# Afterwards the stick gets the URL of the game library it installs games from (see
# set-library.sh) and the SSH public key (see add-ssh-key.sh). Without an explicit key
# the default ~/.ssh/lanos_ed25519.pub is used if it exists; otherwise the stick gets
# no remote access.
#
# Usage: scripts/flash.sh /dev/sdX <library URL> [public key file]
#   e.g. scripts/flash.sh /dev/sdX http://master.local:5000
set -euo pipefail

die() {
  echo "error: $*" >&2
  exit 1
}

[[ $# -eq 2 || $# -eq 3 ]] || die "usage: $0 /dev/sdX <library URL> [public key file]"
dev=$1
url=$2
default_key="$HOME/.ssh/lanos_ed25519.pub"
key=${3:-$default_key}
repo=$(cd "$(dirname "$0")/.." && pwd)
image_dir="$repo/result-image"
image="$image_dir/lanos.img"
bmap="$image_dir/lanos.bmap"

[[ -f $image ]] || die "no image at $image, build it first: nix build .#image -o result-image"
[[ $url =~ ^https?://[^[:space:]]+$ ]] || die "$url is not an http:// or https:// URL"
[[ $# -eq 2 || -f $key ]] || die "no public key at $key"
[[ -b $dev ]] || die "$dev is not a block device"
[[ $(lsblk -dno TYPE "$dev") == disk ]] || die "$dev is not a whole disk"
[[ $(lsblk -dno TRAN "$dev") == usb ]] || die "$dev is not attached via USB"
mounts=$(lsblk -no MOUNTPOINTS "$dev" | grep -v '^$' || true)
[[ -z $mounts ]] || die "$dev has mounted filesystems, unmount them first: $mounts"

image_size=$(stat -c %s "$image")
dev_size=$(lsblk -bdno SIZE "$dev")
((dev_size >= image_size)) || die "$dev is smaller than the image"

lsblk -o NAME,SIZE,MODEL,TRAN,MOUNTPOINTS "$dev"
read -rp "Everything on $dev will be erased. Type the device path to continue: " answer
[[ $answer == "$dev" ]] || die "aborted"

bmaptool=$(nix build --inputs-from "$repo" --no-link --print-out-paths nixpkgs#bmaptool)/bin/bmaptool

# Writing needs root unless the device is writable for this user, e.g. through the disk
# group. Ask for the password once, then keep sudo's timestamp fresh during the long
# copy, so the following steps do not prompt again while nobody is watching.
sudo=()
if [[ ! -w $dev ]]; then
  sudo=(sudo)
  sudo -v
  while sudo -n -v 2> /dev/null; do sleep 60; done &
  keepalive=$!
  trap 'kill "$keepalive" 2> /dev/null' EXIT
fi

"${sudo[@]}" "$bmaptool" copy --bmap "$bmap" "$image" "$dev"
"$repo/scripts/set-library.sh" "$dev" "$url"

if [[ -f $key ]]; then
  "$repo/scripts/add-ssh-key.sh" "$dev" "$key"
else
  echo "No SSH key at $default_key, the stick has no remote access."
fi
echo "Done. The system partition grows to fill the stick on its first boot."
