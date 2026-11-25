"""Hatchet task ``note-resend``: entry point only. Validate input, call the service, map
errors to the retry policy.

- Idempotent by ``resend_key`` (table note_resends) for re-runs and retries; at-least-once
  when the post may have reached Netchat but is not recorded: the answer was lost (read
  timeout, dropped connection, gateway 502/504) or ``mark_sent`` failed. The claim is
  then kept until the lease is over (see NoteResendService and ``not_posted``).
- Retries (RETRIES, BACKOFF_*) add up to more than CLAIM_LEASE: a retry that meets a
  live claim keeps waiting and sends after the lease, without a manual rerun.
- Overlap policy ``queue``: runs wait for the previous one. That alone is not enough: when
  ``execution_timeout`` fires, Hatchet starts the retry while the thread of the timed-out
  attempt may still run. The claim lease (CLAIM_LEASE) covers that case: a live claim
  makes the retry raise a retryable error instead of posting alongside.
- Retryable errors (Netchat 5xx/429/connection, database connection, live claim) are
  raised again and Hatchet retries; a data error raises NonRetryableException.

No ``from __future__ import annotations`` here: Hatchet reads the ``Annotated[...,
Depends(...)]`` parameters at run time and a postponed (string) annotation hides them.
"""

import uuid
from datetime import timedelta
from typing import Annotated, Any

from aiops_core import task_run
from aiops_netchat import NetchatConnectionError, NetchatHTTPError
from aiops_orchestrator_hatchet import hatchet_client, overlap_policy
from aiops_postgres import PostgresError, PostgresQueryError
from hatchet_sdk import Context, Depends, NonRetryableException

from autocab.core.resources import WorkerResources
from autocab.modules.notes.dto import NoteResendInput, NoteResendOutput, ReasonCode
from autocab.modules.notes.repo import PgNoteRepository, PgResendRepository
from autocab.modules.notes.service import (
    NoteNotFoundError,
    NoteResendService,
    ResendInProgressError,
    ResendKeyReusedError,
    load_templates,
)

hatchet = hatchet_client()  # the task decorator needs it at import time

TASK_RESEND = "note-resend"
FAILED = "failed"
EXECUTION_TIMEOUT = timedelta(minutes=1)
# How long a claim protects a key. Must be longer than EXECUTION_TIMEOUT plus the time a
# timed-out thread can still run (Netchat timeout + mark_sent statement timeout, about 1
# minute more): otherwise a retry takes the key over while the old attempt still posts.
# A retry that meets a live claim fails retryably and waits for the next backoff.
CLAIM_LEASE = timedelta(minutes=5)
# Hatchet waits backoff_factor**n seconds (capped at BACKOFF_MAX_SECONDS) before retry n.
# The sum over RETRIES must exceed CLAIM_LEASE, so a run that meets the live claim of a
# crashed attempt, or a claim kept after an ambiguous send, still sends once the lease is
# over, with no manual rerun: 1+2+4+...+64+120*3 = about 8 minutes (10 counting from 2).
# A real Netchat outage therefore fails the run after about 10 minutes.
RETRIES = 10
BACKOFF_FACTOR = 2.0
BACKOFF_MAX_SECONDS = 120


def resend_service(input: Any, ctx: Context) -> NoteResendService:
    """Build the service from the clients opened in the worker lifespan."""
    resources: WorkerResources = ctx.lifespan
    db: Any = resources.db
    return NoteResendService(
        notes=PgNoteRepository(db),
        resends=PgResendRepository(db),
        netchat=resources.netchat,
        templates=load_templates(),
        env=resources.settings.app_env,
        lease=CLAIM_LEASE,
    )


@hatchet.task(
    name=TASK_RESEND,
    description=(
        "Post one note to Netchat. Re-runs and retries with the same resend_key do not post"
        " again; at-least-once only if the post may have reached Netchat (answer lost, or"
        " recording it failed): a retry then posts again after the 5 minute claim lease."
    ),
    input_validator=NoteResendInput,
    execution_timeout=EXECUTION_TIMEOUT,
    schedule_timeout=timedelta(minutes=10),
    retries=RETRIES,
    backoff_factor=BACKOFF_FACTOR,
    backoff_max_seconds=BACKOFF_MAX_SECONDS,
    concurrency=overlap_policy(TASK_RESEND, "queue"),
)
def note_resend(
    input: NoteResendInput,
    ctx: Context,
    service: Annotated[NoteResendService, Depends(resend_service)],
) -> NoteResendOutput:
    with task_run(
        TASK_RESEND,
        run_id=ctx.workflow_run_id,
        attempt=ctx.retry_count + 1,
        note_id=input.note_id,
        resend_key=input.resend_key,
    ) as run:
        try:
            output = service.resend(uuid.UUID(input.note_id), input.resend_key)
        except NoteNotFoundError as exc:
            run.finish(status=FAILED, reason_code=ReasonCode.NOTE_NOT_FOUND.value)
            raise NonRetryableException(str(exc)) from exc
        except ResendKeyReusedError as exc:
            run.finish(status=FAILED, reason_code=ReasonCode.KEY_REUSED.value)
            raise NonRetryableException(str(exc)) from exc
        except ResendInProgressError:
            run.finish(status=FAILED, reason_code=ReasonCode.CLAIM_IN_PROGRESS.value)
            raise
        except NetchatHTTPError as exc:
            run.finish(status=FAILED, reason_code=ReasonCode.NETCHAT_ERROR.value)
            if not exc.retryable:  # 4xx: wrong token or channel, retrying will not help
                raise NonRetryableException(f"netchat rejected the message: {exc}") from exc
            raise
        except NetchatConnectionError:
            run.finish(status=FAILED, reason_code=ReasonCode.NETCHAT_ERROR.value)
            raise
        except PostgresQueryError as exc:
            run.finish(status=FAILED, reason_code=ReasonCode.DATABASE_ERROR.value)
            if not (exc.retryable or exc.timed_out):
                raise NonRetryableException(f"query failed (sqlstate {exc.sqlstate})") from exc
            raise
        except PostgresError:
            run.finish(status=FAILED, reason_code=ReasonCode.DATABASE_ERROR.value)
            raise
        run.finish(
            status=output.status.value,
            reason_code=output.reason_code.value,
            post_id=output.post_id,
        )
        return output
