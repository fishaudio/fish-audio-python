<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/fishaudio/fish-audio-python/refs/heads/main/.github/assets/banner-dark.svg" />
  <img alt="Fish Audio Python SDK" src="https://raw.githubusercontent.com/fishaudio/fish-audio-python/refs/heads/main/.github/assets/banner-light.svg" />
</picture>

# Fish Audio Python SDK

[![PyPI version](https://img.shields.io/pypi/v/fish-audio-sdk.svg)](https://badge.fury.io/py/fish-audio-sdk)
[![Python Version](https://img.shields.io/badge/python-3.9+-blue)](https://pypi.org/project/fish-audio-sdk/)
[![PyPI - Downloads](https://img.shields.io/pypi/dm/fish-audio-sdk)](https://pypi.org/project/fish-audio-sdk/)
[![codecov](https://img.shields.io/codecov/c/github/fishaudio/fish-audio-python)](https://codecov.io/gh/fishaudio/fish-audio-python)
[![License](https://img.shields.io/github/license/fishaudio/fish-audio-python)](https://github.com/fishaudio/fish-audio-python/blob/main/LICENSE)

The official Python library for the [Fish Audio](https://fish.audio/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=intro) API: text-to-speech, speech-to-text, voice cloning and voice agents.

**[Docs](https://docs.fish.audio/developer-guide/sdk-guide/quickstart?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=nav)** · [SDK guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md) · [API reference](https://docs.fish.audio/api-reference/sdk/python/client?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=nav) · [Get an API key](https://fish.audio/app/api-keys/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=nav) · [Examples](https://github.com/fishaudio/fish-audio-python/tree/main/examples) · [Discord](https://discord.gg/dF9Db2Tt3Y)

> **New: [S3 Pro](https://fish.audio/s3-pro/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=promo)**, our newest text-to-speech model, is the default in this SDK. Leave `model` out and you get it.

## Install

```bash
pip install fish-audio-sdk
```

## Quick start

Get an API key from [fish.audio/app/api-keys](https://fish.audio/app/api-keys/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=quickstart) and set it as `FISH_API_KEY`:

```bash
export FISH_API_KEY=your_api_key_here
```

```python
from fishaudio import FishAudio
from fishaudio.utils import save

client = FishAudio()

# Generate audio (MP3 by default) and save it to a file
audio = client.tts.convert(text="Hello, world!")
save(audio, "output.mp3")
```

The [SDK guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#quick-start) has the async client and how to play the audio.

## Building with an AI coding assistant?

Give your assistant the Fish Audio skill, so it writes current, correct SDK code:

```bash
npx skills add https://docs.fish.audio
```

Or point it at [docs.fish.audio/llms.txt](https://docs.fish.audio/llms.txt). An [MCP server](https://docs.fish.audio/overview/mcp?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=ai) is also available.

## What you can do

| | In this SDK | Read more |
|---|---|---|
| Text-to-speech | `client.tts.convert()`, `stream()`, `convert_with_timestamps()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#text-to-speech) · [Docs](https://docs.fish.audio/features/text-to-speech?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Speech-to-text | `client.asr.transcribe()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#speech-to-text) · [Docs](https://docs.fish.audio/features/speech-to-text?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Real-time streaming | `client.tts.stream_websocket()`, `client.asr.stream_websocket()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#real-time-streaming) · [Docs](https://docs.fish.audio/features/text-to-speech/realtime?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Voice cloning | `client.voices.create()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#voice-cloning) · [Docs](https://docs.fish.audio/features/voice-cloning?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Voice agents | `client.agents` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#agents) · [Docs](https://docs.fish.audio/agents/overview?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Webhooks from your agents | `fishaudio.webhooks` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#webhooks) · [Docs](https://docs.fish.audio/agents/monitor/webhooks?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Errors, retries, trace IDs, tracing | `fishaudio.exceptions` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#error-handling) · [Docs](https://docs.fish.audio/developer-guide/sdk-guide/python/errors?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |

## Coming from another provider?

- **ElevenLabs:** the [migration guide](https://docs.fish.audio/developer-guide/compat/migrate-from-elevenlabs?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=migrate) moves ElevenLabs API code over by changing the base URL and key, with a voice and model mapping.
- **`fish-audio-sdk` 2025.x:** versions restarted at `1.0.0`. See [upgrading from 2025.x](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#upgrading-from-2025x).

## Contributing · Support · License

[Contributing](https://github.com/fishaudio/fish-audio-python/blob/main/CONTRIBUTING.md) · [Issues](https://github.com/fishaudio/fish-audio-python/issues) · [Discord](https://discord.gg/dF9Db2Tt3Y) · Licensed under [Apache-2.0](https://github.com/fishaudio/fish-audio-python/blob/main/LICENSE)
