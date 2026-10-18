import pytest

from app.knowledge.index import Index, index_tokens


@pytest.mark.parametrize("text,expected", [
    ("10.10.2.1", ["10.10.2.1"]),                                              # octet một chữ số không còn bị bỏ
    ("10.60.172.0/24", ["10.60.172.0/24", "10.60.172.0"]),                     # có cả dạng không /độ dài
    ("route 10.60.170.0 24", ["10.60.170.0", "route", "24"]),                  # kiểu Huawei: IP và độ dài cách nhau
])
def test_ip_addresses_stay_whole(text, expected):
    assert sorted(index_tokens(text)) == sorted(expected)


def test_compound_names_keep_the_whole_name_and_the_parts():
    tokens = index_tokens("vrf context VRF_APP_BSS_T5_PRI")
    assert "vrf_app_bss_t5_pri" in tokens and {"app", "bss", "t5", "pri"} <= set(tokens)
    dotted = index_tokens("HLC9106.IT.C3172.CSW01")
    assert "hlc9106.it.c3172.csw01" in dotted and "csw01" in dotted


def test_vietnamese_text_is_folded_like_before():
    assert index_tokens("Quy tắc 1 Node đồng thời") == ["quy", "tac", "node", "dong", "thoi"]


def test_five_part_numbers_and_trailing_full_stop():
    assert "1.2.3.4" not in index_tokens("version 1.2.3.4.5")                  # số phiên bản/OID không phải IP
    assert index_tokens("đến 10.60.170.0.") == ["10.60.170.0", "den"]          # dấu chấm cuối câu không dính vào IP


def test_search_finds_the_exact_ip_and_the_exact_vrf_ahead_of_near_misses():
    passages = [{"kind": "MOP", "ref": "a", "title": "t", "text": "ip route 10.60.170.0/24 10.29.88.145 name X"},
                {"kind": "MOP", "ref": "b", "title": "t", "text": "ip route 10.60.170.0/24 10.29.88.146 name X"},
                {"kind": "MOP", "ref": "c", "title": "t", "text": "vrf context VRF_APP_BSS_T6_PRI"},
                {"kind": "MOP", "ref": "d", "title": "t", "text": "vrf context VRF_APP_BSS_T5_PRI"}]
    index = Index(passages)
    assert index.search("10.29.88.145", k=2)[0]["ref"] == "a"
    assert [h["ref"] for h in index.search("10.29.88.145", k=2)] == ["a"]       # .146 không còn là gần đúng
    assert index.search("VRF_APP_BSS_T5_PRI", k=1)[0]["ref"] == "d"
