"""``client.auth``: tokens for clients that must not hold an API key."""

from collections.abc import Mapping, Sequence
from typing import Any, Optional, Union

import httpx

from fishaudio.core import (
    OMIT,
    AsyncClientWrapper,
    ClientWrapper,
    RequestOptionsLike,
)
from fishaudio.core.models import _endpoint
from fishaudio.exceptions import APIError
from fishaudio.types.auth import EphemeralToken
from fishaudio.types.shared import _set_response_headers


def _minted(response: httpx.Response) -> Union[EphemeralToken, APIError]:
    """The token the API minted, or for a success without a usable token the
    ``APIError`` a body that is not a JSON object gets elsewhere, but without
    the body: it may hold the token. The caller raises it after dropping the
    response, so that no frame of the traceback holds the body (error
    reporters such as Sentry record the local variables of each frame)."""
    try:
        data: Optional[Any] = response.json()
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        problem = "a body that is not a JSON object"
    elif not isinstance(data.get("token"), str) or not data["token"]:
        problem = 'no "token"'
    else:
        # Both errors would hold the body, as the frame does: a ValidationError
        # (a key with a lone surrogate) and nesting too deep.
        problem = ""
        try:
            token: Optional[EphemeralToken] = EphemeralToken.model_validate(data)
        except RecursionError:
            token, problem = None, "a body nested too deeply"
        except ValueError:  # pydantic's ValidationError
            token, problem = None, "a body the token type refuses"
        if token is not None:
            _set_response_headers(token, response.headers)
            return token
    return APIError(
        response.status_code,
        f"{_endpoint(response)} answered {response.status_code} with {problem}.",
        None,
        response.headers,
    )


def _strings(name: str, value: Sequence[str], example: str) -> list[str]:
    """A list of strings, refused as asr.transcribe refuses its keyterms.

    list() would turn a string into one entry per character and a dict into
    its keys, so {"stt:write": True, "tts:write": False} would grant both. The
    message leaves the value out: an origin can carry a secret in its query.
    """
    if isinstance(value, (str, bytes, Mapping)) or not isinstance(value, Sequence):
        given = type(value).__name__
    else:
        given = next(
            (
                f"a {type(value).__name__} holding {type(item).__name__}"
                for item in value
                if not isinstance(item, str)
            ),
            "",
        )
    if given:
        raise TypeError(
            f"{name} takes a list of strings, for example [{example!r}], not {given}"
        )
    return list(value)


class AuthTokensClient:
    """Synchronous operations of ``client.auth.tokens``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self._client = client_wrapper

    def create(
        self,
        *,
        scopes: Sequence[str],
        ttl_seconds: int = OMIT,
        max_session_duration_seconds: int = OMIT,
        allowed_origins: Optional[Sequence[str]] = OMIT,
        end_user_id: Optional[str] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> EphemeralToken:
        """
        Mint a one-time ``ek-fish-`` token for a browser, mobile or desktop
        client, so it connects to Fish Audio without your API key.

        Call it on your server, with a Scoped API key that has ``tokens:mint``
        and every scope in ``scopes``; a Classic key gets
        ``PermissionDeniedError`` (403, ``classic_key_cannot_mint``). Each token
        works for one request or one WebSocket connection. The SDK never
        sends it again.

        Args:
            scopes: What the token may do: ``tts:write``, ``stt:write``,
                ``voice_design:write``, ``realtime:write`` or ``agents:session``
            ttl_seconds: Seconds the token can wait to be used, 30 to 900.
                The API's default is 900
            max_session_duration_seconds: Seconds a WebSocket session on the
                token can last, 60 to 14400. The API's default is 3600
            allowed_origins: Browser origins the token works from, such as
                ``https://app.example.com``. Leave it out for a client that
                sends no ``Origin`` header, such as a mobile app
            end_user_id: Your identifier for the end user, for audit
            request_options: Request-level overrides

        Returns:
            The token, with ``headers`` of the response

        Example:
            ```python
            from fishaudio import FishAudio

            client = FishAudio(api_key="...")  # a Scoped key with tokens:mint
            minted = client.auth.tokens.create(
                scopes=["stt:write"],
                ttl_seconds=120,
                allowed_origins=["https://app.example.com"],
            )
            # Hand minted.token to the browser.
            ```
        """
        response = self._client.send(
            "POST",
            "/v1/auth/tokens",
            body={
                "scopes": _strings("scopes", scopes, "stt:write"),
                "ttl_seconds": ttl_seconds,
                "max_session_duration_seconds": max_session_duration_seconds,
                "allowed_origins": (
                    allowed_origins
                    if allowed_origins is OMIT or allowed_origins is None
                    else _strings(
                        "allowed_origins", allowed_origins, "https://app.example.com"
                    )
                ),
                "end_user_id": end_user_id,
            },
            retry="never",
            request_options=request_options,
        )
        minted = _minted(response)
        del response
        if isinstance(minted, APIError):
            raise minted
        return minted


class AsyncAuthTokensClient:
    """Asynchronous operations of ``client.auth.tokens``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self._client = client_wrapper

    async def create(
        self,
        *,
        scopes: Sequence[str],
        ttl_seconds: int = OMIT,
        max_session_duration_seconds: int = OMIT,
        allowed_origins: Optional[Sequence[str]] = OMIT,
        end_user_id: Optional[str] = OMIT,
        request_options: Optional[RequestOptionsLike] = None,
    ) -> EphemeralToken:
        """
        Mint a one-time ``ek-fish-`` token for a browser, mobile or desktop
        client, so it connects to Fish Audio without your API key (async).

        Call it on your server, with a Scoped API key that has ``tokens:mint``
        and every scope in ``scopes``; a Classic key gets
        ``PermissionDeniedError`` (403, ``classic_key_cannot_mint``). Each token
        works for one request or one WebSocket connection. The SDK never
        sends it again.

        Args:
            scopes: What the token may do: ``tts:write``, ``stt:write``,
                ``voice_design:write``, ``realtime:write`` or ``agents:session``
            ttl_seconds: Seconds the token can wait to be used, 30 to 900.
                The API's default is 900
            max_session_duration_seconds: Seconds a WebSocket session on the
                token can last, 60 to 14400. The API's default is 3600
            allowed_origins: Browser origins the token works from, such as
                ``https://app.example.com``. Leave it out for a client that
                sends no ``Origin`` header, such as a mobile app
            end_user_id: Your identifier for the end user, for audit
            request_options: Request-level overrides

        Returns:
            The token, with ``headers`` of the response

        Example:
            ```python
            from fishaudio import AsyncFishAudio

            client = AsyncFishAudio(api_key="...")  # a Scoped key with tokens:mint
            minted = await client.auth.tokens.create(
                scopes=["stt:write"],
                ttl_seconds=120,
                allowed_origins=["https://app.example.com"],
            )
            # Hand minted.token to the browser.
            ```
        """
        response = await self._client.send(
            "POST",
            "/v1/auth/tokens",
            body={
                "scopes": _strings("scopes", scopes, "stt:write"),
                "ttl_seconds": ttl_seconds,
                "max_session_duration_seconds": max_session_duration_seconds,
                "allowed_origins": (
                    allowed_origins
                    if allowed_origins is OMIT or allowed_origins is None
                    else _strings(
                        "allowed_origins", allowed_origins, "https://app.example.com"
                    )
                ),
                "end_user_id": end_user_id,
            },
            retry="never",
            request_options=request_options,
        )
        minted = _minted(response)
        del response
        if isinstance(minted, APIError):
            raise minted
        return minted


class AuthClient:
    """Synchronous operations of ``client.auth``."""

    def __init__(self, client_wrapper: ClientWrapper):
        self.tokens = AuthTokensClient(client_wrapper)


class AsyncAuthClient:
    """Asynchronous operations of ``client.auth``."""

    def __init__(self, client_wrapper: AsyncClientWrapper):
        self.tokens = AsyncAuthTokensClient(client_wrapper)
