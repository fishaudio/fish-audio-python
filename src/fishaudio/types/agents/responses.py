# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""What the methods of ``client.agents`` return."""

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import Field

from fishaudio.core.models import APIModel, one_of


class AgentOrbAvatar(APIModel):
    type: Literal["orb"]
    color_1: str
    """Primary orb gradient color as a 6-digit hex value (e.g. `#7cc4ff`)."""
    color_2: str
    """Secondary orb gradient color as a 6-digit hex value (e.g. `#0a3f8f`)."""


class AgentImageAvatar(APIModel):
    type: Literal["image"]
    url: str
    """
    HTTPS image URL displayed in place of the default avatar (`https://` only, no
    embedded credentials or whitespace, up to 2,048 characters).
    """


class AgentTemplateRef(APIModel):
    """Where an agent came from: the template and the template revision."""

    key: str
    """Identifier of the template the agent was created from."""
    version: int
    """Template revision the agent was created from."""


class Agent(APIModel):
    agent_id: str
    workspace_id: str
    name: str
    description: Optional[str] = None
    status: Union[Literal["active", "archived"], str]
    publication_state: Union[Literal["live", "draft"], str]
    """
    `live` once at least one version is published; `draft` agents cannot take sessions
    yet.
    """
    public_enabled: Optional[bool] = None
    allowed_origins: Optional[list[str]] = None
    restrict_origins: Optional[bool] = None
    """
    Whether public access is limited to `allowed_origins`. When false, any origin can
    start a public session.
    """
    overrides_allowed: Optional[
        list[
            Union[
                Literal[
                    "first_message",
                    "system_prompt",
                    "voice_id",
                    "language",
                    "asr.model",
                    "llm.fallback",
                ],
                str,
            ]
        ]
    ] = None
    """
    What a visitor without an API key may override when the agent is public: `voice_id`
    lets it pick the voice (`overrides.voice.voice_id`), `language` the language
    (`overrides.voice.speaking_language`). Sessions created with an API key are not
    limited by this list. `first_message`, `system_prompt`, `asr.model` and
    `llm.fallback` are deprecated: still accepted and returned, they no longer do
    anything.
    """
    avatar: Optional[
        Annotated[
            Union[AgentOrbAvatar, AgentImageAvatar],
            one_of("type", {"orb": AgentOrbAvatar, "image": AgentImageAvatar}),
        ]
    ] = None
    """
    Custom avatar for the agent: either a two-color gradient orb or an HTTPS image URL.
    Null when using the built-in default avatar.
    """
    template: Optional[AgentTemplateRef]
    """
    The template this agent was created from, and which version of it. This is a
    record only: the agent is not kept in sync with later changes to the template. Null
    when the agent was not created from a template. Set when the agent is created and
    cannot be changed afterwards.
    """
    created_at: str
    updated_at: str


class AgentBackgroundSound(APIModel):
    id: str = Field(alias="_id")
    name: str
    duration_seconds: float
    size_bytes: int
    created_at: str


class AgentBackgroundSoundPreview(APIModel):
    url: str = Field(repr=False)
    expires_at: str


class AgentDisclosureConfig(APIModel):
    mode: Optional[Union[Literal["off", "text", "audio"], str]] = None
    """
    `off` (default): no notice. `text`: the agent says `text`. `audio`: the clip named
    by `audio_asset_id` is played.
    """
    text: Optional[str] = None
    """
    With `mode` `text`, the words the agent says. With `mode` `audio`, what the clip
    says, which is what the transcript shows. Takes `{{variables}}` like
    `first_message`. Required when `mode` is `text` or `audio`. Up to 2,000 characters.
    """
    voice_id: Optional[str] = None
    """
    `text` mode: the voice the notice is said in. A Voice Library voice or one of your
    clones by id, or one of the live3 speech model's own voices by its lowercase name
    (clara, nora, owen, marco, milo, jonah, harper, patricia, maddie, ethan, tyler,
    brianna), whatever `voice.engine` is: the notice is then said in that voice's Voice
    Library counterpart. `null` (default): the agent's voice. An id your workspace
    cannot use is rejected with 422, as `voice.voice_id` is, when the notice starts to
    use it.
    """
    speed: Optional[float] = None
    """
    `text` mode: speaking rate of the notice, 0.5 to 2.0. It takes the place of
    `voice.speed` for the notice, it does not multiply it. `null` (default):
    `voice.speed`.
    """
    audio_asset_id: Optional[str] = None
    """
    `audio` mode: the id of a clip uploaded through `POST /v1/agent/disclosure-clips`.
    Required when `mode` is `audio`. If the clip is deleted, the agent says no notice
    until another clip is set.
    """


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
    disclosure: Optional[AgentDisclosureConfig] = None
    """
    A notice the agent says before its opening line on voice conversations, for example
    that the call is recorded or that the caller is talking to an AI. It is said word
    for word and cannot be interrupted: what the caller says over it is dropped and not
    answered afterwards. With `first_message_start` `wait_for_caller` it is said right
    before the opening line, once the wait is over. Text conversations do not send it.
    Patched field by field: a field left out keeps its value, and every field stays
    stored when `mode` changes.
    """


class AgentBackgroundSoundConfig(APIModel):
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
    speech model unavailable), it speaks a Voice Library counterpart of that voice. An
    id your workspace cannot use is rejected with 422 when it is set: one that is not in
    the Voice Library, is private to another workspace, was taken down, or is not a
    trained text-to-speech voice.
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
    live3_fallback: Optional[Union[Literal["fish_tts", "none"], str]] = None
    """
    live3 only. What happens to a session live3 cannot speak. fish_tts (default): the
    session runs on Fish TTS in the agent's voice, and the session lists why in
    engine_fallbacks. none: no Fish TTS. What can be known before the call is refused
    with 422: publishing, making an older version live, or creating a session (web or
    outbound call, the console test call too), when the language is not one live3 speaks
    (en, ja, zh, ko, es, fr, de, pt), when one of the speech model's own voices meets a
    language other than English, or when the agent's voice is not a Voice Library voice
    or clone the team can use. A session's overrides are checked the same way, once laid
    over the config. Draft saves are not checked. An inbound call's conversation-init
    webhook voice override that live3 cannot run is left out, and the call runs on the
    agent's own voice and language. A session live3 still cannot run (an inbound call,
    or a voice the engine refuses when the call starts) ends with conversation_status
    error and end_reason internal_error, and the session's engine_refusal says why.
    Ignored on fish_tts.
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
    step. Agents created before these settings existed keep their earlier behavior
    until changed: follow-ups after 5 and 10 seconds, then a hangup 10 seconds later.
    """
    exhausted_action: Optional[Union[Literal["wait", "hangup"], str]] = None
    """
    What happens when the last follow-up goes unanswered. `wait` (what a new agent
    starts with): the agent stays quiet until hangup_after_seconds ends the
    call. `hangup`: the agent hangs up after `exhausted_after_seconds` more seconds of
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
    and a `sips:` URI uses TLS. The URI holds only the address, in at most
    512 characters: a password, headers or any other parameter is rejected, so use
    `auth_username` and `auth_password` for credentials and `headers` for SIP headers.
    Dynamic variables are not supported in the URI.
    """
    post_dial_digits: Optional[str] = None
    """
    Keys pressed once the destination answers, to reach an extension behind a main
    number or to get through a fixed phone menu, such as `204` or `ww1w204#`. Optional,
    for `phone` and `sip` destinations. Allowed: `0-9`, `*`, `#`, `w` (a half-second
    pause) and `W` (a one-second pause), at most 32 of them. A custom dynamic variable
    such as `{{extension}}` is filled in for each session; system variables are not
    supported. The value as written, variables included, is at most 100 characters and
    holds at most 4 variables, each occurrence of a repeated variable counted. When a
    session has no usable value for it (missing, empty, or not keys once filled in), a
    transfer to this destination is refused on that session and the agent tells the
    caller; with `variables.on_missing` set to `reject`, a missing value refuses the
    session like any other variable. Pressed on warm transfers only: a cold transfer
    saves it but presses nothing. With `warm_human_detection` on, and always for
    `direct`, the transfer counts as answered only once a person speaks after the keys:
    see `warm_human_detection`. Do not put sensitive values in it, because it travels
    with the call setup. Empty or absent means no keys.
    """
    headers: Optional[dict[str, str]] = Field(default=None, repr=False)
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
    warm_briefing_type: Optional[Union[Literal["prompt", "fixed"], str]] = None
    """
    How `warm_briefing_instructions` is used. Applies to warm transfers whose
    warm_connect is `confirm` or `briefing`, and is ignored for cold transfers and
    `direct`. `prompt` (the default): the instructions guide the agent, which words the
    briefing itself and adds what it knows about the call. `fixed`: the instructions,
    with `{{variable}}` placeholders filled in, are exactly what the agent says to the
    person who answers, with nothing added. With `briefing`, the caller is connected
    once it is said. With `confirm`, the agent then waits for the person's answer and
    can still tell them more about the call if they ask. When
    `warm_briefing_instructions` is empty, or only whitespace once placeholders are
    filled in, `fixed` works like `prompt`. With `warm_press_keys` on and
    `warm_human_detection` off, the agent first gets through the phone menu and says the
    instructions once a person answers.
    """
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
    `warm_confirm_timeout_seconds` ends the attempt as unreachable. With
    `post_dial_digits` set, the main number answers first, so the transfer counts as
    answered only once a person speaks after the keys: hold messages and ringing before
    that keep the agent silent and waiting. `warm_ring_timeout_seconds`, counted from
    the dial, bounds that wait and ends it as no answer; `warm_confirm_timeout_seconds`
    starts when the person speaks. A `direct` destination with `post_dial_digits` always
    waits this way, then joins the caller once the person has spoken and paused for 1.5
    seconds without saying more. If the person keeps talking, the caller is joined about
    3 seconds after the person is first heard, once what they said so far has been
    checked (up to about 3 seconds more). Voicemail or an IVR recognized while it waits
    fails the transfer instead. A failed transfer follows `on_failure`. Leave it off for
    destinations whose people are only reachable through a phone menu, because the menu
    stops the transfer.
    """
    warm_press_keys: Optional[AgentTransferPressKeys] = None
    """
    Beta. Key presses on the call in which the agent reaches this destination, for a
    number that an automated phone menu answers before a person does. Applies to warm
    transfers whose warm_connect is `confirm` or `briefing`, and is ignored for cold
    transfers and `direct`. It has no effect while warm_human_detection is true, because
    that setting ends the transfer when a phone menu answers. With warm_briefing_type
    `fixed`, the agent gets through the menu first and says `warm_briefing_instructions`
    word for word once a person answers, unless that text is empty or only whitespace
    once placeholders are filled in, in which case it words the briefing itself as with
    `prompt`. The time spent in the menu counts toward `warm_confirm_timeout_seconds`,
    so such a destination usually needs a longer one. Absent means off. The list of
    destinations is replaced as a whole, so a destination sent without the field has it
    off.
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
    did not change. Either way the destination can interrupt the agent on that call,
    whatever `interruptible` is set to, except while the agent says
    `warm_briefing_instructions` word for word under warm_briefing_type `fixed`; talking
    over that line does not stop it. A destination sent without the field keeps the
    value of the existing destination it replaces (same label, else a renamed one with
    the same phone number or SIP URI) and is true when it is new. Send true to switch a
    destination to the agent's settings.
    """
    on_failure: Optional[AgentTransferOnFailure] = None
    announcement_mode: Optional[Union[Literal["generated", "fixed", "off"], str]] = None
    announcement_message: Optional[str] = None
    warm_connected_tone: Optional[bool] = None
    """
    Warm transfers only (all three `warm_connect` options), ignored for cold transfers.
    When true, the caller and the person at the destination both hear a built-in tone of
    about one second the moment the destination is connected into the caller's call.
    Independent of `warm_connected_announcement_mode`: both can be on, and then the tone
    plays first and the announcement follows. Default false: no tone. Kept when the
    transfer is switched to cold, and has no effect there.
    """
    warm_connected_announcement_mode: Optional[
        Union[Literal["off", "generated", "fixed"], str]
    ] = None
    """
    Warm transfers only (all three `warm_connect` options), ignored for cold transfers.
    A line the agent says, in its own voice, to the caller and the person at the
    destination right after they are connected, played once and not interruptible, after
    which the agent leaves. Independent of `warm_connected_tone`: when both are on, the
    tone plays first and this line follows. `off` (default): no line. `generated`: the
    agent writes one short line in the caller's language telling both sides who they are
    connected with and why, starting when the transfer starts;
    `warm_connected_announcement_instructions` can replace what the line says. `fixed`:
    the agent says `warm_connected_announcement_message` word for word. The line plays
    only once its voice is ready, and nothing replaces it: when they connect it is
    checked once, and with `warm_connected_tone` on it is checked again when the tone
    ends, so a line that becomes ready during the tone still follows it. Not ready
    by then (not yet written, or its voice failed): only the tone plays if
    `warm_connected_tone` is on, otherwise nothing plays. A value outside these three is
    rejected. Kept when the transfer is switched to cold, and has no effect there.
    """
    warm_connected_announcement_instructions: Optional[str] = None
    """
    Used when `warm_connected_announcement_mode` is `generated`: optional instructions
    for what the line says, for example "Call them our billing team." They replace the
    default instructions about what to say (who the caller is connected with, about
    what); the rules stay the same: one short sentence, in the caller's language, no
    greeting or question. Empty (default) uses the default instructions. At most 500
    characters (counted in UTF-16 code units; most emoji count as two), with surrounding
    whitespace removed. It can contain dynamic variables such as `{{team_name}}`, filled
    in when the session starts, and an unknown `{{system.*}}` variable is rejected.
    Stored apart from `warm_connected_announcement_message` and kept when the mode
    changes; no effect on cold transfers.
    """
    warm_connected_announcement_message: Optional[str] = None
    """
    Used when `warm_connected_announcement_mode` is `fixed`: the line the agent says
    word for word to the caller and the destination when they are connected, at most 500
    characters (counted in UTF-16 code units; most emoji count as two), with surrounding
    whitespace removed. It can contain dynamic variables such as `{{team_name}}`, filled
    in when the session starts, and an unknown `{{system.*}}` variable is rejected. A
    line that is empty once filled in plays nothing, as if the mode were `off`. Stored
    apart from `warm_connected_announcement_instructions` and kept when the mode
    changes; no effect on cold transfers.
    """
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
    of the last save; on a published version it is the revision frozen at publish time.
    """
    chunk_count: Optional[int] = None
    size_bytes: Optional[int] = None
    follows_latest: Optional[bool] = None
    """
    True for a source imported from a web page whose `refresh_frequency` was `daily` or
    `weekly` when this config was saved. Sessions of this config then use the source's
    newest revision, not `revision_number`: a page that was refreshed needs no publish.
    A session keeps the revision it started with. Turning the automatic refresh on or
    off is a change to the draft like any other, and reaches live sessions with the next
    publish.
    """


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
    headers: Optional[dict[str, str]] = Field(default=None, repr=False)
    response_timeout_ms: Optional[int] = None
    """
    Milliseconds each request waits for your endpoint to start its response. Null: the
    default, 10000 ms (10 seconds).
    """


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
                "fishaudio/realtime-1-mini",
                "anthropic/claude-haiku-5.5",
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
                "google/gemma-4-26b-a4b-it",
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
                "fishaudio/realtime-1-mini",
                "anthropic/claude-haiku-5.5",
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
                "google/gemma-4-26b-a4b-it",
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
    mode: Optional[Union[Literal["pipeline", "realtime"], str]] = None
    """
    What runs the agent's voice calls. pipeline, the default, chains the agent's speech
    recognition (asr), language model (llm) and speech model (voice.engine). realtime
    puts Fish Audio's realtime voice model, realtime-1-mini, on the call. One model
    listens, takes turns, writes the replies and speaks them in the agent's voice
    (voice.voice_id), with the agent's prompt and tools. Under realtime the agent keeps
    its llm, asr, voice.engine, voice.tts_model and turn-taking settings. They do not
    act on a realtime call and run the agent's text conversations, its tests and the
    calls the realtime model does not take. It runs sessions in every language. A call
    it cannot take runs as pipeline with the agent's text-to-speech model. Knowledge
    base documents are not used on realtime calls.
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


class AgentCustomLLMTestResult(APIModel):
    """
    Result of testing a custom LLM endpoint. A problem with your endpoint is reported
    here, not as an HTTP error: `error` explains it and `type` and `reason` name it.
    """

    status_code: Optional[int] = None
    """HTTP status your endpoint returned; null when it was never reached."""
    streams_content: Optional[bool] = None
    """True when your endpoint streamed at least one chunk with text or a tool call."""
    tools_sent: Optional[int] = None
    """
    Number of the agent's tools included in the request, in OpenAI function format.
    """
    tool_calls_returned: Optional[int] = None
    """Number of distinct tool calls your endpoint streamed back."""
    ttft_ms: Optional[int] = None
    """
    Milliseconds from sending the request to the first chunk with text or a tool call;
    null when none arrived.
    """
    latency_ms: int
    """Total test time in milliseconds."""
    error: Optional[str] = None
    """
    Readable explanation when the test failed; null on success. It is written for people
    and may change, so branch on `type` and `reason` instead.
    """
    type: Optional[
        Union[
            Literal["http_error", "timeout", "connection_error", "invalid_response"],
            str,
        ]
    ] = None
    """
    Kind of failure, with the same values as `type` in a
    session's `llm_endpoint_errors`: `http_error` (your endpoint answered with a non-2xx
    status), `timeout`, `connection_error` (no answer) or `invalid_response` (a 2xx
    reply that was not usable). Null when the test succeeded.
    """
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
    """
    Detail for `connection_error` and `invalid_response`, with the same values as
    `reason` in `llm_endpoint_errors`. For `connection_error`: `dns_failed`,
    `connection_refused`, `connection_reset`, `tls_failed`, `address_not_allowed` (an
    address Fish does not call) or `unknown`. For `invalid_response`: `not_event_stream`
    (the reply was not a stream), `empty_reply` (no text and no tool call) or `unknown`
    (the stream carried an error). Null otherwise.
    """


class AgentDataRetentionPolicy(APIModel):
    """The team policy bounding how long an agent may keep session content."""

    zero_data_retention: bool
    """Whether the team has Zero Data Retention enabled."""
    default_hours: Optional[int]
    """
    The team's default retention in hours when an agent leaves `hours` as null. Null
    means content is kept indefinitely.
    """
    min_hours: int
    """
    Shortest retention in hours an agent may choose. 0 deletes session content right
    after each call.
    """
    max_hours: int
    """
    Longest retention in hours an agent may choose under the team's current policy.
    """


class AgentDataRetention(APIModel):
    """
    An agent's data retention setting together with the team policy that bounds it.
    """

    agent_id: str
    """The agent ID."""
    hours: Optional[int]
    """
    The agent's configured retention in hours. Null follows the team default. 0 deletes
    session content right after each call.
    """
    effective_hours: Optional[int]
    """
    The retention in hours applied to new sessions after enforcing the team policy. Null
    means content is kept indefinitely.
    """
    policy: AgentDataRetentionPolicy
    """The team policy that determines defaults and allowed bounds."""


class AgentDataRetentionUpdateResult(APIModel):
    agent_id: str
    """The agent ID."""
    hours: Optional[int]
    """
    The agent's configured retention in hours. Null follows the team default. 0 deletes
    session content right after each call.
    """
    effective_hours: Optional[int]
    """
    The retention in hours applied to new sessions after enforcing the team policy. Null
    means content is kept indefinitely.
    """
    policy: AgentDataRetentionPolicy
    """The team policy that determines defaults and allowed bounds."""
    rescheduled_sessions: Optional[int] = None
    """
    Number of existing unpurged sessions whose retention this change shortened. Their
    content is deleted once the new period has passed since each call ended.
    """


class AgentDeployment(APIModel):
    """One change of the live version."""

    deployment_id: str
    action: Union[Literal["publish", "rollback"], str]
    """
    `publish`: a published draft became a new version and went live. `rollback`: the
    live version moved to an existing version.
    """
    version_number: int
    """The version that went live."""
    previous_version_number: Optional[int] = None
    """The version that was live before; null on the first publish."""
    source: Union[Literal["console", "api", "unknown"], str]
    """
    Where the change was made. `unknown` marks changes from before deployments were
    recorded.
    """
    reason: Optional[str] = None
    """The `reason` given on a rollback; null otherwise."""
    created_at: str


class AgentDisclosureClip(APIModel):
    id: str = Field(alias="_id")
    name: str
    duration_seconds: float
    size_bytes: int
    created_at: str


class AgentIntegrationAttachment(APIModel):
    connection_id: str
    provider_key: str
    connection_name: str
    account_email: str
    status: Optional[
        Union[Literal["active", "refresh_failed", "revoked", "credential_invalid"], str]
    ] = None
    enabled_tools: list[str]
    confirm_before_write: bool
    pre_tool_speech: AgentIntegrationPreToolSpeech
    """
    What the caller hears as one of this attachment's tools starts, one setting for all
    of them. `auto` (the default for a new attachment): the platform decides for each
    call whether a line is worth saying, and the model writes the line when one is
    said. `off`: nothing (what an attachment made before this field reads as).
    """
    settings: dict[str, Any]
    agent_id: str


class AgentPublishResult(APIModel):
    version_number: int
    version_title: Optional[str] = None
    version_description: Optional[str] = None
    config_hash: str
    published_at: str
    is_live: bool
    """
    Whether this is the version new sessions run. Exactly one version of an agent is
    live, and after a rollback it is not necessarily the highest version_number.
    """
    config: AgentConfig
    """The immutable configuration snapshot this version pinned at publish time."""
    created: bool
    """
    Whether this call created a new version. False when the draft already matched the
    live version, which is returned unchanged.
    """


class AgentVersionSummary(APIModel):
    version_number: int
    version_title: Optional[str] = None
    version_description: Optional[str] = None
    config_hash: str
    published_at: str
    is_live: bool
    """
    Whether this is the version new sessions run. Exactly one version of an agent is
    live, and after a rollback it is not necessarily the highest version_number.
    """


class AgentRollbackResult(APIModel):
    version: AgentVersionSummary
    """The version that is live now (`is_live: true`)."""
    previous_version_number: int
    """The version that was live before the call."""
    changed: bool
    """
    Whether the live version moved. False when the target was already live; nothing is
    written then.
    """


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


class SessionCampaign(APIModel):
    id: str
    contact_id: str
    attempt: int
    """Which call to this contact this is, from 1."""
    callback: bool
    """A call to this contact before this one asked to be called back."""


class AgentSessionInitWebhookIgnored(APIModel):
    """
    Something the inbound call's conversation-init webhook answered that the session
    left out. The call connected without it.
    """

    path: str
    """
    Where it was in the answer: `overrides.<section>` for an override (a section is left
    out whole), `dynamic_variables.<name>` for a variable, else the field's name.
    """
    reason: Union[Literal["invalid", "not_supported", "conflict", "too_large"], str]
    """
    invalid: the wrong shape, or refused as a session creation would refuse
    it. not_supported: a section a session cannot override. conflict: a deprecated field
    sent beside the section it belongs to. too_large: over its size limit.
    """
    message: Optional[str] = None
    """Why, for people to read. Not a stable value."""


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
    merged: how the call between the caller and the transfer target
    ended. caller_hangup: the caller hung up (on an outbound call, the person the agent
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
    output_limit_reached: Optional[bool] = None
    """
    True when the analysis output reached its length limit before writing every
    configured item. Completed entries are kept, and unreached data fields or criteria
    return null or unknown.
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
    """
    What a session speaks with, in the terms of the agent's `voice` settings. The engine
    of an agent in `mode` realtime reads realtime.
    """

    engine: Union[Literal["fish_tts", "live3", "realtime"], str]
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
      is the whole session when the engine could not take it. A realtime
      session the engine could not take ran from its start on the agent's own
      llm, asr and text-to-speech model.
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


class AgentSessionEngineRefusal(APIModel):
    """
    Why the session ended without running: the agent's `voice.engine` is live3 with
    `voice.live3_fallback` set to none, and live3 could not run the session. No
    text-to-speech model spoke in its place, so the session ended with
    conversation_status error and end_reason internal_error. `from` is what the session
    was set up to speak with. The fields read as an `engine_fallbacks` item's.

    - unsupported_language: live3 does not speak the session's language, or
      the session is in another language than English and uses one of
      live3's own voices. `detail` is the session's language.
    - invalid_config: live3 refused the agent's voice. `detail` names the
      cause (for example no_clip, silent, too_short or not_found) and
      `message` is what the engine said.
    - engine_unavailable: live3 does not offer the agent's own voices to its
      workspace.
    """

    occurred_at: Optional[str] = None
    from_: AgentSessionEngineRef = Field(alias="from")
    reason: Union[
        Literal["unsupported_language", "invalid_config", "engine_unavailable"], str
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
    conversation the platform ended because something failed; `deleted` is a session
    your team deleted (see `deleted_at`). New values may be added, so treat an unknown
    value as a status you do not recognise rather than an error. Filter the list with
    `conversation_status`, which accepts every value above but `deleted`.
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
    """
    Who picked up an answered outbound call. `voicemail` when a voicemail was recognized
    during the call or read from the transcript after it. `human` when a person reacted
    to the agent in words. `unknown` until the call was read after it ended, and when
    nothing reacted to the agent: silence, a phone menu, call screening, a pickup
    followed by a hangup. The final value is the one in `call.analyzed`, or in a later
    read when `do_not_call_requested` is null there.
    """
    do_not_call_requested: Optional[bool] = None
    """
    Answered outbound calls: whether the person asked not to be called again, read from
    the transcript after the call ended. Null until then, when the call could not be
    read, and on other sessions.
    """
    callback_requested: Optional[bool] = None
    """
    Answered outbound calls: whether the other side asked for the call to be made again
    at another time, read from the transcript after the call ended. Null until then,
    when the call could not be read, and on other sessions.
    """
    callback_at: Optional[str] = None
    """
    When to call again, UTC, worked out from what was said and the callee's local time
    when the call ended. Null when no time was said and when `callback_requested` is not
    true.
    """
    callback_time_stated: Optional[bool] = None
    """
    Whether `callback_at` is a clock time or a delay that the person the call was for
    said themselves. False for a part of the day, a day with no time, a time someone
    else gave and a time the agent proposed.
    """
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
    deleted_at: Optional[str] = None
    """
    When your team deleted the session, as an RFC 3339 timestamp in UTC. Null on a
    session that was not deleted. A deleted session stays in the list and in `total`.
    Its `conversation_status` is `deleted` and it keeps `session_id`, `agent_id`,
    `agent_name`, `status`, `source`, `direction`, `created_at` and `campaign`. Every
    other field is null or empty, and its detail has no items, analysis or recording.
    """
    keypad_menu: Optional[AgentSessionKeypadMenu] = None
    campaign: Optional[SessionCampaign] = None
    """
    The outbound campaign that placed this call and the contact it called. Null on every
    other session.
    """
    overrides: Optional[dict[str, Any]] = None
    """
    The overrides the session ran with, in the shape of
    `PATCH /v1/agent/agents/{agent_id}/config`: only what was overridden. Deprecated
    flat fields come back at their new paths. Credentials (`api_key`, `auth_password`,
    the custom LLM's `headers`) are never returned. `{}` when nothing was overridden,
    null once the session's content is deleted under its data retention.
    """
    init_webhook_ignored: Optional[list[AgentSessionInitWebhookIgnored]] = None
    """
    What the agent's conversation-init webhook answered that this inbound call left out,
    in order. Null when no webhook was asked, and once the session's content is deleted
    under its data retention.
    """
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
    engine_refusal: Optional[AgentSessionEngineRefusal] = None
    """
    Why the session ended without running. Set only when the agent's `voice.engine` is
    live3, its `voice.live3_fallback` is none and live3 could not run the session, which
    then ended with conversation_status error and end_reason internal_error. Null for
    every other session. Same fields as an `engine_fallbacks` item without `to`, since
    nothing spoke instead.
    """
    turns: Optional[list[AgentSessionTurn]] = None
    """
    Per-turn latency, ascending by `turn_id`. Only returned when `include=turns` is set;
    null otherwise. A turn's messages and tool calls are in `items` with the same
    `turn_id`.
    """


class AgentSessionDeleteOutcome(APIModel):
    session_id: str
    outcome: Union[Literal["deleted", "not_found", "in_progress", "failed"], str]
    """
    What happened to this session. `deleted`: the session is deleted, by this request or
    an earlier one. `not_found`: your team has no session with this ID. `in_progress`:
    the call, or the work that follows it, is still running, so the session was not
    deleted. Send the request again shortly. `failed`: the session could not be deleted
    this time and was left unchanged. Treat a value you do not know as not deleted.
    """


class AgentSessionDeleteResult(APIModel):
    results: list[AgentSessionDeleteOutcome]
    """One result per requested session ID, in the order the IDs were first listed."""


class AgentSessionListenToken(APIModel):
    """Read-only live monitor credentials for an active session."""

    session_id: str
    expires_at: str
    transport: Optional[Literal["livekit"]] = None
    livekit_url: str
    token: str = Field(repr=False)


class AgentSessionRecordingTrack(APIModel):
    role: Union[Literal["agent", "user", "human"], str]
    status: Union[Literal["requested", "active", "complete", "failed"], str]
    url: Optional[str] = Field(default=None, repr=False)
    expires_at: Optional[str] = None
    duration_ms: Optional[int] = None
    started_at: Optional[str] = None
    ended_at: Optional[str] = None
    error: Optional[str] = None
    error_code: Optional[str] = None


class AgentSessionTransferRecording(APIModel):
    """
    A warm transfer's consult call, recorded apart from the caller, who was on hold
    meanwhile. `transfer_id` is the transfer item's `call_id`.
    """

    transfer_id: str
    status: Union[Literal["processing", "complete", "failed"], str]
    tracks: list[AgentSessionRecordingTrack]


class AgentSessionRecording(APIModel):
    session_id: str
    status: Union[Literal["processing", "complete", "failed"], str]
    tracks: list[AgentSessionRecordingTrack]
    transfers: Optional[list[AgentSessionTransferRecording]] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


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
    conversation the platform ended because something failed; `deleted` is a session
    your team deleted (see `deleted_at`). New values may be added, so treat an unknown
    value as a status you do not recognise rather than an error. Filter the list with
    `conversation_status`, which accepts every value above but `deleted`.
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
    """
    Who picked up an answered outbound call. `voicemail` when a voicemail was recognized
    during the call or read from the transcript after it. `human` when a person reacted
    to the agent in words. `unknown` until the call was read after it ended, and when
    nothing reacted to the agent: silence, a phone menu, call screening, a pickup
    followed by a hangup. The final value is the one in `call.analyzed`, or in a later
    read when `do_not_call_requested` is null there.
    """
    do_not_call_requested: Optional[bool] = None
    """
    Answered outbound calls: whether the person asked not to be called again, read from
    the transcript after the call ended. Null until then, when the call could not be
    read, and on other sessions.
    """
    callback_requested: Optional[bool] = None
    """
    Answered outbound calls: whether the other side asked for the call to be made again
    at another time, read from the transcript after the call ended. Null until then,
    when the call could not be read, and on other sessions.
    """
    callback_at: Optional[str] = None
    """
    When to call again, UTC, worked out from what was said and the callee's local time
    when the call ended. Null when no time was said and when `callback_requested` is not
    true.
    """
    callback_time_stated: Optional[bool] = None
    """
    Whether `callback_at` is a clock time or a delay that the person the call was for
    said themselves. False for a part of the day, a day with no time, a time someone
    else gave and a time the agent proposed.
    """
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
    deleted_at: Optional[str] = None
    """
    When your team deleted the session, as an RFC 3339 timestamp in UTC. Null on a
    session that was not deleted. A deleted session stays in the list and in `total`.
    Its `conversation_status` is `deleted` and it keeps `session_id`, `agent_id`,
    `agent_name`, `status`, `source`, `direction`, `created_at` and `campaign`. Every
    other field is null or empty, and its detail has no items, analysis or recording.
    """
    keypad_menu: Optional[AgentSessionKeypadMenu] = None
    campaign: Optional[SessionCampaign] = None
    """
    The outbound campaign that placed this call and the contact it called. Null on every
    other session.
    """


class AgentSessionToken(APIModel):
    """A created session and what a client needs to join it."""

    session_id: str
    expires_at: str
    max_duration_seconds: int
    transport: Literal["livekit"]
    livekit_url: str
    token: str = Field(repr=False)


class AgentTemplateFieldText(APIModel):
    label: str
    placeholder: Optional[str] = None


class AgentTemplateLocaleText(APIModel):
    """Gallery and setup-form text in one UI locale, already localized."""

    name: str
    description: str
    agent_name: str
    tags: Optional[list[str]] = None
    setup_items: Optional[list[str]] = None
    notes: Optional[list[str]] = None
    fields: Optional[dict[str, AgentTemplateFieldText]] = None


class AgentTemplateField(APIModel):
    key: str
    """The key of the field, as `fields` in a create names it."""
    required: bool


class AgentDisclosurePatch(APIModel):
    mode: Optional[Union[Literal["off", "text", "audio"], str]] = None
    """
    `off` (default): no notice. `text`: the agent says `text`. `audio`: the clip named
    by `audio_asset_id` is played.
    """
    text: Optional[str] = None
    """
    With `mode` `text`, the words the agent says. With `mode` `audio`, what the clip
    says, which is what the transcript shows. Takes `{{variables}}` like
    `first_message`. Required when `mode` is `text` or `audio`. Up to 2,000 characters.
    """
    voice_id: Optional[str] = None
    """
    `text` mode: the voice the notice is said in. A Voice Library voice or one of your
    clones by id, or one of the live3 speech model's own voices by its lowercase name
    (clara, nora, owen, marco, milo, jonah, harper, patricia, maddie, ethan, tyler,
    brianna), whatever `voice.engine` is: the notice is then said in that voice's Voice
    Library counterpart. `null` (default): the agent's voice. An id your workspace
    cannot use is rejected with 422, as `voice.voice_id` is, when the notice starts to
    use it.
    """
    speed: Optional[float] = None
    """
    `text` mode: speaking rate of the notice, 0.5 to 2.0. It takes the place of
    `voice.speed` for the notice, it does not multiply it. `null` (default):
    `voice.speed`.
    """
    audio_asset_id: Optional[str] = None
    """
    `audio` mode: the id of a clip uploaded through `POST /v1/agent/disclosure-clips`.
    Required when `mode` is `audio`. If the clip is deleted, the agent says no notice
    until another clip is set.
    """


class AgentPromptPatch(APIModel):
    system_prompt: Optional[str] = None
    """
    Limited to 64000 tokens (o200k_base), fewer on a model that lists a smaller
    `max_system_prompt_tokens` (`GET /v1/agent/llm-models`), 32000 on `realtime-1-mini`
    when `mode` is `realtime`; keeping it under 2000 tokens is recommended for latency
    and cost.
    """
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
    disclosure: Optional[AgentDisclosurePatch] = None
    """
    A notice the agent says before its opening line on voice conversations, for example
    that the call is recorded or that the caller is talking to an AI. It is said word
    for word and cannot be interrupted: what the caller says over it is dropped and not
    answered afterwards. With `first_message_start` `wait_for_caller` it is said right
    before the opening line, once the wait is over. Text conversations do not send it.
    Patched field by field: a field left out keeps its value, and every field stays
    stored when `mode` changes.
    """


class AgentBackgroundSoundPayload(APIModel):
    """
    Write shape: replaces voice.background_sound as a whole (AgentVoicePatch null resets
    to the default). Strict, unlike the read model: a bad pairing 422s instead of
    silently falling back.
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


class AgentVoicePatch(APIModel):
    voice_id: Optional[str] = None
    """
    The agent's voice: a Voice Library voice or one of your clones by id, or with engine
    live3 one of the speech model's own voices by its lowercase name (clara, nora, owen,
    marco, milo, jonah, harper, patricia, and for the DT situation maddie, ethan, tyler,
    brianna). A name is rejected while the engine is fish_tts. When a session of an
    agent on one of the names runs on Fish TTS (a language other than English, or the
    speech model unavailable), it speaks a Voice Library counterpart of that voice. An
    id your workspace cannot use is rejected with 422 when it is set: one that is not in
    the Voice Library, is private to another workspace, was taken down, or is not a
    trained text-to-speech voice.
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
    live3_fallback: Optional[Union[Literal["fish_tts", "none"], str]] = None
    """
    live3 only. What happens to a session live3 cannot speak. fish_tts (default): the
    session runs on Fish TTS in the agent's voice, and the session lists why in
    engine_fallbacks. none: no Fish TTS. What can be known before the call is refused
    with 422: publishing, making an older version live, or creating a session (web or
    outbound call, the console test call too), when the language is not one live3 speaks
    (en, ja, zh, ko, es, fr, de, pt), when one of the speech model's own voices meets a
    language other than English, or when the agent's voice is not a Voice Library voice
    or clone the team can use. A session's overrides are checked the same way, once laid
    over the config. Draft saves are not checked. An inbound call's conversation-init
    webhook voice override that live3 cannot run is left out, and the call runs on the
    agent's own voice and language. A session live3 still cannot run (an inbound call,
    or a voice the engine refuses when the call starts) ends with conversation_status
    error and end_reason internal_error, and the session's engine_refusal says why.
    Ignored on fish_tts.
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
    background_sound: Optional[AgentBackgroundSoundPayload] = None
    """
    A looping ambience the worker mixes under the agent's voice. volume is the
    ambience's gain relative to the agent's voice, 0–1 (default 0.15). custom_asset_id
    names an uploaded clip (POST /agent/background-sounds) and is required with preset
    "custom", refused otherwise. Replaces the whole object; null resets to off.
    """


class AgentAsrPatch(APIModel):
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


class AgentBackchannelPatch(APIModel):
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


class AgentReengageStepPatch(APIModel):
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


class AgentReengageSchedulePatch(APIModel):
    """Evenly spaced follow-ups, expanded into reengage.steps on write."""

    first_seconds: int
    """
    Seconds of silence, counted from the end of what the agent last said, before the
    first follow-up, 3 to 600 seconds.
    """
    interval_seconds: int
    """Seconds of silence after one follow-up before the next, 3 to 600 seconds."""
    count: int
    """How many follow-ups, 1 to 10."""
    messages: Optional[list[str]] = None
    """
    Texts the agent says word for word, one per follow-up in order, at most `count`
    items, each with the limits of a step's message. With fewer items than `count` the
    last one repeats. Omit it and the agent words every follow-up itself.
    """


class AgentReengagePatch(APIModel):
    enabled: Optional[bool] = None
    """
    Whether the agent follows up when the caller stays silent (default false). `steps`
    sets when and what it says. Turning this off keeps the steps.
    """
    steps: Optional[list[AgentReengageStepPatch]] = None
    """
    The follow-ups the agent makes while the caller stays silent, in order, 1 to 10
    steps. Used only while `enabled` is true. A new agent starts with two steps, after 8
    and 10 seconds. When the caller speaks, the sequence starts over from the first
    step. Agents created before these settings existed keep their earlier behavior
    until changed: follow-ups after 5 and 10 seconds, then a hangup 10 seconds later.
    Replaces the whole list. Cannot be sent together with `schedule`.
    """
    exhausted_action: Optional[Union[Literal["wait", "hangup"], str]] = None
    """
    What happens when the last follow-up goes unanswered. `wait` (what a new agent
    starts with): the agent stays quiet until hangup_after_seconds ends the
    call. `hangup`: the agent hangs up after `exhausted_after_seconds` more seconds of
    silence. hangup_farewell_mode applies to either hangup. Agents created before this
    setting existed are on `hangup` until changed.
    """
    exhausted_after_seconds: Optional[int] = None
    """
    Seconds of silence after the last follow-up before the agent hangs up, 3 to 600
    seconds (default 10). Used only when `exhausted_action` is `hangup`.
    """
    schedule: Optional[AgentReengageSchedulePatch] = None
    """
    Shorthand for evenly spaced follow-ups, accepted on writes only and never returned.
    It replaces `steps` with `count` steps (the first after `first_seconds`, each later
    one after `interval_seconds`) and sets `exhausted_after_seconds` to
    `interval_seconds` unless the same request sets it. `exhausted_action` stays as it
    is. Cannot be sent together with `steps`.
    """


class AgentTransferPressKeysPatch(APIModel):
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


class AgentTransferOnFailurePatch(APIModel):
    action: Optional[Union[Literal["return_to_agent", "end_call"], str]] = None
    message: Optional[str] = None


class AgentTransferDestinationPatch(APIModel):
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
    and a `sips:` URI uses TLS. The URI holds only the address, in at most
    512 characters: a password, headers or any other parameter is rejected, so use
    `auth_username` and `auth_password` for credentials and `headers` for SIP headers.
    Dynamic variables are not supported in the URI.
    """
    post_dial_digits: Optional[str] = None
    """
    Keys pressed once the destination answers, to reach an extension behind a main
    number or to get through a fixed phone menu, such as `204` or `ww1w204#`. Optional,
    for `phone` and `sip` destinations. Allowed: `0-9`, `*`, `#`, `w` (a half-second
    pause) and `W` (a one-second pause), at most 32 of them. A custom dynamic variable
    such as `{{extension}}` is filled in for each session; system variables are not
    supported. The value as written, variables included, is at most 100 characters and
    holds at most 4 variables, each occurrence of a repeated variable counted. When a
    session has no usable value for it (missing, empty, or not keys once filled in), a
    transfer to this destination is refused on that session and the agent tells the
    caller; with `variables.on_missing` set to `reject`, a missing value refuses the
    session like any other variable. Pressed on warm transfers only: a cold transfer
    saves it but presses nothing. With `warm_human_detection` on, and always for
    `direct`, the transfer counts as answered only once a person speaks after the keys:
    see `warm_human_detection`. Do not put sensitive values in it, because it travels
    with the call setup. Empty or absent means no keys.
    """
    headers: Optional[dict[str, str]] = Field(default=None, repr=False)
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
    warm_briefing_type: Optional[Union[Literal["prompt", "fixed"], str]] = None
    """
    How `warm_briefing_instructions` is used. Applies to warm transfers whose
    warm_connect is `confirm` or `briefing`, and is ignored for cold transfers and
    `direct`. `prompt` (the default): the instructions guide the agent, which words the
    briefing itself and adds what it knows about the call. `fixed`: the instructions,
    with `{{variable}}` placeholders filled in, are exactly what the agent says to the
    person who answers, with nothing added. With `briefing`, the caller is connected
    once it is said. With `confirm`, the agent then waits for the person's answer and
    can still tell them more about the call if they ask. When
    `warm_briefing_instructions` is empty, or only whitespace once placeholders are
    filled in, `fixed` works like `prompt`. With `warm_press_keys` on and
    `warm_human_detection` off, the agent first gets through the phone menu and says the
    instructions once a person answers.
    """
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
    `warm_confirm_timeout_seconds` ends the attempt as unreachable. With
    `post_dial_digits` set, the main number answers first, so the transfer counts as
    answered only once a person speaks after the keys: hold messages and ringing before
    that keep the agent silent and waiting. `warm_ring_timeout_seconds`, counted from
    the dial, bounds that wait and ends it as no answer; `warm_confirm_timeout_seconds`
    starts when the person speaks. A `direct` destination with `post_dial_digits` always
    waits this way, then joins the caller once the person has spoken and paused for 1.5
    seconds without saying more. If the person keeps talking, the caller is joined about
    3 seconds after the person is first heard, once what they said so far has been
    checked (up to about 3 seconds more). Voicemail or an IVR recognized while it waits
    fails the transfer instead. A failed transfer follows `on_failure`. Leave it off for
    destinations whose people are only reachable through a phone menu, because the menu
    stops the transfer.
    """
    warm_press_keys: Optional[AgentTransferPressKeysPatch] = None
    """
    Beta. Key presses on the call in which the agent reaches this destination, for a
    number that an automated phone menu answers before a person does. Applies to warm
    transfers whose warm_connect is `confirm` or `briefing`, and is ignored for cold
    transfers and `direct`. It has no effect while warm_human_detection is true, because
    that setting ends the transfer when a phone menu answers. With warm_briefing_type
    `fixed`, the agent gets through the menu first and says `warm_briefing_instructions`
    word for word once a person answers, unless that text is empty or only whitespace
    once placeholders are filled in, in which case it words the briefing itself as with
    `prompt`. The time spent in the menu counts toward `warm_confirm_timeout_seconds`,
    so such a destination usually needs a longer one. Absent means off. The list of
    destinations is replaced as a whole, so a destination sent without the field has it
    off.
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
    did not change. Either way the destination can interrupt the agent on that call,
    whatever `interruptible` is set to, except while the agent says
    `warm_briefing_instructions` word for word under warm_briefing_type `fixed`; talking
    over that line does not stop it. A destination sent without the field keeps the
    value of the existing destination it replaces (same label, else a renamed one with
    the same phone number or SIP URI) and is true when it is new. Send true to switch a
    destination to the agent's settings.
    """
    on_failure: Optional[AgentTransferOnFailurePatch] = None
    announcement_mode: Optional[Union[Literal["generated", "fixed", "off"], str]] = None
    announcement_message: Optional[str] = None
    warm_connected_tone: Optional[bool] = None
    """
    Warm transfers only (all three `warm_connect` options), ignored for cold transfers.
    When true, the caller and the person at the destination both hear a built-in tone of
    about one second the moment the destination is connected into the caller's call.
    Independent of `warm_connected_announcement_mode`: both can be on, and then the tone
    plays first and the announcement follows. Default false: no tone. Kept when the
    transfer is switched to cold, and has no effect there.
    """
    warm_connected_announcement_mode: Optional[
        Union[Literal["off", "generated", "fixed"], str]
    ] = None
    """
    Warm transfers only (all three `warm_connect` options), ignored for cold transfers.
    A line the agent says, in its own voice, to the caller and the person at the
    destination right after they are connected, played once and not interruptible, after
    which the agent leaves. Independent of `warm_connected_tone`: when both are on, the
    tone plays first and this line follows. `off` (default): no line. `generated`: the
    agent writes one short line in the caller's language telling both sides who they are
    connected with and why, starting when the transfer starts;
    `warm_connected_announcement_instructions` can replace what the line says. `fixed`:
    the agent says `warm_connected_announcement_message` word for word. The line plays
    only once its voice is ready, and nothing replaces it: when they connect it is
    checked once, and with `warm_connected_tone` on it is checked again when the tone
    ends, so a line that becomes ready during the tone still follows it. Not ready
    by then (not yet written, or its voice failed): only the tone plays if
    `warm_connected_tone` is on, otherwise nothing plays. A value outside these three is
    rejected. Kept when the transfer is switched to cold, and has no effect there.
    """
    warm_connected_announcement_instructions: Optional[str] = None
    """
    Used when `warm_connected_announcement_mode` is `generated`: optional instructions
    for what the line says, for example "Call them our billing team." They replace the
    default instructions about what to say (who the caller is connected with, about
    what); the rules stay the same: one short sentence, in the caller's language, no
    greeting or question. Empty (default) uses the default instructions. At most 500
    characters (counted in UTF-16 code units; most emoji count as two), with surrounding
    whitespace removed. It can contain dynamic variables such as `{{team_name}}`, filled
    in when the session starts, and an unknown `{{system.*}}` variable is rejected.
    Stored apart from `warm_connected_announcement_message` and kept when the mode
    changes; no effect on cold transfers.
    """
    warm_connected_announcement_message: Optional[str] = None
    """
    Used when `warm_connected_announcement_mode` is `fixed`: the line the agent says
    word for word to the caller and the destination when they are connected, at most 500
    characters (counted in UTF-16 code units; most emoji count as two), with surrounding
    whitespace removed. It can contain dynamic variables such as `{{team_name}}`, filled
    in when the session starts, and an unknown `{{system.*}}` variable is rejected. A
    line that is empty once filled in plays nothing, as if the mode were `off`. Stored
    apart from `warm_connected_announcement_instructions` and kept when the mode
    changes; no effect on cold transfers.
    """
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
    auth_password: Optional[str] = Field(default=None, repr=False)
    """
    Write-only digest password that goes with `auth_username`. It is stored encrypted
    and no response ever returns it. Omit it, or send an empty string, to keep the
    password already stored for a destination with the same SIP host and port and the
    same `auth_username`. It is required when the destination is new or its host, port
    or username changed. Sending the password that is already stored changes nothing. A
    new password takes effect on calls once the agent is published.
    """


class AgentOutboundVoicemailPatch(APIModel):
    action: Optional[
        Union[Literal["hangup", "leave_message", "leave_prompt_message"], str]
    ] = None
    message: Optional[str] = None


class AgentVoicemailDetectionPatch(APIModel):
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


class AgentOutboundPatch(APIModel):
    amd_enabled: Optional[bool] = None
    voicemail: Optional[AgentOutboundVoicemailPatch] = None
    voicemail_detection: Optional[AgentVoicemailDetectionPatch] = None
    """
    Voicemail detection on outbound phone calls. When it is on and the call reaches a
    voicemail greeting, the agent does what `action` says. A call screener, a phone menu
    or a hold queue is not voicemail and does not trigger it. Inbound calls and web and
    API sessions ignore it. Fields you leave out keep their value.
    """


class AgentKeypadMenuOptionPatch(APIModel):
    key: str
    value: str


class AgentKeypadMenuPatch(APIModel):
    enabled: Optional[bool] = None
    prompt: Optional[str] = None
    options: Optional[list[AgentKeypadMenuOptionPatch]] = None
    accept_speech: Optional[bool] = None
    variable: Optional[str] = None
    no_input_timeout_seconds: Optional[int] = None
    max_attempts: Optional[int] = None
    retry_message: Optional[str] = None
    fallback_value: Optional[str] = None


class AgentKeypadInputPatch(APIModel):
    enabled: Optional[bool] = None
    terminator: Optional[Union[Literal["#", "*", "none"], str]] = None
    inter_digit_timeout_seconds: Optional[int] = None


class AgentEchoGuardPatch(APIModel):
    web_voice: Optional[bool] = None
    """
    Voice calls in a browser or app (web widget, SDK, test calls). Null uses the default
    (on).
    """
    phone_inbound: Optional[bool] = None
    """Inbound phone calls. Null uses the default (on)."""
    phone_outbound: Optional[bool] = None
    """Outbound phone calls. Null uses the default (off)."""


class AgentTurnDetectorPatch(APIModel):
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


class AgentConversationPatch(APIModel):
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
    backchannel: Optional[AgentBackchannelPatch] = None
    """
    The agent's backchannels: a short "mm-hmm" or "okay" when the caller pauses. Applies
    to speech engines that backchannel, which is live3 today, and is ignored on the
    others. Fields you leave out keep their value.
    """
    speculative_response: Optional[bool] = None
    reengage: Optional[AgentReengagePatch] = None
    """
    Silence follow-ups: whether the agent speaks up while the caller stays silent, when,
    what it says, and what happens after the last follow-up. Fields you send replace the
    stored value, fields you leave out are kept.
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
    transfer_destinations: Optional[list[AgentTransferDestinationPatch]] = None
    transfer_refuse_questions: Optional[bool] = None
    outbound: Optional[AgentOutboundPatch] = None
    keypad_menu: Optional[AgentKeypadMenuPatch] = None
    keypad_input: Optional[AgentKeypadInputPatch] = None
    echo_guard: Optional[AgentEchoGuardPatch] = None
    """
    Echo guard. For the first 3 seconds after the agent first starts talking in a call,
    the caller cannot interrupt it and anything the caller says while the agent is
    talking is not heard. This stops the agent's own voice, echoing back from a
    speakerphone or laptop, from cutting it off. Per channel: true on, false off, null
    uses the default (on for web_voice and phone_inbound, off for phone_outbound).
    Channels you send replace the stored value, null on a channel resets it to the
    default, channels you leave out are kept. null resets every channel.
    """
    turn_detector: Optional[AgentTurnDetectorPatch] = None
    """
    Turn detector: how the agent decides the caller has finished speaking, so it can
    answer. Applies to agents whose `voice.engine` is `fish_tts`. It has no effect when
    `asr.model` is a Fish realtime model (`fish_audio:transcribe-stream-1` or
    `fish_audio:transcribe-stream-2`), which detects the end of the turn itself. Fields
    you send replace the stored values, fields you leave out are kept. null on a field,
    or for the whole object, goes back to the default, which the response reports.
    """


class PressKeysPatch(APIModel):
    enabled: Optional[bool] = None
    """
    When true, the agent gets two tools on outbound phone calls. `_press_keys` presses
    phone keys to get through an automated phone menu, and `_skip_turn` stays silent for
    a turn while a menu or a hold message plays. An agent test on the `phone_outbound`
    channel has them as well. Inbound calls and web and API sessions ignore it.
    """


class SystemToolsPatch(APIModel):
    hang_up_call: Optional[bool] = None
    hang_up_call_farewell_mode: Optional[
        Union[Literal["generated", "fixed", "off"], str]
    ] = None
    hang_up_call_farewell_message: Optional[str] = None
    hang_up_call_refuse_questions: Optional[bool] = None
    press_keys: Optional[PressKeysPatch] = None
    """
    Beta. Key presses on outbound phone calls, for calls that reach an automated phone
    menu before a person. The fields sent are written, the others stay as they are.
    """


class AgentToolsPatch(APIModel):
    enabled: Optional[bool] = None
    tool_ids: Optional[list[str]] = None
    """
    Replaces the attached tool set wholesale. Every id must be an existing tool in the
    agent's workspace, else 422.
    """
    system_tools: Optional[SystemToolsPatch] = None


class ConversationInitWebhookPayload(APIModel):
    url: str
    secret: Optional[str] = Field(default=None, repr=False)
    """
    Optional HMAC-SHA256 signing secret (X-Fish-Webhook-Signature). Write-only: reads
    report `has_secret` instead of the value. Omit it (or send null) to keep the secret
    already stored for the same url; send an empty string to remove it.
    """
    keep_previous_secret_for_seconds: Optional[int] = None
    """
    Secret rotation. When `secret` replaces the stored secret, the replaced one keeps
    signing as a second `v1` for this many seconds (at most 7 days), so your endpoint
    can switch without dropping a delivery. Omit it to switch at once. With the secret
    kept, 0 ends an open rotation window and any other value is ignored. Takes effect
    after the next publish.
    """
    timeout_seconds: Optional[float] = None
    """
    How long the platform waits for the endpoint before connecting the call without its
    answer.
    """


class PostCallWebhookPayload(APIModel):
    url: str
    secret: Optional[str] = Field(default=None, repr=False)
    """
    Optional HMAC-SHA256 signing secret (X-Fish-Webhook-Signature). Write-only: reads
    report `has_secret` instead of the value. Omit it (or send null) to keep the secret
    already stored for the same url; send an empty string to remove it.
    """
    keep_previous_secret_for_seconds: Optional[int] = None
    """
    Secret rotation. When `secret` replaces the stored secret, the replaced one keeps
    signing as a second `v1` for this many seconds (at most 7 days), so your endpoint
    can switch without dropping a delivery. Omit it to switch at once. With the secret
    kept, 0 ends an open rotation window and any other value is ignored. Takes effect
    after the next publish.
    """


class AgentWebhooksPatch(APIModel):
    conversation_init: Optional[ConversationInitWebhookPayload] = None
    """
    Pre-call webhook for inbound phone calls: called while the call is being set up. The
    response's `dynamic_variables` render into the published prompt before the agent
    speaks. It can also carry `overrides`, `end_user_id`, `metadata` and
    `llm_extra_body`, same names and shapes as on `POST /v1/agent/sessions`, as an API
    key with every scope would send them. A field the call cannot use is left out and
    the call still connects. An override is left out a section at a time (`voice`,
    `prompt`, ...). On a live3 agent with `voice.live3_fallback` `none`, that includes a
    `voice` override live3 cannot run: the call runs on the agent's own language and
    voice. The session detail's `init_webhook_ignored` lists what was left out and why.
    An explicit null removes the webhook. Takes effect after the next publish.
    """
    post_call: Optional[list[PostCallWebhookPayload]] = None
    """
    Up to 5 endpoints, each receiving every post-call event. Replaces the configured
    list wholesale; a single object is still accepted and is stored as a one-element
    list, and null (or an empty list) clears every endpoint. URLs must be unique.
    """


class AgentKnowledgeBasePatch(APIModel):
    enabled: Optional[bool] = None
    """
    Whether the agent retrieves from its attached sources. Defaults to true when omitted
    alongside a non-empty knowledge_source_ids; send false explicitly to attach sources
    without using them yet.
    """
    knowledge_source_ids: Optional[list[str]] = None
    """
    Replaces the attached knowledge sources wholesale. Every id must be an existing
    knowledge source visible to the agent, else 422: a workspace knowledge source, or
    this agent's own private one. Another agent's private knowledge source is refused.
    Leaving a private id out only unmounts it from the draft; it is not deleted. To
    delete it, use `DELETE /v1/agent/knowledge-sources/{source_id}`. The read-only
    knowledge_sources field returned by GET is not accepted here: remove it before
    sending a GET knowledge_base back.
    """


class AgentAnalysisSummaryPatch(APIModel):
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


class AgentAnalysisDataFieldInput(APIModel):
    name: str
    type: Optional[Union[Literal["boolean", "text", "number", "enum"], str]] = None
    description: Optional[str] = None
    enum_options: Optional[list[str]] = None


class AgentAnalysisCriterionInput(APIModel):
    name: str
    description: Optional[str] = None


class AgentAnalysisPatch(APIModel):
    summary: Optional[AgentAnalysisSummaryPatch] = None
    data_fields: Optional[list[AgentAnalysisDataFieldInput]] = None
    criteria: Optional[list[AgentAnalysisCriterionInput]] = None


class AgentGuardrailsPatch(APIModel):
    focus: Optional[bool] = None
    manipulation: Optional[bool] = None
    pre_tool_speech: Optional[bool] = None


class AgentContextPatch(APIModel):
    current_time: Optional[bool] = None


class AgentLLMCustomConfig(APIModel):
    base_url: str
    model: str
    api_key: Optional[str] = Field(default=None, repr=False)
    """
    Sent to your endpoint as the Authorization bearer token; write-only, reads return
    null. Required when introducing `custom`; omit to keep the stored key when updating.
    """
    headers: Optional[dict[str, str]] = Field(default=None, repr=False)
    """
    Extra headers sent on every request to your endpoint, such as
    `x-vercel-protection-bypass`. Reads return the stored map. Omit to keep the stored
    headers, `{}` clears them.
    """
    response_timeout_ms: Optional[int] = None
    """
    Milliseconds each request waits for your endpoint to start its response (the
    response headers, not the first token), 1000 to 60000. Past it the request fails as
    a `timeout` and is sent once more; once the response has started nothing limits it.
    Default 10000 (10 seconds). Omit to keep the stored value; send 10000 to go back to
    the default. With `llm.fallback.mode` `manual` the endpoint's
    `llm.fallback.primary.ttft_timeout_ms` applies instead.
    """


class AgentLLMParallelPayload(APIModel):
    kick_in_ms: Optional[int] = None
    """
    The agent's own model keeps the reply if its first token comes within this many
    milliseconds; past it, this fallback's reply is used. The other request is
    cancelled.
    """


class AgentLLMFallbackModel(APIModel):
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
                "fishaudio/realtime-1-mini",
                "anthropic/claude-haiku-5.5",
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
                "google/gemma-4-26b-a4b-it",
            ],
            str,
        ]
    ] = None
    custom: Optional[AgentLLMCustomConfig] = None
    """
    A customer endpoint, with the same rules as `llm.custom`. Omit `api_key` to keep the
    stored key of the fallback with the same `base_url` and `model`.
    """
    ttft_timeout_ms: Optional[int] = None
    """
    Milliseconds the model gets to start its reply (first text or tool call). Past it,
    the reply moves to the next fallback model. Not set: defaults to 5000 ms (5
    seconds).
    """
    total_timeout_ms: Optional[int] = None
    """
    Milliseconds the model gets to finish its reply. Past it, a reply nothing of which
    was spoken yet moves to the next fallback model; one already being spoken fails like
    any failed reply. At least `ttft_timeout_ms` when both are set. Not set: no limit.
    """
    parallel: Optional[AgentLLMParallelPayload] = None
    """
    First entry only: request this model together with the agent's own model. Both
    requests bill their tokens.
    """


class AgentLLMTimeoutsPayload(APIModel):
    """
    The agent's own model's timeouts, write model. Unset ttft_timeout_ms = 5000 ms (5
    seconds); unset total_timeout_ms = no limit. The two are compared only when both are
    set.
    """

    ttft_timeout_ms: Optional[int] = None
    """
    Milliseconds the model gets to start its reply (first text or tool call). Past it,
    the reply moves to the next fallback model. Not set: defaults to 5000 ms (5
    seconds).
    """
    total_timeout_ms: Optional[int] = None
    """
    Milliseconds the model gets to finish its reply. Past it, a reply nothing of which
    was spoken yet moves to the next fallback model; one already being spoken fails like
    any failed reply. At least `ttft_timeout_ms` when both are set. Not set: no limit.
    """


class AgentLLMFallback(APIModel):
    mode: Union[Literal["platform", "manual", "off"], str]
    models: Optional[list[AgentLLMFallbackModel]] = None
    """Fallback models in order, 1 to 3. Only with mode `manual`."""
    primary: Optional[AgentLLMTimeoutsPayload] = None
    """The agent's own model's timeouts. Only with mode `manual`."""


class AgentLLMPatch(APIModel):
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
                "fishaudio/realtime-1-mini",
                "anthropic/claude-haiku-5.5",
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
                "google/gemma-4-26b-a4b-it",
            ],
            str,
        ]
    ] = None
    custom: Optional[AgentLLMCustomConfig] = None
    """
    Your own OpenAI-compatible endpoint; mutually exclusive with `model`, explicit null
    reverts to the platform model. It has no fallback by default: if it keeps failing,
    the call ends. To have other models answer, set `fallback` to mode `manual` with
    `models`.
    """
    fallback: Optional[AgentLLMFallback] = None
    """
    What the agent tries after its model fails. `platform` (default): the platform's
    built-in fallback for platform models, none for `custom`. `manual`: `models` in
    order. `off`: no other model. Replaces the whole fallback; null means `platform`.
    """


class AgentVariablesPatch(APIModel):
    defaults: Optional[dict[str, Union[str, int, float, bool]]] = None
    on_missing: Optional[Union[Literal["keep", "empty", "reject"], str]] = None


class TemplateConfig(APIModel):
    """
    A template's config in the shape of the body of `PATCH
    /v1/agent/agents/{agent_id}/config`. Only the settings the template sets are
    present.
    """

    mode: Optional[Union[Literal["pipeline", "realtime"], str]] = None
    """
    What runs the agent's voice calls. pipeline, the default, chains the agent's speech
    recognition (asr), language model (llm) and speech model (voice.engine). realtime
    puts Fish Audio's realtime voice model, realtime-1-mini, on the call. One model
    listens, takes turns, writes the replies and speaks them in the agent's voice
    (voice.voice_id), with the agent's prompt and tools. Under realtime the agent keeps
    its llm, asr, voice.engine, voice.tts_model and turn-taking settings. They do not
    act on a realtime call and run the agent's text conversations, its tests and the
    calls the realtime model does not take. It runs sessions in every language. A call
    it cannot take runs as pipeline with the agent's text-to-speech model. Knowledge
    base documents are not used on realtime calls.
    """
    prompt: Optional[AgentPromptPatch] = None
    voice: Optional[AgentVoicePatch] = None
    asr: Optional[AgentAsrPatch] = None
    conversation: Optional[AgentConversationPatch] = None
    tools: Optional[AgentToolsPatch] = None
    webhooks: Optional[AgentWebhooksPatch] = None
    knowledge_base: Optional[AgentKnowledgeBasePatch] = None
    analysis: Optional[AgentAnalysisPatch] = None
    guardrails: Optional[AgentGuardrailsPatch] = None
    context: Optional[AgentContextPatch] = None
    llm: Optional[AgentLLMPatch] = None
    variables: Optional[AgentVariablesPatch] = None
    """
    Default values for the {{placeholders}} in the configured text, used when the
    session supplies none (the map replaces as a whole), and on_missing for a
    placeholder with neither: keep leaves it as written (default), empty renders it as
    empty text, reject refuses the session.
    """


class AgentTestSuccessCondition(APIModel):
    """One natural-language criterion the judge scores on the whole conversation."""

    name: str
    description: str


class AgentTemplateTest(APIModel):
    """
    A simulation test created with the agent. Limits are the agent tests'
    (testing/schemas.py); success conditions are the simulation's own `{name,
    description}` conditions.
    """

    name: str
    scenario: str
    success_conditions: list[AgentTestSuccessCondition]


class AgentTemplateContent(APIModel):
    config: TemplateConfig
    """
    The agent config of the template in this conversation language, in the shape of the
    body of `PATCH /v1/agent/agents/{agent_id}/config`. Only the settings the template
    sets are present.
    """
    tests: list[AgentTemplateTest]
    """Simulation tests that suit an agent made from the template."""


class AgentTemplate(APIModel):
    key: str
    version: int
    """Starts at 1 and goes up when the template's fields, text or content change."""
    direction: Union[Literal["inbound", "outbound"], str]
    industry: Optional[str]
    icon: str
    """A lucide icon name."""
    languages: list[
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
    ]
    """The conversation languages the template has content in, sorted."""
    i18n: dict[str, AgentTemplateLocaleText]
    """
    The template's text in each UI language it has. A language may leave a field's label
    out, then the `en` label stands in.
    """
    fields: list[AgentTemplateField]
    """The values to give when creating an agent from the template."""
    content: dict[str, AgentTemplateContent]
    """What an agent made from the template has, by conversation language."""


class AgentTemplateCardText(APIModel):
    name: str
    description: str
    tags: list[str]


class AgentTemplateSummary(APIModel):
    key: str
    version: int
    """Starts at 1 and goes up when the template's fields, text or content change."""
    direction: Union[Literal["inbound", "outbound"], str]
    industry: Optional[str]
    icon: str
    """A lucide icon name."""
    languages: list[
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
    ]
    """The conversation languages the template has content in, sorted."""
    i18n: dict[str, AgentTemplateCardText]
    """Name, description and tags in each UI language the template has."""


class AgentTestMessage(APIModel):
    role: Union[Literal["agent", "user"], str]
    text: str


class AgentTestReferencedTool(APIModel):
    """
    Tool the runner should (or should not) observe on the next turn. A webhook or client
    tool is referenced by its library id, an integration tool by
    "<provider_key>:<tool_name>" (for example "google_calendar:create_event"), a system
    tool by its tool name (for example "_end_call"). `name` may be left out for a system
    tool.
    """

    id: str
    name: str
    type: Optional[
        Union[Literal["webhook", "client", "integration", "system"], str]
    ] = None
    description: Optional[str] = None


class AgentTestToolParameter(APIModel):
    name: str
    value: Union[str, int, float, bool]
    type: Optional[Union[Literal["string", "number", "boolean"], str]] = None


class AgentTestParamMatcher(APIModel):
    """
    How one tool argument is compared: exact string equality, a regular expression
    searched in the value, or mere presence. Regexes are JavaScript without flags, mock
    conditions run in the runtime as written and assertions are translated to Python for
    scoring.
    """

    type: Optional[Union[Literal["exact", "regex", "any"], str]] = None
    value: Optional[str] = None


class AgentTestToolCallAssertion(APIModel):
    """
    The agent must have called this tool, optionally with matching arguments, between
    min_calls and max_calls times (calls that match).
    """

    tool: AgentTestReferencedTool
    params: Optional[dict[str, AgentTestParamMatcher]] = None
    min_calls: Optional[int] = None
    max_calls: Optional[int] = None


class AgentTestSimulationAssertions(APIModel):
    """Deterministic checks run before the judge, no LLM involved."""

    tool_calls: Optional[list[AgentTestToolCallAssertion]] = None
    forbidden_tools: Optional[list[AgentTestReferencedTool]] = None
    ended_by: Optional[Union[Literal["agent", "user", "transfer", "any"], str]] = None


class AgentTestToolMock(APIModel):
    """
    A canned result for one library or integration tool, optionally gated on the call
    arguments. A system tool takes no mock.
    """

    tool: AgentTestReferencedTool
    result: Any = None
    status: Optional[int] = None
    when: Optional[dict[str, AgentTestParamMatcher]] = None
    error: Optional[bool] = None


class AgentTestToolMocks(APIModel):
    """
    all: every tool answers from a mock, except real_tools, which run for
    real. selected: only the listed tools do, the rest follow fallback. none: every tool
    hits its real endpoint.
    """

    strategy: Optional[Union[Literal["all", "selected", "none"], str]] = None
    fallback: Optional[Union[Literal["error", "real"], str]] = None
    tools: Optional[list[AgentTestToolMock]] = None
    real_tools: Optional[list[AgentTestReferencedTool]] = None


class AgentTestSimulationContext(APIModel):
    """
    The run's platform context switches, the agent config's `context` section for a
    test. Off so a date pinned in the prompt holds.
    """

    current_time: Optional[bool] = None


class AgentTestSimulationConfig(APIModel):
    scenario: str
    max_turns: Optional[int] = None
    success_conditions: list[AgentTestSuccessCondition]
    assertions: Optional[AgentTestSimulationAssertions] = None
    tool_mocks: Optional[AgentTestToolMocks] = None
    simulated_user_model: Optional[str] = None
    repeat_count: Optional[int] = None
    channel: Optional[
        Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
    ] = None
    context: Optional[AgentTestSimulationContext] = None


class AgentTestJudge(APIModel):
    """
    The model that judges a `next_reply` or `simulation` test, and how much it reasons
    before its verdict.
    """

    model: str
    """One of the models `GET /v1/agent/llm-models` lists with `test_judge`."""
    reasoning_level: Optional[
        Union[Literal["off", "low", "medium", "high", "very_high"], str]
    ] = None
    """
    One of the levels `test_judge.reasoning_levels` lists for the model. Null reasons at
    the model's default level.
    """


class AgentTest(APIModel):
    test_id: str
    workspace_id: str
    name: str
    test_type: Union[Literal["next_reply", "tool", "simulation"], str]
    folder_id: Optional[str] = None
    """
    The test folder the test is in (`/v1/agent/test-folders`), null outside any folder.
    """
    created_at: str
    updated_at: str
    conversation: Optional[list[AgentTestMessage]] = None
    expectation: Optional[str] = None
    success_examples: Optional[list[str]] = None
    failure_examples: Optional[list[str]] = None
    referenced_tool: Optional[AgentTestReferencedTool] = None
    tool_parameters: Optional[list[AgentTestToolParameter]] = None
    verify_absence: Optional[bool] = None
    simulation: Optional[AgentTestSimulationConfig] = None
    channel: Optional[
        Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
    ] = None
    """
    The channel a Single Turn or Tool test plays. null is web_voice. A Simulation test
    has its own in simulation.channel.
    """
    dynamic_variables: Optional[dict[str, Union[str, int, float, bool]]] = None
    judge: Optional[AgentTestJudge] = None
    """
    The judge of a `next_reply` or `simulation` test. Null follows the workspace's Tests
    settings (`GET /v1/agent/test-settings`). A `tool` test has no judge, it is null
    there.
    """
    agent_ids: Optional[list[str]] = None
    """Agents this test is attached to."""


class AgentTestRunPlatformFee(APIModel):
    rate_usd: str
    """USD per agent reply."""
    amount_usd: str
    """`agent_replies` times `rate_usd`."""


class AgentTestRunTokenCharge(APIModel):
    tokens: int
    amount_usd: str


class AgentTestRunLLMCharge(APIModel):
    participant: Union[Literal["agent", "simulated_user", "judge"], str]
    """Whose tokens: the agent, the simulated user, or the judge."""
    model: str
    amount_usd: str
    """What these tokens charged, in USD."""
    input: Optional[AgentTestRunTokenCharge] = None
    cache_read: Optional[AgentTestRunTokenCharge] = None
    cache_write_5m: Optional[AgentTestRunTokenCharge] = None
    cache_write_1h: Optional[AgentTestRunTokenCharge] = None
    output: Optional[AgentTestRunTokenCharge] = None


class AgentTestRunUsage(APIModel):
    agent_replies: Optional[int] = None
    cost_usd: Optional[str] = None
    """
    What the run was charged in USD. `0` on a finished run that is not charged. Null
    until the run's charge is settled.
    """
    platform_fee: Optional[AgentTestRunPlatformFee] = None
    """The fee per agent reply. Null unless charged."""
    llm: Optional[list[AgentTestRunLLMCharge]] = None
    """
    LLM tokens, one entry per participant and model, by token category. With
    `platform_fee` they add up to `cost_usd`. Empty unless charged.
    """


class AgentTestTranscriptMessage(APIModel):
    role: Union[Literal["user", "agent"], str]
    text: Optional[str] = None
    turn_id: Optional[int] = None
    node_id: Optional[str] = None
    created_at: Optional[str] = None
    seq: Optional[int] = None
    answered_by_model: Optional[AgentSessionLlmModelRef] = None
    tool_line: Optional[bool] = None


class AgentTestToolCallRecord(APIModel):
    """One tool the agent invoked in a test run, as the runtime recorded it."""

    id: Optional[str] = None
    tool_name: Optional[str] = None
    tool_source: Optional[str] = None
    input: Optional[dict[str, Any]] = None
    status: Optional[str] = None
    output: Optional[str] = None
    error: Optional[str] = None
    mocked: Optional[bool] = None
    mock_source: Optional[
        Union[Literal["test", "tool", "missing", "unmatched", "real"], str]
    ] = None
    node_id: Optional[str] = None
    turn_id: Optional[int] = None
    created_at: Optional[str] = None
    seq: Optional[int] = None


class AgentTestAssertionResult(APIModel):
    kind: Union[Literal["tool_call", "forbidden_tool", "ended_by"], str]
    target: str
    tool_id: Optional[str] = None
    tool_type: Optional[
        Union[Literal["webhook", "client", "integration", "system"], str]
    ] = None
    passed: bool
    detail: Optional[str] = None


class AgentTestConditionResult(APIModel):
    name: str
    result: Union[Literal["success", "failure", "unknown"], str]
    rationale: Optional[str] = None


class AgentTestSimulationResult(APIModel):
    """
    The simulation run's result: what was said, what the agent called, the deterministic
    assertions and the judge's per-condition verdicts.
    """

    transcript: Optional[list[AgentTestTranscriptMessage]] = None
    tool_calls: Optional[list[AgentTestToolCallRecord]] = None
    assertions: Optional[list[AgentTestAssertionResult]] = None
    conditions: Optional[list[AgentTestConditionResult]] = None
    summary: Optional[str] = None
    passed: Optional[bool] = None
    llm_endpoint_errors: Optional[list[AgentSessionLlmEndpointError]] = None
    llm_fallbacks: Optional[list[AgentSessionLlmFallback]] = None


class AgentTestMockGap(APIModel):
    """
    Calls of one tool the test prepared no answer for. A run with a gap never
    passes cleanly: it fails with needs_review.
    """

    tool_name: str
    tool_id: Optional[str] = None
    tool_type: Optional[
        Union[Literal["webhook", "client", "integration", "system"], str]
    ] = None
    source: Union[Literal["missing", "unmatched"], str]
    calls: Optional[int] = None


class AgentTestBatchRun(APIModel):
    """A run as a batch lists it: the run detail without its turn results."""

    run_id: str
    test_id: str
    agent_id: str
    batch_id: Optional[str] = None
    test_type: Union[Literal["next_reply", "tool", "simulation"], str]
    repeat_index: Optional[int] = None
    """Which repeat of the test in its batch this run is."""
    status: Union[
        Literal["queued", "running", "passed", "failed", "error", "cancelled"], str
    ]
    needs_review: Optional[bool] = None
    """The judge could not decide, or a tool call had no mock answer."""
    error: Optional[str] = None
    judge: Optional[AgentTestJudge] = None
    """
    The model that judged the run and the reasoning level it judged at. Null on a `tool`
    test, which has no judge, on a run that ended before its judge was asked, and on
    `next_reply` runs from before the field existed. Simulation runs from before the
    judge could be chosen have a null level.
    """
    usage: Optional[AgentTestRunUsage] = None
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    agent_reply: Optional[str] = None
    """The reply a scripted test judged."""
    judge_reasoning: Optional[str] = None
    config_hash: Optional[str] = None
    """The agent draft's config hash the run tested."""
    latency_ms: Optional[int] = None
    simulation_result: Optional[AgentTestSimulationResult] = None
    channel: Optional[
        Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
    ] = None
    """The channel the run played."""
    turns_used: Optional[int] = None
    ended_by: Optional[
        Union[
            Literal["agent", "user", "transfer", "max_turns", "timeout", "error"], str
        ]
    ] = None
    mock_gaps: Optional[list[AgentTestMockGap]] = None


class AgentTestBatch(APIModel):
    batch_id: str
    agent_id: str
    name: Optional[str] = None
    """The name of the batch, null when it has none."""
    status: Union[Literal["running", "completed"], str]
    """running until every run has finished."""
    completed: bool
    run_count: int
    """
    Every run of the batch, one per test and repeat. It is `queued` + `running` +
    `passed` + `failed` + `errors` + `cancelled`.
    """
    queued: int
    """Runs that have not started."""
    running: int
    """Runs in progress."""
    passed: int
    failed: int
    errors: int
    """Runs in status `error`, which finished without a verdict."""
    cancelled: int
    """Runs in status `cancelled`. They are not counted in `errors`."""
    pass_rate: Optional[float] = None
    """
    passed / (passed + failed), null until a run passed or failed. Runs without a
    verdict (`error`, `cancelled`) never judged the agent and are left out.
    """
    cancelled_at: Optional[str] = None
    """When the batch was first cancelled, null if it never was."""
    trigger_source: Union[Literal["console", "api"], str]
    """Where the batch was started: the console or the API."""
    created_at: str
    """When the first run was created."""
    finished_at: Optional[str] = None
    """When the last run finished, null until the batch completed."""
    runs: list[AgentTestBatchRun]
    """
    The runs of the batch. The list is empty where the runs are left out, with
    `include_runs=false` and in the answers to a cancel and to an update.
    """


class AgentTestBatchSummary(APIModel):
    batch_id: str
    agent_id: str
    name: Optional[str] = None
    """The name of the batch, null when it has none."""
    status: Union[Literal["running", "completed"], str]
    """running until every run has finished."""
    completed: bool
    run_count: int
    """
    Every run of the batch, one per test and repeat. It is `queued` + `running` +
    `passed` + `failed` + `errors` + `cancelled`.
    """
    queued: int
    """Runs that have not started."""
    running: int
    """Runs in progress."""
    passed: int
    failed: int
    errors: int
    """Runs in status `error`, which finished without a verdict."""
    cancelled: int
    """Runs in status `cancelled`. They are not counted in `errors`."""
    pass_rate: Optional[float] = None
    """
    passed / (passed + failed), null until a run passed or failed. Runs without a
    verdict (`error`, `cancelled`) never judged the agent and are left out.
    """
    cancelled_at: Optional[str] = None
    """When the batch was first cancelled, null if it never was."""
    trigger_source: Union[Literal["console", "api"], str]
    """Where the batch was started: the console or the API."""
    created_at: str
    """When the first run was created."""
    finished_at: Optional[str] = None
    """When the last run finished, null until the batch completed."""


class AgentTestRunModels(APIModel):
    agent: Optional[str] = None
    """
    The model the agent draft was configured with when the run started, as `llm.model`
    names it; on a custom LLM the model name of its endpoint. A run recorded before the
    configured model was kept gives the model name it stored: as stored on a custom LLM,
    a model id where it maps to one, otherwise null.
    """
    simulated_user: Optional[str] = None
    """
    The model id that played the simulated user. Null when the run did not get as far as
    naming it.
    """


class AgentTestSingleStepResult(APIModel):
    """
    A Single Turn or Tool run's tested turn: what the agent said and the tools it ran,
    in the entries a simulation result has.
    """

    transcript: Optional[list[AgentTestTranscriptMessage]] = None
    tool_calls: Optional[list[AgentTestToolCallRecord]] = None


class AgentTestSnapshot(APIModel):
    """
    A test as the public API reads it, less the agents it is attached to. A run keeps
    one from when it started.
    """

    test_id: str
    workspace_id: str
    name: str
    test_type: Union[Literal["next_reply", "tool", "simulation"], str]
    folder_id: Optional[str] = None
    """
    The test folder the test is in (`/v1/agent/test-folders`), null outside any folder.
    """
    created_at: str
    updated_at: str
    conversation: Optional[list[AgentTestMessage]] = None
    expectation: Optional[str] = None
    success_examples: Optional[list[str]] = None
    failure_examples: Optional[list[str]] = None
    referenced_tool: Optional[AgentTestReferencedTool] = None
    tool_parameters: Optional[list[AgentTestToolParameter]] = None
    verify_absence: Optional[bool] = None
    simulation: Optional[AgentTestSimulationConfig] = None
    channel: Optional[
        Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
    ] = None
    """
    The channel a Single Turn or Tool test plays. null is web_voice. A Simulation test
    has its own in simulation.channel.
    """
    dynamic_variables: Optional[dict[str, Union[str, int, float, bool]]] = None
    judge: Optional[AgentTestJudge] = None
    """
    The judge of a `next_reply` or `simulation` test. Null follows the workspace's Tests
    settings (`GET /v1/agent/test-settings`). A `tool` test has no judge, it is null
    there.
    """


class AgentTestRun(APIModel):
    run_id: str
    test_id: str
    agent_id: str
    batch_id: Optional[str] = None
    test_type: Union[Literal["next_reply", "tool", "simulation"], str]
    repeat_index: Optional[int] = None
    """Which repeat of the test in its batch this run is."""
    status: Union[
        Literal["queued", "running", "passed", "failed", "error", "cancelled"], str
    ]
    needs_review: Optional[bool] = None
    """The judge could not decide, or a tool call had no mock answer."""
    error: Optional[str] = None
    judge: Optional[AgentTestJudge] = None
    """
    The model that judged the run and the reasoning level it judged at. Null on a `tool`
    test, which has no judge, on a run that ended before its judge was asked, and on
    `next_reply` runs from before the field existed. Simulation runs from before the
    judge could be chosen have a null level.
    """
    usage: Optional[AgentTestRunUsage] = None
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    agent_reply: Optional[str] = None
    """The reply a scripted test judged."""
    judge_reasoning: Optional[str] = None
    config_hash: Optional[str] = None
    """The agent draft's config hash the run tested."""
    latency_ms: Optional[int] = None
    simulation_result: Optional[AgentTestSimulationResult] = None
    channel: Optional[
        Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
    ] = None
    """The channel the run played."""
    turns_used: Optional[int] = None
    ended_by: Optional[
        Union[
            Literal["agent", "user", "transfer", "max_turns", "timeout", "error"], str
        ]
    ] = None
    mock_gaps: Optional[list[AgentTestMockGap]] = None
    models: Optional[AgentTestRunModels] = None
    """
    The models a `simulation` run played with. Null on a `next_reply` or `tool` run: the
    judge is in `judge`, and the agent's own model is the one in its configuration.
    """
    next_reply_result: Optional[AgentTestSingleStepResult] = None
    """
    What the agent said and the tools it ran in the tested turn of a `next_reply` run,
    in the entries of `simulation_result`. A `tool` or `simulation` run, and a run that
    has not executed (queued, failed to prepare, cancelled before it started), have
    null.
    """
    tool_result: Optional[AgentTestSingleStepResult] = None
    """
    What the agent said and the tools it ran in the tested turn of a `tool` run, in the
    entries of `simulation_result`. A `next_reply` or `simulation` run, and a run that
    has not executed, have null. A tool call's `mocked` is null: a single-step run does
    not report mocks.
    """
    test_snapshot: Optional[AgentTestSnapshot] = None
    """
    The test as it was when the run started, as `GET /v1/agent/tests/{test_id}` reads a
    test, without `agent_ids`. Dynamic variables stay the `{{name}}` placeholders the
    test holds. Compare the snapshots of two runs to see what changed in the test
    between them. It stays after the test is deleted. null on a run from before
    snapshots were kept.
    """


class AgentTestRunSummary(APIModel):
    run_id: str
    test_id: str
    agent_id: str
    batch_id: Optional[str] = None
    test_type: Union[Literal["next_reply", "tool", "simulation"], str]
    repeat_index: Optional[int] = None
    """Which repeat of the test in its batch this run is."""
    status: Union[
        Literal["queued", "running", "passed", "failed", "error", "cancelled"], str
    ]
    needs_review: Optional[bool] = None
    """The judge could not decide, or a tool call had no mock answer."""
    error: Optional[str] = None
    judge: Optional[AgentTestJudge] = None
    """
    The model that judged the run and the reasoning level it judged at. Null on a `tool`
    test, which has no judge, on a run that ended before its judge was asked, and on
    `next_reply` runs from before the field existed. Simulation runs from before the
    judge could be chosen have a null level.
    """
    usage: Optional[AgentTestRunUsage] = None
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


class AgentTestSettings(APIModel):
    """The Tests settings of a workspace, shared by every test in it."""

    workspace_id: str
    """The workspace these settings belong to."""
    judge: AgentTestJudge
    """
    The judge of a Single Turn or Simulation test that names no `judge` of its own, with
    the reasoning level it judges at. Always the judge such a test is judged by.
    """
    judge_is_default: bool
    """True while the workspace has not set `judge` and reads the platform default."""


class AgentTestSummary(APIModel):
    test_id: str
    workspace_id: str
    name: str
    test_type: Union[Literal["next_reply", "tool", "simulation"], str]
    folder_id: Optional[str] = None
    """
    The test folder the test is in (`/v1/agent/test-folders`), null outside any folder.
    """
    agent_ids: Optional[list[str]] = None
    """Agents this test is attached to."""
    created_at: str
    updated_at: str


class AgentTestTool(APIModel):
    id: str
    """
    The id to reference in tests. Webhook and client tools use their tool id,
    integration tools use <provider_key>:<tool_name>, system tools use their tool name,
    such as _end_call.
    """
    name: str
    type: Union[Literal["webhook", "client", "integration", "system"], str]
    description: Optional[str] = None
    provider_key: Optional[str] = None
    """The integration provider, integration tools only."""
    writes: Optional[bool] = None
    """An integration tool that changes data. It cannot run for real in a test."""
    has_own_mock: Optional[bool] = None
    """
    The tool answers from its own mock when a simulation mocks every tool and the test
    has no entry for it. Always true for a system tool, which never takes a mock.
    """
    expects_response: Optional[bool] = None
    """
    False for a client tool that does not wait for an answer, which cannot be mocked.
    """
    available_on_phone: Optional[bool] = None
    """False for client tools, which need a client and never run on phone calls."""
    channels: Optional[
        list[Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]]
    ] = None
    """
    The channels the agent has the tool on. Client tools are on web_voice only,
    _transfer_call on the two phone channels, _press_keys and _skip_turn on
    phone_outbound.
    """


class AgentWebhookArgumentPayload(APIModel):
    name: str
    description: Optional[str] = None


class ToolHeader(APIModel):
    name: str
    kind: Union[Literal["custom", "authorization_bearer", "authorization_basic"], str]
    value: Optional[str] = Field(default=None, repr=False)
    """
    Header value; null for write-only headers: the credential kinds
    (authorization_bearer / authorization_basic) and custom headers whose name looks
    like a credential (containing auth, token, secret, password, cookie, signature,
    credential, bearer, jwt, api-key or a standalone key).
    """
    has_secret: Optional[bool] = None
    """
    Whether a write-only header has a stored value; the value itself is never returned.
    """


class AgentWebhookMockResponsePayload(APIModel):
    name: Optional[str] = None
    status_code: Optional[int] = None
    content_type: Optional[str] = None
    body: Optional[str] = None


class AgentToolPreToolSpeech(APIModel):
    mode: Union[Literal["auto", "off", "static"], str]
    message: Optional[str] = None
    """What to say. Required, and only used, when `mode` is `static`."""


class AgentWebhookToolSigningStatus(APIModel):
    """
    Request signing state of a webhook tool. Secret values never appear in reads: the
    rotate call returns the new secret once.
    """

    enabled: Optional[bool] = None
    """
    Whether requests carry `X-Fish-Webhook-Signature` (HMAC-SHA256 over `{t}.{body}`,
    the post-call webhook scheme).
    """
    secret_created_at: Optional[str] = None
    previous_secret_expires_at: Optional[str] = None
    """
    Set while the rotated-out secret still signs as a second `v1`; null once it expired
    or was revoked.
    """


class AgentToolWarning(APIModel):
    code: Literal["parameters_not_sent"]
    """
    `parameters_not_sent`: the tool sends a request body but has no `body_template`, and
    these parameters appear in neither `url` nor `headers`, so they never reach the
    endpoint.
    """
    parameters: list[str]
    """Names of the parameters the endpoint will not receive."""
    message: str


class AgentTool(APIModel):
    tool_id: str
    workspace_id: str
    name: str
    description: Optional[str] = None
    tool_type: Union[Literal["webhook", "client"], str]
    method: Union[Literal["GET", "POST", "PUT", "PATCH", "DELETE"], str]
    url: str
    used_by: Optional[int] = None
    """How many agents reference this tool in their draft configuration."""
    created_at: str
    updated_at: str
    arguments: Optional[list[AgentWebhookArgumentPayload]] = None
    """
    Older shape of `parameters`: each entry becomes a required string parameter.
    Mutually exclusive with `parameters` in one request. Reads return both, `arguments`
    being the string parameters of the schema.
    """
    parameters: dict[str, Any]
    """
    Call parameters as a JSON Schema object (draft 2020-12): `type: object` (filled in
    when omitted), `properties`, `required`. Standard meaning throughout: `required`
    means the key must be present, `type: ["string", "null"]` allows null, `minLength:
    1` makes a string non-empty, `enum` and `pattern` constrain the value, `default`
    fills a key the model left out. Mutually exclusive with `arguments` in one request.
    A tool created with `parameters` starts in `parameter_mode: strict`.
    """
    parameter_mode: Optional[Union[Literal["legacy", "strict"], str]] = None
    """
    Whether the agent runtime checks each call's arguments against `parameters` before
    running the tool. `legacy` (the default for tools created with `arguments`, and
    every tool from before this field existed): no check, the model's arguments run as
    sent. `strict` (the default for tools created with `parameters`): a call that does
    not satisfy the schema is refused and the model is told to ask the caller for the
    missing information, and the LLM provider's constrained decoding is turned on where
    the model supports it (OpenAI models and a custom OpenAI-compatible endpoint receive
    the tool with `strict: true`, Gemini on the platform's native channel runs validated
    function calling). Changing `parameters` never changes the mode, and the mode can be
    changed on its own.
    """
    content_type: str
    body_template: Optional[str] = None
    headers: Optional[list[ToolHeader]] = None
    timeout_seconds: int
    error_handling: Union[Literal["passthrough", "hide"], str]
    mock_responses: Optional[list[AgentWebhookMockResponsePayload]] = None
    expects_response: Optional[bool] = None
    execution_mode: Optional[
        Union[Literal["blocking", "fire_and_forget", "background"], str]
    ] = None
    pre_tool_speech: Optional[AgentToolPreToolSpeech] = None
    """
    What the caller hears as this tool starts, when the agent's own reply has not said
    anything yet. `auto` (the default for a new tool): the platform decides for each
    call whether a line is worth saying, and the model writes the line when one is
    said. `static`: the agent says `message` as written (required, one language). `off`:
    nothing (what a tool created before this field reads as). Applies to blocking
    webhook tools and to client tools with `expects_response: true`. It is stored but
    not used for other tools.
    """
    signing: Optional[AgentWebhookToolSigningStatus] = None
    """
    Request signing state. Secrets are write-only: rotate returns the new one once.
    """
    warnings: Optional[list[AgentToolWarning]] = None
    """
    Problems with a saved tool that do not stop it from being saved. Empty when there
    are none.
    """


class AgentToolSigningSecret(APIModel):
    secret: str = Field(repr=False)
    """The new signing secret. Store it now: it is never returned again."""
    signing: AgentWebhookToolSigningStatus


class AgentToolSummary(APIModel):
    tool_id: str
    workspace_id: str
    name: str
    description: Optional[str] = None
    tool_type: Union[Literal["webhook", "client"], str]
    method: Union[Literal["GET", "POST", "PUT", "PATCH", "DELETE"], str]
    url: str
    used_by: Optional[int] = None
    """How many agents reference this tool in their draft configuration."""
    created_at: str
    updated_at: str


class AgentToolTestResult(APIModel):
    """
    Result of one real request to a webhook tool's endpoint. A failure to reach your
    endpoint is reported in `error`, not as an HTTP error.
    """

    status_code: Optional[int] = None
    """HTTP status your endpoint returned; null when it was never reached."""
    status_text: Optional[str] = None
    """Reason phrase that came with the status, if any."""
    latency_ms: int
    """Time from sending the request to the response, in milliseconds."""
    response_body: Optional[str] = None
    """Response body as text, cut to a size limit (see `response_truncated`)."""
    response_headers: Optional[dict[str, str]] = Field(default=None, repr=False)
    """Response headers from your endpoint."""
    response_truncated: Optional[bool] = None
    """
    True when `response_body` was cut because the response was larger than the limit.
    """
    error: Optional[str] = None
    """
    Short reason when the request could not be completed; null when your endpoint
    answered.
    """


class AgentVersion(APIModel):
    version_number: int
    version_title: Optional[str] = None
    version_description: Optional[str] = None
    config_hash: str
    published_at: str
    is_live: bool
    """
    Whether this is the version new sessions run. Exactly one version of an agent is
    live, and after a rollback it is not necessarily the highest version_number.
    """
    config: AgentConfig
    """The immutable configuration snapshot this version pinned at publish time."""


class AgentWidget(APIModel):
    """
    Display config for the embeddable `<fish-agent>` widget.

    Served without authentication for public agents; HTML attributes on the embed tag
    override every field. Grows alongside the Builder widget tab (greeting, policy
    switches, styles) — additions only, never renames.
    """

    agent_name: str
    avatar: Optional[
        Annotated[
            Union[AgentOrbAvatar, AgentImageAvatar],
            one_of("type", {"orb": AgentOrbAvatar, "image": AgentImageAvatar}),
        ]
    ] = None
    """
    Custom avatar for the widget: either a two-color gradient orb or an HTTPS image URL.
    Null when the widget uses its built-in default orb.
    """


class WebhookSession(APIModel):
    session_id: str
    agent_id: str
    source: Union[Literal["api_key", "dashboard", "public", "phone", "whatsapp"], str]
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
    direction: Union[Literal["inbound", "outbound"], str]
    dial_status: Optional[
        Union[Literal["answered", "busy", "no_answer", "failed"], str]
    ]
    dial_sip_status: Optional[int]
    dial_sip_reason: Optional[str]
    answered_by: Optional[Union[Literal["human", "voicemail", "unknown"], str]]
    """Deprecated."""
    do_not_call_requested: Optional[bool] = None
    callback_requested: Optional[bool] = None
    callback_at: Optional[str] = None
    """When to call again, UTC with a `Z` suffix."""
    callback_time_stated: Optional[bool] = None
    caller_number: str
    """E.164. An empty string on web sessions and when the number is withheld."""
    caller_id_withheld: Optional[bool]
    dialed_number: str
    sip_call_id: str
    call_sid: str
    batch_call_id: Optional[str]
    """Reserved. Always null today."""
    campaign: Optional[SessionCampaign]
    """The campaign that placed the call. Null on every other session."""
    started_at: Optional[str]
    """
    UTC with a `Z` suffix. The sessions API writes the same instant with an offset.
    """
    ended_at: Optional[str]
    duration_seconds: Optional[int]
    end_user_id: str
    metadata: dict[str, Any]
    agent_name: str
    config_hash: str
    keypad_menu: Optional[AgentSessionKeypadMenu] = None
    id: str
    """
    Use `session_id`.

    Deprecated.
    """
    branch_id: str
    """
    Internal identifier.

    Deprecated.
    """
    conversation_started_at: Optional[str]
    """
    Use `started_at`.

    Deprecated.
    """
    conversation_ended_at: Optional[str]
    """
    Use `ended_at`.

    Deprecated.
    """


class WebhookAnalysis(APIModel):
    status: Union[Literal["queued", "running", "completed", "skipped", "error"], str]
    summary: Optional[str]
    data: list[AgentSessionAnalysisDataValue]
    criteria_results: list[AgentSessionAnalysisCriterionResult]
    error: Optional[str]
    transcript_incomplete: bool
    output_limit_reached: bool
    """
    The analysis reached its output length limit. Completed entries are kept; unreached
    data fields are null and unreached criteria are `unknown`.
    """
    finished_at: Optional[str]


class CallAnalyzedEvent(APIModel):
    event: Literal["call.analyzed"]
    event_id: str
    """
    The same on every endpoint and every retry of this event. Use it to drop duplicates.
    """
    session: WebhookSession
    analysis: WebhookAnalysis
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
    ]
    """
    The timeline of the call, as in `GET /v1/agent/sessions/{session_id}`. Null when it
    could not be read.
    """


class CallEndedEvent(APIModel):
    event: Literal["call.ended"]
    event_id: str
    """
    The same on every endpoint and every retry of this event. Use it to drop duplicates.
    """
    session: WebhookSession
    ended_reason: Optional[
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
    ]
    """
    The same value as `session.end_reason`. Null in the rare case it is not settled at
    delivery time.
    """
    llm_endpoint_errors: Optional[list[AgentSessionLlmEndpointError]]
    """
    Failures of your custom LLM endpoint during the session. Empty on platform models,
    null when they could not be read.
    """
    engine_fallbacks: Optional[list[AgentSessionEngineFallback]]
    """
    Each time the session did not speak with the speech engine or voice the agent is set
    up with, oldest first. Empty when it spoke as the agent is set up, null when they
    could not be read.
    """
    llm_fallbacks: Optional[list[AgentSessionLlmFallback]]
    """
    Every move of a reply to another model, oldest first, including any whose
    `call.llm_fallback` did not arrive. Empty when the session stayed on its own model,
    null when they could not be read.
    """


class InboundCall(APIModel):
    caller_number: str
    """E.164. An empty string when the caller's number is withheld."""
    caller_id_withheld: bool
    dialed_number: str
    """E.164."""
    agent_id: str
    phone_number_id: str
    call_sid: str
    """
    Twilio's CallSid. An empty string when the call did not come through a Twilio
    number.
    """
    session_id: str
    """The id the call's session gets once the call connects."""


class CallInboundEvent(APIModel):
    event: Literal["call.inbound"]
    call: InboundCall


class CallLlmFallbackEvent(APIModel):
    event: Literal["call.llm_fallback"]
    event_id: str
    """
    The same on every endpoint and every retry of this event. Use it to drop duplicates.
    """
    session: WebhookSession
    fallback: AgentSessionLlmFallback


class CallingWindow(APIModel):
    """Some weekdays, from `start` up to `end` on the local clock."""

    days: list[Union[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"], str]]
    start: str
    end: str
    """Later than `start` on the same day. 24:00 is midnight."""


class CallingHours(APIModel):
    timezone: str
    """The campaign's time zone, an IANA name."""
    contact_timezone: Optional[Union[Literal["infer", "provided", "campaign"], str]] = (
        None
    )
    """
    Which clock each contact's calling hours are read on. `infer`: the contact's own
    `timezone`, else the zones its number can be in, else the campaign's. `provided`:
    the contact's own `timezone`, else the campaign's. `campaign`: the campaign's for
    everyone.
    """
    windows: Optional[list[CallingWindow]] = None
    excluded_dates: Optional[list[str]] = None
    """
    Dates no call is placed on, each written YYYY-MM-DD and read on the same clock as
    the windows.
    """


class CampaignRetry(APIModel):
    after_seconds: int
    """Seconds after the call before it ended."""


class CampaignOutcome(APIModel):
    id: str
    name: str
    prompt: str


class CampaignFunnel(APIModel):
    steps: list[CampaignOutcome]


class CampaignOutcomes(APIModel):
    funnels: Optional[list[CampaignFunnel]] = None
    others: Optional[list[CampaignOutcome]] = None


class CampaignCounts(APIModel):
    total: Optional[int] = None
    pending: Optional[int] = None
    in_progress: Optional[int] = None
    reached: Optional[int] = None
    not_reached: Optional[int] = None
    do_not_call: Optional[int] = None
    invalid: Optional[int] = None
    removed: Optional[int] = None
    canceled: Optional[int] = None
    calls_placed: Optional[int] = None


class CampaignNextCall(APIModel):
    at: str
    """The earliest instant of the call, moved into the calling hours."""
    callback: bool
    """The contact asked to be called back."""
    reason: Optional[
        Union[Literal["calling_hours", "redial", "callback", "scheduled"], str]
    ] = None
    """Why the next call waits: `calling_hours`, `redial`, `callback` or `scheduled`."""
    timezone: Optional[str] = None
    """The IANA time zone(s) that govern the next call's calling hours."""


class Campaign(APIModel):
    id: str
    workspace_id: str
    name: str
    agent_id: str
    phone_number_ids: list[str]
    start_at: Optional[str]
    end_at: Optional[str]
    calling_hours: CallingHours
    retries: list[CampaignRetry]
    max_concurrency: int
    voicemail_message_on: Union[Literal["last_call", "every_call"], str]
    default_dynamic_variables: dict[str, Union[str, int, float, bool]]
    outcomes: CampaignOutcomes
    outcomes_judging: Optional[bool] = None
    """
    Calls answered earlier are being sorted: the ones never sorted, after `outcomes`
    changed, or the ones agents.campaigns.rejudge_outcomes sorts again. The report moves
    until it is false.
    """
    contact_fields: list[str]
    status: Union[
        Literal["draft", "scheduled", "running", "paused", "completed", "stopped"], str
    ]
    pause_reason: Optional[str] = None
    """
    Paused only: `manual`, or the reason a dial was refused with, as on the phone calls
    API.
    """
    pause_details: Optional[dict[str, Any]] = None
    stop_reason: Optional[str] = None
    """Stopped only: `manual` or `end_at_reached`."""
    counts: CampaignCounts
    next_call: Optional[CampaignNextCall] = None
    """
    Running with no call under way (or draft with contacts on read and update): the
    earliest call the campaign waits for. Null when a contact is due now.
    """
    started_at: Optional[str]
    finished_at: Optional[str]
    created_at: str
    updated_at: str


class CampaignCall(APIModel):
    """One call to a contact. The values are the session's."""

    session_id: str
    attempt: int
    started_at: Optional[str] = None
    duration_seconds: Optional[int] = None
    dial_status: Optional[str] = None
    answered_by: Optional[str] = None
    callback_requested: Optional[bool] = None
    callback_at: Optional[str] = None
    callback_time_stated: Optional[bool] = None
    voicemail_message_left: Optional[bool] = None
    """
    True when a voicemail answered and the agent said its voicemail message to it. False
    on a voicemail it hung up on and on every other answered call. Null on a call that
    was not answered or has not been read yet.
    """


class CampaignContactOutcome(APIModel):
    id: str
    """
    The id of one of the campaign's outcomes, `other` (the call fits none of them) or
    `do_not_call` (the person asked not to be called again).
    """
    name: Optional[str] = None
    """Null for `other` and `do_not_call`."""


class CampaignContactAnalysis(APIModel):
    """The post-call analysis of the contact's last call a person answered."""

    session_id: str
    summary: Optional[str] = None
    data: list[AgentSessionAnalysisDataValue]


class CampaignContact(APIModel):
    id: str
    campaign_id: str
    to_number: str
    dynamic_variables: dict[str, Union[str, int, float, bool]]
    metadata: dict[str, Any]
    timezone: Optional[str]
    resolved_timezone: Optional[str] = None
    """The IANA time zone(s) this contact's calling hours are read on."""
    start_at: Optional[str]
    status: Union[
        Literal[
            "pending",
            "in_progress",
            "reached",
            "not_reached",
            "do_not_call",
            "invalid",
            "removed",
            "canceled",
        ],
        str,
    ]
    attempt_count: int
    next_attempt_at: Optional[str] = None
    """
    Pending only: the earliest instant of the next call, moved into the calling hours.
    """
    next_attempt_callback: Optional[bool] = None
    removal_pending: Optional[bool] = None
    last_call: Optional[CampaignCall] = None
    outcome: Optional[CampaignContactOutcome] = None
    """
    What the contact's last call a person answered was sorted into. Null when nobody
    answered yet, the campaign has no outcomes and the person did not ask to be left
    alone, the call is not sorted yet, or its content is past its retention.
    """
    fields: Optional[dict[str, Optional[Union[bool, float, str]]]] = None
    """The campaign's `contact_fields` on that same call, by name."""
    created_at: str
    callback_summary: Optional[str] = None
    calls: list[CampaignCall]
    analysis: Optional[CampaignContactAnalysis] = None


class CampaignContactSummary(APIModel):
    id: str
    campaign_id: str
    to_number: str
    dynamic_variables: dict[str, Union[str, int, float, bool]]
    metadata: dict[str, Any]
    timezone: Optional[str]
    resolved_timezone: Optional[str] = None
    """The IANA time zone(s) this contact's calling hours are read on."""
    start_at: Optional[str]
    status: Union[
        Literal[
            "pending",
            "in_progress",
            "reached",
            "not_reached",
            "do_not_call",
            "invalid",
            "removed",
            "canceled",
        ],
        str,
    ]
    attempt_count: int
    next_attempt_at: Optional[str] = None
    """
    Pending only: the earliest instant of the next call, moved into the calling hours.
    """
    next_attempt_callback: Optional[bool] = None
    removal_pending: Optional[bool] = None
    last_call: Optional[CampaignCall] = None
    outcome: Optional[CampaignContactOutcome] = None
    """
    What the contact's last call a person answered was sorted into. Null when nobody
    answered yet, the campaign has no outcomes and the person did not ask to be left
    alone, the call is not sorted yet, or its content is past its retention.
    """
    fields: Optional[dict[str, Optional[Union[bool, float, str]]]] = None
    """The campaign's `contact_fields` on that same call, by name."""
    created_at: str


class CampaignContactRejection(APIModel):
    index: int
    """The row's position in `contacts`, from 0."""
    to_number: str
    reason: str
    contact_id: Optional[str] = None
    """`duplicate`: the contact already there."""
    variables: Optional[list[str]] = None
    """`missing_dynamic_variables`: the names."""


class CampaignContactsAddResult(APIModel):
    added: int
    rejected: list[CampaignContactRejection]


class CampaignOutcomesOutdated(APIModel):
    """
    Calls sorted under other outcomes than the campaign holds now. In a report: the ones
    that can be sorted again, and what that would cost.
    From agents.campaigns.rejudge_outcomes: the ones it sorts again, and what it
    charged.
    """

    calls: int
    """
    The number of these calls, at most one for each contact. 0 when there is none, once
    you had them sorted again, and once the outcomes are put back as they were when the
    calls were sorted.
    """
    rate_usd: str
    """USD for one call sorted again."""
    amount_usd: str
    """
    In a report, `calls` times `rate_usd`. From agents.campaigns.rejudge_outcomes, what
    was charged.
    """


class CampaignCallResultCount(APIModel):
    result: Union[
        Literal[
            "conversation",
            "voicemail_message",
            "voicemail",
            "no_conversation",
            "no_answer",
            "busy",
            "failed",
            "in_progress",
        ],
        str,
    ]
    """
    `conversation`: a person answered. `voicemail_message`: a voicemail answered and the
    agent left its message. `voicemail`: a voicemail answered and the agent hung
    up. `no_conversation`: answered with nothing to read. `in_progress`: no result yet.
    """
    calls: int


class CampaignAttemptCount(APIModel):
    attempt: int
    """Which call to its contact, from 1."""
    calls: int
    conversations: int
    """The calls a person answered."""


class CampaignHourCount(APIModel):
    hour: int
    """The hour the calls started in, on each contact's own clock."""
    calls: int
    conversations: int
    """The calls a person answered."""


class CampaignOutcomeCount(APIModel):
    id: str
    name: str
    contacts: int


class CampaignFunnelCounts(APIModel):
    steps: list[CampaignOutcomeCount]
    """Each with the contacts at that step or a later one."""


class CampaignOutcomeCounts(APIModel):
    """
    The contacts a person answered, by what their last such call was sorted into. Each
    is in one place.
    """

    funnels: list[CampaignFunnelCounts]
    others: list[CampaignOutcomeCount]
    other: int
    """
    Answered contacts in none of the campaign's outcomes, the ones not sorted yet among
    them.
    """
    do_not_call: int
    """Answered contacts who asked not to be called again."""
    outdated: CampaignOutcomesOutdated
    """
    The calls sorted under other outcomes than the campaign holds now.
    agents.campaigns.rejudge_outcomes sorts them again.
    """


class CampaignNotAnsweredCount(APIModel):
    called: bool
    """Whether a call was placed to them."""
    status: Union[
        Literal[
            "pending",
            "in_progress",
            "reached",
            "not_reached",
            "do_not_call",
            "invalid",
            "removed",
            "canceled",
        ],
        str,
    ]
    contacts: int


class CampaignReport(APIModel):
    """
    What a campaign's calls reached and what came of its contacts. A removed contact
    leaves the contact counts. One removed after the content of its call was gone stays
    in them: what it was counted as cannot be taken out any more. The calls of a removed
    contact stay in the call counts.
    """

    called: int
    """Contacts called at least once."""
    answered: int
    """
    Contacts a person answered at least once, whatever their status now: one waiting for
    a callback and one who asked not to be called again are among them.
    """
    call_results: list[CampaignCallResultCount]
    """The calls by what they reached. A result no call has is left out."""
    calls_by_attempt: list[CampaignAttemptCount]
    """
    The calls by which call to their contact they were. Calls with no result yet are
    left out.
    """
    calls_by_hour: list[CampaignHourCount]
    """
    The calls by the hour they started in. Calls with no result yet, and hours with no
    call, are left out.
    """
    analysis_fields: list[AgentAnalysisDataField]
    """
    The data fields of the agent's published post-call analysis: what the campaign's
    `contact_fields` can name.
    """
    outcomes: CampaignOutcomeCounts
    not_answered: list[CampaignNotAnsweredCount]
    """
    The contacts no person has answered, by whether a call was placed to them and by
    their status. With `answered` they are every contact of the campaign.
    """


class DependentAgent(APIModel):
    agent_id: str
    name: str


class DoNotCallAddResult(APIModel):
    added: int
    """Numbers put on the list by this request."""
    already_listed: int
    """Numbers that were on it already."""
    invalid: list[str]
    """Values that are not phone numbers in E.164, as sent."""


class DoNotCallEntry(APIModel):
    id: str
    phone_number: str
    """The number, in E.164."""
    source: Union[Literal["call", "manual", "api"], str]
    """
    How the number got on the list. `call`: the person asked not to be called again
    during an outbound call. `manual`: added in the console. `api`: added through this
    API.
    """
    session_id: Optional[str] = None
    """The call the request was made in (`call`)."""
    created_by: Optional[str] = None
    """The user who added it (`manual`)."""
    created_at: str
    """When it was added, UTC."""


class DoNotCallRemoveResult(APIModel):
    removed: int
    """Numbers taken off the list."""
    not_listed: int
    """Numbers that were not on it."""
    invalid: list[str]
    """Values that are not phone numbers in E.164, as sent."""


class IntegrationConnectionUsedByAgent(APIModel):
    agent_id: str
    agent_name: str


class IntegrationConnection(APIModel):
    connection_id: str
    workspace_id: str
    provider_key: str
    name: str
    auth_kind: str
    status: Union[
        Literal["active", "refresh_failed", "revoked", "credential_invalid"], str
    ]
    status_detail: Optional[str] = None
    status_updated_at: str
    account_email: Optional[str] = None
    account_name: Optional[str] = None
    granted_scopes: list[str]
    settings: dict[str, Any]
    used_by: list[IntegrationConnectionUsedByAgent]
    created_at: str
    updated_at: str
    last_used_at: Optional[str] = None


class IntegrationCredential(APIModel):
    """Static-credential providers: what the connect form asks for."""

    label: str
    help_url: str
    help_text: str
    placeholder: str
    required_scopes: list[str]


class IntegrationProviderTool(APIModel):
    name: str
    display_name: str
    description: str
    risk: Union[Literal["read", "write"], str]
    default_enabled: bool


class IntegrationOptionChoice(APIModel):
    value: str
    label: str
    description: str


class IntegrationOption(APIModel):
    """
    A provider-declared switch the dashboard renders without knowing the provider:
    connect options are stored in connection settings, attachment options in the agent
    attachment settings, both under `key`.
    """

    key: str
    kind: Union[Literal["boolean", "choice"], str]
    label: str
    description: str
    default: Optional[Union[bool, str]]
    choices: list[IntegrationOptionChoice]


class IntegrationProvider(APIModel):
    provider_key: str
    display_name: str
    description: str
    auth_kind: str
    credential: Optional[IntegrationCredential] = None
    tools: list[IntegrationProviderTool]
    recommended_prompt: str
    connect_options: list[IntegrationOption]
    attachment_options: list[IntegrationOption]


class KnowledgeFolder(APIModel):
    folder_id: str
    workspace_id: str
    name: str
    created_at: str
    updated_at: str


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
    source_url: Optional[str] = None
    """
    The web page this source was imported from; null for a source made from an uploaded
    file. Its text is what the page held when it was last read, and
    agents.knowledge.sources.refresh reads it again.
    """
    last_fetched_at: Optional[str] = None
    """
    When the web page at `source_url` was last read, whether or not its text had
    changed. Null for a source made from a file.
    """
    refresh_frequency: Optional[Union[Literal["off", "daily", "weekly"], str]] = None
    """
    How often the web page at `source_url` is read again by itself. `off` (the default)
    reads it only when agents.knowledge.sources.refresh is called. While it is `daily`
    or `weekly`, sessions use the source's newest text without the agent being
    published again: see `knowledge_base.knowledge_sources[].follows_latest` on the
    agent config. Always `off` for a source made from a file.
    """
    next_refresh_at: Optional[str] = None
    """
    When the page is read next by the automatic refresh. Null while `refresh_frequency`
    is `off`, and while the refresh is paused after five failed reads in a row
    (`refresh_error` then says why). Refreshing by hand, or setting `refresh_frequency`
    again, resumes it.
    """
    refresh_error: Optional[str] = None
    """
    Why the last automatic read of the page did not replace the source's text, which
    stays what it was. Null after a read that worked.
    """
    created_at: str
    updated_at: str
    content: str
    """The full current text content."""


class KnowledgeSourceSummary(APIModel):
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
    source_url: Optional[str] = None
    """
    The web page this source was imported from; null for a source made from an uploaded
    file. Its text is what the page held when it was last read, and
    agents.knowledge.sources.refresh reads it again.
    """
    last_fetched_at: Optional[str] = None
    """
    When the web page at `source_url` was last read, whether or not its text had
    changed. Null for a source made from a file.
    """
    refresh_frequency: Optional[Union[Literal["off", "daily", "weekly"], str]] = None
    """
    How often the web page at `source_url` is read again by itself. `off` (the default)
    reads it only when agents.knowledge.sources.refresh is called. While it is `daily`
    or `weekly`, sessions use the source's newest text without the agent being
    published again: see `knowledge_base.knowledge_sources[].follows_latest` on the
    agent config. Always `off` for a source made from a file.
    """
    next_refresh_at: Optional[str] = None
    """
    When the page is read next by the automatic refresh. Null while `refresh_frequency`
    is `off`, and while the refresh is paused after five failed reads in a row
    (`refresh_error` then says why). Refreshing by hand, or setting `refresh_frequency`
    again, resumes it.
    """
    refresh_error: Optional[str] = None
    """
    Why the last automatic read of the page did not replace the source's text, which
    stays what it was. Null after a read that worked.
    """
    created_at: str
    updated_at: str


class LLMTokenRates(APIModel):
    input: str
    """Input tokens neither read from nor written to the prompt cache."""
    cache_read: str
    """Input tokens read from the prompt cache."""
    cache_write_5m: Optional[str]
    """
    Input tokens written to the prompt cache. Null when the model has no cache write
    charge.
    """
    output: str
    """Output tokens, reasoning tokens included."""


class LLMLongContextRates(APIModel):
    over_prompt_tokens: int
    """
    A request whose prompt is larger than this many tokens bills at these rates. The
    prompt is its input, cache read and cache write tokens together.
    """
    usd_per_million_tokens: LLMTokenRates


class LLMTestJudgeLevel(APIModel):
    level: Union[Literal["off", "low", "medium", "high", "very_high"], str]
    default: bool
    """The level the model judges at when a judge names none."""


class LLMTestJudge(APIModel):
    reasoning_levels: list[LLMTestJudgeLevel]
    """The reasoning levels a judge of this model may name."""


class LLMModel(APIModel):
    id: Union[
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
            "fishaudio/realtime-1-mini",
            "anthropic/claude-haiku-5.5",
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
            "google/gemma-4-26b-a4b-it",
        ],
        str,
    ]
    """The model id, as set in `llm.model` on an agent's config."""
    included_in_conversation_rate: bool
    """
    Whether the conversation rate covers this model's tokens. When true, a conversation
    on the model has no LLM charge, and its rates apply where no conversation rate is
    charged, such as Simulation tests.
    """
    usd_per_million_tokens: LLMTokenRates
    """
    What the model's tokens cost in USD per one million tokens, by token category, as
    decimal strings.
    """
    long_context: Optional[LLMLongContextRates]
    """
    Rates that replace `usd_per_million_tokens` on a request with a long prompt. Null
    when the model has no such tier.
    """
    reference_latency_ms: Optional[int]
    """
    A reference time to the model's first token on a voice turn, in milliseconds. It is
    a measured median for comparing models, and the latency of a call varies with its
    prompt and the time of day. Null when the model has no measurement.
    """
    max_system_prompt_tokens: int
    """
    The longest `prompt.system_prompt` an agent on this model can save, in o200k_base
    tokens. A longer one is rejected with 422.
    """
    test_judge: Optional[LLMTestJudge]
    """
    How the model judges `next_reply` and `simulation` tests, as the `judge` of a test
    or of a workspace's Tests settings. Null when it cannot judge them.
    """


class PhoneCall(APIModel):
    session_id: str
    status: Optional[Literal["queued"]] = None


class PhoneCallDialFinishedEvent(APIModel):
    event: Literal["phone_call.dial_finished"]
    event_id: str
    """
    The same on every endpoint and every retry of this event. Use it to drop duplicates.
    """
    session: WebhookSession
    dial_status: Union[Literal["answered", "busy", "no_answer", "failed"], str]
    dial_sip_status: Optional[int]
    dial_sip_reason: Optional[str]
    answered_by: Optional[Union[Literal["human", "voicemail", "unknown"], str]]
    """
    Answering-machine detection has been removed. `unknown` once the call is answered,
    null before.

    Deprecated.
    """


class WhatsAppSettings(APIModel):
    """The four switches of a WhatsApp number, always all present."""

    calling_enabled: bool
    """
    Whether the number takes WhatsApp calls. Changing it also turns calling on or off at
    Meta, and Meta may refuse (Business Verification, messaging limit).
    """
    messaging_enabled: bool
    """Whether the agent replies to WhatsApp messages sent to this number."""
    audio_reply_enabled: bool
    """Reply to messages with a voice note instead of text. Off by default."""
    typing_indicator_enabled: bool
    """Show the typing indicator while the agent prepares a reply."""


class PhoneNumber(APIModel):
    phone_number_id: str
    workspace_id: str
    phone_number: str
    """E.164, e.g. +14155550123."""
    provider: Union[Literal["livekit", "twilio", "sip", "whatsapp"], str]
    label: Optional[str] = None
    agent_id: Optional[str]
    """Inbound calls route to this agent; unbound numbers ring busy."""
    transfer_caller_id: Optional[
        Union[Literal["agent_number", "original_caller"], str]
    ] = None
    """
    Managed `twilio` numbers: the caller ID a transfer target sees, on cold and warm
    transfers alike. `agent_number` shows this number, `original_caller` shows the
    caller's own number (a warm transfer falls back to this number when the caller
    withholds theirs). `null` for imported `sip` numbers, whose carrier decides.
    """
    cold_transfer_use_original_caller: Optional[bool] = None
    """Deprecated, read `transfer_caller_id`. True when it is `original_caller`."""
    cold_transfer_use_original_caller_effective: Optional[bool] = None
    """
    Deprecated, read `caller_id_sync_status`. Whether the carrier has confirmed the
    original caller policy for cold transfers, `null` while unknown.
    """
    caller_id_sync_status: Optional[
        Union[Literal["synced", "pending", "error", "carrier_managed"], str]
    ] = None
    """
    `synced` once the carrier confirmed the policy, `pending` while it is being applied,
    `error` when the last attempt failed (send `retry_caller_id_sync`),
    `carrier_managed` for imported `sip` numbers.
    """
    caller_id_sync_error: Optional[str] = None
    """Why the last synchronization failed; empty otherwise."""
    status: Union[Literal["provisioning", "active", "error", "released"], str]
    status_reason: Optional[
        Union[
            Literal["out_of_credit", "provisioning_failed", "released_by_carrier"], str
        ]
    ] = None
    """
    Why the number is in `error`, `null` in every other status. `out_of_credit` means
    the API credit balance could not pay the number's monthly fee, so the number is
    suspended and refuses calls. Top up API credit and it resumes by itself. A number
    left unpaid for 30 days is released, see `unpaid_release_at`. The team's owner and
    admins get an email when the number is suspended, a week before its release, and
    once it was released. `provisioning_failed` means buying or importing the number did
    not finish and it cannot take calls. Release it, then buy or import the number
    again. `released_by_carrier` means the carrier took the number back, so it can no
    longer place or take calls, and its monthly fee has stopped. Release it and buy
    another number. More values may be added, so treat an unknown one as a generic
    error.
    """
    unpaid_release_at: Optional[str] = None
    """
    When the number is released if its fee is still unpaid, set while `status_reason` is
    `out_of_credit`. The first daily check after this time releases it. `null` for every
    other number.
    """
    status_detail: Optional[str] = None
    """What failed when status is `error`; empty otherwise."""
    supports_outbound: Optional[bool] = None
    """
    Whether the number can place calls (outbound and warm-transfer consult legs):
    managed `twilio` always, imported `sip` only when a termination was configured.
    """
    termination_uri: Optional[str] = None
    """Imported `sip` numbers: the customer trunk's termination host."""
    inbound_auth_username: Optional[str] = None
    """
    Imported `sip` numbers: the inbound digest username. Passwords are never echoed.
    """
    inbound_allowed_addresses: Optional[list[str]] = None
    """Imported `sip` numbers: allowed source IPs/CIDRs."""
    termination_transport: Optional[str] = None
    """Imported `sip` numbers: termination transport."""
    termination_auth_username: Optional[str] = None
    """
    Imported `sip` numbers: the termination digest username. Passwords are never echoed.
    """
    termination_headers: Optional[dict[str, str]] = Field(default=None, repr=False)
    """
    Imported `sip` numbers: custom SIP headers added to every outbound INVITE through
    the termination.
    """
    whatsapp_phone_number_id: Optional[str] = None
    """
    `whatsapp` numbers: the phone number id at Meta (the one in the Meta app's WhatsApp
    settings). `null` for every other provider.
    """
    whatsapp_account_id: Optional[str] = None
    """
    `whatsapp` numbers: id of the WhatsApp account (WABA connection) this number belongs
    to. `null` for every other provider.
    """
    whatsapp_settings: Optional[WhatsAppSettings] = None
    """
    `whatsapp` numbers: the four switches, all keys always present (a key never set
    reads as its default: calling, messaging and typing indicator on, audio reply off).
    Change them with `PATCH /v1/agent/phone-numbers/{phone_number_id}`. `null` for every
    other provider.
    """
    sip_origination_uri: Optional[str] = None
    """
    Imported `sip` numbers: point your trunk's origination (inbound calls) at this
    address. `null` for other numbers.
    """
    created_at: str
    updated_at: str


class PhoneNumberSummary(APIModel):
    phone_number_id: str
    workspace_id: str
    phone_number: str
    """E.164, e.g. +14155550123."""
    provider: Union[Literal["livekit", "twilio", "sip", "whatsapp"], str]
    label: Optional[str] = None
    agent_id: Optional[str]
    """Inbound calls route to this agent; unbound numbers ring busy."""
    transfer_caller_id: Optional[
        Union[Literal["agent_number", "original_caller"], str]
    ] = None
    """
    Managed `twilio` numbers: the caller ID a transfer target sees, on cold and warm
    transfers alike. `agent_number` shows this number, `original_caller` shows the
    caller's own number (a warm transfer falls back to this number when the caller
    withholds theirs). `null` for imported `sip` numbers, whose carrier decides.
    """
    caller_id_sync_status: Optional[
        Union[Literal["synced", "pending", "error", "carrier_managed"], str]
    ] = None
    """
    `synced` once the carrier confirmed the policy, `pending` while it is being applied,
    `error` when the last attempt failed (send `retry_caller_id_sync`),
    `carrier_managed` for imported `sip` numbers.
    """
    caller_id_sync_error: Optional[str] = None
    """Why the last synchronization failed; empty otherwise."""
    status: Union[Literal["provisioning", "active", "error", "released"], str]
    status_reason: Optional[
        Union[
            Literal["out_of_credit", "provisioning_failed", "released_by_carrier"], str
        ]
    ] = None
    """
    Why the number is in `error`, `null` in every other status. `out_of_credit` means
    the API credit balance could not pay the number's monthly fee, so the number is
    suspended and refuses calls. Top up API credit and it resumes by itself. A number
    left unpaid for 30 days is released, see `unpaid_release_at`. The team's owner and
    admins get an email when the number is suspended, a week before its release, and
    once it was released. `provisioning_failed` means buying or importing the number did
    not finish and it cannot take calls. Release it, then buy or import the number
    again. `released_by_carrier` means the carrier took the number back, so it can no
    longer place or take calls, and its monthly fee has stopped. Release it and buy
    another number. More values may be added, so treat an unknown one as a generic
    error.
    """
    unpaid_release_at: Optional[str] = None
    """
    When the number is released if its fee is still unpaid, set while `status_reason` is
    `out_of_credit`. The first daily check after this time releases it. `null` for every
    other number.
    """
    status_detail: Optional[str] = None
    """What failed when status is `error`; empty otherwise."""
    supports_outbound: Optional[bool] = None
    """
    Whether the number can place calls (outbound and warm-transfer consult legs):
    managed `twilio` always, imported `sip` only when a termination was configured.
    """
    termination_uri: Optional[str] = None
    """Imported `sip` numbers: the customer trunk's termination host."""
    inbound_auth_username: Optional[str] = None
    """
    Imported `sip` numbers: the inbound digest username. Passwords are never echoed.
    """
    inbound_allowed_addresses: Optional[list[str]] = None
    """Imported `sip` numbers: allowed source IPs/CIDRs."""
    termination_transport: Optional[str] = None
    """Imported `sip` numbers: termination transport."""
    termination_auth_username: Optional[str] = None
    """
    Imported `sip` numbers: the termination digest username. Passwords are never echoed.
    """
    termination_headers: Optional[dict[str, str]] = Field(default=None, repr=False)
    """
    Imported `sip` numbers: custom SIP headers added to every outbound INVITE through
    the termination.
    """
    whatsapp_phone_number_id: Optional[str] = None
    """
    `whatsapp` numbers: the phone number id at Meta (the one in the Meta app's WhatsApp
    settings). `null` for every other provider.
    """
    whatsapp_account_id: Optional[str] = None
    """
    `whatsapp` numbers: id of the WhatsApp account (WABA connection) this number belongs
    to. `null` for every other provider.
    """
    whatsapp_settings: Optional[WhatsAppSettings] = None
    """
    `whatsapp` numbers: the four switches, all keys always present (a key never set
    reads as its default: calling, messaging and typing indicator on, audio reply off).
    Change them with `PATCH /v1/agent/phone-numbers/{phone_number_id}`. `null` for every
    other provider.
    """
    sip_origination_uri: Optional[str] = None
    """
    Imported `sip` numbers: point your trunk's origination (inbound calls) at this
    address. `null` for other numbers.
    """
    created_at: str
    updated_at: str


class TestFolder(APIModel):
    folder_id: str
    workspace_id: str
    name: str
    created_at: str
    updated_at: str


class WhatsAppAccount(APIModel):
    account_id: str
    workspace_id: str
    waba_id: str
    """Id of the WhatsApp Business Account at Meta."""
    meta_app_id: str
    """Id of the Meta app the account was connected with."""
    display_name: str
    """The business's verified name at Meta; empty if Meta has none."""
    status: Union[Literal["active", "error"], str]
    """
    `error` means the credentials stopped working (for example the access token was
    revoked); `status_detail` says why. Connecting another number of the same WABA with
    fresh credentials brings it back to `active`.
    """
    status_detail: str
    """Why the account is in `error`; empty otherwise."""
    webhook_callback_url: str
    """
    The callback URL to enter in your Meta app's WhatsApp webhook settings. Empty (`""`)
    when this deployment has no public origin configured.
    """
    webhook_verify_token: str = Field(repr=False)
    """
    The verify token to enter next to the callback URL in your Meta app's webhook
    settings. Not a secret of the platform: it is the handshake value Meta sends back.
    """
    webhook_verified_at: Optional[str]
    """
    When Meta's webhook handshake last succeeded. `null` until you have entered the
    callback URL and verify token in Meta and Meta has verified them; calls cannot reach
    your agent before that.
    """
    phone_numbers: list[PhoneNumberSummary]
    """The account's connected numbers, newest first."""
    created_at: str


WebhookPayload = Annotated[
    Union[
        CallEndedEvent,
        CallAnalyzedEvent,
        PhoneCallDialFinishedEvent,
        CallLlmFallbackEvent,
        CallInboundEvent,
    ],
    one_of(
        "event",
        {
            "call.ended": CallEndedEvent,
            "call.analyzed": CallAnalyzedEvent,
            "phone_call.dial_finished": PhoneCallDialFinishedEvent,
            "call.llm_fallback": CallLlmFallbackEvent,
            "call.inbound": CallInboundEvent,
        },
    ),
]
"""The payload of a webhook. Compare `event` to find out which one it is."""
