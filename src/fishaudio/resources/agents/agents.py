# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents``."""

from collections.abc import Sequence
from typing import Literal, Optional, Union

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
    no_content,
    parse,
)
from fishaudio.types.agents import (
    Agent,
    AgentConfigPatchParam,
    AgentCreateTemplateParam,
    AgentCustomLLMTestResult,
    AgentImageAvatarParam,
    AgentOrbAvatarParam,
    AgentPublishResult,
    AgentWidget,
)

from .background_sounds import (
    AgentsBackgroundSoundsClient,
    AsyncAgentsBackgroundSoundsClient,
)
from .calls import AgentsCallsClient, AsyncAgentsCallsClient
from .campaigns import AgentsCampaignsClient, AsyncAgentsCampaignsClient
from .config import AgentsConfigClient, AsyncAgentsConfigClient
from .data_retention import AgentsDataRetentionClient, AsyncAgentsDataRetentionClient
from .deployments import AgentsDeploymentsClient, AsyncAgentsDeploymentsClient
from .disclosure_clips import (
    AgentsDisclosureClipsClient,
    AsyncAgentsDisclosureClipsClient,
)
from .do_not_call import AgentsDoNotCallClient, AsyncAgentsDoNotCallClient
from .integrations import AgentsIntegrationsClient, AsyncAgentsIntegrationsClient
from .knowledge import AgentsKnowledgeClient, AsyncAgentsKnowledgeClient
from .llm_models import AgentsLlmModelsClient, AsyncAgentsLlmModelsClient
from .phone_numbers import AgentsPhoneNumbersClient, AsyncAgentsPhoneNumbersClient
from .sessions import AgentsSessionsClient, AsyncAgentsSessionsClient
from .templates import AgentsTemplatesClient, AsyncAgentsTemplatesClient
from .tests import AgentsTestsClient, AsyncAgentsTestsClient
from .tools import AgentsToolsClient, AsyncAgentsToolsClient
from .versions import AgentsVersionsClient, AsyncAgentsVersionsClient
from .whatsapp_accounts import (
    AgentsWhatsappAccountsClient,
    AsyncAgentsWhatsappAccountsClient,
)


class AgentsClient:
    """Synchronous operations of ``client.agents``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper
        self.config = AgentsConfigClient(client_wrapper)
        self.data_retention = AgentsDataRetentionClient(client_wrapper)
        self.versions = AgentsVersionsClient(client_wrapper)
        self.deployments = AgentsDeploymentsClient(client_wrapper)
        self.tools = AgentsToolsClient(client_wrapper)
        self.knowledge = AgentsKnowledgeClient(client_wrapper)
        self.tests = AgentsTestsClient(client_wrapper)
        self.phone_numbers = AgentsPhoneNumbersClient(client_wrapper)
        self.whatsapp_accounts = AgentsWhatsappAccountsClient(client_wrapper)
        self.integrations = AgentsIntegrationsClient(client_wrapper)
        self.sessions = AgentsSessionsClient(client_wrapper)
        self.calls = AgentsCallsClient(client_wrapper)
        self.background_sounds = AgentsBackgroundSoundsClient(client_wrapper)
        self.disclosure_clips = AgentsDisclosureClipsClient(client_wrapper)
        self.campaigns = AgentsCampaignsClient(client_wrapper)
        self.do_not_call = AgentsDoNotCallClient(client_wrapper)
        self.llm_models = AgentsLlmModelsClient(client_wrapper)
        self.templates = AgentsTemplatesClient(client_wrapper)

    def list(
        self,
        *,
        search: str = OMIT,
        include_archived: bool = OMIT,
        publication_state: Union[Literal["all", "live", "draft"], str] = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[Agent]:
        """
        List your team's agents, newest first. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count — the two are mutually exclusive.

        Args:
            search: Case-insensitive match on name and description.
            publication_state: `live` = has a published version; `draft` = never
                published.
            page: 1-based page number (offset pagination). Returns total; mutually
                exclusive with cursor.
            include_total: Also count the filtered set on the cursor path.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents",
            items="agents",
            model=Agent,
            query={
                "search": search,
                "include_archived": include_archived,
                "publication_state": publication_state,
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    def create(
        self,
        *,
        name: str,
        expected_workspace_id: Optional[str] = OMIT,
        import_id: Optional[str] = OMIT,
        description: str = OMIT,
        template: Optional[AgentCreateTemplateParam] = OMIT,
        config: Optional[AgentConfigPatchParam] = OMIT,
        avatar: Optional[Union[AgentOrbAvatarParam, AgentImageAvatarParam]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Create an agent, optionally with its full initial configuration inline — one
        call provisions a ready-to-publish agent. The agent starts as a draft: publish
        it before creating sessions with it.

        Send `template` to start from a published template (see `GET
        /v1/agent/templates`). The config is laid in this order, each layer over the one
        before it, the way `PATCH /v1/agent/agents/{agent_id}/config` applies a body:
        the platform defaults, the template's config in `template.language` (`en` when
        omitted), then the `config` of this request. A setting you send in `config`
        replaces the template's setting; a list replaces the whole list;
        `variables.defaults` replaces the whole map; the objects `llm.custom`,
        `llm.fallback` and `webhooks.conversation_init` are replaced whole. The values
        in `template.fields` are then written into `variables.defaults` one key at a
        time, over any default of the same name; an optional field you leave out is
        written as an empty string, so its `{{placeholder}}` renders as empty text
        instead of being read out as written. The result goes through the same checks as
        a `config` sent without a template, before anything is created. The agent
        records the template's key and current version, which every read of the agent
        returns as `template`.

        A create that fails leaves no agent behind. Errors: 422 when the template does
        not exist or is not published, has no content in the language (the message lists
        the languages it has), when `fields` has a key the template does not declare or
        leaves a required field out or blank, and when the laid config is not valid. 409
        when `template.version` is sent and is not the template's current version (the
        message has the current one); only the latest version is supported for now, and
        earlier versions will be supported later.

        The console adds a few rules of its own when it creates an agent from
        a template: it sets `voice.speaking_language` and the summary language to the
        conversation language, switches `voice.engine` to `fish_tts` for a language Live
        3 does not support, picks a voice for the language when the template names none,
        sets `first_message_mode` to `fixed` when there is a first message and no mode,
        and fills in `company_name`-like fields. This endpoint does not: write what you
        want in `config`. For example, a template used in `zh` without
        `voice.speaking_language` set in `config` makes an agent that listens and speaks
        in the default `en`. The template's test cases are not created either; take them
        from the template and create them with `POST /v1/agent/tests`.

        Args:
            expected_workspace_id: Guard creation against a changed default
                workspace. A mismatch returns 409 before writing.
            import_id: Optional random 32-character lowercase hex transfer ID. Reuse
                for retries. Only one agent can be created for this ID per team. Replays
                return 409. After a timeout, GET the first 32 hex digits of SHA-256 of
                the UTF-8 string agent-import-v1:{team_id}:{import_id} as the agent ID
                and verify the draft.
            template: Start from a published template. The agent's config is laid in
                this order, each layer over the one before: the platform defaults, the
                template's `config` in `template.language`, then this request's `config`
                (a setting you send replaces the template's setting, a list replaces the
                whole list, `variables.defaults` replaces the whole map, and
                `llm.custom`, `llm.fallback` and `webhooks.conversation_init` are
                replaced whole; a `null` means what it means in the config PATCH, which
                is to leave the template's value except where the PATCH clears the
                setting). The field values in `template.fields` are written into
                `variables.defaults` last, key by key. The result goes through the same
                checks as a `config` sent without a template, before anything is
                created. The agent records `{key, version}` and returns it as
                `template`. The console's own rules (speaking language, engine, voice,
                opener mode, summary language) are not added: write them in `config`.
                The template's test cases are not created.
            config: Optional initial draft configuration, applied atop the platform
                defaults (and atop the template's config, when `template` is sent); one
                call provisions a fully configured agent.
            avatar: Optional custom avatar for the agent: either a two-color
                gradient orb or an HTTPS image URL. Omit or send null for the default
                avatar.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/agents",
            body={
                "expected_workspace_id": expected_workspace_id,
                "import_id": import_id,
                "name": name,
                "description": description,
                "template": template,
                "config": config,
                "avatar": avatar,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, Agent)

    def get(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Fetch one agent's profile fields. The draft configuration lives at `GET
        /v1/agent/agents/{agent_id}/config`.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, Agent)

    def update(
        self,
        agent_id: str,
        *,
        name: Optional[str] = OMIT,
        description: Optional[str] = OMIT,
        status: Optional[Union[Literal["active", "archived"], str]] = OMIT,
        public_enabled: Optional[bool] = OMIT,
        allowed_origins: Optional[Sequence[str]] = OMIT,
        restrict_origins: Optional[bool] = OMIT,
        overrides_allowed: Optional[
            Sequence[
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
        ] = OMIT,
        avatar: Optional[Union[AgentOrbAvatarParam, AgentImageAvatarParam]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Update agent-level fields (name, description, status, public access and
        session-override policy). Omitted fields keep their value. Conversation behavior
        — voice, prompt, recording and the rest — is draft configuration: use `PATCH
        /v1/agent/agents/{agent_id}/config`.

        Args:
            public_enabled: Allow keyless session creation from the browser SDK. Any
                origin can start a session unless restrict_origins is true.
            allowed_origins: Origins that may start public sessions while
                restrict_origins is true. Setting this without restrict_origins on an
                agent that never chose it turns the restriction on.
            restrict_origins: Limit public access to allowed_origins. With an empty
                list, every public request is rejected.
            overrides_allowed: What a visitor without an API key may override when
                the agent is public: `voice_id` lets it pick the voice
                (`overrides.voice.voice_id`), `language` the language
                (`overrides.voice.speaking_language`). Sessions created with an API key
                are not limited by this list. `first_message`, `system_prompt`,
                `asr.model` and `llm.fallback` are deprecated: still accepted and
                returned, they no longer do anything.
            avatar: Custom avatar for the agent: either a two-color gradient orb or
                an HTTPS image URL. Omit to keep the current value; send null to reset
                to the default avatar.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            body={
                "name": name,
                "description": description,
                "status": status,
                "public_enabled": public_enabled,
                "allowed_origins": allowed_origins,
                "restrict_origins": restrict_origins,
                "overrides_allowed": overrides_allowed,
                "avatar": avatar,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, Agent)

    def delete(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete an agent together with its configuration and version history. Its private
        knowledge sources (scope `agent`) are deleted (archived) with it and no longer
        appear in the knowledge source list. Existing session records are retained.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def get_widget(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentWidget:
        """
        Unauthenticated display configuration for the embeddable `<fish-agent>` widget.
        Only agents published as public are reachable. When the agent restricts origins,
        the request `Origin` must match its allowed origins, the same gate as anonymous
        session creation. Attributes set on the embed tag override every field returned
        here.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/widget",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentWidget)

    def clone(
        self,
        agent_id: str,
        *,
        name: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Copy an agent into a new draft agent in the same workspace. The body
        is optional: `name` (1 to 120 characters, like Create Agent) names the copy;
        other fields are rejected with 422. Without a name the copy is named `<name>
        copy`, with the source name cut to 115 characters so the name stays within 120
        and still ends in ` copy`; if that would be identical to the source's own name,
        the copy is named `<name> copy 2` (cut the same way). The copy keeps the
        source's description. It takes the source's draft configuration (including
        secrets, tools, integration connections and the data retention setting) and any
        workspace knowledge sources. It starts unpublished: publish it before creating
        sessions with it. Public access, allowed origins and session overrides start at
        their defaults.

        Not copied: the version history, agent-private knowledge sources, phone numbers
        and tests. An archived source agent is a 404. Rename the copy with `PATCH
        /v1/agent/agents/{agent_id}`.

        Args:
            name: Name of the copy. Omitted, the copy is named `<source name> copy`.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/clone",
            path_params={"agent_id": agent_id},
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Agent)

    def test_custom_llm(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentCustomLLMTestResult:
        """
        Check that the agent's saved custom LLM works. Fish sends one streamed
        chat-completions turn to the endpoint saved in the draft's `llm.custom`, using
        its `base_url`, `model`, API key and headers, with the draft's system prompt, a
        fixed user message and the draft's tools, and reports what came back. There is
        no request body.

        The test reads the draft, so a change saved with `PATCH
        /v1/agent/agents/{agent_id}/config` can be tested right away. Calls use the
        published version: publish once the test passes. To test a different endpoint,
        save it to `llm.custom` first. An agent with no custom LLM, or one saved without
        an API key, returns 422. Any request body field also returns 422.

        Problems with your endpoint (unreachable or blocked host, timeout, a non-2xx
        status, a reply that is not a server-sent-event stream) are not HTTP errors: the
        call returns 200 and `error` says what went wrong. To branch on the outcome,
        read `type` and `reason`: they use the same values as `llm_endpoint_errors` in
        the session detail, so an error found here is the one you would see on a call.
        `error` stays as a readable explanation.

        The test sends one turn and does not retry. Fish waits for the response headers
        for the endpoint's `llm.custom.response_timeout_ms`, 10 seconds when it is not
        set. The first content then has up to 10 seconds more, and the test gives up at
        the sum of the two, 20 seconds by default. The test does not
        apply `llm.fallback`: with mode `manual` a call gives the endpoint
        `llm.fallback.primary.ttft_timeout_ms` to produce its first token, which can be
        shorter than what passes here. It reads at most 256 KB of the response and does
        not follow redirects. The API key and your custom headers are never written to
        logs or echoed back; where your endpoint's reply quotes them, they are masked in
        `error`.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/llm/custom/test",
            path_params={"agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentCustomLLMTestResult)

    def publish(
        self,
        agent_id: str,
        *,
        version_title: str = OMIT,
        version_description: str = OMIT,
        expected_config_hash: str = OMIT,
        config: AgentConfigPatchParam = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentPublishResult:
        """
        Freeze the current draft into an immutable version and make it the live
        configuration for new sessions. Each new version gets the next version_number.
        If the draft already matches the live version, no version is created and the
        live version comes back with `created: false`. A publish that creates a version
        is recorded, see List Deployments.

        The response describes what was published:
        - `version_number` and `config_hash` identify the version.
        - `config` is the configuration exactly as published. Check your
          read-back against it, not against the request you sent.
        - `created` tells whether this call made a new version.

        Publishing copies the draft as it is stored. It does not change any field.
        Writes do normalize some values, see Update Draft Config.

        The body is optional:
        - `expected_config_hash` publishes only while the draft still has that
          config_hash. Take it from Get Draft Config or Update Draft Config. On a
          mismatch the call returns 409 with `reason: "draft_changed"` and the
          draft's current `config_hash`. Nothing is written.
        - `config` applies draft changes first, in the same shape as Update Draft
          Config. The changes and the publish are one atomic step. If either fails,
          the draft stays as it was.
        - With both, `expected_config_hash` is checked against the draft before
          `config` is applied.
        - `version_title` and `version_description` label a new version.

        An agent whose `voice.engine` is `live3` with `voice.live3_fallback` `none` is
        not published when live3 cannot run its draft: 422 with `reason:
        "live3_setup_unsupported"` when the language is not one live3 speaks, one of
        live3's own voices meets a language other than English, or the voice is no Voice
        Library voice or clone of the workspace. `mismatches` lists each one as
        `{reason, detail, message}`. Nothing is written.

        Args:
            version_title: Optional label shown in the version history.
            version_description: Optional longer note for audit and rollback
                context.
            expected_config_hash: Publish only while the draft has this config_hash.
                Otherwise 409 with reason `draft_changed` and nothing is written.
            config: Draft changes to apply before publishing, same shape as Update
                Draft Config. The write and the publish succeed or fail together.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/publish",
            path_params={"agent_id": agent_id},
            body={
                "version_title": version_title,
                "version_description": version_description,
                "expected_config_hash": expected_config_hash,
                "config": config,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentPublishResult)


class AsyncAgentsClient:
    """Asynchronous operations of ``client.agents``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper
        self.config = AsyncAgentsConfigClient(client_wrapper)
        self.data_retention = AsyncAgentsDataRetentionClient(client_wrapper)
        self.versions = AsyncAgentsVersionsClient(client_wrapper)
        self.deployments = AsyncAgentsDeploymentsClient(client_wrapper)
        self.tools = AsyncAgentsToolsClient(client_wrapper)
        self.knowledge = AsyncAgentsKnowledgeClient(client_wrapper)
        self.tests = AsyncAgentsTestsClient(client_wrapper)
        self.phone_numbers = AsyncAgentsPhoneNumbersClient(client_wrapper)
        self.whatsapp_accounts = AsyncAgentsWhatsappAccountsClient(client_wrapper)
        self.integrations = AsyncAgentsIntegrationsClient(client_wrapper)
        self.sessions = AsyncAgentsSessionsClient(client_wrapper)
        self.calls = AsyncAgentsCallsClient(client_wrapper)
        self.background_sounds = AsyncAgentsBackgroundSoundsClient(client_wrapper)
        self.disclosure_clips = AsyncAgentsDisclosureClipsClient(client_wrapper)
        self.campaigns = AsyncAgentsCampaignsClient(client_wrapper)
        self.do_not_call = AsyncAgentsDoNotCallClient(client_wrapper)
        self.llm_models = AsyncAgentsLlmModelsClient(client_wrapper)
        self.templates = AsyncAgentsTemplatesClient(client_wrapper)

    def list(
        self,
        *,
        search: str = OMIT,
        include_archived: bool = OMIT,
        publication_state: Union[Literal["all", "live", "draft"], str] = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[Agent]:
        """
        List your team's agents, newest first. Paginate with `cursor` (follow
        `next_cursor` while `has_more` is true) or with `page` for offset pagination
        with a `total` count — the two are mutually exclusive.

        Args:
            search: Case-insensitive match on name and description.
            publication_state: `live` = has a published version; `draft` = never
                published.
            page: 1-based page number (offset pagination). Returns total; mutually
                exclusive with cursor.
            include_total: Also count the filtered set on the cursor path.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/agents",
            items="agents",
            model=Agent,
            query={
                "search": search,
                "include_archived": include_archived,
                "publication_state": publication_state,
                "cursor": cursor,
                "page": page,
                "include_total": include_total,
                "page_size": page_size,
            },
            request_options=request_options,
        )

    async def create(
        self,
        *,
        name: str,
        expected_workspace_id: Optional[str] = OMIT,
        import_id: Optional[str] = OMIT,
        description: str = OMIT,
        template: Optional[AgentCreateTemplateParam] = OMIT,
        config: Optional[AgentConfigPatchParam] = OMIT,
        avatar: Optional[Union[AgentOrbAvatarParam, AgentImageAvatarParam]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Create an agent, optionally with its full initial configuration inline — one
        call provisions a ready-to-publish agent. The agent starts as a draft: publish
        it before creating sessions with it.

        Send `template` to start from a published template (see `GET
        /v1/agent/templates`). The config is laid in this order, each layer over the one
        before it, the way `PATCH /v1/agent/agents/{agent_id}/config` applies a body:
        the platform defaults, the template's config in `template.language` (`en` when
        omitted), then the `config` of this request. A setting you send in `config`
        replaces the template's setting; a list replaces the whole list;
        `variables.defaults` replaces the whole map; the objects `llm.custom`,
        `llm.fallback` and `webhooks.conversation_init` are replaced whole. The values
        in `template.fields` are then written into `variables.defaults` one key at a
        time, over any default of the same name; an optional field you leave out is
        written as an empty string, so its `{{placeholder}}` renders as empty text
        instead of being read out as written. The result goes through the same checks as
        a `config` sent without a template, before anything is created. The agent
        records the template's key and current version, which every read of the agent
        returns as `template`.

        A create that fails leaves no agent behind. Errors: 422 when the template does
        not exist or is not published, has no content in the language (the message lists
        the languages it has), when `fields` has a key the template does not declare or
        leaves a required field out or blank, and when the laid config is not valid. 409
        when `template.version` is sent and is not the template's current version (the
        message has the current one); only the latest version is supported for now, and
        earlier versions will be supported later.

        The console adds a few rules of its own when it creates an agent from
        a template: it sets `voice.speaking_language` and the summary language to the
        conversation language, switches `voice.engine` to `fish_tts` for a language Live
        3 does not support, picks a voice for the language when the template names none,
        sets `first_message_mode` to `fixed` when there is a first message and no mode,
        and fills in `company_name`-like fields. This endpoint does not: write what you
        want in `config`. For example, a template used in `zh` without
        `voice.speaking_language` set in `config` makes an agent that listens and speaks
        in the default `en`. The template's test cases are not created either; take them
        from the template and create them with `POST /v1/agent/tests`.

        Args:
            expected_workspace_id: Guard creation against a changed default
                workspace. A mismatch returns 409 before writing.
            import_id: Optional random 32-character lowercase hex transfer ID. Reuse
                for retries. Only one agent can be created for this ID per team. Replays
                return 409. After a timeout, GET the first 32 hex digits of SHA-256 of
                the UTF-8 string agent-import-v1:{team_id}:{import_id} as the agent ID
                and verify the draft.
            template: Start from a published template. The agent's config is laid in
                this order, each layer over the one before: the platform defaults, the
                template's `config` in `template.language`, then this request's `config`
                (a setting you send replaces the template's setting, a list replaces the
                whole list, `variables.defaults` replaces the whole map, and
                `llm.custom`, `llm.fallback` and `webhooks.conversation_init` are
                replaced whole; a `null` means what it means in the config PATCH, which
                is to leave the template's value except where the PATCH clears the
                setting). The field values in `template.fields` are written into
                `variables.defaults` last, key by key. The result goes through the same
                checks as a `config` sent without a template, before anything is
                created. The agent records `{key, version}` and returns it as
                `template`. The console's own rules (speaking language, engine, voice,
                opener mode, summary language) are not added: write them in `config`.
                The template's test cases are not created.
            config: Optional initial draft configuration, applied atop the platform
                defaults (and atop the template's config, when `template` is sent); one
                call provisions a fully configured agent.
            avatar: Optional custom avatar for the agent: either a two-color
                gradient orb or an HTTPS image URL. Omit or send null for the default
                avatar.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/agents",
            body={
                "expected_workspace_id": expected_workspace_id,
                "import_id": import_id,
                "name": name,
                "description": description,
                "template": template,
                "config": config,
                "avatar": avatar,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, Agent)

    async def get(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Fetch one agent's profile fields. The draft configuration lives at `GET
        /v1/agent/agents/{agent_id}/config`.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, Agent)

    async def update(
        self,
        agent_id: str,
        *,
        name: Optional[str] = OMIT,
        description: Optional[str] = OMIT,
        status: Optional[Union[Literal["active", "archived"], str]] = OMIT,
        public_enabled: Optional[bool] = OMIT,
        allowed_origins: Optional[Sequence[str]] = OMIT,
        restrict_origins: Optional[bool] = OMIT,
        overrides_allowed: Optional[
            Sequence[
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
        ] = OMIT,
        avatar: Optional[Union[AgentOrbAvatarParam, AgentImageAvatarParam]] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Update agent-level fields (name, description, status, public access and
        session-override policy). Omitted fields keep their value. Conversation behavior
        — voice, prompt, recording and the rest — is draft configuration: use `PATCH
        /v1/agent/agents/{agent_id}/config`.

        Args:
            public_enabled: Allow keyless session creation from the browser SDK. Any
                origin can start a session unless restrict_origins is true.
            allowed_origins: Origins that may start public sessions while
                restrict_origins is true. Setting this without restrict_origins on an
                agent that never chose it turns the restriction on.
            restrict_origins: Limit public access to allowed_origins. With an empty
                list, every public request is rejected.
            overrides_allowed: What a visitor without an API key may override when
                the agent is public: `voice_id` lets it pick the voice
                (`overrides.voice.voice_id`), `language` the language
                (`overrides.voice.speaking_language`). Sessions created with an API key
                are not limited by this list. `first_message`, `system_prompt`,
                `asr.model` and `llm.fallback` are deprecated: still accepted and
                returned, they no longer do anything.
            avatar: Custom avatar for the agent: either a two-color gradient orb or
                an HTTPS image URL. Omit to keep the current value; send null to reset
                to the default avatar.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            body={
                "name": name,
                "description": description,
                "status": status,
                "public_enabled": public_enabled,
                "allowed_origins": allowed_origins,
                "restrict_origins": restrict_origins,
                "overrides_allowed": overrides_allowed,
                "avatar": avatar,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, Agent)

    async def delete(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete an agent together with its configuration and version history. Its private
        knowledge sources (scope `agent`) are deleted (archived) with it and no longer
        appear in the knowledge source list. Existing session records are retained.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/agents/{agent_id}",
            path_params={"agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def get_widget(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentWidget:
        """
        Unauthenticated display configuration for the embeddable `<fish-agent>` widget.
        Only agents published as public are reachable. When the agent restricts origins,
        the request `Origin` must match its allowed origins, the same gate as anonymous
        session creation. Attributes set on the embed tag override every field returned
        here.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/agents/{agent_id}/widget",
            path_params={"agent_id": agent_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentWidget)

    async def clone(
        self,
        agent_id: str,
        *,
        name: str = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Agent:
        """
        Copy an agent into a new draft agent in the same workspace. The body
        is optional: `name` (1 to 120 characters, like Create Agent) names the copy;
        other fields are rejected with 422. Without a name the copy is named `<name>
        copy`, with the source name cut to 115 characters so the name stays within 120
        and still ends in ` copy`; if that would be identical to the source's own name,
        the copy is named `<name> copy 2` (cut the same way). The copy keeps the
        source's description. It takes the source's draft configuration (including
        secrets, tools, integration connections and the data retention setting) and any
        workspace knowledge sources. It starts unpublished: publish it before creating
        sessions with it. Public access, allowed origins and session overrides start at
        their defaults.

        Not copied: the version history, agent-private knowledge sources, phone numbers
        and tests. An archived source agent is a 404. Rename the copy with `PATCH
        /v1/agent/agents/{agent_id}`.

        Args:
            name: Name of the copy. Omitted, the copy is named `<source name> copy`.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/clone",
            path_params={"agent_id": agent_id},
            body={"name": name},
            retry="never",
            request_options=request_options,
        )
        return parse(response, Agent)

    async def test_custom_llm(
        self,
        agent_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentCustomLLMTestResult:
        """
        Check that the agent's saved custom LLM works. Fish sends one streamed
        chat-completions turn to the endpoint saved in the draft's `llm.custom`, using
        its `base_url`, `model`, API key and headers, with the draft's system prompt, a
        fixed user message and the draft's tools, and reports what came back. There is
        no request body.

        The test reads the draft, so a change saved with `PATCH
        /v1/agent/agents/{agent_id}/config` can be tested right away. Calls use the
        published version: publish once the test passes. To test a different endpoint,
        save it to `llm.custom` first. An agent with no custom LLM, or one saved without
        an API key, returns 422. Any request body field also returns 422.

        Problems with your endpoint (unreachable or blocked host, timeout, a non-2xx
        status, a reply that is not a server-sent-event stream) are not HTTP errors: the
        call returns 200 and `error` says what went wrong. To branch on the outcome,
        read `type` and `reason`: they use the same values as `llm_endpoint_errors` in
        the session detail, so an error found here is the one you would see on a call.
        `error` stays as a readable explanation.

        The test sends one turn and does not retry. Fish waits for the response headers
        for the endpoint's `llm.custom.response_timeout_ms`, 10 seconds when it is not
        set. The first content then has up to 10 seconds more, and the test gives up at
        the sum of the two, 20 seconds by default. The test does not
        apply `llm.fallback`: with mode `manual` a call gives the endpoint
        `llm.fallback.primary.ttft_timeout_ms` to produce its first token, which can be
        shorter than what passes here. It reads at most 256 KB of the response and does
        not follow redirects. The API key and your custom headers are never written to
        logs or echoed back; where your endpoint's reply quotes them, they are masked in
        `error`.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/llm/custom/test",
            path_params={"agent_id": agent_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentCustomLLMTestResult)

    async def publish(
        self,
        agent_id: str,
        *,
        version_title: str = OMIT,
        version_description: str = OMIT,
        expected_config_hash: str = OMIT,
        config: AgentConfigPatchParam = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentPublishResult:
        """
        Freeze the current draft into an immutable version and make it the live
        configuration for new sessions. Each new version gets the next version_number.
        If the draft already matches the live version, no version is created and the
        live version comes back with `created: false`. A publish that creates a version
        is recorded, see List Deployments.

        The response describes what was published:
        - `version_number` and `config_hash` identify the version.
        - `config` is the configuration exactly as published. Check your
          read-back against it, not against the request you sent.
        - `created` tells whether this call made a new version.

        Publishing copies the draft as it is stored. It does not change any field.
        Writes do normalize some values, see Update Draft Config.

        The body is optional:
        - `expected_config_hash` publishes only while the draft still has that
          config_hash. Take it from Get Draft Config or Update Draft Config. On a
          mismatch the call returns 409 with `reason: "draft_changed"` and the
          draft's current `config_hash`. Nothing is written.
        - `config` applies draft changes first, in the same shape as Update Draft
          Config. The changes and the publish are one atomic step. If either fails,
          the draft stays as it was.
        - With both, `expected_config_hash` is checked against the draft before
          `config` is applied.
        - `version_title` and `version_description` label a new version.

        An agent whose `voice.engine` is `live3` with `voice.live3_fallback` `none` is
        not published when live3 cannot run its draft: 422 with `reason:
        "live3_setup_unsupported"` when the language is not one live3 speaks, one of
        live3's own voices meets a language other than English, or the voice is no Voice
        Library voice or clone of the workspace. `mismatches` lists each one as
        `{reason, detail, message}`. Nothing is written.

        Args:
            version_title: Optional label shown in the version history.
            version_description: Optional longer note for audit and rollback
                context.
            expected_config_hash: Publish only while the draft has this config_hash.
                Otherwise 409 with reason `draft_changed` and nothing is written.
            config: Draft changes to apply before publishing, same shape as Update
                Draft Config. The write and the publish succeed or fail together.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/agents/{agent_id}/publish",
            path_params={"agent_id": agent_id},
            body={
                "version_title": version_title,
                "version_description": version_description,
                "expected_config_hash": expected_config_hash,
                "config": config,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentPublishResult)
