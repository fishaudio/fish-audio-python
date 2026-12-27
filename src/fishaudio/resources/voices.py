"""Voice management namespace client."""

import builtins
from typing import Optional, Union

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptionsLike,
)
from fishaudio.core.models import json_object, no_content
from fishaudio.types import PaginatedResponse, Visibility, Voice


def _filter_none(d: dict) -> dict:
    """Remove None and OMIT values from dictionary."""
    return {k: v for k, v in d.items() if v is not None and v is not OMIT}


_VOICE_PATH = "/model/{voice_id}"


def _default_sort(
    title: Optional[str], self_only: bool, author_id: Optional[str]
) -> str:
    # A title search of the public library also matches descriptions and tags.
    # Sorted by use, the most used voices come first, however weakly they match.
    # The API does not rank a search of one's own or one author's voices.
    if title and not self_only and not author_id:
        return "score"
    return "task_count"


class VoicesClient:
    """Synchronous voice management operations."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def list(
        self,
        *,
        page_size: int = 10,
        page_number: int = 1,
        title: Optional[str] = OMIT,
        tags: Optional[Union[builtins.list[str], str]] = OMIT,
        self_only: bool = False,
        author_id: Optional[str] = OMIT,
        language: Optional[Union[builtins.list[str], str]] = OMIT,
        title_language: Optional[Union[builtins.list[str], str]] = OMIT,
        sort_by: Optional[str] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> PaginatedResponse[Voice]:
        """
        List available voices/models.

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            page_size: Number of results per page
            page_number: Page number (1-indexed)
            title: Search term, matched against title, description and tags
                (with ``self_only``, the title only)
            tags: Filter by tags (single tag or list)
            self_only: Only return user's own voices
            author_id: Filter by author ID
            language: Filter by language(s)
            title_language: Filter by title language(s)
            sort_by: "score" (best match first in a title search of the public
                library, which then gives at most 200 matches), "task_count" (most
                used first) or "created_at" (newest first). Default: "score" when
                ``title`` is given without ``self_only`` or ``author_id``, else
                "task_count"
            request_options: Request-level overrides

        Returns:
            One page of voices, with the paging fields of the response. Read
            ``total`` as a count only when ``total_is_exact`` is True; request
            the next page while ``has_more`` is True

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")

            # List your own voices, one page at a time
            page_number = 1
            while True:
                voices = client.voices.list(
                    self_only=True, page_size=20, page_number=page_number
                )
                for voice in voices.items:
                    print(f"{voice.title}: {voice.id}")
                if not voices.has_more:
                    break
                page_number += 1

            # total is a count only when total_is_exact is True
            if voices.total_is_exact:
                print(f"{voices.total} voices")

            # Search by title, best match first
            narrators = client.voices.list(title="narrator")

            # Filter by tags
            tagged = client.voices.list(tags=["male", "english"])
            ```
        """
        # Build query parameters
        params = _filter_none(
            {
                "page_size": page_size,
                "page_number": page_number,
                "title": title,
                "tag": tags,
                "self": self_only,
                "author_id": author_id,
                "language": language,
                "title_language": title_language,
                "sort_by": (
                    _default_sort(title, self_only, author_id)
                    if sort_by is OMIT
                    else sort_by
                ),
            }
        )

        # Make request
        response = self._client.send(
            "GET",
            "/model",
            query=params,
            retry="read",
            request_options=request_options,
        )

        # Parse and return
        return PaginatedResponse[Voice].model_validate(json_object(response))

    def get(
        self,
        voice_id: str,
        *,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Voice:
        """
        Get voice by ID.

        Sent again after a lost connection, 408, 429 or 5xx, at most
        ``request_options.max_retries`` times (2 by default).

        Args:
            voice_id: Voice model ID
            request_options: Request-level overrides

        Returns:
            Voice model details

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")
            voice = client.voices.get("voice_id_here")
            print(voice.title, voice.description)
            ```
        """
        response = self._client.send(
            "GET",
            _VOICE_PATH,
            path_params={"voice_id": voice_id},
            retry="read",
            request_options=request_options,
        )
        return Voice.model_validate(json_object(response))

    def create(
        self,
        *,
        title: str,
        voices: builtins.list[bytes],
        description: Optional[str] = OMIT,
        texts: Optional[builtins.list[str]] = OMIT,
        tags: Optional[builtins.list[str]] = OMIT,
        cover_image: Optional[bytes] = OMIT,
        visibility: Visibility = "private",
        train_mode: str = "fast",
        enhance_audio_quality: bool = True,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Voice:
        """
        Create/clone a new voice.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        When the connection breaks or times out after the request may
        have reached the API, the ``APIConnectionError`` message ends
        with "The API may have created the voice: list your voices
        before you create it again, or you may get two."

        Args:
            title: Voice model name
            voices: List of audio file bytes for training
            description: Voice description
            texts: Transcripts for voice samples
            tags: Tags for categorization
            cover_image: Cover image bytes
            visibility: "private" (default) or "unlist" (anyone with the
                link). The API does not publish voices: "public" is stored
                as "private", and a voice created here cannot be made
                public later. To publish one, create it in the Fish Audio
                web app.
            train_mode: Training mode (currently only "fast" supported)
            enhance_audio_quality: Whether to enhance audio quality
            request_options: Request-level overrides

        Returns:
            Created voice model

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")

            with open("voice1.wav", "rb") as f1, open("voice2.wav", "rb") as f2:
                voice = client.voices.create(
                    title="My Voice",
                    voices=[f1.read(), f2.read()],
                    description="Custom voice clone",
                    tags=["custom", "english"]
                )
            print(f"Created: {voice.id}")
            ```
        """
        # Build form data
        data = _filter_none(
            {
                "title": title,
                "description": description,
                "visibility": visibility,
                "type": "tts",
                "train_mode": train_mode,
                "texts": texts or [],
                "tags": tags or [],
                "enhance_audio_quality": enhance_audio_quality,
            }
        )

        # Build files
        files = [("voices", voice) for voice in voices]
        if cover_image is not OMIT and cover_image is not None:
            files.append(("cover_image", cover_image))

        # Make request
        response = self._client.send(
            "POST",
            "/model",
            form=data,
            parts=files,
            retry="never",
            request_options=request_options,
        )

        return Voice.model_validate(json_object(response))

    def update(
        self,
        voice_id: str,
        *,
        title: Optional[str] = OMIT,
        description: Optional[str] = OMIT,
        cover_image: Optional[bytes] = OMIT,
        visibility: Optional[Visibility] = OMIT,
        tags: Optional[builtins.list[str]] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> None:
        """
        Update voice metadata.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        When the connection breaks or times out after the request may
        have reached the API, the ``APIConnectionError`` message ends
        with "The API may have applied the change; sending it again is
        safe."

        Args:
            voice_id: Voice model ID
            title: New title
            description: New description
            cover_image: New cover image bytes
            visibility: "private" or "unlist". The API refuses to make a
                voice "public", with a 400: create and publish it in the
                Fish Audio web app.
            tags: New tags
            request_options: Request-level overrides

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")
            client.voices.update(
                "voice_id_here",
                title="Updated Title",
                visibility="unlist"
            )
            ```
        """
        # Build form data
        data = _filter_none(
            {
                "title": title,
                "description": description,
                "visibility": visibility,
                "tags": tags,
            }
        )

        # Build files if needed
        files = []
        if cover_image is not OMIT and cover_image is not None:
            files.append(("cover_image", cover_image))

        # Make request
        response = self._client.send(
            "PATCH",
            _VOICE_PATH,
            path_params={"voice_id": voice_id},
            form=data,
            # Without a cover image the form is sent urlencoded.
            parts=files if files else None,
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    def delete(
        self,
        voice_id: str,
        *,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> None:
        """
        Delete a voice.

        The SDK never sends it again itself, also not after a lost connection,
        408, 429 or 5xx, whatever ``request_options.max_retries`` says: the API
        may have processed it. An ``httpx_client`` of your own that follows
        redirects, runs an auth flow or has a transport that retries can still
        send it again below the SDK.

        When the connection breaks or times out after the request may
        have reached the API, the ``APIConnectionError`` message ends
        with "It may already be deleted; sending it again is safe, and
        returns 404 if it was."

        Args:
            voice_id: Voice model ID
            request_options: Request-level overrides

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")
            client.voices.delete("voice_id_here")
            ```
        """
        response = self._client.send(
            "DELETE",
            _VOICE_PATH,
            path_params={"voice_id": voice_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)


class AsyncVoicesClient:
    """Asynchronous voice management operations."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def list(
        self,
        *,
        page_size: int = 10,
        page_number: int = 1,
        title: Optional[str] = OMIT,
        tags: Optional[Union[builtins.list[str], str]] = OMIT,
        self_only: bool = False,
        author_id: Optional[str] = OMIT,
        language: Optional[Union[builtins.list[str], str]] = OMIT,
        title_language: Optional[Union[builtins.list[str], str]] = OMIT,
        sort_by: Optional[str] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> PaginatedResponse[Voice]:
        """List available voices/models (async). See sync version for details."""
        params = _filter_none(
            {
                "page_size": page_size,
                "page_number": page_number,
                "title": title,
                "tag": tags,
                "self": self_only,
                "author_id": author_id,
                "language": language,
                "title_language": title_language,
                "sort_by": (
                    _default_sort(title, self_only, author_id)
                    if sort_by is OMIT
                    else sort_by
                ),
            }
        )

        response = await self._client.send(
            "GET",
            "/model",
            query=params,
            retry="read",
            request_options=request_options,
        )

        return PaginatedResponse[Voice].model_validate(json_object(response))

    async def get(
        self,
        voice_id: str,
        *,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Voice:
        """Get voice by ID (async). See sync version for details."""
        response = await self._client.send(
            "GET",
            _VOICE_PATH,
            path_params={"voice_id": voice_id},
            retry="read",
            request_options=request_options,
        )
        return Voice.model_validate(json_object(response))

    async def create(
        self,
        *,
        title: str,
        voices: builtins.list[bytes],
        description: Optional[str] = OMIT,
        texts: Optional[builtins.list[str]] = OMIT,
        tags: Optional[builtins.list[str]] = OMIT,
        cover_image: Optional[bytes] = OMIT,
        visibility: Visibility = "private",
        train_mode: str = "fast",
        enhance_audio_quality: bool = True,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> Voice:
        """Create/clone a new voice (async). See sync version for details."""
        data = _filter_none(
            {
                "title": title,
                "description": description,
                "visibility": visibility,
                "type": "tts",
                "train_mode": train_mode,
                "texts": texts or [],
                "tags": tags or [],
                "enhance_audio_quality": enhance_audio_quality,
            }
        )

        files = [("voices", voice) for voice in voices]
        if cover_image is not OMIT and cover_image is not None:
            files.append(("cover_image", cover_image))

        response = await self._client.send(
            "POST",
            "/model",
            form=data,
            parts=files,
            retry="never",
            request_options=request_options,
        )

        return Voice.model_validate(json_object(response))

    async def update(
        self,
        voice_id: str,
        *,
        title: Optional[str] = OMIT,
        description: Optional[str] = OMIT,
        cover_image: Optional[bytes] = OMIT,
        visibility: Optional[Visibility] = OMIT,
        tags: Optional[builtins.list[str]] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> None:
        """Update voice metadata (async). See sync version for details."""
        data = _filter_none(
            {
                "title": title,
                "description": description,
                "visibility": visibility,
                "tags": tags,
            }
        )

        files = []
        if cover_image is not OMIT and cover_image is not None:
            files.append(("cover_image", cover_image))

        response = await self._client.send(
            "PATCH",
            _VOICE_PATH,
            path_params={"voice_id": voice_id},
            form=data,
            # Without a cover image the form is sent urlencoded.
            parts=files if files else None,
            retry="never",
            request_options=request_options,
        )
        no_content(response)

    async def delete(
        self,
        voice_id: str,
        *,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> None:
        """Delete a voice (async). See sync version for details."""
        response = await self._client.send(
            "DELETE",
            _VOICE_PATH,
            path_params={"voice_id": voice_id},
            retry="never",
            request_options=request_options,
        )
        no_content(response)
