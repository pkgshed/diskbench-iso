#!/bin/sh
# Compares the lock files of the base ISO and of each feature with the
# newest packages of the release branch, without downloading any package:
# apk reads only the index of the branch. "just check-lock" runs it in the
# build container with network access, and the lock workflow runs it
# every week. It lists the packages that changed, and fails when a lock
# file pins other packages than the branch offers.
#
# busybox sh ignores set -e inside command substitutions, so every step
# that can fail writes to a file instead.

# shellcheck shell=busybox
set -eu -o pipefail

# shellcheck source=lib.sh
. /src/scripts/lib.sh
# shellcheck source=resolve.sh
. /src/scripts/resolve.sh

mkimg_base=/work/aports/scripts/mkimg.base.sh
outdated=no

# The profile of the ISO builds on mkimg.base.sh, which must be the file
# that alpine.lock pins.
fetch_mkimg_base() {
	lock_records aports |
		awk '$2 == "scripts/mkimg.base.sh" { print $3 }' >/work/mkimg-base.sha256
	expected=$(cat /work/mkimg-base.sha256)
	url=$(aports_url scripts/mkimg.base.sh)
	mkdir -p "${mkimg_base%/*}"
	wget -q -O "$mkimg_base" "$url" || die "download $url"
	has_sha256 "$mkimg_base" "$expected" ||
		die "verify $url: checksum differs from alpine.lock, run just lock"
}

# Compares the packages that the lock file in the first argument pins with
# the resolved packages in the second, and lists the differences.
compare_lock() {
	lock=$1 resolved=$2
	awk -v arch="$ARCH" '$1 == "package" && $2 == arch { print $4, $5 }' "$lock" |
		sort >/work/locked
	awk '{ print $1, $2 }' "$resolved" | sort >/work/newest
	if ! diff -U0 /work/locked /work/newest >/work/difference; then
		msg "${lock#"$src"/} differs from $ALPINE_BRANCH, - pinned, + newest:"
		grep -E '^[-+][^-+]' /work/difference >&2
		outdated=yes
	fi
}

check_container_arch
# shellcheck disable=SC2046 # Each line is one feature name.
select_features $(available_features)
check_lock_matches_config
use_alpine_repositories
mkdir -p /work
fetch_mkimg_base
load_profiles "$mkimg_base"

resolve_build /work/base.resolved
compare_lock "$lock_file" /work/base.resolved
for feature in $(available_features); do
	resolve_build "/work/feature-$feature.resolved" "$feature"
	packages_beyond /work/base.resolved "/work/feature-$feature.resolved" \
		>"/work/feature-$feature.added"
	compare_lock "$features_dir/$feature/alpine.lock" "/work/feature-$feature.added"
done

[ "$outdated" = no ] || die "the lock files are out of date: run just lock"
msg "the lock files pin the newest packages of $ALPINE_BRANCH"
