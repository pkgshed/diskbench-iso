#!/bin/sh
# Builds the local packages and the ISO with the features in the
# arguments, as an unprivileged user in the build container that build.sh
# has set up. It works in /work only, and leaves the ISO in the ISO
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

# mkimage.sh loads the profiles next to it, so the aports scripts and the
# files of the mkimage directory go into one directory.
prepare_mkimage() {
	mkdir -p /work/mkimage
	for path in $aports_files; do
		cp "$aports_cache/$path" /work/mkimage/
	done
	cp "$mkimage_dir"/* /work/mkimage/
}

# mkimage.sh reads the apkovl script of the profile from the working
# directory, so it runs in its own. The profile and the apkovl script
# read the world, the overlays, and the features from the DISKBENCH
# variables.
run_mkimage() {
	compose_world /work/world
	cd /work/mkimage
	DISKBENCH_WORLD=/work/world \
		DISKBENCH_OVERLAYS="$overlay_dirs" \
		DISKBENCH_FEATURES="$features" \
		DISKBENCH_FEATURES_DIR="$features_dir" \
		sh ./mkimage.sh \
		--tag "$ISO_VERSION" \
		--arch "$ARCH" \
		--profile diskbench \
		--workdir /work/mkimage-work \
		--outdir "$iso_dir" \
		--repository "$alpine_repository" \
		--repository "$local_repository/packages"
}

select_features "$@"
build_local_packages
prepare_mkimage
run_mkimage
