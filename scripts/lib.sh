# Shared settings and functions of the scripts that run in the build
# container. The container mounts the repository at /src and the download
# cache at /cache. Each script sources this file first.

# shellcheck shell=busybox
# shellcheck disable=SC2034 # The scripts that source this file use its paths.

src=/src
cache=/cache

# shellcheck source=../build.conf
. "$src/build.conf"

lock_file="$src/alpine.lock"
world_file="$src/world"
packages_dir="$src/packages"
mkimage_dir="$src/mkimage"
overlay_dir="$src/overlay"

apk_cache="$cache/apk/$ARCH"
aports_cache="$cache/aports/$APORTS_COMMIT"
distfiles="$cache/distfiles"

# The scripts of the aports repository that the build runs. mkimage.sh
# loads every mkimg.*.sh next to it as a profile.
aports_files="scripts/mkimage.sh scripts/mkimg.base.sh"

# The working directories of the build, inside the container: the
# repository of the locked Alpine packages, the repository that abuild
# builds the local packages into, the copy of the signing key, and the
# directory that mkimage.sh writes the ISO to.
alpine_repository=/work/repository/alpine
local_repository=/work/repository
work_key="/work/keys/$SIGNING_KEY_NAME"
iso_dir=/work/iso
iso="diskbench-live-${ISO_VERSION:-}-$ARCH.iso"

msg() {
	printf '%s: %s\n' "${0##*/}" "$*" >&2
}

die() {
	msg "$*"
	exit 1
}

sha256_of() {
	sha256sum "$1" | cut -d ' ' -f 1
}

# Succeeds when FILE exists and has the SHA-256 checksum EXPECTED.
has_sha256() {
	[ -f "$1" ] && [ "$(sha256_of "$1")" = "$2" ]
}

alpine_package_url() {
	repository=$1 name=$2 version=$3
	echo "$ALPINE_MIRROR/$ALPINE_BRANCH/$repository/$ARCH/$name-$version.apk"
}

aports_url() {
	echo "https://gitlab.alpinelinux.org/alpine/aports/-/raw/$APORTS_COMMIT/$1"
}

# The container runs natively, so it builds for its own architecture.
check_container_arch() {
	container_arch=$(apk --print-arch)
	[ "$container_arch" = "$ARCH" ] ||
		die "build $ARCH: the build container runs on $container_arch"
}

# Prints the fields of the lock records of KIND, without the kind.
lock_records() {
	[ -f "$lock_file" ] || die "read $lock_file: no such file, run just lock"
	awk -v kind="$1" '$1 == kind { sub(/^[^ ]+ /, ""); print }' "$lock_file"
}

# Prints REPOSITORY NAME VERSION SHA256 of each locked package of $ARCH.
locked_packages() {
	lock_records package |
		awk -v arch="$ARCH" '$1 == arch { print $2, $3, $4, $5 }'
}

# The lock pins the packages of one release branch and the aports scripts
# of one commit. When build.conf names others, the lock is out of date.
check_lock_matches_config() {
	locked_branch=$(lock_records alpine)
	[ "$locked_branch" = "$ALPINE_BRANCH" ] ||
		die "lock pins Alpine $locked_branch, build.conf names $ALPINE_BRANCH: run just lock"

	other_commits=$(lock_records aports | awk -v commit="$APORTS_COMMIT" '$1 != commit')
	[ -z "$other_commits" ] ||
		die "lock pins other aports scripts than commit $APORTS_COMMIT of build.conf: run just lock"

	[ -n "$(locked_packages)" ] ||
		die "lock pins no packages for $ARCH: run just lock"
}

# Sets up a repository of the locked packages from the cache. Each package
# must match its checksum in the lock. The index of the repository is not
# signed yet, because the tools that sign it are among its packages.
setup_alpine_repository() {
	mkdir -p "$alpine_repository/$ARCH"
	locked_packages | while read -r _repository name version sha256; do
		package="$apk_cache/$name-$version.apk"
		has_sha256 "$package" "$sha256" ||
			die "verify $package: missing or other than in alpine.lock, run just fetch"
		ln -s "$package" "$alpine_repository/$ARCH/"
	done
	apk index --quiet --rewrite-arch "$ARCH" \
		--output "$alpine_repository/$ARCH/APKINDEX.tar.gz" \
		"$alpine_repository/$ARCH"/*.apk
}

# Installs the tools of the build from the repository of the locked
# packages, without network access. Every package in it matched the lock,
# so the installation accepts the unsigned index.
install_builder_packages() {
	# shellcheck disable=SC2086 # BUILDER_PACKAGES is a list of names.
	apk add --quiet --no-network --allow-untrusted \
		--repositories-file /dev/null --repository "$alpine_repository" \
		$BUILDER_PACKAGES
}
