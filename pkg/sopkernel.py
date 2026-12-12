# -*- coding: utf-8 -*-
"""S3-SOP 模板引擎通用内核（四个同族工单共用同一份字节）。

口径全部显式声明，不靠隐含约定：
  workday   第 N 个工作日（含起点当日为第 1 个工作日），周末不计，保持起点时分
  natural   第 N 个自然日（24 小时/日连续累加）
  workmin   工作分钟（sla 为小时数，如 0.25 = 15 分钟）：只在工作日 work[0]-work[1] 内消耗，
            跨夜/周末/跨假日自动顺延
  none      无固定时限，返回 None（不假装有截止时刻）
时间基准 basis：
  trigger        以触发事件时刻为基准向后推
  start_before   以活动开始 start_at 为基准向前推（不含开始日当天）
  start_day      活动开始当天 work[0]
  end_after      以活动结束 end_at 为基准向后推
  prev_end       上一步实际完成时刻为基准（如「接单后 30 个工作分钟」）
时间一律 naive datetime：不依赖系统 tzdata（干净 Windows 上 ZoneInfo 会抛
ZoneInfoNotFoundError，这条踩过）。
"""
from datetime import datetime, timedelta

STATUS_PENDING = "pending"
STATUS_DONE = "done"
STATUS_SKIPPED = "skipped"
STATUS_CANCELLED = "cancelled"


def is_workday(d, holidays=()):
    return d.weekday() < 5 and d.date().isoformat() not in holidays


def norm_forward(cur, work, holidays):
    """把时刻规范化到未来的工作时段内（若已在时段内则原样返回）。"""
    lo, hi = work
    for _ in range(4000):
        if is_workday(cur, holidays) and lo <= cur.hour < hi:
            return cur
        if (not is_workday(cur, holidays)) or cur.hour >= hi:
            d0 = cur.date() + timedelta(days=1)
            cur = datetime(d0.year, d0.month, d0.day, lo, 0)
        elif cur.hour < lo:
            cur = cur.replace(hour=lo, minute=0, second=0, microsecond=0)
    raise RuntimeError("norm_forward 超出保护上限")


def workdays_after(start, n, work=(9, 18), holidays=()):
    """第 n 个工作日（含起点当日为第 1 个工作日）的同一时分。"""
    if n is None:
        return None
    if n <= 0:
        return start
    cur = norm_forward(start, work, holidays)
    d, left = cur, n - 1
    while left > 0:
        d0 = d.date() + timedelta(days=1)
        d = datetime(d0.year, d0.month, d0.day, cur.hour, cur.minute)
        if is_workday(d, holidays):
            left -= 1
    if d.hour >= work[1]:
        d = d.replace(hour=work[1], minute=0)
    return d


def workdays_before(start, n, work=(9, 18), holidays=()):
    """开始前第 n 个工作日（不含开始日当天；开始日非工作日则从前一个工作日数起）。

    与 workdays_after 对称但**不含当日**：业务上「开始前 15 个工作日」指
    比开始日早 15 个工作日的那一天，把开始日算进去会少一天。
    """
    if n is None:
        return None
    if n <= 0:
        return start
    d0 = start.date() - timedelta(days=1)
    d = datetime(d0.year, d0.month, d0.day, start.hour, start.minute)
    left = n
    while True:
        if is_workday(d, holidays):
            left -= 1
            if left == 0:
                break
        d0 = d.date() - timedelta(days=1)
        d = datetime(d0.year, d0.month, d0.day, start.hour, start.minute)
        if (start.date() - d.date()).days > 4000:
            raise RuntimeError("workdays_before 超出保护上限")
    if d.hour >= work[1]:
        d = d.replace(hour=work[1], minute=0)
    if d.hour < work[0]:
        d = d.replace(hour=work[0], minute=0)
    return d


def workmin_deadline(start, hours, work=(9, 18), holidays=()):
    """从 start 起消耗 hours 个工作时长（只在工作日 work 时段内消耗）。

    例（work=(9,18)）：周五 17:55 + 0.25h(15min) → 17:55→18:00 用掉 5min，
    余 10min 顺延到下一工作日 09:00，故截止 = 下一工作日 09:10。
    """
    if hours is None:
        return None
    if hours <= 0:
        return start
    cur, left = start, float(hours)
    for _ in range(4000):
        cur = norm_forward(cur, work, holidays)
        day_end = cur.replace(hour=work[1], minute=0, second=0, microsecond=0)
        avail = (day_end - cur).total_seconds() / 3600.0
        if left <= avail:
            return cur + timedelta(hours=left)
        left -= avail
        d0 = cur.date() + timedelta(days=1)
        cur = datetime(d0.year, d0.month, d0.day, work[0], 0)
    raise RuntimeError("workmin_deadline 超出保护上限")


def natural_after(start, n, sign=1):
    if n is None:
        return None
    return start + timedelta(days=sign * n)


def due_of(step, ctx, work=(9, 18), holidays=()):
    """按 step 的 tmode/basis 推算截止时刻。ctx 是本次实例的时间上下文。"""
    tm = step.get("tmode")
    if tm == "none" or step.get("sla") is None:
        return None
    if tm == "start_day":
        st0 = ctx.get("start_at")
        if st0 is None:
            return None
        return st0.replace(hour=work[0], minute=0, second=0, microsecond=0)
    basis = step.get("basis", "trigger")
    if basis == "trigger":
        start = ctx.get("trigger_at")
    elif basis == "start_before":
        start = ctx.get("start_at")
    elif basis == "start_day":
        start = ctx.get("start_at")
    elif basis == "end_after":
        start = ctx.get("end_at")
    elif basis == "prev_end":
        start = ctx.get("step_done", {}).get(step.get("after"))
    else:
        raise ValueError("unknown basis: %s" % basis)
    if start is None:
        return None
    n = step["sla"]
    if tm == "workday":
        if basis == "start_before":
            return workdays_before(start, n, work, holidays)
        return workdays_after(start, n, work, holidays)
    if tm == "workday_after":
        # 第 N 个工作日后（**不含起点当日**）：起点当日不算，往后数 N 个工作日。
        # 用于「某步完成后 1 个工作日内」这类链式时限——若沿用含当日口径，
        # 会算出「完成后同一时分」，等于没有时限。
        return workdays_after(start, n + 1, work, holidays)
    if tm == "natural":
        return natural_after(start, n, -1 if basis in ("start_before",) else 1)
    if tm == "workmin":
        return workmin_deadline(start, n, work, holidays)
    raise ValueError("unknown tmode: %s" % tm)


def fmt(dt):
    return dt.strftime("%Y-%m-%dT%H:%M") if dt else "—"


SLA_UNIT = {"workday": "工作日", "natural": "自然日", "workmin": "工作小时",
            "start_day": "当天", "workday_after": "工作日后", "none": "—"}


def build(spec):
    """把 SPEC 装配成模块级符号：steps / roles / scripts / lint / 事件处理 / 条件步骤。"""
    STEPS = spec["steps"]
    ROLES = spec["roles"]
    SCRIPTS = spec.get("scripts") or []
    WORK = tuple(spec.get("work") or (9, 18))
    HOLIDAYS = tuple(spec.get("holidays") or ())
    TRIGGER = spec["trigger_event"]
    BIND = spec["bind_object"]
    OWNER_ROLE = spec["owner_role"]
    CANCEL_ON = spec.get("cancel_on")
    GATES = spec.get("gates") or {}
    CODE = spec.get("code")
    TPL_ID = spec.get("template_id")
    METRIC = spec.get("metric")

    def step_of(inst, sid):
        for s in inst["steps"]:
            if s["step_id"] == sid:
                return s
        raise KeyError(sid)

    def rows(ctx):
        out = []
        for st in STEPS:
            d = due_of(st, ctx, WORK, HOLIDAYS)
            out.append({
                "step_id": st["id"], "step_name": st["name"], "role": st["role"],
                "support": "、".join(st.get("support") or []) or "无",
                "tmode": st["tmode"], "basis": st.get("basis", "trigger"),
                "sla": "" if st.get("sla") is None else st["sla"],
                "sla_unit": SLA_UNIT[st["tmode"]],
                "sla_desc": st["sla_desc"], "output_count": len(st.get("outputs") or []),
                "checklist_count": len(st.get("checklist") or []),
                "cond": st.get("cond") or "", "expected_due": fmt(d),
            })
        return out

    MOCK = {"calls": []}

    def reset_mock():
        MOCK["calls"] = []

    def call_mock(name, payload=None):
        MOCK["calls"].append({"api": name, "payload": payload or {}})
        return {"ok": True, "api": name}

    def mock_calls(name=None):
        if name is None:
            return list(MOCK["calls"])
        return [c for c in MOCK["calls"] if c["api"] == name]

    def cond_met(inst, st):
        """条件步骤的生成条件。cond 形如 {"key": "wx_enabled", "expect": True}
        或 {"ratio_key": "enroll_ratio", "ge": 0.5}。"""
        c = st.get("cond")
        if not c:
            return True
        ctxd = inst.get("ctx") or {}
        if "key" in c:
            if c["key"] not in ctxd:
                # 条件依赖的字段还没出现（尚未到判定时点）→ 保守生成，不能提前跳过。
                # 反例：客服转人工的 S03 依赖第②步的「是否需转交」，若在这里跳过，
                # 会造成「还没回复就先把转交步骤砍掉」——功能坏掉但正向断言全绿。
                return True
            return bool(ctxd[c["key"]]) == bool(c.get("expect", True))
        if "ratio_key" in c:
            num = ctxd.get(c["ratio_key"].split("_")[0] + "_num")
            den = ctxd.get(c["ratio_key"].split("_")[0] + "_den")
            if not den:
                return True
            return (float(num) / float(den)) < float(c["lt"])
        raise ValueError("unknown cond: %r" % (c,))

    def evaluate_conditions(inst):
        """条件步骤：条件不成立时自动跳过并记录原因（AC 常考点）。返回本次跳过的 step_id 列表。"""
        skipped = []
        for st in STEPS:
            if not st.get("cond"):
                continue
            s = step_of(inst, st["id"])
            if s["status"] != STATUS_PENDING:
                continue
            if not cond_met(inst, st):
                s["status"] = STATUS_SKIPPED
                s["skip_reason"] = st.get("skip_reason") or "条件不成立，自动跳过"
                skipped.append(st["id"])
        inst["skipped"].extend(skipped)
        return skipped

    def on_event(ev):
        """处理触发事件，生成流程实例。第一步待办派给绑定对象的责任岗位。"""
        if not isinstance(ev, dict) or ev.get("type") != TRIGGER:
            raise ValueError("event_mismatch: 期望 %s，收到 %r"
                             % (TRIGGER, (ev or {}).get("type") if isinstance(ev, dict) else ev))
        obj = ev.get(BIND) or {}
        owner_field = spec["owner_field"]
        owner = obj.get(owner_field) or ""
        if not owner:
            raise ValueError("%s_missing" % owner_field)
        bid = obj.get("id") or ""
        if not bid:
            raise ValueError("bind_id_missing")
        ctx = {
            "trigger_at": ev.get("at") or spec["base"],
            "start_at": obj.get("start_at"),
            "end_at": obj.get("end_at"),
            "step_done": {},
        }
        for k, v in (ev.get("ctx") or {}).items():
            ctx[k] = v
        inst = {
            "code": CODE, "template_id": TPL_ID, "bind": BIND, "bind_id": bid,
            "owner": owner, "owner_role": OWNER_ROLE, "status": "running",
            "ctx": ctx, "skipped": [], "trigger_event": TRIGGER,
            "steps": [],
        }
        for st in STEPS:
            inst["steps"].append({
                "step_id": st["id"], "name": st["name"], "role": st["role"],
                "status": STATUS_PENDING, "assignee": "", "due_at": None,
                "outputs": st.get("outputs") or [], "checklist": st.get("checklist") or [],
                "checklist_done": [], "payload": {}, "skip_reason": "",
            })
        inst["steps"][0]["assignee"] = owner
        refresh_due(inst)
        evaluate_conditions(inst)
        return inst

    def refresh_due(inst):
        for st in STEPS:
            s = step_of(inst, st["id"])
            d = due_of(st, inst["ctx"], WORK, HOLIDAYS)
            s["due_at"] = fmt(d)
        return inst

    def output_cities(inst):
        return [s for s in inst["steps"] if s["status"] == STATUS_PENDING]

    def complete_step(inst, sid, payload=None):
        """完成一步。返回 (ok, code, detail)。

        code 取值：ok / step_not_pending / upstream_skipped / missing_required_fields
                   / not_all_checklist / custom_guard_failed
        """
        payload = payload or {}
        s = step_of(inst, sid)
        if inst["status"] != "running":
            return False, "instance_not_running", {"instance_status": inst["status"]}
        if s["status"] != STATUS_PENDING:
            return False, "step_not_pending", {"status": s["status"]}
        for d in (spec.get("depends") or {}).get(sid, []):
            if step_of(inst, d)["status"] == STATUS_SKIPPED:
                return False, "upstream_skipped", {"dep": d}
        need = list(GATES.get(sid) or [])
        lack = [k for k in need if payload.get(k) in (None, "", [], {})]
        if lack:
            return False, "missing_required_fields", {"missing": lack}
        guard = (spec.get("guards") or {}).get(sid)
        if guard:
            okg, det = guard(payload, inst)
            if not okg:
                return False, "custom_guard_failed", det
        cl = s.get("checklist") or []
        if cl and not payload.get("checklist_all_confirmed"):
            done = payload.get("checklist_done") or []
            if len(done) != len(cl):
                return False, "not_all_checklist",
        s["status"] = STATUS_DONE
        s["payload"] = dict(payload)
        s["assignee"] = s["assignee"] or inst["owner"]
        if payload.get("at"):
            inst["ctx"]["step_done"][sid] = payload["at"]
            s["done_at"] = fmt(payload["at"])
        for k in ("wx_enabled", "enroll_num", "enroll_den", "staff_pending"):
            if k in payload:
                inst["ctx"][k] = payload[k]
        evaluate_conditions(inst)
        refresh_due(inst)
        return True, "ok", {}

    def cancel_instance(inst, reason=""):
        """取消事件：实例置 cancelled，未完成待办全部变 cancelled（不保留 pending）。"""
        for s in inst["steps"]:
            if s["status"] == STATUS_PENDING:
                s["status"] = STATUS_CANCELLED
        inst["status"] = "cancelled"
        inst["cancel_reason"] = reason
        return inst

    def on_cancel_event(ev):
        return ev.get("type") == CANCEL_ON

    def pending_count(inst):
        return len([s for s in inst["steps"] if s["status"] == STATUS_PENDING])

    LINT_STEP_REQUIRED = ("id", "name", "role", "tmode", "sla_desc")
    LINT_TMODE_OK = ("workday", "natural", "workmin", "start_day", "workday_after", "none")
    LINT_CK_RANGE = (2, 4)
    LINT_MIN_STEPS = spec.get("min_steps", 5)
    LINT_SCRIPT_VAR = "企业名称"

    def template():
        """由 STEPS 生成模板配置 JSON（订单指定的 sop/templates/*.json 正本）。"""
        tpl = {
            "template_id": TPL_ID, "version": spec["version"], "code": CODE,
            "trigger": {"event": TRIGGER, "bind": BIND},
            "owner_role": OWNER_ROLE, "roles": list(ROLES),
            "cancel_on": CANCEL_ON, "metric": METRIC,
            "work": list(WORK), "steps": [], "scripts": [],
        }
        for st in STEPS:
            item = {
                "id": st["id"], "name": st["name"], "role": st["role"],
                "support": list(st.get("support") or []),
                "tmode": st["tmode"], "basis": st.get("basis", "trigger"),
                "sla": st.get("sla"), "sla_desc": st["sla_desc"],
                "outputs": list(st.get("outputs") or []),
                "checklist": list(st.get("checklist") or []),
                "gate": list(GATES.get(st["id"]) or []),
            }
            if st.get("cond"):
                item["conditional"] = st["cond"]
                item["skip_reason"] = st.get("skip_reason")
            tpl["steps"].append(item)
        for sc in SCRIPTS:
            tpl["scripts"].append(dict(sc))
        return tpl

    def lint_template(tpl):
        """模板配置检查器。返回 (errors, warns)，元素为 (code, message)。

        为什么要 lint 而不是直接 publish：工单 AC1 明写「sop-lint 检查通过，
        导入后可以成功发布」——两条要分别可证，不能合成一条。
        """
        errs, warns = [], []
        if not isinstance(tpl, dict):
            return [("E00", "模板不是 JSON 对象")], []
        if tpl.get("trigger", {}).get("event") != TRIGGER:
            errs.append(("E10", "trigger.event 应为 %s，实际 %r"
                         % (TRIGGER, tpl.get("trigger", {}).get("event"))))
        if tpl.get("trigger", {}).get("bind") != BIND:
            errs.append(("E10", "trigger.bind 应为 %s" % BIND))
        if tpl.get("cancel_on") != CANCEL_ON:
            errs.append(("E10", "cancel_on 应为 %s" % CANCEL_ON))
        steps = tpl.get("steps") or []
        if len(steps) < LINT_MIN_STEPS:
            errs.append(("E03", "步骤数 %d 少于下限 %d" % (len(steps), LINT_MIN_STEPS)))
        ids = [s.get("id") for s in steps]
        if len(set(ids)) != len(ids):
            errs.append(("E09", "step id 重复：%r" % (ids,)))
        for s in steps:
            for k in LINT_STEP_REQUIRED:
                if s.get(k) in (None, "", [], {}):
                    errs.append(("E01", "%s 缺必填字段 %s" % (s.get("id", "?"), k)))
            if s.get("tmode") not in LINT_TMODE_OK:
                errs.append(("E02", "%s tmode 非法 %r" % (s.get("id"), s.get("tmode"))))
            if s.get("role") not in ROLES:
                errs.append(("E06", "%s 岗位 %r 不在 roles 内"
                             % (s.get("id"), s.get("role"))))
            for r in (s.get("support") or []):
                if r not in ROLES:
                    errs.append(("E06", "%s 协作岗位 %r 不在 roles 内" % (s.get("id"), r)))
            cl = s.get("checklist") or []
            lo, hi = LINT_CK_RANGE
            if not (lo <= len(cl) <= hi):
                errs.append(("E04", "%s 检查项 %d 条（要求 %d~%d）"
                             % (s.get("id"), len(cl), lo, hi)))
            if any(not str(x).strip() for x in cl):
                errs.append(("E05", "%s 有空检查项" % s.get("id")))
            outs = s.get("outputs") or []
            if not outs:
                warns.append(("W01", "%s 未声明输出项" % s.get("id")))
            for g in (s.get("gate") or []):
                if g not in outs:
                    errs.append(("E08", "%s gate 字段 %r 不在 outputs 内"
                                 % (s.get("id"), g)))
            if s.get("conditional") and not s.get("skip_reason"):
                errs.append(("E11", "%s 条件步骤缺 skip_reason" % s.get("id")))
        seen = [s.get("id") for s in steps]
        for sid in GATES:
            if sid not in seen:
                errs.append(("E12", "gates 引用了不存在的步骤 %s" % sid))
        for sc in (tpl.get("scripts") or []):
            body = sc.get("body") or ""
            if LINT_SCRIPT_VAR not in body:
                errs.append(("E07", "话术 %s 缺变量 {%s}" % (sc.get("id"), LINT_SCRIPT_VAR)))
            lim = sc.get("limit")
            if lim and len(body) > lim:
                errs.append(("E13", "话术 %s 长度 %d 超上限 %d"
                             % (sc.get("id"), len(body), lim)))
        return errs, warns

    def publish(tpl):
        """发布：先 lint，0 error 才算成功，成功后返回版本号。"""
        errs, warns = lint_template(tpl)
        if errs:
            return False, "lint_failed", {"errors": [c for c, _ in errs]}
        return True, "published", {"version": tpl.get("version"), "warns": len(warns)}

    return dict(locals())


def skip_step(inst, sid, reason, STATUS_SKIPPED="skipped", STATUS_PENDING="pending"):
    """把一步标记为跳过，必须带原因（工单里「可跳过但需填原因」这类步骤）。"""
    if not reason or not str(reason).strip():
        return False, "skip_reason_required", {}
    s = None
    for x in inst["steps"]:
        if x["step_id"] == sid:
            s = x
            break
    if s is None:
        return False, "step_not_found", {}
    if s["status"] != STATUS_PENDING:
        return False, "step_not_pending", {"status": s["status"]}
    s["status"] = STATUS_SKIPPED
    s["skip_reason"] = str(reason)
    inst.setdefault("skipped", []).append(sid)
    return True, "ok", {}
