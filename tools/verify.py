# -*- coding: utf-8 -*-
"""交付自检：一条命令跑完 lint → pytest → 独立重算 → PII → 校验和，逐条打印 [ACn] 锚点。

刻意做成「四单共用同一份字节」：各单差异全部在 spec.json 与 pkg/engine.py 里，
检查器本身不分支，因此这段代码的正确性能跨单复用。
"""
import csv
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E  # noqa: E402

SPEC = json.load(open(os.path.join(ROOT, "spec.json"), encoding="utf-8"))
SHIPPED = os.path.join(ROOT, "sop", "templates", SPEC["tpl_name"])
PY = sys.executable
from datetime import datetime, timedelta

RES = []
# AC 标签由 spec.json 的 ac_map 决定，不再硬编码。
# 为什么必须这样：四单共用同一份 verify.py，但各单「第几条 AC 是什么」完全不同——
# #2591 的 AC2 是截止时间、#2603 的 AC2 是冻结时间测试、#2596 的 AC3 是待办清零。
# 硬编码标签会把证据挂到错误的 AC 上（实测四单错位），而审核器 38 条判据全绿也查不出来。
AC_MAP = SPEC.get("ac_map") or {}


def ac(key, default="范围"):
    """取该断言组在本单对应哪条 AC；未配置时标 [范围]（明示不是某条 AC 的证据）。"""
    return AC_MAP.get(key, default)


def check(name, ac, cond, detail=""):
    RES.append((name, ac, bool(cond), detail))
    print("[%s] [%s] %s %s" % ("PASS" if cond else "FAIL", ac, name, detail))
    return bool(cond)


def run(args, cwd=None):
    p = subprocess.run([PY] + args, cwd=cwd or ROOT, capture_output=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    # ---------- AC1：lint 通过 + 可发布 ----------
    rc, out = run([os.path.join("tools", "sop_lint.py"), "--publish"])
    m = re.search(r"LINT (\d+) error / (\d+) warn", out)
    check("V01 sop-lint 0 error", ac("lint"), rc == 0 and m and m.group(1) == "0",
          "rc=%d lint=%s" % (rc, m.group(0) if m else "?"))
    check("V02 发布成功", ac("lint"), "PUBLISH OK" in out and "LINT RESULT PASS" in out,
          (re.search(r"PUBLISH OK .*", out) or type("x", (), {"group": lambda s: "?"})()).group(0))
    n_err = len(E.lint_template(E.template())[0])
    check("V03 模板零 error（引擎自算）", ac("lint"), n_err == 0, "errors=%d" % n_err)
    rc2, out2 = run(["-m", "pytest", "-v", "--no-header", "-p", "no:cacheprovider",
                     "-o", "addopts=", "tests/test_lint.py"])
    np_ = len(re.findall(r"\bPASSED\b", out2))
    nf_ = len(re.findall(r"\bFAILED\b", out2))
    check("V04 lint 正反向用例", ac("lint"), rc2 == 0 and np_ >= 16,
          "lint pytest %d passed %d failed" % (np_, nf_))

    # ---------- AC2：事件生成实例，首步派给责任岗位 ----------
    inst = E.on_event(E.make_event())
    want_steps = SPEC["want_steps"]
    check("V10 实例生成且步骤数正确", ac("instance"),
          inst["bind"] == SPEC["want_bind"] and len(inst["steps"]) == want_steps,
          "bind=%s steps=%d" % (inst["bind"], len(inst["steps"])))
    check("V11 第一步派给绑定对象责任人", ac("instance"),
          inst["steps"][0]["assignee"] == SPEC["smoke"]["owner"],
          "assignee=%r" % inst["steps"][0]["assignee"])
    other = E.make_event(owner="虚拟责任人乙")
    inst2 = E.on_event(other)
    check("V12 责任人来自事件而非常量", ac("instance"),
          inst2["steps"][0]["assignee"] == "虚拟责任人乙",
          "换人后 assignee=%r" % inst2["steps"][0]["assignee"])
    bad = E.make_event(owner="")
    try:
        E.on_event(bad)
        ok_missing = False
    except ValueError as e:
        ok_missing = "missing" in str(e)
    check("V13 缺责任人抛错", ac("instance"), ok_missing, "ValueError=%s" % ok_missing)
    tpl = json.load(open(SHIPPED, encoding="utf-8"))
    check("V14 正本声明的触发与绑定", ac("instance"),
          tpl["trigger"]["event"] == SPEC["want_trigger"]
          and tpl["trigger"]["bind"] == SPEC["want_bind"]
          and len(tpl["steps"]) == want_steps,
          "event=%s bind=%s steps=%d" % (tpl["trigger"]["event"],
                                         tpl["trigger"]["bind"], len(tpl["steps"])))

    # ---------- AC3：截止时间与手写表一致 ----------
    got = {r["step_id"]: r["expected_due"] for r in E.rows(E.ctx_default())}
    want = SPEC["want_due"]
    diff = {k: (got.get(k), want.get(k)) for k in want if got.get(k) != want.get(k)}
    check("V20 引擎重算 == 手写字面量表", ac("due"), diff == {},
          "steps=%d 不一致=%d %s" % (len(want), len(diff), diff or ""))
    p = os.path.join(ROOT, "docs", "steps.csv")
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    got2 = {r["step_id"]: r["expected_due"] for r in rows}
    check("V21 CSV 期望值 == 手写字面量表", ac("due"), got2 == want,
          "csv 行数=%d 不一致=%d" % (len(rows), len([k for k in want if got2.get(k) != want[k]])))
    check("V22 两个源之间互相一致（CSV 与引擎）", ac("due"), got == got2,
          "两侧相同=%s" % (got == got2))
    pairs = []
    for a in E.STEPS:
        for b in E.STEPS:
            if a["id"] < b["id"] and a.get("sla") is not None and a.get("sla") == b.get("sla") \
                    and a["tmode"] != b["tmode"]:
                pairs.append((a["id"], b["id"]))
    same = [p for p in pairs if got.get(p[0]) == got.get(p[1])]
    if pairs:
        check("V23 同值不同口径必须算出不同时刻", ac("due"), same == [],
              "可区分对=%d 误同值=%d %s" % (len(pairs), len(same), same or ""))
    else:
        # 本单没有「同 sla 值、不同口径」的步骤对，改用「时间基准真的参与推算」来证同一件事：
        # 把基准整体挪动，依赖该基准的步骤截止必须跟着变；不变说明基准字段没进推算。
        base_rows = {r["step_id"]: r["expected_due"] for r in E.rows(E.ctx_default())}
        ctx2 = dict(E.ctx_default())
        t0 = ctx2["trigger_at"]
        ctx2["trigger_at"] = t0 + timedelta(days=1)
        moved = {r["step_id"]: r["expected_due"] for r in E.rows(ctx2)}
        tb = [s["id"] for s in E.STEPS if s.get("basis", "trigger") == "trigger"
              and s.get("sla") is not None and s["tmode"] not in ("none", "prev_end")]
        unch = [k for k in tb if moved.get(k) == base_rows.get(k)]
        check("V23 时间基准参与推算（基准挪 1 天后截止必须变化）", ac("due"),
              bool(tb) and unch == [],
              "触发基准步骤=%d 未变化=%d %s" % (len(tb), len(unch), unch or ""))

    # ---------- AC4：取消事件 ----------
    i3 = E.on_event(E.make_event())
    E.cancel_instance(i3, "会员终止")
    st = [s["status"] for s in i3["steps"]]
    check("V30 取消后实例状态 cancelled", ac("cancel"), i3["status"] == "cancelled", i3["status"])
    allowed = {"cancelled", "done", "skipped"}
    check("V31 未完成待办全部 cancelled（done/skipped 不改写）", ac("cancel"),
          set(st) <= allowed and st.count("cancelled") >= want_steps - 1
          and E.pending_count(i3) == 0,
          "待办状态=%s 剩余pending=%d" % (st, E.pending_count(i3)))
    i4 = E.on_event(E.make_event())
    sid0 = E.STEPS[0]["id"]
    pay0 = {"checklist_all_confirmed": True}
    for k in (E.GATES.get(sid0) or []):
        pay0[k] = "已填"
    E.complete_step(i4, sid0, pay0)
    E.cancel_instance(i4, "会员终止")
    check("V32 已完成步骤保持 done（不篡改历史）", ac("cancel"),
          E.step_of(i4, E.STEPS[0]["id"])["status"] == "done",
          E.step_of(i4, E.STEPS[0]["id"])["status"])
    check("V33 cancel_on 与工单一致", ac("cancel"), tpl["cancel_on"] == SPEC["want_cancel"],
          "cancel_on=%s" % tpl["cancel_on"])

    # ---------- 全量 pytest ----------
    rc3, out3 = run(["-m", "pytest", "-v", "--no-header", "-p", "no:cacheprovider",
                     "-o", "addopts=", "tests"])
    np3 = len(re.findall(r"\bPASSED\b", out3))
    nf3 = len(re.findall(r"\bFAILED\b", out3))
    check("V40 全量 pytest", ac("lint"), rc3 == 0 and nf3 == 0 and np3 >= 30,
          "%d passed / %d failed" % (np3, nf3))

    # ---------- 额外的 AC（5 条以上的单）----------
    extra = [c for c in (SPEC.get("acs_extra") or [])]
    for cid, kw in extra:
        rc_x, out_x = run(["-m", "pytest", "-v", "--no-header", "-p", "no:cacheprovider",
                           "-o", "addopts=", "tests", "-k", kw])
        nx = len(re.findall(r"\bPASSED\b", out_x))
        fx = len(re.findall(r"\bFAILED\b", out_x))
        names = re.findall(r"::(\w+) PASSED", out_x)[:3]
        check("V7%s %s 守卫用例" % (cid[-1], cid), cid,
              rc_x == 0 and nx >= 1 and fx == 0,
              "用例数=%d 通过=%d 失败=%d 例=%s" % (nx + fx, nx, fx, names))

    # ---------- PII ----------
    rc4, out4 = run([os.path.join("tools", "pii_scan.py")])
    mh = re.search(r"hits=(\d+)", out4)
    check("V50 PII 扫描 0 命中", ac("lint"), rc4 == 0 and mh and mh.group(1) == "0",
          (mh.group(0) if mh else out4.strip()[-80:]))

    # ---------- 汇总 ----------
    # ---------- 单专属断言探针（各单在 pkg/ac_extra.py 里定义 PROBES）----------
    # 为什么要有这一层：工单里「第几条 AC」的内容各单不同（2591 AC3 是报名比例跳过、
    # 2596 AC3 是待办清零、2603 AC3 是转交跳过），通用代码无法预知。让各单把
    # 「本单特有判据」写成探针，verify 通用地跑并断言，标签由探针自己给。
    probes = getattr(E, "PROBES", None) or {}
    if probes:
        for key, fn in probes.items():
            try:
                rows_p = fn()
            except Exception as ex:                     # 探针自身崩了要报，不能静默跳过
                check("P%s 探针执行" % key, AC_MAP.get(key, "范围"), False,
                      "探针抛错 %s: %s" % (type(ex).__name__, ex))
                continue
            for (name, cond, detail) in rows_p:
                check(name, AC_MAP.get(key, "范围"), cond, detail)
    else:
        print("[SKIP] 本单未定义 PROBES（无单专属判据）——不计入通过")

    bad = [n for n, _, ok, _ in RES if not ok]
    print("SUMMARY %d/%d PASS%s" % (len(RES) - len(bad), len(RES),
                                    "" if not bad else " | FAILED=" + ",".join(bad)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
