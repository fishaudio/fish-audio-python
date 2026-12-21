# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""What the methods of ``client.agents`` take: plain dicts."""

from collections.abc import Mapping, Sequence
from typing import Any, Literal, Optional, Union

from typing_extensions import Required, TypedDict


class AgentAnalysisSummaryPatchParam(TypedDict, total=False):
    enabled: bool
    prompt: Optional[str]
    language: Union[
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


class AgentAnalysisDataFieldInputParam(TypedDict, total=False):
    name: Required[str]
    type: Union[Literal["boolean", "text", "number", "enum"], str]
    description: str
    enum_options: Optional[Sequence[str]]


class AgentAnalysisCriterionInputParam(TypedDict, total=False):
    name: Required[str]
    description: str


class AgentAnalysisPatchParam(TypedDict, total=False):
    summary: Optional[AgentAnalysisSummaryPatchParam]
    data_fields: Optional[Sequence[AgentAnalysisDataFieldInputParam]]
    criteria: Optional[Sequence[AgentAnalysisCriterionInputParam]]


class AgentAsrPatchParam(TypedDict, total=False):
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
    ]
    multilingual: Optional[bool]
    strict_language: Optional[bool]
    """
    Enforces voice.speaking_language whatever multilingual says: speech recognized as
    another language reaches the agent as [unintelligible speech]. Language is detected
    per utterance, so a short or heavily accented phrase in the speaking language can
    occasionally be detected as another language and replaced too. With deepgram:nova-3,
    speech in another language is usually not transcribed at all. Only enable it when
    you explicitly need to stop the agent from understanding other languages.
    """
    keyterms: Optional[Sequence[str]]


class AgentDisclosurePatchParam(TypedDict, total=False):
    mode: Optional[Union[Literal["off", "text", "audio"], str]]
    """
    `off` (default): no notice. `text`: the agent says `text`. `audio`: the clip named
    by `audio_asset_id` is played.
    """
    text: Optional[str]
    """
    With `mode` `text`, the words the agent says. With `mode` `audio`, what the clip
    says, which is what the transcript shows. Takes `{{variables}}` like
    `first_message`. Required when `mode` is `text` or `audio`. Up to 2,000 characters.
    """
    voice_id: Optional[str]
    """
    `text` mode: the voice the notice is said in. A Voice Library voice or one of your
    clones by id, or one of the live3 speech model's own voices by its lowercase name
    (clara, nora, owen, marco, milo, jonah, harper, patricia, maddie, ethan, tyler,
    brianna), whatever `voice.engine` is: the notice is then said in that voice's Voice
    Library counterpart. `null` (default): the agent's voice. An id your workspace
    cannot use is rejected with 422, as `voice.voice_id` is, when the notice starts to
    use it.
    """
    speed: Optional[float]
    """
    `text` mode: speaking rate of the notice, 0.5 to 2.0. It takes the place of
    `voice.speed` for the notice, it does not multiply it. `null` (default):
    `voice.speed`.
    """
    audio_asset_id: Optional[str]
    """
    `audio` mode: the id of a clip uploaded through `POST /v1/agent/disclosure-clips`.
    Required when `mode` is `audio`. If the clip is deleted, the agent says no notice
    until another clip is set.
    """


class AgentPromptPatchParam(TypedDict, total=False):
    system_prompt: Optional[str]
    """
    Limited to 64000 tokens (o200k_base), 32000 when `llm.model` is
    `google/gemma-4-26b-a4b-it`, 32000 on `realtime-1-mini` when `mode` is `realtime`;
    keeping it under 2000 tokens is recommended for latency and cost.
    """
    first_message_mode: Optional[Union[Literal["off", "fixed", "prompt"], str]]
    first_message: Optional[str]
    first_message_prompt: Optional[str]
    first_message_start: Optional[Union[Literal["agent_first", "wait_for_caller"], str]]
    """
    When the opener plays. `agent_first` (default): the agent speaks as soon as the call
    connects. `wait_for_caller`: the agent waits for the caller to speak first and plays
    the opener anyway once `first_message_max_wait_ms` has passed. `wait_for_caller`
    needs a `fixed` or `prompt` opener: with `first_message_mode` `off` the write is
    rejected with 422, and the stored values stay as they were. With a `fixed` opener
    the agent speaks after the caller does, or when the wait runs out; with a `prompt`
    opener it answers what the caller said first.
    """
    first_message_max_wait_ms: Optional[int]
    """
    Milliseconds (1000-5000, default 3000) a `wait_for_caller` agent waits before it
    speaks anyway. Stored but has no effect while `first_message_start` is
    `agent_first`.
    """
    first_message_interruptible: Optional[bool]
    """
    Whether the caller can cut the opener off. `true`: interruptible. `false`:
    protected, the opener always plays to the end and what the caller says meanwhile is
    dropped, not answered afterwards. `null` or omitted (default): interruptible, the
    same as `true`. It does not follow `conversation.interruptible`. Reads always return
    `true` or `false`.
    """
    disclosure: Optional[AgentDisclosurePatchParam]
    """
    A notice the agent says before its opening line on voice conversations, for example
    that the call is recorded or that the caller is talking to an AI. It is said word
    for word and cannot be interrupted: what the caller says over it is dropped and not
    answered afterwards. With `first_message_start` `wait_for_caller` it is said right
    before the opening line, once the wait is over. Text conversations do not send it.
    Patched field by field: a field left out keeps its value, and every field stays
    stored when `mode` changes.
    """


class AgentBackgroundSoundParam(TypedDict, total=False):
    """
    Write shape: replaces voice.background_sound as a whole (AgentVoicePatch null resets
    to the default). Strict, unlike the read model: a bad pairing 422s instead of
    silently falling back.
    """

    preset: Union[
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
    volume: float
    custom_asset_id: Optional[str]


class AgentVoicePatchParam(TypedDict, total=False):
    voice_id: Optional[str]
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
    ]
    expressive: Optional[bool]
    speed: Optional[float]
    tts_model: Optional[Union[Literal["s2.1-pro", "drama-3", "s3-pro"], str]]
    engine: Optional[Union[Literal["fish_tts", "live3"], str]]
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
    live3_prompt: Optional[str]
    """
    live3 only. The situation the speech model speaks in: P2 (phone support), DT
    (drive-thru) or AIR (airline). Empty: the default. Ignored on fish_tts.
    """
    effect: Optional[Union[Literal["none", "phone", "intercom"], str]]
    """
    How the agent's voice sounds on web calls (the console test call, the widget, the
    SDK). none (default): the clean voice. phone: a handset line, the 300 to 3400 Hz
    band with the codec's grain. intercom: a small overdriven speaker, as at a
    drive-thru order post or a door intercom. Phone and WhatsApp calls already sound
    like a line and ignore it.
    """
    pronunciation_dictionary_ids: Optional[Sequence[str]]
    background_sound: Optional[AgentBackgroundSoundParam]
    """
    A looping ambience the worker mixes under the agent's voice. volume is the
    ambience's gain relative to the agent's voice, 0–1 (default 0.15). custom_asset_id
    names an uploaded clip (POST /agent/background-sounds) and is required with preset
    "custom", refused otherwise. Replaces the whole object; null resets to off.
    """


class AgentBackchannelPatchParam(TypedDict, total=False):
    enabled: Optional[bool]
    """
    Whether the agent backchannels. Default true. false turns them off: the agent may
    still add one now and then, and the first sound after the caller stops can come a
    little later.
    """
    strength: Optional[int]
    """
    How readily the agent backchannels, a whole number from 1 (rarely) to 10 (at nearly
    every pause). null (default): the speech engine's own setting, 6 on live3. Send null
    to go back to it. Not used while enabled is false.
    """


class AgentReengageStepPatchParam(TypedDict, total=False):
    after_seconds: Required[int]
    """
    Seconds of silence, counted from the end of what the agent last said, before this
    follow-up, 3 to 600 seconds.
    """
    message: str
    """
    Text the agent says word for word as this follow-up, at most 500 characters.
    `{{variable}}` placeholders are filled in for each session. "" (default) lets the
    agent word the follow-up itself.
    """


class AgentReengageSchedulePatchParam(TypedDict, total=False):
    """Evenly spaced follow-ups, expanded into reengage.steps on write."""

    first_seconds: Required[int]
    """
    Seconds of silence, counted from the end of what the agent last said, before the
    first follow-up, 3 to 600 seconds.
    """
    interval_seconds: Required[int]
    """Seconds of silence after one follow-up before the next, 3 to 600 seconds."""
    count: Required[int]
    """How many follow-ups, 1 to 10."""
    messages: Optional[Sequence[str]]
    """
    Texts the agent says word for word, one per follow-up in order, at most `count`
    items, each with the limits of a step's message. With fewer items than `count` the
    last one repeats. Omit it and the agent words every follow-up itself.
    """


class AgentReengagePatchParam(TypedDict, total=False):
    enabled: Optional[bool]
    """
    Whether the agent follows up when the caller stays silent (default false). `steps`
    sets when and what it says. Turning this off keeps the steps.
    """
    steps: Optional[Sequence[AgentReengageStepPatchParam]]
    """
    The follow-ups the agent makes while the caller stays silent, in order, 1 to 10
    steps. Used only while `enabled` is true. A new agent starts with two steps, after 8
    and 10 seconds. When the caller speaks, the sequence starts over from the first
    step. Agents created before these settings existed keep their earlier behavior
    until changed: follow-ups after 5 and 10 seconds, then a hangup 10 seconds later.
    Replaces the whole list. Cannot be sent together with `schedule`.
    """
    exhausted_action: Optional[Union[Literal["wait", "hangup"], str]]
    """
    What happens when the last follow-up goes unanswered. `wait` (what a new agent
    starts with): the agent stays quiet until hangup_after_seconds ends the
    call. `hangup`: the agent hangs up after `exhausted_after_seconds` more seconds of
    silence. hangup_farewell_mode applies to either hangup. Agents created before this
    setting existed are on `hangup` until changed.
    """
    exhausted_after_seconds: Optional[int]
    """
    Seconds of silence after the last follow-up before the agent hangs up, 3 to 600
    seconds (default 10). Used only when `exhausted_action` is `hangup`.
    """
    schedule: Optional[AgentReengageSchedulePatchParam]
    """
    Shorthand for evenly spaced follow-ups, accepted on writes only and never returned.
    It replaces `steps` with `count` steps (the first after `first_seconds`, each later
    one after `interval_seconds`) and sets `exhausted_after_seconds` to
    `interval_seconds` unless the same request sets it. `exhausted_action` stays as it
    is. Cannot be sent together with `steps`.
    """


class AgentTransferPressKeysPatchParam(TypedDict, total=False):
    enabled: bool
    """
    When true, on the call to this destination the agent can press phone keys to get
    through the menu (`_press_keys`), and stay silent while the menu or a hold message
    plays (`_skip_turn`), before it briefs the person who answers. It works the same
    whether the caller's own call is inbound or outbound, and does not depend on
    `tools.system_tools.press_keys`.
    """
    instructions: str
    """
    How to get through this number's phone menu, written for the agent, such as `Press 2
    for billing, then enter extension 204.` Optional, at most 500 characters.
    `{{variable}}` placeholders are filled in for each session. Without it the agent
    picks keys from the destination's label and description and from what the caller
    asked for. Used only while enabled is true, and kept when it is false.
    """


class AgentTransferOnFailurePatchParam(TypedDict, total=False):
    action: Union[Literal["return_to_agent", "end_call"], str]
    message: str


class AgentTransferDestinationPatchParam(TypedDict, total=False):
    type: Union[Literal["phone", "sip"], str]
    label: str
    phone_number: Optional[str]
    """
    Destination in E.164, for type `phone`. Calls through a number bought on the
    platform can only be transferred to the supported countries. A number in another
    country is dialed by your own carrier, so it needs an imported SIP number: any
    imported number for a cold transfer, one with termination configured for a warm
    transfer. Without such a number in the team the write is rejected. On a call through
    any other number the destination is left out, and the agent cannot transfer to it.
    """
    sip_uri: Optional[str]
    """
    Destination for type `sip`: the SIP address to transfer the call to, written
    `sip:user@host[:port][;transport=udp|tcp|tls]`, for example
    `sip:support@pbx.example.com`. The host must be a public domain name or IP address,
    and a `sips:` URI uses TLS. The URI holds only the address, in at most
    512 characters: a password, headers or any other parameter is rejected, so use
    `auth_username` and `auth_password` for credentials and `headers` for SIP headers.
    Dynamic variables are not supported in the URI.
    """
    post_dial_digits: str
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
    headers: Mapping[str, str]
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
    description: str
    mode: Union[Literal["cold", "warm"], str]
    warm_connect: Union[Literal["confirm", "briefing", "direct"], str]
    warm_briefing_instructions: str
    warm_briefing_type: Union[Literal["prompt", "fixed"], str]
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
    warm_briefing_speed: Optional[float]
    warm_ring_timeout_seconds: int
    warm_confirm_timeout_seconds: int
    warm_human_detection: bool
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
    warm_press_keys: AgentTransferPressKeysPatchParam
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
    warm_consult_uses_agent_settings: bool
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
    on_failure: AgentTransferOnFailurePatchParam
    announcement_mode: Union[Literal["generated", "fixed", "off"], str]
    announcement_message: str
    warm_connected_tone: bool
    """
    Warm transfers only (all three `warm_connect` options), ignored for cold transfers.
    When true, the caller and the person at the destination both hear a built-in tone of
    about one second the moment the destination is connected into the caller's call.
    Independent of `warm_connected_announcement_mode`: both can be on, and then the tone
    plays first and the announcement follows. Default false: no tone. Kept when the
    transfer is switched to cold, and has no effect there.
    """
    warm_connected_announcement_mode: Union[Literal["off", "generated", "fixed"], str]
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
    warm_connected_announcement_instructions: str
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
    warm_connected_announcement_message: str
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
    auth_username: Optional[str]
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
    auth_password: Optional[str]
    """
    Write-only digest password that goes with `auth_username`. It is stored encrypted
    and no response ever returns it. Omit it, or send an empty string, to keep the
    password already stored for a destination with the same SIP host and port and the
    same `auth_username`. It is required when the destination is new or its host, port
    or username changed. Sending the password that is already stored changes nothing. A
    new password takes effect on calls once the agent is published.
    """


class AgentOutboundVoicemailPatchParam(TypedDict, total=False):
    action: Union[Literal["hangup", "leave_message", "leave_prompt_message"], str]
    message: str


class AgentVoicemailDetectionPatchParam(TypedDict, total=False):
    enabled: Optional[bool]
    """Whether the agent detects voicemail on outbound phone calls. Default false."""
    action: Optional[Union[Literal["hang_up", "leave_message"], str]]
    """
    What the agent does when the call reaches voicemail. `hang_up` (default) ends the
    call without leaving a message. `leave_message` waits for the greeting to finish,
    leaves a message and then ends the call. `message_mode` sets how the message is
    made.
    """
    message_mode: Optional[Union[Literal["generated", "fixed"], str]]
    """
    How the voicemail message is made. It only matters when `action` is `leave_message`.
    With `generated` the agent's model writes a short message when the voicemail is
    recognized, and follows what the system prompt says to leave on a voicemail if it
    says anything. With `fixed` the agent says `message` word for word. A `fixed` mode
    with an empty `message` leaves a generated message. Omitted means `generated`, and a
    read leaves the field out at `generated`.
    """
    message: Optional[str]
    """
    The message the agent says word for word in the `fixed` message_mode, at most 2000
    characters. A `message` sent without `message_mode: "fixed"` is stored but not said.
    `{{variable}}` placeholders are filled in for each call. On a call where one of them
    has no value, or where the text is blank once they are filled in, the agent hangs up
    without leaving a message. Kept when `message_mode` is `generated` or `action` is
    `hang_up`. "" clears it, and an empty message is left out of what a read returns.
    """


class AgentOutboundPatchParam(TypedDict, total=False):
    amd_enabled: bool
    voicemail: Optional[AgentOutboundVoicemailPatchParam]
    voicemail_detection: Optional[AgentVoicemailDetectionPatchParam]
    """
    Voicemail detection on outbound phone calls. When it is on and the call reaches a
    voicemail greeting, the agent does what `action` says. A call screener, a phone menu
    or a hold queue is not voicemail and does not trigger it. Inbound calls and web and
    API sessions ignore it. Fields you leave out keep their value.
    """


class AgentKeypadMenuOptionPatchParam(TypedDict, total=False):
    key: Required[str]
    value: Required[str]


class AgentKeypadMenuPatchParam(TypedDict, total=False):
    enabled: bool
    prompt: str
    options: Sequence[AgentKeypadMenuOptionPatchParam]
    accept_speech: bool
    variable: str
    no_input_timeout_seconds: int
    max_attempts: int
    retry_message: str
    fallback_value: str


class AgentKeypadInputPatchParam(TypedDict, total=False):
    enabled: bool
    terminator: Union[Literal["#", "*", "none"], str]
    inter_digit_timeout_seconds: int


class AgentEchoGuardPatchParam(TypedDict, total=False):
    web_voice: Optional[bool]
    """
    Voice calls in a browser or app (web widget, SDK, test calls). Null uses the default
    (on).
    """
    phone_inbound: Optional[bool]
    """Inbound phone calls. Null uses the default (on)."""
    phone_outbound: Optional[bool]
    """Outbound phone calls. Null uses the default (off)."""


class AgentTurnDetectorPatchParam(TypedDict, total=False):
    model: Optional[Union[Literal["fish", "legacy"], str]]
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


class AgentConversationPatchParam(TypedDict, total=False):
    max_duration_seconds: Optional[int]
    response_wait_ms: Optional[int]
    eagerness: Optional[Union[Literal["relaxed", "balanced", "eager"], str]]
    response_max_wait_ms: Optional[int]
    interruptible: Optional[bool]
    interruption_sensitivity: Optional[
        Union[Literal["low", "balanced", "high", "immediate"], str]
    ]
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
    interruption_ignore_phrases: Optional[Sequence[str]]
    backchannel: Optional[AgentBackchannelPatchParam]
    """
    The agent's backchannels: a short "mm-hmm" or "okay" when the caller pauses. Applies
    to speech engines that backchannel, which is live3 today, and is ignored on the
    others. Fields you leave out keep their value.
    """
    speculative_response: Optional[bool]
    reengage: Optional[AgentReengagePatchParam]
    """
    Silence follow-ups: whether the agent speaks up while the caller stays silent, when,
    what it says, and what happens after the last follow-up. Fields you send replace the
    stored value, fields you leave out are kept.
    """
    hangup_after_seconds: Optional[int]
    hangup_farewell_mode: Optional[Union[Literal["generated", "fixed", "off"], str]]
    """
    What the agent says before a silence hangup. `off` (default) hangs up without a
    word, `generated` says a short goodbye, `fixed` says hangup_farewell_message. A
    `fixed` mode with an empty message falls back to `generated`. If the caller speaks
    during the goodbye, the call goes on.
    """
    hangup_farewell_message: Optional[str]
    """
    The goodbye said verbatim in the `fixed` hangup_farewell_mode, at most 500
    characters. `{{variable}}` placeholders are filled in for each session. "" clears
    it.
    """
    record_audio: Optional[bool]
    timezone: Optional[str]
    transfer_destinations: Optional[Sequence[AgentTransferDestinationPatchParam]]
    transfer_refuse_questions: Optional[bool]
    outbound: Optional[AgentOutboundPatchParam]
    keypad_menu: Optional[AgentKeypadMenuPatchParam]
    keypad_input: Optional[AgentKeypadInputPatchParam]
    echo_guard: Optional[AgentEchoGuardPatchParam]
    """
    Echo guard. For the first 3 seconds after the agent first starts talking in a call,
    the caller cannot interrupt it and anything the caller says while the agent is
    talking is not heard. This stops the agent's own voice, echoing back from a
    speakerphone or laptop, from cutting it off. Per channel: true on, false off, null
    uses the default (on for web_voice and phone_inbound, off for phone_outbound).
    Channels you send replace the stored value, null on a channel resets it to the
    default, channels you leave out are kept. null resets every channel.
    """
    turn_detector: Optional[AgentTurnDetectorPatchParam]
    """
    Turn detector: how the agent decides the caller has finished speaking, so it can
    answer. Applies to agents whose `voice.engine` is `fish_tts`. It has no effect when
    `asr.model` is a Fish realtime model (`fish_audio:transcribe-stream-1` or
    `fish_audio:transcribe-stream-2`), which detects the end of the turn itself. Fields
    you send replace the stored values, fields you leave out are kept. null on a field,
    or for the whole object, goes back to the default, which the response reports.
    """


class PressKeysPatchParam(TypedDict, total=False):
    enabled: Optional[bool]
    """
    When true, the agent gets two tools on outbound phone calls. `_press_keys` presses
    phone keys to get through an automated phone menu, and `_skip_turn` stays silent for
    a turn while a menu or a hold message plays. An agent test on the `phone_outbound`
    channel has them as well. Inbound calls and web and API sessions ignore it.
    """


class SystemToolsPatchParam(TypedDict, total=False):
    hang_up_call: Optional[bool]
    hang_up_call_farewell_mode: Optional[
        Union[Literal["generated", "fixed", "off"], str]
    ]
    hang_up_call_farewell_message: Optional[str]
    hang_up_call_refuse_questions: Optional[bool]
    press_keys: Optional[PressKeysPatchParam]
    """
    Beta. Key presses on outbound phone calls, for calls that reach an automated phone
    menu before a person. The fields sent are written, the others stay as they are.
    """


class AgentToolsPatchParam(TypedDict, total=False):
    enabled: Optional[bool]
    tool_ids: Optional[Sequence[str]]
    """
    Replaces the attached tool set wholesale. Every id must be an existing tool in the
    agent's workspace, else 422.
    """
    system_tools: Optional[SystemToolsPatchParam]


class ConversationInitWebhookParam(TypedDict, total=False):
    url: Required[str]
    secret: Optional[str]
    """
    Optional HMAC-SHA256 signing secret (X-Fish-Webhook-Signature). Write-only: reads
    report `has_secret` instead of the value. Omit it (or send null) to keep the secret
    already stored for the same url; send an empty string to remove it.
    """
    keep_previous_secret_for_seconds: Optional[int]
    """
    Secret rotation. When `secret` replaces the stored secret, the replaced one keeps
    signing as a second `v1` for this many seconds (at most 7 days), so your endpoint
    can switch without dropping a delivery. Omit it to switch at once. With the secret
    kept, 0 ends an open rotation window and any other value is ignored. Takes effect
    after the next publish.
    """
    timeout_seconds: float
    """
    How long the platform waits for the endpoint before connecting the call without
    variables.
    """


class PostCallWebhookParam(TypedDict, total=False):
    url: Required[str]
    secret: Optional[str]
    """
    Optional HMAC-SHA256 signing secret (X-Fish-Webhook-Signature). Write-only: reads
    report `has_secret` instead of the value. Omit it (or send null) to keep the secret
    already stored for the same url; send an empty string to remove it.
    """
    keep_previous_secret_for_seconds: Optional[int]
    """
    Secret rotation. When `secret` replaces the stored secret, the replaced one keeps
    signing as a second `v1` for this many seconds (at most 7 days), so your endpoint
    can switch without dropping a delivery. Omit it to switch at once. With the secret
    kept, 0 ends an open rotation window and any other value is ignored. Takes effect
    after the next publish.
    """


class AgentWebhooksPatchParam(TypedDict, total=False):
    conversation_init: Optional[ConversationInitWebhookParam]
    """
    Pre-call webhook for inbound phone calls: called while the call is being set up; the
    response's dynamic_variables render into the published prompt before the agent
    speaks. An explicit null removes it. Takes effect after the next publish.
    """
    post_call: Optional[Sequence[PostCallWebhookParam]]
    """
    Up to 5 endpoints, each receiving every post-call event. Replaces the configured
    list wholesale; a single object is still accepted and is stored as a one-element
    list, and null (or an empty list) clears every endpoint. URLs must be unique.
    """


class AgentKnowledgeBasePatchParam(TypedDict, total=False):
    enabled: Optional[bool]
    """
    Whether the agent retrieves from its attached sources. Defaults to true when omitted
    alongside a non-empty knowledge_source_ids; send false explicitly to attach sources
    without using them yet.
    """
    knowledge_source_ids: Optional[Sequence[str]]
    """
    Replaces the attached knowledge sources wholesale. Every id must be an existing
    knowledge source visible to the agent, else 422: a workspace knowledge source, or
    this agent's own private one. Another agent's private knowledge source is refused.
    Leaving a private id out only unmounts it from the draft; it is not deleted. To
    delete it, use `DELETE /v1/agent/knowledge-sources/{source_id}`. The read-only
    knowledge_sources field returned by GET is not accepted here: remove it before
    sending a GET knowledge_base back.
    """


class AgentGuardrailsPatchParam(TypedDict, total=False):
    focus: Optional[bool]
    manipulation: Optional[bool]
    pre_tool_speech: Optional[bool]


class AgentContextPatchParam(TypedDict, total=False):
    current_time: Optional[bool]


class AgentLLMCustomConfigParam(TypedDict, total=False):
    base_url: Required[str]
    model: Required[str]
    api_key: Optional[str]
    """
    Sent to your endpoint as the Authorization bearer token; write-only, reads return
    null. Required when introducing `custom`; omit to keep the stored key when updating.
    """
    headers: Optional[Mapping[str, str]]
    """
    Extra headers sent on every request to your endpoint, such as
    `x-vercel-protection-bypass`. Reads return the stored map. Omit to keep the stored
    headers, `{}` clears them.
    """
    response_timeout_ms: Optional[int]
    """
    Milliseconds each request waits for your endpoint to start its response (the
    response headers, not the first token), 1000 to 60000. Past it the request fails as
    a `timeout` and is sent once more; once the response has started nothing limits it.
    Default 10000 (10 seconds). Omit to keep the stored value; send 10000 to go back to
    the default. With `llm.fallback.mode` `manual` the endpoint's
    `llm.fallback.primary.ttft_timeout_ms` applies instead.
    """


class AgentLLMParallelParam(TypedDict, total=False):
    kick_in_ms: int
    """
    The agent's own model keeps the reply if its first token comes within this many
    milliseconds; past it, this fallback's reply is used. The other request is
    cancelled.
    """


class AgentLLMFallbackModelParam(TypedDict, total=False):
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
            ],
            str,
        ]
    ]
    custom: Optional[AgentLLMCustomConfigParam]
    """
    A customer endpoint, with the same rules as `llm.custom`. Omit `api_key` to keep the
    stored key of the fallback with the same `base_url` and `model`.
    """
    ttft_timeout_ms: Optional[int]
    """
    Milliseconds the model gets to start its reply (first text or tool call). Past it,
    the reply moves to the next fallback model. Not set: defaults to 5000 ms (5
    seconds).
    """
    total_timeout_ms: Optional[int]
    """
    Milliseconds the model gets to finish its reply. Past it, a reply nothing of which
    was spoken yet moves to the next fallback model; one already being spoken fails like
    any failed reply. At least `ttft_timeout_ms` when both are set. Not set: no limit.
    """
    parallel: Optional[AgentLLMParallelParam]
    """
    First entry only: request this model together with the agent's own model. Both
    requests bill their tokens.
    """


class AgentLLMTimeoutsParam(TypedDict, total=False):
    """
    The agent's own model's timeouts, write model. Unset ttft_timeout_ms = 5000 ms (5
    seconds); unset total_timeout_ms = no limit. The two are compared only when both are
    set.
    """

    ttft_timeout_ms: Optional[int]
    """
    Milliseconds the model gets to start its reply (first text or tool call). Past it,
    the reply moves to the next fallback model. Not set: defaults to 5000 ms (5
    seconds).
    """
    total_timeout_ms: Optional[int]
    """
    Milliseconds the model gets to finish its reply. Past it, a reply nothing of which
    was spoken yet moves to the next fallback model; one already being spoken fails like
    any failed reply. At least `ttft_timeout_ms` when both are set. Not set: no limit.
    """


class AgentLLMFallbackParam(TypedDict, total=False):
    mode: Required[Union[Literal["platform", "manual", "off"], str]]
    models: Optional[Sequence[AgentLLMFallbackModelParam]]
    """Fallback models in order, 1 to 3. Only with mode `manual`."""
    primary: Optional[AgentLLMTimeoutsParam]
    """The agent's own model's timeouts. Only with mode `manual`."""


class AgentLLMPatchParam(TypedDict, total=False):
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
            ],
            str,
        ]
    ]
    custom: Optional[AgentLLMCustomConfigParam]
    """
    Your own OpenAI-compatible endpoint; mutually exclusive with `model`, explicit null
    reverts to the platform model. It has no fallback by default: if it keeps failing,
    the call ends. To have other models answer, set `fallback` to mode `manual` with
    `models`.
    """
    fallback: Optional[AgentLLMFallbackParam]
    """
    What the agent tries after its model fails. `platform` (default): the platform's
    built-in fallback for platform models, none for `custom`. `manual`: `models` in
    order. `off`: no other model. Replaces the whole fallback; null means `platform`.
    """


class AgentVariablesPatchParam(TypedDict, total=False):
    defaults: Optional[Mapping[str, Union[str, int, float, bool]]]
    on_missing: Optional[Union[Literal["keep", "empty", "reject"], str]]


class AgentConfigPatchParam(TypedDict, total=False):
    mode: Optional[Union[Literal["pipeline", "realtime"], str]]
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
    prompt: Optional[AgentPromptPatchParam]
    voice: Optional[AgentVoicePatchParam]
    asr: Optional[AgentAsrPatchParam]
    conversation: Optional[AgentConversationPatchParam]
    tools: Optional[AgentToolsPatchParam]
    webhooks: Optional[AgentWebhooksPatchParam]
    knowledge_base: Optional[AgentKnowledgeBasePatchParam]
    analysis: Optional[AgentAnalysisPatchParam]
    guardrails: Optional[AgentGuardrailsPatchParam]
    context: Optional[AgentContextPatchParam]
    llm: Optional[AgentLLMPatchParam]
    variables: Optional[AgentVariablesPatchParam]
    """
    Default values for the {{placeholders}} in the configured text, used when the
    session supplies none (the map replaces as a whole), and on_missing for a
    placeholder with neither: keep leaves it as written (default), empty renders it as
    empty text, reject refuses the session.
    """


class AgentCreateTemplateParam(TypedDict, total=False):
    """
    The template to start a new agent from. The server lays the template's config for
    one conversation language under the request's `config`, and records the template on
    the agent.
    """

    key: Required[str]
    """
    Key of a published template, as `GET /v1/agent/templates` lists it. An unknown or
    unpublished key is a 422.
    """
    version: Optional[int]
    """
    The template version you read. Optional. Only the latest version is supported
    for now: when sent it must equal the template's current version, else 409 with the
    current version in the message. Reading and creating from an earlier version will be
    supported later.
    """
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
    ]
    """
    The conversation language whose content of the template is used. Default `"en"`. A
    language the template has no content in is a 422 that lists the ones it has.
    """
    fields: Optional[Mapping[str, str]]
    """
    Values for the fields the template declares (`GET /v1/agent/templates/{key}` lists
    them), by field key. A key the template does not declare is a 422, and so is a
    required field that is missing or only whitespace. Each value is written into
    `config.variables.defaults` under its key, over the default of the same name; an
    optional field left out is written as an empty string, so its `{{placeholder}}`
    renders as empty text.
    """


class AgentImageAvatarParam(TypedDict, total=False):
    type: Required[Literal["image"]]
    url: Required[str]
    """
    HTTPS image URL displayed in place of the default avatar (`https://` only, no
    embedded credentials or whitespace, up to 2,048 characters).
    """


class AgentIntegrationPreToolSpeechParam(TypedDict, total=False):
    """
    An integration attachment's setting, the same shape as a tool's so both can grow the
    same options. No `static`: there is no line to say.
    """

    mode: Required[Union[Literal["auto", "off"], str]]


class AgentOrbAvatarParam(TypedDict, total=False):
    type: Required[Literal["orb"]]
    color_1: Required[str]
    """Primary orb gradient color as a 6-digit hex value (e.g. `#7cc4ff`)."""
    color_2: Required[str]
    """Secondary orb gradient color as a 6-digit hex value (e.g. `#0a3f8f`)."""


class AgentSessionContextParam(TypedDict, total=False):
    """
    Per-session overrides of the agent's context switches (the config's `context`
    section). A switch left out follows the agent.
    """

    current_time: Optional[bool]
    """
    Whether the agent knows the current date and time in this session. Omit it to follow
    the agent's `context.current_time`. `false` withholds both from this session, `true`
    injects them even when the agent has them off.
    """


class AgentSessionAsrOverridesParam(TypedDict, total=False):
    """Per-session subset of the agent config's asr section, same field names."""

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
    ]
    """
    Speech recognition model for this session, same values as the agent's `asr.model`.
    """


class AgentLLMCustomParam(TypedDict, total=False):
    """Write model: full base_url policy + caps; stored values come only from here."""

    base_url: Required[str]
    model: Required[str]
    api_key: Optional[str]
    """
    Sent to your endpoint as the Authorization bearer token; write-only, reads return
    null. Required when introducing `custom`; omit to keep the stored key when updating.
    """
    headers: Optional[Mapping[str, str]]
    """
    Extra headers sent on every request to your endpoint, such as
    `x-vercel-protection-bypass`. Reads return the stored map. Omit to keep the stored
    headers, `{}` clears them.
    """
    response_timeout_ms: Optional[int]
    """
    Milliseconds each request waits for your endpoint to start its response (the
    response headers, not the first token), 1000 to 60000. Past it the request fails as
    a `timeout` and is sent once more; once the response has started nothing limits it.
    Default 10000 (10 seconds). Omit to keep the stored value; send 10000 to go back to
    the default. With `llm.fallback.mode` `manual` the endpoint's
    `llm.fallback.primary.ttft_timeout_ms` applies instead.
    """


class AgentLLMFallbackModelPayloadParam(TypedDict, total=False):
    """
    One fallback, write model: `model` or `custom`, under the same rules as llm.model /
    llm.custom.
    """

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
            ],
            str,
        ]
    ]
    custom: Optional[AgentLLMCustomParam]
    """
    A customer endpoint, with the same rules as `llm.custom`. Omit `api_key` to keep the
    stored key of the fallback with the same `base_url` and `model`.
    """
    ttft_timeout_ms: Optional[int]
    """
    Milliseconds the model gets to start its reply (first text or tool call). Past it,
    the reply moves to the next fallback model. Not set: defaults to 5000 ms (5
    seconds).
    """
    total_timeout_ms: Optional[int]
    """
    Milliseconds the model gets to finish its reply. Past it, a reply nothing of which
    was spoken yet moves to the next fallback model; one already being spoken fails like
    any failed reply. At least `ttft_timeout_ms` when both are set. Not set: no limit.
    """
    parallel: Optional[AgentLLMParallelParam]
    """
    First entry only: request this model together with the agent's own model. Both
    requests bill their tokens.
    """


class AgentLLMFallbackPayloadParam(TypedDict, total=False):
    """Replaces the whole fallback: `mode` and `models` travel together."""

    mode: Required[Union[Literal["platform", "manual", "off"], str]]
    models: Optional[Sequence[AgentLLMFallbackModelPayloadParam]]
    """Fallback models in order, 1 to 3. Only with mode `manual`."""
    primary: Optional[AgentLLMTimeoutsParam]
    """The agent's own model's timeouts. Only with mode `manual`."""


class AgentSessionLlmOverridesParam(TypedDict, total=False):
    """Per-session subset of the agent config's llm section, same field names."""

    fallback: Optional[AgentLLMFallbackPayloadParam]
    """
    Replaces the agent's `llm.fallback` for this session, same shape and rules. Each
    `custom` entry needs its `api_key`.
    """


class AgentSessionOverridesParam(TypedDict, total=False):
    """
    Agent settings to change for this session only. The agent's `overrides_allowed` must
    cover each override; if one is not covered, session creation fails with 400. Without
    an API key, only `language` and `voice_id` can be overridden.
    """

    first_message: Optional[str]
    first_message_prompt: Optional[str]
    first_message_start: Optional[Union[Literal["agent_first", "wait_for_caller"], str]]
    """
    When the opener plays in this session instead of the
    agent's `prompt.first_message_start`: `agent_first` or `wait_for_caller`. Rides the
    same `first_message` override switch. `wait_for_caller` is rejected with 422 when
    the agent's opener is off and the session brings no `first_message` or
    `first_message_prompt`.
    """
    first_message_max_wait_ms: Optional[int]
    """
    Milliseconds (1000-5000) a `wait_for_caller` session waits before it speaks anyway,
    instead of the agent's `prompt.first_message_max_wait_ms`.
    """
    first_message_interruptible: Optional[bool]
    """
    Whether the caller can cut the opener off in this session, instead of the agent's
    `prompt.first_message_interruptible`. `false` protects it: it always plays to the
    end and what the caller says meanwhile is dropped. Omit it or send `null` to keep
    the agent's value.
    """
    system_prompt: Optional[str]
    """
    Limited to 64000 tokens (o200k_base), 32000 when `llm.model` is
    `google/gemma-4-26b-a4b-it`, 32000 on `realtime-1-mini` when `mode` is `realtime`
    (the agent's), same budget as the configured prompt it replaces.
    """
    voice_id: Optional[str]
    """
    The voice this session speaks instead of the agent's: a Voice Library voice or one
    of your clones by id, or one of the live3 speech model's own voices by its lowercase
    name (clara, nora, ...). A name on a session that runs on Fish TTS speaks the Voice
    Library counterpart of that voice. An id the agent's workspace cannot use (not in
    the Voice Library, private to another workspace, taken down, or not a trained
    text-to-speech voice) is rejected with 422 `voice_unavailable`.
    """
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
    ]
    asr: Optional[AgentSessionAsrOverridesParam]
    llm: Optional[AgentSessionLlmOverridesParam]


class AgentTestJudgeParam(TypedDict, total=False):
    """
    The model that judges a `next_reply` or `simulation` test, and how much it reasons
    before its verdict.
    """

    model: Required[str]
    """One of the models `GET /v1/agent/llm-models` lists with `test_judge`."""
    reasoning_level: Optional[
        Union[Literal["off", "low", "medium", "high", "very_high"], str]
    ]
    """
    One of the levels `test_judge.reasoning_levels` lists for the model. Null reasons at
    the model's default level.
    """


class AgentTestMessageParam(TypedDict, total=False):
    role: Required[Union[Literal["agent", "user"], str]]
    text: Required[str]


class AgentTestReferencedToolParam(TypedDict, total=False):
    """
    Tool the runner should (or should not) observe on the next turn. A webhook or client
    tool is referenced by its library id, an integration tool by
    "<provider_key>:<tool_name>" (for example "google_calendar:create_event"), a system
    tool by its tool name (for example "_end_call"). `name` may be left out for a system
    tool.
    """

    id: Required[str]
    name: Required[str]
    type: Union[Literal["webhook", "client", "integration", "system"], str]
    description: str


class AgentTestSuccessConditionParam(TypedDict, total=False):
    """One natural-language criterion the judge scores on the whole conversation."""

    name: Required[str]
    description: Required[str]


class AgentTestParamMatcherParam(TypedDict, total=False):
    """
    How one tool argument is compared: exact string equality, a regular expression
    searched in the value, or mere presence. Regexes are JavaScript without flags, mock
    conditions run in the runtime as written and assertions are translated to Python for
    scoring.
    """

    type: Union[Literal["exact", "regex", "any"], str]
    value: Optional[str]


class AgentTestToolCallAssertionParam(TypedDict, total=False):
    """
    The agent must have called this tool, optionally with matching arguments, between
    min_calls and max_calls times (calls that match).
    """

    tool: Required[AgentTestReferencedToolParam]
    params: Mapping[str, AgentTestParamMatcherParam]
    min_calls: int
    max_calls: Optional[int]


class AgentTestSimulationAssertionsParam(TypedDict, total=False):
    """Deterministic checks run before the judge, no LLM involved."""

    tool_calls: Sequence[AgentTestToolCallAssertionParam]
    forbidden_tools: Sequence[AgentTestReferencedToolParam]
    ended_by: Optional[Union[Literal["agent", "user", "transfer", "any"], str]]


class AgentTestToolMockParam(TypedDict, total=False):
    """
    A canned result for one library or integration tool, optionally gated on the call
    arguments. A system tool takes no mock.
    """

    tool: Required[AgentTestReferencedToolParam]
    result: Any
    status: Optional[int]
    when: Optional[Mapping[str, AgentTestParamMatcherParam]]
    error: bool


class AgentTestToolMocksParam(TypedDict, total=False):
    """
    all: every tool answers from a mock, except real_tools, which run for
    real. selected: only the listed tools do, the rest follow fallback. none: every tool
    hits its real endpoint.
    """

    strategy: Union[Literal["all", "selected", "none"], str]
    fallback: Union[Literal["error", "real"], str]
    tools: Sequence[AgentTestToolMockParam]
    real_tools: Sequence[AgentTestReferencedToolParam]


class AgentTestSimulationContextParam(TypedDict, total=False):
    """
    The run's platform context switches, the agent config's `context` section for a
    test. Off so a date pinned in the prompt holds.
    """

    current_time: bool


class AgentTestSimulationConfigParam(TypedDict, total=False):
    scenario: Required[str]
    max_turns: int
    success_conditions: Required[Sequence[AgentTestSuccessConditionParam]]
    assertions: AgentTestSimulationAssertionsParam
    tool_mocks: AgentTestToolMocksParam
    simulated_user_model: Optional[str]
    repeat_count: int
    channel: Optional[
        Union[Literal["web_voice", "phone_inbound", "phone_outbound"], str]
    ]
    context: AgentTestSimulationContextParam


class AgentTestToolParameterParam(TypedDict, total=False):
    name: Required[str]
    value: Required[Union[str, int, float, bool]]
    type: Optional[Union[Literal["string", "number", "boolean"], str]]


class AgentToolPreToolSpeechParam(TypedDict, total=False):
    mode: Required[Union[Literal["auto", "off", "static"], str]]
    message: str
    """What to say. Required, and only used, when `mode` is `static`."""


class AgentWebhookArgumentParam(TypedDict, total=False):
    name: Required[str]
    description: str


class AgentWebhookHeaderParam(TypedDict, total=False):
    name: Required[str]
    value: Required[str]
    kind: Union[Literal["custom", "authorization_bearer", "authorization_basic"], str]


class AgentWebhookMockResponseParam(TypedDict, total=False):
    name: str
    status_code: int
    content_type: str
    body: str


class CallingWindowParam(TypedDict, total=False):
    """Some weekdays, from `start` up to `end` on the local clock."""

    days: Required[
        Sequence[Union[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"], str]]
    ]
    start: Required[str]
    end: Required[str]
    """Later than `start` on the same day. 24:00 is midnight."""


class CallingHoursParam(TypedDict, total=False):
    timezone: Required[str]
    """The campaign's time zone, an IANA name."""
    contact_timezone: Union[Literal["infer", "provided", "campaign"], str]
    """
    Which clock each contact's calling hours are read on. `infer`: the contact's own
    `timezone`, else the zones its number can be in, else the campaign's. `provided`:
    the contact's own `timezone`, else the campaign's. `campaign`: the campaign's for
    everyone.
    """
    windows: Sequence[CallingWindowParam]
    excluded_dates: Sequence[str]
    """
    Dates no call is placed on, each written YYYY-MM-DD and read on the same clock as
    the windows.
    """


class CampaignContactInputParam(TypedDict, total=False):
    """
    One contact to add. A row that cannot be called is left out and named in `rejected`,
    so `timezone` and `start_at` are checked row by row.
    """

    to_number: Required[str]
    """
    The number to call, in E.164. Spaces, brackets, dots and dashes in it are dropped.
    """
    dynamic_variables: Optional[Mapping[str, Union[str, int, float, bool]]]
    metadata: Optional[Mapping[str, Any]]
    """Returned as is on the session of each call to this contact."""
    timezone: Optional[str]
    """The contact's time zone, an IANA name."""
    start_at: Optional[str]
    """The contact's earliest call, with an offset or Z."""


class CampaignRetryParam(TypedDict, total=False):
    after_seconds: Required[int]
    """Seconds after the call before it ended."""


class ToolHeaderInputParam(TypedDict, total=False):
    """
    A header on the PATCH request: same as the create payload except that `value` may be
    null.
    """

    name: Required[str]
    value: Required[Optional[str]]
    """
    Header value, always present. A string sets the value (up to 4000 characters, may
    contain `{{variables}}`); an empty string clears it; null keeps the value already
    stored for the header with the same name (case-insensitive) and kind, so a header
    read back from Get Tool with `value: null` can be sent back unchanged. null is
    accepted only for write-only headers: the credential kinds (authorization_bearer /
    authorization_basic) and custom headers whose name looks like a credential
    (containing auth, token, secret, password, cookie, signature, credential, bearer,
    jwt, api-key or a standalone key). Returns 422 when null is sent for any other
    header, when the same name appears twice alongside a null, or when no stored header
    has that name and kind.
    """
    kind: Union[Literal["custom", "authorization_bearer", "authorization_basic"], str]


class WhatsAppSettingsParam(TypedDict, total=False):
    """
    Partial update of a WhatsApp number's switches: a key you send changes, a key you
    omit (or send as `null`) keeps its value.
    """

    calling_enabled: Optional[bool]
    """
    Turn calling on or off. Also applied at Meta, so it can fail with 502, and returns
    409 while the WhatsApp account is not `active`.
    """
    messaging_enabled: Optional[bool]
    """Turn text-message replies on or off."""
    audio_reply_enabled: Optional[bool]
    """Reply with voice notes (`true`) or text (`false`)."""
    typing_indicator_enabled: Optional[bool]
    """Show or hide the typing indicator."""
