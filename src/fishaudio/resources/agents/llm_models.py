# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.llm_models``."""

from typing import Optional

from fishaudio.core import (
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    Page,
    RequestOptions,
)
from fishaudio.types.agents import LLMModel


class AgentsLlmModelsClient:
    """Synchronous operations of ``client.agents.llm_models``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[LLMModel]:
        """
        List the LLMs your team can set as `llm.model` on an agent's config, each with
        its token rates and a reference latency. The rates are set by the LLM providers
        and change when a provider changes its pricing. The response carries the rates
        in force now.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/llm-models",
            items="llm_models",
            model=LLMModel,
            request_options=request_options,
        )


class AsyncAgentsLlmModelsClient:
    """Asynchronous operations of ``client.agents.llm_models``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[LLMModel]:
        """
        List the LLMs your team can set as `llm.model` on an agent's config, each with
        its token rates and a reference latency. The rates are set by the LLM providers
        and change when a provider changes its pricing. The response carries the rates
        in force now.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/llm-models",
            items="llm_models",
            model=LLMModel,
            request_options=request_options,
        )
