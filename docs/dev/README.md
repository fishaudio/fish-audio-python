# Developer docs

Rules for people and agents who change this SDK. The same folder, with the same sub-folders and file names, is in each Fish Audio SDK repository (Python, TypeScript, Go); a page that exists in one exists in all three and says the same thing. When a rule changes, change it in all three together.

## What belongs here

- A rule that must hold the same way in every SDK (for example how a realtime stream is buffered and flushed).
- A rule a contributor or an agent must know before changing that area, and that the code cannot show on its own.

One page per subject, in the sub-folder of its area. A page states what is decided now and is edited in place when the rule changes: no dated sections, no "previously".

## What does not belong here

| Not here | Where it goes |
| --- | --- |
| How to use the SDK | `README.md` and docs.fish.audio |
| What changed in a release | `CHANGELOG.md` |
| Why a change was made, its review, its test results | the pull request |
| Plans, investigations, meeting notes, open questions | the issue or ticket |
| How to build, test and release this repository | `CONTRIBUTING.md` |
| What the code or its tests already say | the code and tests |

## Areas

Each area is a sub-folder named after a lasting part of the SDK. Add an area only when its first rule is written.

- `realtime/`: the WebSocket streams (text to speech and speech to text): buffering, flush, how a stream ends.
