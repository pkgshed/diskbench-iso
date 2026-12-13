#!/bin/sh
# Builds the local packages, the licences folder, the ISO with the
# features in the arguments, and the release archive, as an unprivileged
# user in the build container that build.sh has set up. It works in
# /work only, and leaves the ISO and the release archive in the ISO
# directory there.

# shellcheck shell=busybox
set -eu -o pipefail

# shellcheck source=lib.sh
. /src/scripts/lib.sh

# abuild, abuild-sign, and mkimage.sh take the private key from
# PACKAGER_PRIVKEY, and the public key from the same path with .pub.
export PACKAGER_PRIVKEY="$work_key"

# abuild builds the packages of the packages directory into a signed
# repository, from the sources in the cache. abuild writes next to the
# APKBUILD, and locks each source next to the source, so both come from
# copies. The packages only install files, so abuild skips its check of
# the build dependencies with -d. Their runtime dependencies are on the
# boot medium.
build_local_packages() {
	cp -R "$packages_dir" /work/packages
	cp -R "$distfiles" /work/distfiles
	for apkbuild in /work/packages/*/APKBUILD; do
		(
			cd "${apkbuild%/*}"
			SRCDEST=/work/distfiles REPODEST="$local_repository" \
				PACKAGER="diskbench-iso" abuild -d -q
		)
	done
}

# Copies the licence files of linux-firmware that alpine.lock pins from
# the cache into the sources folder, below the origin of the firmware
# packages. Each must match its checksum in the lock.
prepare_firmware_licences() {
	lock_records firmware-licence | while read -r tag path sha256; do
		cached="$firmware_licences_cache/$tag/$path"
		has_sha256 "$cached" "$sha256" ||
			die "verify $cached: missing or other than in alpine.lock, run just fetch"
		target="$sources_dir/linux-firmware/$path"
		mkdir -p "${target%/*}"
		cp "$cached" "$target"
	done
}

# The licences folder lists every package of the build: those that the
# lock files of the selected features pin, and the local packages. The
# licence files from the sources of projects come with it.
collect_licences() {
	mkdir -p "$sources_dir"
	prepare_firmware_licences
	locked_packages | while read -r _repository name version _sha256; do
		echo "$apk_cache/$name-$version.apk"
	done >/work/packages.list
	for package in "$local_repository/packages/$ARCH"/*.apk; do
		echo "$package"
	done >>/work/packages.list
	# shellcheck disable=SC2046 # Each line is the path of one package.
	sh "$src/scripts/licenses.sh" "$licenses_dir" /usr/share/spdx/text "$src" "$sources_dir" \
		$(cat /work/packages.list)
}

# mkimage.sh loads the profiles next to it, so the aports scripts and the
# scripts of the mkimage directory go into one directory.
prepare_mkimage() {
	mkdir -p /work/mkimage
	for path in $aports_files; do
		cp "$aports_cache/$path" /work/mkimage/
	done
	cp "$mkimage_dir"/*.sh /work/mkimage/
}

# mkimage.sh runs update-kernel to build the kernel, the initramfs, and
# the modloop. run_mkimage puts a patched copy first on the PATH, which
# leaves out the firmware that the profile names. The patch must apply
# without fuzz, so a changed update-kernel stops the build until the
# patch follows it.
patch_update_kernel() {
	mkdir -p /work/bin
	cp /usr/sbin/update-kernel /work/bin/update-kernel
	patch --quiet --fuzz=0 --no-backup-if-mismatch \
		/work/bin/update-kernel "$mkimage_dir/update-kernel.patch"
}

# mkimage.sh reads the apkovl script of the profile from the working
# directory, so it runs in its own. The profile and the apkovl script
# read the world, the overlays, the features, and the licences folder
# from the DISKBENCH variables.
run_mkimage() {
	compose_world /work/world
	(
		cd /work/mkimage
		PATH="/work/bin:$PATH" \
			DISKBENCH_WORLD=/work/world \
			DISKBENCH_OVERLAYS="$overlay_dirs" \
			DISKBENCH_FEATURES="$features" \
			DISKBENCH_FEATURES_DIR="$features_dir" \
			DISKBENCH_LICENSES="$licenses_dir" \
			sh ./mkimage.sh \
			--tag "$ISO_VERSION" \
			--arch "$ARCH" \
			--profile diskbench \
			--workdir /work/mkimage-work \
			--outdir "$iso_dir" \
			--repository "$alpine_repository" \
			--repository "$local_repository/packages"
	)
}

# Packs the ISO and the licences folder into the release archive. Its
# bytes depend on their content only: the entries are sorted, all with
# the time of the commit and fixed modes, and without the extra
# attributes of the build host. zip stores them, because the ISO is
# compressed already.
pack_release_archive() {
	staging="/work/release/$release_name"
	mkdir -p "$staging"
	cp "$iso_dir/$iso" "$staging/$iso"
	cp -R "$licenses_dir" "$staging/licenses"
	find "$staging" -type d -exec chmod 755 {} +
	find "$staging" -type f -exec chmod 644 {} +
	find "$staging" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
	(
		cd /work/release
		find "$release_name" -type f | LC_ALL=C sort >/work/release.list
		TZ=UTC zip -q -X -0 -D -@ "$iso_dir/$release_archive" </work/release.list
	)
}

select_features "$@"
build_local_packages
collect_licences
prepare_mkimage
patch_update_kernel
run_mkimage
pack_release_archive
