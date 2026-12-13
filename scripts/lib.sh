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
features_dir="$src/features"

apk_cache="$cache/apk/$ARCH"
aports_cache="$cache/aports/$APORTS_COMMIT"
distfiles="$cache/distfiles"
firmware_licences_cache="$cache/firmware-licences"

# The scripts of the aports repository that the build runs. mkimage.sh
# loads every mkimg.*.sh next to it as a profile.
aports_files="scripts/mkimage.sh scripts/mkimg.base.sh"

# The working directories of the build, inside the container: the
# repository of the locked Alpine packages, the repository that abuild
# builds the local packages into, the copy of the signing key, the
# directory that mkimage.sh writes the ISO to, the licences folder, and
# the licence files from the sources of projects, by origin.
alpine_repository=/work/repository/alpine
local_repository=/work/repository
work_key="/work/keys/$SIGNING_KEY_NAME"
iso_dir=/work/iso
licenses_dir=/work/licenses
sources_dir=/work/sources

# The ISO and its release archive, a zip that holds the ISO and the
# licences folder below a directory of the same name.
release_name="diskbench-live-${ISO_VERSION:-}-$ARCH"
iso="$release_name.iso"
release_archive="$release_name.zip"

# The files of the build, as select_features sets them: those of the base
# ISO, followed by those of each selected feature.
features=""
lock_files="$lock_file"
world_files="$world_file"
overlay_dirs="$overlay_dir"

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
	echo "$APORTS_MIRROR/$APORTS_COMMIT/$1"
}

# Clones the tag in the first argument of linux-firmware into the
# directory in the second, without the content of its files. git warns
# that the tag is not a commit: the tag is annotated, and points to one.
clone_firmware_tag() {
	tag=$1 directory=$2
	git clone --quiet --depth 1 --filter=blob:none --no-checkout --branch "$tag" \
		"$LINUX_FIRMWARE_REPOSITORY" "$directory"
}

# Checks out the files whose paths the file in the second argument names
# into the clone in the first. git downloads the content of these files
# only. sparse-checkout reads each path as a pattern, so a path must hold
# no pattern character, which would match other files.
check_out_firmware_files() {
	directory=$1 paths=$2
	if grep -q -v -E '^[A-Za-z0-9._/+-]+$' "$paths"; then
		die "check out $paths: a path holds a pattern character"
	fi
	sed 's|^|/|' "$paths" | git -C "$directory" sparse-checkout set --no-cone --stdin
	git -C "$directory" checkout --quiet
}

# Prints the names of the features that the features directory defines.
available_features() {
	for dir in "$features_dir"/*/; do
		if [ -d "$dir" ]; then
			dir=${dir%/}
			echo "${dir##*/}"
		fi
	done
}

# Selects the features in the arguments for the build. A feature adds its
# lock file, and its world file and overlay directory when it has them,
# after those of the base ISO. The names also become paths, so they are
# checked first.
select_features() {
	features="$*"
	lock_files="$lock_file"
	world_files="$world_file"
	overlay_dirs="$overlay_dir"
	for feature in $features; do
		case "$feature" in
		*[!a-z0-9-]*)
			die "select feature $feature: invalid name, see just list-features"
			;;
		esac
		dir="$features_dir/$feature"
		[ -d "$dir" ] ||
			die "select feature $feature: no such feature, see just list-features"
		lock_files="$lock_files $dir/alpine.lock"
		if [ -f "$dir/world" ]; then
			world_files="$world_files $dir/world"
		fi
		if [ -d "$dir/overlay" ]; then
			overlay_dirs="$overlay_dirs $dir/overlay"
		fi
	done
}

# Writes the world of the selected features to FILE: the world files, one
# after the other.
compose_world() {
	# shellcheck disable=SC2086 # world_files is a list of paths.
	cat $world_files >"$1"
}

# The container runs natively, so it builds for its own architecture.
check_container_arch() {
	container_arch=$(apk --print-arch)
	[ "$container_arch" = "$ARCH" ] ||
		die "build $ARCH: the build container runs on $container_arch"
}

# Prints the fields of the records of KIND in alpine.lock, without the
# kind.
lock_records() {
	[ -f "$lock_file" ] || die "read $lock_file: no such file, run just lock"
	awk -v kind="$1" '$1 == kind { sub(/^[^ ]+ /, ""); print }' "$lock_file"
}

# Prints REPOSITORY NAME VERSION SHA256 of each package of $ARCH that the
# lock files of the selected features pin.
locked_packages() {
	# shellcheck disable=SC2086 # lock_files is a list of paths.
	awk -v arch="$ARCH" '$1 == "package" && $2 == arch { print $3, $4, $5, $6 }' $lock_files
}

# The lock files pin the packages of one release branch, and alpine.lock
# pins the aports scripts of one commit. When build.conf names others, the
# lock files are out of date.
check_lock_matches_config() {
	for file in $lock_files; do
		[ -f "$file" ] || die "read $file: no such file, run just lock"
		locked_branch=$(awk '$1 == "alpine" { print $2 }' "$file")
		[ "$locked_branch" = "$ALPINE_BRANCH" ] ||
			die "$file pins Alpine $locked_branch, build.conf names $ALPINE_BRANCH: run just lock"
	done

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
			die "verify $package: missing or other than in the lock, run just fetch"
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
