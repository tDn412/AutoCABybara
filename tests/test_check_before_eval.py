import pytest
from app.advisor.check_before_eval import (
    _smart_heuristic_evaluate,
    evaluate_cr_check_before,
    CheckBeforeEvaluationResponse,
)


def test_smart_heuristic_cpu():
    verdict, reason, quote = _smart_heuristic_evaluate(
        command="show system resources",
        expected="CPU <= 80%",
        output="CPU usage: 28%\nMemory usage: 45%",
        node="HAN-GW-01",
    )
    assert verdict == "PASS"
    assert "28%" in reason
    assert "CPU usage: 28%" in quote


def test_smart_heuristic_cpu_fail():
    verdict, reason, quote = _smart_heuristic_evaluate(
        command="show system resources",
        expected="CPU <= 80%",
        output="CPU usage: 95%\nMemory usage: 45%",
        node="HAN-GW-01",
    )
    assert verdict == "FAIL"
    assert "95%" in reason


def test_smart_heuristic_interface():
    verdict, reason, quote = _smart_heuristic_evaluate(
        command="show int brief",
        expected="UP/UP",
        output="Ethernet1/1 up up\nEthernet1/2 up up",
        node="SW-01",
    )
    assert verdict == "PASS"


def test_smart_heuristic_interface_down():
    verdict, reason, quote = _smart_heuristic_evaluate(
        command="show int brief",
        expected="UP/UP",
        output="Ethernet1/1 DOWN DOWN",
        node="SW-01",
    )
    assert verdict == "FAIL"


def test_smart_heuristic_bgp():
    verdict, reason, quote = _smart_heuristic_evaluate(
        command="display bgp peer",
        expected="Established",
        output="BGP peer 10.1.1.1 State: Established",
        node="HAN-GW-01",
    )
    assert verdict == "PASS"
    assert "Established" in quote


def test_evaluate_cr_check_before():
    mock_mop = {
        "hash": "hash123",
        "nodes": [{"name": "HAN-GW-01", "ip": "10.0.0.1"}],
        "steps": [
            {
                "id": "s1",
                "uid": "s1",
                "source_phase": "before",
                "phase": "before",
                "node": "HAN-GW-01",
                "command": "show system resources",
                "expected": "CPU <= 80%",
                "action": "Check CPU",
                "source": "Sheet1!A1",
            },
            {
                "id": "s2",
                "uid": "s2",
                "source_phase": "change",
                "phase": "change",
                "node": "HAN-GW-01",
                "command": "configure terminal",
                "expected": "—",
                "action": "Change config",
                "source": "Sheet1!A2",
            },
        ],
    }

    res = evaluate_cr_check_before("CR_TEST_01", mock_mop)
    assert isinstance(res, CheckBeforeEvaluationResponse)
    assert res.cr_id == "CR_TEST_01"
    assert res.total_steps == 1  # Only before step
    assert res.items[0].node == "HAN-GW-01"
    assert res.items[0].command == "show system resources"


def test_missing_capture_is_inconclusive_not_fail_or_pass():
    from app.advisor.check_before_eval import evaluate_single_step
    item = evaluate_single_step("CR-1", "rev1", {"uid": "s1", "node": "PE1", "command": "show bgp summary",
                                                  "expected": "Established"}, "")
    assert item.verdict == "INCONCLUSIVE"
