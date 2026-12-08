# Release readiness

## Rule

Merging to `main` and releasing are separate steps. A merged change reaches users with the next release, and a maintainer decides when that is. A published version cannot be taken back, so these are true before it goes out:

- The SDK at `main` has made a successful call to the real API with its default model, and with every model the release adds. A model the API does not serve yet is not released.
- A change that can break existing code, or that changes a default, has an upgrade note: what changes, who is affected, and how to keep the earlier behaviour. The pull request that makes the change says this, so the note can be taken from it.
- The README describes the version that is going out.
- Pages on docs.fish.audio that describe the new behaviour are published after the release, not before. Their examples run against the released SDKs.

## Language differences

| | Version and `CHANGELOG.md` | Upgrade notes | Published by |
| --- | --- | --- | --- |
| Python, Go | written by release-please from the commit titles on `main` (`feat:`, `fix:`, `docs:`); do not edit them in a pull request | in the GitHub Release | merging the release pull request |
| TypeScript | written by hand: the release pull request sets the version and writes its section. A pull request may put its entry under `## [Unreleased]` before that | in `CHANGELOG.md` and the GitHub Release | publishing a GitHub Release (see `CONTRIBUTING.md`) |

## Verification

- Python: the "Integration Tests" job of `python.yml` runs before the release job. With an API key it calls the real API, text to speech with every model in the `Model` type included (`tests/integration/test_tts_integration.py`: `test_tts_with_different_models`). Without a key its tests are skipped and the job still passes, so look at the result, not only at the colour.
- Go: the "Integration Tests" job of `go.yml` runs before the release job. With an API key it calls the real API with the default text-to-speech model (`integration_test.go`: `TestIntegration_SpeechAndBack`). Without a key its tests are skipped and the job still passes; a maintainer then makes that call by hand. Every other model the release adds is always called by hand.
- TypeScript: no test in the repository calls the real API. A maintainer makes the call by hand.
- All three: the README examples run daily from `main` against the real API (see [README examples](../testing/readme-examples.md)). A release does not wait for them.
- Nothing checks the upgrade notes, or that docs pages follow the release. The maintainer who releases does.
