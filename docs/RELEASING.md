# Releasing TACO

The native core and the Python, R, Julia, and JavaScript packages share one
version. Keep it synchronized in `core/CMakeLists.txt`, `core/vcpkg.json`,
`python/pyproject.toml`, `r/DESCRIPTION`, `r/configure.ac`,
`julia/Project.toml`, `javascript/package.json`, and
`javascript/package-lock.json`.
Move the pending entries in the root `CHANGELOG.md` under the version being
released before creating either tag.

## Native and package tags

Julia needs checksums for the native archives in the source tree. Releases
therefore use two tags:

1. Tag the reviewed commit as `libtaco-vX.Y.Z`. The release workflow builds
   and publishes the five native archives, then updates `julia/Artifacts.toml`
   on `main`.
2. Review that generated commit and tag it as `vX.Y.Z`. The workflow refuses
   this tag unless all five artifact entries point at `libtaco-vX.Y.Z`.

The final tag tests the installed Julia package without `TACO_LIB` before it
publishes Python or npm packages. This guarantees that installing the final
tag can resolve the native library on every supported platform.

The Register workflow of
[AsteriskRegistry](https://github.com/asterisk-labs/AsteriskRegistry) checks for
a new GitHub release every 15 minutes, tests its Julia install and registers the
version. The `julia-registry` job waits for it and fails if it does not arrive.

Run the release workflow manually before tagging when a full packaging dry
run is useful. A manual run builds and tests packages but publishes nothing.
