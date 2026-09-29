"""Deterministic fake providers. This module has no network or SSH client."""
import re
from datetime import datetime, timezone

SCENARIOS = {"normal": "Bình thường", "warning": "Có bất thường", "offline": "Mất kết nối"}


def now():
    return datetime.now(timezone.utc).isoformat()


class MockIpms:
    def collect(self, nodes, scenario):
        output = []
        for i, node in enumerate(nodes):
            cpu = 92 if scenario == "warning" and i == 0 else 23 + i * 3 % 25
            output.append({**node, "origin": "MOCK", "observed_at": now(),
                           "status": "ERROR" if scenario == "offline" else "OK",
                           "cpu": None if scenario == "offline" else cpu,
                           "memory": None if scenario == "offline" else 41 + i * 2 % 20,
                           "alarms": [] if scenario != "warning" or i != 0 else ["CPU cao: 92% (giả lập)", "Uplink dự phòng down (giả lập)"],
                           "backup": "UNKNOWN" if scenario == "offline" else ("STALE" if scenario == "warning" and i == 0 else "MOCK_AVAILABLE")})
        return output


def permitted(step):
    # Closed list for the demo. Read candidates outside it stay UNKNOWN.
    c = " ".join(step["command"].lower().split())
    return (step["kind"] == "READ_CANDIDATE" and c in {
        "show system resources", "show processes cpu", "show processes memory",
        "show running-config", "show int brief", "show interface brief", "show logging"
    } and step["node"] != "Chung / chưa xác định")


class MockVipa:
    def run(self, steps, nodes, scenario, metrics=None):
        results = []
        first = nodes[0]["name"] if nodes else ""
        metrics_by_name = {item["name"]: item for item in (metrics or [])}
        for step in steps:
            if step["phase"] != "before":
                continue
            state, raw, reason = "UNKNOWN", "", "Lệnh chưa có bộ giả lập hoặc điều kiện chưa được hỗ trợ."
            if step["kind"] == "WRITE":
                state, reason = "BLOCKED", "Lệnh ghi cấu hình bị chặn."
            elif step["kind"] in ("MANUAL", "SESSION"):
                state, reason = "MANUAL_REVIEW", "Bước thủ công / thiết lập phiên, không giả lập thực thi."
            elif not permitted(step):
                reason = "Ngoài danh mục lệnh mô phỏng hoặc chưa xác định node."
            elif scenario == "offline":
                state, reason = "ERROR", "VIPA giả lập timeout; không có bằng chứng, không trả PASS."
            else:
                node_metrics = metrics_by_name.get(step["node"], {})
                cpu = node_metrics.get("cpu")
                memory = node_metrics.get("memory")
                # Keep direct MockVipa use deterministic for callers that do not
                # provide the IPMS snapshot. simulate() always supplies it.
                if cpu is None:
                    cpu = 92 if scenario == "warning" and step["node"] == first else 28
                if memory is None:
                    memory = 46
                command = " ".join(step["command"].lower().split())
                if command in ("show system resources", "show processes cpu", "show processes memory"):
                    raw = f"[MOCK OUTPUT — KHÔNG LẤY TỪ THIẾT BỊ]\nCPU usage: {cpu}%\nMemory usage: {memory}%"
                elif "running-config" in command:
                    raw = "[MOCK OUTPUT]\nhostname " + step["node"] + "\n! cấu hình minh họa, không phải cấu hình thực"
                elif command == "show logging":
                    raw = "[MOCK OUTPUT]\nDEMO: no recent system errors"
                else:
                    raw = "[MOCK OUTPUT]\nEthernet1/1 up up\nEthernet1/2 up up"
                expected = step["expected"].strip()
                metric = re.fullmatch(r"(CPU|MEM)\s*(<=|>=|<|>)\s*(\d+(?:\.\d+)?)\s*%\s*:? *", expected, re.I)
                if metric:
                    value = cpu if metric[1].upper() == "CPU" else memory
                    limit = float(metric[3])
                    passed = {"<": value < limit, ">": value > limit, "<=": value <= limit, ">=": value >= limit}[metric[2]]
                    state = "PASS" if passed else "FAIL"
                    reason = f"{metric[1].upper()} giả lập {value}% so với {metric[2]} {limit:g}%."
                elif expected.upper() == "NOT NULL":
                    state, reason = "PASS", "Output giả lập không rỗng; chưa xác nhận tính đúng của cấu hình."
                else:
                    reason = "Có output giả lập nhưng điều kiện chưa đủ rõ hoặc chưa có evaluator tương ứng."
            results.append({"step_id": step["id"], "node": step["node"], "command": step["command"],
                            "expected": step["expected"], "source": step["source"], "status": state,
                            "output": raw, "reason": reason, "origin": "MOCK", "observed_at": now()})
        return results


def simulate(mop, scenario):
    if scenario not in SCENARIOS:
        raise ValueError("Tình huống giả lập không hợp lệ.")
    metrics = MockIpms().collect(mop["nodes"], scenario)
    results = MockVipa().run(mop["steps"], mop["nodes"], scenario, metrics)
    counts = {s: sum(r["status"] == s for r in results) for s in ["PASS", "FAIL", "UNKNOWN", "ERROR", "BLOCKED", "MANUAL_REVIEW"]}
    return {"created_at": now(), "scenario": scenario, "scenario_label": SCENARIOS[scenario],
            "origin": "MOCK", "file_hash": mop["hash"], "counts": counts,
            "results": results, "metrics": metrics,
            "verdict": "MANUAL_REVIEW", "message": "Kết quả mô phỏng phục vụ thử nghiệm. CAB cần xem xét; không phê duyệt GNOC."}
