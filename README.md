<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/fishaudio/fish-audio-python/refs/heads/main/.github/assets/banner-dark.svg" />
  <img alt="Fish Audio Python SDK" src="https://raw.githubusercontent.com/fishaudio/fish-audio-python/refs/heads/main/.github/assets/banner-light.svg" />
</picture>

# Fish Audio Python SDK

[![PyPI version](https://img.shields.io/pypi/v/fish-audio-sdk)](https://pypi.org/project/fish-audio-sdk/)
[![Python Version](https://img.shields.io/badge/python-3.9+-blue)](https://pypi.org/project/fish-audio-sdk/)
[![PyPI - Downloads](https://img.shields.io/pypi/dm/fish-audio-sdk)](https://pypi.org/project/fish-audio-sdk/)
[![codecov](https://codecov.io/gh/fishaudio/fish-audio-python/branch/main/graph/badge.svg)](https://codecov.io/gh/fishaudio/fish-audio-python)
[![License](https://img.shields.io/github/license/fishaudio/fish-audio-python)](https://github.com/fishaudio/fish-audio-python/blob/main/LICENSE)

The official Python library for the [Fish Audio](https://fish.audio/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=intro) API: text-to-speech, speech-to-text, voice cloning and voice agents.

**[Docs](https://docs.fish.audio/developer-guide/sdk-guide/quickstart?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=nav)** · [SDK guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md) · [API reference](https://docs.fish.audio/api-reference/sdk/python/client?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=nav) · [Get an API key](https://fish.audio/app/api-keys/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=nav) · [Examples](https://github.com/fishaudio/fish-audio-python/tree/main/examples) · [Migrate from ElevenLabs](https://docs.fish.audio/developer-guide/compat/migrate-from-elevenlabs?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=nav) · [Discord](https://discord.gg/dF9Db2Tt3Y)

> **New: [S3 Pro](https://fish.audio/s3-pro/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=promo)**, our newest text-to-speech model, is the default in this SDK. Leave `model` out and you get it.

## Install

Create a virtual environment and install the SDK in it (Python 3.9 or later):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install fish-audio-sdk
```

On Windows, in PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install fish-audio-sdk
```

## Quick start

Get an API key from [fish.audio/app/api-keys](https://fish.audio/app/api-keys/?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=quickstart) and set it as `FISH_API_KEY`:

```bash
export FISH_API_KEY=your_api_key_here
```

In PowerShell: `$env:FISH_API_KEY = "your_api_key_here"`.

Save this as `quickstart.py`:

```python
from fishaudio import FishAudio
from fishaudio.utils import save

client = FishAudio()

# Generate audio (MP3 by default) and save it to a file
audio = client.tts.convert(text="Hello, world!")
save(audio, "output.mp3")
print("Saved output.mp3")
```

Then run it:

```bash
python quickstart.py
```

In PowerShell: `.venv\Scripts\python.exe quickstart.py`.

S3 Pro uses API credit, and on a $0 balance the call above answers `402`. To try it for free, pass `model="s3-pro-free"`: the same model, free under fair-use limits.

The [SDK guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#installation) covers the async client, passing the key in code, and playing the audio.

## Building with an AI coding assistant?

Give your assistant the Fish Audio docs skills, which describe this SDK and the API:

```bash
npx skills add fishaudio/docs
```

Or point it at [docs.fish.audio/llms.txt](https://docs.fish.audio/llms.txt), or connect it to the docs MCP server at `https://docs.fish.audio/mcp`.

## What you can do

| Feature | In this SDK | Read more |
|---|---|---|
| Text-to-speech | `client.tts.convert()`, `client.tts.stream()`, `client.tts.convert_with_timestamps()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#text-to-speech) · [Docs](https://docs.fish.audio/features/text-to-speech?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Speech-to-text | `client.asr.transcribe()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#speech-to-text) · [Docs](https://docs.fish.audio/features/speech-to-text?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Real-time text-to-speech | `client.tts.stream_websocket()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#real-time-streaming) · [Docs](https://docs.fish.audio/features/text-to-speech/realtime?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Real-time speech-to-text | `client.asr.stream_websocket()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#speech-to-text) · [Docs](https://docs.fish.audio/features/speech-to-text/realtime?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Voice for your own LLM (Duplex API) | `client.duplex.converse()` | [Below](#voice-for-your-own-llm-duplex-api) · [Docs](https://docs.fish.audio/features/duplex-api?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Voice cloning and your voices | `client.voices.create()`, `client.voices.list()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#voice-cloning) · [Docs](https://docs.fish.audio/features/voice-cloning?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Voice agents | `client.agents` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#agents) · [Docs](https://docs.fish.audio/agents/overview?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Verify agent webhooks and tool requests | `fishaudio.webhooks` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#webhooks) · [Docs](https://docs.fish.audio/agents/monitor/webhooks?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Tokens for browsers and apps | `client.auth.tokens.create()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#tokens-for-browsers-and-apps) · [Docs](https://docs.fish.audio/developer-guide/getting-started/ephemeral-tokens?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Account credit and billing usage | `client.account.get_credits()`, `client.account.get_billing_usage()` | [Guide](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#resource-clients) · [Docs](https://docs.fish.audio/api-reference/endpoint/billing/get-billing-usage?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |
| Errors, trace IDs, tracing | `fishaudio.exceptions` | [Errors](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#error-handling) · [Tracing](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#tracing) · [Docs](https://docs.fish.audio/developer-guide/sdk-guide/python/errors?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=features) |

## Voice for your own LLM (Duplex API)

`client.duplex.converse()` opens one Duplex API session per call. You stream the caller's audio in; Fish Audio tells you when the caller has finished a turn, speaks the text your own LLM writes, and stops when the caller cuts in. Here, a phone line answered by your backend:

```python
import asyncio

from fishaudio import AsyncFishAudio, DuplexAudioConfig, DuplexTurns, DuplexVoice

client = AsyncFishAudio()  # reads FISH_API_KEY


async def handle_call(phone, llm):  # your telephony connection and your LLM
    history = []
    replies = {}  # reply_id -> the task that streams its text
    farewell_id = None  # set it to the reply_id of your goodbye

    async def answer(reply_id):
        async for text in llm.stream(history):
            await call.reply_text(reply_id, text)
        await call.reply_text(reply_id, "", last=True)

    async with client.duplex.converse(
        phone.audio(),  # the caller's audio: 8 kHz mu-law chunks, ends at hang-up
        audio=DuplexAudioConfig(encoding="mulaw", sample_rate=8000),
        voice=DuplexVoice(reference_id="1c8ce946e6c847e6a3b32a88cce2a1e4"),  # Clara
    ) as call:
        async for event in call:
            if event.type == "audio":
                await phone.play(event.data)  # the agent's voice: 16-bit PCM, 8 kHz
            elif event.type == "turn.committed" and event.text is not None:
                history.append({"role": "user", "content": event.text})
                reply_id = f"r-{event.turn_id}"
                replies[reply_id] = asyncio.create_task(answer(reply_id))
            elif event.type == "reply.interrupted":
                if event.reply_id in replies:
                    replies[event.reply_id].cancel()
                phone.clear_playback()
            elif event.type == "reply.done":
                history.append({"role": "assistant", "content": event.heard_text})
                if event.reply_id == farewell_id:
                    await phone.drain()  # let the caller hear the last words
                    break  # leaving `async with` hangs up
    for task in replies.values():  # the call is over: stop your LLM
        task.cancel()
```

- **Keep reading.** The agent's audio never stops arriving, so never await slow work (your LLM, a tool) inside the loop: start it in a task, as `answer` is here, or a thread with `FishAudio`. A loop that waits falls behind, and an interruption reaches you late.
- **History holds what the caller heard.** Put `reply.done`'s `heard_text` in your LLM's history, not the text you sent: when the caller cuts in, the rest was never spoken.
- **Gaps are filled with silence.** The caller's audio is the session's clock, and the server ends a session that gets none for 30 seconds. When your source falls more than 200 ms behind real time (a phone on hold, lost packets), the SDK sends silence. It only fills gaps: send audio at real-time pace, and pass `silence_fill=False` for a source that comes in bursts or faster than real time, or that already sends audio without gaps.
- **Transcription hints.** Pass `keyterms=["Fish Audio"]` to `converse` to help recognize names or phrases. After `session.started`, use `await call.set_keyterms(["New York"])` to replace the list or `await call.set_keyterms([])` to clear it.
- **Audio-only turns.** For an LLM that takes audio, pass `turns=DuplexTurns(transcription=False)` and `silence_fill=False`. Turn events then carry `audio_start_ms` and `audio_end_ms`, the turn's place in the caller audio you sent, and `text` is `None`. If your source can go quiet, send silence yourself (the session ends after 30 s without audio) and keep it in your copy, so that the offsets match it.
- **Saying goodbye.** To hang up after a farewell, wait for that reply's `reply.done` and let your playback drain, as above, before you leave the `async with` block or end the caller's audio. Leaving earlier drops audio the SDK has not handed you yet.
- **How it ends.** When the caller's audio ends, the SDK closes the session and the loop ends after the last events. Leaving the `async with` block hangs up from your side (a bare `break` without it does not). A session the server ends with an error raises `DuplexError` with its `code` and `close_code`. Events of a type this SDK version does not know arrive with `type` "unknown" (a `DuplexUnknownEvent`, the wire type in `wire_type`), so a chain of `event.type` checks like the one above simply passes them by. `FishAudio` gives the same in plain Python: iterate with `for` inside `with`, and the senders are ordinary calls.

## Coming from ElevenLabs or an older version?

- **ElevenLabs:** the [migration guide](https://docs.fish.audio/developer-guide/compat/migrate-from-elevenlabs?utm_source=sdk_readme&utm_medium=referral&utm_campaign=python&utm_content=migrate) shows how to point the official ElevenLabs SDK at Fish Audio by changing the base URL and API key. Your `model_id` values keep working; voice IDs become your Fish voice IDs (or `default`).
- **`fish-audio-sdk` 2025.x:** versions restarted at `1.0.0`. See [upgrading from 2025.x](https://github.com/fishaudio/fish-audio-python/blob/main/docs/guide.md#upgrading-from-2025x).

## Contributing · Support · License

[Contributing](https://github.com/fishaudio/fish-audio-python/blob/main/CONTRIBUTING.md) · [Issues](https://github.com/fishaudio/fish-audio-python/issues) · [Discord](https://discord.gg/dF9Db2Tt3Y) · Licensed under [Apache-2.0](https://github.com/fishaudio/fish-audio-python/blob/main/LICENSE)
