#!/bin/sh
# Resolves every Alpine package of the build, and prints the lock to
# standard output. "just lock" runs it in the build container with network
# access, and writes the output to alpine.lock.
#
# The packages are the tools of the build container that build.conf
# names, the packages of the live system in the world file, and the
# kernel and boot loader packages that mkimage.sh adds for the profile.
# The solver of apk picks the newest version of each in the release
# branch, with every dependency. apk fetch downloads them into the cache
# and checks them against the index that Alpine signed. The lock records
# the SHA-256 of each file, so every later download, from any mirror,
# must yield the same bytes.
#
# busybox sh ignores set -e inside command substitutions, so every step
# that can fail writes to a file instead.

# shellcheck shell=busybox
set -eu -o pipefail

# shellcheck source=lib.sh
. /src/scripts/lib.sh

records=/work/records
resolved=/work/resolved

use_alpine_repositories() {
	cat >/etc/apk/repositories <<-EOF
		$ALPINE_MIRROR/$ALPINE_BRANCH/main
		$ALPINE_MIRROR/$ALPINE_BRANCH/community
	EOF
	apk update --quiet
}

# Downloads the aports scripts of APORTS_COMMIT into the cache, and prints
# their lock records.
lock_aports_files() {
	for path in $aports_files; do
		url=$(aports_url "$path")
		target="$aports_cache/$path"
		mkdir -p "${target%/*}"
		wget -q -O "$target" "$url" || die "download $url"
		echo "aports $APORTS_COMMIT $path $(sha256_of "$target")"
	done
}

# Loads the mkimage profile, for the packages that it names. The profile
# reads the world file from DISKBENCH_WORLD, and sets the variables that
# the functions below read, such as kernel_flavors and apks.
# shellcheck disable=SC2034,SC2154
load_profile() {
	# shellcheck disable=SC1091 # The file comes from the cache.
	. "$aports_cache/scripts/mkimg.base.sh"
	# shellcheck source=../mkimage/mkimg.diskbench.sh
	. "$mkimage_dir/mkimg.diskbench.sh"
	DISKBENCH_WORLD="$world_file"
	profile_diskbench
}

# The packages that mkimage.sh and update-kernel install to build the
# kernel, the initramfs, and the modloop, as section_kernels of
# mkimg.base.sh names them.
# shellcheck disable=SC2154 # The profile sets kernel_flavors.
kernel_roots() {
	echo alpine-base
	for flavor in $kernel_flavors; do
		echo "linux-$flavor linux-firmware wireless-regdb ${modloop_addons:-}"
		for addon in $kernel_addons; do
			echo "$addon-$flavor"
		done
	done
}

# The packages that mkimage.sh unpacks files from onto the boot medium:
# the boot loaders and the CPU microcode.
boot_file_roots() {
	echo "syslinux grub-efi $boot_addons"
}

# The packages of the boot repository on the medium. A package of the
# packages directory is built from its APKBUILD, so its dependencies take
# its place.
boot_repository_roots() {
	for name in $apks; do
		apkbuild="$packages_dir/$name/APKBUILD"
		if [ -f "$apkbuild" ]; then
			apkbuild_depends "$apkbuild"
		else
			echo "$name"
		fi
	done
}

# shellcheck disable=SC2154 # The APKBUILD sets depends.
apkbuild_depends() {
	(
		set +u
		# shellcheck disable=SC1090 # The APKBUILDs are part of the repository.
		. "$1"
		echo "$depends"
	)
}

# Prints NAME VERSION URL of every package that the solver picks for the
# root packages in the arguments, with all their dependencies.
resolve() {
	apk query --recursive --from repositories --arch "$ARCH" \
		--fields name,version,download-url "$@" |
		awk '
			/^Name: / { name = $2 }
			/^Version: / { version = $2 }
			/^Download-URL: / { print name, version, $2 }
		'
}

# Writes NAME VERSION URL of every package of the build to $resolved.
resolve_packages() {
	unsorted="$resolved.unsorted"
	# shellcheck disable=SC2046,SC2086 # The roots are lists of names.
	{
		resolve $BUILDER_PACKAGES
		resolve $(kernel_roots)
		resolve $(boot_file_roots)
		resolve $(boot_repository_roots)
	} >"$unsorted"
	sort -u "$unsorted" >"$resolved"
}

# Downloads the resolved packages into the cache. apk fetch takes no
# versions, so it fetches the newest, which the solver picked as well.
# Each resolved version must arrive, or the branch changed in between.
download_packages() {
	msg "download $(wc -l <"$resolved") packages into the cache"
	mkdir -p "$apk_cache"
	# shellcheck disable=SC2046 # Each line yields one package name.
	apk fetch --quiet --arch "$ARCH" --output "$apk_cache" \
		$(awk '{ print $1 }' "$resolved")
	while read -r name version _url; do
		[ -f "$apk_cache/$name-$version.apk" ] ||
			die "download $name-$version: the branch changed meanwhile, run just lock again"
	done <"$resolved"
}

# Prints the lock records of the resolved packages.
lock_packages() {
	repository_prefix="$ALPINE_MIRROR/$ALPINE_BRANCH/"
	while read -r name version url; do
		repository=${url#"$repository_prefix"}
		repository=${repository%%/*}
		sha256=$(sha256_of "$apk_cache/$name-$version.apk")
		echo "package $ARCH $repository $name $version $sha256"
	done <"$resolved"
}

print_lock() {
	cat <<-EOF
		# The downloaded inputs of the build, pinned by SHA-256. "just lock"
		# writes this file from build.conf, the world file, and the mkimage
		# profile. Do not edit it by hand.
		#
		# alpine BRANCH
		# aports COMMIT PATH SHA256
		# package ARCH REPOSITORY NAME VERSION SHA256
	EOF
	echo "alpine $ALPINE_BRANCH"
	cat "$records"
}

check_container_arch
use_alpine_repositories
mkdir -p /work
lock_aports_files >"$records"
load_profile
resolve_packages
download_packages
lock_packages >>"$records"
print_lock
