# -*- coding: utf-8 -*-
"""AC2 / AC3 / AC4 / AC5 集成测试。虚构员工与虚构企业，不含真实个人信息。"""
import copy
import json
import os
import sys
from datetime import datetime

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E  # noqa: E402

SHIPPED = os.path.join(ROOT, "sop", "templates", "offboarding.json")
OWNER = E.SPEC["smoke_owner"]

# 手写字面量，不读引擎常量。基准：2026-07-01（周三）09:30 发起；最后工作日 2026-07-15。
WANT_DUE = {
    "S01": "2026-07-01T09:30",   # 1 个工作日（含当日）
    "S02": "2026-07-01T09:30",
    "S03": "2026-07-03T09:30",   # 3 个工作日：周三1 周四2 周五3
    "S04": "2026-07-01T09:30",
    "S05": "2026-07-01T09:30",
    "S06": "2026-07-15T09:00",   # 最后工作日当天
    "S07": "—",                  # 无固定时限
}


def inst(**kw):
    return E.on_event(E.make_event(**kw))


def to_s04(i):
    """把 S01~S03 走完（S03 需接手人已阅），进入第④步。"""
    assert E.complete_step(i, "S01", {"checklist_all_confirmed": True})[0]
    assert E.complete_step(i, "S02", {"checklist_all_confirmed": True,
                                      "按清单类别分配的接手人（可多人）": "会员企业→甲；商机→乙"})[0]
    assert E.complete_step(i, "S03", {"checklist_all_confirmed": True})[0]
    return i


# ---------------- AC2 ----------------
def test_ac2_event_creates_instance_with_seven_steps():
    i = inst()
    assert i["bind"] == "staff" and i["bind_id"] == "ST-2026-0001"
    assert len(i["steps"]) == 7
    assert i["owner_role"] == "运营主管"


def test_ac2_first_step_assigned_to_site_ops_supervisor():
    """AC2 的判据点：第①步派给该员工所在会所的运营主管。"""
    i = inst()
    assert i["steps"][0]["step_id"] == "S01"
    assert i["steps"][0]["assignee"] == OWNER


def test_ac2_supervisor_comes_from_event():
    """反向对照：换一个会所主管，第①步必须跟着换。写死常量时这条会红。"""
    i = inst(owner="虚拟运营主管乙")
    assert i["steps"][0]["assignee"] == "虚拟运营主管乙"


def test_ac2_missing_supervisor_raises():
    with pytest.raises(ValueError, match="site_ops_supervisor_missing"):
        E.on_event(E.make_event(owner=""))


def test_ac2_due_times_equal_handwritten_table():
    i = inst()
    assert {s["step_id"]: s["due_at"] for s in i["steps"]} == WANT_DUE


@pytest.mark.parametrize("sid,want", sorted(WANT_DUE.items()))
def test_ac2_each_step_due_individually(sid, want):
    assert E.step_of(inst(), sid)["due_at"] == want


def test_ac2_s06_uses_last_working_day_not_trigger_day():
    """边界：S06 必须在最后工作日当天，而不是发起日后 1 天。"""
    i = inst(last_day=datetime(2026, 7, 29, 0, 0))
    assert E.step_of(i, "S06")["due_at"] == "2026-07-29T09:00"
    assert E.step_of(i, "S01")["due_at"] == "2026-07-01T09:30"


def test_ac2_shipped_json_and_csv():
    import csv
    t = json.load(open(SHIPPED, encoding="utf-8"))
    assert len(t["steps"]) == 7 and t["trigger"]["event"] == "staff.offboarding_started"
    assert t["cancel_on"] == "staff.offboarding_cancelled"
    rows = list(csv.DictReader(open(os.path.join(ROOT, "docs", "steps.csv"), encoding="utf-8")))
    assert {r["step_id"]: r["expected_due"] for r in rows} == WANT_DUE


# ---------------- AC3：第④步执行后未完成待办数为 0 ----------------
def test_ac3_transfer_clears_all_pending():
    i = to_s04(E.reset_mock() or inst(pending_count=7))
    assert E.pending_left(i) == 7
    ok, code, d = E.complete_step(i, "S04", {"checklist_all_confirmed": True, "转交数量": 7})
    assert ok, (code, d)
    assert E.pending_left(i) == 0


def test_ac3_partial_transfer_rejected():
    """反向对照：只转交 5/7 必须被拒——否则「全部转交」这条没有被测。"""
    i = to_s04(inst(pending_count=7))
    ok, code, d = E.complete_step(i, "S04", {"checklist_all_confirmed": True, "转交数量": 5})
    assert not ok and code == "custom_guard_failed"
    assert d == {"转交数量": 5, "应转交": 7}
    assert E.step_of(i, "S04")["status"] == "pending"
    assert E.pending_left(i) == 7


def test_ac3_two_mock_apis_called_exactly_once():
    E.reset_mock()
    i = to_s04(inst(pending_count=4))
    E.complete_step(i, "S04", {"checklist_all_confirmed": True, "转交数量": 4})
    assert len(E.mock_calls("todo.batch_transfer")) == 1
    assert len(E.mock_calls("crm.owner_change")) == 1
    assert len(E.mock_calls()) == 2


def test_ac3_zero_pending_staff_passes_with_zero():
    """边界：名下本来就没有待办时，转交数量 0 也必须通过。"""
    i = to_s04(inst(pending_count=0))
    ok, code, _ = E.complete_step(i, "S04", {"checklist_all_confirmed": True, "转交数量": 0})
    assert ok, code


# ---------------- AC4：未启用企业微信时第⑤步自动跳过 ----------------
def test_ac4_wx_disabled_skips_s05():
    i = inst(wx_enabled=False)
    s = E.step_of(i, "S05")
    assert s["status"] == "skipped"
    assert s["skip_reason"] == "未启用企业微信，客户继承步骤自动跳过"
    assert "S05" in i["skipped"]


def test_ac4_wx_enabled_keeps_s05_pending():
    """反向对照：启用时必须生成，否则「未启用才跳过」不可区分。"""
    i = inst(wx_enabled=True)
    assert E.step_of(i, "S05")["status"] == "pending"


def test_ac4_skipped_step_cannot_be_completed():
    i = inst(wx_enabled=False)
    ok, code, _ = E.complete_step(i, "S05", {"checklist_all_confirmed": True})
    assert not ok and code == "step_not_pending"


def test_ac4_shipped_json_marks_s05_conditional():
    t = json.load(open(SHIPPED, encoding="utf-8"))
    s05 = [s for s in t["steps"] if s["id"] == "S05"][0]
    assert s05["conditional"] == {"key": "wx_enabled", "expect": True}
    assert s05["skip_reason"]


# ---------------- AC5：遗留未转交数 > 0 时第⑦步无法完成 ----------------
def test_ac5_leftover_blocks_s07():
    i = to_s04(inst(pending_count=3))
    E.complete_step(i, "S04", {"checklist_all_confirmed": True, "转交数量": 3})
    ok, code, d = E.complete_step(i, "S07", {"checklist_all_confirmed": True, "遗留未转交数": 2})
    assert not ok and code == "custom_guard_failed"
    assert d == {"遗留未转交数": 2}
    assert E.step_of(i, "S07")["status"] == "pending"


def test_ac5_zero_leftover_allows_s07():
    i = to_s04(inst(pending_count=3))
    E.complete_step(i, "S04", {"checklist_all_confirmed": True, "转交数量": 3})
    ok, code, _ = E.complete_step(i, "S07", {"checklist_all_confirmed": True, "遗留未转交数": 0})
    assert ok, code
    assert E.step_of(i, "S07")["status"] == "done"


def test_ac5_missing_leftover_field_rejected():
    """边界：连字段都不填必须被门禁拦下，而不是当成 0。"""
    i = to_s04(inst(pending_count=3))
    E.complete_step(i, "S04", {"checklist_all_confirmed": True, "转交数量": 3})
    ok, code, _ = E.complete_step(i, "S07", {"checklist_all_confirmed": True})
    assert not ok and code == "missing_required_fields"


# ---------------- 取消 ----------------
def test_cancel_makes_pending_cancelled():
    i = inst()
    E.cancel_instance(i, "离职撤销")
    assert i["status"] == "cancelled"
    assert E.pending_count(i) == 0
    assert E.step_of(i, "S05")["status"] == "skipped"   # 跳过态不被改写


def test_ac2_supervisor_comes_from_event_other():
    """反向对照第二条：换成第三个人同样跟着换。"""
    i = inst(owner="虚拟运营主管丙")
    assert i["steps"][0]["assignee"] == "虚拟运营主管丙"


def test_ac3_gate_rejects_empty_string():
    """边界：S02 接手人字段传空串必须被拒。"""
    i = inst()
    ok, code, _ = E.complete_step(i, "S02", {"checklist_all_confirmed": True,
                                             "按清单类别分配的接手人（可多人）": ""})
    assert not ok and code == "missing_required_fields", code
