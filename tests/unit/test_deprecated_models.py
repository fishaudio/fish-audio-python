"""Tests for the warning emitted when a deprecated model is used."""

import asyncio
import subprocess
import sys
import textwrap
import threading
import warnings
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Optional
from unittest.mock import Mock, patch

import httpx
import pytest

from fishaudio.core import AsyncClientWrapper, ClientWrapper, RequestOptions
from fishaudio.resources.asr import ASRClient, AsyncASRClient
from fishaudio.resources.tts import AsyncTTSClient, TTSClient
from fishaudio.types import shared
from fishaudio.types.shared import warn_if_deprecated_model

S1_MESSAGE = (
    "Model 's1' is deprecated and will be retired on December 31, 2026. "
    "After that date, requests that specify 's1' are served by 's3-pro' "
    "and billed as 's3-pro'. Use 's3-pro' instead."
)
TRANSCRIBE_1_MESSAGE = (
    "Model 'transcribe-1' is deprecated and will be retired on December 31, "
    "2026. After that date, requests that specify 'transcribe-1' are served "
    "by 'transcribe-2-pro' and billed as 'transcribe-2-pro'. "
    "Use 'transcribe-2-pro' instead."
)


class _Stop(Exception):
    """Raised by the mocked transport so a call ends right after the check."""


def _sync_wrapper() -> Mock:
    wrapper = Mock(spec=ClientWrapper)
    wrapper.client = Mock()
    wrapper.get_headers.return_value = {}
    wrapper.request.side_effect = _Stop()
    wrapper.send.side_effect = _Stop()
    return wrapper


def _async_wrapper() -> Mock:
    wrapper = Mock(spec=AsyncClientWrapper)
    wrapper.client = Mock()
    wrapper.get_headers.return_value = {}
    wrapper.request.side_effect = _Stop()
    wrapper.send.side_effect = _Stop()
    return wrapper


def _tts_stream(model: str) -> None:
    TTSClient(_sync_wrapper()).stream(text="hi", model=model)


def _tts_convert(model: str) -> None:
    TTSClient(_sync_wrapper()).convert(text="hi", model=model)


def _tts_stream_websocket(model: str) -> None:
    with patch("fishaudio.resources.tts.connect_ws", side_effect=_Stop()):
        list(TTSClient(_sync_wrapper()).stream_websocket(iter(["hi"]), model=model))


def _tts_stream_with_timestamps(model: str) -> None:
    TTSClient(_sync_wrapper()).stream_with_timestamps(text="hi", model=model)


def _tts_convert_with_timestamps(model: str) -> None:
    TTSClient(_sync_wrapper()).convert_with_timestamps(text="hi", model=model)


def _asr_transcribe(model: str) -> None:
    ASRClient(_sync_wrapper()).transcribe(audio=b"audio", model=model)


def _asr_transcribe_header(model: str) -> None:
    ASRClient(_sync_wrapper()).transcribe(
        audio=b"audio",
        request_options=RequestOptions(additional_headers={"Model": model}),
    )


async def _async_tts_stream(model: str) -> None:
    await AsyncTTSClient(_async_wrapper()).stream(text="hi", model=model)


async def _async_tts_convert(model: str) -> None:
    await AsyncTTSClient(_async_wrapper()).convert(text="hi", model=model)


async def _async_tts_stream_websocket(model: str) -> None:
    async def text():
        yield "hi"

    with patch("fishaudio.resources.tts.aconnect_ws", side_effect=_Stop()):
        async for _ in AsyncTTSClient(_async_wrapper()).stream_websocket(
            text(), model=model
        ):
            pass


async def _async_tts_stream_with_timestamps(model: str) -> None:
    await AsyncTTSClient(_async_wrapper()).stream_with_timestamps(
        text="hi", model=model
    )


async def _async_tts_convert_with_timestamps(model: str) -> None:
    await AsyncTTSClient(_async_wrapper()).convert_with_timestamps(
        text="hi", model=model
    )


async def _async_asr_transcribe(model: str) -> None:
    await AsyncASRClient(_async_wrapper()).transcribe(audio=b"audio", model=model)


async def _async_asr_transcribe_header(model: str) -> None:
    await AsyncASRClient(_async_wrapper()).transcribe(
        audio=b"audio",
        request_options=RequestOptions(additional_headers={"model": model}),
    )


SYNC_TTS = [
    _tts_stream,
    _tts_convert,
    _tts_stream_websocket,
    _tts_stream_with_timestamps,
    _tts_convert_with_timestamps,
]
SYNC_ASR = [_asr_transcribe, _asr_transcribe_header]
ASYNC_TTS = [
    _async_tts_stream,
    _async_tts_convert,
    _async_tts_stream_websocket,
    _async_tts_stream_with_timestamps,
    _async_tts_convert_with_timestamps,
]
ASYNC_ASR = [_async_asr_transcribe, _async_asr_transcribe_header]

SYNC_CASES = [(call, "s1", S1_MESSAGE) for call in SYNC_TTS] + [
    (call, "transcribe-1", TRANSCRIBE_1_MESSAGE) for call in SYNC_ASR
]
ASYNC_CASES = [(call, "s1", S1_MESSAGE) for call in ASYNC_TTS] + [
    (call, "transcribe-1", TRANSCRIBE_1_MESSAGE) for call in ASYNC_ASR
]


def _ids(case: Any) -> Optional[str]:
    return case.__name__ if callable(case) else None


def _deprecation_warnings(
    record: list[warnings.WarningMessage],
) -> list[warnings.WarningMessage]:
    return [w for w in record if issubclass(w.category, FutureWarning)]


def _run_sync(call: Callable[[str], None], model: str) -> None:
    with pytest.raises(_Stop):
        call(model)


async def _run_async(call: Callable[[str], Awaitable[None]], model: str) -> None:
    with pytest.raises(_Stop):
        await call(model)


class TestRetiringModelWarning:
    """s1 and transcribe-1 warn on every entry point that accepts them."""

    @pytest.mark.parametrize("call,model,message", SYNC_CASES, ids=_ids)
    def test_sync_entry_point_warns(self, call, model, message):
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            _run_sync(call, model)

        emitted = _deprecation_warnings(record)
        assert [str(w.message) for w in emitted] == [message]
        # The warning points at the code that called the SDK, not at the SDK.
        assert emitted[0].filename == __file__

    @pytest.mark.asyncio
    @pytest.mark.parametrize("call,model,message", ASYNC_CASES, ids=_ids)
    async def test_async_entry_point_warns(self, call, model, message):
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            await _run_async(call, model)

        emitted = _deprecation_warnings(record)
        assert [str(w.message) for w in emitted] == [message]
        assert emitted[0].filename == __file__


def _python_default_filters() -> None:
    """Install the filters a plain `python app.py` run starts with."""
    warnings.resetwarnings()
    warnings.filterwarnings("ignore", category=ResourceWarning)
    warnings.filterwarnings("ignore", category=ImportWarning)
    warnings.filterwarnings("ignore", category=PendingDeprecationWarning)
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("default", category=DeprecationWarning, module="__main__")


class TestWarningFilters:
    """No state of its own: Python's warning filters decide what is shown."""

    def test_shown_under_default_filters(self):
        """The default filters hide DeprecationWarning outside __main__, but
        not this warning."""
        with warnings.catch_warnings(record=True) as record:
            _python_default_filters()
            _run_sync(_tts_stream, "s1")

        assert len(_deprecation_warnings(record)) == 1

    @pytest.mark.parametrize("call,model,message", SYNC_CASES, ids=_ids)
    def test_sync_loop_on_one_line_shows_once(self, call, model, message):
        with warnings.catch_warnings(record=True) as record:
            _python_default_filters()
            for _ in range(5):
                _run_sync(call, model)

        assert [str(w.message) for w in _deprecation_warnings(record)] == [message]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("call,model,message", ASYNC_CASES, ids=_ids)
    async def test_async_loop_on_one_line_shows_once(self, call, model, message):
        with warnings.catch_warnings(record=True) as record:
            _python_default_filters()
            for _ in range(5):
                await _run_async(call, model)

        assert [str(w.message) for w in _deprecation_warnings(record)] == [message]

    def test_each_calling_line_shows_once(self):
        client = TTSClient(_sync_wrapper())
        with warnings.catch_warnings(record=True) as record:
            _python_default_filters()
            for _ in range(3):
                with pytest.raises(_Stop):
                    client.stream(text="hi", model="s1")  # first line
                with pytest.raises(_Stop):
                    client.stream(text="hi", model="s1")  # second line

        emitted = _deprecation_warnings(record)
        assert [str(w.message) for w in emitted] == [S1_MESSAGE, S1_MESSAGE]
        assert emitted[0].lineno != emitted[1].lineno

    def test_each_model_shows_once(self):
        with warnings.catch_warnings(record=True) as record:
            _python_default_filters()
            for model in ["s1", "speech-1.5", "s1", "speech-1.5"]:
                _run_sync(_tts_stream, model)

        assert [str(w.message) for w in _deprecation_warnings(record)] == [
            S1_MESSAGE,
            "Model 'speech-1.5' is deprecated. Use 's3-pro' instead.",
        ]

    def test_always_filter_shows_every_call(self):
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            for _ in range(3):
                _run_sync(_tts_stream, "s1")

        assert len(_deprecation_warnings(record)) == 3

    @pytest.mark.parametrize("call,model,message", SYNC_CASES, ids=_ids)
    def test_error_filter_raises_on_every_call(self, call, model, message):
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            for _ in range(3):
                with pytest.raises(FutureWarning) as exc_info:
                    call(model)
                assert str(exc_info.value) == message

    def test_error_after_ignore_raises(self):
        """An earlier call under an ignore filter does not mute a later one."""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            _run_sync(_tts_stream, "s1")
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            with pytest.raises(FutureWarning, match="December 31, 2026"):
                _tts_stream("s1")

    def test_shown_after_earlier_ignore(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            _run_sync(_tts_stream, "s1")
        with warnings.catch_warnings(record=True) as record:
            _python_default_filters()
            _run_sync(_tts_stream, "s1")

        assert len(_deprecation_warnings(record)) == 1

    def test_threads_on_one_line_show_once(self):
        threads, start = 16, threading.Barrier(16)
        errors: list[BaseException] = []

        def work() -> None:
            try:
                start.wait()
                for _ in range(20):
                    _run_sync(_tts_stream, "s1")
            except BaseException as e:  # noqa: BLE001 - re-raised below
                errors.append(e)

        with warnings.catch_warnings(record=True) as record:
            _python_default_filters()
            workers = [threading.Thread(target=work) for _ in range(threads)]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join()

        assert errors == []
        assert [str(w.message) for w in _deprecation_warnings(record)] == [S1_MESSAGE]


class TestCurrentModelsDoNotWarn:
    @pytest.mark.parametrize("call", SYNC_TTS, ids=_ids)
    @pytest.mark.parametrize(
        "model",
        ["s3-pro", "s3-pro-free", "s2.1-pro", "s2.1-pro-free", "s2-pro", "drama-3"],
    )
    def test_sync_tts(self, call, model):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            _run_sync(call, model)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("call", ASYNC_TTS, ids=_ids)
    @pytest.mark.parametrize(
        "model",
        ["s3-pro", "s3-pro-free", "s2.1-pro", "s2.1-pro-free", "s2-pro", "drama-3"],
    )
    async def test_async_tts(self, call, model):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            await _run_async(call, model)

    @pytest.mark.parametrize("call", SYNC_ASR, ids=_ids)
    def test_sync_asr(self, call):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            _run_sync(call, "transcribe-1-pro")

    @pytest.mark.asyncio
    @pytest.mark.parametrize("call", ASYNC_ASR, ids=_ids)
    async def test_async_asr(self, call):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            await _run_async(call, "transcribe-1-pro")

    def test_tts_default_model(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(_Stop):
                TTSClient(_sync_wrapper()).stream(text="hi")

    def test_none_is_ignored(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            warn_if_deprecated_model(None)

    def test_model_ids_match_exactly(self):
        """Lookalike IDs are not treated as the retiring models."""
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for model in ["S1", "s1 ", "transcribe-1-pro", "transcribe-10"]:
                warn_if_deprecated_model(model)


NO_MODEL_MESSAGE = (
    "No speech-to-text model was specified, so this request runs on the API's "
    "default model. The default is 'transcribe-1' until it is retired on "
    "December 31, 2026. After that date, requests without a model are served "
    "by 'transcribe-2-pro' and billed as 'transcribe-2-pro', and transcripts "
    "can include speaker markers and audio-event tags. Specify a model to "
    "choose it yourself, for example 'transcribe-2-pro'."
)


def _asr_wrapper(make: Callable[[], Mock], headers: Any = None) -> Mock:
    wrapper = make()
    wrapper.client.headers = httpx.Headers(headers)
    return wrapper


class TestASRWithoutModel:
    """No model on the request: the API runs it on its default model, which
    is transcribe-1 until it retires, so the caller is told. Python's warning
    filters decide how often, as for a named deprecated model."""

    def test_sync_warns_at_the_call(self):
        client = ASRClient(_asr_wrapper(_sync_wrapper))
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            with pytest.raises(_Stop):
                line = _line() + 1
                client.transcribe(audio=b"audio")

        emitted = _deprecation_warnings(record)
        assert [(w.filename, w.lineno) for w in emitted] == [(__file__, line)]
        assert str(emitted[0].message) == NO_MODEL_MESSAGE

    @pytest.mark.asyncio
    async def test_async_warns_at_the_await(self):
        client = AsyncASRClient(_asr_wrapper(_async_wrapper))
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            with pytest.raises(_Stop):
                line = _line() + 1
                await client.transcribe(audio=b"audio")

        emitted = _deprecation_warnings(record)
        assert [(w.filename, w.lineno) for w in emitted] == [(__file__, line)]
        assert str(emitted[0].message) == NO_MODEL_MESSAGE

    def test_default_filter_shows_it_once_per_calling_line(self):
        client = ASRClient(_asr_wrapper(_sync_wrapper))
        with warnings.catch_warnings(record=True) as record:
            warnings.resetwarnings()
            warnings.simplefilter("default")
            for _ in range(3):  # one line, called three times
                with pytest.raises(_Stop):
                    client.transcribe(audio=b"audio")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio")  # another line
        assert len(_deprecation_warnings(record)) == 2

    def test_error_filter_raises_on_every_call_and_sends_nothing(self):
        wrapper = _asr_wrapper(_sync_wrapper)
        client = ASRClient(wrapper)
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            for _ in range(2):  # a retry does not get past it either
                with pytest.raises(FutureWarning, match="No speech-to-text model"):
                    client.transcribe(audio=b"audio")
        wrapper.request.assert_not_called()
        wrapper.send.assert_not_called()

    @pytest.mark.asyncio
    async def test_async_error_filter_raises_on_every_call_and_sends_nothing(self):
        wrapper = _asr_wrapper(_async_wrapper)
        client = AsyncASRClient(wrapper)
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            for _ in range(2):
                with pytest.raises(FutureWarning, match="No speech-to-text model"):
                    await client.transcribe(audio=b"audio")
        wrapper.request.assert_not_called()
        wrapper.send.assert_not_called()

    def test_ignored_call_does_not_silence_a_later_one(self):
        client = ASRClient(_asr_wrapper(_sync_wrapper))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio")
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("default")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio")
        assert [str(w.message) for w in _deprecation_warnings(record)] == [
            NO_MODEL_MESSAGE
        ]

    @pytest.mark.parametrize(
        "how",
        ["argument", "request_options", "client_headers"],
    )
    @pytest.mark.parametrize("model", ["transcribe-2-pro", "transcribe-1-pro"])
    def test_any_model_silences_it(self, how, model):
        headers = {"Model": model} if how == "client_headers" else None
        client = ASRClient(_asr_wrapper(_sync_wrapper, headers))
        kwargs: dict[str, Any] = {}
        if how == "argument":
            kwargs["model"] = model
        elif how == "request_options":
            kwargs["request_options"] = RequestOptions(
                additional_headers={"Model": model}
            )
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio", **kwargs)

    @pytest.mark.parametrize("client_model", [None, "transcribe-2-pro"])
    @pytest.mark.parametrize("how", ["argument", "request_options"])
    def test_empty_model_warns_whatever_the_client_default(self, how, client_model):
        # httpx sends the request's empty header in place of the client's,
        # so the request carries no model either way.
        headers = {"Model": client_model} if client_model else None
        client = ASRClient(_asr_wrapper(_sync_wrapper, headers))
        kwargs: dict[str, Any] = (
            {"model": ""}
            if how == "argument"
            else {"request_options": RequestOptions(additional_headers={"model": ""})}
        )
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio", **kwargs)
        assert [str(w.message) for w in _deprecation_warnings(record)] == [
            NO_MODEL_MESSAGE
        ]

    def test_argument_wins_over_an_empty_request_options_header(self):
        client = ASRClient(_asr_wrapper(_sync_wrapper))
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(_Stop):
                client.transcribe(
                    audio=b"audio",
                    model="transcribe-2-pro",
                    request_options=RequestOptions(additional_headers={"model": ""}),
                )

    def test_empty_client_header_warns(self):
        client = ASRClient(_asr_wrapper(_sync_wrapper, {"Model": ""}))
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio")
        assert len(_deprecation_warnings(record)) == 1

    def test_named_transcribe_1_keeps_its_own_notice_only(self):
        client = ASRClient(_asr_wrapper(_sync_wrapper))
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio", model="transcribe-1")
            with pytest.raises(_Stop):
                client.transcribe(audio=b"audio")
        assert [str(w.message) for w in _deprecation_warnings(record)] == [
            TRANSCRIBE_1_MESSAGE,
            NO_MODEL_MESSAGE,
        ]


def _line() -> int:
    """The line number of the caller of this function."""
    return sys._getframe(1).f_lineno


class TestWarningPointsAtTheCall:
    """Found by review: where and for which API the warning is raised."""

    def test_sync_stream_websocket_warns_at_the_call_not_when_iterated(self):
        client = TTSClient(_sync_wrapper())
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            line = _line() + 1
            stream = client.stream_websocket(iter(["hi"]), model="s1")

        emitted = _deprecation_warnings(record)
        assert [(w.filename, w.lineno) for w in emitted] == [(__file__, line)]
        stream.close()

    def test_async_stream_websocket_warns_at_the_call_not_when_iterated(self):
        client = AsyncTTSClient(_async_wrapper())

        async def text():
            yield "hi"

        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            line = _line() + 1
            stream = client.stream_websocket(text(), model="s1")

        emitted = _deprecation_warnings(record)
        assert [(w.filename, w.lineno) for w in emitted] == [(__file__, line)]
        assert hasattr(stream, "__aiter__")

    def test_direct_call_points_at_its_line(self):
        client = TTSClient(_sync_wrapper())
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            with pytest.raises(_Stop):
                line = _line() + 1
                client.convert(text="hi", model="s1")

        assert [w.lineno for w in _deprecation_warnings(record)] == [line]

    @pytest.mark.parametrize("model", ["s1", "speech-1.5", "speech-1.6"])
    def test_asr_does_not_warn_about_tts_models(self, model):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(_Stop):
                ASRClient(_sync_wrapper()).transcribe(audio=b"a", model=model)

    @pytest.mark.asyncio
    async def test_async_asr_does_not_warn_about_tts_models(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(_Stop):
                await AsyncASRClient(_async_wrapper()).transcribe(
                    audio=b"a", model="s1"
                )

    @pytest.mark.parametrize("call", SYNC_TTS, ids=_ids)
    def test_tts_does_not_warn_about_asr_models(self, call):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            _run_sync(call, "transcribe-1")

    @pytest.mark.parametrize("model", ["speech-1.5", "speech-1.6"])
    def test_older_retired_tts_models_warn(self, model):
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            _run_sync(_tts_stream, model)

        emitted = _deprecation_warnings(record)
        assert len(emitted) == 1 and model in str(emitted[0].message)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("call,model,message", ASYNC_CASES, ids=_ids)
    async def test_async_error_filter_raises(self, call, model, message):
        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            with pytest.raises(FutureWarning, match="deprecated"):
                await call(model)

    def test_model_argument_wins_over_a_model_header(self):
        options = RequestOptions(additional_headers={"model": "transcribe-1"})
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            with pytest.raises(_Stop):
                ASRClient(_sync_wrapper()).transcribe(
                    audio=b"a", model="transcribe-1-pro", request_options=options
                )

    @pytest.mark.asyncio
    async def test_scheduled_coroutine_still_warns_once(self):
        """Documented limit: a task runs from asyncio's code, so the warning
        points there; it is still raised."""
        client = AsyncASRClient(_async_wrapper())
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            task = asyncio.create_task(
                client.transcribe(audio=b"a", model="transcribe-1")
            )
            with pytest.raises(_Stop):
                await task

        emitted = _deprecation_warnings(record)
        assert len(emitted) == 1
        assert Path(emitted[0].filename).parent == Path(asyncio.__file__).parent

    def test_package_imported_through_a_path_with_double_slash(self, tmp_path):
        """A sys.path entry such as "repo//src" must not make the warning point
        inside the SDK."""
        repo = Path(shared.__file__).parent.parent.parent.parent
        src = f"{repo}//src"
        script = tmp_path / "app.py"
        script.write_text(
            textwrap.dedent(
                f"""
                import sys, warnings
                sys.path.insert(0, {src!r})
                import fishaudio.types.shared as shared
                assert "//" in shared.__file__, shared.__file__
                with warnings.catch_warnings(record=True) as record:
                    warnings.simplefilter("always")
                    shared.warn_if_deprecated_model("s1")
                print(record[0].filename)
                """
            )
        )
        result = subprocess.run(
            [sys.executable, str(script)], capture_output=True, text=True, check=True
        )
        assert result.stdout.strip() == str(script)

    def test_warns_without_sys_getframe(self, monkeypatch):
        monkeypatch.setattr(shared, "sys", object())
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            _run_sync(_tts_stream, "s1")

        assert len(_deprecation_warnings(record)) == 1


@pytest.mark.parametrize("module_name,shown", [(None, 0), (123, 1)])
def test_caller_without_a_str_module_name_does_not_raise(module_name, shown):
    """Code run by exec() with its own globals, or during interpreter shutdown,
    can have a __name__ that is not a str; the check must not raise. Whether the
    warning is shown is then Python's decision: it drops a warning attributed to
    a frame whose __name__ is None, as for any warnings.warn call."""
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        exec(  # noqa: S102 - the case needs a caller whose __name__ is not a str
            "warn_if_deprecated_model('s1')",
            {
                "__name__": module_name,
                "warn_if_deprecated_model": warn_if_deprecated_model,
            },
        )

    assert len(_deprecation_warnings(record)) == shown
