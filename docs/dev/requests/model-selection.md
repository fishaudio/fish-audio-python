# Model selection

## Rule

The model goes in the `model` header of the HTTP request or the WebSocket handshake.

| Call | When the caller names no model |
| --- | --- |
| Text to speech, HTTP and realtime | the SDK sends `s3-pro` |
| Speech to text, file | the SDK sends no `model` header, and the API chooses |
| Speech to text, realtime | the SDK sends `transcribe-stream-2` |
| Duplex API Converse | the caller cannot name one: the path selects `live-3`, and the SDK sends no `model` header ([Duplex API Converse](../realtime/duplex-converse.md)) |

- The SDK does not refuse or change a model name it does not know, so a new model works without an SDK update.
- On a WebSocket handshake, a `model` among the caller's extra headers is ignored, in any casing. The call's own model is sent, once.
- The API does not refuse an unknown realtime speech-to-text model: it serves the session with `transcribe-stream-1`. The SDK therefore compares the model it asked for with `config.model` of `session_started` and warns when they differ; the session continues. `transcribe-1-pro-realtime`, an earlier name of `transcribe-stream-1`, gives no warning when that model serves it. A session refused before `session_started`, for example because `transcribe-stream-1` does not take one of its options, gives the server's error and no warning.

A default is changed in all three SDKs together. This page does not cover a `model` header that the caller adds to an HTTP request.

## Language differences

| | Python | TypeScript | Go |
| --- | --- | --- | --- |
| Text to speech | `model=` | the `backend` argument | `Model` in the params, then in `Config` |
| Speech to text | `model=` | `model` in the request | `Model` in the params |
| Warning | `UserWarning` | `process.emitWarning`, code `FISH_AUDIO_OTHER_MODEL_SERVED` | `slog.Warn` |
| How often | Python's warning filters decide | once per pair of names; after 100 pairs the SDK forgets them and starts again | once per session |

In Python, a program that turns warnings into errors ends the session with that error.

## Verification

The tests use a fake server. That the API serves an unknown name with `transcribe-stream-1` is in the [realtime speech-to-text reference](https://docs.fish.audio/api-reference/endpoint/websocket/asr-realtime).

| | Python (`tests/unit/`) | TypeScript (`tests/`) | Go |
| --- | --- | --- | --- |
| Text-to-speech default | `test_tts.py`: `test_stream_basic`; `test_websocket_headers.py`: `test_the_default_handshake_headers` | `tts-models.test.ts`: "convert defaults to s3-pro", "convertRealtime defaults to s3-pro" | `tts_test.go`: `TestTTSService_Stream_DefaultModel`, `TestTTSService_StreamWebSocket_DefaultModel` |
| File: no header | `test_asr.py`: `test_no_model_header_by_default` | `stt-model.test.ts`: "sends no model header by default" | `asr_test.go`: `TestASRService_Transcribe_Model` |
| Realtime default | `test_asr_realtime.py`: `test_the_default_model_is_stream_2` | `stt-realtime-model.test.ts`: "defaults to transcribe-stream-2" | `asr_realtime_test.go`: `TestASRRealtime_DefaultModelIsStream2` |
| Unknown name sent: text to speech | HTTP: `test_tts.py`: `test_convert_unknown_model_passed_through_to_header`; realtime not covered | not covered | not covered |
| Unknown name sent: file | not covered | not covered | `asr_test.go`: `TestASRService_Transcribe_Model`, case "custom model string" |
| Unknown name sent: realtime speech to text, with the warning | `test_asr_realtime.py`: `test_a_misspelled_model_warns_once_at_the_callers_line` | `stt-realtime-model.test.ts`: "warns when a misspelled model is served by transcribe-stream-1, once per pair of names" | `asr_realtime_test.go`: `TestASRRealtime_WarnsWhenServedByAnotherModel` |
| Extra `model` header ignored | `test_websocket_headers.py`: `test_model_is_the_methods_argument_whatever_the_additional_headers_say` | `ws-headers.test.ts`: "a call's Authorization replaces the SDK's, once; the client's Authorization and any model do not, and their suppliers are not called" | `ws_handshake_header_test.go`: `TestWebSocketOptionsHeader_OnBothHandshakes` |
