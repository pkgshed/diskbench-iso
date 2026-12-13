# Build the ISO

This guide is for people who build the diskbench live ISO, change what it holds, or publish a release of it. It shows how the build works, how to build and test the ISO with optional features, how to reproduce a build, and how to keep its inputs current. To boot and use the ISO, see [Use the live system](live-system.md).

## How the build works

The build assembles the ISO with `mkimage.sh`, the image builder of Alpine, from a profile of its own. Every stage runs in the Alpine container that `build.conf` pins by digest, and sees the repository read-only:

1. `just lock` resolves every package of the build against the release branch of Alpine, downloads the packages, and pins each by SHA-256: those of the base ISO in `alpine.lock`, and those that each feature adds in the `alpine.lock` of the feature. It pins the licence files of linux-firmware as well, from the tag of the locked firmware version.
2. `just fetch` downloads what the lock files of the base ISO and of the selected features pin, and what the APKBUILDs pin, into `build/cache`, and checks each file against its checksum.
3. `just build` builds the ISO with the selected features from the cache, without network access, and the release archive, a zip that holds the ISO and its `licenses` folder, into `build/out`.

The repository holds the following files:

`build.conf`
: The pinned inputs that the lock doesn't cover: the Alpine release branch, the build container, the commit of the Alpine scripts, the repository of linux-firmware, and the tools of the build container.

`world`
: The packages of the live system.

`alpine.lock`
: Every Alpine package of the base ISO, with its version and SHA-256, and the licence files of linux-firmware. `just lock` writes it.

`features/`
: The optional features, one directory each, such as `zfs`. See [Optional features](../features/README.md).

`overlay/`
: The files of the live system, as they appear on it: its configuration, the service that sets the root password, and `live-info`.

`packages/`
: APKBUILDs for what Alpine lacks: diskbench, from its signed release archives, and the wordlist of the root password.

`mkimage/`
: The mkimage profile, the script that packs the overlay into the apkovl, the archive that the live system unpacks at boot, and a patch for `update-kernel` of Alpine. The build applies the patch to a copy of `update-kernel`, which then leaves the firmware of the GPU drivers and the `System.map` file out of the image.

`scripts/`
: The stages of the build, which run in the build container.

`tests/`
: The tests: fast checks of the lock, and boot tests in QEMU.

## Before you begin

The build needs the following:

- A Linux computer with an x86-64 CPU. The build container runs natively, and builds for its own architecture.
- [Podman](https://podman.io), [Git](https://git-scm.com), and [just](https://just.systems).
- About 1.1 GiB of space for the download cache, plus the space of the build container.

The tests need the following as well:

- [uv](https://docs.astral.sh/uv/), which installs the pinned Python packages of the tests.
- QEMU with `qemu-system-x86_64`, the OVMF firmware for UEFI, and the OpenSSH client.
- Optional: write access to `/dev/kvm`. Without KVM, QEMU emulates the CPU, and the boot tests take many times as long.

The tests look for the OVMF firmware in `/usr/share/OVMF/OVMF_CODE_4M.fd` and `/usr/share/OVMF/OVMF_VARS_4M.fd`, where Debian and Ubuntu install it. To use other files, set `OVMF_CODE` and `OVMF_VARS` to their paths.

## Build the ISO

To build the ISO, follow these steps:

1. Create the signing key:

   ```sh
   just keygen
   ```

   The key signs the local packages, the boot repository, and the modloop of the ISO, and the live system trusts it. `just keygen` writes it to `keys/diskbench-live.rsa`, which Git ignores. Keep the key: only the same key builds the same ISO again.

2. Build the ISO:

   ```sh
   just build
   ```

   The build downloads the inputs first, unless the cache holds them already. It writes the ISO and the release archive to `build/out`, each with a checksum file, and prints their names and SHA-256.

   The release archive holds a directory named after the ISO, with the ISO and the `licenses` folder in it. The `licenses` folder lies at the root of the boot medium as well. It lists every package of the build with its licence, its upstream project, and the commit of the aports repository of Alpine that built it, and holds the standard texts of the licences, the licence files that packages carry, and the licence files of linux-firmware, which name the licence of each firmware file. Its `README.txt` names what it lacks: the copyright notices that only the sources of the projects hold.

To print the path of the ISO of the current commit, run `just iso-path`.

## Build with optional features

A feature adds software or files to the base ISO, such as OpenZFS with the `zfs` feature. CI and the releases build the base ISO, without features, so you build an ISO with features yourself. To list the features, run the following command:

```sh
just list-features
```

To build and test an ISO with features, set them for each command:

```sh
just features="zfs" build
just features="zfs" test
```

To select several features, separate them with spaces, such as `features="zfs other"`. Each feature adds its name to the version of the ISO, in alphabetical order: the ISO of the version `1.0.0` with the `zfs` feature is `diskbench-live-1.0.0-zfs-x86_64.iso`. The live system lists its features in `/etc/diskbench-live-features`.

Read the `README.md` of a feature before you build with it. For example, CI and the releases leave out OpenZFS because of its licence; see [zfs](../features/zfs/README.md). To add a feature, see [Optional features](../features/README.md).

## Test the ISO

The tests come in two groups. To run the linters and the tests that need no ISO, such as whether `alpine.lock` pins every declared package, run the following command:

```sh
just check
```

To run every test, and boot the ISO of the current commit with BIOS and UEFI, from a CD-ROM and from a USB stick, run the following command. To test an ISO with features, set them as for the build, such as `just features="zfs" test`.

```sh
just test
```

Each boot setup boots once for all its tests. The tests check that the console shows the SSH login, that the host key and the password work over SSH, that the tools run, and that a short benchmark leaves a run archive that `scp` copies back. The tests of a feature check it when the ISO has the feature, and check that the ISO holds none of it when it doesn't. With KVM, the tests take about three minutes.

`just test` passes its arguments on to pytest. For example, to boot only with BIOS from a CD-ROM, run `just test -k bios-cdrom`. A failed test shows the end of the serial console of its test machine. The disk images and the serial consoles of the test machines stay in `build/pytest` until the next run.

## Reproduce a build

The ISO depends on the following inputs only:

- The commit. It gives the files of the build, the version of the ISO, and the time of the commit, which sets every timestamp in the ISO.
- The selected features.
- The inputs in the cache, which must match the lock files and the APKBUILDs.
- The signing key.

With the same four inputs, the build writes the same ISO and the same release archive, byte for byte. To check this, run `just build` twice, or on two computers, and compare the SHA-256 that it prints. Commit your changes first: the version of an ISO with uncommitted changes ends with `-dirty`, and changes the content without changing the commit.

A build with another signing key differs only in the public key and the signatures that the ISO holds.

## Change the live system

The world file and the overlay directory declare the live system. The following changes are common:

- **Add a package.** Add its name to `world`, then run `just lock`. `just check` fails until the lock pins the package. To add a package only for those who choose it, add a feature instead; see [Optional features](../features/README.md).
- **Change a file of the live system.** Edit the file in `overlay`, at the path that it has on the live system.
- **Enable a service.** Add an `rc_add` line to `mkimage/genapkovl-diskbench.sh`.
- **Change the length of the root password.** Set `words` in `overlay/etc/conf.d/live-password`.

After a change, run `just build` and `just test`.

## Keep the packages current

Alpine replaces packages of a release branch with fixed versions, and removes the old versions from its mirrors. Then the build fails, because a pinned package is gone. The lock workflow compares the lock files of the base ISO and of every feature with the branch every week, and fails when they differ.

To pin the newest packages of the branch, follow these steps:

1. Resolve the packages again:

   ```sh
   just lock
   ```

2. Review the changes, such as a new kernel or fio version:

   ```sh
   git diff alpine.lock
   ```

3. Run `just build` and `just test`, and commit the lock files.

To compare the lock files with the branch without changing them, run `just check-lock`. It reads only the index of the branch, downloads no package, and fails when a lock file pins other versions than the branch offers.

## Update diskbench

To package another release of diskbench, follow these steps:

1. In `packages/diskbench/APKBUILD`, set `pkgver` to the version of the release, such as `0.3.0`, and `pkgrel` to `0`.
2. Download the release archives of both architectures and their signatures, and verify them, as [Verify a release](https://github.com/pkgshed/diskbench/blob/main/docs/verify.md) of diskbench shows.
3. Print the SHA-512 checksums of the archives:

   ```sh
   sha512sum diskbench_VERSION_linux_amd64.tar.gz diskbench_VERSION_linux_arm64.tar.gz
   ```

   Replace `VERSION` with the version of the release.

4. In `sha512sums` of the APKBUILD, replace the checksums. The APKBUILD names the archives after the Alpine architectures: the `amd64` archive is `diskbench-VERSION-x86_64.tar.gz`, and the `arm64` archive is `diskbench-VERSION-aarch64.tar.gz`.
5. Run `just check`, `just build`, and `just test`.

## Move to a new Alpine release

To build from a new release of Alpine, follow these steps:

1. In `build.conf`, set the following:

   - `ALPINE_BRANCH` to the branch of the release, such as `v3.26`.
   - `ALPINE_IMAGE` to the image of the release with the digest of its multi-platform index. To print the digest, run `skopeo inspect --raw docker://docker.io/library/alpine:RELEASE | sha256sum`, and replace `RELEASE` with the release, such as `3.26.0`.
   - `APORTS_COMMIT` to the commit of the tag of the release in the aports repository. To print it, run `git ls-remote https://gitlab.alpinelinux.org/alpine/aports.git 'refs/tags/vRELEASE^{}'`.

2. Compare the new `scripts/mkimg.base.sh` of the aports repository with the old one, because the profile in `mkimage/mkimg.diskbench.sh` builds on it.
3. Run `just lock`, `just build`, and `just test`. When the build stops because `mkimage/update-kernel.patch` doesn't apply, update the patch for the new `update-kernel` of the alpine-conf package.

## Publish a release

GitHub Actions run the following workflows:

- **CI** runs for every push to `main` and every pull request. It runs `just check`, builds the base ISO, without features, and boots it with each firmware from each medium. The release archive of each run is an artifact of the run, and the boot tests take the ISO from it.
- **Lock** runs every Monday, and fails when the newest packages of the branch differ from the lock files. It compares versions only, and downloads no package.
- **Release** runs for each version tag. It runs the CI workflow, signs the release archive and its checksum with cosign, and publishes them as a GitHub release.

A release must be reproducible, so it needs the signing key of the repository. To give it to the workflows, store the key as the `APK_SIGNING_KEY` secret of the repository:

```sh
gh secret set APK_SIGNING_KEY <keys/diskbench-live.rsa
```

Without the secret, CI signs each ISO with a new key, and the release workflow fails.

To publish a release, tag the commit and push the tag:

```sh
git tag vVERSION
git push origin vVERSION
```

Replace `VERSION` with the version, such as `1.0.0`. A tag such as `v1.0.0-rc.1` publishes a pre-release.

## Verify a release

The release archive of a release, and its checksum file, each have a signature next to them: a file with the same name and the ending `.sigstore.json`. The signature proves that the release workflow of this repository built the file for the tag. To verify a release archive, you need [cosign](https://github.com/sigstore/cosign) 3 or later.

1. Download the release archive and its signature into one directory.
2. In that directory, run the following command:

   ```sh
   cosign verify-blob \
     --certificate-identity "https://github.com/pkgshed/diskbench-iso/.github/workflows/release.yml@refs/tags/TAG" \
     --certificate-oidc-issuer https://token.actions.githubusercontent.com \
     --bundle ARCHIVE.sigstore.json \
     ARCHIVE
   ```

   Replace the following:

   - `TAG`: the tag of the release, such as `v1.0.0`.
   - `ARCHIVE`: the file name of the release archive, such as `diskbench-live-1.0.0-x86_64.zip`.

   When the release workflow signed exactly this file for exactly this tag, cosign prints `Verified OK`.
