<!-- Path in each SDK repository: docs/dev/realtime/duplex-converse.md. Add it to the `realtime/` row of docs/dev/README.md. -->
# Duplex API Converse

`wss://api.fish.audio/v1/duplex/converse` is one WebSocket per call. The caller's backend streams the caller's audio, gets turn events, sends its own LLM's reply text, and gets the agent's speech back on the same socket. The source of the protocol is the AsyncAPI file [`api-reference/duplex-api-asyncapi.yml`](https://github.com/fishaudio/docs/blob/main/api-reference/duplex-api-asyncapi.yml) and the [Duplex API guide](https://docs.fish.audio/features/duplex-api). The SDK is a faithful client of that protocol: it closes the pitfalls the guide warns about in code and adds no conversation logic.

## Rule

### Opening a session

One call opens the session and returns one stream object: iterate it for server events, call its methods to send. Every `session.start` field is a parameter of that call, in the wire shape. A field the caller leaves out is not sent, and a nested object with nothing to send is not sent either, so the server applies its own default. The SDK never adds a field of its own to `session.start`.

| `session.start` field | Type | Required | Default |
| --- | --- | --- | --- |
| `audio.encoding` | `"pcm_s16le"` or `"mulaw"` | yes | none |
| `audio.sample_rate` | 8000, 16000, 24000, 44100 or 48000 | yes | none |
| `audio.output_sample_rate` | the same rates | no | server: `sample_rate` |
| `audio.noise_cancellation` | bool | no | server: false |
| `voice.reference_id` | string | yes, when `voice` is given | server's default voice |
| `language` | `en zh ja es pt fr de ko` | no | server: `en` |
| `turns.eager`, `turns.backchannel`, `turns.interim`, `turns.speech_started` | bool | no | server: false |
| `own_speech` | `"natural"` or `"quiet"` | no | server: `natural` |
| `backchannel.strength` | int, 1 to 10 | no | server default |
| `playback.delay_ms` | int, 0 to 2000 | no | server: 0 |
| `session_ending` | bool | no | server: false |

A missing `audio.encoding` or `audio.sample_rate` is refused before connecting. Other values are not checked against the lists above; the server refuses what it does not take.

Besides the protocol fields, the call takes the audio source, the silence-fill switch (on by default, see below) and the language's usual connection options. There is no model parameter: the path selects `live-3`, and the SDK sends no `model` header. A `model` among the caller's extra handshake headers is dropped, as on every WebSocket handshake.

### Sending

| Sender | Wire message | Arguments |
| --- | --- | --- |
| reply text | `reply.text` | `reply_id`, `text`; optional `for`, `flush`, `last` |
| cancel reply | `reply.cancel` | `reply_id` |
| pause listening | `listen.pause` | none |
| resume listening | `listen.resume` | none |
| close | WebSocket close 1000 | none |

`flush` and `last` are sent only when true; `for` only when given. Senders may be called from any thread, task or goroutine. Each one hands its frame to the connection in call order with the audio frames, never interleaved inside one frame. A sender called before `session.started` or after the session has ended, or whose write fails, raises `DuplexError` ("the duplex session is not open"), and nothing is sent. The stream's iteration then reports what ended the session.

### What the SDK does itself

1. **Start.** Right after the handshake, before anything else, the SDK sends `session.start` as the first frame. It does not read the audio source until `session.started` has arrived, so no audio is ever sent before it, and the SDK buffers none: early audio stays in the caller's source. If `session.started` has not arrived 30 s after `session.start` was sent, the SDK closes the connection and raises `DuplexError` (code none, close code none).
2. **Framing.** Every frame is one binary WebSocket frame holding one MessagePack map. Audio is MessagePack `bin`, one map `{type: "audio", data}` per chunk the source yields, never split or merged. An empty chunk is skipped.
3. **`for` once.** The SDK remembers, for the session, each `reply_id` whose first frame it has handed to the connection. On a later frame of that `reply_id`, it drops `for` without an error, so passing `for` on every chunk is safe. A frame refused locally does not count as the first.
4. **Local refusals.** The limits come from `session.started.limits`; when the server leaves one out, the SDK uses 4,096 for `max_text_bytes` and 131,072 for `max_message_bytes`.
   - Reply text whose UTF-8 length exceeds `max_text_bytes`: the sender raises `DuplexError`, nothing is sent, and the session goes on.
   - An audio chunk whose encoded frame exceeds `max_message_bytes`: the session ends with `DuplexError` (code none, close code none), after the SDK closes with 1000 and stops the source.
5. **Known fields only.** Each message is built field by field from the documented fields. There is no pass-through of extra fields on any message. The server rejects unknown keys: in `session.start` with an `error` event and close 4400, and in a later message with a recoverable `error` event (`invalid_message`).
6. **Silence fill**, on by default; the caller can turn it off. The caller's audio is the session clock: when it stops for 30 s, the server closes with 4408.
   - The fill is active after `session.started` while the source has not ended, the session is open and listening is not paused.
   - The SDK keeps a baseline, set when `session.started` arrives and again on each resume of listening, and counts the audio duration it has sent since then, caller and fill frames alike. Duration is bytes divided by the bytes per millisecond: `sample_rate × 2 / 1000` for `pcm_s16le`, `sample_rate / 1000` for `mulaw`. It uses the encoding and rate of `session.started.audio`, else the requested ones.
   - Every 20 ms it computes lag = time since baseline − audio sent since baseline. When lag exceeds 200 ms, it sends one silence frame of `min(100, max(20, 20 × floor((lag − 200) / 20)))` ms. Silence is zero bytes for `pcm_s16le` and `0xFF` bytes for `mulaw`.
   - The fill keeps the server's clock within about 200 ms of real time, whatever the source does. It never inserts silence while the source keeps up with real time.
   - Pausing listening stops the fill at once. Resuming sets a new baseline, so a pause is never filled afterwards.
7. **Events.** Server frames are read in order and yielded as typed events, `audio` included. A text frame, bytes that are not a MessagePack map, a map without a string `type`, and a `type` the SDK does not know are all skipped. Version 1 of the protocol only adds message types and fields. Events wait for a slow consumer in a buffer of 256. When the buffer is full, the SDK stops reading the socket, so the server sees the backpressure; a server that gives up closes with 4409.

### Server events

Every event has `seq` (int). A field marked `?` may be left out by the server, and `| null` means it may also be null; both read as "none" (see Language differences). The values listed for a string field are documentation only; another value passes through unchanged.

| Wire `type` | Event type | Fields |
| --- | --- | --- |
| `session.started` | `DuplexSessionStartedEvent` | `session_id` string; `limits` DuplexLimits; `text_rules` DuplexTextRules; `audio` DuplexStartedAudio; `noise_cancellation` DuplexNoiseCancellation |
| `audio` | `DuplexAudioEvent` | `data` bytes (PCM s16le mono at `output_sample_rate`) |
| `turn.eager` | `DuplexTurnEagerEvent` | `eager_id`, `turn_id`, `text` string; `language?` string \| null; `agent` DuplexAgentSnapshot |
| `turn.resumed` | `DuplexTurnResumedEvent` | `eager_id` string |
| `turn.committed` | `DuplexTurnCommittedEvent` | `turn_id`, `text` string; `language?` string \| null; `kind` string (`turn`, `aside`); `approved_eager_id?` string \| null; `lead_ms?` int \| null; `agent` DuplexAgentSnapshot |
| `turn.dropped` | `DuplexTurnDroppedEvent` | `turn_id` string; `reason` string (`nonuser`, `filler`, `backchannel`, `echo`, `no_commit`, `asr_lost`); `agent` DuplexAgentSnapshot |
| `turn.backchannel` | `DuplexTurnBackchannelEvent` | `text` string; `at_ms` int |
| `turn.interim` | `DuplexTurnInterimEvent` | `turn_id`, `text` string; `language?` string \| null |
| `turn.speech_started` | `DuplexTurnSpeechStartedEvent` | `turn_id` string; `at_ms` int |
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

The union of all event types is `DuplexEvent`. `session.started` is always the first event.

### Errors

- **Refused handshake**: the class for its status, the same as on every endpoint ([Status errors](../responses/status-errors.md)). 401 `AuthenticationError`, 402 `PaymentRequiredError`, 403 `PermissionDeniedError`, 429 `RateLimitError` with the `Retry-After` wait; these are the target names, and Language differences gives the names in use.
- **Server `error` event, `recoverable: true`**: yielded as a `DuplexErrorEvent`. The session goes on.
- **Server `error` event, `recoverable: false`**: not yielded. The SDK stops sending (audio and fill) and waits for the server's close, as long as its realtime speech-to-text client waits after a fatal error. Events that arrive before the close are still delivered. Then it raises `DuplexError` with the event's `code`, `message` and `recoverable` and the close code; the close code is none if the wait ran out.
- **Close with any code but 1000**: `DuplexError` with `close_code`. When the last server message before the close was an `error` event, `code`, `message` and `recoverable` come from it. Otherwise `code` and `recoverable` are none, and `message` is the close reason or "the connection closed unexpectedly (code N)".
- **Connection lost** (no close frame, 1006): each SDK's lost-connection error (Language differences). A fatal `error` event received before still gives `DuplexError`.
- **A known event whose fields do not decode**: `DuplexError` (code none, close code none), as far as the language checks fields (Language differences).

`DuplexError` has `code` (the server's string code), `message`, `recoverable`, `close_code` and `session_id` (from `session.started`; none before it).

| Close code | Guide's meaning | SDK result |
| --- | --- | --- |
| 1000 | normal closure | normal end, no error |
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

- **The audio source ends**: that is the end of the call. The SDK sends close 1000 and delivers the events that arrive before the server's close. The iteration then ends without an error, unless the server's close code says otherwise (table above). If the server does not answer within the bound of the SDK's realtime speech-to-text close, the SDK drops the connection, and the end is still normal. To let a farewell play, keep the source going until that reply's `reply.done` (with silence fill on, a source that just waits is enough), then end the source or close.
- **Close**: ends the session now. Events not yet read are dropped, a pending read ends without an error, and the SDK sends close 1000 with the bounded wait of its realtime speech-to-text client. Close is safe to call more than once, concurrently, and after the end.
- **Leaving the loop early** closes, as close does.
- **Cancellation or deadline** ends the session at every stage: before connect, during the handshake, while waiting for `session.started`, on the first write, mid-stream. It ends the session with that language's cancellation result. After a normal end, it changes nothing.
- **The source**: whenever the session ends, the SDK stops reading the audio source and tells it to stop once, as its realtime speech-to-text client does.

### Not in the SDK

Microphones, speakers, playback buffers, resampling and codec conversion. LLM calls, tools, and conversation history: the README shows the `heard_text` rule. Splitting long text, re-chunking audio into 20 ms frames, holding or dropping early audio. Sending `reply.cancel` on `turn.resumed`, which is the application's choice. Reconnect, resume and retries on 429, 4429 or 1012: a reconnect is a new session. Browser use: keys stay on the backend, so TypeScript is Node only. Model selection.

## Language differences

| | Python | TypeScript | Go |
| --- | --- | --- | --- |
| Entry point | `client.duplex.converse(audio_stream, *, audio, voice=None, language=None, turns=None, own_speech=None, backchannel=None, playback=None, session_ending=None, silence_fill=True, ws_options=None)` on `FishAudio` and `AsyncFishAudio` | `client.duplex.converse(request, audioStream, requestOptions?)` | `client.Duplex.Converse(ctx, audio, params, opts)` |
| Resource class | `DuplexClient`, `AsyncDuplexClient` | `DuplexClient` | `*DuplexService` |
| Returns | `DuplexStream`, `AsyncDuplexStream`; the connection opens on the first iteration | `DuplexStream` at once; connecting starts at once, errors arrive through iteration | `(*DuplexStream, error)` once `session.started` has arrived; a refusal or a startup `DuplexError` is returned here |
| Audio source | `Iterable[bytes]` read on a background thread; `AsyncIterable[bytes]` read in a task | `Iterable` or `AsyncIterable` of `ArrayBufferView \| ArrayBuffer` | `<-chan []byte`; close it to end; select on `Done()` next to each send |
| Settings | keyword arguments; nested pydantic models `DuplexAudioConfig`, `DuplexVoice`, `DuplexTurns`, `DuplexBackchannel`, `DuplexPlayback` (extra fields forbidden); literals `DuplexEncoding`, `DuplexSampleRate`, `DuplexLanguage`, `DuplexOwnSpeech`, checked by pydantic as the STT settings are | `DuplexRequest` with the same nested types, wire names in snake_case; the same four names as closed string or number unions | `*DuplexParams` with `Audio DuplexAudioConfig`, `Voice *DuplexVoice`, `Language string`, `Turns *DuplexTurns`, `OwnSpeech DuplexOwnSpeech`, `Backchannel *DuplexBackchannel`, `Playback *DuplexPlayback`, `SessionEnding bool`; `DuplexEncoding` constants `DuplexEncodingPCMS16LE`, `DuplexEncodingMulaw`; `DuplexOwnSpeech` constants `DuplexOwnSpeechNatural`, `DuplexOwnSpeechQuiet` |
| Left out | `None` | `undefined` | the zero value: nothing is lost, because every zero value is the API default or not a valid value |
| Missing `encoding` or `sample_rate` | `TypeError` or pydantic `ValidationError` at the call | the stream fails with `DuplexError` before connecting | `Converse` returns an error before dialling; `params == nil` too |
| Silence fill off | `silence_fill=False` | `silenceFill: false` in `DuplexRequestOptions`, which extends the shared request options; the shared type gets no Duplex field | `DuplexParams.DisableSilenceFill bool`, not a wire field; the shared `WebSocketOptions` gets no Duplex field |
| Connection options | `ws_options: WebSocketOptions` | `requestOptions`: `abortSignal`, `timeoutInSeconds` (connect and handshake, default 30), `headers` | `opts *WebSocketOptions` |
| Reply text | `reply_text(reply_id, text, *, for_=None, flush=False, last=False)` | `replyText(replyId, text, options?: DuplexReplyTextOptions)` with `for`, `flush`, `last` | `ReplyText(replyID, text string, opts *DuplexReplyTextOptions) error` with `For string`, `Flush`, `Last bool` |
| Other senders | `cancel_reply(reply_id)`, `pause_listening()`, `resume_listening()`; async: the same as coroutines | `cancelReply(replyId)`, `pauseListening()`, `resumeListening()`, each `Promise<void>`, resolved once handed to the connection | `CancelReply(replyID string) error`, `PauseListening() error`, `ResumeListening() error` |
| Close | `close()`; async `aclose()`; `with` / `async with` | `close(): Promise<void>`; leaving `for await` | `Close() error` |
| Reading | `for event in stream`; async `async for` | `for await (const event of stream)` | `for stream.Next() { stream.Event() }`, then `stream.Err()` |
| Event field names | wire names | wire names (snake_case) | CamelCase with Go initialisms: `eager_id` → `EagerID`, `lead_ms` → `LeadMS`, `in_s` → `InS`, `max_session_s` → `MaxSessionS`, `ack_in_t` → `AckInT`, `data` → `Data []byte` |
| Event types | pydantic models; `type` a `Literal`; `DuplexEvent` a `Union` | interfaces with a literal `type`; `DuplexEvent` a union; listed string values as `"a" \| "b" \| (string & {})` | structs; `DuplexEvent` an interface with `EventType() string` (the wire type) |
| A field left out or null | `None` | left out: absent; null: `null` | a pointer only where the zero value is a real value: `AckInT *bool`, `NoiseCancellation.On *bool`, `NoiseCancellation.DelayMS *int`, `LeadMS *int`, `AudioEndMS *int`; elsewhere the zero value means left out or null |
| Unknown fields | kept on the model (`extra="allow"`, in `model_extra`) | present on the object at runtime, not in the type | dropped |
| Field checks on known events | pydantic: wrong type or missing required field → `DuplexError` | none at runtime | msgpack: wrong type → `*DuplexError`; a missing field keeps its zero value |
| `DuplexError` | `DuplexError(WebSocketError)`: `code`, `message`, `recoverable`, `close_code`, `session_id` (each `Optional`), and the handshake's trace id as on `ASRRealtimeError` | `DuplexError extends FishAudioError`: `code?`, `message`, `recoverable?`, `closeCode?`, `sessionId?`, `rawResponse`, `cause` | `*DuplexError`: `Code string`, `Message string`, `Recoverable *bool`, `CloseCode int` (0: none), `SessionID string`; implements `FishAudioError` |
| Status classes in use | `AuthenticationError`, `PaymentRequiredError`, `PermissionError`, `RateLimitError` (`retry_after`) | `UnauthorizedError`, `PaymentRequiredError`, `ForbiddenError`, `TooManyRequestsError` (`retryAfter`) | `*AuthenticationError`, `*PaymentRequiredError`, `*PermissionError`, `*RateLimitError` (`RetryAfter`) |
| Cannot connect | `APIConnectionError` (`APITimeoutError`) | `DuplexError` with `cause`, no close code | `*WebSocketError` whose `Err` is an `*APIConnectionError` |
| Connection lost | `WebSocketConnectionError` | `DuplexError` with `closeCode` 1006 and `cause` | `*WebSocketError` |
| Cancellation | sync: `close()` from any thread ends the loop without an error; async: cancelling the reading task raises `CancelledError` there and closes | `abortSignal`: iteration throws the signal's reason | `ctx`: the error matches `ctx.Err()` and `context.Cause(ctx)` with `errors.Is` |
| Handshake headers | `stream.headers` | `stream.rawResponse` | `stream.Header` |

`for_` follows PEP 8 for a name that is a keyword; the wire field is `for`. Concurrent reads are refused in Python (`ValueError`, as for a generator) and are not supported in TypeScript or Go.

## Verification

Tests use a fake server. The fixtures are the AsyncAPI examples and frames from a live session of 2026-12-14. Names: Python `tests/unit/test_duplex.py`, each test a method of both `TestSyncDuplex` and `TestAsyncDuplex`. TypeScript `tests/duplex.test.ts`, `it("…")` with the same words as a sentence. Go `duplex_test.go`, `TestDuplex_` plus the words in CamelCase. Q1–Q8 are the "stream and connection code" questions every stream must answer.

| Test (Python name) | Checks | Q |
| --- | --- | --- |
| `test_session_start_is_the_first_frame_with_only_given_fields` | first frame; exact map; nested object with nothing to send left out; no `model` header, an extra `model` header dropped | |
| `test_missing_audio_format_is_refused_before_connecting` | encoding, sample rate | 7 |
| `test_no_audio_before_session_started` | the source is not read before it | 3 |
| `test_session_started_timeout` | 30 s bound, `DuplexError`, nothing left running | 3, 8 |
| `test_audio_is_bin_one_map_per_chunk` | `bin`, chunk not split, empty chunk skipped | |
| `test_for_only_on_the_first_frame_of_a_reply_id` | also after a locally refused first frame | |
| `test_flush_and_last_only_when_true` | | |
| `test_oversize_reply_text_is_refused_and_the_session_goes_on` | limit from `session.started`, default 4,096 | 7 |
| `test_oversize_audio_chunk_ends_the_session` | `DuplexError`, close 1000, source stopped | 5, 7 |
| `test_senders_raise_when_the_session_is_not_open` | before start, after end | |
| `test_every_server_event_decodes_into_its_type` | all 17 types, every field | |
| `test_omitted_and_null_fields_are_none` | `lead_ms`, `approved_eager_id`, `language`, `reason`, `by`, `audio_end_ms`, `agent.reply_id`, `lane`, limits | 6 |
| `test_unknown_types_and_text_frames_are_skipped` | unknown type, text frame, non-map | |
| `test_unknown_fields` | Python kept, TypeScript present, Go dropped | 6 |
| `test_malformed_known_event` | per language (Language differences) | 7 |
| `test_recoverable_error_is_yielded` | `invalid_message` | |
| `test_fatal_error_then_close_gives_duplex_error` | `invalid_session_start` + 4400; mid-session; events before the close delivered; wait runs out | |
| `test_close_codes` | 1000 normal; each code of the table → `DuplexError.close_code` | |
| `test_connection_lost` | the language's lost-connection error | |
| `test_refused_handshake_uses_status_classes` | 401, 402, 403, 429 with `Retry-After` | |
| `test_end_of_source_closes_normally` | close 1000 sent, later events delivered, no error | 2 |
| `test_close_drops_unread_events` | pending read ends without error | 2, 4 |
| `test_leaving_the_loop_closes` | | 2, 8 |
| `test_close_concurrently_and_twice` | from another thread or task or goroutine, with senders running | 4 |
| `test_close_returns_when_the_server_stops_reading` | blocked on `session.start`, on audio, on the close frame | 1 |
| `test_cancel_at_each_stage` | before connect, handshake, waiting for `session.started`, first write, mid-stream, after a normal end | 3 |
| `test_source_that_fails_never_ends_or_blocks` | its error ends the session; stopped exactly once; never-ending source stopped on close | 5 |
| `test_silence_fill_after_200_ms_lag` | frame sizes 20–100 ms, zero bytes (`pcm_s16le`), `0xFF` (`mulaw`), negotiated rate | |
| `test_silence_fill_off` | no frame | |
| `test_silence_fill_suspended_while_paused_and_rebased_on_resume` | | |
| `test_nothing_left_running` | sender, fill timer and reader gone after each end above | 8 |

**Live test, one per SDK.** Python: `tests/integration/test_duplex_integration.py::test_duplex_round_trip`, in the integration suite (needs `FISH_API_KEY`). TypeScript: `tests/duplex.live.test.ts`. Go: `TestDuplex_Live` in `duplex_live_test.go`. TypeScript and Go run it only when `FISH_LIVE_TESTS=1` and `FISH_API_KEY` are set. The test:

- opens `pcm_s16le` 16000 with `own_speech: "quiet"` and silence fill on, from a source that waits;
- checks `session.started` (`session_id` set, `limits.max_message_bytes` 131072, `audio.output_sample_rate` 16000);
- sends `reply_text("r1", "Hello there. ")` and `reply_text("r1", "", last=True)` with no turn and no `for`;
- expects `reply.started`, at least one `audio` event with data, and `reply.done` with `status` `completed` and `heard_text` `"Hello there. "`;
- ends the source and expects a normal end.

It takes about 5 s of session time, under $0.002.
