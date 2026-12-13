# Adds the ZFS kernel module to the modloop, as the extended profile of
# Alpine does. mkimage.sh installs the addon zfs for the lts kernel as
# the package zfs-lts, which Alpine builds for the exact version of
# linux-lts.

# shellcheck shell=busybox
# shellcheck disable=SC2034 # mkimage.sh reads the variables of the profile.
kernel_addons="$kernel_addons zfs"
