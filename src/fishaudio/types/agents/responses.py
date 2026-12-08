# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""What the methods of ``client.agents`` return."""

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import Field

from fishaudio.core.models import APIModel, one_of


class AgentPromptConfigView(APIModel):
    """
    The prompt section as a read returns it: the opener's interruption choice is always
    `true` or `false`. Nothing is stored for it (a stored `null` and a row from before
    the field both read `true`), so a write and the config hash are untouched.
    """

    system_prompt: Optional[str] = None
    first_message_mode: Optional[Union[Literal["off", "fixed", "prompt"], str]] = None
    first_message: Optional[str] = None
    first_message_prompt: Optional[str] = None
    first_message_start: Optional[
        Union[Literal["agent_first", "wait_for_caller"], str]
    ] = None
    """
    When the opener plays. `agent_first` (default): the agent speaks as soon as the call
    connects. `wait_for_caller`: the agent waits for the caller to speak first and plays
    the opener anyway once `first_message_max_wait_ms` has passed. `wait_for_caller`
    needs a `fixed` or `prompt` opener: with `first_message_mode` `off` the write is
    rejected with 422, and the stored values stay as they were. With a `fixed` opener
    the agent speaks after the caller does, or when the wait runs out; with a `prompt`
    opener it answers what the caller said first.
    """
    first_message_max_wait_ms: Optional[int] = None
    """
    Milliseconds (1000-5000, default 3000) a `wait_for_caller` agent waits before it
    speaks anyway. Stored but has no effect while `first_message_start` is
    `agent_first`.
    """
    first_message_interruptible: Optional[bool] = None
    """
    Whether the caller can cut the opener off. `true`: interruptible. `false`:
    protected, the opener always plays to the end and what the caller says meanwhile is
    dropped, not answered afterwards. `null` or omitted (default): interruptible, the
    same as `true`. It does not follow `conversation.interruptible`. Reads always return
    `true` or `false`.
    """


class AgentBackgroundSoundConfig(APIModel):
    """
    Stored/read shape. Lenient like the rest of voice: a broken shape (a pairing a later
    write could never produce) reads as off rather than raising, so a row never fails to
    load. An asset later soft-deleted is not a broken shape — the session build drops it
    and logs a warning, this config keeps naming it.
    """

    preset: Optional[
        Union[
            Literal[
                "off",
                "office",
                "call_center",
                "restaurant",
                "cafe",
                "city_street",
                "phone_line",
                "phone_line_digital",
                "custom",
            ],
            str,
        ]
    ] = None
    volume: Optional[float] = None
    custom_asset_id: Optional[str] = None


class AgentVoiceConfig(APIModel):
    """
    The voice section as the public API reads it: without the console-only sentence
    buffering switch, live-3 playout and live-3 self-ASR model.
    """

    voice_id: str
    """
    The agent's voice: a Voice Library voice or one of your clones by id, or with engine
    live3 one of the speech model's own voices by its lowercase name (clara, nora, owen,
    marco, milo, jonah, harper, patricia, and for the DT situation maddie, ethan, tyler,
    brianna). A name is rejected while the engine is fish_tts. When a session of an
    agent on one of the names runs on Fish TTS (a language other than English, or the
    speech model unavailable), it speaks a Voice Library counterpart of that voice.
    """
    speaking_language: Optional[
        Union[
            Literal[
                "en",
                "ja",
                "zh",
                "ko",
                "es",
                "fr",
                "de",
                "pt",
                "it",
                "nl",
                "ar",
                "hi",
                "id",
                "tr",
                "ru",
                "bg",
                "sr",
                "hr",
                "cs",
                "sk",
                "pl",
                "uk",
                "ro",
                "hu",
                "el",
                "sv",
                "da",
                "no",
                "fi",
                "et",
                "lv",
                "lt",
                "ca",
                "he",
                "fa",
                "ur",
                "kk",
                "ka",
                "hy",
                "bn",
                "ta",
                "te",
                "kn",
                "mr",
                "gu",
                "pa",
                "ne",
                "th",
                "vi",
                "ms",
                "tl",
                "af",
            ],
            str,
        ]
    ] = None
    expressive: Optional[bool] = None
    speed: Optional[float] = None
    tts_model: Optional[Union[Literal["s2.1-pro", "drama-3", "s3-pro"], str]] = None
    engine: Optional[Union[Literal["fish_tts", "live3"], str]] = None
    """
    Speech engine. live3 (the default for new agents) puts the Fish full-duplex speech
    model on the call: it listens while it speaks and takes turns on its own. It speaks
    English, and in a Voice Library voice or a clone also Japanese, Chinese, Korean,
    Spanish, French, German and Portuguese (ja, zh, ko, es, fr, de, pt). The speech
    model's own voices are English: an agent on one of them runs sessions in another
    language on fish_tts, and so does every agent for a session in a language outside
    these eight. fish_tts speaks the model's text through Fish TTS in the agent's voice,
    and is what agents from before the engine existed run. While the engine is live3,
    speech recognition is managed automatically by the platform, and switching to live3
    turns asr.multilingual on unless the same patch sets it. An agent still on the
    default voice also starts on the speech model's voice Clara at the switch, unless it
    had one of the speech model's voices before or the same patch picks a voice. An
    agent with a voice of its own keeps speaking it.
    """
    live3_prompt: Optional[str] = None
    """
    live3 only. The situation the speech model speaks in: P2 (phone support), DT
    (drive-thru) or AIR (airline). Empty: the default. Ignored on fish_tts.
    """
    effect: Optional[Union[Literal["none", "phone", "intercom"], str]] = None
    """
    How the agent's voice sounds on web calls (the console test call, the widget, the
    SDK). none (default): the clean voice. phone: a handset line, the 300 to 3400 Hz
    band with the codec's grain. intercom: a small overdriven speaker, as at a
    drive-thru order post or a door intercom. Phone and WhatsApp calls already sound
    like a line and ignore it.
    """
    pronunciation_dictionary_ids: Optional[list[str]] = None
    background_sound: Optional[AgentBackgroundSoundConfig] = None
    """
    A looping ambience the worker mixes under the agent's voice. volume is the
    ambience's gain relative to the agent's voice, 0–1 (default 0.15). custom_asset_id
    names an uploaded clip (POST /agent/background-sounds) and is required with preset
    "custom", refused otherwise. Replaces the whole object; null resets to off.
    """


class AgentAsrConfig(APIModel):
    """
    The asr section as the public API reads it: without the console-only noise
    cancellation and speaker label switches.
    """

    model: Optional[
        Union[
            Literal[
                "deepgram:nova-3",
                "elevenlabs:scribe_v2_realtime",
                "elevenlabs:scribe_v2_medical",
                "fish_audio:transcribe-stream-1",
                "fish_audio:transcribe-stream-2",
                "fish_audio:transcribe-stream-1-dev",
            ],
            str,
        ]
    ] = None
    multilingual: Optional[bool] = None
    strict_language: Optional[bool] = None
    """
    Enforces voice.speaking_language whatever multilingual says: speech recognized as
    another language reaches the agent as [unintelligible speech]. Language is detected
    per utterance, so a short or heavily accented phrase in the speaking language can
    occasionally be detected as another language and replaced too. With deepgram:nova-3,
    speech in another language is usually not transcribed at all. Only enable it when
    you explicitly need to stop the agent from understanding other languages.
    """
    keyterms: Optional[list[str]] = None


class AgentBackchannelConfig(APIModel):
    """
    The agent's own backchannels, on a speech engine that makes them. Named for what the
    agent does, not for the engine, so the next engine that backchannels reads the same
    object.
    """

    enabled: Optional[bool] = None
    """
    Whether the agent backchannels. Default true. false turns them off: the agent may
    still add one now and then, and the first sound after the caller stops can come a
    little later.
    """
    strength: Optional[int] = None
    """
    How readily the agent backchannels, a whole number from 1 (rarely) to 10 (at nearly
    every pause). null (default): the speech engine's own setting, 6 on live3. Send null
    to go back to it. Not used while enabled is false.
    """


class AgentReengageStep(APIModel):
    """One follow-up while the caller stays silent."""

    after_seconds: int
    """
    Seconds of silence, counted from the end of what the agent last said, before this
    follow-up, 3 to 600 seconds.
    """
    message: Optional[str] = None
    """
    Text the agent says word for word as this follow-up, at most 500 characters.
    `{{variable}}` placeholders are filled in for each session. "" (default) lets the
    agent word the follow-up itself.
    """


class AgentReengageConfig(APIModel):
    """
    Silence follow-ups. The defaults are the legacy values, what the runtime did before
    the object existed, so a stored config without it keeps that behavior. New agents
    are created with NEW_AGENT_REENGAGE. The default factories keep the legacy values
    out of the public schema.
    """

    enabled: Optional[bool] = None
    """
    Whether the agent follows up when the caller stays silent (default false). `steps`
    sets when and what it says. Turning this off keeps the steps.
    """
    steps: Optional[list[AgentReengageStep]] = None
    """
    The follow-ups the agent makes while the caller stays silent, in order, 1 to 10
    steps. Used only while `enabled` is true. A new agent starts with two steps, after 8
    and 10 seconds. When the caller speaks, the sequence starts over from the first
    step. Agents created before these settings existed keep their earlier behavior until
    changed: follow-ups after 5 and 10 seconds, then a hangup 10 seconds later.
    """
    exhausted_action: Optional[Union[Literal["wait", "hangup"], str]] = None
    """
    What happens when the last follow-up goes unanswered. `wait` (what a new agent
    starts with): the agent stays quiet until hangup_after_seconds ends the call.
    `hangup`: the agent hangs up after `exhausted_after_seconds` more seconds of
    silence. hangup_farewell_mode applies to either hangup. Agents created before this
    setting existed are on `hangup` until changed.
    """
    exhausted_after_seconds: Optional[int] = None
    """
    Seconds of silence after the last follow-up before the agent hangs up, 3 to 600
    seconds (default 10). Used only when `exhausted_action` is `hangup`.
    """


class AgentTransferPressKeys(APIModel):
    enabled: Optional[bool] = None
    """
    When true, on the call to this destination the agent can press phone keys to get
    through the menu (`_press_keys`), and stay silent while the menu or a hold message
    plays (`_skip_turn`), before it briefs the person who answers. It works the same
    whether the caller's own call is inbound or outbound, and does not depend on
    `tools.system_tools.press_keys`.
    """
    instructions: Optional[str] = None
    """
    How to get through this number's phone menu, written for the agent, such as `Press 2
    for billing, then enter extension 204.` Optional, at most 500 characters.
    `{{variable}}` placeholders are filled in for each session. Without it the agent
    picks keys from the destination's label and description and from what the caller
    asked for. Used only while enabled is true, and kept when it is false.
    """


class AgentTransferOnFailure(APIModel):
    action: Optional[Union[Literal["return_to_agent", "end_call"], str]] = None
    message: Optional[str] = None


class AgentTransferDestination(APIModel):
    type: Optional[Union[Literal["phone", "sip"], str]] = None
    label: Optional[str] = None
    phone_number: Optional[str] = None
    """
    Destination in E.164, for type `phone`. Calls through a number bought on the
    platform can only be transferred to the supported countries. A number in another
    country is dialed by your own carrier, so it needs an imported SIP number: any
    imported number for a cold transfer, one with termination configured for a warm
    transfer. Without such a number in the team the write is rejected. On a call through
    any other number the destination is left out, and the agent cannot transfer to it.
    """
    sip_uri: Optional[str] = None
    """
    Destination for type `sip`: the SIP address to transfer the call to, written
    `sip:user@host[:port][;transport=udp|tcp|tls]`, for example
    `sip:support@pbx.example.com`. The host must be a public domain name or IP address,
    and a `sips:` URI uses TLS. The URI holds only the address, in at most 512
    characters: a password, headers or any other parameter is rejected, so use
    `auth_username` and `auth_password` for credentials and `headers` for SIP headers.
    Dynamic variables are not supported in the URI.
    """
    headers: Optional[dict[str, str]] = None
    """
    SIP destinations only: custom SIP headers sent with the transferred call, as an
    object of header names and values, up to 20. A name starts with `X-` followed by
    letters, digits and hyphens, at most 64 characters in all, or is `User-to-User`.
    Names are not case-sensitive and `X-Fish-` names are reserved for headers the
    platform adds itself. A value is 1 to 1024 printable ASCII characters (128 for
    `User-to-User`) and can contain dynamic variables such as `{{customer_id}}`, filled
    in when the session starts. When a value cannot be filled in for a call, for example
    because a variable has no value and no default, the destination is left out of that
    call. A warm transfer sends the headers on the call the agent places to the
    destination. A cold transfer hands them to the caller's carrier, which decides
    whether to pass them on.
    """
    description: Optional[str] = None
    mode: Optional[Union[Literal["cold", "warm"], str]] = None
    warm_connect: Optional[Union[Literal["confirm", "briefing", "direct"], str]] = None
    warm_briefing_instructions: Optional[str] = None
    warm_briefing_speed: Optional[float] = None
    warm_ring_timeout_seconds: Optional[int] = None
    warm_confirm_timeout_seconds: Optional[int] = None
    warm_human_detection: Optional[bool] = None
    """
    Applies to warm transfers whose warm_connect is `confirm` or `briefing`, and is
    ignored for cold transfers and `direct`. When true, once the destination answers,
    the agent stays silent until the other side speaks, then classifies the pickup. A
    person is briefed as usual. Voicemail or an IVR (phone menu) ends the transfer as
    failed. A hold queue or silence keeps the agent waiting until
    `warm_confirm_timeout_seconds` ends the attempt as unreachable. A failed transfer
    follows `on_failure`. Leave it off for destinations whose people are only reachable
    through a phone menu, because the menu stops the transfer.
    """
    warm_press_keys: Optional[AgentTransferPressKeys] = None
    """
    Beta. Key presses on the call in which the agent reaches this destination, for a
    number that an automated phone menu answers before a person does. Applies to warm
    transfers whose warm_connect is `confirm` or `briefing`, and is ignored for cold
    transfers and `direct`. It has no effect while warm_human_detection is true, because
    that setting ends the transfer when a phone menu answers. The time spent in the menu
    counts toward `warm_confirm_timeout_seconds`, so such a destination usually needs a
    longer one. Absent means off. The list of destinations is replaced as a whole, so a
    destination sent without the field has it off.
    """
    warm_consult_uses_agent_settings: Optional[bool] = None
    """
    Compatibility option for warm transfers whose warm_connect is `confirm` or
    `briefing`, ignored for cold transfers and `direct`. Absent or true (recommended):
    on the call in which the agent briefs the destination, the agent uses the same
    turn-taking (response timing: `eagerness`, `response_wait_ms` and
    `response_max_wait_ms`), interruption (`interruption_sensitivity` and
    `interruption_ignore_phrases`) and language (`voice.speaking_language`) settings as
    on the call with the caller. False: that call keeps the older fixed behavior.
    Destinations that existed before this setting were set to false so their behavior
    did not change. Either way the destination can always interrupt the agent on that
    call, whatever `interruptible` is set to. A destination sent without the field keeps
    the value of the existing destination it replaces (same label, else a renamed one
    with the same phone number or SIP URI) and is true when it is new. Send true to
    switch a destination to the agent's settings.
    """
    on_failure: Optional[AgentTransferOnFailure] = None
    announcement_mode: Optional[Union[Literal["generated", "fixed", "off"], str]] = None
    announcement_message: Optional[str] = None
    auth_username: Optional[str] = None
    """
    SIP destinations in `warm` mode only: the digest username the destination's SIP
    server asks for. The agent places the call to a warm destination itself and answers
    the server's 401 or 407 challenge with this username and the stored password. A
    response that carries it means a password is stored. A `cold` destination sent with
    it is rejected: a cold transfer hands the call to the caller's carrier, which dials
    the destination and never has the credentials. Send null or an empty string to
    remove the credentials. A destination sent without the field keeps the credentials
    of the existing destination it replaces (same label, else a renamed one with the
    same SIP URI) while it stays a warm SIP destination on the same host and port, and
    loses them otherwise.
    """


class AgentOutboundVoicemailConfig(APIModel):
    """
    Deprecated (2026-09-07): answering-machine detection was removed from the call
    runtime, so voicemail actions never fire. The node is still accepted and stored so
    existing configs and API callers keep working; the worker no longer receives it.
    """

    action: Optional[
        Union[Literal["hangup", "leave_message", "leave_prompt_message"], str]
    ] = None
    message: Optional[str] = None


class AgentVoicemailDetectionConfig(APIModel):
    """Voicemail detection on outbound phone calls, off by default."""

    enabled: Optional[bool] = None
    """Whether the agent detects voicemail on outbound phone calls. Default false."""
    action: Optional[Union[Literal["hang_up", "leave_message"], str]] = None
    """
    What the agent does when the call reaches voicemail. `hang_up` (default) ends the
    call without leaving a message. `leave_message` waits for the greeting to finish,
    leaves a message and then ends the call. `message_mode` sets how the message is
    made.
    """
    message_mode: Optional[Union[Literal["generated", "fixed"], str]] = None
    """
    How the voicemail message is made. It only matters when `action` is `leave_message`.
    With `generated` the agent's model writes a short message when the voicemail is
    recognized, and follows what the system prompt says to leave on a voicemail if it
    says anything. With `fixed` the agent says `message` word for word. A `fixed` mode
    with an empty `message` leaves a generated message. Omitted means `generated`, and a
    read leaves the field out at `generated`.
    """
    message: Optional[str] = None
    """
    The message the agent says word for word in the `fixed` message_mode, at most 2000
    characters. A `message` sent without `message_mode: "fixed"` is stored but not said.
    `{{variable}}` placeholders are filled in for each call. On a call where one of them
    has no value, or where the text is blank once they are filled in, the agent hangs up
    without leaving a message. Kept when `message_mode` is `generated` or `action` is
    `hang_up`. "" clears it, and an empty message is left out of what a read returns.
    """


class AgentOutboundConfig(APIModel):
    """
    Settings for outbound phone calls. `voicemail_detection` is the one in use.
    `amd_enabled` and `voicemail` are deprecated (2026-09-07), kept for compatibility
    only, and no longer change call behavior.
    """

    amd_enabled: Optional[bool] = None
    voicemail: Optional[AgentOutboundVoicemailConfig] = None
    voicemail_detection: Optional[AgentVoicemailDetectionConfig] = None
    """
    Voicemail detection on outbound phone calls. When it is on and the call reaches a
    voicemail greeting, the agent does what `action` says. A call screener, a phone menu
    or a hold queue is not voicemail and does not trigger it. Inbound calls and web and
    API sessions ignore it.
    """


class AgentKeypadMenuOption(APIModel):
    key: Optional[str] = None
    value: Optional[str] = None


class AgentKeypadMenu(APIModel):
    """
    Keypad menu for inbound phone calls. Before the agent's first turn it speaks
    `prompt` in the agent's voice, collects one key press (or, with `accept_speech`, the
    option's value said aloud) and stores the chosen option's `value` in the dynamic
    variable named by `variable`. The system prompt, first message, transfer texts,
    farewell and webhook tools can use `{{variable}}` to act on the choice. Outbound
    calls, web, API and test sessions skip the menu, and the variable renders from its
    default.
    """

    enabled: Optional[bool] = None
    prompt: Optional[str] = None
    options: Optional[list[AgentKeypadMenuOption]] = None
    accept_speech: Optional[bool] = None
    variable: Optional[str] = None
    no_input_timeout_seconds: Optional[int] = None
    max_attempts: Optional[int] = None
    retry_message: Optional[str] = None
    fallback_value: Optional[str] = None


class AgentKeypadInput(APIModel):
    """
    Keypad input for phone calls: digits the caller types during the conversation reach
    the agent as one user turn, ended by `terminator` or by a pause of
    `inter_digit_timeout_seconds` (`none`: the pause only).
    """

    enabled: Optional[bool] = None
    terminator: Optional[Union[Literal["#", "*", "none"], str]] = None
    inter_digit_timeout_seconds: Optional[int] = None


class AgentEchoGuard(APIModel):
    """Echo guard per call channel: true on, false off, null uses the default."""

    web_voice: Optional[bool] = None
    """
    Voice calls in a browser or app (web widget, SDK, test calls). Null uses the default
    (on).
    """
    phone_inbound: Optional[bool] = None
    """Inbound phone calls. Null uses the default (on)."""
    phone_outbound: Optional[bool] = None
    """Outbound phone calls. Null uses the default (off)."""


class AgentTurnDetector(APIModel):
    model: Optional[Union[Literal["fish", "legacy"], str]] = None
    """
    The model that judges the end of the caller's turn. `fish` is Fish Audio's turn
    detection model. It waits for the end of the caller's thought, so a caller who
    pauses between two sentences or between groups of digits is less often answered in
    the middle. `legacy` is the earlier model. It answers sooner after a sentence that
    sounds complete. The default is `fish`. An account whose agents ran the earlier
    model before this setting existed has `legacy` as its default, so they behave as
    they did. An agent that never set the model reads the default, and a new agent is
    created with it.
    """


class AgentConversationConfig(APIModel):
    max_duration_seconds: Optional[int] = None
    response_wait_ms: Optional[int] = None
    eagerness: Optional[Union[Literal["relaxed", "balanced", "eager"], str]] = None
    response_max_wait_ms: Optional[int] = None
    interruptible: Optional[bool] = None
    interruption_sensitivity: Optional[
        Union[Literal["low", "balanced", "high", "immediate"], str]
    ] = None
    """
    How much caller speech counts as an interruption while the agent speaks. With `low`
    the agent stops only for a firm, worded interjection and talks through background
    noise and short acknowledgements. `balanced` (default) interrupts on normal speech.
    With `high` the agent stops on the caller's first word. With `immediate` the agent
    stops at the caller's first sound, so backchannels such as "okay" and "yeah" stop it
    too, and it picks up where it stopped when the caller was only backchanneling or did
    not take the turn. `immediate` is only available to teams it has been enabled for,
    other teams get a 403 when they set it.
    """
    interruption_ignore_phrases: Optional[list[str]] = None
    backchannel: Optional[AgentBackchannelConfig] = None
    """
    The agent's backchannels: a short "mm-hmm" or "okay" when the caller pauses. Applies
    to speech engines that backchannel, which is live3 today, and is ignored on the
    others.
    """
    speculative_response: Optional[bool] = None
    reengage: Optional[AgentReengageConfig] = None
    """
    Silence follow-ups: whether the agent speaks up while the caller stays silent, when,
    what it says, and what happens after the last follow-up.
    """
    hangup_after_seconds: Optional[int] = None
    hangup_farewell_mode: Optional[Union[Literal["generated", "fixed", "off"], str]] = (
        None
    )
    """
    What the agent says before a silence hangup. `off` (default) hangs up without a
    word, `generated` says a short goodbye, `fixed` says hangup_farewell_message. A
    `fixed` mode with an empty message falls back to `generated`. If the caller speaks
    during the goodbye, the call goes on.
    """
    hangup_farewell_message: Optional[str] = None
    """
    The goodbye said verbatim in the `fixed` hangup_farewell_mode, at most 500
    characters. `{{variable}}` placeholders are filled in for each session. "" clears
    it.
    """
    record_audio: Optional[bool] = None
    timezone: Optional[str] = None
    transfer_destinations: Optional[list[AgentTransferDestination]] = None
    transfer_refuse_questions: Optional[bool] = None
    outbound: Optional[AgentOutboundConfig] = None
    keypad_menu: Optional[AgentKeypadMenu] = None
    keypad_input: Optional[AgentKeypadInput] = None
    echo_guard: Optional[AgentEchoGuard] = None
    """
    Echo guard. For the first 3 seconds after the agent first starts talking in a call,
    the caller cannot interrupt it and anything the caller says while the agent is
    talking is not heard. This stops the agent's own voice, echoing back from a
    speakerphone or laptop, from cutting it off. Per channel: true on, false off, null
    uses the default (on for web_voice and phone_inbound, off for phone_outbound).
    """
    turn_detector: Optional[AgentTurnDetector] = None
    """
    Turn detector: how the agent decides the caller has finished speaking, so it can
    answer. Applies to agents whose `voice.engine` is `fish_tts`. It has no effect when
    `asr.model` is a Fish realtime model (`fish_audio:transcribe-stream-1` or
    `fish_audio:transcribe-stream-2`), which detects the end of the turn itself.
    """


class AgentPressKeysConfig(APIModel):
    enabled: Optional[bool] = None
    """
    When true, the agent gets two tools on outbound phone calls. `_press_keys` presses
    phone keys to get through an automated phone menu, and `_skip_turn` stays silent for
    a turn while a menu or a hold message plays. An agent test on the `phone_outbound`
    channel has them as well. Inbound calls and web and API sessions ignore it.
    """


class AgentSystemToolsConfig(APIModel):
    hang_up_call: Optional[bool] = None
    hang_up_call_farewell_mode: Optional[
        Union[Literal["generated", "fixed", "off"], str]
    ] = None
    hang_up_call_farewell_message: Optional[str] = None
    hang_up_call_refuse_questions: Optional[bool] = None
    press_keys: Optional[AgentPressKeysConfig] = None
    """
    Beta. Key presses on outbound phone calls, for calls that reach an automated phone
    menu before a person.
    """


class AgentIntegrationPreToolSpeech(APIModel):
    """
    An integration attachment's setting, the same shape as a tool's so both can grow the
    same options. No `static`: there is no line to say.
    """

    mode: Union[Literal["auto", "off"], str]


class AgentIntegration(APIModel):
    """
    An integration connection mounted on the agent, as it was when it was mounted.
    Read-only here: mount and unmount through the connection.
    """

    connection_id: str
    """
    The integration connection this mount uses. Read the connection for its live status;
    a mount keeps listing a connection that has since failed or been revoked.
    """
    provider_key: str
    """Which provider the connection belongs to, e.g. `calcom`."""
    connection_name: str
    """
    The connection's name when it was mounted (a rename refreshes it on the draft). Part
    of the mount snapshot, not a live read.
    """
    account_email: str
    """
    The provider account's email when it was mounted. Part of the mount snapshot, not a
    live read.
    """
    enabled_tools: list[str]
    """The provider tools the agent may call through this mount."""
    confirm_before_write: bool
    """
    Whether the agent confirms with the caller before a tool that creates, changes or
    deletes something.
    """
    pre_tool_speech: AgentIntegrationPreToolSpeech
    """
    Whether the agent says a short line while one of this mount's tools runs. `off` is
    also what a mount made before the setting existed reads as.
    """
    settings: dict[str, Any]
    """
    This mount's overrides of the connection's settings, as set when mounted. No
    credentials are stored here.
    """


class AgentToolsConfig(APIModel):
    enabled: Optional[bool] = None
    tool_ids: Optional[list[str]] = None
    system_tools: Optional[AgentSystemToolsConfig] = None
    integrations: Optional[list[AgentIntegration]] = None
    """
    Integration connections mounted on the agent. Each item is the snapshot taken when
    the connection was mounted: it carries no credentials and no live status, so read
    the connection (`connection_id`) for its current status. A published version lists
    what was mounted when it was published. Read-only: config updates cannot change it.
    """


class ConversationInitWebhook(APIModel):
    url: str
    has_secret: Optional[bool] = None
    """Whether a signing secret is configured; the value itself is never returned."""
    previous_secret_expires_at: Optional[str] = None
    """Set while a rotated-out secret still signs as a second `v1`; absent otherwise."""
    timeout_seconds: Optional[float] = None


class PostCallWebhook(APIModel):
    url: str
    has_secret: Optional[bool] = None
    """Whether a signing secret is configured; the value itself is never returned."""
    previous_secret_expires_at: Optional[str] = None
    """Set while a rotated-out secret still signs as a second `v1`; absent otherwise."""


class AgentWebhooksConfig(APIModel):
    conversation_init: Optional[ConversationInitWebhook] = None
    post_call: Optional[list[PostCallWebhook]] = None


class AgentKnowledgeSourceSnapshot(APIModel):
    knowledge_source_id: str
    name: Optional[str] = None
    file_name: Optional[str] = None
    revision_number: Optional[int] = None
    """
    The revision this config pins. On the draft it is the source's current revision as
    of the last save; on a published version it is the revision frozen at publish time,
    which is the one live calls retrieve from.
    """
    chunk_count: Optional[int] = None
    size_bytes: Optional[int] = None


class AgentKnowledgeBaseConfig(APIModel):
    enabled: Optional[bool] = None
    knowledge_source_ids: Optional[list[str]] = None
    knowledge_sources: Optional[list[AgentKnowledgeSourceSnapshot]] = None
    """
    Read-only: one entry per attached knowledge source, in knowledge_source_ids order,
    with the name, file name, pinned revision_number, chunk count and size stored in
    this config. Not accepted on write: to send a GET knowledge_base back in PATCH, drop
    this field first, or the request is rejected with 422.
    """


class AgentAnalysisSummaryConfig(APIModel):
    enabled: Optional[bool] = None
    prompt: Optional[str] = None
    language: Optional[
        Union[
            Literal[
                "en",
                "ja",
                "zh",
                "ko",
                "es",
                "fr",
                "de",
                "pt",
                "it",
                "nl",
                "ar",
                "hi",
                "id",
                "tr",
                "ru",
                "bg",
                "sr",
                "hr",
                "cs",
                "sk",
                "pl",
                "uk",
                "ro",
                "hu",
                "el",
                "sv",
                "da",
                "no",
                "fi",
                "et",
                "lv",
                "lt",
                "ca",
                "he",
                "fa",
                "ur",
                "kk",
                "ka",
                "hy",
                "bn",
                "ta",
                "te",
                "kn",
                "mr",
                "gu",
                "pa",
                "ne",
                "th",
                "vi",
                "ms",
                "tl",
                "af",
            ],
            str,
        ]
    ] = None


class AgentAnalysisDataField(APIModel):
    name: str
    type: Optional[Union[Literal["boolean", "text", "number", "enum"], str]] = None
    description: Optional[str] = None
    enum_options: Optional[list[str]] = None


class AgentAnalysisCriterion(APIModel):
    name: str
    description: Optional[str] = None


class AgentAnalysisConfig(APIModel):
    summary: Optional[AgentAnalysisSummaryConfig] = None
    data_fields: Optional[list[AgentAnalysisDataField]] = None
    criteria: Optional[list[AgentAnalysisCriterion]] = None


class AgentGuardrailsConfig(APIModel):
    focus: Optional[bool] = None
    manipulation: Optional[bool] = None
    pre_tool_speech: Optional[bool] = None


class AgentContextConfig(APIModel):
    """
    Facts the platform tells the agent on its own, one switch per fact. The same
    mechanism as a guardrail with the opposite sign: a guardrail is a prompt addition
    that constrains, a context switch is one that informs.
    """

    current_time: Optional[bool] = None


class AgentLLMCustomConfigRedacted(APIModel):
    """
    Read entity: the stored api_key never leaves the collection. The headers read back
    as stored, like the non-credential headers of a webhook tool.
    """

    base_url: str
    model: str
    api_key: Any = None
    headers: Optional[dict[str, str]] = None


class AgentLLMParallel(APIModel):
    kick_in_ms: Optional[int] = None


class AgentLLMFallbackModelRedacted(APIModel):
    model: Optional[
        Union[
            Literal[
                "google/gemini-3.5-flash-lite",
                "google/gemini-3.6-flash",
                "google/gemini-3.8-flash",
                "google/gemini-3.6-flash-priority",
                "google/gemini-3.8-flash-priority",
                "google/gemini-3.5-flash-lite-priority",
                "google/gemini-4-hydrogen",
                "google/gemini-4-neon",
                "google/gemini-4-hydrogen-priority",
                "google/gemini-4-neon-priority",
                "google/gemini-2.5-flash",
                "google/gemma-4-26b-a4b-it",
                "anthropic/claude-haiku-4.5",
                "anthropic/claude-sonnet-4.6",
                "anthropic/claude-sonnet-5.5",
                "anthropic/claude-opus-5.5",
                "anthropic/claude-fable-5.1",
                "anthropic/claude-fable-5.2",
                "openai/gpt-5.6-luna",
                "openai/gpt-6-luna",
                "openai/gpt-5",
                "openai/gpt-6.1-sol",
                "openai/gpt-6.1-terra",
                "openai/gpt-6-astra",
                "openai/gpt-6.2-sol",
                "openai/gpt-4o",
                "openai/gpt-4.1",
                "openai/gpt-5.6-luna-fast",
                "openai/gpt-6-luna-fast",
                "openai/gpt-6.1-terra-fast",
                "openai/gpt-6.1-sol-fast",
                "openai/gpt-6-astra-fast",
                "openai/gpt-6.2-sol-fast",
                "openai/gpt-4o-fast",
                "openai/gpt-4.1-fast",
            ],
            str,
        ]
    ] = None
    custom: Optional[AgentLLMCustomConfigRedacted] = None
    ttft_timeout_ms: Optional[int] = None
    total_timeout_ms: Optional[int] = None
    parallel: Optional[AgentLLMParallel] = None


class AgentLLMTimeouts(APIModel):
    """How long one model gets per reply (manual only), read model."""

    ttft_timeout_ms: Optional[int] = None
    total_timeout_ms: Optional[int] = None


class AgentLLMFallbackRedacted(APIModel):
    mode: Optional[Union[Literal["platform", "manual", "off"], str]] = None
    models: Optional[list[AgentLLMFallbackModelRedacted]] = None
    primary: Optional[AgentLLMTimeouts] = None


class AgentLLMConfigRedacted(APIModel):
    model: Optional[
        Union[
            Literal[
                "google/gemini-3.5-flash-lite",
                "google/gemini-3.6-flash",
                "google/gemini-3.8-flash",
                "google/gemini-3.6-flash-priority",
                "google/gemini-3.8-flash-priority",
                "google/gemini-3.5-flash-lite-priority",
                "google/gemini-4-hydrogen",
                "google/gemini-4-neon",
                "google/gemini-4-hydrogen-priority",
                "google/gemini-4-neon-priority",
                "google/gemini-2.5-flash",
                "google/gemma-4-26b-a4b-it",
                "anthropic/claude-haiku-4.5",
                "anthropic/claude-sonnet-4.6",
                "anthropic/claude-sonnet-5.5",
                "anthropic/claude-opus-5.5",
                "anthropic/claude-fable-5.1",
                "anthropic/claude-fable-5.2",
                "openai/gpt-5.6-luna",
                "openai/gpt-6-luna",
                "openai/gpt-5",
                "openai/gpt-6.1-sol",
                "openai/gpt-6.1-terra",
                "openai/gpt-6-astra",
                "openai/gpt-6.2-sol",
                "openai/gpt-4o",
                "openai/gpt-4.1",
                "openai/gpt-5.6-luna-fast",
                "openai/gpt-6-luna-fast",
                "openai/gpt-6.1-terra-fast",
                "openai/gpt-6.1-sol-fast",
                "openai/gpt-6-astra-fast",
                "openai/gpt-6.2-sol-fast",
                "openai/gpt-4o-fast",
                "openai/gpt-4.1-fast",
            ],
            str,
        ]
    ] = None
    custom: Optional[AgentLLMCustomConfigRedacted] = None
    fallback: Optional[AgentLLMFallbackRedacted] = None


class AgentVariablesConfig(APIModel):
    """
    Defaults for `{{name}}` placeholders and what a placeholder without a value does.
    """

    defaults: Optional[dict[str, Union[str, int, float, bool]]] = None
    on_missing: Optional[Union[Literal["keep", "empty", "reject"], str]] = None


class AgentConfig(APIModel):
    agent_id: str
    config_hash: str
    """
    Opaque content hash of this configuration as stored. On a draft it is the
    config_hash the next publish gives the version, so it equals the live version's
    config_hash when nothing is unpublished. Pass it to Publish Agent as
    expected_config_hash.
    """
    prompt: AgentPromptConfigView
    voice: AgentVoiceConfig
    asr: AgentAsrConfig
    conversation: AgentConversationConfig
    tools: AgentToolsConfig
    webhooks: AgentWebhooksConfig
    knowledge_base: AgentKnowledgeBaseConfig
    analysis: AgentAnalysisConfig
    guardrails: AgentGuardrailsConfig
    context: AgentContextConfig
    llm: AgentLLMConfigRedacted
    variables: Optional[AgentVariablesConfig] = None
    updated_at: str


class AgentSessionKeypadMenu(APIModel):
    """
    How the keypad menu of an inbound phone call ended. `outcome` is `selected` when the
    caller chose an option, `no_input` or `no_match` when no attempt got a valid choice
    (the last one had no input, or input matching no option), and `skipped` when the
    menu could not run (a resumed conversation or no SIP caller). `value` is what the
    menu variable received: the chosen option's value, or the fallback value when the
    caller never made a valid choice.
    """

    outcome: Union[Literal["selected", "no_input", "no_match", "skipped"], str]
    variable: str
    value: str
    key: Optional[str] = None
    input: Optional[Union[Literal["dtmf", "speech"], str]] = None
    attempts: Optional[int] = None
    completed_at: Optional[str] = None


class AgentSessionSilenceWindow(APIModel):
    """One stretch of a session that was billed at the silence rate."""

    started_at: str
    """
    When the discount began, as an RFC 3339 timestamp in UTC: the moment neither side
    had spoken for 10 seconds, or the start of the billed seconds when the silence was
    already running.
    """
    ended_at: str
    """
    When it ended, as an RFC 3339 timestamp in UTC: the moment either side spoke again,
    or the end of the seconds billed at the agent rate (the end of the session, the
    agent leaving, or the moment a transfer connected the caller to a person).
    """


class LLMMessageTokenCost(APIModel):
    model: Optional[str]
    rate_version: Optional[str]
    category: Union[
        Literal["input", "cache_read", "cache_write_5m", "cache_write_1h", "output"],
        str,
    ]
    tokens: Optional[int]
    rate_per_million: Optional[str]
    cost_usd: Optional[str]
    occurred_at: Optional[str] = None


class LLMMessageUsage(APIModel):
    message_generation_id: Optional[str] = None
    turn_id: Optional[int] = None
    status: Union[Literal["complete", "pending", "unavailable"], str]
    billing_mode: Union[Literal["tokens", "included", "legacy"], str]
    call_count: Optional[int] = None
    unbilled_call_count: Optional[int] = None
    usage_complete: Optional[bool] = None
    call_ids: Optional[list[str]] = None
    cost_usd: Optional[str] = None
    billable_cost_usd: Optional[str] = None
    known_cost_usd: Optional[str] = None
    tokens: Optional[list[LLMMessageTokenCost]] = None


class AgentSessionLlmCustomRef(APIModel):
    base_url: str
    model: str


class AgentSessionLlmModelRef(APIModel):
    """
    A model as the agent config names it: a platform model id in `model`, or a customer
    endpoint in `custom` (never its key).
    """

    model: Optional[str] = None
    custom: Optional[AgentSessionLlmCustomRef] = None


class AgentSessionMessageItem(APIModel):
    """One transcript message; system messages never surface here."""

    id: Optional[str] = None
    runtime_message_id: Optional[str] = None
    message_generation_id: Optional[str] = None
    llm_usage: Optional[LLMMessageUsage] = None
    type: Optional[Literal["message"]] = None
    role: Union[Literal["user", "assistant"], str]
    content: str
    input_medium: Optional[Literal["dtmf"]] = None
    fallback_reason: Optional[Literal["llm_error"]] = None
    answered_by_model: Optional[AgentSessionLlmModelRef] = None
    turn_id: Optional[int] = None
    created_at: Optional[str] = None
    """
    When the message was written to the session record, which is the order of the items.
    It is not when the message was said. An agent message is written once the agent has
    finished saying it, and a user message about a second after the user stopped
    speaking, once the platform has decided that their turn is over. `started_at` and
    `ended_at` are when the message was said.
    """
    started_at: Optional[str] = None
    """
    When the message started to be said. Agent messages: the moment the platform began
    to play its first audio (for a reply sent as text, the moment its first text was
    sent). User messages: the first sound the platform heard in the user's turn. That
    can be several seconds before the words of the message, for example when the user
    said a short "okay" first, or "hello" as they picked up, which is not part of the
    message's text. Do not use it to measure how long the user spoke. On a session whose
    `voice.engine` is `live3`, an agent message starts where the user began to hear the
    agent answer after they stopped speaking: a short word of the voice's own ("Okay,")
    counts, even with a pause before the message's text, so it can be up to 2 seconds
    before that text. Null on a user message that was typed or entered on the keypad, on
    a line the agent did not say through its voice or its reply stream, on the messages
    of a `live3` session that the fallback voice said or that were sent as text, and on
    sessions recorded before the field existed.
    """
    ended_at: Optional[str] = None
    """
    When the message stopped being said. Agent messages: the end of its audio, which
    includes the short silence the voice leaves at the end (about half a second, up to a
    second after a very long reply), or the moment its sound stopped when the message
    was interrupted. On a session whose `voice.engine` is `live3` it is the end of the
    agent's last sound, which fades out, so 0.1 to 0.5 seconds of it can be too faint to
    hear. User messages: the user's last sound before the platform decided that their
    turn was over. How long a user waited for the agent is the agent message's
    `started_at` minus the `ended_at` of the user message before it. Null in the same
    cases as `started_at`, and either of the two can be null on its own.
    """
    interrupted: Optional[bool] = None
    """
    True when this assistant reply was cut off before it finished; `content` is then
    roughly the part that was spoken and may run a few words past the point where
    playback stopped. Null on complete replies, on user messages and on messages from
    before the field existed (it is never false).
    """
    interrupted_by: Optional[str] = None
    """
    What cut the reply off, set together with `interrupted`: `user_speech` (the caller
    talked over it), `user_message` (the user typed a message), `keypad` (a key press),
    `client` (your client sent an interrupt), `session_end` (the session ended
    mid-reply, for example the caller hung up). New values may be added, so treat
    unknown values as an unspecified cause. Null when `interrupted` is null, and on
    older cut-off replies that did not record a cause.
    """


class AgentSessionToolCallItem(APIModel):
    """
    Tool invocation, mirroring the realtime `tool.started` event; `call_id` matches the
    SDK event's callId, so live UIs and history line up.
    """

    type: Optional[Literal["tool_call"]] = None
    call_id: str
    tool_name: str
    tool_source: Optional[str] = None
    input: str
    transfer_id: Optional[str] = None
    """
    Set when the agent made this tool call on a warm transfer's consult call, the call
    to the transfer destination while the caller is on hold. It is the `call_id` of that
    transfer item. Null for a tool call made in the conversation with the caller.
    """
    turn_id: Optional[int] = None
    created_at: Optional[str] = None


class AgentSessionTransferMessage(APIModel):
    """
    One line of a warm transfer's private consult call: `assistant` is the agent
    briefing, `transfer_target` the person it dialed.
    """

    role: Union[Literal["assistant", "transfer_target"], str]
    content: str
    created_at: Optional[str] = None
    """
    When the line was written to the session record. An `assistant` line is written once
    the agent has finished saying it, so this is after the end of its speech:
    `started_at` is when the agent started to speak.
    """
    started_at: Optional[str] = None
    """
    `assistant` lines: when the agent started to say it on the consult call, the moment
    the platform began to play its first audio. Measure the wait between the transfer's
    `answered_at` and the agent's briefing to this time, not to `created_at`. Null on
    `transfer_target` lines and on sessions recorded before the field existed.
    """
    ended_at: Optional[str] = None
    """
    `assistant` lines: when the agent stopped saying it, the end of its audio, which
    includes the short silence the voice leaves at the end (about half a second), or the
    moment its sound stopped when it was interrupted. Null in the same cases as
    `started_at`.
    """


class AgentSessionTransferItem(APIModel):
    """
    One transfer attempt. `call_id` matches its `_transfer_call` tool_call item. A warm
    transfer's consult call (the caller on hold meanwhile) is in `messages`, never in
    the caller's message items. `merged` and `referred` succeeded, and `outcome` is null
    while the attempt runs.
    """

    type: Optional[Literal["transfer"]] = None
    call_id: str
    destination: str
    destination_type: Union[Literal["phone", "sip"], str]
    target: str
    mode: Union[Literal["cold", "warm"], str]
    warm_connect: Optional[Union[Literal["confirm", "briefing", "direct"], str]] = None
    outcome: Optional[
        Union[
            Literal[
                "merged",
                "referred",
                "dial_failed",
                "declined",
                "voicemail",
                "ivr",
                "consult_closed",
                "consult_timeout",
                "merge_failed",
                "refer_failed",
                "caller_hangup",
                "cancelled",
                "unavailable",
            ],
            str,
        ]
    ] = None
    sip_status: Optional[int] = None
    """
    dial_failed and refer_failed: the final SIP response code the carrier gave. Null
    when it gave none.
    """
    sip_reason: Optional[str] = None
    """
    dial_failed and refer_failed: the reason text the carrier or SIP server sent with
    sip_status, verbatim, for example `Proxy Authentication Required`. Null when it sent
    none.
    """
    dial_status: Optional[Union[Literal["busy", "no_answer", "failed"], str]] = None
    """
    dial_failed and refer_failed: why the transfer target could not be reached,
    classified from sip_status the same way as an outbound call's dial_status.
    """
    decline_reason: Optional[str] = None
    """
    declined: the agent's summary of why the transfer target declined. Null when none
    was given. What they actually said is in messages.
    """
    consult_end_reason: Optional[
        Union[Literal["transfer_target_hangup", "connection_lost"], str]
    ] = None
    """
    consult_closed: how the consult call ended before the caller was connected. Null
    when it cannot be told.
    """
    hold_started_at: Optional[str] = None
    hold_ended_at: Optional[str] = None
    dial_started_at: Optional[str] = None
    answered_at: Optional[str] = None
    ended_at: Optional[str] = None
    transferred_call_ended_at: Optional[str] = None
    """
    merged and referred: when the call between the caller and the transfer target ended.
    Null while it is still on. A cold transfer waits for the carrier's call record (up
    to about an hour) and stays null on imported SIP numbers.
    """
    transferred_call_duration_seconds: Optional[int] = None
    """
    merged and referred: how long the caller talked with the transfer target. Warm: from
    ended_at to transferred_call_ended_at. Cold: the carrier's call record, 0 when the
    target never really answered.
    """
    transferred_call_end_reason: Optional[
        Union[
            Literal[
                "caller_hangup",
                "transfer_target_hangup",
                "conversation_timeout",
                "connection_lost",
            ],
            str,
        ]
    ] = None
    """
    merged: how the call between the caller and the transfer target ended.
    caller_hangup: the caller hung up (on an outbound call, the person the agent
    called). transfer_target_hangup: the transfer target hung up. conversation_timeout:
    the call reached the agent's maximum call duration, counted from the start of the
    call. connection_lost: a line dropped, nobody hung up. Null when it cannot be told,
    and always null on a cold transfer.
    """
    messages: Optional[list[AgentSessionTransferMessage]] = None
    created_at: Optional[str] = None


class AgentSessionToolErrorDetail(APIModel):
    """
    A failed tool call's structured reason, beside the `error` string. Only
    `_transfer_call` fills it so far: `status_code` is then why the transfer did not
    connect (not_placed, busy, no_answer, declined, voicemail, ivr, hung_up,
    merge_failed or caller_hangup, the last when the caller hung up during the
    transfer). The gateway's keys, forwarded as they are.
    """

    status_code: str
    sip_status: Optional[int] = None
    status_message: str


class AgentSessionToolResultItem(APIModel):
    """
    Tool outcome (`tool.completed`/`tool.failed` twin). A call that never resolved
    (session died mid-flight) has no result item.
    """

    type: Optional[Literal["tool_result"]] = None
    call_id: str
    tool_name: str
    tool_source: Optional[str] = None
    status: Union[Literal["completed", "failed"], str]
    output: Optional[str] = None
    output_truncated: Optional[bool] = None
    error: Optional[str] = None
    error_detail: Optional[AgentSessionToolErrorDetail] = None
    rejected_by: Optional[Literal["parameter_validation"]] = None
    transfer_id: Optional[str] = None
    """
    Set when the agent made this tool call on a warm transfer's consult call, the call
    to the transfer destination while the caller is on hold. It is the `call_id` of that
    transfer item. Null for a tool call made in the conversation with the caller.
    """
    latency_ms: Optional[int] = None
    turn_id: Optional[int] = None
    created_at: Optional[str] = None


class AgentSessionAnalysisDataValue(APIModel):
    name: str
    type: Union[Literal["boolean", "text", "number", "enum"], str]
    value: Optional[Union[bool, float, str]] = None
    rationale: Optional[str] = None


class AgentSessionAnalysisCriterionResult(APIModel):
    name: str
    result: Union[Literal["success", "failure", "unknown"], str]
    rationale: Optional[str] = None


class AgentSessionAnalysisResult(APIModel):
    """The post-call analysis of the session."""

    status: Union[Literal["queued", "running", "completed", "skipped", "error"], str]
    summary: Optional[str] = None
    data: Optional[list[AgentSessionAnalysisDataValue]] = None
    criteria_results: Optional[list[AgentSessionAnalysisCriterionResult]] = None
    error: Optional[str] = None
    """error: why the analysis failed. Null for every other status."""
    transcript_incomplete: Optional[bool] = None
    """
    True when the transcript still looked cut short after the analysis waited for it, so
    the summary, data and criteria may rest on an incomplete conversation. Can be true
    for completed and skipped.
    """
    finished_at: Optional[str] = None
    """
    When the analysis finished, as an RFC 3339 timestamp in UTC, for example
    `2026-07-20T06:05:07.250000Z`. Null while it has not finished.
    """


class AgentSessionLlmEndpointError(APIModel):
    """
    One failed reply from the customer's own LLM endpoint, after the platform's single
    retry within the request, or one reply the model's provider refused (a platform
    model's included).

    - http_error: the endpoint answered with a non-2xx status.
    - timeout: no response within the request timeout.
    - connection_error: the request got no answer. `reason` is dns_failed,
      connection_refused, connection_reset, tls_failed, address_not_allowed
      (an address the platform does not call) or unknown.
    - invalid_response: a 2xx response that was not a usable reply. `reason`
      is not_event_stream (a streamed request answered with something else),
      stream_incomplete (the stream ended without a finish_reason, usage or
      output), empty_reply (no text and no tool call), refused (the model's
      provider finished the reply as a refusal, a content filter or a policy
      block: `response_body` is what it said) or unknown.
    """

    occurred_at: Optional[str] = None
    turn_id: Optional[int] = None
    type: Union[
        Literal["http_error", "timeout", "connection_error", "invalid_response"], str
    ]
    reason: Optional[
        Union[
            Literal[
                "dns_failed",
                "connection_refused",
                "connection_reset",
                "tls_failed",
                "address_not_allowed",
                "not_event_stream",
                "stream_incomplete",
                "empty_reply",
                "refused",
                "unknown",
            ],
            str,
        ]
    ] = None
    status_code: Optional[int] = None
    response_body: Optional[str] = None
    duration_ms: Optional[int] = None
    consecutive_failures: int


class AgentSessionLlmFallback(APIModel):
    """
    One move of a reply to another model.

    - error: the model failed the request.
    - timeout: no reply within the platform's own time limit (outside manual;
      in manual every model has a first-token limit, 5 seconds when not set).
    - ttft_timeout: no first token within the model's `ttft_timeout_ms`.
    - total_timeout: the reply, nothing of it spoken yet, not finished within
      the model's `total_timeout_ms`.
    - empty: the model's response stream broke off with no output and no end
      signal (a provider failure). A reply the model finished with nothing in
      it is the agent staying silent, not a fallback.
    - refused: the model's provider finished the reply as a refusal with no
      output (a content filter or a policy block), and the next model was
      asked instead.
    - kick_in: running in parallel, the first fallback's reply was used
      because the agent's own model had no first token within `kick_in_ms`.
    """

    occurred_at: Optional[str] = None
    turn_id: Optional[int] = None
    from_: AgentSessionLlmModelRef = Field(alias="from")
    to: AgentSessionLlmModelRef
    reason: Union[
        Literal[
            "error",
            "timeout",
            "ttft_timeout",
            "total_timeout",
            "empty",
            "refused",
            "kick_in",
        ],
        str,
    ]


class AgentSessionEngineRef(APIModel):
    """What a session speaks with, in the terms of the agent's `voice` settings."""

    engine: Union[Literal["fish_tts", "live3"], str]
    tts_model: Optional[str] = None
    voice_id: Optional[str] = None


class AgentSessionEngineFallback(APIModel):
    """
    One time the session did not speak with the speech engine or the voice its agent is
    set up with. `from` is what it was set up with, `to` is what spoke instead.

    - unsupported_language: the speech engine does not speak the session's
      language in the agent's voice, so the whole session was spoken by the
      agent's text-to-speech model. live3 speaks English, and in a Voice
      Library voice or a clone also Japanese, Chinese, Korean, Spanish,
      French, German and Portuguese. Its own voices speak English only.
      `detail` is the session's language.
    - invalid_config: the speech engine refused the agent's voice settings,
      so the whole session was spoken by the agent's text-to-speech model.
      `message` is what the engine said. A voice the engine cannot use is one
      of them, and `detail` then names the cause (for example no_clip,
      too_short or not_found).
    - engine_unavailable: the speech engine was not available, when the
      session started or from `occurred_at` during it. Replies from
      `occurred_at` on were spoken by the agent's text-to-speech model, which
      is the whole session when the engine could not take it.
    - voice_unusable: on older sessions only. The speech engine could not
      use the agent's voice, so the session stayed on the engine and spoke in
      the voice `to` names. When the cause is the voice itself, `detail`
      names it (for example no_transcript, too_long, text_mismatch, no_clip
      or not_found) and `message` is what the engine said. Such a session is
      now spoken by the agent's text-to-speech model and reported as
      invalid_config.
    """

    occurred_at: Optional[str] = None
    from_: AgentSessionEngineRef = Field(alias="from")
    to: AgentSessionEngineRef
    reason: Union[
        Literal[
            "unsupported_language",
            "invalid_config",
            "engine_unavailable",
            "voice_unusable",
        ],
        str,
    ]
    detail: Optional[str] = None
    message: Optional[str] = None


class AgentSessionLatencySummary(APIModel):
    """
    First-response latency of one turn, in whole milliseconds; null when it could not be
    measured.
    """

    eou_ms: Optional[int] = None
    """Delay of the end-of-utterance decision."""
    llm_ms: Optional[int] = None
    """LLM time to first token."""
    tts_ms: Optional[int] = None
    """Speech synthesis time to first audio byte."""
    voice_to_voice_ms: Optional[int] = None
    """From the caller finishing speaking to the first agent audio."""


class AgentSessionTurn(APIModel):
    """
    What the platform measured for one conversation turn. The turn's messages are in
    `items`, matched by `turn_id`.
    """

    turn_id: int
    latency_summary: Optional[AgentSessionLatencySummary] = None


class AgentSession(APIModel):
    session_id: str
    agent_id: str
    agent_name: str
    name: Optional[str] = None
    end_user_id: Optional[str] = None
    status: Union[Literal["pending", "active", "completed", "failed", "unknown"], str]
    end_reason: Optional[
        Union[
            Literal[
                "user_hangup",
                "api_hangup",
                "agent_hangup",
                "escalated",
                "conversation_timeout",
                "heartbeat_timeout",
                "agent_join_timeout",
                "internal_error",
                "llm_endpoint_failure",
                "room_join_timeout",
                "cancelled",
                "dial_failed",
                "call_rejected",
                "out_of_credit",
            ],
            str,
        ]
    ] = None
    conversation_status: str
    """
    How the conversation went, derived from `status` and `end_reason`. Current values:
    `active` is still going; `resolved` ended normally, which does not mean the caller's
    problem was solved; `escalated` was transferred to a person; `missed` is a call
    nobody connected to, or one the caller left before the agent started; `error` is a
    conversation the platform ended because something failed. New values may be added,
    so treat an unknown value as a status you do not recognise rather than an error.
    Filter the list with `conversation_status`, which accepts only the values above.
    """
    rejection_reason: Optional[
        Union[
            Literal[
                "missing_dynamic_variables",
                "agent_not_published",
                "number_unassigned",
                "number_not_active",
                "out_of_credit",
                "concurrency_limit_exceeded",
            ],
            str,
        ]
    ] = None
    """
    Why an inbound phone call was refused before entering a session (when end_reason is
    call_rejected). Null on all other sessions.
    """
    rejection_detail: Optional[str] = None
    """
    Human-readable detail for rejection_reason when extra context is available, such as
    missing dynamic variable names or phone number status. Null when no extra context
    applies. Intended for display, wording is not guaranteed to stay stable.
    """
    source: Union[Literal["api_key", "dashboard", "public", "phone", "whatsapp"], str]
    direction: Optional[Union[Literal["inbound", "outbound"], str]] = None
    dial_status: Optional[
        Union[Literal["answered", "busy", "no_answer", "failed"], str]
    ] = None
    dial_sip_status: Optional[int] = None
    """
    busy, no_answer and failed: the final SIP response code the carrier or your SIP
    trunk gave to the outbound dial. Null on an answered call and when it gave none.
    """
    dial_sip_reason: Optional[str] = None
    """
    The reason text the carrier or your SIP trunk sent with dial_sip_status, verbatim,
    for example `Busy here`. Null when it sent none.
    """
    answered_by: Optional[Union[Literal["human", "voicemail", "unknown"], str]] = None
    caller_number: Optional[str] = None
    caller_id_withheld: Optional[bool] = None
    dialed_number: Optional[str] = None
    sip_call_id: Optional[str] = None
    call_sid: Optional[str] = None
    timezone: Optional[str] = None
    created_at: str
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    duration_seconds: Optional[int] = None
    silence_duration_seconds: Optional[int] = None
    """
    Seconds of the session that were billed at the silence rate: of every stretch in
    which neither side spoke, the part past its first 10 seconds. They are part of the
    billed agent seconds. Null when none were: the session had no such silence, is not
    billed yet, or is priced by an Enterprise contract, which bills silence as the
    contract says.
    """
    silence_saved_amount: Optional[str] = None
    """
    What the silence rate took off the session's bill, in USD as a decimal string with
    six decimals, for example `0.066500`: the price of silence_duration_seconds at the
    session's own agent minute, less what they were billed. Null whenever
    silence_duration_seconds is null.
    """
    participant_identity: Optional[str] = None
    agent_participant_identity: Optional[str] = None
    agent_joined_at: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None
    content_purged_at: Optional[str] = None
    keypad_menu: Optional[AgentSessionKeypadMenu] = None
    silence_windows: Optional[list[AgentSessionSilenceWindow]] = None
    """
    The stretches of the session that were billed at the silence rate, oldest first,
    never overlapping. Each lies inside the seconds billed at the agent rate. Their time
    adds up to silence_duration_seconds in whole seconds, except for a silence whose
    position was not recorded, which has no window. Empty when silence_duration_seconds
    is null.
    """
    unattributed_llm_usage: Optional[list[LLMMessageUsage]] = None
    items: Optional[
        list[
            Annotated[
                Union[
                    AgentSessionMessageItem,
                    AgentSessionToolCallItem,
                    AgentSessionTransferItem,
                    AgentSessionToolResultItem,
                ],
                one_of(
                    "type",
                    {
                        "message": AgentSessionMessageItem,
                        "tool_call": AgentSessionToolCallItem,
                        "transfer": AgentSessionTransferItem,
                        "tool_result": AgentSessionToolResultItem,
                    },
                ),
            ]
        ]
    ] = None
    analysis: Optional[AgentSessionAnalysisResult] = None
    llm_endpoint_errors: Optional[list[AgentSessionLlmEndpointError]] = None
    llm_fallbacks: Optional[list[AgentSessionLlmFallback]] = None
    engine_fallbacks: Optional[list[AgentSessionEngineFallback]] = None
    turns: Optional[list[AgentSessionTurn]] = None
    """
    Per-turn latency, ascending by `turn_id`. Only returned when `include=turns` is set;
    null otherwise. A turn's messages and tool calls are in `items` with the same
    `turn_id`.
    """


class AgentSessionSummary(APIModel):
    """
    One list row: lifecycle facts only — the conversation timeline lives on the detail
    endpoint (Retell-style thin list).
    """

    session_id: str
    agent_id: str
    agent_name: str
    name: Optional[str] = None
    end_user_id: Optional[str] = None
    status: Union[Literal["pending", "active", "completed", "failed", "unknown"], str]
    end_reason: Optional[
        Union[
            Literal[
                "user_hangup",
                "api_hangup",
                "agent_hangup",
                "escalated",
                "conversation_timeout",
                "heartbeat_timeout",
                "agent_join_timeout",
                "internal_error",
                "llm_endpoint_failure",
                "room_join_timeout",
                "cancelled",
                "dial_failed",
                "call_rejected",
                "out_of_credit",
            ],
            str,
        ]
    ] = None
    conversation_status: str
    """
    How the conversation went, derived from `status` and `end_reason`. Current values:
    `active` is still going; `resolved` ended normally, which does not mean the caller's
    problem was solved; `escalated` was transferred to a person; `missed` is a call
    nobody connected to, or one the caller left before the agent started; `error` is a
    conversation the platform ended because something failed. New values may be added,
    so treat an unknown value as a status you do not recognise rather than an error.
    Filter the list with `conversation_status`, which accepts only the values above.
    """
    rejection_reason: Optional[
        Union[
            Literal[
                "missing_dynamic_variables",
                "agent_not_published",
                "number_unassigned",
                "number_not_active",
                "out_of_credit",
                "concurrency_limit_exceeded",
            ],
            str,
        ]
    ] = None
    """
    Why an inbound phone call was refused before entering a session (when end_reason is
    call_rejected). Null on all other sessions.
    """
    rejection_detail: Optional[str] = None
    """
    Human-readable detail for rejection_reason when extra context is available, such as
    missing dynamic variable names or phone number status. Null when no extra context
    applies. Intended for display, wording is not guaranteed to stay stable.
    """
    source: Union[Literal["api_key", "dashboard", "public", "phone", "whatsapp"], str]
    direction: Optional[Union[Literal["inbound", "outbound"], str]] = None
    dial_status: Optional[
        Union[Literal["answered", "busy", "no_answer", "failed"], str]
    ] = None
    dial_sip_status: Optional[int] = None
    """
    busy, no_answer and failed: the final SIP response code the carrier or your SIP
    trunk gave to the outbound dial. Null on an answered call and when it gave none.
    """
    dial_sip_reason: Optional[str] = None
    """
    The reason text the carrier or your SIP trunk sent with dial_sip_status, verbatim,
    for example `Busy here`. Null when it sent none.
    """
    answered_by: Optional[Union[Literal["human", "voicemail", "unknown"], str]] = None
    caller_number: Optional[str] = None
    caller_id_withheld: Optional[bool] = None
    dialed_number: Optional[str] = None
    sip_call_id: Optional[str] = None
    call_sid: Optional[str] = None
    timezone: Optional[str] = None
    created_at: str
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    duration_seconds: Optional[int] = None
    silence_duration_seconds: Optional[int] = None
    """
    Seconds of the session that were billed at the silence rate: of every stretch in
    which neither side spoke, the part past its first 10 seconds. They are part of the
    billed agent seconds. Null when none were: the session had no such silence, is not
    billed yet, or is priced by an Enterprise contract, which bills silence as the
    contract says.
    """
    silence_saved_amount: Optional[str] = None
    """
    What the silence rate took off the session's bill, in USD as a decimal string with
    six decimals, for example `0.066500`: the price of silence_duration_seconds at the
    session's own agent minute, less what they were billed. Null whenever
    silence_duration_seconds is null.
    """
    participant_identity: Optional[str] = None
    agent_participant_identity: Optional[str] = None
    agent_joined_at: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None
    content_purged_at: Optional[str] = None
    keypad_menu: Optional[AgentSessionKeypadMenu] = None


class AgentSessionToken(APIModel):
    """
    Wire twin of @fishaudio/agent-protocol `SessionToken` (session.ts); keep in sync.
    """

    session_id: str
    expires_at: str
    max_duration_seconds: int
    transport: Literal["livekit"]
    livekit_url: str
    token: str


class KnowledgeSource(APIModel):
    knowledge_source_id: str
    workspace_id: str
    name: str
    description: Optional[str] = None
    folder_id: Optional[str] = None
    """
    The knowledge folder this source is in; null at the root. Folders are managed with
    `/v1/agent/knowledge-folders`.
    """
    file_name: str
    size_bytes: int
    chunk_count: int
    revision_number: int
    """
    Increments every time the content is replaced. Drafts always use the newest
    revision; published versions pin the revision current at publish time.
    """
    created_at: str
    updated_at: str
    content: str
    """The full current text content."""


class PhoneCall(APIModel):
    session_id: str
    status: Optional[Literal["queued"]] = None
