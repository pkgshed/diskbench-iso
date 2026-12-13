#!/bin/sh
# Downloads every input of the build into the cache: the aports scripts,
# the Alpine packages, and the licence files of linux-firmware that
# alpine.lock pins, the packages that the lock files of the features in
# the arguments pin, and the sources that the APKBUILDs of the packages
# directory pin. "just fetch" runs it in the build container with network
# access. A file in the cache that matches its checksum stays, so a second
# fetch downloads nothing.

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

# git checks out the licence files of linux-firmware that the cache
# lacks from their tag, and each must match its checksum in alpine.lock.
fetch_firmware_licences() {
	lock_records firmware-licence | while read -r tag path sha256; do
		has_sha256 "$firmware_licences_cache/$tag/$path" "$sha256" ||
			echo "$tag $path $sha256"
	done >/work/firmware-licences.missing
	awk '{ print $1 }' /work/firmware-licences.missing | sort -u >/work/firmware-licences.tags
	while read -r tag; do
		msg "check out the licence files of linux-firmware $tag"
		awk -v tag="$tag" '$1 == tag { print $2 }' /work/firmware-licences.missing \
			>"/work/firmware-licences-$tag.paths"
		clone_firmware_tag "$tag" "/work/linux-firmware/$tag"
		check_out_firmware_files "/work/linux-firmware/$tag" "/work/firmware-licences-$tag.paths"
	done </work/firmware-licences.tags
	while read -r tag path sha256; do
		checked_out="/work/linux-firmware/$tag/$path"
		has_sha256 "$checked_out" "$sha256" ||
			die "verify linux-firmware $tag $path: checksum differs from alpine.lock, run just lock"
		target="$firmware_licences_cache/$tag/$path"
		mkdir -p "${target%/*}"
		cp "$checked_out" "$target"
	done </work/firmware-licences.missing
}

fetch_alpine_packages() {
	locked_packages | while read -r repository name version sha256; do
		fetch_file "$(alpine_package_url "$repository" "$name" "$version")" \
			"$apk_cache/$name-$version.apk" "$sha256"
	done
}

# The builder packages come from the cache, as the lock pins them, for
# git and abuild.
install_tools() {
	setup_alpine_repository
	install_builder_packages
}

# abuild downloads the sources of each APKBUILD into the cache, and checks
# them against the checksums of the APKBUILD. abuild writes next to the
# APKBUILD, so each runs from a copy of the packages directory.
fetch_package_sources() {
	mkdir -p "$distfiles"
	cp -R "$packages_dir" /work/packages
	for apkbuild in /work/packages/*/APKBUILD; do
		(cd "${apkbuild%/*}" && SRCDEST="$distfiles" abuild -F fetch verify)
	done
}

check_container_arch
select_features "$@"
check_lock_matches_config
mkdir -p /work
fetch_aports_files
fetch_alpine_packages
install_tools
fetch_firmware_licences
fetch_package_sources
msg "the cache holds every input of the build"
