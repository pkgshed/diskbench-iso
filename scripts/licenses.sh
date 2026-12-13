#!/bin/sh
# Writes the licences folder of the ISO: the list of the packages of the
# build with their licences, the standard text of each licence that the
# list names, the licence files that packages carry themselves, and the
# licence of diskbench-iso. build-iso.sh runs it in the build container
# for the packages of the build, and the tests run it on packages of
# their own.
#
# Usage: licenses.sh DESTINATION SPDX_DIR PROJECT_DIR PACKAGE...
#
# SPDX_DIR holds the standard texts, one file named ID.txt for each SPDX
# identifier. PROJECT_DIR holds the LICENSE and the AUTHORS of
# diskbench-iso. Each PACKAGE is an apk file, which GNU tar reads: the
# gzip streams of an apk file follow one another, and --ignore-zeros
# reads past the end of each.

# shellcheck shell=busybox
set -eu

usage="usage: licenses.sh DESTINATION SPDX_DIR PROJECT_DIR PACKAGE..."
if [ $# -lt 4 ]; then
	echo "$usage" >&2
	exit 1
fi
destination=$1 spdx_dir=$2 project_dir=$3
shift 3

# The order of the list and of its texts must not depend on the locale.
export LC_ALL=C

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Prints the value of KEY in the .PKGINFO file in the argument.
package_info() {
	sed -n "s/^$2 = //p" "$1/.PKGINFO" | sed -n 1p
}

# Prints the SPDX identifiers and the other names in a licence
# expression, one per line, without the operators.
licence_names() {
	echo "$1" | tr '()' '  ' | tr -s ' ' '\n' |
		sed -e '/^$/d' -e '/^AND$/d' -e '/^OR$/d' -e '/^WITH$/d' | sort -u
}

# Prints a field of an entry of the package list.
field() {
	printf '  %-9s %s\n' "$1" "$2"
}

# Copies the licence files of PACKAGE, which the folder UNPACKED lists,
# into the packages folder, and writes their paths there to the file
# licence-texts of UNPACKED.
copy_package_licences() {
	package=$1 unpacked=$2
	: >"$unpacked/licence-texts"
	grep -x 'usr/share/licenses/.*[^/]' "$unpacked/files" >"$unpacked/licence-files" ||
		[ $? -eq 1 ]
	if [ ! -s "$unpacked/licence-files" ]; then
		return 0
	fi
	tar -xzif "$package" -C "$unpacked/data" -T "$unpacked/licence-files"
	while read -r path; do
		target="packages/${path#usr/share/licenses/}"
		mkdir -p "$destination/${target%/*}"
		cp "$unpacked/data/$path" "$destination/$target"
		echo "$target" >>"$unpacked/licence-texts"
	done <"$unpacked/licence-files"
}

# Writes the entry of PACKAGE to the entries folder, and copies its texts
# into the destination.
add_package() {
	package=$1
	unpacked="$work/unpacked"
	rm -rf "$unpacked"
	mkdir -p "$unpacked/data"
	tar -xzif "$package" -C "$unpacked" .PKGINFO
	tar -tzif "$package" >"$unpacked/files"
	copy_package_licences "$package" "$unpacked"

	name=$(package_info "$unpacked" pkgname)
	version=$(package_info "$unpacked" pkgver)
	licence=$(package_info "$unpacked" license)

	texts="" others=""
	for id in $(licence_names "$licence"); do
		if [ -f "$spdx_dir/$id.txt" ]; then
			cp "$spdx_dir/$id.txt" "$destination/spdx/$id.txt"
			texts="$texts spdx/$id.txt"
		else
			others="$others $id"
		fi
	done
	while read -r path; do
		texts="$texts $path"
	done <"$unpacked/licence-texts"
	if [ -z "$texts" ]; then
		texts=" none"
	fi

	{
		echo "$name $version"
		field licence "$licence"
		field texts "${texts# }"
		if [ -n "$others" ]; then
			field "not SPDX" "${others# }"
		fi
		field upstream "$(package_info "$unpacked" url)"
		field origin "$(package_info "$unpacked" origin)"
		commit=$(package_info "$unpacked" commit)
		if [ -n "$commit" ]; then
			field aports "$commit"
		fi
		echo
	} >"$work/entries/$name"
}

write_readme() {
	cat >"$destination/README.txt" <<-'EOF'
		The licences of the diskbench live ISO

		This folder goes with the diskbench live ISO: it lies at the root of
		the boot medium, and next to the ISO in its release archive. It lists
		the software that the ISO holds, and the texts of its licences.

		PACKAGES.txt
		    Every package that the build of the ISO used: its version, its
		    licence as an SPDX expression, the texts of this folder that
		    belong to it, its upstream project, and the commit of the aports
		    repository of Alpine Linux that built it. It also lists the tools
		    that built the ISO, such as xorriso, although the ISO holds parts
		    of only a few of them, such as mkinitfs in the initramfs.

		spdx/
		    The standard text of each licence that PACKAGES.txt names, from
		    the SPDX License List. "not SPDX" in PACKAGES.txt marks the names
		    that are no SPDX identifier, such as custom.

		packages/
		    The licence files that packages carry themselves, such as the
		    licences of the Go modules and the viewer packages that diskbench
		    holds.

		diskbench-iso/
		    The licence of diskbench-iso, which builds the ISO and adds the
		    scripts and the configuration of the live system.

		What this folder lacks

		Many licences, such as MIT, BSD, and ISC, require the copyright
		notices of each project, which only the sources of the projects
		hold. The upstream links of PACKAGES.txt lead to them. The same holds
		for the firmware of linux-firmware, whose packages name their
		licence custom, and for libraries that programs compile in, such as
		the Rust crates of cyme and dysk.
	EOF
}

write_package_list() {
	{
		echo "The packages of the diskbench live ISO, with their licences."
		echo "README.txt describes the entries."
		echo
		for entry in "$work/entries"/*; do
			cat "$entry"
		done
	} >"$destination/PACKAGES.txt"
}

copy_project_licence() {
	mkdir -p "$destination/diskbench-iso"
	cp "$project_dir/LICENSE" "$project_dir/AUTHORS" "$destination/diskbench-iso/"
}

mkdir -p "$destination/spdx" "$work/entries"
for package in "$@"; do
	add_package "$package"
done
write_package_list
write_readme
copy_project_licence
