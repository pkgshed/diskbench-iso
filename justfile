# Common project tasks. Run `just` to list them.
#
# Each stage of the build runs a script of the scripts directory in the
# build container that build.conf pins. The container sees the repository
# read-only at /src, and only the stages that download see the network.

set shell := ["bash", "-euo", "pipefail", "-c"]

root := justfile_directory()
cache := root / "build/cache"
out := root / "build/out"
keys := root / "keys"

image := `. ./build.conf && printf '%s' "$ALPINE_IMAGE"`
arch := `. ./build.conf && printf '%s' "$ARCH"`
signing_key_name := `. ./build.conf && printf '%s' "$SIGNING_KEY_NAME"`

# The version of the ISO names its commit. The tag v1.2.0 gives 1.2.0, a
# later commit adds the number of commits since the tag and its hash, and
# uncommitted changes add -dirty. The version goes into the ISO, so the
# hash has a fixed length, which does not depend on the size of the clone.
version := `v=$(git describe --tags --always --dirty --abbrev=12 --match 'v[0-9]*') && printf '%s' "${v#v}"`

# Every timestamp in the ISO is the time of the commit.
source_date_epoch := `git log -1 --format=%ct`

# The optional features of the ISO, from the features directory. CI and
# the releases build without any. To build with features, set them for
# the command, for example:
#   just features="zfs" build
features := ""

# The features sorted and without duplicates, so that each set of features
# names one ISO.
feature_list := shell('for feature in ${1-}; do echo "$feature"; done | sort -u | paste -s -d " " -', features)

# Each feature adds its name to the version of the ISO, as in 1.2.0-zfs.
iso_version := version + shell('for feature in ${1-}; do printf -- "-%s" "$feature"; done', feature_list)

iso := out / "diskbench-live-" + iso_version + "-" + arch + ".iso"

# Disabling the SELinux separation lets the container read the repository
# without relabelling it.
podman := "podman run --rm --security-opt label=disable --volume " + quote(root) + ":/src:ro"

# ShellCheck lints the shell scripts. They run in the build container,
# whose sh is busybox, or in the live system, which is Alpine as well.
shellcheck := "docker.io/koalaman/shellcheck:v0.11.0@sha256:61862eba1fcf09a484ebcc6feea46f1782532571a34ed51fedf90dd25f925a8d"
shell_scripts := "scripts/*.sh mkimage/*.sh features/*/profile.sh overlay/etc/init.d/live-password overlay/etc/local.d/live-info.start overlay/etc/profile.d/live-info.sh overlay/usr/local/bin/live-info"

# List the recipes.
default:
    @just --list

# Create the key that signs the packages, the boot repository, and the modloop of the ISO.
keygen:
    #!/usr/bin/env bash
    set -euo pipefail
    key={{ quote(keys / signing_key_name) }}
    if [[ -e "$key" ]]; then
      echo "keygen: $key exists already" >&2
      exit 1
    fi
    mkdir -p {{ quote(keys) }}
    {{ podman }} --volume {{ quote(keys) }}:/keys {{ image }} sh -euc \
      'apk add --quiet openssl && umask 077 && openssl genrsa -out /keys/{{ signing_key_name }} 4096'
    echo "$key"

# The lock stage writes the lock files into build/lock, at their paths in
# the repository, which the recipe then copies them to.
lock_dir := root / "build/lock"

# Pin the newest Alpine packages of the base ISO and of each feature in their alpine.lock files.
lock:
    rm -rf {{ quote(lock_dir) }}
    mkdir -p {{ quote(cache) }} {{ quote(lock_dir) }}
    {{ podman }} --volume {{ quote(cache) }}:/cache --volume {{ quote(lock_dir) }}:/lock {{ image }} sh /src/scripts/lock.sh
    cp -R {{ quote(lock_dir) }}/. {{ quote(root) }}/
    rm -rf {{ quote(lock_dir) }}

# Fail when the newest packages of the release branch differ from the lock files, without downloading packages.
check-lock:
    {{ podman }} {{ image }} sh /src/scripts/check-lock.sh

# List the optional features of the ISO.
list-features:
    #!/usr/bin/env bash
    set -euo pipefail
    for readme in features/*/README.md; do
      feature=${readme#features/}
      printf '%-12s %s\n' "${feature%/README.md}" "$(sed -n 3p "$readme")"
    done

# The features go into the container as one argument. The scripts there
# check each name before they use it.

# Download every input of the base ISO and of the selected features into build/cache.
fetch:
    mkdir -p {{ quote(cache) }}
    {{ podman }} --volume {{ quote(cache) }}:/cache {{ image }} sh /src/scripts/fetch.sh {{ quote(feature_list) }}

# Build the ISO with the selected features into build/out from the cache, without network access.
build: fetch
    mkdir -p {{ quote(out) }}
    {{ podman }} --network=none \
      --volume {{ quote(cache) }}:/cache:ro \
      --volume {{ quote(keys) }}:/keys:ro \
      --volume {{ quote(out) }}:/out \
      --env SOURCE_DATE_EPOCH={{ source_date_epoch }} \
      --env ISO_VERSION={{ quote(iso_version) }} \
      {{ image }} sh /src/scripts/build.sh {{ quote(feature_list) }}

# Print the path of the ISO that `just build` writes for this commit and the selected features.
iso-path:
    @echo {{ quote(iso) }}

# Lint the shell scripts with ShellCheck, and the tests with ruff.
lint:
    {{ podman }} --workdir /src {{ shellcheck }} --external-sources --source-path=SCRIPTDIR --shell=busybox {{ shell_scripts }}
    uv run --locked ruff check
    uv run --locked ruff format --check

# Format the tests, and fix what ruff can fix.
fmt:
    uv run --locked ruff format
    uv run --locked ruff check --fix

# Run the linters, and the tests that need no ISO, such as whether alpine.lock pins every declared package.
check: lint
    uv run --locked pytest -m "not boot"

# The boot tests boot the ISO of this commit and the selected features
# with BIOS and UEFI, from a CD-ROM and from a USB stick. pytest options
# select among them, for example:
#   just test -k bios-cdrom
# The disk images of the test machines go below build/pytest, which pytest
# empties first, and not into /tmp, which is often small.
[doc("Run every test, and boot the ISO in QEMU with each firmware from each medium.")]
[positional-arguments]
test *ARGS:
    uv run --locked pytest --iso={{ quote(iso) }} --features={{ quote(feature_list) }} --basetemp={{ quote(root / "build/pytest") }} "$@"

# Remove the cache and the built ISOs.
clean:
    rm -rf {{ quote(root / "build") }}
