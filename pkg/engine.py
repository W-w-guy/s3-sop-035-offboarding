# -*- coding: utf-8 -*-
"""S3-SOP-035 员工离职交接 · 模板引擎。

工单没有给多数步骤的绝对时间，只给「1 / 3 个工作日」这类相对时限，
唯一有绝对时间的是「最后工作日当天」——故 S06 用 start_day 口径。
条件步骤：S05 只在启用企业微信时生成。
硬约束：S04 必须把待办全部转交（遗留 != 0 不得通过），S07 遗留未转交数必须为 0。
"""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sopkernel as K  # noqa: E402

ROLE_SUP = "运营主管"
ROLE_STAFF = "离职员工"
ROLE_SYS = "系统管理员"


def guard_s04(payload, inst):
    """第④步：转交数量必须覆盖该员工名下全部未完成待办，否则不允许进入下一步。"""
    n = int(payload.get("转交数量") or 0)
    want = int(inst["ctx"].get("staff_pending_init") or 0)
    if n != want:
        return False, {"转交数量": n, "应转交": want}
    return True, {}


def guard_s07(payload, inst):
    """第⑦步：遗留未转交数大于 0 时无法完成（AC5 的判据点）。"""
    left = int(payload.get("遗留未转交数") or 0)
    if left != 0:
        return False, {"遗留未转交数": left}
    return True, {}


SPEC = {
    "pid": 2596,
    "code": "S3-SOP-035",
    "template_id": "sop.templates.offboarding",
    "version": "1.0.0",
    "trigger_event": "staff.offboarding_started",
    "bind_object": "staff",
    "owner_role": ROLE_SUP,
    "owner_field": "site_ops_supervisor",
    "cancel_on": "staff.offboarding_cancelled",
    "roles": [ROLE_SUP, ROLE_STAFF, ROLE_SYS],
    "work": [9, 18],
    "holidays": [],
    "min_steps": 7,
    "base": datetime(2026, 7, 1, 9, 30),      # 虚构：周三 09:30 发起离职交接
    "smoke_owner": "虚拟运营主管甲",
    "metric": "交接完成天数 = 发起交接到最后工作日确认完成的天数",
    "steps": [
        {"id": "S01", "name": "生成交接清单", "role": ROLE_SUP, "support": [ROLE_SYS],
         "tmode": "workday", "basis": "trigger", "sla": 1,
         "sla_desc": "发起后 1 个工作日内完成",
         "outputs": ["名下会员企业：数量与明细链接", "名下线索：数量与明细链接",
                     "名下商机：数量与明细链接", "进行中的 SOP 待办：数量与明细链接",
                     "负责的知识文档：数量与明细链接"],
         "checklist": ["清单已核对", "五类对象是否都已列出数量与明细链接"]},
        {"id": "S02", "name": "指定接手人", "role": ROLE_SUP, "support": [],
         "tmode": "workday", "basis": "trigger", "sla": 1,
         "sla_desc": "发起后 1 个工作日内完成",
         "outputs": ["按清单类别分配的接手人（可多人）", "未分配项清单"],
         "checklist": ["每一类是否都有接手人", "接手人是否可多于一人"],
         "gate": ["按清单类别分配的接手人（可多人）"]},
        {"id": "S03", "name": "逐项交接说明", "role": ROLE_STAFF, "support": [ROLE_SUP],
         "tmode": "workday", "basis": "trigger", "sla": 3,
         "sla_desc": "发起后 3 个工作日内完成",
         "outputs": ["每家重点会员的交接说明（不少于 50 字）",
                     "每条在途商机的交接说明（不少于 50 字）", "接手人确认已阅"],
         "checklist": ["说明是否不少于 50 字", "接手人是否已确认已阅"]},
        {"id": "S04", "name": "执行批量转交", "role": ROLE_SUP, "support": [ROLE_SYS],
         "tmode": "workday", "basis": "trigger", "sla": 1,
         "sla_desc": "发起后 1 个工作日内完成",
         "outputs": ["转交数量", "调用的接口与返回（待办批量转交、CRM 负责人变更）"],
         "checklist": ["待办批量转交接口是否已调用", "CRM 负责人变更接口是否已调用"],
         "gate": ["转交数量"]},
        {"id": "S05", "name": "企业微信客户继承", "role": ROLE_SYS, "support": [ROLE_SUP],
         "tmode": "workday", "basis": "trigger", "sla": 1,
         "sla_desc": "发起后 1 个工作日内完成（条件步骤）",
         "outputs": ["客户继承结果", "继承客户数"],
         "checklist": ["是否已执行客户继承", "继承客户数是否已记录"],
         "cond": {"key": "wx_enabled", "expect": True},
         "skip_reason": "未启用企业微信，客户继承步骤自动跳过"},
        {"id": "S06", "name": "账号停用与权限回收", "role": ROLE_SYS, "support": [],
         "tmode": "start_day", "basis": "start_day", "sla": 0,
         "sla_desc": "最后工作日当天",
         "outputs": ["账号停用记录", "二次验证解绑记录", "导出与审批权限回收记录"],
         "checklist": ["账号已停用", "二次验证已解绑", "导出与审批权限已回收"]},
        {"id": "S07", "name": "主管确认", "role": ROLE_SUP, "support": [],
         "tmode": "none", "basis": "trigger", "sla": None,
         "sla_desc": "无固定时限：遗留未转交数为 0 时才可确认",
         "outputs": ["交接完成确认", "遗留问题清单", "遗留未转交数"],
         "checklist": ["遗留未转交数是否为 0", "遗留问题是否已记录"],
         "gate": ["遗留未转交数"]},
    ],
    "gates": {"S02": ["按清单类别分配的接手人（可多人）"],
              "S04": ["转交数量"],
              "S07": ["遗留未转交数"]},
    "guards": {"S04": guard_s04, "S07": guard_s07},
    "scripts": [
        {"id": "T01", "scene": "交接告知", "channel": "企业微信", "version": "正式版",
         "vars": ["企业名称", "联系人"],
         "body": "{联系人}您好，接下来{企业名称}的服务会由同事接手，"
                 "我会把在办事项逐条交接清楚，您这边不用重复说明情况。"},
        {"id": "T02", "scene": "接手引荐", "channel": "电话", "version": "正式版",
         "vars": ["企业名称", "联系人"],
         "body": "{联系人}您好，我是接手的同事。{企业名称}这边的情况我已经看过交接说明，"
                 "今天先跟您同步一下，后面有问题直接找我就行。"},
        {"id": "T03", "scene": "遗留问题补充", "channel": "企业微信", "version": "正式版",
         "vars": ["企业名称", "联系人"],
         "body": "{联系人}您好，{企业名称}还有两项事项我对接得不够清楚，"
                 "想再跟您确认一下细节，确认完我会写进交接记录里。"},
    ],
}

LAST_DAY = datetime(2026, 7, 15, 0, 0)   # 虚构：最后工作日（周三）

G = K.build(SPEC)
globals().update(G)

STEPS = G["STEPS"]; ROLES = G["ROLES"]; SCRIPTS = G["SCRIPTS"]; GATES = G["GATES"]
WORK = G["WORK"]; HOLIDAYS = G["HOLIDAYS"]; TRIGGER_EVENT = G["TRIGGER"]
BIND_OBJECT = G["BIND"]; OWNER_ROLE = G["OWNER_ROLE"]; CANCEL_ON = G["CANCEL_ON"]
TEMPLATE_ID = G["TPL_ID"]; TEMPLATE_VERSION = SPEC["version"]; CODE = G["CODE"]
METRIC = G["METRIC"]; BASE = SPEC["base"]; KX = K
OWNER_FIELD = SPEC["owner_field"]

_raw_complete = G["complete_step"]
cancel_instance = G["cancel_instance"]; refresh_due = G["refresh_due"]
step_of = G["step_of"]; rows = G["rows"]; fmt = K.fmt
evaluate_conditions = G["evaluate_conditions"]; skip_step = K.skip_step
call_mock = G["call_mock"]; mock_calls = G["mock_calls"]; reset_mock = G["reset_mock"]
pending_count = G["pending_count"]; template = G["template"]
lint_template = G["lint_template"]; publish = G["publish"]


def due_of(step, ctx):
    return K.due_of(step, ctx, WORK, HOLIDAYS)


def ctx_default():
    return {"trigger_at": BASE, "start_at": LAST_DAY, "end_at": None, "step_done": {}}


def due_table():
    return rows(ctx_default())


def on_event(ev):
    """生成实例，并在上下文里记下该员工名下未完成待办数（S04 的转交基准）。"""
    inst = G["on_event"](ev)
    obj = ev.get(BIND_OBJECT) or {}
    inst["ctx"]["staff_pending_init"] = int(obj.get("pending_count") or 0)
    inst["ctx"]["staff_pending"] = int(obj.get("pending_count") or 0)
    return inst


def complete_step(inst, sid, payload=None):
    """在通用实现外挂两件事：S04 真的调用两个桩接口并把待办清零。"""
    ok, code, detail = _raw_complete(inst, sid, payload)
    if ok and sid == "S04":
        n = int((payload or {}).get("转交数量") or 0)
        call_mock("todo.batch_transfer", {"staff_id": inst["bind_id"], "count": n})
        call_mock("crm.owner_change", {"staff_id": inst["bind_id"], "count": n})
        inst["ctx"]["staff_pending"] = int(inst["ctx"].get("staff_pending") or 0) - n
    return ok, code, detail


def make_event(owner=None, at=None, obj_id="ST-2026-0001", pending_count=7,
               wx_enabled=False, last_day=None, **extra):
    """构造虚构触发事件。pending_count 是名下未完成待办数（虚构）。"""
    obj = {"id": obj_id, "name": "虚拟员工甲",
           "site_ops_supervisor": SPEC["smoke_owner"] if owner is None else owner,
           "pending_count": pending_count, "wx_enabled": wx_enabled,
           "start_at": last_day or LAST_DAY}
    obj.update(extra)
    return {"type": TRIGGER_EVENT, "at": at or BASE, BIND_OBJECT: obj,
            "ctx": {"wx_enabled": bool(wx_enabled)}}


def pending_left(inst):
    """该员工名下未完成待办数（AC3 的判据读数）。"""
    return int(inst["ctx"].get("staff_pending") or 0)


# 单专属断言探针
try:
    from ac_extra import PROBES  # noqa: E402,F401
except Exception:
    PROBES = {}
