# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.tools``."""

from collections.abc import Mapping, Sequence
from typing import Any, Literal, Optional, Union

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
    AgentTool,
    AgentToolPreToolSpeechParam,
    AgentToolSigningSecret,
    AgentToolSummary,
    AgentToolTestResult,
    AgentWebhookArgumentParam,
    AgentWebhookHeaderParam,
    AgentWebhookMockResponseParam,
    AgentWebhookToolSigningStatus,
    DependentAgent,
    ToolHeaderInputParam,
)


class AgentsToolsClient:
    """Synchronous operations of ``client.agents.tools``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        search: str = OMIT,
        agent_id: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentToolSummary]:
        """
        List your team's tools, newest first. Filter with `agent_id` to see one agent's
        attached tools. Paginate with `cursor` (follow `next_cursor` while `has_more` is
        true) or with `page` for offset pagination with a `total` count — the two are
        mutually exclusive.

        Args:
            search: Case-insensitive match on name.
            agent_id: Only tools attached to this agent's draft config.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/tools",
            items="tools",
            model=AgentToolSummary,
            query={
                "search": search,
                "agent_id": agent_id,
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
        description: str = OMIT,
        tool_type: Union[Literal["webhook", "client"], str] = OMIT,
        arguments: Sequence[AgentWebhookArgumentParam] = OMIT,
        parameters: Optional[Mapping[str, Any]] = OMIT,
        parameter_mode: Optional[Union[Literal["legacy", "strict"], str]] = OMIT,
        method: Union[Literal["GET", "POST", "PUT", "PATCH", "DELETE"], str] = OMIT,
        url: str = OMIT,
        content_type: str = OMIT,
        body_template: str = OMIT,
        headers: Sequence[AgentWebhookHeaderParam] = OMIT,
        timeout_seconds: int = OMIT,
        error_handling: Union[Literal["passthrough", "hide"], str] = OMIT,
        mock_responses: Sequence[AgentWebhookMockResponseParam] = OMIT,
        expects_response: bool = OMIT,
        execution_mode: Union[
            Literal["blocking", "fire_and_forget", "background"], str
        ] = OMIT,
        pre_tool_speech: Optional[AgentToolPreToolSpeechParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTool:
        """
        Create a workspace tool. `tool_type: webhook` calls your HTTP endpoint during
        conversations; `tool_type: client` is executed by your own frontend through the
        SDK (no URL). Describe the call with `parameters` (a JSON Schema object, checked
        at call time under `parameter_mode: strict`) or the older `arguments` list
        (every argument a required string, unchecked). Attach it to agents via the agent
        config's `tools.tool_ids`. Credential headers (authorization_bearer /
        authorization_basic, and custom headers whose name looks like a credential, such
        as `X-Api-Key` or `X-Webhook-Token`) are write-only and read back as
        `has_secret`.

        Only what `body_template`, `url` and `headers` reference is sent to the
        endpoint. A non-GET tool with no `body_template` sends no body, so its
        parameters are lost unless the URL or headers use them; the response then lists
        them under `warnings` (as do Get Tool and Update Tool). The tool is still saved.

        Args:
            arguments: Older shape of `parameters`: each entry becomes a required
                string parameter. Mutually exclusive with `parameters` in one request.
                Reads return both, `arguments` being the string parameters of the
                schema.
            parameters: Call parameters as a JSON Schema object
                (draft 2020-12): `type: object` (filled in when omitted), `properties`,
                `required`. Standard meaning throughout: `required` means the key must
                be present, `type: ["string", "null"]` allows null, `minLength: 1` makes
                a string non-empty, `enum` and `pattern` constrain the value, `default`
                fills a key the model left out. Mutually exclusive with `arguments` in
                one request. A tool created with `parameters` starts in `parameter_mode:
                strict`.
            parameter_mode: Whether the agent runtime checks each call's arguments
                against `parameters` before running the tool. `legacy` (the default for
                tools created with `arguments`, and every tool from before this
                field existed): no check, the model's arguments run as sent. `strict`
                (the default for tools created with `parameters`): a call that does not
                satisfy the schema is refused and the model is told to ask the caller
                for the missing information, and the LLM provider's constrained decoding
                is turned on where the model supports it (OpenAI models and a custom
                OpenAI-compatible endpoint receive the tool with `strict: true`, Gemini
                on the platform's native channel runs validated function calling).
                Changing `parameters` never changes the mode, and the mode can be
                changed on its own.
            body_template: Request body sent for non-GET calls. `{{argument}}`,
                `{{system.*}}` and custom session variable placeholders are filled in at
                call time; a missing or null value becomes empty, except outside a JSON
                string, as described next. When the body's content type is JSON (the
                default `application/json`, any `+json` type, or a `Content-Type` header
                saying so), a placeholder inside a JSON string, such as `{"note":
                "{{note}}"}`, is JSON-escaped, so quotes, backslashes and newlines in
                the value keep the body valid JSON. A placeholder outside a string, such
                as `{"count": {{count}}}`, is inserted as is, so it can carry a number,
                boolean or object; when its value is missing or null it becomes `null`,
                as in `{"count": null}`, so an optional parameter the agent leaves out
                keeps the body valid JSON; a template that is only one placeholder sends
                no body then. Other content types are filled in as is. The body is only
                this template: parameters are not added on their own. With an empty
                template a non-GET call sends no body, and a parameter that `url` and
                `headers` do not reference either never reaches the endpoint.
            pre_tool_speech: What the caller hears as this tool starts, when the
                agent's own reply has not said anything yet. `auto` (the default for a
                new tool): the platform decides for each call whether a line is worth
                saying, and the model writes the line when one is said. `static`: the
                agent says `message` as written (required, one language). `off`: nothing
                (what a tool created before this field reads as). Applies to blocking
                webhook tools and to client tools with `expects_response: true`. It is
                stored but not used for other tools.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/tools",
            body={
                "name": name,
                "description": description,
                "tool_type": tool_type,
                "arguments": arguments,
                "parameters": parameters,
                "parameter_mode": parameter_mode,
                "method": method,
                "url": url,
                "content_type": content_type,
                "body_template": body_template,
                "headers": headers,
                "timeout_seconds": timeout_seconds,
                "error_handling": error_handling,
                "mock_responses": mock_responses,
                "expects_response": expects_response,
                "execution_mode": execution_mode,
                "pre_tool_speech": pre_tool_speech,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTool)

    def get(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTool:
        """
        Fetch one tool's full definition. Credential header values are never returned —
        each credential header (including a custom header whose name looks like a
        credential) reports `has_secret` instead.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/tools/{tool_id}",
            path_params={"tool_id": tool_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTool)

    def update(
        self,
        tool_id: str,
        *,
        name: Optional[str] = OMIT,
        description: Optional[str] = OMIT,
        arguments: Optional[Sequence[AgentWebhookArgumentParam]] = OMIT,
        parameters: Optional[Mapping[str, Any]] = OMIT,
        parameter_mode: Optional[Union[Literal["legacy", "strict"], str]] = OMIT,
        method: Optional[
            Union[Literal["GET", "POST", "PUT", "PATCH", "DELETE"], str]
        ] = OMIT,
        url: Optional[str] = OMIT,
        content_type: Optional[str] = OMIT,
        body_template: Optional[str] = OMIT,
        headers: Optional[Sequence[ToolHeaderInputParam]] = OMIT,
        timeout_seconds: Optional[int] = OMIT,
        error_handling: Optional[Union[Literal["passthrough", "hide"], str]] = OMIT,
        mock_responses: Optional[Sequence[AgentWebhookMockResponseParam]] = OMIT,
        expects_response: Optional[bool] = OMIT,
        execution_mode: Optional[
            Union[Literal["blocking", "fire_and_forget", "background"], str]
        ] = OMIT,
        pre_tool_speech: Optional[AgentToolPreToolSpeechParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTool:
        """
        Patch tool fields; omitted fields keep their value (null is rejected — send an
        empty string to clear a text field). `headers` replaces the header list
        wholesale, and a header left out is deleted. To change one header, take the
        `headers` that Get Tool returned, change that one and send the whole list back:
        write-only headers (credentials) come back with `value: null`, and sending that
        null keeps the stored value, matched by name (case-insensitive) and kind. To
        replace a credential give its new value; to clear it send an empty string.
        Sending null for a header with no stored value of that name and kind returns
        422, as does null on a header that is not write-only. Attached agents' drafts
        pick up the change immediately; published versions stay frozen until
        re-published, except for credential values: a new authorization_bearer /
        authorization_basic value reaches published versions at their next session, as
        long as the header keeps its name and kind. Calls already in progress keep the
        value they started with.

        Args:
            arguments: Older shape of `parameters`: each entry becomes a required
                string parameter. Mutually exclusive with `parameters` in one request.
                Reads return both, `arguments` being the string parameters of the
                schema.
            parameters: Call parameters as a JSON Schema object
                (draft 2020-12): `type: object` (filled in when omitted), `properties`,
                `required`. Standard meaning throughout: `required` means the key must
                be present, `type: ["string", "null"]` allows null, `minLength: 1` makes
                a string non-empty, `enum` and `pattern` constrain the value, `default`
                fills a key the model left out. Mutually exclusive with `arguments` in
                one request. A tool created with `parameters` starts in `parameter_mode:
                strict`.
            parameter_mode: Whether the agent runtime checks each call's arguments
                against `parameters` before running the tool. `legacy` (the default for
                tools created with `arguments`, and every tool from before this
                field existed): no check, the model's arguments run as sent. `strict`
                (the default for tools created with `parameters`): a call that does not
                satisfy the schema is refused and the model is told to ask the caller
                for the missing information, and the LLM provider's constrained decoding
                is turned on where the model supports it (OpenAI models and a custom
                OpenAI-compatible endpoint receive the tool with `strict: true`, Gemini
                on the platform's native channel runs validated function calling).
                Changing `parameters` never changes the mode, and the mode can be
                changed on its own.
            body_template: Request body sent for non-GET calls. `{{argument}}`,
                `{{system.*}}` and custom session variable placeholders are filled in at
                call time; a missing or null value becomes empty, except outside a JSON
                string, as described next. When the body's content type is JSON (the
                default `application/json`, any `+json` type, or a `Content-Type` header
                saying so), a placeholder inside a JSON string, such as `{"note":
                "{{note}}"}`, is JSON-escaped, so quotes, backslashes and newlines in
                the value keep the body valid JSON. A placeholder outside a string, such
                as `{"count": {{count}}}`, is inserted as is, so it can carry a number,
                boolean or object; when its value is missing or null it becomes `null`,
                as in `{"count": null}`, so an optional parameter the agent leaves out
                keeps the body valid JSON; a template that is only one placeholder sends
                no body then. Other content types are filled in as is. The body is only
                this template: parameters are not added on their own. With an empty
                template a non-GET call sends no body, and a parameter that `url` and
                `headers` do not reference either never reaches the endpoint.
            headers: Replaces the whole header list; a header left out is deleted.
                Send back what Get Tool returned, changed where you want: a write-only
                header read back with `value: null` keeps its stored value.
            pre_tool_speech: What the caller hears as this tool starts, when the
                agent's own reply has not said anything yet. `auto` (the default for a
                new tool): the platform decides for each call whether a line is worth
                saying, and the model writes the line when one is said. `static`: the
                agent says `message` as written (required, one language). `off`: nothing
                (what a tool created before this field reads as). Applies to blocking
                webhook tools and to client tools with `expects_response: true`. It is
                stored but not used for other tools.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "PATCH",
            "/v1/agent/tools/{tool_id}",
            path_params={"tool_id": tool_id},
            body={
                "name": name,
                "description": description,
                "arguments": arguments,
                "parameters": parameters,
                "parameter_mode": parameter_mode,
                "method": method,
                "url": url,
                "content_type": content_type,
                "body_template": body_template,
                "headers": headers,
                "timeout_seconds": timeout_seconds,
                "error_handling": error_handling,
                "mock_responses": mock_responses,
                "expects_response": expects_response,
                "execution_mode": execution_mode,
                "pre_tool_speech": pre_tool_speech,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTool)

    def delete(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a tool. Returns 409 while any agent's draft configuration still
        references it — check `GET /v1/agent/tools/{tool_id}/agents` and detach it via
        the agent config first, so a delete can never silently change agent behavior.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/tools/{tool_id}",
            path_params={"tool_id": tool_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def test(
        self,
        tool_id: str,
        *,
        arguments: Mapping[str, Any] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentToolTestResult:
        """
        Call a webhook tool's endpoint once, the way an agent would during
        a conversation: the stored method, URL, headers (credentials included), body
        template and request signing are applied to `arguments`, and the response comes
        back in the result. `{{name}}` placeholders in the URL are filled in from
        `arguments` too, with each value URI-encoded as in JavaScript's
        `encodeURIComponent`; a placeholder with no value becomes empty. The URL is
        checked again after that, so a host that is not allowed returns 400. **This is a
        real request to your endpoint and can have side effects**, such as creating a
        record.

        The body is optional; leaving it out is the same as sending `{}`. Unknown
        request fields return 422. Client tools have no server-side request and return
        400, as does a URL or host that is not allowed or a header that does not render
        to a valid value.

        A failure to reach your endpoint is not an HTTP error: the call returns 200 and
        `error` says what went wrong.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            arguments: Values for the tool's arguments, as the agent would supply
                them during a call. Omit for none.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/tools/{tool_id}/test",
            path_params={"tool_id": tool_id},
            body={"arguments": arguments},
            retry="never",
            timeout=330,
            request_options=request_options,
        )
        return parse(response, AgentToolTestResult)

    def delete_signing_secret(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentWebhookToolSigningStatus:
        """
        Stop signing this tool's requests and delete its secrets.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/tools/{tool_id}/signing-secret",
            path_params={"tool_id": tool_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentWebhookToolSigningStatus)

    def rotate_signing_secret(
        self,
        tool_id: str,
        *,
        secret: Optional[str] = OMIT,
        previous_secret_expires_in_seconds: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentToolSigningSecret:
        """
        Turn on request signing for a webhook tool, or replace its secret. The response
        returns the new secret once. The replaced secret keeps signing next to the new
        one for `previous_secret_expires_in_seconds` (default 24 hours), so you can
        deploy the new secret without dropping a request. Returns 409 while a previous
        secret is still active: revoke it first. The change reaches every agent using
        the tool at its next session, published versions included.

        Signed requests carry `X-Fish-Webhook-Signature: t=<unix>,v1=<hex>`, the same
        header and scheme as post-call webhooks. Each `v1` is the hex HMAC-SHA256 of
        `{t}.{body}` with one secret, where `body` is the exact request body (empty for
        GET). Check every `v1` entry: during a rotation window there are two, the new
        secret's first. Reject a request whose `t` is more than 5 minutes off your
        clock.

        Args:
            secret: The new signing secret. Omit it to have one generated (`whsec_`
                plus 256 random bits), which is the recommended way.
            previous_secret_expires_in_seconds: How long the replaced secret keeps
                signing next to the new one, as a second `v1`. Default 24 hours, at most
                7 days. 0 switches at once. Ignored when signing was off.
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/tools/{tool_id}/signing-secret/rotate",
            path_params={"tool_id": tool_id},
            body={
                "secret": secret,
                "previous_secret_expires_in_seconds": previous_secret_expires_in_seconds,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentToolSigningSecret)

    def delete_previous_signing_secret(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentWebhookToolSigningStatus:
        """
        End a rotation window now. Only the current secret signs from the next session
        on.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/tools/{tool_id}/signing-secret/previous",
            path_params={"tool_id": tool_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentWebhookToolSigningStatus)

    def list_agents(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[DependentAgent]:
        """
        Every agent whose draft configuration references this tool — the pre-flight
        check before a delete. Published versions keep executing their frozen tool
        snapshot, so only draft references block deletion.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/tools/{tool_id}/agents",
            items="agents",
            model=DependentAgent,
            path_params={"tool_id": tool_id},
            request_options=request_options,
        )


class AsyncAgentsToolsClient:
    """Asynchronous operations of ``client.agents.tools``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        search: str = OMIT,
        agent_id: str = OMIT,
        cursor: str = OMIT,
        page: int = OMIT,
        include_total: bool = OMIT,
        page_size: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentToolSummary]:
        """
        List your team's tools, newest first. Filter with `agent_id` to see one agent's
        attached tools. Paginate with `cursor` (follow `next_cursor` while `has_more` is
        true) or with `page` for offset pagination with a `total` count — the two are
        mutually exclusive.

        Args:
            search: Case-insensitive match on name.
            agent_id: Only tools attached to this agent's draft config.
            page: 1-based page number; mutually exclusive with cursor.
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/tools",
            items="tools",
            model=AgentToolSummary,
            query={
                "search": search,
                "agent_id": agent_id,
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
        description: str = OMIT,
        tool_type: Union[Literal["webhook", "client"], str] = OMIT,
        arguments: Sequence[AgentWebhookArgumentParam] = OMIT,
        parameters: Optional[Mapping[str, Any]] = OMIT,
        parameter_mode: Optional[Union[Literal["legacy", "strict"], str]] = OMIT,
        method: Union[Literal["GET", "POST", "PUT", "PATCH", "DELETE"], str] = OMIT,
        url: str = OMIT,
        content_type: str = OMIT,
        body_template: str = OMIT,
        headers: Sequence[AgentWebhookHeaderParam] = OMIT,
        timeout_seconds: int = OMIT,
        error_handling: Union[Literal["passthrough", "hide"], str] = OMIT,
        mock_responses: Sequence[AgentWebhookMockResponseParam] = OMIT,
        expects_response: bool = OMIT,
        execution_mode: Union[
            Literal["blocking", "fire_and_forget", "background"], str
        ] = OMIT,
        pre_tool_speech: Optional[AgentToolPreToolSpeechParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTool:
        """
        Create a workspace tool. `tool_type: webhook` calls your HTTP endpoint during
        conversations; `tool_type: client` is executed by your own frontend through the
        SDK (no URL). Describe the call with `parameters` (a JSON Schema object, checked
        at call time under `parameter_mode: strict`) or the older `arguments` list
        (every argument a required string, unchecked). Attach it to agents via the agent
        config's `tools.tool_ids`. Credential headers (authorization_bearer /
        authorization_basic, and custom headers whose name looks like a credential, such
        as `X-Api-Key` or `X-Webhook-Token`) are write-only and read back as
        `has_secret`.

        Only what `body_template`, `url` and `headers` reference is sent to the
        endpoint. A non-GET tool with no `body_template` sends no body, so its
        parameters are lost unless the URL or headers use them; the response then lists
        them under `warnings` (as do Get Tool and Update Tool). The tool is still saved.

        Args:
            arguments: Older shape of `parameters`: each entry becomes a required
                string parameter. Mutually exclusive with `parameters` in one request.
                Reads return both, `arguments` being the string parameters of the
                schema.
            parameters: Call parameters as a JSON Schema object
                (draft 2020-12): `type: object` (filled in when omitted), `properties`,
                `required`. Standard meaning throughout: `required` means the key must
                be present, `type: ["string", "null"]` allows null, `minLength: 1` makes
                a string non-empty, `enum` and `pattern` constrain the value, `default`
                fills a key the model left out. Mutually exclusive with `arguments` in
                one request. A tool created with `parameters` starts in `parameter_mode:
                strict`.
            parameter_mode: Whether the agent runtime checks each call's arguments
                against `parameters` before running the tool. `legacy` (the default for
                tools created with `arguments`, and every tool from before this
                field existed): no check, the model's arguments run as sent. `strict`
                (the default for tools created with `parameters`): a call that does not
                satisfy the schema is refused and the model is told to ask the caller
                for the missing information, and the LLM provider's constrained decoding
                is turned on where the model supports it (OpenAI models and a custom
                OpenAI-compatible endpoint receive the tool with `strict: true`, Gemini
                on the platform's native channel runs validated function calling).
                Changing `parameters` never changes the mode, and the mode can be
                changed on its own.
            body_template: Request body sent for non-GET calls. `{{argument}}`,
                `{{system.*}}` and custom session variable placeholders are filled in at
                call time; a missing or null value becomes empty, except outside a JSON
                string, as described next. When the body's content type is JSON (the
                default `application/json`, any `+json` type, or a `Content-Type` header
                saying so), a placeholder inside a JSON string, such as `{"note":
                "{{note}}"}`, is JSON-escaped, so quotes, backslashes and newlines in
                the value keep the body valid JSON. A placeholder outside a string, such
                as `{"count": {{count}}}`, is inserted as is, so it can carry a number,
                boolean or object; when its value is missing or null it becomes `null`,
                as in `{"count": null}`, so an optional parameter the agent leaves out
                keeps the body valid JSON; a template that is only one placeholder sends
                no body then. Other content types are filled in as is. The body is only
                this template: parameters are not added on their own. With an empty
                template a non-GET call sends no body, and a parameter that `url` and
                `headers` do not reference either never reaches the endpoint.
            pre_tool_speech: What the caller hears as this tool starts, when the
                agent's own reply has not said anything yet. `auto` (the default for a
                new tool): the platform decides for each call whether a line is worth
                saying, and the model writes the line when one is said. `static`: the
                agent says `message` as written (required, one language). `off`: nothing
                (what a tool created before this field reads as). Applies to blocking
                webhook tools and to client tools with `expects_response: true`. It is
                stored but not used for other tools.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/tools",
            body={
                "name": name,
                "description": description,
                "tool_type": tool_type,
                "arguments": arguments,
                "parameters": parameters,
                "parameter_mode": parameter_mode,
                "method": method,
                "url": url,
                "content_type": content_type,
                "body_template": body_template,
                "headers": headers,
                "timeout_seconds": timeout_seconds,
                "error_handling": error_handling,
                "mock_responses": mock_responses,
                "expects_response": expects_response,
                "execution_mode": execution_mode,
                "pre_tool_speech": pre_tool_speech,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTool)

    async def get(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTool:
        """
        Fetch one tool's full definition. Credential header values are never returned —
        each credential header (including a custom header whose name looks like a
        credential) reports `has_secret` instead.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/tools/{tool_id}",
            path_params={"tool_id": tool_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentTool)

    async def update(
        self,
        tool_id: str,
        *,
        name: Optional[str] = OMIT,
        description: Optional[str] = OMIT,
        arguments: Optional[Sequence[AgentWebhookArgumentParam]] = OMIT,
        parameters: Optional[Mapping[str, Any]] = OMIT,
        parameter_mode: Optional[Union[Literal["legacy", "strict"], str]] = OMIT,
        method: Optional[
            Union[Literal["GET", "POST", "PUT", "PATCH", "DELETE"], str]
        ] = OMIT,
        url: Optional[str] = OMIT,
        content_type: Optional[str] = OMIT,
        body_template: Optional[str] = OMIT,
        headers: Optional[Sequence[ToolHeaderInputParam]] = OMIT,
        timeout_seconds: Optional[int] = OMIT,
        error_handling: Optional[Union[Literal["passthrough", "hide"], str]] = OMIT,
        mock_responses: Optional[Sequence[AgentWebhookMockResponseParam]] = OMIT,
        expects_response: Optional[bool] = OMIT,
        execution_mode: Optional[
            Union[Literal["blocking", "fire_and_forget", "background"], str]
        ] = OMIT,
        pre_tool_speech: Optional[AgentToolPreToolSpeechParam] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentTool:
        """
        Patch tool fields; omitted fields keep their value (null is rejected — send an
        empty string to clear a text field). `headers` replaces the header list
        wholesale, and a header left out is deleted. To change one header, take the
        `headers` that Get Tool returned, change that one and send the whole list back:
        write-only headers (credentials) come back with `value: null`, and sending that
        null keeps the stored value, matched by name (case-insensitive) and kind. To
        replace a credential give its new value; to clear it send an empty string.
        Sending null for a header with no stored value of that name and kind returns
        422, as does null on a header that is not write-only. Attached agents' drafts
        pick up the change immediately; published versions stay frozen until
        re-published, except for credential values: a new authorization_bearer /
        authorization_basic value reaches published versions at their next session, as
        long as the header keeps its name and kind. Calls already in progress keep the
        value they started with.

        Args:
            arguments: Older shape of `parameters`: each entry becomes a required
                string parameter. Mutually exclusive with `parameters` in one request.
                Reads return both, `arguments` being the string parameters of the
                schema.
            parameters: Call parameters as a JSON Schema object
                (draft 2020-12): `type: object` (filled in when omitted), `properties`,
                `required`. Standard meaning throughout: `required` means the key must
                be present, `type: ["string", "null"]` allows null, `minLength: 1` makes
                a string non-empty, `enum` and `pattern` constrain the value, `default`
                fills a key the model left out. Mutually exclusive with `arguments` in
                one request. A tool created with `parameters` starts in `parameter_mode:
                strict`.
            parameter_mode: Whether the agent runtime checks each call's arguments
                against `parameters` before running the tool. `legacy` (the default for
                tools created with `arguments`, and every tool from before this
                field existed): no check, the model's arguments run as sent. `strict`
                (the default for tools created with `parameters`): a call that does not
                satisfy the schema is refused and the model is told to ask the caller
                for the missing information, and the LLM provider's constrained decoding
                is turned on where the model supports it (OpenAI models and a custom
                OpenAI-compatible endpoint receive the tool with `strict: true`, Gemini
                on the platform's native channel runs validated function calling).
                Changing `parameters` never changes the mode, and the mode can be
                changed on its own.
            body_template: Request body sent for non-GET calls. `{{argument}}`,
                `{{system.*}}` and custom session variable placeholders are filled in at
                call time; a missing or null value becomes empty, except outside a JSON
                string, as described next. When the body's content type is JSON (the
                default `application/json`, any `+json` type, or a `Content-Type` header
                saying so), a placeholder inside a JSON string, such as `{"note":
                "{{note}}"}`, is JSON-escaped, so quotes, backslashes and newlines in
                the value keep the body valid JSON. A placeholder outside a string, such
                as `{"count": {{count}}}`, is inserted as is, so it can carry a number,
                boolean or object; when its value is missing or null it becomes `null`,
                as in `{"count": null}`, so an optional parameter the agent leaves out
                keeps the body valid JSON; a template that is only one placeholder sends
                no body then. Other content types are filled in as is. The body is only
                this template: parameters are not added on their own. With an empty
                template a non-GET call sends no body, and a parameter that `url` and
                `headers` do not reference either never reaches the endpoint.
            headers: Replaces the whole header list; a header left out is deleted.
                Send back what Get Tool returned, changed where you want: a write-only
                header read back with `value: null` keeps its stored value.
            pre_tool_speech: What the caller hears as this tool starts, when the
                agent's own reply has not said anything yet. `auto` (the default for a
                new tool): the platform decides for each call whether a line is worth
                saying, and the model writes the line when one is said. `static`: the
                agent says `message` as written (required, one language). `off`: nothing
                (what a tool created before this field reads as). Applies to blocking
                webhook tools and to client tools with `expects_response: true`. It is
                stored but not used for other tools.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "PATCH",
            "/v1/agent/tools/{tool_id}",
            path_params={"tool_id": tool_id},
            body={
                "name": name,
                "description": description,
                "arguments": arguments,
                "parameters": parameters,
                "parameter_mode": parameter_mode,
                "method": method,
                "url": url,
                "content_type": content_type,
                "body_template": body_template,
                "headers": headers,
                "timeout_seconds": timeout_seconds,
                "error_handling": error_handling,
                "mock_responses": mock_responses,
                "expects_response": expects_response,
                "execution_mode": execution_mode,
                "pre_tool_speech": pre_tool_speech,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentTool)

    async def delete(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Delete a tool. Returns 409 while any agent's draft configuration still
        references it — check `GET /v1/agent/tools/{tool_id}/agents` and detach it via
        the agent config first, so a delete can never silently change agent behavior.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/tools/{tool_id}",
            path_params={"tool_id": tool_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def test(
        self,
        tool_id: str,
        *,
        arguments: Mapping[str, Any] = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentToolTestResult:
        """
        Call a webhook tool's endpoint once, the way an agent would during
        a conversation: the stored method, URL, headers (credentials included), body
        template and request signing are applied to `arguments`, and the response comes
        back in the result. `{{name}}` placeholders in the URL are filled in from
        `arguments` too, with each value URI-encoded as in JavaScript's
        `encodeURIComponent`; a placeholder with no value becomes empty. The URL is
        checked again after that, so a host that is not allowed returns 400. **This is a
        real request to your endpoint and can have side effects**, such as creating a
        record.

        The body is optional; leaving it out is the same as sending `{}`. Unknown
        request fields return 422. Client tools have no server-side request and return
        400, as does a URL or host that is not allowed or a header that does not render
        to a valid value.

        A failure to reach your endpoint is not an HTTP error: the call returns 200 and
        `error` says what went wrong.

        Each team can make 30 of these calls per minute; the 31st within the same minute
        returns 429 and the count starts again the next minute.

        Args:
            arguments: Values for the tool's arguments, as the agent would supply
                them during a call. Omit for none.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/tools/{tool_id}/test",
            path_params={"tool_id": tool_id},
            body={"arguments": arguments},
            retry="never",
            timeout=330,
            request_options=request_options,
        )
        return parse(response, AgentToolTestResult)

    async def delete_signing_secret(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentWebhookToolSigningStatus:
        """
        Stop signing this tool's requests and delete its secrets.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/tools/{tool_id}/signing-secret",
            path_params={"tool_id": tool_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentWebhookToolSigningStatus)

    async def rotate_signing_secret(
        self,
        tool_id: str,
        *,
        secret: Optional[str] = OMIT,
        previous_secret_expires_in_seconds: int = OMIT,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentToolSigningSecret:
        """
        Turn on request signing for a webhook tool, or replace its secret. The response
        returns the new secret once. The replaced secret keeps signing next to the new
        one for `previous_secret_expires_in_seconds` (default 24 hours), so you can
        deploy the new secret without dropping a request. Returns 409 while a previous
        secret is still active: revoke it first. The change reaches every agent using
        the tool at its next session, published versions included.

        Signed requests carry `X-Fish-Webhook-Signature: t=<unix>,v1=<hex>`, the same
        header and scheme as post-call webhooks. Each `v1` is the hex HMAC-SHA256 of
        `{t}.{body}` with one secret, where `body` is the exact request body (empty for
        GET). Check every `v1` entry: during a rotation window there are two, the new
        secret's first. Reject a request whose `t` is more than 5 minutes off your
        clock.

        Args:
            secret: The new signing secret. Omit it to have one generated (`whsec_`
                plus 256 random bits), which is the recommended way.
            previous_secret_expires_in_seconds: How long the replaced secret keeps
                signing next to the new one, as a second `v1`. Default 24 hours, at most
                7 days. 0 switches at once. Ignored when signing was off.
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/tools/{tool_id}/signing-secret/rotate",
            path_params={"tool_id": tool_id},
            body={
                "secret": secret,
                "previous_secret_expires_in_seconds": previous_secret_expires_in_seconds,
            },
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentToolSigningSecret)

    async def delete_previous_signing_secret(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentWebhookToolSigningStatus:
        """
        End a rotation window now. Only the current secret signs from the next session
        on.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/tools/{tool_id}/signing-secret/previous",
            path_params={"tool_id": tool_id},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentWebhookToolSigningStatus)

    def list_agents(
        self,
        tool_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[DependentAgent]:
        """
        Every agent whose draft configuration references this tool — the pre-flight
        check before a delete. Published versions keep executing their frozen tool
        snapshot, so only draft references block deletion.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/tools/{tool_id}/agents",
            items="agents",
            model=DependentAgent,
            path_params={"tool_id": tool_id},
            request_options=request_options,
        )
