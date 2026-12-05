# Contributing

Please see our contributing guidelines at [docs.fish.audio/contributing](https://docs.fish.audio/contributing)

Run `uv run poe check` (lint, format and type check) and `uv run poe test` (unit tests) before opening a pull request; CI runs both. `uv run poe fix` applies the lint and format fixes.

Rules that hold the same way in every Fish Audio SDK, and that you must know before changing an area such as the realtime streams, are in [`docs/dev/`](docs/dev/README.md). Read the page for the area you change; when you change such a rule, change the page in the Python, TypeScript and Go repositories together.
