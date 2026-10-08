from datetime import datetime, timedelta, timezone
from app.impact.conflict_detector import ConflictDetector
from app.impact.models import (
    ChangeAction,
    ChangePriority,
    ChangeRequest,
    ChangeStatus,
    ImpactState,
    RiskLevel,
    TargetType,
)


def make_cr(cr_id: str, host_id: str, reason: str = "Host maintenance reboot") -> ChangeRequest:
    return ChangeRequest(
        id=cr_id,
        action=ChangeAction.REBOOT,
        target_type=TargetType.HOST,
        target_id=host_id,
        start_time=datetime(2026, 9, 3, 1, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 9, 3, 2, 0, tzinfo=timezone.utc),
        requested_by="sre-team",
        owner_team="Compute-Infra",
        priority=ChangePriority.MEDIUM,
        risk_level=RiskLevel.MEDIUM,
        status=ChangeStatus.PENDING,
        reason=reason,
        rollback_plan="Reboot host again or failover VMs gracefully",
        parameters={"recovery_seconds": 300},
    )


def test_conflict_detector_identifies_payment_quorum_conflict(graph_repository):
    detector = ConflictDetector(graph_repository)
    cr1 = make_cr("CR-001", "host:compute-17")
    cr2 = make_cr("CR-002", "host:compute-22")

    queue = detector.build_review_queue([cr1, cr2])

    assert queue.total_count == 2
    assert len(queue.conflict_groups) == 1

    group = queue.conflict_groups[0]
    assert set(group.cr_ids) == {"CR-001", "CR-002"}
    assert group.single_states["CR-001"] == ImpactState.DEGRADED
    assert group.single_states["CR-002"] == ImpactState.DEGRADED
    assert group.combined_state == ImpactState.UNAVAILABLE
    assert group.risk_level == "CRITICAL"
    assert group.recommended_action == "STAGGER"
    assert group.recommended_buffer_minutes == 15
    assert group.staggered_schedule is not None
    assert "CR-001" in group.staggered_schedule
    assert "CR-002" in group.staggered_schedule

    # Both CRs should be triaged as RED due to the critical conflict group
    item_map = {it.cr_id: it for it in queue.items}
    assert item_map["CR-001"].triage_status == "RED"
    assert item_map["CR-002"].triage_status == "RED"
    assert queue.red_count == 2


def test_conflict_detector_handles_independent_safe_crs(graph_repository):
    detector = ConflictDetector(graph_repository)
    # compute-35 hosts payment-03 and billing-01
    cr3 = make_cr("CR-003", "host:compute-35")

    queue = detector.build_review_queue([cr3])
    assert queue.total_count == 1
    # Only 1 CR, so no conflict groups formed
    assert len(queue.conflict_groups) == 0
    item = queue.items[0]
    # compute-35 reboot causes Billing to be unavailable (single instance)
    assert item.single_impact == ImpactState.UNAVAILABLE
    assert item.triage_status == "RED"


def test_missing_inventory_target_remains_visible_and_requires_review(graph_repository):
    detector = ConflictDetector(graph_repository)
    queue = detector.build_review_queue([make_cr("CR-MISSING", "host:not-in-inventory")])

    assert queue.total_count == 1
    item = queue.items[0]
    assert item.single_impact == ImpactState.UNKNOWN
    # The minimal MOP fixture is itself rejected, so RED takes precedence;
    # the missing inventory target must at least never become GREEN.
    assert item.triage_status in {"YELLOW", "RED"}
    assert item.recommendation in {"REQUIRES_BO_REVIEW", "REQUIRES_HUMAN_APPROVAL"}
    assert queue.green_count == 0


def test_stagger_uses_requested_dates_and_recovery_buffer(graph_repository):
    detector = ConflictDetector(graph_repository)
    start = datetime(2026, 10, 7, 1, tzinfo=timezone.utc)
    crs = [make_cr("CR-001", "host:compute-17"), make_cr("CR-002", "host:compute-22")]
    for cr in crs:
        cr.start_time = start
        cr.end_time = start + timedelta(hours=1)
    schedule = detector.build_review_queue(crs).conflict_groups[0].staggered_schedule
    assert schedule["CR-001"]["start_time"] == start.isoformat()
    assert schedule["CR-002"]["start_time"] == (start + timedelta(hours=1, minutes=15)).isoformat()


def test_stagger_does_not_start_before_a_requested_window(graph_repository):
    detector = ConflictDetector(graph_repository)
    early = make_cr("CR-001", "host:compute-17")
    late = make_cr("CR-002", "host:compute-22")
    late.start_time = early.start_time + timedelta(hours=4)
    late.end_time = late.start_time + timedelta(hours=1)
    schedule = detector._compute_stagger([early, late])
    assert schedule[late.id]["start_time"] == late.start_time.isoformat()


def test_conflict_component_has_stable_breadth_first_order(graph_repository):
    detector = ConflictDetector(graph_repository)
    crs = [make_cr(cid, "host:compute-17") for cid in ["CR-004", "CR-003", "CR-001", "CR-002"]]
    group = detector.build_review_queue(crs).conflict_groups[0]
    assert group.cr_ids == ["CR-004", "CR-001", "CR-002", "CR-003"]
