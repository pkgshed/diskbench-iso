#!/bin/sh
# Pins every Alpine package of the build: those of the base ISO in
# alpine.lock, and those that each feature adds in the alpine.lock of the
# feature. "just lock" runs it in the build container with network access,
# and copies the lock files from the lock directory into the repository.
#
# apk fetch downloads each package into the cache and checks it against
# the index that Alpine signed. The lock records the SHA-256 of each file,
# so every later download, from any mirror, must yield the same bytes.
#
# busybox sh ignores set -e inside command substitutions, so every step
# that can fail writes to a file instead.

# shellcheck shell=busybox
set -eu -o pipefail

# shellcheck source=lib.sh
. /src/scripts/lib.sh
# shellcheck source=resolve.sh
. /src/scripts/resolve.sh

lock_dir=/lock
base_resolved=/work/base.resolved

# The files of resolved packages that the lock files pin: the base, and
# what each feature adds to it.
pinned_files="$base_resolved"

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

# Resolves the base ISO, and each feature on top of it. The packages that
# a feature adds to the base go to /work/feature-NAME.added.
resolve_features() {
	resolve_build "$base_resolved"
	for feature in $(available_features); do
		resolve_build "/work/feature-$feature.resolved" "$feature"
		packages_beyond "$base_resolved" "/work/feature-$feature.resolved" \
			>"/work/feature-$feature.added"
		pinned_files="$pinned_files /work/feature-$feature.added"
	done
}

# Each feature lock pins what the feature adds to the base ISO alone. A
# build with several features could need a package that no feature adds
# alone, such as a package that Alpine installs only when two others are
# both present. Such a package fails the lock.
check_feature_combination() {
	all_features=$(available_features)
	[ -n "$all_features" ] || return 0
	# shellcheck disable=SC2086 # all_features is a list of names.
	resolve_build /work/all-features.resolved $all_features
	# shellcheck disable=SC2086 # pinned_files is a list of paths.
	cat $pinned_files >/work/pinned
	packages_beyond /work/pinned /work/all-features.resolved >/work/unpinned
	if [ -s /work/unpinned ]; then
		die "pin $(awk '{ print $1 }' /work/unpinned | tr '\n' ' ')for all features together: add the packages to the world of a feature"
	fi
}

# Downloads the resolved packages into the cache. apk fetch takes no
# versions, so it fetches the newest, which the solver picked as well.
# Each resolved version must arrive, or the branch changed in between.
download_packages() {
	# shellcheck disable=SC2086 # pinned_files is a list of paths.
	sort -u $pinned_files >/work/download
	msg "download $(wc -l </work/download) packages into the cache"
	mkdir -p "$apk_cache"
	# shellcheck disable=SC2046 # Each line yields one package name.
	apk fetch --quiet --arch "$ARCH" --output "$apk_cache" \
		$(awk '{ print $1 }' /work/download)
	while read -r name version _url; do
		[ -f "$apk_cache/$name-$version.apk" ] ||
			die "download $name-$version: the branch changed meanwhile, run just lock again"
	done </work/download
}

# Prints the lock records of the resolved packages in the file in the
# argument.
package_records() {
	repository_prefix="$ALPINE_MIRROR/$ALPINE_BRANCH/"
	while read -r name version url; do
		repository=${url#"$repository_prefix"}
		repository=${repository%%/*}
		sha256=$(sha256_of "$apk_cache/$name-$version.apk")
		echo "package $ARCH $repository $name $version $sha256"
	done <"$1"
}

write_base_lock() {
	cat <<-EOF
		# The downloaded inputs of the base ISO, pinned by SHA-256. "just lock"
		# writes this file from build.conf, the world file, and the mkimage
		# profile. Do not edit it by hand.
		#
		# alpine BRANCH
		# aports COMMIT PATH SHA256
		# package ARCH REPOSITORY NAME VERSION SHA256
	EOF
	echo "alpine $ALPINE_BRANCH"
	cat /work/aports.records
	package_records "$base_resolved"
}

write_feature_lock() {
	feature=$1
	cat <<-EOF
		# The Alpine packages that the $feature feature adds to the base ISO,
		# pinned by SHA-256. "just lock" writes this file from the files of
		# the feature. Do not edit it by hand.
		#
		# alpine BRANCH
		# package ARCH REPOSITORY NAME VERSION SHA256
	EOF
	echo "alpine $ALPINE_BRANCH"
	package_records "/work/feature-$feature.added"
}

check_container_arch
use_alpine_repositories
mkdir -p /work
lock_aports_files >/work/aports.records
load_profiles "$aports_cache/scripts/mkimg.base.sh"
resolve_features
check_feature_combination
download_packages

write_base_lock >"$lock_dir/alpine.lock"
for feature in $(available_features); do
	mkdir -p "$lock_dir/features/$feature"
	write_feature_lock "$feature" >"$lock_dir/features/$feature/alpine.lock"
done
