# -*- coding: utf-8 -*-
"""本单专属断言探针。工单三条 AC 在通用 verify 里没有对应组：
  AC3 = 第④步执行后被交接员工名下未完成待办数为 0
  AC4 = 未启用企业微信时第⑤步自动跳过
  AC5 = 遗留未转交数大于 0 时第⑦步无法完成
"""
import engine as E

BASE_PAY = {"checklist_all_confirmed": True}
S02_PAY = dict(BASE_PAY, **{"按清单类别分配的接手人（可多人）": "会员企业→甲；线索→乙；商机→甲；SOP→丙；文档→乙"})


def _to_s04(pending=7, wx=False):
    i = E.on_event(E.make_event(pending_count=pending, wx_enabled=wx))
    E.complete_step(i, "S01", BASE_PAY)
    E.complete_step(i, "S02", S02_PAY)
    E.complete_step(i, "S03", BASE_PAY)
    return i


def workdone():
    rows = []
    E.reset_mock()
    i = _to_s04(7)
    before = E.pending_left(i)
    ok, code, _ = E.complete_step(i, "S04", dict(BASE_PAY, **{"转交数量": 7}))
    after = E.pending_left(i)
    n1 = len(E.mock_calls("todo.batch_transfer"))
    n2 = len(E.mock_calls("crm.owner_change"))
    rows.append(("P01 转交前待办数=7、转交 7 条后待办数=0", before == 7 and ok and after == 0,
                 "转交前=%d 转交后=%d code=%s" % (before, after, code)))
    rows.append(("P02 两个桩接口各被调用恰好 1 次", n1 == 1 and n2 == 1,
                 "todo.batch_transfer=%d 次 / crm.owner_change=%d 次" % (n1, n2)))
    E.reset_mock()
    i2 = _to_s04(7)
    ok2, code2, d2 = E.complete_step(i2, "S04", dict(BASE_PAY, **{"转交数量": 5}))
    left2 = E.pending_left(i2)
    rows.append(("P03 反证：只转交 5/7 被拒且待办仍为 7", (not ok2) and code2 == "custom_guard_failed" and left2 == 7,
                 "code=%s detail=%s 剩余=%d" % (code2, d2, left2)))
    i3 = _to_s04(0)
    ok3, code3, _ = E.complete_step(i3, "S04", dict(BASE_PAY, **{"转交数量": 0}))
    rows.append(("P04 边界：名下本就 0 条时转交 0 应通过", ok3, "code=%s" % code3))
    return rows


def cond_skip():
    """AC4：wx_enabled=False 必须 skipped；True 必须仍 pending（反向对照）。"""
    i_off = E.on_event(E.make_event(wx_enabled=False))
    i_on = E.on_event(E.make_event(wx_enabled=True))
    s_off, s_on = E.step_of(i_off, "S05"), E.step_of(i_on, "S05")
    rows = [
        ("P05 未启用企业微信时第⑤步 skipped", s_off["status"] == "skipped",
         "wx=False -> status=%s" % s_off["status"]),
        ("P06 跳过原因逐字等于模板声明", s_off.get("skip_reason") == "未启用企业微信，客户继承步骤自动跳过",
         "原因=%r" % s_off.get("skip_reason")),
        ("P07 反证：启用企业微信时第⑤步仍 pending", s_on["status"] == "pending",
         "wx=True -> status=%s" % s_on["status"]),
    ]
    ok, code, _ = E.complete_step(i_off, "S05", BASE_PAY)
    rows.append(("P08 已跳过的第⑤步不能再被完成", (not ok) and code == "step_not_pending",
                 "code=%s" % code))
    return rows


def leftover():
    """AC5：遗留 >0 时第⑦步无法完成；=0 可完成；不填字段被门禁拦。"""
    rows = []
    i = _to_s04(3)
    E.complete_step(i, "S04", dict(BASE_PAY, **{"转交数量": 3}))
    ok, code, d = E.complete_step(i, "S07", dict(BASE_PAY, **{"遗留未转交数": 2}))
    st = E.step_of(i, "S07")["status"]
    rows.append(("P09 遗留=2 时第⑦步被拒且仍 pending", (not ok) and code == "custom_guard_failed" and st == "pending",
                 "code=%s detail=%s status=%s" % (code, d, st)))
    ok2, code2, _ = E.complete_step(i, "S07", dict(BASE_PAY, **{"遗留未转交数": 0}))
    rows.append(("P10 遗留=0 时第⑦步可完成", ok2 and code2 == "ok" and E.step_of(i, "S07")["status"] == "done",
                 "code=%s status=%s" % (code2, E.step_of(i, "S07")["status"])))
    i2 = _to_s04(1)
    E.complete_step(i2, "S04", dict(BASE_PAY, **{"转交数量": 1}))
    ok3, code3, _ = E.complete_step(i2, "S07", BASE_PAY)
    rows.append(("P11 边界：不填遗留字段被门禁拦（不当 0）", (not ok3) and code3 == "missing_required_fields",
                 "code=%s" % code3))
    return rows


PROBES = {"workdone": workdone, "cond_skip": cond_skip, "leftover": leftover}
