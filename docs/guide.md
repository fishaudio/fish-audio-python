# Fish Audio Python SDK guide

Every feature of the SDK with working examples. The [README](https://github.com/fishaudio/fish-audio-python#readme) is the short version, and the generated [API reference](https://docs.fish.audio/api-reference/sdk/python/client) lists every class and method. Package: [PyPI](https://pypi.org/project/fish-audio-sdk/) · [GitHub](https://github.com/fishaudio/fish-audio-python).

**Contents:** [Installation](#installation) · [Authentication](#authentication) · [Quick start](#quick-start) · [Text-to-speech](#text-to-speech) · [Speech-to-text](#speech-to-text) · [Real-time streaming](#real-time-streaming) · [Voice cloning](#voice-cloning) · [Agents](#agents) · [Resource clients](#resource-clients) · [Request options](#request-options) · [Webhooks](#webhooks) · [Tracing](#tracing) · [Error handling](#error-handling) · [Upgrading from 2025.x](#upgrading-from-2025x)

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

### Tokens for browsers and apps

A browser, mobile or desktop app must not hold your API key. Your server mints a one-time `ek-fish-` token for it instead: the token works for one request or one WebSocket connection, and expires unused after `ttl_seconds`. Minting needs a Scoped API key with `tokens:mint` and the scopes the token gets; a Classic key gets `PermissionDeniedError` (403).

Your endpoint, after it has checked the user's session:

<!-- example: skip needs a scoped API key with the tokens:mint scope; the test key is a classic key -->
```python
from fishaudio import FishAudio

client = FishAudio()  # FISH_API_KEY: a Scoped key with tokens:mint and stt:write


def fish_token(user_id: str) -> dict:  # your endpoint returns it as JSON
    minted = client.auth.tokens.create(
        scopes=["stt:write"],
        ttl_seconds=60,
        # A session on the token ends after this; the default, 3600, would end
        # a realtime speech-to-text session after 1 hour of its 3.
        max_session_duration_seconds=14400,
        allowed_origins=["https://app.example.com"],
        end_user_id=user_id,
    )
    return {"token": minted.token, "expires_at": minted.expires_at}
```

The page then opens realtime speech-to-text with the token:

<!-- example: skip runs in a browser and fetches a token from your own backend -->
```javascript
const res = await fetch("/api/fish-token", { method: "POST" });
if (!res.ok) throw new Error(`No token: HTTP ${res.status}`);
const { token } = await res.json();
const ws = new WebSocket("wss://api.fish.audio/v1/asr/realtime?model=transcribe-stream-2", ["bearer", token]);
```

Mint a new token for every connection and every retry: the first request spends the token, also when it then fails with a 429 or 5xx. A mint whose answer was lost cannot be looked up: mint a new token; the lost one expires unused. The browser side, the close codes and the errors are in [One-Time Tokens](https://docs.fish.audio/developer-guide/getting-started/ephemeral-tokens). Printing the result shows the token masked; `minted.token` holds it.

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

The API can return audio without timings, for example when the text is only a sound tag such as `[sigh]`: `segments` is then empty and `result.duration` is `None`.

A stream that fails after its headers raises `TTSStreamError`, a `FishAudioError`. Check its `kind`: `"server_error"` (the API reported an error in the stream), `"malformed_event"` (an event the SDK cannot read), `"incomplete"` (the body ended in the middle of an event, so the audio is incomplete) or `"closed"` (`collect()` on a stream closed before it was read; `collect()` after iteration started raises `RuntimeError`, as before). The API sends no final event, so a body cut between two complete events cannot be detected. When you iterate, the audio that arrived before the error is yours: keep what the stream yielded and catch the error after the loop. `convert_with_timestamps()` and `collect()` drop it. A 2xx that is not `text/event-stream`, such as a proxy's sign-in page, raises `APIError` from the call, with the status and content type; the SDK does not read its body.

`s1` and `transcribe-1` are deprecated and will be retired on December 31, 2026. After that date, requests that specify them are served by `s3-pro` and `transcribe-2-pro`. Using a deprecated model emits a `FutureWarning`; with Python's default warning filters it is shown once per calling line. A coroutine scheduled with `asyncio.create_task` or `gather` runs from asyncio's code, so its warning points there and is shown once in all. A file transcription (`asr.transcribe()`) that names no model runs on the API's default model (`transcribe-1` until it is retired, `transcribe-2-pro` after) and emits a `FutureWarning`, shown as the deprecation warnings above are; pass a model (the `model` argument or a `model` header) to silence it. Write the model ID exactly, for example `transcribe-2-pro`: the API runs a name it does not know on its default model, and the SDK does not check names. A model that only an httpx request hook or auth flow adds is not seen, so such a request still gets the warning; if you also turn warnings into errors, pass `model` in the call. See [Model Deprecations](https://docs.fish.audio/developer-guide/models-pricing/deprecations).

[Learn more](https://docs.fish.audio/features/text-to-speech)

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

[Learn more](https://docs.fish.audio/features/speech-to-text)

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
# With tags on, a turn in which someone cuts in can hold several.
for event in client.asr.stream_websocket(
    audio_chunks(),
    model="transcribe-stream-2",
    sample_rate=16000,
    drafts=True,
    diarize=False,
):
    if event.type == "draft":  # live text of the open turn, not final
        print("...", event.text)
    elif event.type == "committed":  # final transcript of the turn
        print(event.text)
```

The examples name `transcribe-stream-2`. It is this SDK's default since 1.12.0, but the API itself serves a session that names no model with `transcribe-stream-1`, so naming it keeps copied code on the same model everywhere. Pass `model="transcribe-stream-1"` for the earlier model. `transcribe-stream-2` also takes `text_format`, the style for numbers, amounts and times: `"written"` (the default, "$25 at 3:30 PM") or `"spoken"` ("twenty-five dollars at three thirty PM"). `transcribe-stream-1` refuses `text_format`.

Four more options are `transcribe-stream-2` only:

- `primary_speaker=True` transcribes the person speaking to your agent and leaves out other voices in the background. `transcribe-stream-1` refuses it.
- `verbatim=False` removes fillers ("um", "uh"), stutters, accidental repetitions and short false starts from the text. The default keeps them. Set it when the session starts; changing it during the session with `configure()` has no effect on the output and may be rejected. `transcribe-stream-1` refuses it.
- `diarization_mode="pro"` separates several speakers better than the default `"standard"`, only while `diarize` is on (the default; the example above turns it off). It is an add-on of $0.06 per session hour, billed from when it is active to the end of the session, even if you switch back to `"standard"` or turn `diarize` off. `transcribe-stream-1` refuses it.
- `language_hints=["en"]` names the language you expect, so accented speech is transcribed in the right language. The server currently takes one language code; more than one, or a code it does not support, ends the session with an `invalid_config` error. `transcribe-stream-1` ignores it without an error. Mid-session, `stream.configure(language_hints=["ja"])` changes it for the turns that open afterwards and `language_hints=[]` clears it; there an invalid hint does not end the session: the `configured` event has `ok` False and the previous hint stays. `configured.config.get("language_hints")` shows the hint in effect (`"ja-JP"` comes back as `"ja"`); after clearing, the key is absent.

A field you do not pass is not sent. `session_started` shows the settings in effect, and its `config["model"]` is the model serving the session: the API serves a model name it does not know with `transcribe-stream-1`, without an error. When that happens, the SDK emits a `UserWarning` that names both.

On both models, `config=ASRRealtimeConfig(results=ASRResults(speaker_turns=True))` adds a `speaker_turns` list to `draft`, `eager_end_of_turn` and `committed` events: one entry per speaker tag in the text, in order, with `speaker` (such as `"speaker:0"`), `new` (the first time that speaker appears in the session) and `confidence` when scored. On `eager_end_of_turn` and `committed` each entry also has that speaker's `text`, and on `committed`, with `ASRResults(speaker_turns=True, ignore_timestamps=False)`, its `start` and `end` in seconds when words fall in that part. The list is left out when `diarize=False` and on a degraded `committed`.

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
        audio_chunks(), model="transcribe-stream-2", sample_rate=16000, diarize=False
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
        async with async_client.asr.stream_websocket(
            audio, model="transcribe-stream-2"
        ) as stream:
            async for event in stream:
                ...


# FishAudio; audio is an iterator of bytes
def transcribe_sync(client, audio):
    with client.asr.stream_websocket(audio, model="transcribe-stream-2") as stream:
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

To stop early, for example when the user starts talking over the audio, leave the loop and close the stream: the SDK stops pulling from your text source and closes it if it is a generator. Create a new generator for each call: one that has already finished raises `RuntimeError`. An async pull that is still running is cancelled. `aclose()` returns within about 1.5 seconds, and your source's `finally` that runs because of the close or that cancel continues after that if it is slow, for as long as the event loop runs (`asyncio.run()` cancels what is left when your `main()` returns). A `finally` that was already running inside that pull (your generator had passed its last `yield`) receives the cancel itself: if that cleanup must finish, run it under `asyncio.shield()`. You can also close the stream from elsewhere while a loop is waiting for audio: `stream.close()` from any thread (for example a timer that enforces a time limit) or `await stream.aclose()` from another task. `close()` returns at once; the loop stops waiting within a quarter second (or once a handshake in progress finishes), ends without an error, closes the connection itself and hands out no audio that arrived after the call. `aclose()` returns once that is done, or, when the server is not reading, after the same bounded wait (about 1.5 seconds) as leaving the loop; the close then finishes in the background. Once the stream has been closed, the loop ends without an error, whatever ends the session. A sync text source blocked in `next()` cannot be interrupted: its thread runs until `next()` returns and can keep the process from exiting meanwhile. Errors from the server, a lost connection (`WebSocketConnectionError`) and an exception from your own text source end the loop with that exception, whichever ends the session first: once the server has finished, a later error from your source is logged at debug level, not raised.

What you can rely on, sync and async:

- **A broken message is an error.** An audio event without audio, a message that has no event name, or a finish for any reason but `stop` raises `WebSocketError` at once. Only events with a name the SDK does not know are skipped.
- **When a write of your text fails,** you first get the audio the SDK had already received, then the error.
- **Your text source is left alone** until the start of the session has been sent, and also after that if the SDK has read a rejection by then. Once the session has ended, no new item is requested.

What the SDK cannot promise:

- There is no time limit for an answer. If the server stays silent on an open connection, the loop waits: close the stream from a timer.
- Leaving the loop with `break` does not end the session while you still hold the stream: close it.
- A read of your text source that is already running when the session ends can still take one item, which is dropped. An async read is cancelled; a sync `next()` cannot be interrupted.
- The first ending counts. If the server reports that it is finished before your source has ended, the rest of your text is not read and the stream ends normally, unless a write of your text had already failed.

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

[Learn more](https://docs.fish.audio/features/text-to-speech/realtime)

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

[Learn more](https://docs.fish.audio/features/voice-cloning)

### Agents

`client.agents` creates and runs [voice agents](https://docs.fish.audio/agents/overview). Use it on your server: it needs your API key.

| What you want to do | `client.agents` |
|---|---|
| Create, rename, copy or delete an agent | `create`, `update`, `clone`, `delete`; `templates` to start from a ready one |
| Change its prompt, voice, model or other settings | `config.update` (the draft), `llm_models.list`, `background_sounds`, `disclosure_clips` |
| Put the draft live, see what is live, go back | `publish`, `versions`, `deployments.list` |
| Give it documents to answer from | `knowledge.sources.create(source=...)` for a file, `knowledge.folders` |
| Give it a web page to answer from, read again on demand or daily or weekly | `knowledge.sources.create_from_url(url=..., refresh_frequency=...)`, `knowledge.sources.refresh` |
| Set how long its conversations are kept | `data_retention.get`, `data_retention.update(agent_id, hours=...)` (`0` deletes after each call, `None` follows the team default) |
| Let it call your server or another service | `tools`, `integrations` |
| Test it | `tests`, `tests.batches`, `tests.runs`, `tests.folders`, `tests.settings`, `tests.tools` |
| Let a user talk to it in the browser | `sessions.create` |
| Read conversations and recordings, listen in, hang up | `sessions.list`, `sessions.get`, `sessions.get_recording`, `sessions.listen`, `sessions.end` |
| Delete 1 to 100 sessions at once | `sessions.delete(session_ids=[...])` |
| Call a phone number, or be called | `calls.create`, `phone_numbers`, `whatsapp_accounts` |
| Run an outbound campaign and manage its contacts (Beta) | `campaigns`, `campaigns.contacts` |
| Sort a campaign's answered calls by what came of them (Beta) | `campaigns.create(outcomes=...)`, `campaigns.update(campaign_id, outcomes=...)` |
| See what a campaign's calls reached and what came of its contacts (Beta) | `campaigns.get_report` |
| Sort earlier calls again after the outcomes changed, charged per call (Beta) | `campaigns.rejudge_outcomes` |
| Download a campaign's contacts as a CSV string, all of them or by status, outcome or funnel step (Beta) | `campaigns.export` |
| Manage the workspace do-not-call list | `do_not_call.list`, `do_not_call.add`, `do_not_call.remove`, `do_not_call.delete` |

What the docs call a conversation is a `session` here. `sessions.create` returns the token that the browser SDK takes.

#### A first agent

The shortest path from nothing to a conversation: an agent, live, and a session a browser can join.

```python
from fishaudio import FishAudio

agents = FishAudio().agents

agent_id = agents.create(
    name="Hello agent",
    config={"prompt": {"system_prompt": "You are a friendly assistant. Be brief."}},
).agent_id
agents.publish(agent_id)  # only a published agent takes conversations
session = agents.sessions.create(agent_id=agent_id)
for_browser = session.to_dict()  # give this to the browser SDK to join
```

Printing a response shows its credentials (a session's `token`, a signed URL, a new signing secret, the values of stored or received headers) as `**********`, with header names kept, so they stay out of what you log; the attribute, `to_dict()` and `model_dump()` give the value. A logger that reads the fields or dumps the model itself still records it. A credential placed in a URL's query (a tool's `url`, a custom LLM's `base_url`) is printed with the URL, and a tool test's `response_body` is printed as received.

An error tracker that records the local variables of a traceback (Sentry does by default) sees the API key and a webhook signing secret as `'[redacted]'` in the SDK's frames. What you pass in a request, such as a custom LLM's `api_key` or a header in a `request_options` dict, and what the server sends back are recorded as they are, and so is a variable of your own code that holds the key.

When the conversation is over, end the session and delete the agent. A session ended before anyone joined is cancelled.

<!-- example: skip needs the session and agent from the block above -->
```python
agents.sessions.end(session.session_id)
agents.delete(agent_id)
```

#### The life of an agent

Changes to its `config` go to a draft. `publish` puts the draft live, and only a published agent takes conversations. This script tests the draft, publishes it, changes it, goes back, and deletes everything. If it stops halfway, what it made stays. Test runs are billed.

<!-- example: skip creates an agent and other resources, which stay when it stops halfway -->
```python
from fishaudio import ConflictError, FishAudio

agents = FishAudio().agents

# What it knows, and what it can do. A file on disk works too: source=Path("hours.md")
source = agents.knowledge.sources.create(
    source=("hours.md", b"We are open Monday to Friday, 9:00 to 17:00."),
)
tool = agents.tools.create(
    name="lookup_order",
    description="Look up the delivery status of an order by its number.",
    method="POST",
    url="https://example.com/orders/lookup",  # your server
    parameters={
        "type": "object",
        "properties": {
            "order_number": {"type": "string", "description": "The order number"}
        },
        "required": ["order_number"],
    },
    body_template='{"order_number": "{{order_number}}"}',
)
agent_id = agents.create(
    name="Order support",
    config={
        "prompt": {
            "system_prompt": "You are the support agent of Acme. Keep answers short.",
            "first_message_mode": "fixed",
            "first_message": "Hi, this is Acme. How can I help?",
        },
        "knowledge_base": {
            "enabled": True,
            "knowledge_source_ids": [source.knowledge_source_id],
        },
        "tools": {"enabled": True, "tool_ids": [tool.tool_id]},
    },
).agent_id

# A test is a conversation and what the next reply must do.
test = agents.tests.create(
    name="Knows the opening hours",
    conversation=[{"role": "user", "text": "Are you open on Sunday?"}],
    expectation="Says that the shop is closed on Sunday.",
    agent_ids=[agent_id],
)


def test_and_publish(title):
    batch = agents.tests.batches.create(agent_id, all=True)
    # Returns when every run has finished. A failed test does not raise.
    batch = agents.tests.batches.wait(agent_id, batch.batch_id)
    if batch.run_count == 0 or batch.passed != batch.run_count:
        for run in batch.runs:
            print(run.status, run.agent_reply, run.judge_reasoning or run.error)
        raise SystemExit(f"Not published: {batch.passed} of {batch.run_count} passed")
    # Publish the draft that was tested. If another was saved since, the API refuses.
    try:
        return agents.publish(
            agent_id,
            version_title=title,
            expected_config_hash=batch.runs[0].config_hash,
        )
    except ConflictError as e:
        if e.reason == "draft_changed":
            raise SystemExit("Not published: the draft changed during the tests") from e
        raise


first = test_and_publish("First version")

# Send only what changes. A list, such as tool_ids, is replaced as a whole.
agents.config.update(
    agent_id,
    prompt={"system_prompt": "You are the support agent of Acme. Be warm and brief."},
)
test_and_publish("Warmer")

# Go back. New conversations use the first version at once; the draft stays as it is.
agents.versions.rollback(agent_id, first.version_number)

# Read what is live. `config.get` is the draft.
number = next(v.version_number for v in agents.versions.list(agent_id) if v.is_live)
live = agents.versions.get(agent_id, number)
print(f"Version {number} is live:", live.config.prompt.system_prompt)

print("Agent id:", agent_id)

# Leave this out to keep the agent: the examples below need its id.
# Clean up in this order: a tool cannot be deleted while an agent uses it.
agents.tests.delete(test.test_id)
agents.delete(agent_id)
agents.tools.delete(tool.tool_id)
agents.knowledge.sources.delete(source.knowledge_source_id)
```

Deleting an agent does not delete its conversations or test runs. Settings outside `config`, such as `public_enabled` in `agents.update()`, take effect at once.

#### Let a user talk to it

Make one session per conversation in a route of your server, and return it to the browser as it is. Conversations are billed to you, so check who is asking first.

<!-- example: skip needs a web server -->
```python
# pip install fastapi
import os

from fastapi import Depends, FastAPI, HTTPException, Request
from fishaudio import AsyncFishAudio

app = FastAPI()
fish = AsyncFishAudio()


def signed_in_user(request: Request) -> str:
    user_id = None  # replace with your own sign-in check
    if user_id is None:
        raise HTTPException(401, "Sign in first")
    return user_id


@app.post("/api/voice-session")
async def voice_session(user_id: str = Depends(signed_in_user)):
    session = await fish.agents.sessions.create(
        agent_id=os.environ["FISH_AGENT_ID"],
        end_user_id=user_id,  # your own id, to find this user's conversations later
    )
    return session.to_dict()
```

In the browser, the [web SDK](https://docs.fish.audio/agents/deploy/web-sdk) joins with it: `AgentSession.start({ sessionToken: await response.json() })`.

#### Read conversations and recordings

Loop over a list to get every item; the SDK requests the next page when the loop reaches it. For one page, read `items`, `has_more` and `next_cursor` of what `list` returns.

```python
from fishaudio import FishAudio

client = FishAudio()

# All of this user's conversations, missed ones too.
# status="completed" leaves those out.
for row in client.agents.sessions.list(end_user_id="user-42"):
    session = client.agents.sessions.get(row.session_id)
    summary = session.analysis.summary if session.analysis else None
    print(session.session_id, session.status, session.duration_seconds, summary)

    for item in session.items or []:
        if item.type == "message":
            print(f"  {item.role}: {item.content}")
```

A recording has a `status` and a track each for the agent and the user. A track that was saved has a `url`, also when the recording as a whole `failed`:

<!-- example: skip needs a session with a recording -->
```python
import httpx

session_id = "sess_..."  # from the list above
recording = client.agents.sessions.get_recording(session_id)
print(recording.status, recording.error_code)  # "processing": ask again later
for number, track in enumerate(recording.tracks):
    if track.url:  # the link expires
        audio = httpx.get(track.url).raise_for_status()
        with open(f"{session_id}-{number}-{track.role}.ogg", "wb") as f:
            f.write(audio.content)
```

For a conversation that was not recorded (`conversation.record_audio` in the agent, or `overrides={"conversation": {"record_audio": ...}}` in `sessions.create`), the call raises `NotFoundError`.

#### Call a phone number

<!-- example: skip rings a real phone -->
```python
import os

from fishaudio import ConflictError, FishAudio

client = FishAudio()

try:
    call = client.agents.calls.create(
        agent_id=os.environ["FISH_AGENT_ID"],
        # from client.agents.phone_numbers.list()
        phone_number_id=os.environ["FISH_PHONE_NUMBER_ID"],
        to_number="+14155550123",
        idempotency_key="order-4711-reminder",  # the same each time this job runs
    )
    print(call.session_id)  # sessions.get() has the outcome in dial_status
except ConflictError as e:
    if e.reason == "idempotency_key_conflict":
        raise SystemExit("Still being handled. Run the job again later, same key.")
    if e.reason == "agent_not_published":
        raise SystemExit("Publish the agent first. Trying again does not help.")
    raise
```

**Pass your own `idempotency_key` when your job may run again.** Without one, the SDK makes a key per call, which covers only its own resends. For 24 hours, the same key with the same body returns the call already placed; with a changed body it is refused (422, `reason` `idempotency_key_reuse`). [All reasons](https://docs.fish.audio/agents/telephony/outbound-calls#errors).

#### See what came of a campaign

Give a campaign `outcomes`, and each call a person answers is sorted into one of them. Do this once, with `campaigns.update` or already in `campaigns.create`:

<!-- example: skip changes the outcomes of a campaign -->
```python
import os

from fishaudio import FishAudio

campaigns = FishAudio().agents.campaigns

campaigns.update(
    os.environ["FISH_CAMPAIGN_ID"],
    outcomes={
        # steps in order: a contact at Booked counts for Interested too
        "funnels": [{"steps": [{"name": "Interested"}, {"name": "Booked"}]}],
        "others": [{"name": "Not interested", "prompt": "Said no to the offer."}],
    },
)
```

`get_report` has the counts, and the `id` of each outcome:

<!-- example: skip needs a campaign with answered calls -->
```python
import os

from fishaudio import FishAudio

campaigns = FishAudio().agents.campaigns
campaign_id = os.environ["FISH_CAMPAIGN_ID"]

if campaigns.get(campaign_id).outcomes_judging:
    print("Calls are still being sorted: the counts will change.")
report = campaigns.get_report(campaign_id)
print(f"{report.answered} of {report.called} contacts answered")
for funnel in report.outcomes.funnels:
    for step in funnel.steps:
        print(step.name, step.contacts)
        # The filters take the id. A name matches nothing, and there is no error.
        for contact in campaigns.contacts.list(campaign_id, funnel_step=step.id):
            print("  ", contact.to_number)
```

**Filter by id, not by name.** In `campaigns.contacts.list` and `campaigns.export`, `outcome` is the `id` of one of the campaign's outcomes, `other` or `do_not_call`, and `funnel_step` is the `id` of a funnel step: the contacts at that step or at a later one of its funnel. A name matches nothing: the result has no contacts, and there is no error.

**Send each existing outcome back with its `id`.** Names must differ within a campaign, funnel steps included and ignoring case. `outcomes` is replaced whole, so read them, change what you want, and send all of them:

<!-- example: skip changes the outcomes of a campaign -->
```python
import os
from typing import cast

from fishaudio import FishAudio
from fishaudio.types.agents import CampaignOutcomesInputParam

campaigns = FishAudio().agents.campaigns
campaign_id = os.environ["FISH_CAMPAIGN_ID"]

current = campaigns.get(campaign_id).outcomes.to_dict()  # each with its id
outcomes = cast(CampaignOutcomesInputParam, current)
others = list(outcomes.get("others", []))
if not any(other["name"] == "Call later" for other in others):
    others.append({"name": "Call later"})  # a new one has no id
    outcomes["others"] = others
    campaigns.update(campaign_id, outcomes=outcomes)
```

One without an `id` becomes a new outcome, also under the same name, and the contacts already sorted under the old one fall to `other`. Sorting them again is a paid `campaigns.rejudge_outcomes`. `outcomes={}` removes all outcomes; `None` changes nothing.

Calls answered before the change that were never sorted are sorted now, at no charge, as far as their content is still kept. To sort the others again under the new outcomes, call `campaigns.rejudge_outcomes`, which charges for each of them:

<!-- example: skip a rejudge is charged -->
```python
import os

from fishaudio import FishAudio

campaigns = FishAudio().agents.campaigns
campaign_id = os.environ["FISH_CAMPAIGN_ID"]

outdated = campaigns.get_report(campaign_id).outcomes.outdated
print(f"Sorting {outdated.calls} calls again costs ${outdated.amount_usd}")
if outdated.calls and input("Sort them again? [y/N] ") == "y":
    charged = campaigns.rejudge_outcomes(campaign_id)
    print(f"Charged ${charged.amount_usd} for {charged.calls} calls")
```

It returns before the calls are sorted: the counts move while `campaigns.get(campaign_id).outcomes_judging` is true. If the connection breaks or times out, the rejudge may have started. If you are not sure, call it again before you change the outcomes: asked again for the same outcomes, it charges nothing more. The second answer has 0 calls, or repeats the first charge when the two overlap.

#### Good to know

- **The SDK never resends a write**, except `calls.create` and `campaigns.create`, each with its own idempotency key. The API itself does not recognise another repeated create (except `agents.create` with an `import_id`, which answers 409 to a repeat): after an `APITimeoutError` or `APIConnectionError`, look whether it exists (the `list` beside the `create`, such as `agents.tools.list()`) before you create it again.
- **Reads are sent again** after a failed connection, 408, 429 or 5xx (`RequestOptions(max_retries=...)`, 2 by default), but not after a timeout or when the API asks for a wait of more than 60 s (`e.retry_after`).
- **`timeout` bounds each wait**, to connect, to send and for the next bytes of the response, not the whole call: 240 s by default, longer for `tools.test`. Set it on the client, or for one call with `RequestOptions(timeout=...)`. The `timeout` of `tests.batches.wait` is another one: when it stops asking. The batch goes on.
- **What you leave out is not sent. `None` is null in a JSON body**, and left out of a query or an upload. To pass on "not given" from a function of your own, use `fishaudio.OMIT` as the default. It works for arguments, not inside a dict of settings.
- **Types** are in `fishaudio.types.agents`. Settings are plain dicts. `campaigns.export` returns a string. For response objects, `to_dict()` is the JSON as the API sent it. Where the API has a list of values, most types also take any other string, so that new values work; a wrong one in a body is answered with a 422 that names the field (`e.errors`).
- **An endpoint or field your version does not have yet**: `client.request("GET", "/v1/new/endpoint")`, and `additional_query_params` and `additional_body_params` in `RequestOptions`.

The [Agents guide](https://docs.fish.audio/agents/overview) on docs.fish.audio explains prompts, voices, tools, knowledge and phone numbers, with every option of the API.

## Resource Clients

| Resource | Description | Key Methods |
|----------|-------------|-------------|
| `client.tts` | Text-to-speech | `convert()`, `stream()`, `convert_with_timestamps()`, `stream_with_timestamps()`, `stream_websocket()` |
| `client.asr` | Speech recognition | `transcribe()`, `stream_websocket()` |
| `client.voices` | Voice management | `list()`, `get()`, `create()`, `update()`, `delete()` |
| `client.account` | Account info | `get_credits()`, `get_package()`, `get_billing_usage()` (daily usage and cost of the whole team, with a `billing:read` key) |
| `client.auth` | Tokens for browsers and apps | `tokens.create()` |
| `client.agents` | Voice agents | `create()`, `publish()`, `config.update()`, `sessions.create()`, and more under `tools`, `knowledge`, `tests`, `versions`, `calls`, `phone_numbers`, `integrations` |

## Request options

Every HTTP call takes `request_options` for that one request: `timeout` (seconds), `max_retries`, `additional_headers`, `additional_query_params` and `additional_body_params`. Pass a `RequestOptions` or a plain dict with the same names; a type checker accepts the dict on every call except those of `client.agents`, which declare `RequestOptions`. `additional_body_params` sets top-level body fields, and replaces a field the call sets itself; it works on the MessagePack bodies of TTS and `asr.transcribe` too (`{"references": [...]}` is encoded as the `references` argument), a JSON body that is not an object is sent unchanged, and a GET, HEAD or OPTIONS takes none. `None` leaves a query parameter or an upload field out, and a header counts as not given. The WebSocket calls, `tts.stream_websocket()` and `asr.stream_websocket()`, take `ws_options` (`WebSocketOptions`) instead.

Code written for the ElevenLabs Python SDK keeps its names: `timeout_in_seconds`, `additional_query_parameters` and `additional_body_parameters` do the same as `timeout`, `additional_query_params` and `additional_body_params`. Give one name per option: both raise `ValueError`, also when one of them is `None`. A key that is no option, such as ElevenLabs' `chunk_size`, raises `TypeError`, so a typo is not ignored. `play(audio, notebook, use_ffmpeg)` also takes its arguments by position, as ElevenLabs' `play` does.

```python
from fishaudio import RequestOptions

# As written for ElevenLabs
audio = client.tts.convert(text="Hello!", request_options={"timeout_in_seconds": 60})

# The same with our names
audio = client.tts.convert(text="Hello!", request_options=RequestOptions(timeout=60))
```

### WebSocket keepalive

While a WebSocket is open, the SDK waits 20 seconds, sends a ping, waits up to 20 seconds for the answer, and starts again. Without an answer, it closes the connection and raises `WebSocketConnectionError`. The timeout is about the ping, not about how long the API takes to generate the speech.

You can use the audio more slowly than it arrives: `tts.stream_websocket()` holds up to 512 chunks for you. When that many are waiting, the SDK stops reading, and does not see the answer to a ping. If more can be waiting, put the chunks in a queue without a size limit and use them in another task or thread. With `FishAudio`, `WebSocketOptions(queue_size=...)` changes the number; with `AsyncFishAudio` it has no effect and gives a `FutureWarning`.

With `AsyncFishAudio`, code that blocks the event loop also keeps the SDK from reading. Run it with `asyncio.to_thread()`.

To wait longer for the answer, raise the timeout:

```python
from fishaudio import WebSocketOptions

options = WebSocketOptions(keepalive_ping_timeout_seconds=60)
audio = b"".join(client.tts.stream_websocket(["Hello!"], ws_options=options))
```

### Proxy

By default, HTTP calls and WebSocket connections use the proxy in the `HTTPS_PROXY` or `ALL_PROXY` environment variable, except for hosts in `NO_PROXY`. To set it in code, pass your own httpx client (with `AsyncFishAudio`, an `httpx.AsyncClient`):

<!-- example: skip needs a proxy -->
```python
import httpx
from fishaudio import FishAudio

with httpx.Client(proxy="http://localhost:8080", timeout=240.0) as http_client:
    client = FishAudio(httpx_client=http_client)
    audio = client.tts.convert(text="Hello!")
```

`NO_PROXY` does not apply to a proxy set in code. Keep the `timeout`: without it, your client uses httpx's 5 seconds.

For a SOCKS proxy, run `pip install "httpx[socks]"` and use a `socks5://` URL (`socks5h://` needs httpx 0.28 or newer).

## Webhooks

A voice agent sends requests to your server: [webhooks](https://docs.fish.audio/agents/monitor/webhooks) when a call ends or its analysis is ready, a request before an inbound call is answered, and [webhook-tool](https://docs.fish.audio/agents/build/webhook-tools) requests during a call. `fishaudio.webhooks` checks that a request comes from Fish Audio and gives you its content. It needs the signing secret of the endpoint or the tool, not an API key.

Each kind of request has its own URL and signing secret:

| Request | Where you set its URL | Where its secret comes from | Read it with |
|---|---|---|---|
| Webhooks: `call.ended`, `call.analyzed`, `phone_call.dial_finished`, `call.llm_fallback` | `webhooks.post_call` in the agent's config | You choose it and set it as `secret` next to the URL | `unwrap()` |
| Inbound call: `call.inbound` | `webhooks.conversation_init` in the agent's config | You choose it and set it as `secret` next to the URL | `unwrap()` |
| Webhook tool | `url` of the tool | `client.agents.tools.rotate_signing_secret()` turns signing on and returns the secret, only this once | `verify()` |

A change to the agent's config takes effect when you publish the agent. Without a secret the platform does not sign the request, and both functions refuse it.

All three can share one route. Give the tool a secret of its own. Call `unwrap()` with the other secrets first; if it raises `WebhookSignatureError`, call `verify()` with the tool's secret. Tell a tool request from the others by the secret that matched, not by its body: a tool's body can hold anything. Among the others, `kind` tells a webhook from an inbound call.

<!-- example: skip needs a web framework and a request from the platform -->
```python
import os

from fastapi import FastAPI, Request, Response
from fishaudio.types.agents import CallAnalyzedEvent, CallEndedEvent, CallInboundEvent
from fishaudio.webhooks import (
    InboundCallResponse,
    WebhookSignatureError,
    unwrap,
    verify,
)

app = FastAPI()
# swap for your database
customers = {"+15551234567": {"id": "customer-42", "name": "Ada"}}


@app.exception_handler(WebhookSignatureError)
async def not_from_fish_audio(request: Request, error: WebhookSignatureError):
    return Response(status_code=401)


@app.post("/fish/webhooks")
async def webhooks(request: Request):
    # The raw body: the signature cannot be checked on `await request.json()`.
    event = unwrap(
        await request.body(), request.headers, secret=os.environ["FISH_WEBHOOK_SECRET"]
    )
    # payload is the model of its event: isinstance() tells which one.
    if isinstance(event.payload, CallEndedEvent):
        print(event.payload.session.session_id, event.payload.ended_reason)
    elif isinstance(event.payload, CallAnalyzedEvent):
        print(event.payload.session.session_id, event.payload.analysis.summary)
    else:
        print("not handled:", event.kind)  # also an event newer than this SDK
    return Response(status_code=204)


@app.post("/fish/inbound")
async def inbound_call(request: Request) -> InboundCallResponse:
    event = unwrap(
        await request.body(), request.headers, secret=os.environ["FISH_INBOUND_SECRET"]
    )
    if not isinstance(event.payload, CallInboundEvent):
        return {}
    customer = customers.get(event.payload.call.caller_number)
    if customer is None:
        return {}
    return {
        "dynamic_variables": {"customer_name": customer["name"]},
        "overrides": {"prompt": {"first_message": "Welcome back, {{customer_name}}."}},
        "end_user_id": customer["id"],
    }


@app.post("/fish/tools/lookup-order")
async def lookup_order(request: Request):
    arguments = verify(
        await request.body(), request.headers, secret=os.environ["FISH_TOOL_SECRET"]
    )
    return {"order": arguments["order_number"], "status": "shipped"}
```

In Flask the raw body is `request.get_data()`, in Django `request.body`:

<!-- example: skip needs a web framework and a request from the platform -->
```python
import os

from fishaudio.webhooks import WebhookSignatureError, unwrap
from flask import Flask, request

app = Flask(__name__)


@app.post("/fish/webhooks")
def webhooks():
    try:
        event = unwrap(
            request.get_data(),
            request.headers,
            secret=os.environ["FISH_WEBHOOK_SECRET"],
        )
    except WebhookSignatureError:
        return "", 401
    print(event.kind)
    return "", 204
```

- `unwrap()` returns an event: `kind` is its name, `payload.event`, and `payload` the body as the model of that event: `CallEndedEvent`, `CallAnalyzedEvent`, `PhoneCallDialFinishedEvent`, `CallLlmFallbackEvent` or `CallInboundEvent`, from `fishaudio.types.agents`. An event that is newer than your SDK version arrives as a plain `APIModel` with its name in `kind`; answer 2xx to events you do not handle. A field or a value that is newer than the model is kept, and `payload.to_dict()` is the body exactly as it was sent.
- `verify()` returns the body of a webhook-tool request: the parsed JSON, `None` when it is empty, or the text when its content type is not JSON. A request without a content type is read as JSON. The signature covers the body only. Do not rely on a value in the URL of a tool, and prefer POST to GET.
- `WebhookSignatureError` means that the request is not proven to come from Fish Audio, or is older than 5 minutes. `WebhookPayloadError` means that the signature is right and the body is not what the function reads. Both are a `WebhookError`.

**Delivery.** Store a webhook, answer 2xx within 10 seconds and do slow work afterwards. After a timeout, a failed connection, 408, 429 or 5xx, the platform sends it again, up to 6 times in about 18 hours. Any other answer, 401 included, ends the delivery, and so does a host name that does not resolve. Each attempt is signed again with its own time, so a late one passes the 5-minute check. The same webhook can arrive more than once: store `payload.event_id` and skip the ones you have seen. The `X-Fish-Webhook-Id` header has the same id, but the signature does not cover headers.

A caller is waiting during `call.inbound`: the platform waits 5 seconds (`timeout_seconds` in the config, at most 8) and then connects the call without your answer. With `variables.on_missing` set to `reject` in the agent's config, a placeholder left with no value and no default refuses the call instead, so give those placeholders a default. It tries once more, at once, after a failed connection or an answer that is not 2xx, but not after a timeout. This request has no `event_id`.

The answer can set `dynamic_variables`, `overrides` (the agent's config for this call, in the shape of `overrides` in `sessions.create`), `end_user_id`, `metadata` and `llm_extra_body`. A part that is not valid is left out and the call still connects: `init_webhook_ignored` of the session (`sessions.get`) lists each one with the reason.

**Rotating a secret.**

1. Get the new secret. For webhooks and inbound calls, you choose it. For a tool, `rotate_signing_secret()` returns it; for 24 hours (`previous_secret_expires_in_seconds`) the platform signs new tool requests with both secrets, so the old one keeps working meanwhile.
2. Let your server accept both: `secret=[new, old]`.
3. For webhooks and inbound calls, set the new secret in the agent's config and publish the agent. To have the platform sign with both for a while, set `keep_previous_secret_for_seconds` (counted from the config update).
4. Keep accepting both for two days after the change. A call that started before it keeps signing with the old secret only, for its tool requests and for its webhooks with all their retries.
5. Then accept only the new one: `secret=new`. One exception has no time limit: when you run the analysis of a call from before the change again, its `call.analyzed` is signed with the old secret. Keep `secret=[new, old]` while you may still do that, or that delivery fails. Rolling the agent back to a version from before the change also brings back its old webhook and inbound secrets: accept both again before you roll back.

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
except AuthenticationError as e:
    print(e)  # for a wrong API key, says where to check it
except RateLimitError:
    print("Rate limit exceeded")
except APIError as e:
    # Any other error response, such as 400 for a request the API rejects
    print(f"API error: {e}")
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
| 403 | `PermissionDeniedError` |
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
| A text-to-speech stream with timestamps fails after its headers: an error event, an event the SDK cannot read, a body that ends in the middle of an event, or `collect()` on a closed stream | `TTSStreamError`, with `kind` |
| `fishaudio.stream()` or `play()` needs a program or package that is not installed, such as mpv | `DependencyError` |
| `fishaudio.stream()` cannot start mpv, or mpv fails to play the audio | `PlaybackError`, with the complete audio in `audio`. It is raised once the audio stream has ended; if mpv cannot be started, or has stopped when the next audio is sent to it, a `UserWarning` says so before that |
| A text-to-speech call with timestamps gets a 2xx that is not `text/event-stream` | `APIError`, with the status and content type (the body is not read) |
| A WebSocket stream gets a message larger than `max_message_size_bytes` | `WebSocketError` on text to speech, `ASRRealtimeError` on transcription, naming the option |
| A realtime transcription gets a text message where the SDK expects binary | `WebSocketError`, not `WebSocketConnectionError`: the connection is not lost |
| Left as they were: a text-to-speech WebSocket stream gets a text message where audio was expected | `httpx_ws.WebSocketInvalidTypeReceived` |
| Left as they were: a response body httpx cannot decode (for example broken gzip) | `httpx.DecodingError` |
| Left as they were: a WebSocket message the SDK cannot decode | the decoder's own error, not a `FishAudioError`: for example `ormsgpack.MsgpackDecodeError`, or pydantic's `ValidationError` for a transcription event that does not match its model |

`PermissionDeniedError` has this name since 1.24.0; before, it was `PermissionError`. The old name still works: it is the same class.

Reads are sent again after a failed connection, 408, 429 or 5xx, at most `RequestOptions(max_retries=...)` times (2 by default), but not after a timeout or when the API asks for a wait of more than 60 s (`e.retry_after`). Reads are `voices.list()`, `voices.get()`, `account.get_credits()`, `account.get_package()`, `account.get_billing_usage()`, the reads of `client.agents` and `client.request("GET", ...)`. The SDK never sends text to speech (`tts.convert()`, `tts.stream()` and the timestamp calls), transcription and voice writes again itself, whatever `max_retries` says: the error is raised at the first failure. The SDK's own httpx client does not follow redirects; an `httpx_client` of your own that follows redirects (`follow_redirects=True`), runs an auth flow (such as `httpx.DigestAuth`) or has a transport that retries (such as `httpx.HTTPTransport(retries=3)`, which retries failed connection attempts) can still send a write again below the SDK. When the connection of a text-to-speech call (`tts.convert()`, `tts.stream()`, `tts.convert_with_timestamps()`, `tts.stream_with_timestamps()`), `asr.transcribe()` or a voice write breaks or times out after the request left the client, the error's message ends with one sentence that says what to do for that kind of call: text to speech, "The API may have generated the audio; sending it again is safe, but may bill it twice."; `voices.create()`, "The API may have created the voice: list your voices before you create it again, or you may get two." (look in `voices.list(self_only=True)`); `voices.update()`, "The API may have applied the change; sending it again is safe."; `voices.delete()`, "It may already be deleted; sending it again is safe, and returns 404 if it was."; `asr.transcribe()`, "The API may have transcribed the audio; sending it again is safe, but may bill it twice." A write of `client.agents` gets the sentence of its kind in the same way; one where the SDK cannot say what a repeat would do, and any write sent with `client.request()`, says "The API may have processed POST /v1/agent/sessions: check before you send it again.", with its own method and path. For a stream this includes a break between chunks, and the error carries the response's `trace_id`: when you iterate the stream yourself, the chunks that arrived before the break are yours; `collect()` raises and drops them.

The limit on the size of a received WebSocket message (`WebSocketOptions(max_message_size_bytes=...)`) is enforced only with httpx-ws 0.10 or newer; older versions accept larger messages.

Code written for earlier versions keeps working, for now. Where the SDK used to let an httpx, httpx-ws or `OSError` error through, the error it raises now is also an instance of that error's class and keeps its attributes:

- A connection that fails, breaks or times out is also the httpx class raised before, for example `httpx.ConnectError`, `httpx.ConnectTimeout` or `httpx.ReadError`, with `e.request`.
- A refused `tts.stream_websocket` handshake is also an `httpx_ws.WebSocketUpgradeError`, with `e.response`. A refused `asr.stream_websocket` handshake raises the status class alone, as before.
- A `tts.stream_websocket` stream that loses its connection is also an `httpx_ws.WebSocketNetworkError` when that was the cause.
- A `WebSocketConnectionError` is an `httpx.TransportError`, so `except httpx.TransportError` (or `httpx.HTTPError`) around a WebSocket stream now catches a lost connection too. Its `e.request` is the handshake request.
- A `PlaybackError` because mpv could not be started, or stopped before it was sent all the audio, is also the `OSError` raised before, for example `BrokenPipeError`. Of its attributes only `e.errno` is kept; the others, such as `filename`, are on `e.__cause__`.

Two cases are new, both in `fishaudio.stream()`:

- When mpv fails after it was sent all the audio, `stream()` used to return the audio. It now raises `PlaybackError`; the audio is in `e.audio`.
- When mpv cannot be started or stops early, the error now comes only after the audio stream has been read to its end, so take the audio from `e.audio`. With a stream that never ends, stop it yourself (Ctrl-C) after the warning.

Catching those httpx, httpx-ws and `OSError` classes is deprecated and will stop working in a later release. Catch the SDK's classes instead:

| Deprecated | Use instead |
|---|---|
| `except httpx_ws.WebSocketUpgradeError as e:` `e.response.status_code` | `except APIError as e:` `e.status` (or the class for the status, such as `AuthenticationError`) |
| `e.response.headers["x-fish-trace-id"]` on a refused handshake | `e.trace_id`, or `e.headers` |
| `except httpx.ConnectError` / `httpx.ReadError` / `httpx.RemoteProtocolError` | `except APIConnectionError` |
| `except httpx.ConnectTimeout` / `httpx.ReadTimeout` | `except APITimeoutError` |
| `except httpx_ws.WebSocketNetworkError` around `tts.stream_websocket` | `except WebSocketConnectionError` |
| `except OSError` / `BrokenPipeError` around `fishaudio.stream()` | `except PlaybackError` |

`APIConnectionError` stays an `httpx.TransportError` and `APITimeoutError` an `httpx.TimeoutException`, so `except httpx.TransportError`, `httpx.TimeoutException` and `httpx.HTTPError` are not deprecated.

When the error came from an httpx or httpx-ws exception (a connection failure, a timeout, a refused realtime handshake), that exception is the error's `__cause__`. A status error built from an HTTP response has no underlying exception, so its `__cause__` is `None`.

`e.message` is the API's reason, such as `Invalid Token`, or the HTTP status text, such as `Unauthorized`, for a refused WebSocket handshake. The error's text, `str(e)`, is the status and that message, and adds what to do for an invalid API key (a 401 whose message is `Invalid Token` or `Invalid CLI access token`) and for a missing scope that the API names in the `x-fish-required-scope` header (403). For a refused WebSocket handshake, whose body is not read, it also says what to do when the status and headers point to the API key, lack of credit, the key's spend limit or an ephemeral token. Print or log the error itself to see it.

An `APIError` also says what the body says, where the API sends it: `e.reason` (a code such as `draft_changed`), `e.errors` (the invalid fields of a 422, each with `field` and `message`) and `e.retry_after` (seconds). `e.data` is the parsed body. `client.agents.tests.batches.wait()` raises `BatchTimeoutError`, also a `TimeoutError`, when the batch takes too long.

Mistakes the SDK finds before sending raise Python's or pydantic's own errors, and no request is sent: a `speed=` outside 0.5 to 2.0 raises `ValueError`, a model you build yourself with a wrong value, such as `Prosody(speed=3)`, raises pydantic's `ValidationError` (`fishaudio.exceptions.ValidationError` is not raised by the SDK), a missing API key raises `ValueError`, and a `stream_websocket` text source of the wrong kind raises `TypeError`.

When you contact support, include the trace id and the error code. Every SDK error has them as `e.trace_id` and `e.error_code`; either can be `None`. On an `APIError` the error code is the `x-fish-error-code` header, such as `invalid_api_key`, else the `reason` or `code` of the body; the body of a refused WebSocket handshake is not read, so there it is the header only. A `DuplexError` has its code as `e.code`. Both values come from the response, so only short plain tokens are accepted (a code of at most 64 letters, digits and `_.:-`, a trace id of at most 128 printable characters without a space); anything else counts as not sent, and `e.reason` has the body's value as sent. An `APIError` also has all the headers of the error response as `e.headers`.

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

## Upgrading from 2025.x

For existing users on Fish Audio Python SDK, please note that the starting version is now `1.0.0`. The last version before this was `2025.6.3`. You may need to adjust your version constraints accordingly.

The original API in the `fish_audio_sdk` package has NOT been removed, but you will not receive any updates if you continue using the old versioning scheme.

The simplest fix is to update your dependency to `fish-audio-sdk>=1.0.0,<2` to continue receiving updates (`2025.6.3` is a higher version number than any `1.x`, so `>=1.0.0` alone keeps it), or to pin a specific version like `fish-audio-sdk==1.0.0` when installing via your package manager. There are no changes to the API itself in this transition.

If you're using the legacy `fish_audio_sdk` and would like to switch to the newer, more robust `fishaudio` package, see the [migration guide](https://docs.fish.audio/archive/python-sdk-legacy/migration-guide) to upgrade.

The legacy SDK keeps its own [documentation](https://docs.fish.audio/archive/python-sdk-legacy).
