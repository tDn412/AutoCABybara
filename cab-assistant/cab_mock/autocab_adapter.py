"""Narrow server-to-server client for the AutoCAB BO advisor API."""
import json
import hashlib
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class AutoCABUnavailable(RuntimeError):
    pass


def configured():
    return bool(os.getenv("AUTOCAB_ADVISOR_URL", "").strip() and os.getenv("AUTOCAB_ADVISOR_TOKEN", "").strip())


def review_schema():
    return _get('/api/v1/review-schema')


def validate_review(body):
    return _request('/api/v1/validate-review', body)


def _request(path, payload, extra_headers=None):
    base_url = os.getenv("AUTOCAB_ADVISOR_URL", "").strip().rstrip("/")
    token = os.getenv("AUTOCAB_ADVISOR_TOKEN", "").strip()
    if not base_url or not token:
        raise AutoCABUnavailable("AutoCAB advisor chưa được cấu hình trên server BO.")
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        base_url + path, data=body, method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", **(extra_headers or {})},
    )
    try:
        with urlopen(request, timeout=12) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            detail = json.loads(error.read().decode("utf-8")).get("detail")
        except Exception:
            detail = None
        if error.code in (400, 422):
            raise ValueError(str(detail or 'Dữ liệu nhập không hợp lệ.')) from error
        raise AutoCABUnavailable(detail or f"AutoCAB advisor trả HTTP {error.code}.") from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise AutoCABUnavailable("Không kết nối được AutoCAB advisor.") from error


def _get(path):
    base_url = os.getenv("AUTOCAB_ADVISOR_URL", "").strip().rstrip("/")
    token = os.getenv("AUTOCAB_ADVISOR_TOKEN", "").strip()
    request = Request(base_url + path, headers={"Authorization": "Bearer " + token})
    try:
        with urlopen(request, timeout=3) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as error:
        raise AutoCABUnavailable("Không lấy được trạng thái xử lý từ AutoCAB advisor.") from error


def enqueue(snapshot, review=None):
    review = review or {}
    saved = _request("/api/v1/bo-snapshots", snapshot)
    advisory_request = {
        "snapshot_id": saved["snapshot_id"], "expected_source_revision": saved["source_revision"],
        "review_revision": review.get('revision', 0), "stages": ["LINT", "CAB_RULES", "LLM", "IMPACT"],
        "confirmed_fields": review.get('fields', {}), "step_corrections": review.get('steps', {}),
        "topology": review.get('topology'), "confirmed_effects": review.get('effects', {}),
    }
    return _request(
        "/api/v1/advisory-jobs", advisory_request,
        {"Idempotency-Key": hashlib.sha256(json.dumps(advisory_request, sort_keys=True).encode()).hexdigest()},
    )


def get_job(job_id):
    return _get(f"/api/v1/advisory-jobs/{job_id}")


def evaluate(snapshot):
    job = enqueue(snapshot)
    deadline = time.monotonic() + 12
    while job.get("status") in {"QUEUED", "RUNNING"} and time.monotonic() < deadline:
        time.sleep(0.1)
        job = get_job(job["job_id"])
    if job.get("status") == "COMPLETE" and job.get("advisory"):
        return job["advisory"]
    if job.get("status") == "FAILED":
        raise AutoCABUnavailable("AutoCAB advisor không hoàn tất được phân tích.")
    raise AutoCABUnavailable("AutoCAB advisor vẫn đang xử lý; thử cập nhật lại sau.")
