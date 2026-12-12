# -*- coding: utf-8 -*-
"""AC1：sop-lint 检查通过，导入后可以成功发布。

判据分两层，缺一层就不算过：
  · 正向：订单点名的 sop/templates/<tpl> 正本 lint 0 error 且 publish 成功；
  · 反向：把 13 类规则各自改坏一处，必须报出对应的错误码。
    只做正向等于「检查器恒返回无错」也能通过，所以每类都要有一条它自己
    才能拦住的输入。
本文件四单共用同一份字节，单子差异全部从 spec.json 读。
"""
import copy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E  # noqa: E402

SPEC = json.load(open(os.path.join(ROOT, "spec.json"), encoding="utf-8"))
SHIPPED = os.path.join(ROOT, "sop", "templates", SPEC["tpl_name"])


def tpl():
    return E.template()


def codes(bad_tpl):
    errs, _ = E.lint_template(bad_tpl)
    return [c for c, _ in errs]


# ---------------- 正向 ----------------
def test_ac1_shipped_template_exists_at_order_path():
    """订单【本单范围】点名的路径就是验收项，不能只放在「合理的位置」。"""
    assert os.path.exists(SHIPPED), SHIPPED
    assert os.path.getsize(SHIPPED) > 2000


def test_ac1_shipped_template_lints_clean():
    t = json.load(open(SHIPPED, encoding="utf-8"))
    errs, warns = E.lint_template(t)
    assert errs == [], errs
    assert warns == [], warns


def test_ac1_publish_succeeds():
    ok, code, detail = E.publish(json.load(open(SHIPPED, encoding="utf-8")))
    assert ok and code == "published", (code, detail)


def test_ac1_shipped_json_matches_engine_template():
    """正本必须与引擎生成的完全一致，否则文档与正本会静默漂移。"""
    a = json.load(open(SHIPPED, encoding="utf-8"))
    b = E.template()
    assert json.dumps(a, ensure_ascii=False, sort_keys=True) == \
           json.dumps(b, ensure_ascii=False, sort_keys=True)


def test_ac1_shipped_step_count():
    t = json.load(open(SHIPPED, encoding="utf-8"))
    assert len(t["steps"]) == SPEC["want_steps"]
    assert t["trigger"]["event"] == SPEC["want_trigger"]
    assert t["cancel_on"] == SPEC["want_cancel"]
    assert t["owner_role"] == SPEC["want_owner_role"]


# ---------------- 反向：每类规则一条 ----------------
def test_ac1_lint_e01_missing_field():
    t = tpl()
    t["steps"][2]["role"] = ""
    assert "E01" in codes(t), codes(t)


def test_ac1_lint_e02_bad_tmode():
    t = tpl()
    t["steps"][0]["tmode"] = "hourly"
    assert "E02" in codes(t)


def test_ac1_lint_e03_too_few_steps():
    t = tpl()
    t["steps"] = t["steps"][:2]
    assert "E03" in codes(t)


def test_ac1_lint_e04_checklist_count():
    t = tpl()
    t["steps"][0]["checklist"] = ["只有一条"]
    assert "E04" in codes(t)


def test_ac1_lint_e05_blank_checklist_item():
    t = tpl()
    t["steps"][0]["checklist"] = ["第一项", "   "]
    assert "E05" in codes(t)


def test_ac1_lint_e06_unknown_role():
    t = tpl()
    t["steps"][1]["role"] = "外部顾问"
    assert "E06" in codes(t)


def test_ac1_lint_e07_script_missing_var():
    t = tpl()
    t["scripts"][0]["body"] = "您好，欢迎加入会员空间。"
    assert "E07" in codes(t)


def test_ac1_lint_e08_gate_not_in_outputs():
    t = tpl()
    sid = list(E.GATES)[0]
    idx = [s["id"] for s in t["steps"]].index(sid)
    t["steps"][idx]["gate"] = t["steps"][idx]["gate"] + ["不存在的字段"]
    assert "E08" in codes(t)


def test_ac1_lint_e09_duplicate_step_id():
    t = tpl()
    t["steps"][1]["id"] = t["steps"][0]["id"]
    assert "E09" in codes(t)


def test_ac1_lint_e10_wrong_trigger_or_cancel():
    t = tpl()
    t["cancel_on"] = "membership.paused"
    assert "E10" in codes(t)
    t2 = tpl()
    t2["trigger"]["event"] = "membership.created"
    assert "E10" in codes(t2)


def test_ac1_lint_e11_conditional_without_reason():
    t = tpl()
    t["steps"][0]["conditional"] = {"key": "x", "expect": True}
    t["steps"][0].pop("skip_reason", None)
    assert "E11" in codes(t)


def test_ac1_lint_e12_gate_step_not_exist():
    t = tpl()
    sid = list(E.GATES)[0]
    t["steps"] = [s for s in t["steps"] if s["id"] != sid]
    assert "E12" in codes(t)


def test_ac1_lint_e13_script_over_limit():
    t = tpl()
    t["scripts"][0]["limit"] = 5
    assert "E13" in codes(t)


def test_ac1_lint_clean_template_has_zero_errors():
    """反证：把上面 13 条全部还原成干净模板，必须 0 error——否则上面的「抓到」
    可能只是模板本身一直有错。"""
    assert codes(tpl()) == []
