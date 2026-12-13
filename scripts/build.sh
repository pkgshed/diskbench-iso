#!/bin/sh
# Builds the ISO with the features in the arguments from the cache,
# without network access. "just build" runs it in the build container
# after "just fetch", with the cache and the signing key read-only at
# /cache and /keys, and the output directory at /out.
#
# As root, it sets up the container: it checks the cache against the
# lock, installs the tools of the build from it, and trusts the signing
# key. mkimage.sh refuses to run as root, so build-iso.sh then builds the
# ISO and its release archive as an unprivileged user, and this script
# copies both to /out.
#
# SOURCE_DATE_EPOCH, the time of the commit, sets the timestamps in the
# ISO, and ISO_VERSION names it. With the same commit, features, cache,
# and signing key, the build writes the same ISO byte for byte.

# shellcheck shell=busybox
set -eu -o pipefail

# shellcheck source=lib.sh
. /src/scripts/lib.sh

: "${SOURCE_DATE_EPOCH:?set SOURCE_DATE_EPOCH to the time of the commit}"
: "${ISO_VERSION:?set ISO_VERSION to the version of the ISO}"

signing_key="/keys/$SIGNING_KEY_NAME"
builder=builder

verify_aports_files() {
	lock_records aports | while read -r _commit path sha256; do
		has_sha256 "$aports_cache/$path" "$sha256" ||
			die "verify $aports_cache/$path: missing or other than in alpine.lock, run just fetch"
	done
}

# The container trusts the public key, to install from the repositories
# that the key signs.
prepare_signing_key() {
	[ -f "$signing_key" ] ||
		die "read signing key $signing_key: no such file, run just keygen"
	mkdir -p "${work_key%/*}"
	cp "$signing_key" "$work_key"
	openssl rsa -in "$work_key" -pubout -out "$work_key.pub" 2>/dev/null ||
		die "derive the public key of $signing_key"
	cp "$work_key.pub" /etc/apk/keys/
}

# The repository of the locked packages gets a signed index, like any
# other. It becomes the only repository of the container as well.
sign_alpine_repository() {
	PACKAGER_PRIVKEY="$work_key" abuild-sign -q "$alpine_repository/$ARCH/APKINDEX.tar.gz"
	echo "$alpine_repository" >/etc/apk/repositories
}

# abuild expects its users in the abuild group.
add_builder() {
	adduser -D -G abuild "$builder"
	chown -R "$builder:abuild" /work
}

# select_features has checked the names of the features, so they can go
# into the command.
build_iso_as_builder() {
	HOME="/home/$builder" su -p -s /bin/sh "$builder" -c "sh /src/scripts/build-iso.sh $features"
}

# The output directory receives the ISO, which the boot tests boot, and
# the release archive, which CI and the releases publish, each with its
# checksum.
publish_release() {
	for file in "$iso" "$release_archive"; do
		cp "$iso_dir/$file" "/out/$file"
		(cd /out && sha256sum "$file" >"$file.sha256")
		msg "wrote $file"
		cat "/out/$file.sha256" >&2
	done
}

export ISO_VERSION SOURCE_DATE_EPOCH

check_container_arch
select_features "$@"
check_lock_matches_config
verify_aports_files
setup_alpine_repository
install_builder_packages
prepare_signing_key
sign_alpine_repository
add_builder
build_iso_as_builder
publish_release
