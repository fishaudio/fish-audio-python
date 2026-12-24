# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.config``."""

from typing import Literal, Optional, Union

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptions,
    parse,
)
from fishaudio.types.agents import (
    AgentAnalysisPatchParam,
    AgentAsrPatchParam,
    AgentConfig,
    AgentContextPatchParam,
    AgentConversationPatchParam,
    AgentGuardrailsPatchParam,
    AgentKnowledgeBasePatchParam,
    AgentLLMPatchParam,
    AgentPromptPatchParam,
    AgentToolsPatchParam,
    AgentVariablesPatchParam,
    AgentVoicePatchParam,
    AgentWebhooksPatchParam,
)


class AgentsConfigClient:
    """Synchronous operations of ``client.agents.config``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def get(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentConfig:
        """
        Read the agent's current draft configuration — the state the next publish will
        freeze. Sessions run the live version (`is_live: true` in the versions
        endpoints), not the draft, and after a rollback the live version is not
        necessarily the newest one. Webhook signing secrets are write-only and reported
        as `has_secret`.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/config",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentConfig)

    def update(
        self,
        agent_id: str,
        *,
        mode: Optional[Union[Literal["pipeline", "realtime"], str]] = OMIT,
        prompt: Optional[AgentPromptPatchParam] = OMIT,
        voice: Optional[AgentVoicePatchParam] = OMIT,
        asr: Optional[AgentAsrPatchParam] = OMIT,
        conversation: Optional[AgentConversationPatchParam] = OMIT,
        tools: Optional[AgentToolsPatchParam] = OMIT,
        webhooks: Optional[AgentWebhooksPatchParam] = OMIT,
        knowledge_base: Optional[AgentKnowledgeBasePatchParam] = OMIT,
        analysis: Optional[AgentAnalysisPatchParam] = OMIT,
        guardrails: Optional[AgentGuardrailsPatchParam] = OMIT,
        context: Optional[AgentContextPatchParam] = OMIT,
        llm: Optional[AgentLLMPatchParam] = OMIT,
        variables: Optional[AgentVariablesPatchParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentConfig:
        """
        Patch the draft configuration section by section; omitted sections keep their
        value. Changes only affect live sessions after the next publish.
        `prompt.system_prompt` is limited to 64000 tokens, fewer on a model that lists a
        smaller `max_system_prompt_tokens` (see List LLM Models), and 32000 when the
        agent runs `realtime-1-mini` in realtime mode (422 beyond). Keeping it under
        2000 tokens is recommended for latency and cost. `voice.voice_id` accepts any
        public voice model id. `voice.speaking_language` accepts any of the 52 supported
        ISO 639-1 codes (the same set the console offers, see the Voice & language
        docs); anything else is 422. `voice.expressive` (default `true`) enables richer
        expressive delivery (emotion steering, laughter and sounds, pauses); off keeps
        the standard delivery. The `asr` section configures speech recognition.
        `asr.model` picks the model when `voice.engine` is `fish_tts`:
        `fish_audio:transcribe-stream-2` or `fish_audio:transcribe-stream-1` (Fish
        realtime recognition, which also decides end of turn and whether the caller is
        interrupting), or `deepgram:nova-3`. Under `live3`, speech recognition is
        managed automatically by the platform. Its former id
        `fish_audio:transcribe-1-pro-realtime` is still accepted and reads back as
        `fish_audio:transcribe-stream-1`. `asr.multilingual` (default `false`) lets
        recognition follow callers who switch language mid-call, off tells the
        recognizer to expect `voice.speaking_language` (models other than
        `deepgram:nova-3` may still transcribe clear speech in another language).
        `asr.strict_language` (default `false`) enforces `voice.speaking_language`
        whatever `asr.multilingual` says: speech recognized as another language reaches
        the agent as `[unintelligible speech]`. Language is detected per utterance, so a
        short or heavily accented phrase in the speaking language can occasionally be
        detected as another language and replaced too. Only enable it when you
        explicitly need to stop the agent from understanding other languages.
        `asr.keyterms` is a recognition vocabulary of up to 50 plain terms (brand names,
        product terms, personal names), each at most 100 characters with no commas or
        semicolons. `[]` clears it and 20-50 focused terms work best.
        `voice.background_sound` sets a looping ambience the worker mixes under the
        agent's voice: `preset` is `off` (default) or one of `office`, `call_center`,
        `restaurant`, `cafe`, `city_street`, `phone_line`, `phone_line_digital`,
        `custom`. `volume` (0-1, default 0.15) is the ambience's gain relative to the
        voice. `custom_asset_id` names a clip uploaded through `POST
        /v1/agent/background-sounds`; required with `preset: "custom"`, refused
        otherwise (422). Replaces the whole object; an explicit null resets it to off.
        `tool_ids` and `knowledge_source_ids` replace their attachment lists wholesale
        and every id must resolve, else 422. The `knowledge_sources` list a config read
        returns under `knowledge_base` is read-only (422 if sent): drop it before
        sending a read `knowledge_base` back. `llm.custom` points the agent at your own
        OpenAI-compatible endpoint; mutually exclusive with `llm.model`, cleared with an
        explicit null. Its `response_timeout_ms` (1000-60000, default 10000 ms, i.e. 10
        seconds, when not set) is how long each request waits for the endpoint to start
        its response; omitted, the stored value is kept. `llm.fallback` sets what the
        agent tries after its model fails: `platform` (default), `manual` (`models` in
        order, 1 to 3) or `off`. In `manual`, each model and `primary` (the agent's own
        model) take optional `ttft_timeout_ms` (500-30000, default 5000 ms, i.e. 5
        seconds, when not set) and `total_timeout_ms` (1000-120000, at least
        `ttft_timeout_ms` when both are set, no limit when not set), and the first model
        can set `parallel.kick_in_ms` (300-10000, default 1500) to run alongside the
        agent's own model.

        The response is the draft as stored, which can differ from the request:
        - Every field comes back. Omitted fields keep their value or default.
        - `asr.keyterms` and `voice.pronunciation_dictionary_ids` are trimmed
          and de-duplicated in order. `tool_ids` is de-duplicated in order.
        - A tool that was archived drops out of `tool_ids` at the next tools
          write.
        - `conversation.interruption_ignore_phrases` collapses inner spaces and
          drops case-insensitive duplicates.
        - `conversation.timezone`, transfer phone numbers and transfer text
          fields are trimmed.
        - `conversation.eagerness` and `conversation.response_wait_ms` move
          together. The wait wins when both are sent, and the tier is derived
          from it.
        - `conversation.response_max_wait_ms: 0` reads back as `null`
          (automatic).
        - `conversation.backchannel` keeps the fields you omit.
          `strength: null` goes back to the speech engine's own setting.
        - `conversation.reengage` keeps the fields you omit, and
          `conversation.reengage.schedule` reads back as
          `conversation.reengage.steps`.
        - `conversation` also returns `reengage_enabled`, copied from
          `reengage.enabled`. It is deprecated.
        - `knowledge_base.enabled` becomes `true` when you attach sources and
          omit it.
        - `llm.custom.base_url` drops a trailing `/` and `/chat/completions`.
          `llm.custom.model` is trimmed. Setting `llm.custom` resets `llm.model`
          to the platform default.
        - Secrets read back as `has_secret`, and `llm.custom.api_key` as `null`.
        - `voice.voice_id` reads back as the name while the agent speaks one of
          the `live3` voices. Switching `voice.engine` to `fish_tts` returns it
          to the agent's Voice Library voice, and switching back to `live3`
          restores the name. A new agent, and one still on the default voice
          when it switches to `live3`, starts on `clara`.
        - `voice.live3_voice` is deprecated and mirrors that name capitalized
          (`Clara`), `null` when `voice.voice_id` is a Voice Library voice.
        - `voice` also returns `keyterms`, `multilingual_asr` and `asr_model`
          copied from `asr`. They are deprecated.
        - `config_hash` and `updated_at` are set by the server.

        Compare against this response, or against `config_hash`, rather than the request
        body. Publishing never rewrites these values.

        Args:
            mode: What runs the agent's voice calls. pipeline, the default, chains
                the agent's speech recognition (asr), language model (llm) and speech
                model (voice.engine). realtime puts Fish Audio's realtime voice model,
                realtime-1-mini, on the call. One model listens, takes turns, writes the
                replies and speaks them in the agent's voice (voice.voice_id), with the
                agent's prompt and tools. Under realtime the agent keeps its llm, asr,
                voice.engine, voice.tts_model and turn-taking settings. They do not act
                on a realtime call and run the agent's text conversations, its tests and
                the calls the realtime model does not take. It runs sessions in every
                language. A call it cannot take runs as pipeline with the agent's
                text-to-speech model. Knowledge base documents are not used on realtime
                calls.
            variables: Default values for the {{placeholders}} in the configured
                text, used when the session supplies none (the map replaces as a whole),
                and on_missing for a placeholder with neither: keep leaves it as written
                (default), empty renders it as empty text, reject refuses the session.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}/config",
            path_params={"agent_id": agent_id},
            body={
                "mode": mode,
                "prompt": prompt,
                "voice": voice,
                "asr": asr,
                "conversation": conversation,
                "tools": tools,
                "webhooks": webhooks,
                "knowledge_base": knowledge_base,
                "analysis": analysis,
                "guardrails": guardrails,
                "context": context,
                "llm": llm,
                "variables": variables,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentConfig)


class AsyncAgentsConfigClient:
    """Asynchronous operations of ``client.agents.config``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def get(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentConfig:
        """
        Read the agent's current draft configuration — the state the next publish will
        freeze. Sessions run the live version (`is_live: true` in the versions
        endpoints), not the draft, and after a rollback the live version is not
        necessarily the newest one. Webhook signing secrets are write-only and reported
        as `has_secret`.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/config",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentConfig)

    async def update(
        self,
        agent_id: str,
        *,
        mode: Optional[Union[Literal["pipeline", "realtime"], str]] = OMIT,
        prompt: Optional[AgentPromptPatchParam] = OMIT,
        voice: Optional[AgentVoicePatchParam] = OMIT,
        asr: Optional[AgentAsrPatchParam] = OMIT,
        conversation: Optional[AgentConversationPatchParam] = OMIT,
        tools: Optional[AgentToolsPatchParam] = OMIT,
        webhooks: Optional[AgentWebhooksPatchParam] = OMIT,
        knowledge_base: Optional[AgentKnowledgeBasePatchParam] = OMIT,
        analysis: Optional[AgentAnalysisPatchParam] = OMIT,
        guardrails: Optional[AgentGuardrailsPatchParam] = OMIT,
        context: Optional[AgentContextPatchParam] = OMIT,
        llm: Optional[AgentLLMPatchParam] = OMIT,
        variables: Optional[AgentVariablesPatchParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentConfig:
        """
        Patch the draft configuration section by section; omitted sections keep their
        value. Changes only affect live sessions after the next publish.
        `prompt.system_prompt` is limited to 64000 tokens, fewer on a model that lists a
        smaller `max_system_prompt_tokens` (see List LLM Models), and 32000 when the
        agent runs `realtime-1-mini` in realtime mode (422 beyond). Keeping it under
        2000 tokens is recommended for latency and cost. `voice.voice_id` accepts any
        public voice model id. `voice.speaking_language` accepts any of the 52 supported
        ISO 639-1 codes (the same set the console offers, see the Voice & language
        docs); anything else is 422. `voice.expressive` (default `true`) enables richer
        expressive delivery (emotion steering, laughter and sounds, pauses); off keeps
        the standard delivery. The `asr` section configures speech recognition.
        `asr.model` picks the model when `voice.engine` is `fish_tts`:
        `fish_audio:transcribe-stream-2` or `fish_audio:transcribe-stream-1` (Fish
        realtime recognition, which also decides end of turn and whether the caller is
        interrupting), or `deepgram:nova-3`. Under `live3`, speech recognition is
        managed automatically by the platform. Its former id
        `fish_audio:transcribe-1-pro-realtime` is still accepted and reads back as
        `fish_audio:transcribe-stream-1`. `asr.multilingual` (default `false`) lets
        recognition follow callers who switch language mid-call, off tells the
        recognizer to expect `voice.speaking_language` (models other than
        `deepgram:nova-3` may still transcribe clear speech in another language).
        `asr.strict_language` (default `false`) enforces `voice.speaking_language`
        whatever `asr.multilingual` says: speech recognized as another language reaches
        the agent as `[unintelligible speech]`. Language is detected per utterance, so a
        short or heavily accented phrase in the speaking language can occasionally be
        detected as another language and replaced too. Only enable it when you
        explicitly need to stop the agent from understanding other languages.
        `asr.keyterms` is a recognition vocabulary of up to 50 plain terms (brand names,
        product terms, personal names), each at most 100 characters with no commas or
        semicolons. `[]` clears it and 20-50 focused terms work best.
        `voice.background_sound` sets a looping ambience the worker mixes under the
        agent's voice: `preset` is `off` (default) or one of `office`, `call_center`,
        `restaurant`, `cafe`, `city_street`, `phone_line`, `phone_line_digital`,
        `custom`. `volume` (0-1, default 0.15) is the ambience's gain relative to the
        voice. `custom_asset_id` names a clip uploaded through `POST
        /v1/agent/background-sounds`; required with `preset: "custom"`, refused
        otherwise (422). Replaces the whole object; an explicit null resets it to off.
        `tool_ids` and `knowledge_source_ids` replace their attachment lists wholesale
        and every id must resolve, else 422. The `knowledge_sources` list a config read
        returns under `knowledge_base` is read-only (422 if sent): drop it before
        sending a read `knowledge_base` back. `llm.custom` points the agent at your own
        OpenAI-compatible endpoint; mutually exclusive with `llm.model`, cleared with an
        explicit null. Its `response_timeout_ms` (1000-60000, default 10000 ms, i.e. 10
        seconds, when not set) is how long each request waits for the endpoint to start
        its response; omitted, the stored value is kept. `llm.fallback` sets what the
        agent tries after its model fails: `platform` (default), `manual` (`models` in
        order, 1 to 3) or `off`. In `manual`, each model and `primary` (the agent's own
        model) take optional `ttft_timeout_ms` (500-30000, default 5000 ms, i.e. 5
        seconds, when not set) and `total_timeout_ms` (1000-120000, at least
        `ttft_timeout_ms` when both are set, no limit when not set), and the first model
        can set `parallel.kick_in_ms` (300-10000, default 1500) to run alongside the
        agent's own model.

        The response is the draft as stored, which can differ from the request:
        - Every field comes back. Omitted fields keep their value or default.
        - `asr.keyterms` and `voice.pronunciation_dictionary_ids` are trimmed
          and de-duplicated in order. `tool_ids` is de-duplicated in order.
        - A tool that was archived drops out of `tool_ids` at the next tools
          write.
        - `conversation.interruption_ignore_phrases` collapses inner spaces and
          drops case-insensitive duplicates.
        - `conversation.timezone`, transfer phone numbers and transfer text
          fields are trimmed.
        - `conversation.eagerness` and `conversation.response_wait_ms` move
          together. The wait wins when both are sent, and the tier is derived
          from it.
        - `conversation.response_max_wait_ms: 0` reads back as `null`
          (automatic).
        - `conversation.backchannel` keeps the fields you omit.
          `strength: null` goes back to the speech engine's own setting.
        - `conversation.reengage` keeps the fields you omit, and
          `conversation.reengage.schedule` reads back as
          `conversation.reengage.steps`.
        - `conversation` also returns `reengage_enabled`, copied from
          `reengage.enabled`. It is deprecated.
        - `knowledge_base.enabled` becomes `true` when you attach sources and
          omit it.
        - `llm.custom.base_url` drops a trailing `/` and `/chat/completions`.
          `llm.custom.model` is trimmed. Setting `llm.custom` resets `llm.model`
          to the platform default.
        - Secrets read back as `has_secret`, and `llm.custom.api_key` as `null`.
        - `voice.voice_id` reads back as the name while the agent speaks one of
          the `live3` voices. Switching `voice.engine` to `fish_tts` returns it
          to the agent's Voice Library voice, and switching back to `live3`
          restores the name. A new agent, and one still on the default voice
          when it switches to `live3`, starts on `clara`.
        - `voice.live3_voice` is deprecated and mirrors that name capitalized
          (`Clara`), `null` when `voice.voice_id` is a Voice Library voice.
        - `voice` also returns `keyterms`, `multilingual_asr` and `asr_model`
          copied from `asr`. They are deprecated.
        - `config_hash` and `updated_at` are set by the server.

        Compare against this response, or against `config_hash`, rather than the request
        body. Publishing never rewrites these values.

        Args:
            mode: What runs the agent's voice calls. pipeline, the default, chains
                the agent's speech recognition (asr), language model (llm) and speech
                model (voice.engine). realtime puts Fish Audio's realtime voice model,
                realtime-1-mini, on the call. One model listens, takes turns, writes the
                replies and speaks them in the agent's voice (voice.voice_id), with the
                agent's prompt and tools. Under realtime the agent keeps its llm, asr,
                voice.engine, voice.tts_model and turn-taking settings. They do not act
                on a realtime call and run the agent's text conversations, its tests and
                the calls the realtime model does not take. It runs sessions in every
                language. A call it cannot take runs as pipeline with the agent's
                text-to-speech model. Knowledge base documents are not used on realtime
                calls.
            variables: Default values for the {{placeholders}} in the configured
                text, used when the session supplies none (the map replaces as a whole),
                and on_missing for a placeholder with neither: keep leaves it as written
                (default), empty renders it as empty text, reject refuses the session.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}/config",
            path_params={"agent_id": agent_id},
            body={
                "mode": mode,
                "prompt": prompt,
                "voice": voice,
                "asr": asr,
                "conversation": conversation,
                "tools": tools,
                "webhooks": webhooks,
                "knowledge_base": knowledge_base,
                "analysis": analysis,
                "guardrails": guardrails,
                "context": context,
                "llm": llm,
                "variables": variables,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentConfig)
