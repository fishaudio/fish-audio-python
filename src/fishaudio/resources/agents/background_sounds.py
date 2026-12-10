# Generated from the Fish Audio API reference. Do not edit: the next run overwrites it.
"""``client.agents.background_sounds``."""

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
from fishaudio.types.agents import AgentBackgroundSound, AgentBackgroundSoundPreview


class AgentsBackgroundSoundsClient:
    """Synchronous operations of ``client.agents.background_sounds``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> Page[AgentBackgroundSound]:
        """
        List your team's uploaded background-ambience clips, newest first. Select one
        with `voice.background_sound.custom_asset_id` (preset `custom`) on an agent's
        config.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/background-sounds",
            items="background_sounds",
            model=AgentBackgroundSound,
            request_options=request_options,
        )

    def create(
        self,
        *,
        file: FileInput,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentBackgroundSound:
        """
        Upload an mp3/wav/ogg/m4a clip, up to 10 MB and 300 seconds. Send
        `multipart/form-data` with the file in `file`. The returned id is what
        `voice.background_sound.custom_asset_id` names.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "POST",
            "/v1/agent/background-sounds",
            form={},
            files={"file": file},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentBackgroundSound)

    def delete(
        self,
        asset_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Deletes the clip. An agent still naming it in
        `voice.background_sound.custom_asset_id` falls back to silence for that ambience
        at its next session rather than failing the call.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "DELETE",
            "/v1/agent/background-sounds/{asset_id}",
            path_params={"asset_id": asset_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def get_preview(
        self,
        asset_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentBackgroundSoundPreview:
        """
        Get a short-lived URL to play or download an uploaded clip. The URL points to
        the audio as it plays in calls: transcoded to mono Ogg/Opus and
        loudness-normalized, not your original upload. It works until `expires_at`,
        unless the clip is deleted first; after `expires_at`, call this again for a
        fresh one. Treat the URL as a secret and keep it out of logs.

        Args:
            request_options: Request-level overrides
        """
        response = self._client.send(
            "GET",
            "/v1/agent/background-sounds/{asset_id}/preview",
            path_params={"asset_id": asset_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentBackgroundSoundPreview)


class AsyncAgentsBackgroundSoundsClient:
    """Asynchronous operations of ``client.agents.background_sounds``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AsyncPager[AgentBackgroundSound]:
        """
        List your team's uploaded background-ambience clips, newest first. Select one
        with `voice.background_sound.custom_asset_id` (preset `custom`) on an agent's
        config.

        Args:
            request_options: Request-level overrides
        """
        return self._client.send_list(
            "/v1/agent/background-sounds",
            items="background_sounds",
            model=AgentBackgroundSound,
            request_options=request_options,
        )

    async def create(
        self,
        *,
        file: FileInput,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentBackgroundSound:
        """
        Upload an mp3/wav/ogg/m4a clip, up to 10 MB and 300 seconds. Send
        `multipart/form-data` with the file in `file`. The returned id is what
        `voice.background_sound.custom_asset_id` names.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "POST",
            "/v1/agent/background-sounds",
            form={},
            files={"file": file},
            retry="never",
            request_options=request_options,
        )
        return parse(response, AgentBackgroundSound)

    async def delete(
        self,
        asset_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> None:
        """
        Deletes the clip. An agent still naming it in
        `voice.background_sound.custom_asset_id` falls back to silence for that ambience
        at its next session rather than failing the call.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "DELETE",
            "/v1/agent/background-sounds/{asset_id}",
            path_params={"asset_id": asset_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def get_preview(
        self,
        asset_id: str,
        *,
        request_options: Optional[RequestOptions] = None,
    ) -> AgentBackgroundSoundPreview:
        """
        Get a short-lived URL to play or download an uploaded clip. The URL points to
        the audio as it plays in calls: transcoded to mono Ogg/Opus and
        loudness-normalized, not your original upload. It works until `expires_at`,
        unless the clip is deleted first; after `expires_at`, call this again for a
        fresh one. Treat the URL as a secret and keep it out of logs.

        Args:
            request_options: Request-level overrides
        """
        response = await self._client.send(
            "GET",
            "/v1/agent/background-sounds/{asset_id}/preview",
            path_params={"asset_id": asset_id},
            retry="read",
            request_options=request_options,
        )
        return parse(response, AgentBackgroundSoundPreview)
