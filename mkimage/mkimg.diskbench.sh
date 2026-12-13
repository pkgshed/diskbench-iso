# The mkimage profile of the diskbench live ISO. mkimage.sh loads it next
# to mkimg.base.sh of the aports repository, and the build selects it with
# --profile diskbench. scripts/resolve.sh loads it as well, to pin the
# packages that the profile names.
#
# The base profile of Alpine boots into a system that runs from RAM and
# installs its packages from the boot medium. This profile replaces the
# packages of the boot medium with the world of the live system, and the
# apkovl with one that sets up the live system. The build exports
# DISKBENCH_WORLD, the path of the world, DISKBENCH_FEATURES, the selected
# features, and DISKBENCH_FEATURES_DIR, the directory of the features.

# shellcheck shell=busybox
# shellcheck disable=SC2034 # mkimage.sh reads the variables of the profile.

profile_diskbench() {
	profile_base
	title="diskbench live"
	desc="Boots into a system that runs from RAM,
		for disk benchmarks with diskbench."
	profile_abbrev="diskbench"
	image_name="diskbench-live"
	image_ext="iso"
	output_format="iso"
	arch="x86_64"

	# The kernel addons of the standard profile serve routers.
	kernel_addons=

	# The CPU microcode loads before the kernel, as in the extended profile
	# of Alpine, so that the benchmarks run on current microcode.
	boot_addons="amd-ucode intel-ucode"
	initrd_ucode="/boot/amd-ucode.img /boot/intel-ucode.img"

	# The kernel and the boot loader write to the first serial port as well,
	# for servers with a serial console. The last console, the screen,
	# receives the messages of OpenRC.
	kernel_cmdline="console=ttyS0,115200 console=tty0"
	syslinux_serial="0 115200"

	# A benchmark needs no graphics, so the modloop leaves out the firmware
	# of the GPU drivers, about 140 MB. The patched update-kernel of the
	# build removes these folders, see mkimage/update-kernel.patch.
	# Without their firmware, the drivers would take the screen over from
	# the firmware of the computer and then fail, which leaves it black.
	# overlay/etc/modprobe.d/diskbench-live.conf keeps them unloaded, so
	# the console stays on the framebuffer of the firmware.
	export DISKBENCH_SKIPPED_FIRMWARE="amdgpu i915 nvidia radeon xe"

	# The init of the initramfs adds openssl to the packages that it
	# installs, to check the signature of the modloop, so the boot medium
	# needs it next to the world.
	apks="$(sed -e 's/#.*//' "$DISKBENCH_WORLD") openssl"

	apkovl="genapkovl-diskbench.sh"
	hostname="diskbench"

	# With SOURCE_DATE_EPOCH, xorrisofs fixes the dates of the volume, but
	# records the modification time of each file, and mkimage.sh creates
	# the kernel, the initramfs, and the modloop during the build. The
	# time of the commit replaces all of them, so every build of a commit
	# writes the same image. mkimage.sh always sets SOURCE_DATE_EPOCH, and
	# scripts/lock.sh reads the profile without it.
	iso_opts="--set_all_file_dates =${SOURCE_DATE_EPOCH:-}"

	# Each selected feature changes the profile with its profile.sh, after
	# the settings above, see features/README.md.
	for _feature in ${DISKBENCH_FEATURES:-}; do
		if [ -f "$DISKBENCH_FEATURES_DIR/$_feature/profile.sh" ]; then
			# shellcheck disable=SC1090 # The features are part of the repository.
			. "$DISKBENCH_FEATURES_DIR/$_feature/profile.sh"
		fi
	done
}

# The licences folder that build-iso.sh writes goes to the root of the
# boot medium, where the live system finds it below /media. mkimage.sh
# runs each section_NAME function, and merges the files of each section
# into the image. The checksum of the folder names the section.
section_licenses() {
	[ -n "${DISKBENCH_LICENSES:-}" ] || return 0
	build_section licenses "$(cd "$DISKBENCH_LICENSES" && find . -type f -exec sha256sum {} + | sort | checksum)"
}

build_licenses() {
	cp -R "$DISKBENCH_LICENSES" "$DESTDIR/licenses"
}
