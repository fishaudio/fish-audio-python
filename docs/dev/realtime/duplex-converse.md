<!-- Path in each SDK repository: docs/dev/realtime/duplex-converse.md. Add it to the `realtime/` row of docs/dev/README.md. -->
# Duplex API Converse

`wss://api.fish.audio/v1/duplex/converse` is one WebSocket per call. The caller's backend streams the caller's audio, gets turn events, sends its own LLM's reply text, and gets the agent's speech back on the same socket. The source of the protocol is the AsyncAPI file [`api-reference/duplex-api-asyncapi.yml`](https://github.com/fishaudio/docs/blob/main/api-reference/duplex-api-asyncapi.yml) and the [Duplex API guide](https://docs.fish.audio/features/duplex-api). The SDK is a faithful client of that protocol: it closes the pitfalls the guide warns about in code and adds no conversation logic.

## Rule

### Opening a session

One call opens the session and returns one stream object: iterate it for server events, call its methods to send. Every `session.start` field is a parameter of that call, in the wire shape. A field the caller leaves out is not sent, and a nested object with nothing to send is not sent either, so the server applies its own default. The SDK never adds a field of its own to `session.start`.

| `session.start` field | Type | Required | Default |
| --- | --- | --- | --- |
| `audio.encoding` | `"pcm_s16le"` or `"mulaw"` (8-bit G.711 at 8000 Hz only, per the AsyncAPI file) | yes | none |
| `audio.sample_rate` | 8000, 16000, 24000, 44100 or 48000 | yes | none |
| `audio.output_sample_rate` | the same rates | no | server: `sample_rate` |
| `audio.noise_cancellation` | bool | no | server: false |
| `voice.reference_id` | string, 1 to 128 characters (AsyncAPI) | yes, when `voice` is given | server's default voice |
| `language` | `en zh ja es pt fr de ko` | no | server: `en` |
| `keyterms` | list of strings to help transcribe the caller, omitted when empty | no | no hints |
| `turns.eager`, `turns.backchannel`, `turns.interim`, `turns.speech_started` | bool | no | server: false |
| `turns.transcription` | bool (`false` for audio-only turn detection) | no | server: true |
| `turns.eagerness` | `"default"` or `"low"`, only with `turns.transcription` set to `false` | no | server default |
| `own_speech` | `"natural"` or `"quiet"` | no | server: `natural` |
| `backchannel.strength` | int, 1 to 10 | no | server default |
| `playback.delay_ms` | int, 0 to 2000 | no | server: 0 |
| `session_ending` | bool | no | server: false |

The server accepts up to 100 keyterms. It trims and collapses whitespace, then keeps the first occurrence of each term in order. Each term must have 1 to 32 Unicode characters after normalization. ASCII control characters and `<` are forbidden. The same rules apply to updates.

A missing `audio.encoding` or `audio.sample_rate` is refused before connecting. Python also refuses, at the call, a value outside the lists of its five literal settings (encoding, sample rate, language, own speech, eagerness), because pydantic checks them; TypeScript and Go check no values. Python also rejects a single string in place of a sequence of keyterms. The server checks term limits, the `mulaw` rate and ID lengths.

Besides the protocol fields, the call takes the audio source, the silence-fill switch (on by default, see below) and the language's usual connection options. There is no model parameter: the path selects `live-3`, and the SDK sends no `model` header. A `model` among the caller's extra handshake headers is dropped, as on every WebSocket handshake.

### Sending

| Sender | Wire message | Arguments |
| --- | --- | --- |
| reply text | `reply.text` | `reply_id` (1 to 64 characters, AsyncAPI), `text`; optional `for`, `flush`, `last` |
| cancel reply | `reply.cancel` | `reply_id` |
| replace transcription hints | `session.keyterms` | `keyterms` (list of strings, required). Send `[]` to clear all hints. |
| pause listening | `listen.pause` | none |
| resume listening | `listen.resume` | none |
| close | WebSocket close 1000 | none |

`flush` and `last` are sent only when true; `for` only when given. Senders may be called from any thread, task or goroutine. Each one hands its frame to the connection in call order with the audio frames, never interleaved inside one frame. A sender called before `session.started` or after the session has ended, or whose write fails, raises `DuplexError` ("the duplex session is not open"), and nothing is sent. The stream's iteration then reports what ended the session.

### What the SDK does itself

1. **Start.** Right after the handshake, before anything else, the SDK sends `session.start` as the first frame. It does not read the audio source until `session.started` has arrived, so no audio is ever sent before it, and the SDK buffers none: early audio stays in the caller's source. If `session.started` has not arrived 30 s after `session.start` was sent, the SDK closes the connection and raises `DuplexError` (code none, close code none). A server close before `session.started`, with any code, 1000 included, is a `DuplexError` with that close code (a fatal `error` event before it gives its `code` and `message`); only the caller's own close or cancellation ends a session before `session.started` without one.
2. **Framing.** Every frame is one binary WebSocket frame holding one MessagePack map. Audio is MessagePack `bin`, one map `{type: "audio", data}` per chunk the source yields, never split or merged. An empty chunk is skipped.
3. **`for` once.** The SDK remembers, for the session, each `reply_id` whose first frame it has handed to the connection, with the `for` that frame carried (or none). On a later frame of that `reply_id`, a `for` equal to the remembered one is dropped without an error, so passing the same `for` on every chunk is safe. A `for` that differs from it (a value where the first frame had none counts as different) makes the sender raise `DuplexError`, and nothing is sent. A frame refused locally does not count as the first.
4. **Local refusals.** The limits come from `session.started.limits`; when the server leaves one out, the SDK uses 4,096 for `max_text_bytes` and 131,072 for `max_message_bytes`.
   - Reply text whose UTF-8 length exceeds `max_text_bytes`: the sender raises `DuplexError`, nothing is sent, and the session goes on.
   - An audio chunk whose encoded frame exceeds `max_message_bytes`: the session ends with `DuplexError` (code none, close code none), after the SDK closes with 1000 and stops the source.
5. **Known fields only.** Each message is built field by field from the documented fields. There is no pass-through of extra fields on any message. The server rejects unknown keys: in `session.start` with an `error` event (`invalid_session_start`) and close 4400 (guide), and in a later message with a recoverable `error` event (`invalid_message`), as a live session of 2026-12-14 showed (`reply.text` with an extra key; no close followed within 4 s).
6. **Silence fill**, on by default; the caller can turn it off. The caller's audio is the session clock: when it stops for 30 s, the server closes with 4408.
   - The fill is active after `session.started` while the source has not ended, the session is open and listening is not paused.
   - The SDK keeps a baseline, set when `session.started` arrives and again on each resume of listening, and counts the audio duration it has sent since then, caller and fill frames alike. Duration is bytes divided by the bytes per millisecond: `sample_rate × 2 / 1000` for `pcm_s16le`, `sample_rate / 1000` for `mulaw`. It uses the encoding and rate of `session.started.audio`, else the requested ones.
   - Every 20 ms it computes lag = time since baseline − audio sent since baseline. When lag exceeds 200 ms, it sends one silence frame of `min(100, max(20, 20 × floor((lag − 200) / 20)))` ms. Silence is zero bytes for `pcm_s16le` and `0xFF` bytes for `mulaw`.
   - The fill only fills gaps. It cannot slow a source that runs ahead of real time, and it cannot repair jitter: a delay of more than 200 ms becomes added silence, and the late audio that follows is still sent, not dropped. The source must therefore be paced in real time. A source that is bursty or faster than real time (for example a file read without pacing) should turn the fill off.
   - Pausing listening stops the fill at once. The caller's audio is still forwarded while listening is paused: the SDK sends what the source yields, and the server does not listen to it. A source that must not transmit during a hold is stopped or gated by the caller. While paused, the server's idle limit is 300 s instead of 30 s (AsyncAPI, `listen.pause`). Resuming after a pause sets a new baseline, so a pause is never filled afterwards; a resume while listening is not paused changes nothing.
7. **Events.** Server frames are read in order and yielded as typed events, `audio` included. A map whose string `type` the SDK does not know is yielded as a `DuplexUnknownEvent` holding the wire type and the whole decoded map. In Python and TypeScript its `type` is `"unknown"` and the wire type is in `wire_type`, so a check of `event.type` still narrows the known events; in Go `Type` holds the wire type, and a type switch narrows. When a later SDK version types that event, it stops arriving as unknown, so code that handles events should have a default branch. A text frame, bytes that are not a MessagePack map, and a map without a string `type` are skipped.
8. **Backpressure.** Events wait for a slow consumer in a buffer of 256. When the buffer is full, the SDK stops reading the socket, so the server sees the backpressure; a server that gives up closes with 4409. Server audio never stops (it includes silence), so the buffer fills whenever the loop is not reading. The loop must not await slow work such as an LLM call or a tool inline: hand that work to a task, thread or goroutine and keep reading. Otherwise a `reply.interrupted` arrives late, behind seconds of queued audio. The README examples show this pattern.

### Server events

Every event has `seq` (int). A field marked `?` may be left out by the server, and `| null` means it may also be null; both read as "none" (see Language differences). The values listed for a string field are documentation only; another value passes through unchanged.

With transcription off, `turn.eager` and `turn.committed` give caller audio offsets in place of a transcript. Their `text` and `language` are null, as is `text` on `turn.backchannel`, and `turn.interim` is not sent. Offsets count milliseconds from the first sample of all caller audio sent, including silence the SDK adds. With transcription on, the offsets are null. `at_ms` on `turn.speech_started` stays on the session's output clock; the offsets count caller audio. To slice your own audio, turn off silence fill and send any silence yourself: your code never sees the silence the SDK adds.

| Wire `type` | Event type | Fields |
| --- | --- | --- |
| `session.started` | `DuplexSessionStartedEvent` | `session_id` string; `limits` DuplexLimits; `text_rules` DuplexTextRules; `audio` DuplexStartedAudio; `noise_cancellation` DuplexNoiseCancellation |
| `audio` | `DuplexAudioEvent` | `data` bytes (PCM s16le mono at `output_sample_rate`) |
| `turn.eager` | `DuplexTurnEagerEvent` | `eager_id`, `turn_id` string; `text` string \| null; `language?` string \| null; `audio_start_ms?`, `audio_end_ms?` int \| null; `agent` DuplexAgentSnapshot |
| `turn.resumed` | `DuplexTurnResumedEvent` | `eager_id` string |
| `turn.committed` | `DuplexTurnCommittedEvent` | `turn_id` string; `text` string \| null; `language?` string \| null; `audio_start_ms?`, `audio_end_ms?` int \| null; `kind` string (`turn`, `aside`); `approved_eager_id?` string \| null; `lead_ms?` int \| null; `agent` DuplexAgentSnapshot |
| `turn.dropped` | `DuplexTurnDroppedEvent` | `turn_id` string; `reason` string (`nonuser`, `filler`, `backchannel`, `echo`, `no_commit`, `asr_lost`); `agent` DuplexAgentSnapshot |
| `turn.backchannel` | `DuplexTurnBackchannelEvent` | `text` string \| null; `at_ms` int |
| `turn.interim` | `DuplexTurnInterimEvent` | `turn_id`, `text` string; `language?` string \| null |
| `turn.speech_started` | `DuplexTurnSpeechStartedEvent` | `turn_id` string; `at_ms` int; `audio_start_ms?` int \| null |
| `turn.speech_ended` | `DuplexTurnSpeechEndedEvent` | `turn_id` string |
| `reply.started` | `DuplexReplyStartedEvent` | `reply_id` string; `at_ms` int |
| `reply.progress` | `DuplexReplyProgressEvent` | `reply_id` string; `spoken_chars` int; `basis` string (`aligned`, `estimated`) |
| `reply.interrupted` | `DuplexReplyInterruptedEvent` | `reply_id` string; `by` string (`caller`, `client`, `replaced`); `heard_text` string; `basis` string; `final` bool |
| `reply.done` | `DuplexReplyDoneEvent` | `reply_id` string; `status` string (`completed`, `interrupted`, `partial`, `replaced`, `rejected`, `failed`); `reason?` string \| null; `by?` string \| null; `heard_text`, `unheard_text` string; `heard_chars` int; `basis` string; `audio_end_ms?` int \| null |
| `agent.speech` | `DuplexAgentSpeechEvent` | `kind` string (`backchannel`, `own`); `start_ms`, `end_ms` int |
| `session.ending` | `DuplexSessionEndingEvent` | `in_s` int |
| `error` | `DuplexErrorEvent` | `code`, `message` string; `recoverable` bool; `lane?` string \| null |

| Nested type | Fields |
| --- | --- |
| `DuplexLimits` | `max_session_s?`, `idle_s?`, `max_text_bytes?`, `max_held_bytes?`, `max_held_s?`, `max_message_bytes?` int |
| `DuplexTextRules` | `numbers?` string (`spoken`, `written`); `ack_in_t?` bool; `avoid?` list of string |
| `DuplexStartedAudio` | `encoding?` string; `sample_rate?`, `output_sample_rate?` int |
| `DuplexNoiseCancellation` | `on?` bool; `delay_ms?` int |
| `DuplexAgentSnapshot` | `reply_id?` string \| null; `state` string (`idle`, `pending`, `speaking`, `interrupted`, `completed`, `partial`, `failed`); `heard_text` string; `basis` string |

| any other `type` | `DuplexUnknownEvent` | Python, TypeScript: `type` `"unknown"`, the wire type in `wire_type`; Go: `Type` holds the wire type; the raw decoded map (see Language differences) |

The union of all event types, `DuplexUnknownEvent` included, is `DuplexEvent`. `session.started` is always the first event.

### Errors

- **Refused handshake**: the class for its status, the same as on every endpoint ([Status errors](../responses/status-errors.md)). 401 `AuthenticationError`, 402 `PaymentRequiredError`, 403 `PermissionDeniedError`, 429 `RateLimitError` with the `Retry-After` wait; these are the target names, and Language differences gives the names in use.
- **Server `error` event, `recoverable: true`**: yielded as a `DuplexErrorEvent`. The session goes on.
- **Server `error` event, `recoverable: false`**: not yielded. The SDK sends nothing more, also when the audio source has already ended: no audio, no fill, and the senders raise as when the session is not open. It waits at most **5 s** for the server's close, the same in all three SDKs. Events that arrive in that time are delivered. Then it raises `DuplexError` with the event's `code`, `message` and `recoverable` and the close code, whatever that code is (1000 included). If the 5 s run out, the SDK drops the connection and the close code is none.
- **Close with any code but 1000**: `DuplexError` with `close_code`. `code`, `message` and `recoverable` come only from a fatal (`recoverable: false`) `error` event received before the close. A recoverable `error` event is never the cause. Without a fatal event, `code` and `recoverable` are none, and `message` is the close reason or "the connection closed unexpectedly (code N)".
- **Connection lost** (no close frame, 1006): each SDK's lost-connection error (Language differences). A fatal `error` event received before still gives `DuplexError`.
- **A known event whose fields do not decode**: `DuplexError` (code none, close code none), as far as the language checks fields (Language differences).

`DuplexError` has `code` (the server's string code), `message`, `recoverable`, `close_code` and `session_id` (from `session.started`; none before it).

| Close code | Guide's meaning | SDK result |
| --- | --- | --- |
| 1000 | normal closure | normal end, no error; but `DuplexError` after a fatal `error` event, and before `session.started` |
| 1002, 4400 | protocol or message error | `DuplexError` |
| 1009 | message too large | `DuplexError` |
| 1012 | server restarting | `DuplexError` |
| 4002 | key spend limit reached mid-session | `DuplexError` |
| 4408 | startup or idle timeout | `DuplexError` |
| 4409 | client not reading fast enough | `DuplexError` |
| 4413 | session limit (30 min) reached | `DuplexError` |
| 4429 | server busy | `DuplexError` |
| 4500 | internal or ASR failure | `DuplexError` |
| any other code | | `DuplexError` |
| none: connection dropped (1006) | | lost-connection error |

### How a session ends

- **The audio source ends**: that is the end of the call. The SDK sends close 1000 and delivers the events that arrive before the server's close. The iteration then ends without an error, unless the server's close code says otherwise (table above). If the server's close has not arrived within **5 s** (the close frame's write included), the SDK drops the connection, and the end is still normal.
- **Close**: ends the session now. Events not yet read are dropped, a pending read ends without an error, and the SDK sends close 1000 and waits at most **1 s** for the server's close (the close frame's write included), then drops the connection. Close is safe to call more than once, concurrently, and after the end.
- **Farewell**: follow the guide ("Finish after the farewell"): read until that reply's `reply.done` and let your playback drain before you end the source or close. Close drops frames not yet read, so closing right at `reply.done` can lose audio still queued in the SDK. With silence fill on, a source that just waits keeps the session alive meanwhile.
- **Leaving the loop early** closes only where the language does it. TypeScript: leaving `for await` calls `return()`, which closes. Python: leaving a `with` / `async with` block closes; a bare `break` without it does not (the stream stays open until it is closed or garbage collected). Go: `break` closes nothing; use `defer stream.Close()`.
- **Cancellation or deadline** ends the session at every stage: before connect, during the handshake, while waiting for `session.started`, on the first write, mid-stream. It ends the session with that language's cancellation result. After a normal end, it changes nothing.
- **The source**: whenever the session ends, the SDK stops reading the audio source and tells it to stop once, as its realtime speech-to-text client does.

### Not in the SDK

Microphones, speakers, playback buffers, resampling and codec conversion. LLM calls, tools, and conversation history: the README shows the `heard_text` rule. Splitting long text, re-chunking audio into 20 ms frames, holding or dropping early audio. Sending `reply.cancel` on `turn.resumed`, which is the application's choice. Reconnect, resume and retries on 429, 4429 or 1012: a reconnect is a new session. Browser use: keys stay on the backend, so TypeScript is Node only. Model selection.

### Known limits

- Python, sync: the events are read on the caller's thread. A server close that arrives after the 5 s wait, while the caller is not reading, is still reported, because the transport does not stamp arrival times. Events and a close that arrive within the wait are never lost.
- Python, async: `aclose()` may exceed its 1 s bound by up to 1 s when the async audio source's own cleanup is slow.
- Python, sync: with `WebSocketOptions(queue_size=...)` above 256, a caller who is still not reading when the 5 s wait after the end of the source runs out gets at most 256 of the events queued meanwhile; the rest of the queue and the server's close are dropped, and the session ends as if the server had not answered the close. The default `queue_size` (256) never holds more than the SDK reads. Keep reading, or keep the default.
- Python, async: when a session ends before `session.started` (`aclose()`, a refused handshake, the 30 s bound), an async generator source that has already yielded is closed without a time bound, so `aclose()` or the error waits until its cleanup finishes. A source that has not yet yielded closes at once. Pass a source that has not been started, or one whose cleanup ends promptly.
- Go: the 5 s bound after the audio source ends starts when the SDK sees the source end.

## Language differences

| | Python | TypeScript | Go |
| --- | --- | --- | --- |
| Entry point | `client.duplex.converse(audio_stream, *, audio, voice=None, language=None, keyterms=None, turns=None, own_speech=None, backchannel=None, playback=None, session_ending=None, silence_fill=True, ws_options=None)` on `FishAudio` and `AsyncFishAudio` | `client.duplex.converse(request, audioStream, requestOptions?)` | `client.Duplex.Converse(ctx, audio, params, opts)` |
| Resource class | `DuplexClient`, `AsyncDuplexClient` | `DuplexClient` | `*DuplexService` |
| Returns | `DuplexStream`, `AsyncDuplexStream`; the connection opens on the first iteration | `DuplexStream` at once; connecting starts at once, errors arrive through iteration | `(*DuplexStream, error)` once `session.started` has arrived; a refusal or a startup `DuplexError` is returned here |
| Audio source | `Iterable[bytes]` read on a background thread; `AsyncIterable[bytes]` read in a task | `Iterable` or `AsyncIterable` of `ArrayBufferView \| ArrayBuffer` | `<-chan []byte`; close it to end; select on `Done()` next to each send. `Done() <-chan struct{}` is closed once the session has ended, for any reason, and the SDK has stopped reading the channel; from then on nothing reads it, and events received before the end may still wait for `Next` |
| Settings | keyword arguments; nested pydantic models `DuplexAudioConfig`, `DuplexVoice`, `DuplexTurns`, `DuplexBackchannel`, `DuplexPlayback` (extra fields forbidden); literals `DuplexEncoding`, `DuplexSampleRate`, `DuplexLanguage`, `DuplexOwnSpeech`, `DuplexEagerness`, checked by pydantic as the STT settings are | `DuplexRequest` with the same nested types, wire names in snake_case; the same five names as closed string or number unions | `*DuplexParams` with `Audio DuplexAudioConfig`, `Voice *DuplexVoice`, `Language string`, `Keyterms []string`, `Turns *DuplexTurns`, `OwnSpeech DuplexOwnSpeech`, `Backchannel *DuplexBackchannel`, `Playback *DuplexPlayback`, `SessionEnding bool`; `DuplexEncoding` constants `DuplexEncodingPCMS16LE`, `DuplexEncodingMulaw`; `DuplexOwnSpeech` constants `DuplexOwnSpeechNatural`, `DuplexOwnSpeechQuiet`; `DuplexEagerness` constants `DuplexEagernessDefault`, `DuplexEagernessLow` |
| Left out | `None` | `undefined` | the zero value: nothing is lost, because every zero value is the API default or not a valid value; `Transcription` is a pointer, `nil` when left out, so that `false` can be sent |
| Missing `encoding` or `sample_rate` | `TypeError` or pydantic `ValidationError` at the call | the stream fails with `DuplexError` before connecting | `Converse` returns an error before dialling; `params == nil` too |
| Silence fill off | `silence_fill=False` | `silenceFill: false` in `DuplexRequestOptions`, which extends the shared request options; the shared type gets no Duplex field | `DuplexParams.DisableSilenceFill bool`, not a wire field; the shared `WebSocketOptions` gets no Duplex field |
| Connection options | `ws_options: WebSocketOptions` | `requestOptions`: `abortSignal`, `timeoutInSeconds` (connect and handshake, default 30), `headers` | `opts *WebSocketOptions` |
| Reply text | `reply_text(reply_id, text, *, for_=None, flush=False, last=False)` | `replyText(replyId, text, options?: DuplexReplyTextOptions)` with `for`, `flush`, `last` | `ReplyText(replyID, text string, opts *DuplexReplyTextOptions) error` with `For string`, `Flush`, `Last bool` |
| Replace keyterms | `set_keyterms(keyterms: Sequence[str])`, async as a coroutine | `setKeyterms(keyterms: string[]): Promise<void>` | `SetKeyterms(ctx context.Context, keyterms []string) error`. A nil slice also clears. The context can cancel the wait for the writer to accept the frame. |
| Other senders | `cancel_reply(reply_id)`, `pause_listening()`, `resume_listening()`; async: the same as coroutines | `cancelReply(replyId)`, `pauseListening()`, `resumeListening()`, each `Promise<void>`, resolved once handed to the connection | `CancelReply(replyID string) error`, `PauseListening() error`, `ResumeListening() error` |
| Close | `close()`; async `aclose()`; leaving `with` / `async with` (a bare `break` does not close) | `close(): Promise<void>`; leaving `for await` | `Close() error`; `defer stream.Close()` (a `break` does not close) |
| Reading | `for event in stream`; async `async for` | `for await (const event of stream)` | `for stream.Next() { stream.Event() }`, then `stream.Err()` |
| Event field names | wire names | wire names (snake_case) | CamelCase with Go initialisms: `eager_id` → `EagerID`, `lead_ms` → `LeadMS`, `in_s` → `InS`, `max_session_s` → `MaxSessionS`, `ack_in_t` → `AckInT`, `data` → `Data []byte` |
| Event types | pydantic models; `type` a `Literal`; `DuplexEvent` a `Union` | interfaces with a literal `type`; `DuplexEvent` a union; listed string values as `"a" \| "b" \| (string & {})` | structs; `DuplexEvent` an interface with `EventType() string` (the wire type) |
| Unknown event | `DuplexUnknownEvent`: `type: Literal["unknown"]`, `wire_type: str`, `raw: dict[str, Any]` (the whole map). The `type` is the literal `"unknown"`, not the wire type: a `type` of any string would match every `event.type` check and stop the known types from narrowing | `DuplexUnknownEvent`: `type: "unknown"`, `wire_type: string`, `raw: Record<string, unknown>`, for the same reason with `switch (event.type)` | `*DuplexUnknownEvent`: `Type string`, `Raw map[string]any`; `EventType()` returns `Type` |
| A field left out or null | `None` | left out: absent; null: `null` | a pointer only where the zero value is a real value: `AckInT *bool`, `NoiseCancellation.On *bool`, `NoiseCancellation.DelayMS *int`, `LeadMS *int`, `AudioStartMS *int`, `AudioEndMS *int`, `Transcription *bool`. Elsewhere the zero value means left out or null, so `Text` is empty when transcription is off |
| Unknown fields | kept on the model (`extra="allow"`, in `model_extra`) | present on the object at runtime, not in the type | dropped |
| Field checks on known events | pydantic: wrong type or missing required field → `DuplexError` | none at runtime | msgpack: wrong type → `*DuplexError`; a missing field keeps its zero value |
| `DuplexError` | `DuplexError(WebSocketError)`: `code`, `message`, `recoverable`, `close_code`, `session_id` (each `Optional`), and the handshake's trace id as on `ASRRealtimeError` | `DuplexError extends FishAudioError`: `code?`, `message`, `recoverable?`, `closeCode?`, `sessionId?`, `rawResponse`, `cause` | `*DuplexError`: `Code string`, `Message string`, `Recoverable *bool`, `CloseCode int` (0: none), `SessionID string`; implements `FishAudioError` |
| Status classes in use | `AuthenticationError`, `PaymentRequiredError`, `PermissionDeniedError`, `RateLimitError` (`retry_after`) | `UnauthorizedError`, `PaymentRequiredError`, `ForbiddenError`, `RateLimitError` (`retryAfter`) | `*AuthenticationError`, `*PaymentRequiredError`, `*PermissionDeniedError`, `*RateLimitError` (`RetryAfter`) |
| Cannot connect | `APIConnectionError` (`APITimeoutError`) | `DuplexError` with `cause`, no close code | `*WebSocketError` whose `Err` is an `*APIConnectionError` |
| Connection lost | `WebSocketConnectionError` | `DuplexError` with `closeCode` 1006 and `cause` | `*WebSocketError` |
| Cancellation | sync: `close()` from any thread ends the loop without an error; async: cancelling the reading task raises `CancelledError` there and closes | `abortSignal`: iteration throws the signal's reason | `ctx`: the error matches `ctx.Err()` and `context.Cause(ctx)` with `errors.Is` |
| Handshake headers | `stream.headers` | `stream.rawResponse` | `stream.Header` |

`for_` follows PEP 8 for a name that is a keyword; the wire field is `for`. Concurrent reads are refused in Python (`ValueError`, as for a generator) and are not supported in TypeScript or Go.

## Verification

The SDK tests check the keyterms sent to a fake server at startup and during updates. Server-side normalization, deduplication, limits and rejection of invalid terms are outside their coverage. Python's `test_keyterms_rejects_a_single_string` checks the sequence argument. Go's `TestDuplex_SetKeytermsDeadlineWhileWaitingForWriter` checks cancellation while the writer is busy.

The fixtures are the AsyncAPI examples and frames from a live session of 2026-12-14. Names: Python `tests/unit/test_duplex.py`, each test a method of both `TestSyncDuplex` and `TestAsyncDuplex`. TypeScript `tests/duplex.test.ts`, `it("…")` with the same words as a sentence. Go `duplex_test.go`, `TestDuplex_` plus the words in CamelCase. Q1–Q8 are the "stream and connection code" questions every stream must answer.

| Test (Python name) | Checks | Q |
| --- | --- | --- |
| `test_session_start_is_the_first_frame_with_only_given_fields` | first frame; exact map including keyterms when set; nested object with nothing to send left out; no `model` header, an extra `model` header dropped | |
| `test_session_start_omits_empty_keyterms` | empty or absent keyterms omitted (TypeScript and Go cover this in the first test above) | |
| `test_set_keyterms_replaces_and_clears` | replacement and explicit empty array in order, including Go's nil slice and a cancelled update | |
| `test_session_start_sends_transcription_and_eagerness` | `transcription: false`, `eagerness: "low"`, `eager: true` sent together; `transcription` left out sends no key (Go: `nil`; `Bool(true)` sends `true`) | |
| `test_missing_audio_format_is_refused_before_connecting` | encoding, sample rate | 7 |
| `test_listed_values_are_checked_only_in_python` | Python: a value outside a literal refused at the call; TypeScript, Go: sent as given (including `eagerness: "medium"` and `mulaw` at 16000) | 7 |
| `test_no_audio_before_session_started` | the source is not read before it | 3 |
| `test_session_started_timeout` | 30 s bound, `DuplexError`, nothing left running | 3, 8 |
| `test_close_before_session_started_is_an_error` | server close 1000 and 4400 before it → `DuplexError` with the close code; caller close or cancel before it → no `DuplexError` | 3 |
| `test_audio_is_bin_one_map_per_chunk` | `bin`, chunk not split, empty chunk skipped | |
| `test_for_only_on_the_first_frame_of_a_reply_id` | same `for` on later frames dropped; a different `for`, or one where the first frame had none, raises `DuplexError` and sends nothing; a locally refused first frame does not count | 7 |
| `test_flush_and_last_only_when_true` | | |
| `test_oversize_reply_text_is_refused_and_the_session_goes_on` | limit from `session.started`, default 4,096 | 7 |
| `test_oversize_audio_chunk_ends_the_session` | `DuplexError`, close 1000, source stopped | 5, 7 |
| `test_senders_raise_when_the_session_is_not_open` | before start, after end | |
| `test_every_server_event_decodes_into_its_type` | all 17 types, every field | |
| `test_audio_only_turn_events_decode` | AsyncAPI eager and committed examples, backchannel and speech start, null transcripts and caller audio offsets | |
| `test_omitted_and_null_fields_are_none` | null `text`, `lead_ms`, `approved_eager_id`, `language`, `reason`, `by`, `audio_start_ms`, `audio_end_ms`, `agent.reply_id`, `lane`, limits | 6 |
| `test_unknown_event_type_is_yielded_as_unknown` | wire type and whole map kept, in order among known events; Python, TypeScript: `type` is `"unknown"` and the wire type is in `wire_type`; TypeScript: `switch (event.type)` still narrows known types (type-level check) | 6 |
| `test_text_and_non_map_frames_are_skipped` | text frame, non-map bytes, map without a string `type` | |
| `test_unknown_fields` | Python kept, TypeScript present, Go dropped | 6 |
| `test_malformed_known_event` | per language (Language differences) | 7 |
| `test_recoverable_error_is_yielded` | `invalid_message` | |
| `test_fatal_error_then_close_gives_duplex_error` | `invalid_session_start` + 4400; mid-session; events within the 5 s delivered; fatal event then close 1000 still `DuplexError`; no close within 5 s → dropped, close code none | 1, 8 |
| `test_recoverable_error_before_close_is_not_the_cause` | recoverable `invalid_message`, then close 4002 → `DuplexError` with close code 4002, `code` and `recoverable` none | |
| `test_close_codes` | 1000 normal; each code of the table → `DuplexError.close_code` | |
| `test_connection_lost` | the language's lost-connection error | |
| `test_refused_handshake_uses_status_classes` | 401, 402, 403, 429 with `Retry-After` | |
| `test_end_of_source_closes_normally` | close 1000 sent, later events delivered, no error; no server close within 5 s → dropped, still normal | 1, 2 |
| `test_close_drops_unread_events` | pending read ends without error; returns within 1 s when the server never answers the close | 1, 2, 4 |
| `test_leaving_the_loop_closes` | TypeScript: `break` out of `for await` closes; Python: leaving `with` / `async with` closes; Go: `defer stream.Close()` after `break` closes, and `Done()` is closed | 2, 8 |
| `test_close_concurrently_and_twice` | from another thread or task or goroutine, with senders running | 4 |
| `test_close_returns_when_the_server_stops_reading` | blocked on `session.start`, on audio, on the close frame | 1 |
| `test_cancel_at_each_stage` | before connect, handshake, waiting for `session.started`, first write, mid-stream, after a normal end | 3 |
| `test_source_that_fails_never_ends_or_blocks` | its error ends the session; stopped exactly once; never-ending source stopped on close | 5 |
| `test_silence_fill_after_200_ms_lag` | frame sizes 20–100 ms, zero bytes (`pcm_s16le`), `0xFF` (`mulaw`), negotiated rate | |
| `test_silence_fill_off` | no frame | |
| `test_silence_fill_suspended_while_paused_and_rebased_on_resume` | no fill while paused; caller audio still forwarded while paused; new baseline only on a paused-to-listening change, not on a resume while listening | |
| `test_nothing_left_running` | sender, fill timer and reader gone after each end above | 8 |

**Live test, one per SDK.** Python: `tests/integration/test_duplex_integration.py::test_duplex_round_trip`, in the integration suite (needs `FISH_API_KEY`). TypeScript: `tests/duplex.live.test.ts`. Go: `TestDuplex_Live` in `duplex_live_test.go`. TypeScript and Go run it only when `FISH_LIVE_TESTS=1` and `FISH_API_KEY` are set. The test:

- opens `pcm_s16le` 16000 with `own_speech: "quiet"` and silence fill on, from a source that waits;
- checks `session.started` (`session_id` set, `limits.max_message_bytes` 131072, `audio.output_sample_rate` 16000);
- sends `reply_text("r1", "Hello there. ")` and `reply_text("r1", "", last=True)` with no turn and no `for`;
- expects `reply.started`, at least one `audio` event with data, and `reply.done` with `status` `completed` and `heard_text` `"Hello there. "`;
- ends the source and expects a normal end.

It takes about 5 s of session time, under $0.002.
