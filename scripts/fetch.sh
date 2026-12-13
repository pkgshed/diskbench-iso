#!/bin/sh
# Downloads every input of the build into the cache: the aports scripts
# and the Alpine packages that alpine.lock pins, the packages that the
# lock files of the features in the arguments pin, and the sources that
# the APKBUILDs of the packages directory pin. "just fetch" runs it in the
# build container with network access. A file in the cache that matches
# its checksum stays, so a second fetch downloads nothing.

# shellcheck shell=busybox
set -eu -o pipefail

# shellcheck source=lib.sh
. /src/scripts/lib.sh

# Downloads URL to TARGET, unless TARGET has the SHA-256 checksum already.
fetch_file() {
	url=$1 target=$2 sha256=$3
	if has_sha256 "$target" "$sha256"; then
		return 0
	fi
	msg "download $url"
	mkdir -p "${target%/*}"
	wget -q -O "$target.part" "$url" || die "download $url"
	if ! has_sha256 "$target.part" "$sha256"; then
		rm -f "$target.part"
		die "verify $url: checksum differs from alpine.lock, run just lock"
	fi
	mv "$target.part" "$target"
}

fetch_aports_files() {
	lock_records aports | while read -r _commit path sha256; do
		fetch_file "$(aports_url "$path")" "$aports_cache/$path" "$sha256"
	done
}

fetch_alpine_packages() {
	locked_packages | while read -r repository name version sha256; do
		fetch_file "$(alpine_package_url "$repository" "$name" "$version")" \
			"$apk_cache/$name-$version.apk" "$sha256"
	done
}

# abuild downloads the sources of each APKBUILD into the cache, and checks
# them against the checksums of the APKBUILD. It runs as the lock pins it,
# from the cache. abuild writes next to the APKBUILD, so each runs from a
# copy of the packages directory.
fetch_package_sources() {
	setup_alpine_repository
	install_builder_packages
	mkdir -p "$distfiles"
	cp -R "$packages_dir" /work/packages
	for apkbuild in /work/packages/*/APKBUILD; do
		(cd "${apkbuild%/*}" && SRCDEST="$distfiles" abuild -F fetch verify)
	done
}

check_container_arch
select_features "$@"
check_lock_matches_config
fetch_aports_files
fetch_alpine_packages
fetch_package_sources
msg "the cache holds every input of the build"
