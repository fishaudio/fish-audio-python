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

The official Python library for the Fish Audio API

**Documentation:** [Python SDK Guide](https://docs.fish.audio/developer-guide/sdk-guide/python/) | [API Reference](https://docs.fish.audio/api-reference/sdk/python/)
> [!IMPORTANT]
> ## Changes to PyPI Versioning
>
> For existing users on Fish Audio Python SDK, please note that the starting version is now `1.0.0`. The last version before this was `2025.6.3`. You may need to adjust your version constraints accordingly.
>
> The original API in the `fish_audio_sdk` package has NOT been removed, but you will not receive any updates if you continue using the old versioning scheme.
>
> The simplest fix is to update your dependency to `fish-audio-sdk>=1.0.0` to continue receiving updates, or by pinning to a specific version like `fish-audio-sdk==1.0.0` when installing via your package manager. There are no changes to the API itself in this transition.
>
> If you're using the legacy `fish_audio_sdk` and would like to switch to the newer, more robust `fishaudio` package, see the [migration guide](https://docs.fish.audio/archive/python-sdk-legacy/migration-guide) to upgrade.

## Installation

```bash
pip install fish-audio-sdk

# To play audio without FFmpeg (adds sounddevice and soundfile)
pip install "fish-audio-sdk[utils]"
```

## Authentication

Get your API key from [fish.audio/app/api-keys](https://fish.audio/app/api-keys/?utm_source=github&utm_medium=sdk-readme&utm_content=python):

```bash
export FISH_API_KEY=your_api_key_here
```

Or provide directly:

```python
from fishaudio import FishAudio

client = FishAudio(api_key="your_api_key")
```

## Quick Start

**Synchronous:**

```python
from fishaudio import FishAudio
from fishaudio.utils import save

client = FishAudio()

# Generate audio (MP3 by default) and save it to a file
audio = client.tts.convert(text="Hello, world!")
save(audio, "output.mp3")
```

**Asynchronous:**

```python
import asyncio
from fishaudio import AsyncFishAudio
from fishaudio.utils import save


async def main():
    client = AsyncFishAudio()
    audio = await client.tts.convert(text="Hello, world!")
    save(audio, "output.mp3")


asyncio.run(main())
```

**Playing the audio (optional):** `play` runs the `ffplay` program from [FFmpeg](https://ffmpeg.org/download.html), which must be on your `PATH`; without it, `play` raises `DependencyError`. To play without FFmpeg, install the `[utils]` extra (on Linux, `sounddevice` also needs the PortAudio library, such as `libportaudio2`) and pass `use_ffmpeg=False`.

```python
from fishaudio.utils import play

with open("output.mp3", "rb") as f:
    audio = f.read()

play(audio)  # needs ffplay on PATH
# Or, without FFmpeg, after pip install "fish-audio-sdk[utils]":
# play(audio, use_ffmpeg=False)
```

## Core Features

### Text-to-Speech

**Selecting a model:**

```python
# S3 Pro ("s3-pro") is used when no model is set
audio = client.tts.convert(text="Default model speech")

# S2.1 Pro: the default in 1.7.x and earlier
s21_audio = client.tts.convert(
    text="S2.1 Pro speech",
    model="s2.1-pro",
)

# S3 Pro Free: the same model at $0 under fair-use limits, for testing and
# prototyping, including on a $0 API balance. It replaces "s2.1-pro-free":
# send "s3-pro-free" instead.
free_audio = client.tts.convert(
    text="Free speech",
    model="s3-pro-free",
)

# Drama 3: our most expressive model (uses API credit)
drama_audio = client.tts.convert(
    text="Expressive speech",
    model="drama-3",
)
```

**With custom voice:**

```python
# Use a specific voice by ID
audio = client.tts.convert(
    text="Custom voice", reference_id="802e3bc2b27e49c2995d23ef70e6ac89"
)
```

**With speed control:**

```python
audio = client.tts.convert(
    text="Speaking faster!",
    speed=1.5,  # 1.5x speed
)
```

**Language of the text:**

```python
# On s2.1-pro, "$300" is read as pesos with es-MX and as dólares with es.
# s3-pro, the default, normalizes a regional tag with its base language and
# reads this "$300" as pesos with es and es-MX alike.
audio = client.tts.convert(
    text="La entrada cuesta $300.",
    model="s2.1-pro",
    language="es-MX",
)
```

`language` is a BCP-47 tag such as `en`, `es-MX` or `zh-CN`. Regional conventions (`es-MX` against `es`) apply on `s2.1-pro`, `s2-pro` and `s1`; `s3-pro` reads a regional tag as its base language. It only changes how numbers, dates, units and symbols are spelled out before synthesis (and word-timestamp alignment); it does not change the voice or accent. Without it, the API detects the language of each chunk, which is also the right choice for text that mixes languages. It is accepted by every text-to-speech method and by `TTSConfig`; on `stream_websocket` it applies to the whole session. See [supported normalization languages](https://docs.fish.audio/features/text-to-speech#supported-normalization-languages).

**Reusable configuration:**

```python
from fishaudio.types import TTSConfig, Prosody

config = TTSConfig(
    prosody=Prosody(speed=1.2, volume=-5),
    reference_id="933563129e564b19a115bedd57b7406a",
    format="wav",
    latency="balanced",  # or "normal" (quality), "low" (earlier first audio on s3-pro)
)

# Reuse across generations
audio1 = client.tts.convert(text="First message", config=config)
audio2 = client.tts.convert(text="Second message", config=config)
```

**Chunk-by-chunk processing:**

```python
# Stream and process chunks as they arrive
for chunk in client.tts.stream(text="Long content..."):
    send_to_websocket(chunk)

# Or collect all chunks
audio = client.tts.stream(text="Hello!").collect()
```

With `AsyncFishAudio`, await the call: it returns once the response starts, and the chunks arrive as you iterate.

```python
import asyncio

from fishaudio import AsyncFishAudio


async def main():
    async with AsyncFishAudio() as client:
        async with await client.tts.stream(text="Long content...") as stream:
            with open("output.mp3", "wb") as f:
                async for chunk in stream:
                    f.write(chunk)


asyncio.run(main())
```

**Word-level timestamps:**

```python
# Audio plus the start and end time of every word, for captions, highlighting or lip-sync
result = client.tts.convert_with_timestamps(text="Hello! Welcome to Fish Audio.")
save(result.audio, "output.mp3")

for segment in result.segments:
    print(f"{segment.start:.2f}s - {segment.end:.2f}s  {segment.text}")

# Or use audio and timings while they arrive
with client.tts.stream_with_timestamps(text="Long content...", format="opus") as stream:
    for event in stream:
        send_to_player(event.audio)
        update_captions(stream.segments)  # timings so far, in seconds from the start
```

Text without words (only punctuation, or a sound tag such as `[sigh]`) still produces audio, but the API has no timings for it: `segments` is then empty and `result.duration` is `None`.

`s1` and `transcribe-1` are deprecated and will be retired on December 31, 2026. After that date, requests that specify them are served by `s3-pro` and `transcribe-2-pro`. Using a deprecated model emits a `FutureWarning`; with Python's default warning filters it is shown once per calling line. A coroutine scheduled with `asyncio.create_task` or `gather` runs from asyncio's code, so its warning points there and is shown once in all. A file transcription (`asr.transcribe()`) that names no model runs on the API's default model (`transcribe-1` until it is retired, `transcribe-2-pro` after) and emits a `FutureWarning`, shown as the deprecation warnings above are; pass a model (the `model` argument or a `model` header) to silence it. Write the model ID exactly, for example `transcribe-2-pro`: the API runs a name it does not know on its default model, and the SDK does not check names. A model that only an httpx request hook or auth flow adds is not seen, so such a request still gets the warning; if you also turn warnings into errors, pass `model` in the call. See [Model Deprecations](https://docs.fish.audio/developer-guide/models-pricing/deprecations).

[Learn more](https://docs.fish.audio/developer-guide/sdk-guide/python/text-to-speech)

### Speech-to-Text

```python
# transcribe-2-pro is the recommended model; without model, the request runs on transcribe-1,
# which is deprecated and will be retired on December 31, 2026 (then served by transcribe-2-pro),
# and emits a FutureWarning.
with open("meeting.wav", "rb") as f:
    result = client.asr.transcribe(audio=f.read(), model="transcribe-2-pro")

# On transcribe-2-pro, text keeps <|speaker:N|> markers; speaker_turns has clean text per speaker.
print(result.text)

# Word-level timestamps
for segment in result.segments:
    print(f"[{segment.start:.2f}s - {segment.end:.2f}s] {segment.text}")

# Speaker turns (transcribe-2-pro, returned with timestamps)
for turn in result.speaker_turns or []:
    print(f"[{turn.start:.2f}s - {turn.end:.2f}s] {turn.speaker}: {turn.text}")

# Language of the transcript, when the API returns it
print(result.language_code)  # e.g. "en"

# Plain transcript on transcribe-2-pro: no speaker markers, no cues such as [laughter]
with open("meeting.wav", "rb") as f:
    plain = client.asr.transcribe(
        audio=f.read(),
        model="transcribe-2-pro",
        diarize=False,
        tag_audio_events=False,
    )
print(plain.text)
```

The Pro models also take `num_speakers`, `min_speakers` and `max_speakers` (speaker-count hints), and `transcribe-2-pro` takes `text_format="spoken"` (numbers in words), `verbatim=False` (asks the model to leave out fillers and false starts) and `keyterms=["Fish Audio", ...]` (terms to spell as listed). Options left as `None` are not sent; the API ignores those a model does not use.

[Learn more](https://docs.fish.audio/developer-guide/sdk-guide/python/speech-to-text)

**Realtime:** stream live audio and get the transcript turn by turn, with `transcribe-stream-2` (the default) or `transcribe-stream-1`. Send 16-bit mono PCM in 20–40 ms chunks as you capture it:

```python
import wave

from fishaudio import FishAudio


def audio_chunks():
    with wave.open("speech.wav", "rb") as wav:  # 16-bit mono PCM, 16 kHz
        while chunk := wav.readframes(640):  # 40 ms
            yield chunk


client = FishAudio()
# diarize=False gives plain text; by default it starts with a speaker tag: "<|speaker:0|> Hello."
for event in client.asr.stream_websocket(
    audio_chunks(), sample_rate=16000, drafts=True, diarize=False
):
    if event.type == "draft":  # live text of the open turn, not final
        print("...", event.text)
    elif event.type == "committed":  # final transcript of the turn
        print(event.text)
```

`transcribe-stream-2` is the default; pass `model="transcribe-stream-1"` for the earlier model. `transcribe-stream-2` also takes `text_format`, the style for numbers, amounts and times: `"written"` (the default, "$25 at 3:30 PM") or `"spoken"` ("twenty-five dollars at three thirty PM"). `transcribe-stream-1` refuses `text_format`.

Two more options are `transcribe-stream-2` only:

- `primary_speaker=True` transcribes the person speaking to your agent and leaves out other voices in the background. `transcribe-stream-1` refuses it.
- `language_hints=["en"]` names the language you expect, so accented speech is transcribed in the right language. The server currently takes one language code; more than one, or a code it does not support, ends the session with an `invalid_config` error. `transcribe-stream-1` ignores it without an error.

A field you do not pass is not sent. `session_started` shows the settings in effect, and its `config["model"]` is the model serving the session: the API serves a model name it does not know with `transcribe-stream-1`, without an error. When that happens, the SDK emits a `UserWarning` that names both.

<!-- example: continues -->
```python
for event in client.asr.stream_websocket(
    audio_chunks(),
    model="transcribe-stream-2",
    text_format="spoken",
    primary_speaker=True,
    language_hints=["en"],
):
    if event.type == "session_started":
        print(event.config["model"])  # the model serving this session
        print(event.config["language_hints"])  # ['en']
    elif event.type == "committed":
        print(event.text)
```

A problem the session survives, such as a message the server cannot use, arrives as an `error` event and the stream goes on. An error that ends the session raises: `ASRRealtimeError` when the server reports it, `WebSocketConnectionError` when the connection is lost, and the status class, such as `AuthenticationError`, when the connection is refused. All are `FishAudioError`. An exception raised by your audio source reaches you as it is, even if the server then closes normally (1000). The session ends with `session_done`; a session that ends before it raises, after the events that did arrive: a connection closed before `session_done`, even normally, raises `ASRRealtimeError` with `close_code`. So a loop that you did not stop yourself (by leaving it, `close()` or a time limit) and that ends without an exception has the whole transcript.

<!-- example: continues -->
```python
from fishaudio.exceptions import FishAudioError

transcript = []
try:
    with client.asr.stream_websocket(
        audio_chunks(), sample_rate=16000, diarize=False
    ) as stream:
        for event in stream:
            if event.type == "committed":
                # degraded: the final pass failed and the text is the turn's last draft
                transcript.append(
                    event.text + (" (last draft)" if event.degraded else "")
                )
            elif event.type == "error":  # recoverable: the session goes on
                print(f"Warning: {event.error_type}: {event.message}")
except FishAudioError as e:  # the session ended with an error
    print(f"Failed: {e} (trace id {e.trace_id})")
    raise

print(" ".join(transcript))
```

The client's `timeout` covers HTTP requests and the WebSocket handshake, not a session in progress. It limits each wait of a request (to connect, to send, for the next bytes of the response), not the whole call. To put a time limit on a session, use `asyncio.timeout` (Python 3.11+) with `AsyncFishAudio`, which raises `TimeoutError`, or with `FishAudio` call `stream.close()` from a timer thread, which ends the loop without an error. Either way you keep only what arrived before the limit:

```python
import asyncio
import threading


# AsyncFishAudio; audio is an async iterator of bytes
async def transcribe(async_client, audio):
    async with asyncio.timeout(60):
        async with async_client.asr.stream_websocket(audio) as stream:
            async for event in stream:
                ...


# FishAudio; audio is an iterator of bytes
def transcribe_sync(client, audio):
    with client.asr.stream_websocket(audio) as stream:
        timer = threading.Timer(60, stream.close)
        timer.start()
        try:
            for event in stream:
                ...
        finally:
            timer.cancel()
```

With `AsyncFishAudio`, pass an async iterator and use `async with` and `async for`. The returned stream also sends control messages during the session, such as `stream.finalize()` for push-to-talk and `stream.agent_speaking(True)` for voice agents.

[Learn more](https://docs.fish.audio/features/speech-to-text/realtime)

### Real-time Streaming

Stream dynamically generated text for conversational AI and live applications:

**Synchronous:**

```python
from fishaudio import FishAudio


def text_chunks():
    yield "Hello, "
    yield "this is "
    yield "streaming!"


client = FishAudio()
with open("output.mp3", "wb") as f:
    for chunk in client.tts.stream_websocket(text_chunks(), latency="balanced"):
        f.write(chunk)
```

The text source can be a list or any other iterable. A single `str` is sent as one text.

**Asynchronous:**

```python
import asyncio
from fishaudio import AsyncFishAudio


async def text_chunks():
    yield "Hello, "
    yield "this is "
    yield "streaming!"


async def main():
    client = AsyncFishAudio()
    # stream_websocket is an async generator: iterate it, don't await the call
    audio_stream = client.tts.stream_websocket(text_chunks(), latency="balanced")
    try:
        with open("output.mp3", "wb") as f:
            async for chunk in audio_stream:
                f.write(chunk)
    finally:
        # Ends the session and closes the connection, also when you leave
        # the loop early (on Python 3.10+: contextlib.aclosing)
        await audio_stream.aclose()


asyncio.run(main())
```

`AsyncFishAudio` needs an async iterable, or a single `str`. A list or another sync iterable raises `TypeError` when you call `stream_websocket`: use `FishAudio` for it, or yield its items from an async generator.

To stop early, for example when the user starts talking over the audio, leave the loop and close the stream: the SDK stops pulling from your text source and closes it if it is a generator. An async pull that is still running is cancelled. `aclose()` returns within about 1.5 seconds, and your source's `finally` that runs because of the close or that cancel continues after that if it is slow, for as long as the event loop runs (`asyncio.run()` cancels what is left when your `main()` returns). A `finally` that was already running inside that pull (your generator had passed its last `yield`) receives the cancel itself: if that cleanup must finish, run it under `asyncio.shield()`. You can also close the stream from elsewhere while a loop is waiting for audio: `stream.close()` from any thread (for example a timer that enforces a time limit) or `await stream.aclose()` from another task. `close()` returns at once; the loop stops waiting within a quarter second (or once a handshake in progress finishes), ends without an error, closes the connection itself and hands out no audio that arrived after the call. `aclose()` returns once that is done, or, when the server is not reading, after the same bounded wait (about 1.5 seconds) as leaving the loop; the close then finishes in the background. Once the stream has been closed, the loop ends without an error, whatever ends the session. A sync text source blocked in `next()` cannot be interrupted: its thread runs until `next()` returns and can keep the process from exiting meanwhile. Errors from the server, a lost connection (`WebSocketConnectionError`) and an exception from your own text source end the loop with that exception, whichever ends the session first: once the server has finished, a later error from your source is logged at debug level, not raised.

#### Voice agents: when the reply pauses

The server collects text until it has about 50 characters, and it keeps the last sentence it received until more text, a flush or the end of the text arrives. When your text source pauses, for example while an LLM runs a tool after "One moment.", that sentence would wait in silence.

By default (`auto_flush=True`), the SDK sends one flush when the source gives nothing for 300 ms after text that ends a sentence, so the server speaks it during the pause. It flushes only at the end of a sentence, not after a digit and a period such as "3."; an abbreviation such as "Dr." just before a pause counts as an end. Pass `auto_flush=False` to decide every flush yourself.

When a line before a pause does not end with punctuation, yield `FlushEvent()` yourself, at the place where the server should speak what it has:

```python
import time
from types import SimpleNamespace

from fishaudio.types import FlushEvent


def look_up_flight():  # stands in for your tool call, which takes a while
    time.sleep(2)
    return SimpleNamespace(time="9:40")


def reply():
    yield "Let me check that for you"
    yield FlushEvent()  # spoken now, not after the tool call
    flight = look_up_flight()  # your tool call
    yield f"Your flight leaves at {flight.time}."


for chunk in client.tts.stream_websocket(reply()):
    ...
```

[Learn more](https://docs.fish.audio/developer-guide/sdk-guide/python/websocket)

### Voice Cloning

**Instant cloning:**

```python
from fishaudio.types import ReferenceAudio

# Clone voice on-the-fly
with open("reference.wav", "rb") as f:
    audio = client.tts.convert(
        text="Cloned voice speaking",
        references=[ReferenceAudio(audio=f.read(), text="Text spoken in reference")],
    )
```

**Persistent voice models:**

```python
# Create voice model for reuse
with open("voice_sample.wav", "rb") as f:
    voice = client.voices.create(
        title="My Voice", voices=[f.read()], description="Custom voice clone"
    )

# Use the created model
audio = client.tts.convert(text="Using my saved voice", reference_id=voice.id)
```

[Learn more](https://docs.fish.audio/developer-guide/sdk-guide/python/voice-cloning)

### Agents

`client.agents` manages [voice agents](https://docs.fish.audio/agents/overview): an agent listens, thinks and speaks in a browser or on the phone. You set it up from Python; the conversation itself runs in the browser with the web SDK, or on a phone number.

**Create an agent.** Its `config` (prompt, voice, knowledge, tools) is a draft until you publish it, and only a published agent takes calls.

<!-- example: skip creates an agent, a tool and a knowledge source that the runner does not delete -->
```python
from fishaudio import FishAudio

client = FishAudio()

# What the agent can look up. A file on disk works too: source=Path("hours.md")
hours = client.agents.knowledge.sources.create(
    source=("hours.md", b"We are open Monday to Friday, 9:00 to 17:00."),
    name="Opening hours",
)

# What the agent can do: call your server
lookup_order = client.agents.tools.create(
    name="lookup_order",
    description="Look up the delivery status of an order by its number.",
    tool_type="webhook",
    method="POST",
    url="https://example.com/orders/lookup",
    parameters={
        "type": "object",
        "properties": {"order_number": {"type": "string"}},
        "required": ["order_number"],
    },
    body_template='{"order_number": "{{order_number}}"}',
)

agent = client.agents.create(
    name="Order support",
    config={
        "prompt": {
            "system_prompt": "You are the support agent of Acme. Keep answers short.",
            "first_message_mode": "fixed",
            "first_message": "Hi, this is Acme. How can I help?",
        },
        "knowledge_base": {
            "enabled": True,
            "knowledge_source_ids": [hours.knowledge_source_id],
        },
        "tools": {"tool_ids": [lookup_order.tool_id]},
    },
)
print(agent.agent_id)
```

**Test it, then publish it.** A batch runs the agent's tests against its draft. `wait()` returns when all of them have finished, passed or not.

<!-- example: skip uses the agent created above -->
```python
client.agents.tests.create(
    name="Knows the opening hours",
    test_type="next_reply",
    conversation=[{"role": "user", "text": "Are you open on Sunday?"}],
    expectation="Says that the shop is closed on Sunday.",
    agent_ids=[agent.agent_id],
)

batch = client.agents.tests.batches.create(agent.agent_id, all=True)
batch = client.agents.tests.batches.wait(agent.agent_id, batch.batch_id)
print(f"{batch.passed} of {batch.run_count} passed")

if batch.passed == batch.run_count:
    version = client.agents.publish(agent.agent_id, version_title="First version")
    print(f"version {version.version_number} is live")
else:
    for run in batch.runs:
        print(run.status, run.agent_reply, run.judge_reasoning or run.error)
```

To change it later, send only what changes with `client.agents.config.update(agent_id, prompt={...})`, then test and publish again. A list, such as `tool_ids`, is replaced as a whole. Settings outside `config`, such as `public_enabled` in `client.agents.update()`, take effect at once.

**Let a user talk to it.** Your server creates a session and hands the answer to the [web SDK](https://docs.fish.audio/agents/deploy/web-sdk) in the browser, so your API key never leaves the server. Create one session per call, when the user starts it. This route uses FastAPI (`pip install fastapi`) and reads the id printed above from the environment variable `AGENT_ID`.

<!-- example: skip needs FastAPI, and an agent to talk to -->
```python
import os

from fastapi import FastAPI
from fishaudio import AsyncFishAudio

app = FastAPI()
fish = AsyncFishAudio()


@app.post("/api/voice-session")
async def voice_session():
    # Check here who is asking: everyone who can call this route can start a call.
    session = await fish.agents.sessions.create(
        agent_id=os.environ["AGENT_ID"],
        end_user_id="user-42",  # your own id, to find this user's calls later
    )
    return session.to_dict()
```

In the browser, pass the answer on unchanged: `AgentSession.start({ sessionToken: await response.json() })`.

**Read the calls.** Looping over a list gets every page; `.items` is one page. Filter by your own user id, as here, or by `agent_id`. Recordings come as separate tracks for the agent and the user, with links that expire.

```python
from itertools import islice

import httpx
from fishaudio import NotFoundError

calls = client.agents.sessions.list(end_user_id="user-42", status="completed")
for call in islice(calls, 3):
    print(call.session_id, call.created_at, call.duration_seconds)

    session = client.agents.sessions.get(call.session_id)
    for item in session.items or []:
        if item.type == "message":
            print(f"  {item.role}: {item.content}")

    try:
        recording = client.agents.sessions.get_recording(call.session_id)
    except NotFoundError:
        continue  # this call was not recorded
    for number, track in enumerate(recording.tracks):
        if track.url:
            audio = httpx.get(track.url).raise_for_status()
            with open(f"{call.session_id}-{number}-{track.role}.ogg", "wb") as f:
                f.write(audio.content)
```

**Good to know**

- Nested settings are plain dicts. What you leave out is not sent; `None` is sent as null. To pass on "not given" from a function of your own, use `fishaudio.OMIT` as the default.
- Responses are objects. `to_dict()` gives the JSON as the API sent it. The types are in `fishaudio.types.agents`.
- Reads are sent again when the connection fails and on 408, 429 and 5xx, twice by default (`RequestOptions(max_retries=...)`). They are not after a timeout, or when the API asks for a wait of more than 60 seconds (`e.retry_after`). Writes are sent once, so that nothing is created twice. The exception is `client.agents.calls.create()`, which dials a phone number: its attempts share an idempotency key, so the phone rings once.
- `client.request("GET", "/v1/agent/...")` calls an endpoint this version has no method for.

[Learn more](https://docs.fish.audio/agents/overview)

## Resource Clients

| Resource | Description | Key Methods |
|----------|-------------|-------------|
| `client.tts` | Text-to-speech | `convert()`, `stream()`, `convert_with_timestamps()`, `stream_with_timestamps()`, `stream_websocket()` |
| `client.asr` | Speech recognition | `transcribe()`, `stream_websocket()` |
| `client.voices` | Voice management | `list()`, `get()`, `create()`, `update()`, `delete()` |
| `client.account` | Account info | `get_credits()`, `get_package()` |
| `client.agents` | Voice agents | `create()`, `publish()`, `config.update()`, `sessions.create()`, and more under `tools`, `knowledge`, `tests`, `versions`, `calls`, `phone_numbers`, `integrations` |

## Tracing

To continue your trace in the Fish Audio API, send a W3C `traceparent` header on each request. Use one of the ways below. A `traceparent` that the OpenTelemetry instrumentation sends replaces one you set yourself.

**With OpenTelemetry**, configure a tracer provider and enable [`opentelemetry-instrumentation-httpx`](https://pypi.org/project/opentelemetry-instrumentation-httpx/). HTTP calls and the WebSocket handshakes of `tts.stream_websocket()` and `asr.stream_websocket()` then carry the current trace: the same trace id, under a client span that the instrumentation creates. A WebSocket stream connects when you first iterate it, so iterate it inside your span.

<!-- example: skip needs the OpenTelemetry packages -->
```python
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

HTTPXClientInstrumentor().instrument()
```

**Without OpenTelemetry**, pass the header with each call:

```python
from fishaudio.core import RequestOptions, WebSocketOptions

headers = {"traceparent": traceparent}
audio = client.tts.convert(
    text="Hello!", request_options=RequestOptions(additional_headers=headers)
)
stream = client.tts.stream_websocket(
    text_chunks(), ws_options=WebSocketOptions(additional_headers=headers)
)
```

Or give the client an `httpx_client` with a request event hook, which runs for HTTP calls and WebSocket handshakes alike (with `AsyncFishAudio`, use an `httpx.AsyncClient` and an async hook). A client you pass in keeps its own settings, so set its `timeout`: httpx's default is 5 seconds. It needs no `base_url`, and `client.close()` leaves it open.

```python
import httpx


def add_traceparent(request):
    request.headers["traceparent"] = current_traceparent()


http_client = httpx.Client(
    timeout=240.0,
    event_hooks={"request": [add_traceparent]},
)
client = FishAudio(httpx_client=http_client)
```

## Error Handling

An error response from the API and a connection that fails are a `FishAudioError`. The same situation raises the same class on every call: an HTTP request, a streamed response, and the handshake of `tts.stream_websocket()` or `asr.stream_websocket()`. The table below lists what each situation raises, and the few cases that are deliberately left as they were.

```python
from fishaudio.exceptions import (
    APIConnectionError,
    APIError,
    AuthenticationError,
    FishAudioError,
    RateLimitError,
)

try:
    audio = client.tts.convert(text="Hello!")
except AuthenticationError:
    print("Invalid API key")
except RateLimitError:
    print("Rate limit exceeded")
except APIError as e:
    # Any other error response, such as 400 for a request the API rejects
    print(f"API error {e.status}: {e.message}")
except APIConnectionError as e:
    # No response: the connection failed, broke or timed out
    print(f"Connection error: {e}")
except FishAudioError as e:
    print(f"Error: {e}")
```

| Situation | Exception |
|---|---|
| Error response, or a refused WebSocket handshake | `APIError`, as one of the classes below |
| 400 | `BadRequestError` |
| 401 | `AuthenticationError` |
| 402 | `PaymentRequiredError` |
| 403 | `PermissionError` |
| 404 | `NotFoundError` |
| 409 | `ConflictError` |
| 422 | `UnprocessableEntityError` |
| 429 | `RateLimitError` |
| 5xx | `ServerError` |
| Connection refused, DNS failure, connection broken | `APIConnectionError` |
| Timeout of an HTTP request or a WebSocket handshake | `APITimeoutError`, a kind of `APIConnectionError` |
| A WebSocket stream loses its connection, also when the server stops answering keepalive pings | `WebSocketConnectionError`, a kind of both `WebSocketError` and `APIConnectionError` (not `APITimeoutError`) |
| The server ends a text-to-speech WebSocket stream with an error | `WebSocketError` |
| The server ends a realtime transcription with an error | `ASRRealtimeError` |
| A WebSocket stream gets a message larger than `max_message_size_bytes` | `WebSocketError` on text to speech, `ASRRealtimeError` on transcription, naming the option |
| A realtime transcription gets a text message where the SDK expects binary | `WebSocketError`, not `WebSocketConnectionError`: the connection is not lost |
| Left as they were: a text-to-speech WebSocket stream gets a text message where audio was expected | `httpx_ws.WebSocketInvalidTypeReceived` |
| Left as they were: a response body httpx cannot decode (for example broken gzip) | `httpx.DecodingError` |
| Left as they were: a WebSocket message the SDK cannot decode | the decoder's own error, not a `FishAudioError`: for example `ormsgpack.MsgpackDecodeError`, or pydantic's `ValidationError` for a transcription event that does not match its model |

The limit on the size of a received WebSocket message (`WebSocketOptions(max_message_size_bytes=...)`) is enforced only with httpx-ws 0.10 or newer; older versions accept larger messages.

Code written for earlier versions keeps working, for now. Where the SDK used to let an httpx or httpx-ws error through, the error it raises now is also an instance of that error's class and keeps its attributes:

- A connection that fails, breaks or times out is also the httpx class raised before, for example `httpx.ConnectError`, `httpx.ConnectTimeout` or `httpx.ReadError`, with `e.request`.
- A refused `tts.stream_websocket` handshake is also an `httpx_ws.WebSocketUpgradeError`, with `e.response`. A refused `asr.stream_websocket` handshake raises the status class alone, as before.
- A `tts.stream_websocket` stream that loses its connection is also an `httpx_ws.WebSocketNetworkError` when that was the cause.
- A `WebSocketConnectionError` is an `httpx.TransportError`, so `except httpx.TransportError` (or `httpx.HTTPError`) around a WebSocket stream now catches a lost connection too. Its `e.request` is the handshake request.

Catching those httpx and httpx-ws classes is deprecated and will stop working in a later release. Catch the SDK's classes instead:

| Deprecated | Use instead |
|---|---|
| `except httpx_ws.WebSocketUpgradeError as e:` `e.response.status_code` | `except APIError as e:` `e.status` (or the class for the status, such as `AuthenticationError`) |
| `e.response.headers["x-fish-trace-id"]` on a refused handshake | `e.trace_id`, or `e.headers` |
| `except httpx.ConnectError` / `httpx.ReadError` / `httpx.RemoteProtocolError` | `except APIConnectionError` |
| `except httpx.ConnectTimeout` / `httpx.ReadTimeout` | `except APITimeoutError` |
| `except httpx_ws.WebSocketNetworkError` around `tts.stream_websocket` | `except WebSocketConnectionError` |

`APIConnectionError` stays an `httpx.TransportError` and `APITimeoutError` an `httpx.TimeoutException`, so `except httpx.TransportError`, `httpx.TimeoutException` and `httpx.HTTPError` are not deprecated.

When the error came from an httpx or httpx-ws exception (a connection failure, a timeout, a refused realtime handshake), that exception is the error's `__cause__`. A status error built from an HTTP response has no underlying exception, so its `__cause__` is `None`.

An `APIError` also says what the body says, where the API sends it: `e.reason` (a code such as `draft_changed`), `e.errors` (the invalid fields of a 422, each with `field` and `message`) and `e.retry_after` (seconds). `e.data` is the parsed body. `client.agents.tests.batches.wait()` raises `BatchTimeoutError`, also a `TimeoutError`, when the batch takes too long.

Mistakes the SDK finds before sending raise Python's or pydantic's own errors, and no request is sent: a value such as a `speed` outside 0.5 to 2.0 raises pydantic's `ValidationError` (`fishaudio.exceptions.ValidationError` is not raised by the SDK), a missing API key raises `ValueError`, and a `stream_websocket` text source of the wrong kind raises `TypeError`.

When you contact support, include the trace id and the error code. Every SDK error has them as `e.trace_id` and `e.error_code`; either can be `None`. An `APIError` also has all the headers of the error response as `e.headers`.

```python
from fishaudio.exceptions import FishAudioError

try:
    audio = client.tts.convert(text="Hello!")
except FishAudioError as e:
    print(e.trace_id, e.error_code)
```

### Trace IDs

Responses to speech and transcription requests carry an `x-fish-trace-id` header. Include it when you contact support about a request, also one that succeeded but sounds wrong. The stream that `tts.stream()` returns has the response headers:

```python
stream = client.tts.stream(text="Hello!")
try:
    audio = stream.collect()
finally:
    trace_id = stream.headers.get("x-fish-trace-id")  # None if not sent
```

The same `headers` attribute is on the streams of `tts.stream_with_timestamps()` and `asr.stream_websocket()` (empty until the connection opens on the first iteration), and on the results of `tts.convert_with_timestamps()` and `asr.transcribe()` (the latter also has `request_id`). `tts.convert()` returns only the audio; use `tts.stream()` as above when you need the headers. `tts.stream_websocket()` does not expose them yet.


## Resources

- **Documentation:** [SDK Guide](https://docs.fish.audio/developer-guide/sdk-guide/python/) | [API Reference](https://docs.fish.audio/api-reference/sdk/python/)
- **Package:** [PyPI](https://pypi.org/project/fish-audio-sdk/) | [GitHub](https://github.com/fishaudio/fish-audio-python)
- **Legacy SDK:** [Documentation](https://docs.fish.audio/archive/python-sdk-legacy) | [Migration Guide](https://docs.fish.audio/archive/python-sdk-legacy/migration-guide)

## License

This project is licensed under the Apache-2.0 License - see the [LICENSE](LICENSE) file for details.
