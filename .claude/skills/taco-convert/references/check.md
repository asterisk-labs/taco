# The 1:1 check

The check answers one question: can every file of the release be rebuilt from the
container? It starts from the release and looks for each of its files in the
container. A check that starts from the container only proves that what was stored
can be read.

`check()` in `scripts/convert_example.py` is a complete example.

## What the check does

1. **Validate.** `taco.validate(path).ok` must be true.
2. **List the release.** Take every file under the release directory, and every
   member of every archive that was downloaded.
3. **Compare each file** by the rule of its storage:

   | Stored as | Comparison |
   | --- | --- |
   | Original bytes | `taco.read_bytes(location)` equals the file's bytes |
   | Rumi | Data type, shape and band order are the same, and every value is equal (`np.array_equal(a, b, equal_nan=True)`) |
   | Rumi with a grid | The EPSG code and the six transform coefficients are equal |
   | Rumi with dates | Each time equals the release's date for that step |
   | Any raster | The nodata value in `values` or `labels` equals the file's, and the tags in `release:tags` equal the file's tags |
   | Metadata columns | The index or annotation file, rebuilt from the columns, equals the original |
   | Table with images | Every row and every value equals the original table's |

4. **Account for the rest.** Every file that was not compared must be in a list of
   skipped files, each with its reason. The check fails if a file is in neither.
5. **Compare the counts.** The number of samples, and the number per split, equal
   the release's.
6. **Write a report** beside the container, with the number of files compared, the
   skipped files and their reasons, and anything that was compared more loosely than
   byte for byte or value for value.
7. **Exit with an error on any difference.** A job that prints a failure and exits
   with success lets the next step run on a wrong container.

## Rules for writing it

- **Read the release with its own tools.** The check opens the original files again
  (with rasterio, h5py, pyarrow, the standard library) and does not reuse arrays that
  the conversion kept in memory. Two independent readings must agree.
- **Compare exactly.** Lossless storage needs no tolerance. If a comparison needs
  one, the storage rule was wrong for that file.
- **Check every sample.** A limit on the number of samples is for the first trial
  only.
- **Prove that the check can fail.** Change one pixel, one tag, one byte of a
  picture and one field of an index in a copy of the release, add a file that the
  container does not have, and confirm that each change is reported.
- **Rebuild index files byte for byte when possible.** Line endings, the order of
  keys and the printed form of numbers matter. If a format cannot be reproduced
  (a JSON file written with an unknown key order), compare the parsed content and say
  so in the report.

## Reasons that allow skipping a file

- Documentation, licences and citation files whose content is in the collection.
- Checksum files, after using them to verify the download.
- Code and notebooks.
- Download caches and extraction markers.
- An exact duplicate of a compared file, shown by its hash.
- A layer that is computed from stored files with a stated formula. The check
  recomputes it and compares.

Data are never skipped. If a file of data cannot be stored yet (a projection without
an EPSG code, for example), the conversion stops.
