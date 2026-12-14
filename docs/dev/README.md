# Developer docs

How the Fish Audio SDKs for Python, TypeScript and Go behave the same. For people and agents who change one of them. Before you change an area, read its pages.

In Python the rules are for the `fishaudio` package, not for the legacy `fish_audio_sdk` package.

## Areas

| Area | What belongs there | Pages |
| --- | --- | --- |
| `requests/` | What the SDK sends: parameters, model selection, timeouts, retries | [Model selection](requests/model-selection.md) |
| `responses/` | What the caller gets back: results and errors | [Status errors](responses/status-errors.md) |
| `realtime/` | WebSocket connections: opening, buffering, flush, how a stream ends | [TTS text buffering and flush](realtime/tts-text-buffering.md) · [Duplex API Converse](realtime/duplex-converse.md) |
| `api-surface/` | Public names, and how they stay compatible | none yet |
| `testing/` | How behaviour is verified | [README examples](testing/readme-examples.md) |
| `releases/` | What must be true before a version goes out | [Release readiness](releases/release-readiness.md) |

A folder is created with its first page.

## Three rules

1. **Write a page only when the code of all three SDKs already agrees**, and only for a rule someone could break without knowing it. If the SDKs differ, open an issue or fix the code first. A page is not a plan.
2. **Every page points at its evidence**: the test file and the name of the test case in each SDK. For `testing/` and `releases/` it can be a workflow and its job. Where no test covers a part of the rule, the page says so.
3. **`docs/dev/` is identical in the three repositories.** Change it in all three together. The [Examples workflow](https://github.com/fishaudio/docs/blob/main/.github/workflows/examples.yaml) compares the three `main` branches once a day and fails when they differ.

## Page shape

One subject per page, about 150–300 words besides tables, in three sections:

- **Rule**: what every SDK does, as a caller or the server sees it, or what every repository does. No private names.
- **Language differences**: the public name in each language, and what differs on purpose.
- **Verification**: the evidence of rule 2.

State what is true now and edit it in place. No history.

## What goes elsewhere

| Not here | Where it goes |
| --- | --- |
| How to use the SDK | `README.md`, `docs/guide.md` and [docs.fish.audio](https://docs.fish.audio) |
| How to build and test one repository | `CONTRIBUTING.md` |
| What changed in a release | `CHANGELOG.md` |
| Why a change was made | the pull request |
| Plans, open questions, differences still to fix | an issue |
| What concerns one language only | a comment in the code |
