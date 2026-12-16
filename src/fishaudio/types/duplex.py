"""Types for the Duplex API Converse (``/v1/duplex/converse``).

The settings are sent in ``session.start``; the events are what the server
sends. Field names are the wire names.
"""

from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict

DuplexEncoding = Literal["pcm_s16le", "mulaw"]
DuplexSampleRate = Literal[8000, 16000, 24000, 44100, 48000]
DuplexLanguage = Literal["en", "zh", "ja", "es", "pt", "fr", "de", "ko"]
DuplexEagerness = Literal["default", "low"]
DuplexOwnSpeech = Literal["natural", "quiet"]


# Session settings (session.start)


class _Settings(BaseModel):
    # The server refuses keys it does not know, so a misspelled field is
    # refused here, before connecting.
    model_config = ConfigDict(extra="forbid")


class DuplexAudioConfig(_Settings):
    """The caller's audio, and the agent's.

    Attributes:
        encoding: "pcm_s16le" (16-bit signed little-endian mono) or "mulaw"
            (8-bit G.711, at 8000 Hz only)
        sample_rate: Sample rate of the caller's audio, in Hz
        output_sample_rate: Sample rate of the agent's PCM audio. By
            default the server uses ``sample_rate``
        noise_cancellation: Ask the server to denoise the caller's audio.
            ``session.started`` says whether it is on. Server default: False
    """

    encoding: DuplexEncoding
    sample_rate: DuplexSampleRate
    output_sample_rate: Optional[DuplexSampleRate] = None
    noise_cancellation: Optional[bool] = None


class DuplexVoice(_Settings):
    """The agent's voice.

    Attributes:
        reference_id: A Fish Voice Library model ID, 1 to 128 characters
    """

    reference_id: str


class DuplexTurns(_Settings):
    """Turn detection and transcription.

    The server defaults each flag to False except ``transcription``, which
    defaults to True.

    In audio-only mode, ``audio_start_ms`` and ``audio_end_ms`` measure
    milliseconds from the first input sample. They include every audio frame
    the SDK sends, including any silence it adds. To slice your own audio,
    pass ``silence_fill=False`` to ``converse`` and send any silence yourself:
    your code never sees the silence the SDK adds.

    Attributes:
        eager: ``turn.eager`` and ``turn.resumed``, to start your reply during
            the caller's pause
        backchannel: ``turn.backchannel`` when the caller says "mm-hm" while
            the agent speaks
        interim: ``turn.interim`` drafts of the caller's words, for captions
        speech_started: ``turn.speech_started`` and ``turn.speech_ended``
        transcription: Set to False for audio-only turn detection
        eagerness: Only with ``transcription=False``: with transcription on,
            the server refuses the session (``invalid_session_start``). "low"
            waits longer than "default" before ending a turn
    """

    eager: Optional[bool] = None
    backchannel: Optional[bool] = None
    interim: Optional[bool] = None
    speech_started: Optional[bool] = None
    transcription: Optional[bool] = None
    eagerness: Optional[DuplexEagerness] = None


class DuplexBackchannel(_Settings):
    """The agent's own backchannels.

    Attributes:
        strength: How readily the agent backchannels, 1 to 10
    """

    strength: Optional[int] = None


class DuplexPlayback(_Settings):
    """Your playback, so that ``heard_text`` matches what the caller heard.

    Attributes:
        delay_ms: Latency of your speaker or jitter buffer, 0 to 2000 ms.
            Server default: 0
    """

    delay_ms: Optional[int] = None


# Server events


class _Received(BaseModel):
    # Fields the server adds later are kept, in model_extra.
    model_config = ConfigDict(extra="allow")


class DuplexLimits(_Received):
    """The session's limits. A limit the server leaves out is None."""

    max_session_s: Optional[int] = None
    idle_s: Optional[int] = None
    max_text_bytes: Optional[int] = None
    max_held_bytes: Optional[int] = None
    max_held_s: Optional[int] = None
    max_message_bytes: Optional[int] = None


class DuplexTextRules(_Received):
    """How the reply text you send should be written.

    Attributes:
        numbers: "spoken" (as words) or "written"
        ack_in_t: Whether a reply may open with an acknowledgement such as "Sure"
        avoid: Punctuation forms to avoid, such as "colon"
    """

    numbers: Optional[str] = None
    ack_in_t: Optional[bool] = None
    avoid: Optional[list[str]] = None


class DuplexStartedAudio(_Received):
    """The audio format of the session, as the server took it."""

    encoding: Optional[str] = None
    sample_rate: Optional[int] = None
    output_sample_rate: Optional[int] = None


class DuplexNoiseCancellation(_Received):
    """Whether the caller's audio is denoised, and the listening delay it adds."""

    on: Optional[bool] = None
    delay_ms: Optional[int] = None


class DuplexAgentSnapshot(_Received):
    """The agent's reply at the time of the event.

    Attributes:
        reply_id: The reply, or None when there is none
        state: "idle", "pending", "speaking", "interrupted", "completed",
            "partial" or "failed"
        heard_text: What the caller has heard of it
        basis: "aligned" or "estimated"
    """

    reply_id: Optional[str] = None
    state: str
    heard_text: str
    basis: str


class _Event(_Received):
    seq: int


class DuplexSessionStartedEvent(_Event):
    """The session is live: the first event. The SDK starts sending your audio now.

    Attributes:
        session_id: The session's ID
        limits: Message, text and time limits
        text_rules: How to write the reply text, for your LLM prompt
        audio: The audio format in effect; play the agent's audio at
            ``audio.output_sample_rate``
        noise_cancellation: Whether denoising is on
    """

    type: Literal["session.started"] = "session.started"
    session_id: str
    limits: DuplexLimits
    text_rules: DuplexTextRules
    audio: DuplexStartedAudio
    noise_cancellation: DuplexNoiseCancellation


class DuplexAudioEvent(_Event):
    """The agent's audio: PCM s16le mono at the output sample rate, silence included."""

    type: Literal["audio"] = "audio"
    data: bytes


class DuplexTurnEagerEvent(_Event):
    """The caller paused and may be done. Start your reply with ``for_=eager_id``.

    Attributes:
        text: The caller's words; None when transcription is off
        audio_start_ms: Where the turn starts in the caller audio sent, in ms
            (see ``DuplexTurns``); None when transcription is on
        audio_end_ms: Where it ends, from the same start; None when
            transcription is on
    """

    type: Literal["turn.eager"] = "turn.eager"
    eager_id: str
    turn_id: str
    text: Optional[str]
    language: Optional[str] = None
    audio_start_ms: Optional[int] = None
    audio_end_ms: Optional[int] = None
    agent: DuplexAgentSnapshot


class DuplexTurnResumedEvent(_Event):
    """The caller went on speaking: the eager turn will not be committed."""

    type: Literal["turn.resumed"] = "turn.resumed"
    eager_id: str


class DuplexTurnCommittedEvent(_Event):
    """The caller's turn is final.

    Attributes:
        text: The caller's words; None when transcription is off
        audio_start_ms: Where the turn starts in the caller audio sent, in ms
            (see ``DuplexTurns``); None when transcription is on
        audio_end_ms: Where it ends, from the same start; None when
            transcription is on
        kind: "turn", or "aside" (it should not cancel a committed reply)
        approved_eager_id: The eager turn this commits, if any: a reply sent
            for it is released
        lead_ms: How much earlier the eager reply could start
    """

    type: Literal["turn.committed"] = "turn.committed"
    turn_id: str
    text: Optional[str]
    language: Optional[str] = None
    audio_start_ms: Optional[int] = None
    audio_end_ms: Optional[int] = None
    kind: str
    approved_eager_id: Optional[str] = None
    lead_ms: Optional[int] = None
    agent: DuplexAgentSnapshot


class DuplexTurnDroppedEvent(_Event):
    """Sound that was not a turn of the caller's.

    Attributes:
        reason: "nonuser", "filler", "backchannel", "echo", "no_commit" or "asr_lost"
    """

    type: Literal["turn.dropped"] = "turn.dropped"
    turn_id: str
    reason: str
    agent: DuplexAgentSnapshot


class DuplexTurnBackchannelEvent(_Event):
    """The caller acknowledged the agent ("mm-hm") while it spoke.

    Attributes:
        text: The caller's words; None when transcription is off
    """

    type: Literal["turn.backchannel"] = "turn.backchannel"
    text: Optional[str]
    at_ms: int


class DuplexTurnInterimEvent(_Event):
    """A draft of the caller's words, for captions."""

    type: Literal["turn.interim"] = "turn.interim"
    turn_id: str
    text: str
    language: Optional[str] = None


class DuplexTurnSpeechStartedEvent(_Event):
    """The server began tracking a caller sound (not necessarily a turn).

    Attributes:
        at_ms: When, on the session's output clock
        audio_start_ms: Where the sound starts in the caller audio sent, in ms
            (see ``DuplexTurns``); None when transcription is on
    """

    type: Literal["turn.speech_started"] = "turn.speech_started"
    turn_id: str
    at_ms: int
    audio_start_ms: Optional[int] = None


class DuplexTurnSpeechEndedEvent(_Event):
    """The caller sound has ended."""

    type: Literal["turn.speech_ended"] = "turn.speech_ended"
    turn_id: str


class DuplexReplyStartedEvent(_Event):
    """The agent started speaking a reply."""

    type: Literal["reply.started"] = "reply.started"
    reply_id: str
    at_ms: int


class DuplexReplyProgressEvent(_Event):
    """How much of a reply has been spoken.

    Attributes:
        basis: "aligned" or "estimated"
    """

    type: Literal["reply.progress"] = "reply.progress"
    reply_id: str
    spoken_chars: int
    basis: str


class DuplexReplyInterruptedEvent(_Event):
    """A reply stopped before its end. Stop playing its queued audio.

    Attributes:
        by: "caller", "client" or "replaced"
    """

    type: Literal["reply.interrupted"] = "reply.interrupted"
    reply_id: str
    by: str
    heard_text: str
    basis: str
    final: bool


class DuplexReplyDoneEvent(_Event):
    """The last event of every reply. Put ``heard_text`` in your conversation
    history, never ``unheard_text``.

    Attributes:
        status: "completed", "interrupted", "partial", "replaced", "rejected"
            or "failed"
        heard_text: What the caller heard
        unheard_text: What was not played
    """

    type: Literal["reply.done"] = "reply.done"
    reply_id: str
    status: str
    reason: Optional[str] = None
    by: Optional[str] = None
    heard_text: str
    unheard_text: str
    heard_chars: int
    basis: str
    audio_end_ms: Optional[int] = None


class DuplexAgentSpeechEvent(_Event):
    """The agent made a sound of its own.

    Attributes:
        kind: "backchannel" or "own"
    """

    type: Literal["agent.speech"] = "agent.speech"
    kind: str
    start_ms: int
    end_ms: int


class DuplexSessionEndingEvent(_Event):
    """The session reaches its time limit in ``in_s`` seconds."""

    type: Literal["session.ending"] = "session.ending"
    in_s: int


class DuplexErrorEvent(_Event):
    """An error the session survives (``recoverable`` True). An error that ends
    the session is raised as ``DuplexError`` instead."""

    type: Literal["error"] = "error"
    code: str
    message: str
    recoverable: bool
    lane: Optional[str] = None


class DuplexUnknownEvent(BaseModel):
    """An event of a type this SDK version does not know. ``type`` is always
    "unknown", so checking ``event.type`` still narrows the known events;
    the wire type is in ``wire_type`` and the whole decoded message in
    ``raw``. When a later version types the event, it stops arriving as
    unknown, so give your event handling a default branch."""

    type: Literal["unknown"] = "unknown"
    wire_type: str
    raw: dict[str, Any]


DuplexEvent = Union[
    DuplexSessionStartedEvent,
    DuplexAudioEvent,
    DuplexTurnEagerEvent,
    DuplexTurnResumedEvent,
    DuplexTurnCommittedEvent,
    DuplexTurnDroppedEvent,
    DuplexTurnBackchannelEvent,
    DuplexTurnInterimEvent,
    DuplexTurnSpeechStartedEvent,
    DuplexTurnSpeechEndedEvent,
    DuplexReplyStartedEvent,
    DuplexReplyProgressEvent,
    DuplexReplyInterruptedEvent,
    DuplexReplyDoneEvent,
    DuplexAgentSpeechEvent,
    DuplexSessionEndingEvent,
    DuplexErrorEvent,
    DuplexUnknownEvent,
]
"""Any event of a Duplex session; tell them apart by ``type``."""
