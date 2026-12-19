# Contributing

Thanks for helping! Bug reports with a short audio file that shows the problem are the most useful.

## Run the tests

```sh
sh test.sh
```

You need Python 3.8+ and ffmpeg (or `FFMPEG=/path/to/ffmpeg`). The script builds a throwaway repo,
makes one audio edit per case with ffmpeg, and checks that it shows in `git diff`, and that nothing
else changed. Every new feature needs a matching `edit` + `expect` (and usually a `reject`) in `test.sh`.

## Adding a line to the output

1. Measure it in the single ffmpeg pass in `analyse()`. Add a branch to the `asplit` and name any
   `astats` filter (`astats@name`), so `astats_logs()` can find its summary.
2. Print it in `describe()`. Round levels with `db()`, so re-encodes and re-saves don't make noise.
3. Check that a re-save and a lossless conversion still give no diff (`test.sh` covers both).

Keep it to one file using only the Python standard library and ffmpeg.
