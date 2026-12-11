# Status errors

## Rule

An HTTP error status gives one error type, chosen by the status alone: the same for every endpoint and method, and the same when a WebSocket handshake is refused with that status. Errors on an open WebSocket connection are not covered here. Every type in the status rows is a `FishAudioError` (in Go, it implements the `FishAudioError` interface). A caller matches a type with `isinstance`, `instanceof` or Go's `errors.As`: a refused handshake may give a subclass (Python) or a wrapper (Go).

| Status | Target name | Python | TypeScript | Go |
| --- | --- | --- | --- | --- |
| 400 | `BadRequestError` | `BadRequestError` | `BadRequestError` | `*BadRequestError` |
| 401 | `AuthenticationError` | `AuthenticationError` | `UnauthorizedError` | `*AuthenticationError` |
| 402 | `PaymentRequiredError` | `PaymentRequiredError` | `PaymentRequiredError` | `*PaymentRequiredError` |
| 403 | `PermissionDeniedError` | `PermissionError` | `ForbiddenError` | `*PermissionError` |
| 404 | `NotFoundError` | `NotFoundError` | `NotFoundError` | `*NotFoundError` |
| 409 | `ConflictError` | `ConflictError` | `ConflictError` | `*ConflictError` |
| 422 | `UnprocessableEntityError` | `UnprocessableEntityError` | `UnprocessableEntityError` | `*ValidationError` |
| 425 | none: `APIError` | `APIError` | `TooEarlyError` | `*APIError` |
| 429 | `RateLimitError` | `RateLimitError` | `TooManyRequestsError` | `*RateLimitError` |
| 5xx | `ServerError` | `ServerError` | `ServerError` | `*ServerError` |
| Any other | `APIError` | `APIError` | `FishAudioError` | `*APIError` |
| HTTP call, no response: connection failed or lost | `APIConnectionError` | `APIConnectionError` | `FishAudioError` with no `statusCode`; `FishAudioConnectionError` from `client.agents`, `client.request()`, `client.user`, `voices.get` and `voices.search` | the `net/http` error, wrapped; from `client.Agents` and `Client.Request` it is a `FishAudioError` and also says, for a write whose request may have reached the API, that the API may have processed it |
| HTTP call, no response in time | `APITimeoutError`, an `APIConnectionError` | `APITimeoutError` | `FishAudioTimeoutError` | none: a wrapped `net.Error` whose `Timeout()` is true; from `client.Agents`, an error for which `errors.Is(err, context.DeadlineExceeded)` and `Timeout()` are true |

Go keeps the language's own errors for the last two rows. A new error type takes its target name in all three SDKs from the start. Where a name in use differs from the target, the target is added and the name in use stays as a deprecated alias until a major version. A change to this table is made in the three SDKs together.

The SDK itself sends a failed HTTP call again at most twice by default, after a wait:

| HTTP calls | Python | TypeScript | Go |
| --- | --- | --- | --- |
| Text to speech, speech to text, voice writes (create, update, delete) | never | on 408, 429 and 5xx, whatever the method | never |
| Voice and account reads (Python `voices.list`, `voices.get`, `account.*`; TypeScript `voices.search`, `voices.get`, `user.*`), `client.agents` reads, `client.request("GET")` | on 408, 429, 5xx and a lost connection, but not when the API asks for a wait of more than 60 s | as Python | voice and account reads: never; `client.Agents` reads and `client.Request("GET")`: as Python |
| `agents.calls.create` | as a read, with one `Idempotency-Key`, and also on a 409 with reason `idempotency_key_conflict` | as Python | as Python (`Agents.Calls.Create`) |
| Other writes, other `client.request()` methods | never | never | `client.Agents` writes and `client.Request` with a method other than GET: never |

The wait is the one the API asks for (the `Retry-After` header, else `retry_after` in the JSON body; in TypeScript also `X-RateLimit-Reset`), else a short backoff. When the API asks for more than 60 s, the call in the second and third rows fails at once and the error has the wait (`retry_after` in Python, `retryAfter` in TypeScript). A call with no response in time is not sent again. In TypeScript, a connect timeout of the calls on the shared core (`client.agents`, `client.request()`, `client.user`, `voices.get`, `voices.search`) counts as a lost connection.

## Language differences

| | Python | TypeScript | Go |
| --- | --- | --- | --- |
| Catch any status error | `APIError` | `FishAudioError` with a `statusCode`; there is no `APIError` | `errors.As(err, &apiErr)` with `*APIError` |
| Status | `status` | `statusCode` | `StatusCode` |

## Verification

| | Python (`tests/unit/`) | TypeScript (`tests/`) | Go |
| --- | --- | --- | --- |
| 400–404, 422, 429, 5xx, any other | `test_error_mapping.py`: `test_http_status_raises_its_class` | `http-errors.test.ts`: "%i is a %O with the API's reason", "keeps a text body in body, gives the status phrase, and another status as FishAudioError" | `errors_test.go`: `TestNewAPIError`; `errors_status_types_test.go`: `TestNewAPIError_OtherStatusesUnchanged` (400–599) |
| Refused handshake | `test_error_mapping.py`: `test_refused_handshake_raises_the_same_class` | `tts-realtime-errors.test.ts`: "maps %i to its class, exactly as realtime speech-to-text does" | `errors_status_types_test.go`: `TestStatusTypes_EveryPath` (400, 402); `error_header_test.go`: `TestStreamWebSocket_RefusedHandshake` (401) |
| 409 | `test_agents.py`: `test_a_dial_is_not_resent_after` | `agents.test.ts`: "does not dial again on another 409" | `errors_status_types_test.go`: `TestNewAPIError_OtherStatusesUnchanged`; `errors_status_types_test.go`: `TestConflictError_ExistingCalls`; `agent_api_test.go`: `TestAgents_ErrorFields` |
| 425 | not covered | `http-errors.test.ts`: "throws TooEarlyError for 425" | `errors_status_types_test.go`: `TestNewAPIError_OtherStatusesUnchanged` |
| Connection failed | `test_error_mapping.py`: `test_refused_http_connection` | `agents-fetch-failures.test.ts`: "is left out when the connection was refused"; `moved-calls.test.ts`: "sends again after a lost connection, and reports one as FishAudioConnectionError" (`client.user`, `voices.get`, `voices.search`); speech calls and voice writes not covered | `client_test.go`: `TestClient_DoRequest_NetworkError` (an error only); `agent_wire_test.go`: `TestAgents_ErrorsAreFishAudioErrors` |
| Timeout | `test_error_mapping.py`: `test_http_timeout` | `http-errors.test.ts`: "throws FishAudioTimeoutError on a timeout" | `client_timeout_test.go`: `TestWithHTTPClient_KeepsItsTimeout`; `agent_api_test.go`: `TestAgents_TimeoutIsPerAttemptAndNotSentAgain`; `agent_wire_test.go`: `TestAgents_ErrorsAreFishAudioErrors` |
| Sent again | `test_agents.py`: `test_a_read_is_resent_and_waits_as_told`, `test_a_write_is_sent_once`, `test_a_dial_keeps_its_key`; `test_moved_calls.py`: `test_a_moved_read_is_sent_again`, `test_a_moved_read_honours_max_retries`, `test_a_moved_read_is_not_sent_again_after` (a `Retry-After` over 60 s); `test_elevenlabs_guard.py`: `test_voice_and_account_reads_are_sent_again_twice_on_503` | `http-errors.test.ts`: "still retries 429 and 5xx twice by default" (503 only); `agents.test.ts`: "sends a read again after the wait the server asks for", "sends a write once on %s, also when the caller's options ask for retries", "dials with one idempotency key on every attempt, also while the first is in flight"; `moved-calls.test.ts`: "sends again after a lost connection, and reports one as FishAudioConnectionError", "takes the client's maxRetries (decision D2)", "fails at once when the API asks for a wait of more than 60 s", "waits for X-RateLimit-Reset, as before, up to 60 s" | `client_timeout_test.go`: `TestWithHTTPClient_KeepsItsTimeout` (one request); `agent_api_test.go`: `TestAgents_AReadIsSentAgainAfterTheWaitAsked`, `TestAgents_AWriteIsSentOnce`, `TestAgents_AWriteWithACallersKeyIsSentOnce`, `TestAgents_ADialKeepsOneKey`; `request_test.go`: `TestRequest` (`Client.Request`: GET sent again, POST once) |
| Speech calls and voice writes sent once | `test_elevenlabs_guard.py`: `test_speech_calls_and_writes_are_sent_once` | n/a | not covered |
