#!/bin/sh -e
# Writes the apkovl of the diskbench live system: the archive that the
# init of the initramfs unpacks over the root filesystem before it
# installs the packages of /etc/apk/world. mkimage.sh runs this script in
# an empty directory, with the host name as its only argument, and takes
# HOSTNAME.apkovl.tar.gz from there.
#
# The archive holds the overlay directory of the repository and the files
# that come from the build: the world, the host name, the version of the
# ISO, and the links that enable the services. The build exports
# DISKBENCH_OVERLAY, DISKBENCH_WORLD, ISO_VERSION, and SOURCE_DATE_EPOCH.

hostname="$1"
if [ -z "$hostname" ]; then
	echo "usage: $0 hostname" >&2
	exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

rc_add() {
	mkdir -p "$tmp/etc/runlevels/$2"
	ln -s "/etc/init.d/$1" "$tmp/etc/runlevels/$2/$1"
}

cp -R "$DISKBENCH_OVERLAY"/. "$tmp"/

mkdir -p "$tmp/etc/apk"
sed -e 's/#.*//' "$DISKBENCH_WORLD" | tr -s ' \t' '\n' | sed '/^$/d' | sort \
	>"$tmp/etc/apk/world"
echo "$hostname" >"$tmp/etc/hostname"
echo "$ISO_VERSION" >"$tmp/etc/diskbench-live-release"

# With an apkovl, the init of the initramfs enables no services itself,
# except hwclock or swclock, whichever fits the hardware. These are the
# services of the apkovl of Alpine, plus those of the live system.
rc_add devfs sysinit
rc_add dmesg sysinit
rc_add mdev sysinit
rc_add hwdrivers sysinit
rc_add modloop sysinit

rc_add modules boot
rc_add sysctl boot
rc_add hostname boot
rc_add bootmisc boot
rc_add syslog boot
rc_add loopback boot

rc_add dhcpcd default
rc_add chronyd default
rc_add live-password default
rc_add sshd default
rc_add local default

rc_add mount-ro shutdown
rc_add killprocs shutdown
rc_add savecache shutdown

# Fixed names, owners, modes, and times make the archive the same in every
# build, whatever the umask of the checkout. The modes give directories
# and executables 755, and other files 644.
# shellcheck disable=SC2046 # Each entry of the directory is one argument.
tar -c -C "$tmp" \
	--format=ustar \
	--sort=name \
	--mtime="@$SOURCE_DATE_EPOCH" \
	--owner=0 --group=0 --numeric-owner \
	--mode='u=rwX,go=rX' \
	$(cd "$tmp" && ls) |
	gzip -9n >"$hostname.apkovl.tar.gz"
