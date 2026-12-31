#!/bin/bash
set -euo pipefail
v=18
cp half8/init rootfs/init
chmod 755 rootfs/init
printf 'root:x:0:0:root:/root:/bin/sh\nlab:x:1000:1000:lab:/tmp:/bin/sh\n' >rootfs/etc/passwd
printf 'root:x:0:\nlab:x:1000:\n' >rootfs/etc/group
printf 'passwd: files\ngroup: files\nhosts: files\n' >rootfs/etc/nsswitch.conf
printf '127.0.0.1 localhost\n' >rootfs/etc/hosts
mkdir -p rootfs/usr/lib/postgresql/$v/bin
cp --parents -a /usr/share/postgresql/$v rootfs/
cp --parents -a /usr/lib/postgresql/$v/lib rootfs/
cp --parents -L /usr/lib/postgresql/$v/bin/{postgres,pg_ctl,pgbench,initdb} /usr/bin/setpriv rootfs/
snap_deps=()
if test "${HALF8_SNAP:-1}" = 1; then
    cp snap rootfs/bin/
    snap_deps=(./snap)
fi
for exe in /usr/lib/postgresql/$v/bin/{postgres,pg_ctl,pgbench,initdb} /usr/bin/setpriv "${snap_deps[@]}" /usr/lib/postgresql/$v/lib/{dict_snowball,plpgsql}.so; do
    ldd "$exe"
done | awk '{for (i=1;i<=NF;i++) if ($i ~ /^\//) print $i}' | sort -u | while read -r lib; do
    cp --parents -L "$lib" rootfs/
done
