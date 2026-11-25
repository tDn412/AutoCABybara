"""note-resend through Hatchet's mock_run: real decorator, real input model, fake repos.

Traps: mock_run does not resolve Depends (pass ``dependencies=``) and ignores dict input
(pass the pydantic model).
"""

from __future__ import annotations

import dataclasses
import json
import logging
import uuid
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast

import httpx
import pytest
from aiops_netchat import Client as NetchatClient
from aiops_netchat import Config as NetchatConfig
from hatchet_sdk import NonRetryableException
from pydantic import ValidationError

from autocab.modules.notes.dto import NoteResendInput, NoteResendOutput
from autocab.modules.notes.service import (
    NOT_CONNECTED_ERRORS,
    NoteResendService,
    load_templates,
)
from autocab.modules.notes.task import (
    CLAIM_LEASE,
    EXECUTION_TIMEOUT,
    note_resend,
    resend_service,
)
from tests.unit.fakes import FakeNoteRepo, FakeResendRepo, make_settings


class PostedThenLost(Exception):
    """Marker: Netchat stores the post, then the answer is lost with this transport error."""

    def __init__(self, error: httpx.TransportError) -> None:
        super().__init__(str(error))
        self.error = error


Answer = int | httpx.TransportError | PostedThenLost


class Netchat:
    """Records posts; answers in turn (last one repeats) with a status code, a transport
    error raised before the post is stored, or PostedThenLost (stored, answer lost)."""

    def __init__(self, *statuses: Answer) -> None:
        self.statuses: list[Answer] = list(statuses) or [201]
        self.posts: list[dict[str, Any]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if isinstance(status, httpx.TransportError):
            raise status
        if isinstance(status, PostedThenLost):
            self.posts.append(json.loads(request.content))
            raise status.error
        if status == 201:
            self.posts.append(json.loads(request.content))
            return httpx.Response(201, json={"id": f"post-{len(self.posts)}"})
        return httpx.Response(status, json={"message": "nope"})

    def client(self) -> NetchatClient:
        config = NetchatConfig.model_validate(
            {"base_url": "http://netchat.test", "channel_id": "chan-1", "bot_token": "t"}
        )
        return NetchatClient(config, transport=httpx.MockTransport(self.handler))


def build(netchat: Netchat | None) -> tuple[NoteResendService, FakeNoteRepo, FakeResendRepo]:
    notes, resends = FakeNoteRepo(), FakeResendRepo()
    service = NoteResendService(
        notes=notes,
        resends=resends,
        netchat=netchat.client() if netchat else None,
        templates=load_templates(),
        env="local",
        lease=CLAIM_LEASE,
    )
    return service, notes, resends


def run(service: NoteResendService, note_id: uuid.UUID, key: str = "k-1") -> NoteResendOutput:
    return note_resend.mock_run(
        input=NoteResendInput(note_id=str(note_id), resend_key=key),
        dependencies={"service": service},
    )


def summary(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if getattr(r, "event", "") == "task_run_finished"]


def test_same_key_twice_sends_once(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    netchat = Netchat(201)
    service, notes, _ = build(netchat)
    note = notes.add("Bao cao")
    first = run(service, note.note_id)
    second = run(service, note.note_id)
    assert (first.status, first.reason_code) == ("ok", "sent")
    assert (second.status, second.reason_code) == ("skipped", "already_sent")
    assert len(netchat.posts) == 1
    assert "Bao cao" in netchat.posts[0]["message"]
    assert netchat.posts[0]["channel_id"] == "chan-1"
    lines = summary(caplog)
    assert [line.__dict__["reason_code"] for line in lines] == ["sent", "already_sent"]
    assert all(line.levelno == logging.INFO for line in lines)


def test_other_key_sends_again() -> None:
    netchat = Netchat(201)
    service, notes, _ = build(netchat)
    note = notes.add("x")
    run(service, note.note_id, "k-1")
    run(service, note.note_id, "k-2")
    assert len(netchat.posts) == 2


def test_netchat_not_configured_skips_without_claim() -> None:
    service, notes, resends = build(None)
    note = notes.add("x")
    out = run(service, note.note_id)
    assert (out.status, out.reason_code) == ("skipped", "netchat_not_configured")
    assert resends.rows == {}


def test_missing_note_is_not_retried(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    service, _, _ = build(Netchat(201))
    with pytest.raises(NonRetryableException):
        run(service, uuid.uuid4())
    [line] = summary(caplog)
    assert line.__dict__["reason_code"] == "note_not_found"


def test_retryable_error_reraises_then_a_retry_sends() -> None:
    netchat = Netchat(503, 201)
    service, notes, resends = build(netchat)
    note = notes.add("x")
    with pytest.raises(Exception) as excinfo:
        run(service, note.note_id)
    assert not isinstance(excinfo.value, NonRetryableException)
    assert "k-1" not in resends.rows  # failed post: the claim is released at once
    out = run(service, note.note_id)
    assert out.reason_code == "sent"
    assert len(netchat.posts) == 1
    assert resends.rows["k-1"][1] == "sent"


@pytest.mark.parametrize(
    "answer",
    [
        429,
        500,
        503,
        httpx.ConnectError("connection refused"),
        httpx.ConnectTimeout("connect timed out"),
    ],
    ids=["429", "500", "503", "connect-error", "connect-timeout"],
)
def test_definite_failure_releases_the_claim_and_the_retry_sends(answer: Answer) -> None:
    """Netchat answered with an error, or no connection was made: nothing was posted."""
    netchat = Netchat(answer, 201)
    service, notes, resends = build(netchat)
    note = notes.add("x")
    with pytest.raises(Exception) as excinfo:
        run(service, note.note_id)
    assert not isinstance(excinfo.value, NonRetryableException)
    assert "k-1" not in resends.rows
    assert run(service, note.note_id).reason_code == "sent"
    assert len(netchat.posts) == 1


def test_rejected_message_releases_the_claim() -> None:
    service, notes, resends = build(Netchat(403))
    note = notes.add("x")
    with pytest.raises(NonRetryableException):
        run(service, note.note_id)
    assert "k-1" not in resends.rows


@pytest.mark.parametrize(
    "answer",
    [
        PostedThenLost(httpx.ReadTimeout("read timed out")),
        PostedThenLost(httpx.RemoteProtocolError("server disconnected")),
        PostedThenLost(httpx.ReadError("connection reset")),
        502,
        504,
    ],
    ids=["read-timeout", "disconnected", "read-error", "502", "504"],
)
def test_ambiguous_failure_keeps_the_claim(
    answer: Answer, caplog: pytest.LogCaptureFixture
) -> None:
    """The post may have reached Netchat: retries inside the lease do not post again; once
    the lease is over a retry posts (at-least-once, never a double post inside the lease)."""
    caplog.set_level(logging.DEBUG)
    netchat = Netchat(answer, 201)
    service, notes, resends = build(netchat)
    note = notes.add("x")
    with pytest.raises(Exception) as excinfo:
        run(service, note.note_id)
    assert not isinstance(excinfo.value, NonRetryableException)
    assert resends.rows["k-1"][1] == "claimed"
    posted_first = len(netchat.posts)
    with pytest.raises(Exception) as again:
        run(service, note.note_id)
    assert not isinstance(again.value, NonRetryableException)
    assert len(netchat.posts) == posted_first
    assert summary(caplog)[-1].__dict__["reason_code"] == "claim_in_progress"
    resends.clock += CLAIM_LEASE + timedelta(seconds=1)
    assert run(service, note.note_id).reason_code == "sent"
    assert len(netchat.posts) == posted_first + 1


def test_unexpected_error_during_send_keeps_the_claim() -> None:
    """Anything that is not a known definite failure is treated as ambiguous."""

    class Boom:
        def send(self, *args: object, **kwargs: object) -> None:
            raise RuntimeError("bug after the request went out")

    notes, resends = FakeNoteRepo(), FakeResendRepo()
    service = NoteResendService(
        notes=notes,
        resends=resends,
        netchat=cast(Any, Boom()),
        templates=load_templates(),
        env="local",
        lease=CLAIM_LEASE,
    )
    note = notes.add("x")
    with pytest.raises(RuntimeError):
        service.resend(note.note_id, "k-1")
    assert resends.rows["k-1"][1] == "claimed"


def test_not_connected_names_are_httpx_connect_errors() -> None:
    """service.py matches httpx errors by name; a rename in httpx must fail here."""
    for name in NOT_CONNECTED_ERRORS:
        error = getattr(httpx, name)
        assert issubclass(error, httpx.TransportError)
    assert not ({"ReadTimeout", "WriteTimeout", "ReadError", "WriteError"} & NOT_CONNECTED_ERRORS)


def backoff_delays(retries: int, factor: float, max_seconds: int) -> list[float]:
    """Delay before each retry. Hatchet waits factor**n seconds capped at max_seconds;
    n is taken from 0 (the smaller of the two readings of the docs) to stay on the safe
    side."""
    return [min(factor**n, float(max_seconds)) for n in range(retries)]


def test_retries_outlast_the_claim_lease() -> None:
    """A run that meets the live claim of a crashed attempt keeps retrying until the lease
    is over, so it still sends without a manual rerun."""
    task = note_resend._task  # SDK-internal; update if hatchet-sdk 2 renames it
    assert task.backoff_factor is not None
    assert task.backoff_max_seconds is not None
    delays = backoff_delays(task.retries, task.backoff_factor, task.backoff_max_seconds)
    # The crashed attempt held the claim for up to EXECUTION_TIMEOUT before the first
    # retry; asking the sum alone to exceed the whole lease keeps a margin.
    assert sum(delays) > CLAIM_LEASE.total_seconds()
    # Bounded: a Netchat outage still fails the run within about a quarter of an hour.
    assert sum(delays) < timedelta(minutes=15).total_seconds()


def test_live_claim_is_in_progress_and_retryable(caplog: pytest.LogCaptureFixture) -> None:
    """A timed-out attempt may still be running: the retry must not post alongside it."""
    caplog.set_level(logging.DEBUG)
    netchat = Netchat(201)
    service, notes, resends = build(netchat)
    note = notes.add("x")
    resends.claim("k-1", note.note_id, lease=CLAIM_LEASE)  # the attempt still running
    with pytest.raises(Exception) as excinfo:
        run(service, note.note_id)
    assert not isinstance(excinfo.value, NonRetryableException)
    assert netchat.posts == []
    [line] = summary(caplog)
    assert line.__dict__["reason_code"] == "claim_in_progress"


def test_expired_claim_is_taken_over_and_sent() -> None:
    netchat = Netchat(201)
    service, notes, resends = build(netchat)
    note = notes.add("x")
    resends.claim("k-1", note.note_id, lease=CLAIM_LEASE)  # an attempt that died
    resends.clock += CLAIM_LEASE + timedelta(seconds=1)
    out = run(service, note.note_id)
    assert out.reason_code == "sent"
    assert len(netchat.posts) == 1


def test_mark_sent_failure_is_at_least_once() -> None:
    """Post succeeded, mark_sent failed: retries inside the lease do not post again; once
    the lease is over the key is taken over and the note is posted a second time."""
    netchat = Netchat(201)
    service, notes, resends = build(netchat)
    note = notes.add("x")
    resends.fail_mark_sent = True
    with pytest.raises(Exception) as excinfo:
        run(service, note.note_id)
    assert not isinstance(excinfo.value, NonRetryableException)
    resends.fail_mark_sent = False
    with pytest.raises(Exception) as again:
        run(service, note.note_id)  # in_progress: no second post
    assert not isinstance(again.value, NonRetryableException)
    assert len(netchat.posts) == 1
    resends.clock += CLAIM_LEASE + timedelta(seconds=1)
    assert run(service, note.note_id).reason_code == "sent"
    assert len(netchat.posts) == 2


def test_lease_outlives_the_execution_timeout() -> None:
    assert CLAIM_LEASE > EXECUTION_TIMEOUT * 2
    # _task/_config are SDK-internal; update (do not remove) if hatchet-sdk 2 renames them.
    assert note_resend._task.execution_timeout == EXECUTION_TIMEOUT


def test_task_description_states_the_real_guarantee() -> None:
    description = note_resend._config.description or ""
    assert "at most once" not in description
    assert "at-least-once" in description


def test_templates_are_loaded_once() -> None:
    assert load_templates() is load_templates()


def test_rejected_message_is_not_retried() -> None:
    service, notes, _ = build(Netchat(403))
    note = notes.add("x")
    with pytest.raises(NonRetryableException):
        run(service, note.note_id)


def test_key_reused_for_another_note_is_not_retried() -> None:
    netchat = Netchat(201)
    service, notes, _ = build(netchat)
    a, b = notes.add("a"), notes.add("b")
    run(service, a.note_id)
    with pytest.raises(NonRetryableException):
        run(service, b.note_id)
    assert len(netchat.posts) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"note_id": str(uuid.uuid4()), "resend_key": ""},
        {"note_id": str(uuid.uuid4()), "resend_key": "k" * 201},
        {"note_id": str(uuid.uuid4()), "resend_key": "k", "schema_version": 2},
        {"note_id": "not-a-uuid", "resend_key": "k"},
        {"resend_key": "k"},
    ],
)
def test_input_validation(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        NoteResendInput.model_validate(payload)


def test_ui_examples_are_valid_inputs() -> None:
    schema = NoteResendInput.model_json_schema()
    assert schema["examples"]
    for body in schema["examples"]:
        assert NoteResendInput.model_validate(body).schema_version == 1
    assert [s["body"] for s in schema["defaultSnippets"]] == schema["examples"]


def test_service_provider_builds_from_lifespan() -> None:
    lifespan = SimpleNamespace(settings=make_settings(), db=object(), netchat=None)
    service = resend_service(None, cast(Any, SimpleNamespace(lifespan=lifespan)))
    assert isinstance(service, NoteResendService)


def test_task_declaration() -> None:
    assert note_resend.name == "note-resend"


def test_dependencies_are_visible_to_hatchet_at_runtime() -> None:
    """On a real engine Hatchet reads ``param.annotation`` and looks for Annotated[..., Depends].

    With ``from __future__ import annotations`` the annotation is a plain string, Hatchet
    skips it and the task fails with "missing 1 required positional argument". mock_run
    takes ``dependencies=`` directly, so the other tests cannot see this.
    """
    from inspect import signature
    from typing import Annotated, get_args, get_origin

    from hatchet_sdk import Depends

    from autocab.core.workflows import workflows

    for task in workflows():
        # _fn is SDK-internal; if hatchet-sdk 2 renames it this test must be updated, not removed.
        params = list(signature(task._task._fn).parameters.values())[2:]
        assert params, task.name
        for param in params:
            assert get_origin(param.annotation) is Annotated, f"{task.name}.{param.name}"
            assert any(isinstance(m, Depends) for m in get_args(param.annotation)[1:])


ZWSP = "\u200b"


def _add_note(notes: FakeNoteRepo, title: str, body: str, created_by: str = "an") -> uuid.UUID:
    row = notes.add(title, created_by=created_by)
    notes.rows[row.note_id] = dataclasses.replace(row, body=body)
    return row.note_id


def test_message_neutralises_mentions_in_title_and_body() -> None:
    netchat = Netchat(201)
    service, notes, _ = build(netchat)
    note_id = _add_note(notes, "Hi @channel @all", "ping @here and @linh")
    run(service, note_id)
    message = netchat.posts[0]["message"]
    for word in ("channel", "all", "here", "linh"):
        assert f"@{word}" not in message
        assert f"@{ZWSP}{word}" in message


def test_message_title_cr_lf_collapsed_to_one_line() -> None:
    netchat = Netchat(201)
    service, notes, _ = build(netchat)
    note_id = _add_note(notes, "Line one\r\nLine two\rthree\nfour", "body\nkeeps\nlines")
    run(service, note_id)
    first_line, _, rest = netchat.posts[0]["message"].partition("\n")
    assert first_line.endswith("Line one Line two three four")
    assert "body\nkeeps\nlines" in rest
