# -*- coding: utf-8 -*-
"""由 pkg/engine.py 生成全部交付物（四单共用同一份字节）。

生成物：
  sop/templates/<tpl>.json   模板配置正本（订单点名路径）
  docs/steps.csv             步骤期望值表（买家可独立复核的第二个数据源）
  docs/steps.json            步骤机器可读定义
  docs/steps.md              步骤说明文档（每步含负责岗位/时限/必填输出/检查项）
  docs/scripts.csv|.md       话术文本（含变量）
所有文本文件显式 newline="\n"，Windows 与 Ubuntu 两侧字节一致。
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E  # noqa: E402

SPEC = json.load(open(os.path.join(ROOT, "spec.json"), encoding="utf-8"))
DOCS = os.path.join(ROOT, "docs")
TPL = os.path.join(ROOT, "sop", "templates", SPEC["tpl_name"])

COLS = ["step_id", "step_name", "role", "support", "tmode", "basis", "sla",
        "sla_unit", "sla_desc", "output_count", "checklist_count",
        "cond", "expected_due"]


def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("WROTE %s %d bytes" % (os.path.relpath(path, ROOT).replace(os.sep, "/"),
                                 os.path.getsize(path)))
    return path


def main():
    ctx = E.ctx_default()
    rows = E.rows(ctx)
    # 1) 模板正本
    w(TPL, json.dumps(E.template(), ensure_ascii=False, indent=2) + "\n")
    # 2) steps.csv
    os.makedirs(DOCS, exist_ok=True)
    p = os.path.join(DOCS, "steps.csv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        wr.writeheader()
        for r in rows:
            wr.writerow(r)
    print("WROTE docs/steps.csv %d bytes" % os.path.getsize(p))
    # 3) steps.json
    w(os.path.join(DOCS, "steps.json"),
      json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    # 4) steps.md
    L = ["# %s · %s 步骤说明" % (SPEC["code"], SPEC["name"]), "",
         "本文件由 `tools/gen.py` 从 `pkg/engine.py` 生成，与 `docs/steps.csv`、",
         "`tools/gen.py` 三处同源。时间基准：`%s`。" % SPEC["base_desc"], "",
         "| 步骤 | 名称 | 负责岗位 | 时限 | 时限口径 | 期望截止（%s） |"
         % SPEC["base_label"],
         "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        L.append("| %s | %s | %s | %s %s | %s | %s |"
                 % (r["step_id"], r["step_name"], r["role"], r["sla"],
                    r["sla_unit"], r["tmode"], r["expected_due"]))
    L += ["", "## 口径说明", "", SPEC["caliber_note"], ""]
    for st, r in zip(E.STEPS, rows):
        L += ["## %s %s" % (st["id"], st["name"]), "",
              "- 负责岗位：%s" % st["role"],
              "- 协作岗位：%s" % ("、".join(st.get("support") or []) or "无"),
              "- 时限：%s %s（%s）" % (r["sla"], r["sla_unit"], st["sla_desc"]),
              "- 期望截止：%s" % r["expected_due"],
              "- 时间基准：%s" % st.get("basis", "trigger")]
        if st.get("cond"):
            L.append("- 条件步骤：%s；跳过时记录原因：%s"
                     % (json.dumps(st["cond"], ensure_ascii=False),
                        st.get("skip_reason")))
        L.append("- 必填输出：")
        for o in st.get("outputs") or []:
            L.append("  - %s" % o)
        L.append("- 完成检查项：")
        for c in st.get("checklist") or []:
            L.append("  - [ ] %s" % c)
        g = (E.GATES.get(st["id"]) or [])
        if g:
            L.append("- 放行门禁（未填不得进入下一步）：%s" % "、".join(g))
        L.append("")
    L += ["## 度量口径", "", E.METRIC, ""]
    w(os.path.join(DOCS, "steps.md"), "\n".join(L) + "\n")
    # 5) 话术
    sp = os.path.join(DOCS, "scripts.csv")
    sc_cols = ["id", "scene", "channel", "version", "vars", "chars", "body"]
    with open(sp, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=sc_cols, lineterminator="\n")
        wr.writeheader()
        for s in E.SCRIPTS:
            d = dict(s)
            d["vars"] = "、".join(s.get("vars") or [])
            d["chars"] = len(s.get("body") or "")
            wr.writerow({k: d.get(k, "") for k in sc_cols})
    print("WROTE docs/scripts.csv %d bytes" % os.path.getsize(sp))
    M = ["# %s · 话术文本" % SPEC["code"], "",
         "变量用 `{变量名}` 表示，渲染时替换；每条均含 `{企业名称}` 与 `{联系人}`。", ""]
    for s in E.SCRIPTS:
        M += ["## %s %s（%s / %s）" % (s["id"], s["scene"], s["channel"], s["version"]),
              "", s["body"], "",
              "- 变量：%s" % "、".join("{%s}" % v for v in s.get("vars") or []),
              "- 字数：%d" % len(s["body"]), ""]
    w(os.path.join(DOCS, "scripts.md"), "\n".join(M) + "\n")
    print("OK steps=%d scripts=%d" % (len(rows), len(E.SCRIPTS)))


if __name__ == "__main__":
    main()
