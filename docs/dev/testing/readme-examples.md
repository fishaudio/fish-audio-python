# README examples

## Rule

The examples in an SDK's `README.md` and in its `docs/guide.md`, the full guide that the short README links to, run as a reader would copy them, except those marked as skipped. The Examples workflow of [`fishaudio/docs`](https://github.com/fishaudio/docs) runs both files of each SDK's `main` once a day against the real API. An example passes when it exits without an error and the API answered none of its requests with an error status, except the status that its marker names. A failed example is tried once more.

A block may use names made earlier in the same file, such as the client or a request. The runner gives it stand-ins: a client with default settings, a simple request. When the earlier values matter, put the block directly below the one that makes them and mark it `continues`; a chain of such blocks works too. Placeholders such as `your_api_key` and audio file names get working values.

When a block cannot run as it is, put a marker above its fence:

| Marker | When |
| --- | --- |
| `<!-- example: continues -->` | it uses what the block above it, in the same language, made |
| `<!-- example: expects-api-error 404 -->` | it shows how to handle that API error; the status is allowed, not required |
| `<!-- example: skip needs a microphone -->` | the runner cannot provide what it needs; the reason is required |

Prefer an example that runs to one that is skipped. Readers do not see the markers.

The full rules are in [`scripts/examples/README.md`](https://github.com/fishaudio/docs/blob/main/scripts/examples/README.md).

## Language differences

- Python and JavaScript or TypeScript: a complete block runs as written. A complete TypeScript block must also pass `tsc --strict`.
- Go: a block with `package main` is built as written. Any other block runs inside a function that may `return err`, with its imports filled in.

## Verification

The check is the workflow itself: `.github/workflows/examples.yaml` in `fishaudio/docs`, jobs "README of fish-audio-python", "README of fish-audio-typescript" and "README of fish-audio-go". It does not run on pull requests in the SDK repositories. To try a change to a README or guide before it is merged, a maintainer starts the workflow by hand with `sdk_ref` set to the branch. The workflow uses that branch in all three SDK repositories, so the jobs of a repository that does not have it fail.
