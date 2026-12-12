# -*- coding: utf-8 -*-
"""sop-lint：模板配置检查器。0 error / 0 warn 才允许发布。

用法：
    python tools/sop_lint.py                 # 检查订单点名路径（从 spec.json 读）
    python tools/sop_lint.py --spec <file>   # 检查指定文件
    python tools/sop_lint.py --publish       # 0 error 时执行发布并打印版本号

退出码：0 = 通过可发布／1 = 有 error／2 = 文件读不到或 JSON 非法
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "pkg"))
import engine as E  # noqa: E402

SPEC = json.load(open(os.path.join(ROOT, "spec.json"), encoding="utf-8"))
DEFAULT = "sop/templates/" + SPEC["tpl_name"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=DEFAULT)
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args()
    path = a.spec if os.path.isabs(a.spec) else os.path.join(ROOT, a.spec)
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    if not os.path.exists(path):
        print("LINT 1 error / 0 warn  file=%s  [ERROR] E00 文件不存在" % rel)
        print("LINT RESULT FAIL")
        return 2
    try:
        tpl = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        print("LINT 1 error / 0 warn  file=%s  [ERROR] E00 JSON 解析失败：%s: %s"
              % (rel, type(e).__name__, e))
        print("LINT RESULT FAIL")
        return 2
    errs, warns = E.lint_template(tpl)
    for c, m in errs:
        print("[ERROR] %s %s" % (c, m))
    for c, m in warns:
        print("[WARN ] %s %s" % (c, m))
    print("LINT %d error / %d warn  file=%s  steps=%d scripts=%d"
          % (len(errs), len(warns), rel, len(tpl.get("steps") or []),
             len(tpl.get("scripts") or [])))
    if errs:
        print("LINT RESULT FAIL")
        return 1
    if a.publish:
        ok, code, detail = E.publish(tpl)
        print("PUBLISH %s %s" % ("OK" if ok else "FAIL", json.dumps(detail, ensure_ascii=False)))
        if not ok:
            print("LINT RESULT FAIL")
            return 1
    print("LINT RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
