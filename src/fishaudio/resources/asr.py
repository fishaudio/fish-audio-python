"""ASR (Automatic Speech Recognition) namespace client."""

from collections.abc import AsyncIterable, Iterable, Mapping, Sequence
from typing import Any, Optional, Union

import httpx
from httpx_ws import aconnect_ws, connect_ws
from pydantic import TypeAdapter

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptions,
    RequestOptionsLike,
    WebSocketOptions,
)
from fishaudio.core._ws_utils import SyncSession
from fishaudio.core.client_wrapper import _handshake_headers, _MappedConnect
from fishaudio.core.models import json_object
from fishaudio.core.request_options import as_request_options
from fishaudio.core.websocket_options import httpx_ws_kwargs, warn_if_queue_size_set
from fishaudio.types import (
    ASRContext,
    ASRDiarizationMode,
    ASRDiarize,
    ASRRealtimeConfig,
    ASRRealtimeControl,
    ASRResponse,
    ASRResults,
    ASRSampleRate,
    ASRTextFormat,
    ASRTurnDetection,
    TurnDetectionMode,
)
from fishaudio.types.shared import (
    DEPRECATED_ASR_MODELS,
    _set_response_headers,
    warn_if_deprecated_model,
    warn_if_no_asr_model,
)

from .asr_realtime import REALTIME_PATH, ASRRealtimeStream, AsyncASRRealtimeStream


def _requested_model(
    model: Optional[str],
    options: Optional[RequestOptions],
) -> Optional[str]:
    """Return the model the request names: the argument, else a model header."""
    if model is not None:
        return model
    if options is None:
        return None
    for name, value in options.additional_headers.items():
        if name.lower() == "model":
            return value
    return None


def _asr_field(name: str, value: Any) -> Any:
    """An additional body field of a transcription: bytes or a binary file as
    binary, any other value as it is, such as a list of key terms."""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if callable(getattr(value, "read", None)):
        content = value.read()
        if not isinstance(content, (bytes, bytearray)):
            raise TypeError("a file must be opened in binary mode ('rb')")
        return bytes(content)
    return value


def _sent_model(
    model: Optional[str],
    options: Optional[RequestOptions],
    client_headers: httpx.Headers,
) -> Optional[str]:
    """Return the model header the request sends, as httpx will merge it.

    The method argument wins, then a model header in request_options, then a
    model header on the httpx client itself. Each one is skipped only when it
    is absent (None), so an empty value is sent as it is.
    """
    requested = _requested_model(model, options)
    if requested is not None:
        return requested
    return client_headers.get("model")


def _transcribe_options(
    *,
    tag_audio_events: Optional[bool],
    diarize: Optional[ASRDiarize],
    num_speakers: Optional[int],
    min_speakers: Optional[int],
    max_speakers: Optional[int],
    text_format: Optional[ASRTextFormat],
    verbatim: Optional[bool],
    keyterms: Optional[Sequence[str]],
) -> dict[str, Any]:
    """The Pro model fields of POST /v1/asr that the caller set.

    A field left as None is not sent, so the API applies its default. The API
    checks the values and the combinations (it ignores a field the model does
    not use), so they are sent as given.
    """
    if keyterms is not None and (
        isinstance(keyterms, (str, bytes, Mapping))
        or not isinstance(keyterms, Sequence)
    ):
        # list() would turn a string into one term per character and a dict
        # into its keys, and the API would accept either. The message leaves
        # the value out: a glossary can hold customer or product names.
        raise TypeError(
            "keyterms takes a list of terms, for example ['Fish Audio'], "
            f"not {type(keyterms).__name__}"
        )
    options: dict[str, Any] = {
        "tag_audio_events": tag_audio_events,
        "diarize": diarize,
        "num_speakers": num_speakers,
        "min_speakers": min_speakers,
        "max_speakers": max_speakers,
        "text_format": text_format,
        "verbatim": verbatim,
        # MessagePack sends a list as an array, which the API requires.
        "keyterms": list(keyterms) if keyterms is not None else None,
    }
    return {name: value for name, value in options.items() if value is not None}


# Check the direct arguments as the model fields would, so a typo or a wrong
# type fails before the connection opens.
_TEXT_FORMAT = TypeAdapter(ASRTextFormat)
_PRIMARY_SPEAKER = TypeAdapter(bool)
_VERBATIM = TypeAdapter(bool)
_DIARIZATION_MODE = TypeAdapter(ASRDiarizationMode)
_LANGUAGE_HINTS = TypeAdapter(list[str])


def _realtime_config(
    config: ASRRealtimeConfig,
    *,
    sample_rate: Optional[ASRSampleRate],
    turn_detection: Optional[TurnDetectionMode],
    eager: Optional[bool],
    drafts: Optional[bool],
    diarize: Optional[bool],
    terms: Optional[list[str]],
    text_format: Optional[ASRTextFormat] = None,
    primary_speaker: Optional[bool] = None,
    verbatim: Optional[bool] = None,
    diarization_mode: Optional[ASRDiarizationMode] = None,
    language_hints: Optional[list[str]] = None,
) -> ASRRealtimeConfig:
    """Apply direct parameters on top of config (they win when provided)."""
    config = config.model_copy(deep=True)
    if sample_rate is not None:
        config.sample_rate = sample_rate
    if turn_detection is not None or eager is not None:
        config.turn_detection = config.turn_detection or ASRTurnDetection()
        if turn_detection is not None:
            config.turn_detection.mode = turn_detection
        if eager is not None:
            config.turn_detection.eager = eager
    if any(
        v is not None
        for v in (
            drafts,
            diarize,
            text_format,
            primary_speaker,
            verbatim,
            diarization_mode,
        )
    ):
        config.results = config.results or ASRResults()
        if drafts is not None:
            config.results.drafts = drafts
        if diarize is not None:
            config.results.diarize = diarize
        if text_format is not None:
            config.results.text_format = _TEXT_FORMAT.validate_python(text_format)
        if primary_speaker is not None:
            config.results.primary_speaker = _PRIMARY_SPEAKER.validate_python(
                primary_speaker
            )
        if verbatim is not None:
            config.results.verbatim = _VERBATIM.validate_python(verbatim)
        if diarization_mode is not None:
            config.results.diarization_mode = _DIARIZATION_MODE.validate_python(
                diarization_mode
            )
    if language_hints is not None:
        config.language_hints = _LANGUAGE_HINTS.validate_python(language_hints)
    if terms is not None:
        config.context = config.context or ASRContext()
        config.context.terms = terms
    return config


class ASRClient:
    """Synchronous ASR operations."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def transcribe(
        self,
        *,
        audio: bytes,
        language: Optional[str] = OMIT,
        include_timestamps: bool = True,
        tag_audio_events: Optional[bool] = None,
        diarize: Optional[ASRDiarize] = None,
        num_speakers: Optional[int] = None,
        min_speakers: Optional[int] = None,
        max_speakers: Optional[int] = None,
        text_format: Optional[ASRTextFormat] = None,
        verbatim: Optional[bool] = None,
        keyterms: Optional[Sequence[str]] = None,
        model: Optional[str] = None,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> ASRResponse:
        """
        Transcribe audio to text.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        When the connection breaks or times out after the request may
        have reached the API, the ``APIConnectionError`` message ends
        with "The API may have transcribed the audio; sending it again
        is safe, but may bill it twice."

        Args:
            audio: Audio file bytes
            language: Language code (e.g., "en", "zh"). Auto-detected if not provided.
            include_timestamps: Whether to include timestamp information for segments
                (and speaker turns, on models that return them)
            tag_audio_events: Pro models. False removes emotion and vocal-event
                cues such as ``[laughter]`` from the text and speaker turns.
                Server default: True
            diarize: Pro models. False removes the ``<|speaker:N|>`` markers
                from the text and omits speaker turns. Server default: "auto"
            num_speakers: Pro models. Expected number of speakers, a
                best-effort hint. Not with min_speakers, max_speakers or
                diarize=False
            min_speakers: Pro models. Lower bound on the number of speakers
            max_speakers: Pro models. Upper bound on the number of speakers
            text_format: transcribe-2-pro. "written" (default) or "spoken"
                numbers, dates, times and amounts
            verbatim: transcribe-2-pro. False asks the model to leave out
                filler sounds, stutters and false starts. Server default: True
            keyterms: transcribe-2-pro. Up to 128 words or short phrases, such
                as names and products, to spell as listed. With keyterms, the
                API may not follow text_format="spoken" or verbatim=False
            model: ASR model, e.g. "transcribe-2-pro" (recommended). Sent as the
                ``model`` header and takes precedence over one in request_options.
                When the outgoing request carries no ``model`` header (from
                this argument, request_options, or headers set on a custom
                httpx client), it runs on the API's default model, transcribe-1.
                transcribe-1 is deprecated and will be retired on December 31,
                2026; after that date, the requests it serves, including those
                with no ``model`` header, are served by transcribe-2-pro.
                A request that carries no model, or an empty one, emits a
                FutureWarning; pass a model (this argument or a ``model``
                header) to silence it. A model that only an httpx request
                hook adds is not seen, so such a request still gets it.
                "transcribe-1" given as
                ``model``, or as a ``model`` header in request_options when
                ``model`` is not given, emits a FutureWarning; one set only
                in a custom httpx client's headers is not seen.
            request_options: Request-level overrides

        Returns:
            ASRResponse with transcription text, duration (in seconds), and segments,
            plus language, request ID and speaker turns when the API returns them

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")

            with open("audio.mp3", "rb") as f:
                audio_bytes = f.read()

            result = client.asr.transcribe(
                audio=audio_bytes, model="transcribe-2-pro"
            )
            print(result.text)
            for segment in result.segments:
                print(f"{segment.start}-{segment.end}: {segment.text}")

            # Plain transcript on transcribe-2-pro: no speaker markers, no cues
            plain = client.asr.transcribe(
                audio=audio_bytes,
                model="transcribe-2-pro",
                diarize=False,
                tag_audio_events=False,
            )
            print(plain.text)
            ```
        """
        options = as_request_options(request_options)
        requested = _requested_model(model, options)
        warn_if_deprecated_model(requested, DEPRECATED_ASR_MODELS)
        warn_if_no_asr_model(_sent_model(model, options, self._client.client.headers))

        # Build request payload
        payload = {
            "audio": audio,
            "ignore_timestamps": not include_timestamps,
            **({"language": language} if language is not OMIT else {}),
            **_transcribe_options(
                tag_audio_events=tag_audio_events,
                diarize=diarize,
                num_speakers=num_speakers,
                min_speakers=min_speakers,
                max_speakers=max_speakers,
                text_format=text_format,
                verbatim=verbatim,
                keyterms=keyterms,
            ),
        }

        # Make request
        response = self._client.send(
            "POST",
            "/v1/asr",
            msgpack=payload,
            msgpack_field=_asr_field,
            headers={"model": model} if model is not None else None,
            retry="never",
            request_options=options,
        )

        # Parse and return response
        result = ASRResponse.model_validate(json_object(response))
        _set_response_headers(result, response.headers)
        return result

    def stream_websocket(
        self,
        audio_stream: Iterable[Union[bytes, ASRRealtimeControl]],
        *,
        sample_rate: Optional[ASRSampleRate] = None,
        turn_detection: Optional[TurnDetectionMode] = None,
        eager: Optional[bool] = None,
        drafts: Optional[bool] = None,
        diarize: Optional[bool] = None,
        terms: Optional[list[str]] = None,
        text_format: Optional[ASRTextFormat] = None,
        primary_speaker: Optional[bool] = None,
        verbatim: Optional[bool] = None,
        diarization_mode: Optional[ASRDiarizationMode] = None,
        language_hints: Optional[list[str]] = None,
        config: ASRRealtimeConfig = ASRRealtimeConfig(),  # noqa: B008 - copied before use
        model: str = "transcribe-stream-2",
        ws_options: Optional[WebSocketOptions] = None,
    ) -> ASRRealtimeStream:
        """
        Stream audio and receive transcripts in real-time via WebSocket.

        Audio is divided into turns. Each turn ends with one committed event that
        holds its final transcript; with drafts=True you also get live draft events
        while the turn is open. The session ends with a session_done event once
        audio_stream is exhausted.

        By default the transcript text starts with a speaker tag, e.g.
        ``<|speaker:0|> Hello.``, and can contain sound tags such as ``[laughter]``.
        Pass diarize=False for text without speaker tags; sound tags are turned off
        with config=ASRRealtimeConfig(results=ASRResults(tag_audio_events=False)).

        Args:
            audio_stream: Iterator of raw audio chunks: 16-bit little-endian mono PCM,
                ideally 20-40 ms each, sent as you capture them. It can also yield
                control messages (e.g. ASRFinalizeEvent()), which are sent at that
                position in the audio
            sample_rate: Sample rate of the audio in Hz: 8000, 12000, 16000, 22050,
                24000, 32000, 44100 or 48000 (overrides config.sample_rate if provided)
            turn_detection: When a turn ends - "auto" (the server judges that the user
                has finished), "vad" (after a fixed silence) or "manual" (when you send
                finalize) (overrides config.turn_detection.mode if provided)
            eager: Send eager_end_of_turn events in auto mode
                (overrides config.turn_detection.eager if provided)
            drafts: Send live draft events (overrides config.results.drafts if provided)
            diarize: Speaker tags such as ``<|speaker:0|>`` in the transcript text. The
                server adds them by default; pass False for plain text
                (overrides config.results.diarize if provided)
            terms: Names, products and jargon to recognize
                (overrides config.context.terms if provided)
            text_format: ``transcribe-stream-2`` only. The style for numbers, amounts
                and times: "written" (digits and symbols, the server default) or
                "spoken" (words, the way they were said). ``transcribe-stream-1``
                refuses it with invalid_config. None keeps the value in config;
                the field is sent only when it ends up set
                (overrides config.results.text_format if provided)
            primary_speaker: ``transcribe-stream-2`` only. True transcribes the
                person speaking to your agent and leaves out other voices in the
                background (server default: False). ``transcribe-stream-1``
                refuses it with invalid_config. None keeps the value in config;
                the field is sent only when it ends up set
                (overrides config.results.primary_speaker if provided)
            verbatim: ``transcribe-stream-2`` only. False removes fillers
                ("um", "uh"), stutters, accidental repetitions and short false
                starts (server default: True). Set it when the session starts;
                changing it during the session has no effect on the output and
                may be rejected. ``transcribe-stream-1`` refuses it with
                invalid_config. None keeps the value in config; the field is
                sent only when it ends up set
                (overrides config.results.verbatim if provided)
            diarization_mode: ``transcribe-stream-2`` only. "standard" (the
                server default) or "pro" (enhanced separation of several
                speakers while diarize is on, an add-on of +$0.06 per session
                hour, billed from when it is active to the end of the session,
                even if you switch back or turn diarize off).
                ``transcribe-stream-1`` refuses it with invalid_config.
                None keeps the value in config; the field is sent only when it
                ends up set (overrides config.results.diarization_mode if provided)
            language_hints: ``transcribe-stream-2`` only. The language you expect
                in the session, as a language code such as ``["en"]``, so accented
                speech is transcribed in the right language. The server currently
                takes one language and refuses more with invalid_config.
                ``transcribe-stream-1`` ignores it without an error. None keeps
                the value in config; the field is sent only when it ends up set
                (overrides config.language_hints if provided)
            config: Session configuration (audio, turn detection, results, context)
            model: Realtime speech-to-text model: "transcribe-stream-2" (the
                default) or "transcribe-stream-1". Any other value gets a
                transcribe-stream-1 session, without an error from the API;
                the started event's ``config["model"]`` names the model that
                serves the session, and the SDK emits a UserWarning when the
                API did not know the name and another model serves the session
            ws_options: WebSocket connection options for configuring timeouts, message size limits, etc.
                See WebSocketOptions class for available parameters.

        Returns:
            ASRRealtimeStream: an iterator of typed events (check event.type), with
            methods to send control messages during the session: finalize(),
            agent_speaking(), add_context() and configure()

        Raises:
            ASRRealtimeError: If the server reports an error that ends the session, or
                closes the connection abnormally (see error_type and close_code)
            APIError: If the connection is refused, as the class for its status
                (e.g. AuthenticationError for 401)
            APIConnectionError: If the connection cannot be opened
                (APITimeoutError if it timed out)
            WebSocketConnectionError: If the connection is lost
            WebSocketError: If the server sends a text message where an event
                was expected (the connection is not lost)

        Example:
            ```python
            import wave

            from fishaudio import FishAudio

            client = FishAudio(api_key="...")

            def audio_chunks():
                with wave.open("speech.wav", "rb") as wav:  # 16-bit mono PCM
                    while chunk := wav.readframes(640):  # 40 ms at 16 kHz
                        yield chunk

            # Final transcript of each turn (diarize=False: no <|speaker:0|> tags)
            for event in client.asr.stream_websocket(
                audio_chunks(),
                model="transcribe-stream-2",
                sample_rate=16000,
                diarize=False,
            ):
                if event.type == "committed":
                    print(event.text)

            # Live captions: drafts while the turn is open, then the final text
            for event in client.asr.stream_websocket(
                audio_chunks(), model="transcribe-stream-2", drafts=True
            ):
                if event.type == "draft":
                    print("...", event.text)
                elif event.type == "committed":
                    print(event.text)

            # Voice agent: answer the user's turns, and tell the server while you speak.
            # microphone_chunks() is your own live audio source: an iterator of PCM
            # chunks like audio_chunks(), which, unlike a file, goes on while the agent
            # replies. When the audio ends, the session closes and agent_speaking()
            # can raise WebSocketError.
            with client.asr.stream_websocket(
                microphone_chunks(), model="transcribe-stream-2", eager=True
            ) as stream:
                for event in stream:
                    if event.type == "committed" and event.user_turn:
                        stream.agent_speaking(True)
                        ...  # reply, then stream.agent_speaking(False)
            ```
        """
        ws_kwargs = httpx_ws_kwargs(ws_options)
        headers = _handshake_headers(self._client, model, ws_options)
        client = self._client.client

        return ASRRealtimeStream(
            lambda: _MappedConnect(
                connect_ws(
                    self._client.url(REALTIME_PATH),
                    client=client,
                    headers=headers,
                    session_class=SyncSession,
                    **ws_kwargs,
                ),
                upgrade_error_base=False,
            ),
            _realtime_config(
                config,
                sample_rate=sample_rate,
                turn_detection=turn_detection,
                eager=eager,
                drafts=drafts,
                diarize=diarize,
                terms=terms,
                text_format=text_format,
                primary_speaker=primary_speaker,
                verbatim=verbatim,
                diarization_mode=diarization_mode,
                language_hints=language_hints,
            ),
            audio_stream,
            model=model,
        )


class AsyncASRClient:
    """Asynchronous ASR operations."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def transcribe(
        self,
        *,
        audio: bytes,
        language: Optional[str] = OMIT,
        include_timestamps: bool = True,
        tag_audio_events: Optional[bool] = None,
        diarize: Optional[ASRDiarize] = None,
        num_speakers: Optional[int] = None,
        min_speakers: Optional[int] = None,
        max_speakers: Optional[int] = None,
        text_format: Optional[ASRTextFormat] = None,
        verbatim: Optional[bool] = None,
        keyterms: Optional[Sequence[str]] = None,
        model: Optional[str] = None,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> ASRResponse:
        """
        Transcribe audio to text (async).

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        When the connection breaks or times out after the request may
        have reached the API, the ``APIConnectionError`` message ends
        with "The API may have transcribed the audio; sending it again
        is safe, but may bill it twice."

        Args:
            audio: Audio file bytes
            language: Language code (e.g., "en", "zh"). Auto-detected if not provided.
            include_timestamps: Whether to include timestamp information for segments
                (and speaker turns, on models that return them)
            tag_audio_events: Pro models. False removes emotion and vocal-event
                cues such as ``[laughter]`` from the text and speaker turns.
                Server default: True
            diarize: Pro models. False removes the ``<|speaker:N|>`` markers
                from the text and omits speaker turns. Server default: "auto"
            num_speakers: Pro models. Expected number of speakers, a
                best-effort hint. Not with min_speakers, max_speakers or
                diarize=False
            min_speakers: Pro models. Lower bound on the number of speakers
            max_speakers: Pro models. Upper bound on the number of speakers
            text_format: transcribe-2-pro. "written" (default) or "spoken"
                numbers, dates, times and amounts
            verbatim: transcribe-2-pro. False asks the model to leave out
                filler sounds, stutters and false starts. Server default: True
            keyterms: transcribe-2-pro. Up to 128 words or short phrases, such
                as names and products, to spell as listed. With keyterms, the
                API may not follow text_format="spoken" or verbatim=False
            model: ASR model, e.g. "transcribe-2-pro" (recommended). Sent as the
                ``model`` header and takes precedence over one in request_options.
                When the outgoing request carries no ``model`` header (from
                this argument, request_options, or headers set on a custom
                httpx client), it runs on the API's default model, transcribe-1.
                transcribe-1 is deprecated and will be retired on December 31,
                2026; after that date, the requests it serves, including those
                with no ``model`` header, are served by transcribe-2-pro.
                A request that carries no model, or an empty one, emits a
                FutureWarning; pass a model (this argument or a ``model``
                header) to silence it. A model that only an httpx request
                hook adds is not seen, so such a request still gets it.
                "transcribe-1" given as
                ``model``, or as a ``model`` header in request_options when
                ``model`` is not given, emits a FutureWarning; one set only
                in a custom httpx client's headers is not seen.
            request_options: Request-level overrides

        Returns:
            ASRResponse with transcription text, duration (in seconds), and segments,
            plus language, request ID and speaker turns when the API returns them

        Example:
            ```python
            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")

            with open("audio.mp3", "rb") as f:
                audio_bytes = f.read()

            result = await client.asr.transcribe(
                audio=audio_bytes, model="transcribe-2-pro"
            )
            print(result.text)
            for segment in result.segments:
                print(f"{segment.start}-{segment.end}: {segment.text}")

            # Plain transcript on transcribe-2-pro: no speaker markers, no cues
            plain = await client.asr.transcribe(
                audio=audio_bytes,
                model="transcribe-2-pro",
                diarize=False,
                tag_audio_events=False,
            )
            print(plain.text)
            ```
        """
        options = as_request_options(request_options)
        requested = _requested_model(model, options)
        warn_if_deprecated_model(requested, DEPRECATED_ASR_MODELS)
        warn_if_no_asr_model(_sent_model(model, options, self._client.client.headers))

        # Build request payload
        payload = {
            "audio": audio,
            "ignore_timestamps": not include_timestamps,
            **({"language": language} if language is not OMIT else {}),
            **_transcribe_options(
                tag_audio_events=tag_audio_events,
                diarize=diarize,
                num_speakers=num_speakers,
                min_speakers=min_speakers,
                max_speakers=max_speakers,
                text_format=text_format,
                verbatim=verbatim,
                keyterms=keyterms,
            ),
        }

        # Make request
        response = await self._client.send(
            "POST",
            "/v1/asr",
            msgpack=payload,
            msgpack_field=_asr_field,
            headers={"model": model} if model is not None else None,
            retry="never",
            request_options=options,
        )

        # Parse and return response
        result = ASRResponse.model_validate(json_object(response))
        _set_response_headers(result, response.headers)
        return result

    def stream_websocket(
        self,
        audio_stream: AsyncIterable[Union[bytes, ASRRealtimeControl]],
        *,
        sample_rate: Optional[ASRSampleRate] = None,
        turn_detection: Optional[TurnDetectionMode] = None,
        eager: Optional[bool] = None,
        drafts: Optional[bool] = None,
        diarize: Optional[bool] = None,
        terms: Optional[list[str]] = None,
        text_format: Optional[ASRTextFormat] = None,
        primary_speaker: Optional[bool] = None,
        verbatim: Optional[bool] = None,
        diarization_mode: Optional[ASRDiarizationMode] = None,
        language_hints: Optional[list[str]] = None,
        config: ASRRealtimeConfig = ASRRealtimeConfig(),  # noqa: B008 - copied before use
        model: str = "transcribe-stream-2",
        ws_options: Optional[WebSocketOptions] = None,
    ) -> AsyncASRRealtimeStream:
        """
        Stream audio and receive transcripts in real-time via WebSocket (async).

        Audio is divided into turns. Each turn ends with one committed event that
        holds its final transcript; with drafts=True you also get live draft events
        while the turn is open. The session ends with a session_done event once
        audio_stream is exhausted.

        By default the transcript text starts with a speaker tag, e.g.
        ``<|speaker:0|> Hello.``, and can contain sound tags such as ``[laughter]``.
        Pass diarize=False for text without speaker tags; sound tags are turned off
        with config=ASRRealtimeConfig(results=ASRResults(tag_audio_events=False)).

        Args:
            audio_stream: Async iterator of raw audio chunks: 16-bit little-endian mono PCM,
                ideally 20-40 ms each, sent as you capture them. It can also yield
                control messages (e.g. ASRFinalizeEvent()), which are sent at that
                position in the audio
            sample_rate: Sample rate of the audio in Hz: 8000, 12000, 16000, 22050,
                24000, 32000, 44100 or 48000 (overrides config.sample_rate if provided)
            turn_detection: When a turn ends - "auto" (the server judges that the user
                has finished), "vad" (after a fixed silence) or "manual" (when you send
                finalize) (overrides config.turn_detection.mode if provided)
            eager: Send eager_end_of_turn events in auto mode
                (overrides config.turn_detection.eager if provided)
            drafts: Send live draft events (overrides config.results.drafts if provided)
            diarize: Speaker tags such as ``<|speaker:0|>`` in the transcript text. The
                server adds them by default; pass False for plain text
                (overrides config.results.diarize if provided)
            terms: Names, products and jargon to recognize
                (overrides config.context.terms if provided)
            text_format: ``transcribe-stream-2`` only. The style for numbers, amounts
                and times: "written" (digits and symbols, the server default) or
                "spoken" (words, the way they were said). ``transcribe-stream-1``
                refuses it with invalid_config. None keeps the value in config;
                the field is sent only when it ends up set
                (overrides config.results.text_format if provided)
            primary_speaker: ``transcribe-stream-2`` only. True transcribes the
                person speaking to your agent and leaves out other voices in the
                background (server default: False). ``transcribe-stream-1``
                refuses it with invalid_config. None keeps the value in config;
                the field is sent only when it ends up set
                (overrides config.results.primary_speaker if provided)
            verbatim: ``transcribe-stream-2`` only. False removes fillers
                ("um", "uh"), stutters, accidental repetitions and short false
                starts (server default: True). Set it when the session starts;
                changing it during the session has no effect on the output and
                may be rejected. ``transcribe-stream-1`` refuses it with
                invalid_config. None keeps the value in config; the field is
                sent only when it ends up set
                (overrides config.results.verbatim if provided)
            diarization_mode: ``transcribe-stream-2`` only. "standard" (the
                server default) or "pro" (enhanced separation of several
                speakers while diarize is on, an add-on of +$0.06 per session
                hour, billed from when it is active to the end of the session,
                even if you switch back or turn diarize off).
                ``transcribe-stream-1`` refuses it with invalid_config.
                None keeps the value in config; the field is sent only when it
                ends up set (overrides config.results.diarization_mode if provided)
            language_hints: ``transcribe-stream-2`` only. The language you expect
                in the session, as a language code such as ``["en"]``, so accented
                speech is transcribed in the right language. The server currently
                takes one language and refuses more with invalid_config.
                ``transcribe-stream-1`` ignores it without an error. None keeps
                the value in config; the field is sent only when it ends up set
                (overrides config.language_hints if provided)
            config: Session configuration (audio, turn detection, results, context)
            model: Realtime speech-to-text model: "transcribe-stream-2" (the
                default) or "transcribe-stream-1". Any other value gets a
                transcribe-stream-1 session, without an error from the API;
                the started event's ``config["model"]`` names the model that
                serves the session, and the SDK emits a UserWarning when the
                API did not know the name and another model serves the session
            ws_options: WebSocket connection options for configuring timeouts, message size limits, etc.
                See WebSocketOptions class for available parameters.

        Returns:
            AsyncASRRealtimeStream: an async iterator of typed events (check event.type), with
            methods to send control messages during the session: finalize(),
            agent_speaking(), add_context() and configure()

        Raises:
            ASRRealtimeError: If the server reports an error that ends the session, or
                closes the connection abnormally (see error_type and close_code)
            APIError: If the connection is refused, as the class for its status
                (e.g. AuthenticationError for 401)
            APIConnectionError: If the connection cannot be opened
                (APITimeoutError if it timed out)
            WebSocketConnectionError: If the connection is lost
            WebSocketError: If the server sends a text message where an event
                was expected (the connection is not lost)

        Example:
            ```python
            import wave

            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")

            async def audio_chunks():
                with wave.open("speech.wav", "rb") as wav:  # 16-bit mono PCM
                    while chunk := wav.readframes(640):  # 40 ms at 16 kHz
                        yield chunk

            # Final transcript of each turn (diarize=False: no <|speaker:0|> tags)
            async for event in client.asr.stream_websocket(
                audio_chunks(),
                model="transcribe-stream-2",
                sample_rate=16000,
                diarize=False,
            ):
                if event.type == "committed":
                    print(event.text)

            # Live captions: drafts while the turn is open, then the final text
            async for event in client.asr.stream_websocket(
                audio_chunks(), model="transcribe-stream-2", drafts=True
            ):
                if event.type == "draft":
                    print("...", event.text)
                elif event.type == "committed":
                    print(event.text)

            # Voice agent: answer the user's turns, and tell the server while you speak.
            # microphone_chunks() is your own live audio source: an async iterator of
            # PCM chunks like audio_chunks(), which, unlike a file, goes on while the agent
            # replies. When the audio ends, the session closes and agent_speaking()
            # can raise WebSocketError.
            async with client.asr.stream_websocket(
                microphone_chunks(), model="transcribe-stream-2", eager=True
            ) as stream:
                async for event in stream:
                    if event.type == "committed" and event.user_turn:
                        await stream.agent_speaking(True)
                        ...  # reply, then await stream.agent_speaking(False)
            ```
        """
        warn_if_queue_size_set(ws_options)
        ws_kwargs = httpx_ws_kwargs(ws_options)
        headers = _handshake_headers(self._client, model, ws_options)
        client = self._client.client

        return AsyncASRRealtimeStream(
            lambda: _MappedConnect(
                aconnect_ws(
                    self._client.url(REALTIME_PATH),
                    client=client,
                    headers=headers,
                    **ws_kwargs,
                ),
                upgrade_error_base=False,
            ),
            _realtime_config(
                config,
                sample_rate=sample_rate,
                turn_detection=turn_detection,
                eager=eager,
                drafts=drafts,
                diarize=diarize,
                terms=terms,
                text_format=text_format,
                primary_speaker=primary_speaker,
                verbatim=verbatim,
                diarization_mode=diarization_mode,
                language_hints=language_hints,
            ),
            audio_stream,
            model=model,
        )
