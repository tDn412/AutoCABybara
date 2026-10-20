"""Configuration stanzas in Execute: which commands close them, and how enclosed subcommands are classified."""
import pytest

from app.compat.bo_parser import classify_without_action, is_write_block_end, is_write_block_start


@pytest.mark.parametrize("command", ["end", "exit all", "return", "commit", "commit and-quit", "write memory", "save"])
def test_commands_that_leave_configuration_mode_close_the_stanza(command):
    assert is_write_block_end(command)


@pytest.mark.parametrize("command", ["exit", "  exit  ", "next", "quit"])
def test_leaving_a_sub_mode_keeps_the_stanza_open(command):
    # CR 531861: `interface nve1 … exit` then `evpn / vni … / rd auto / route-target …` until `end`
    assert not is_write_block_end(command)


def test_subcommands_inside_an_open_stanza_are_changes():
    assert is_write_block_start("configure terminal")
    for command in ("evpn", "vni 1910242 l2", "rd auto", "route-target import 65101:1910242"):
        phase, action_class, evidence, _ = classify_without_action(command, "change", True, write_block_active=True)
        assert (phase, action_class, evidence) == ("change", "CHANGE", "RULE_WRITE_BLOCK")


def test_subcommand_outside_a_stanza_stays_unresolved():
    phase, _, evidence, _ = classify_without_action("rd auto", "change", True, write_block_active=False)
    assert (phase, evidence) == ("unknown", "RULE_FALLBACK_UNRESOLVED")


def test_show_after_a_change_is_still_a_postcheck_inside_a_stanza():
    phase, _, evidence, _ = classify_without_action("show vlan id 242", "change", True, write_block_active=True)
    assert (phase, evidence) == ("after", "RULE_SEQUENCE")


# --- values that are not placeholders, and formulas that only point to another cell (real CRs 531861, 582034, 603307)

import openpyxl

from app.compat.bo_parser import resolve_reference_formulas
from app.parsers.manual_contract import value_state


@pytest.mark.parametrize("value,state", [
    ("CONTAIN @{OldNextHop}", "EXTRACTED"),          # VIPA run-time variable
    ("CONTAIN {master}[edit]", "EXTRACTED"),         # JunOS routing-engine prompt
    ("CONTAIN {backup:1}", "EXTRACTED"),
    ("ip route-static <IP> 255.255.255.0", "PLACEHOLDER"),
    ("CONTAIN {NEXT_HOP}", "PLACEHOLDER"),
    ("=D20&E20", "UNEVALUATED_FORMULA"),
])
def test_value_states(value, state):
    assert value_state(value) == state


def test_reference_formulas_take_the_referenced_value_and_computed_ones_stay():
    book = openpyxl.Workbook()
    execute = book.active
    execute.title = "Execute"
    other = book.create_sheet("Check Before Change")
    execute["D20"], execute["E5"], execute["E6"] = "show ip route", "=D20", "=AB12"
    execute["AB12"] = "=$D$20"                         # reference to a reference
    execute["E7"], execute["E8"] = "='Check Before Change'!B2", "=D20&\" vrf X\""
    other["B2"] = "show version"
    resolve_reference_formulas(book)
    assert (execute["E5"].value, execute["E6"].value, execute["E7"].value) == ("show ip route", "show ip route", "show version")
    assert execute["E8"].value.startswith("=")


def test_quoted_regex_in_a_command_is_not_a_placeholder():
    from app.mop.linter import MOPLinter
    from app.mop.models import MOPStep, MOPStepType
    command = 'set event-options policy p attributes-match PIC.message matches "FI: Cell un.*t [4-6][0-9]{4}|EPM[0-1]:.*eQ"'
    assert value_state(command) == "EXTRACTED"
    step = MOPStep(step_no=1, step_type=MOPStepType.EXECUTION, title="t", command=command, target="PE01", expected_output="ok")
    assert MOPLinter()._lint_placeholders(step, command) == []
    assert MOPLinter()._lint_placeholders(step, "set route [NEXT_HOP]")
