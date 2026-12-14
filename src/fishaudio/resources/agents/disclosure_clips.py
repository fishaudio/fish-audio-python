# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.disclosure_clips``."""

from typing import Optional

from fishaudio.core import (
    AsyncClientWrapper,
    AsyncPager,
    ClientWrapper,
    FileInput,
    Page,
    RequestOptions,
    no_content,
    parse,
)
from fishaudio.types.agents import AgentDisclosureClip


class AgentsDisclosureClipsClient:
    """Synchronous operations of ``client.agents.disclosure_clips``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentDisclosureClip]:
        """
        List your team's uploaded disclosure clips, newest first. Select one with
        `prompt.disclosure.audio_asset_id` (mode `audio`) on an agent's config.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/disclosure-clips",
            items="disclosure_clips",
            model=AgentDisclosureClip,
            request_options=request_options,
        )

    def create(
        self,
        *,
        file: FileInput,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentDisclosureClip:
        """
        Upload a recording of your disclosure as an mp3/wav/ogg/m4a clip, up to 10 MB
        and 90 seconds. Send `multipart/form-data` with the file in `file`. The returned
        id is what `prompt.disclosure.audio_asset_id` names.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/disclosure-clips",
            form={},
            files={"file": file},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentDisclosureClip)

    def delete(
        self,
        asset_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Deletes the clip. An agent still naming it in `prompt.disclosure.audio_asset_id`
        says the disclosure's `text` in its own voice from its next session on, rather
        than failing the call.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/disclosure-clips/{asset_id}",
            path_params={"asset_id": asset_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncAgentsDisclosureClipsClient:
    """Asynchronous operations of ``client.agents.disclosure_clips``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentDisclosureClip]:
        """
        List your team's uploaded disclosure clips, newest first. Select one with
        `prompt.disclosure.audio_asset_id` (mode `audio`) on an agent's config.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/disclosure-clips",
            items="disclosure_clips",
            model=AgentDisclosureClip,
            request_options=request_options,
        )

    async def create(
        self,
        *,
        file: FileInput,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentDisclosureClip:
        """
        Upload a recording of your disclosure as an mp3/wav/ogg/m4a clip, up to 10 MB
        and 90 seconds. Send `multipart/form-data` with the file in `file`. The returned
        id is what `prompt.disclosure.audio_asset_id` names.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/disclosure-clips",
            form={},
            files={"file": file},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentDisclosureClip)

    async def delete(
        self,
        asset_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Deletes the clip. An agent still naming it in `prompt.disclosure.audio_asset_id`
        says the disclosure's `text` in its own voice from its next session on, rather
        than failing the call.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/disclosure-clips/{asset_id}",
            path_params={"asset_id": asset_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
