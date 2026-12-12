#!/bin/bash
# Only in an ephemeral test root inside job 115. Positive control and both hook triggers.
set -euo pipefail
test "$(pwd)" != / && [[ "$PWD" = /run/eyelinux.* ]]
root="$PWD/testroot"
mkdir -p "$root"/{var/lib/pacman,etc/pacman.d/hooks,usr/bin}
printf 'int main(void) { return 1; }\n' | cc -static -x c - -o "$root/usr/bin/false"
cp lab/00-eyelinux-guard.hook "$root/etc/pacman.d/hooks/"
printf '[options]\nArchitecture = auto\nSigLevel = Never\n' > "$PWD/test.conf"
mock() {
    local name=$1 item=$2
    mkdir -p "$name/$(dirname "$item")"
    printf 'pkgname = %s\npkgver = 1-1\narch = any\nsize = 1\npkgdesc = VM probe\n' "$name" > "$name/.PKGINFO"
    echo x > "$name/$item"
    bsdtar -cf "$name.pkg.tar" -C "$name" .PKGINFO "$item"
    pacman --config "$PWD/test.conf" --noconfirm --root "$root" --hookdir "$root/etc/pacman.d/hooks" -U "$PWD/$name.pkg.tar" > "$name.log" 2>&1
}
mock control usr/share/test
test -f "$root/usr/share/test"
if mock speakerguardd-v2 usr/share/lab; then exit 1; fi
if mock unrelated boot/vmlinuz; then exit 1; fi
for n in speakerguardd-v2 unrelated; do
    grep 'Eyelinux blocked' "$n.log" || { cat "$n.log"; exit 1; }
done
test ! -e "$root/usr/share/lab" && test ! -e "$root/boot/vmlinuz"
echo 'ALPM control installed in scratch root, package and file conflicts blocked'
