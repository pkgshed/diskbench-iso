# Optional features

This guide is for people who add an optional feature to the diskbench live ISO. A feature adds software or files to the base ISO, and you choose features for each build:

```sh
just features="zfs" build
```

CI and the releases build the base ISO, without features. To list the features, run `just list-features`. To build and test with features, see [Build with optional features](../docs/build.md#build-with-optional-features).

## Files of a feature

Each directory of the features directory is one feature, and its name is the name of the directory: lowercase letters, digits, and hyphens. A feature holds the following files:

`README.md`
: Required. What the feature adds, and what a user must know about it. Line 3 is a one-sentence summary, which `just list-features` prints.

`alpine.lock`
: Required. The Alpine packages that the feature adds to the base ISO, pinned by SHA-256. `just lock` writes it.

`world`
: Optional. The packages that the feature adds to the live system, in the format of the world file of the base ISO.

`profile.sh`
: Optional. Shell code that changes the mkimage profile, for example the kernel addons. The profile sources it after its own settings.

`overlay/`
: Optional. Files that the feature adds to the live system, at the paths that they have there. They go over the files of the base overlay.

## Add a feature

To add a feature, follow these steps:

1. Create its directory and its `README.md`, and add the other files that it needs.
2. Pin its packages:

   ```sh
   just lock
   ```

3. If the feature has boot tests, mark them with `@pytest.mark.with_feature("NAME")`. A test that checks that the feature is absent gets `@pytest.mark.without_feature("NAME")` instead.
4. Build and test the ISO with the feature, and without it:

   ```sh
   just features="NAME" build
   just features="NAME" test
   just build
   just test
   ```

   Replace `NAME` with the name of the feature.
