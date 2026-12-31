# Versioning and releasing

Sources: `CHANGELOG.md`, `docs/RELEASING.md`, `.github/workflows/`,
`Makefile`.

## Two version lines

The **specification** is versioned on its own: this is spec `4.0.0`, stored in every
dataset as `taco:version`, and a reader must reject a version it does not support.
The **implementations** share one release number and declare which specification they
support. Writers always write 4.0.0.

## Reading TACO 3.0.0

4.0.0 renamed the levels and moved their files (SPEC 1.2). The Python, R, Julia and
JavaScript readers still open a 3.0.0 dataset until taco 1.0.0. The core renames its
levels and keeps the old Parquet files, so SQL, `Level` names and `taco:metadata`
use the 4.0.0 names for both versions:

| 3.0.0 level | 4.0.0 level | 3.0.0 file |
| --- | --- | --- |
| `sample` | `samples` | `sample.parquet` |
| `children` | `sample` | `children.parquet` |
| `children/<folder>` | `sample/<folder>` | `children__<folder with / as __>.parquet` |

Opening one warns, as a `FutureWarning` in Python, a `warning()` in R, `@warn` in
Julia and `console.warn` in JavaScript:

```
<source> is a TACO 3.0.0 dataset, which taco reads only until version 1.0.0. Convert it to TACO 4.0.0 in Python with taco.export('<source>', output, sql='SELECT * FROM samples').
```

Every reader quotes the source as a Python string that evaluates back to it,
so the call runs as printed. Backslashes, single quotes and control characters
such as line breaks are escaped; a byte that is not UTF-8 becomes the lone
surrogate `os.fsdecode` gives, such as `\udcff`.

`dataset.collection.version` stays `"3.0.0"`. Everything that writes or checks a
dataset needs 4.0.0:

- `open_writer` refuses the collection: `a writer needs a TACO 4.0.0 collection;
  collection.replace() converts this TACO 3.0.0 one`. `replace()` returns a 4.0.0
  collection and upgrades split 1.0.0 to 2.0.0.
- Append, `taco.validate` and `taco.consolidate` reject it: `TACO 3.0.0 datasets can
  be read until taco 1.0.0 but not written, appended to, validated or consolidated`.
- `taco.export(source, output, sql='SELECT * FROM samples')` converts it, without
  the warning.
- A source list mixing 3.0.0 and 4.0.0 is rejected: `source list mixes TACO 3.0.0
  and 4.0.0; export the 3.0.0 sources to 4.0.0 first`.

The C API is versioned separately by `TACO_API_VERSION`, currently `4`. Adding
`taco_open_all`, `taco_collection` and `TACO_ERR_ARGUMENT` bumped it from 3; removing
`taco_dataset_derived` had bumped it from 2. Python, R and Julia reject a mismatched
library: `the TACO core at <path> has C API 3, expected 4`. Any C API break also
requires syncing the R vendored core and Julia artifacts.

## What a change costs

| Change | Consequence |
| --- | --- |
| Adding a metadata field, or reorganizing the structure | A different dataset. Needs a new `id`, cannot be appended to the old one |
| Changing the meaning of an existing field | A different dataset, even with the same schema |
| Appending samples, or correcting values | Same `id`, provided contract and semantics hold |
| Changing the physical layout, internal columns or generated names | Every reader and `SPEC.md` change together |
| Changing a semantic extension parameter | Rejected on append, because two meanings would share one column |

TACO deliberately trades flexibility for a shared contract. It is the wrong format
when samples must evolve independently.

## Releasing

The core and the Python, R, Julia and JavaScript packages share one version. Keep it
synchronized in:

```
core/CMakeLists.txt          core/vcpkg.json
python/pyproject.toml        r/DESCRIPTION            r/configure.ac
julia/Project.toml           javascript/package.json  javascript/package-lock.json
```

`tools/check_dependencies.py` fails CI and the release unless `extern/karu` is the
latest Karu release on GitHub, so bump the submodule when Karu releases.

Move the pending `CHANGELOG.md` entries under the version being released **before**
either tag.

Julia needs checksums for the native archives in the source tree, so a release uses
**two tags**:

1. Tag the reviewed commit `libtaco-vX.Y.Z`. The release workflow builds and publishes
   the five native archives, then commits an updated `julia/Artifacts.toml` to `main`.
2. Review that generated commit and tag it `vX.Y.Z`. The workflow refuses this tag
   unless all five artifact entries point at `libtaco-vX.Y.Z`.

The final tag tests the installed Julia package **without** `TACO_LIB` before
publishing to PyPI and npm, which proves the native library resolves on every
supported platform. For stable releases, the `julia-registry` job then uses
`JULIA_REGISTRY_TOKEN` to start AsteriskRegistry's Register workflow and waits for
the Julia version. A manual workflow run builds and tests packages but
publishes nothing; use it as a dry run.

## Local checks

```bash
make core        # cmake, build, ctest, stage libtaco for Python
make python      # install, ruff format and check, mypy strict, pytest with coverage, build the wheel
make r           # sync the vendored core, roxygen, testthat
make julia       # Pkg.test against the development core
make javascript  # npm ci, types, tests, pack dry run
make site        # compile docs/ into _site/
make clean
```

`make python` installs `duckdb==1.5.5`, the local cozip checkout (`COZIP_PYTHON`,
default `../cozip/python`) and `python[dev,test-eo]`. Ruff targets py311 at line
length 120 and mypy runs strict. Pytest runs with `filterwarnings = ["error"]` and
`xfail_strict`, so a new warning fails the suite.

CI has four workflows: **Python** (a compatibility job and a full job), **JavaScript**,
**Pages** (builds and deploys the site) and **Release**, which validates, builds the
native library across a platform matrix and publishes.
