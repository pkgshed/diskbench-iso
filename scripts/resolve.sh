# Resolves the Alpine packages of a build, with the solver of apk, against
# the release branch on the mirror. lock.sh and check-lock.sh source this
# file after lib.sh.
#
# The packages of a build are the tools of the build container that
# build.conf names, the packages of its world, and the kernel and boot
# loader packages that mkimage.sh adds for the profile. The solver picks
# the newest version of each in the release branch, with every
# dependency.

# shellcheck shell=busybox
# shellcheck disable=SC2153,SC2154 # lib.sh, which comes first, sets the paths.

use_alpine_repositories() {
	cat >/etc/apk/repositories <<-EOF
		$ALPINE_MIRROR/$ALPINE_BRANCH/main
		$ALPINE_MIRROR/$ALPINE_BRANCH/community
	EOF
	apk update --quiet
}

# Loads mkimg.base.sh from the path in the argument, and the mkimage
# profile of the ISO, for the packages that the profile names.
load_profiles() {
	# shellcheck disable=SC1090 # The aports scripts come from the cache.
	. "$1"
	# shellcheck source=../mkimage/mkimg.diskbench.sh
	. "$mkimage_dir/mkimg.diskbench.sh"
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

# Writes NAME VERSION URL of every package that a build with the features
# in the remaining arguments needs to the file in the first argument,
# sorted by name. The profile reads the world and the features from the
# DISKBENCH variables.
# shellcheck disable=SC2034
resolve_build() {
	output=$1
	shift
	select_features "$@"
	compose_world "$output.world"
	DISKBENCH_WORLD="$output.world"
	DISKBENCH_FEATURES="$features"
	DISKBENCH_FEATURES_DIR="$features_dir"
	profile_diskbench

	# shellcheck disable=SC2046,SC2086 # The roots are lists of names.
	{
		resolve $BUILDER_PACKAGES
		resolve $(kernel_roots)
		resolve $(boot_file_roots)
		resolve $(boot_repository_roots)
	} >"$output.unsorted"
	sort -u "$output.unsorted" >"$output"
}

# Prints the lines of the resolved packages in the second file whose
# package is not among those in the first file.
packages_beyond() {
	awk 'NR == FNR { base[$1] = 1; next } !($1 in base)' "$1" "$2"
}
