# -*- coding: utf-8 -*-
"""变异测试：把引擎改坏一处，先重跑 gen 让产物跟上，再跑 pytest，必须变红。

为什么要先重跑 gen：模板正本与 docs/ 都是从引擎生成的产物，只改引擎不重新生成，
断言读到的仍是旧产物，于是「改坏一处」会安静通过——这是变异机制失效，不是断言太弱。

三种结局分开记：
  CAUGHT   有用例级 FAILED 行（真的抓到了）
  MISSED   仍全绿（断言没咬住，或数据里没有能区分该分支的输入）
  INVALID  锚点没命中 / 改完语法错（变异本身失效，必须修锚点而不是当成没抓到）
全程只在临时副本里改，交付树只读。
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = json.load(open(os.path.join(ROOT, "spec.json"), encoding="utf-8"))
PY = sys.executable
COPY = ["pkg", "tests", "tools", "kitlib", "sop", "docs", "spec.json"]


def run(args, cwd):
    p = subprocess.run([PY] + args, cwd=cwd, capture_output=True, encoding="utf-8",
                       errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def prep(dst):
    for item in COPY:
        src = os.path.join(ROOT, item)
        tgt = os.path.join(dst, item)
        if os.path.isdir(src):
            shutil.copytree(src, tgt, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, tgt)


def main():
    muts = SPEC.get("mutations") or []
    if not muts:
        print("NO MUTATIONS")
        return 0
    # 原件基线：副本里先跑一遍，必须全绿，否则后面「变红」不能归因给变异
    base = tempfile.mkdtemp(prefix="mut_base_")
    prep(base)
    rc, out = run(["-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
                   "-o", "addopts=", "tests"], base)
    if rc != 0:
        print("[FAIL] 原件基线不绿，变异结论不可信：rc=%d" % rc)
        print(out[-1500:])
        return 2
    print("[OK] 原件基线全绿（副本内 %d passed）" % len(re.findall(r"\bpassed\b", out)))
    caught = missed = invalid = 0
    detail = []
    for i, (name, rel, old, new) in enumerate(muts, 1):
        d = tempfile.mkdtemp(prefix="mut_%02d_" % i)
        prep(d)
        path = os.path.join(d, rel.replace("/", os.sep))
        if not os.path.exists(path):
            print("[INVALID] %s  文件不存在 %s" % (name, rel))
            invalid += 1
            detail.append((name, "INVALID", "file_missing"))
            continue
        src = open(path, encoding="utf-8").read()
        if old not in src:
            print("[INVALID] %s  目标行未找到 %s" % (name, rel))
            invalid += 1
            detail.append((name, "INVALID", "anchor_missing"))
            continue
        open(path, "w", encoding="utf-8", newline="\n").write(src.replace(old, new, 1))
        # 语法自检：编译不过记 INVALID，不算抓到
        rc_c, out_c = run(["-m", "py_compile", rel], d)
        if rc_c != 0:
            print("[INVALID] %s  改完语法错：%s" % (name, out_c.strip().splitlines()[-1:]))
            invalid += 1
            detail.append((name, "INVALID", "syntax"))
            continue
        # 先让产物跟上，再断言
        run([os.path.join("tools", "gen.py")], d)
        rc2, out2 = run(["-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
                         "-o", "addopts=", "tests"], d)
        # verify.py 里的 AC 断言（含各单 PROBES 探针）同样是交付自检的一部分。
        # 只跑 pytest 会让「探针断言」这条防线的变异永远抓不到——那是假绿。
        rc_v, out_v = run([os.path.join("tools", "verify.py")], d)
        if rc_v != 0:
            fails = [l for l in out_v.splitlines() if l.startswith("[FAIL]")]
            out2 += "\n" + "\n".join("[FAIL] " + l for l in fails)
            rc2 = rc2 or 1
        nf = len(re.findall(r"\bFAILED\b", out2)) + len(re.findall(r"^\d+ failed", out2, re.M))
        if rc2 != 0 and nf > 0:
            caught += 1
            first = [l for l in out2.splitlines() if l.startswith("FAILED")][:2]
            print("[CAUGHT] %s  -> 测试正确地变红了（%s）" % (name, first[0][:90] if first else "rc=%d" % rc2))
            detail.append((name, "CAUGHT", first[0] if first else ""))
        else:
            missed += 1
            print("[MISSED] %s  -> 改坏了但测试仍全绿（rc=%d）" % (name, rc2))
            detail.append((name, "MISSED", "rc=%d" % rc2))
    print("")
    print("说明：上面每条 CAUGHT 都是「故意改坏后测试变红」，这是它应该有的样子；")
    print("      要看的是 MISSED（改坏了但没被抓到）与 INVALID（改坏没生效，需重选锚点）。")
    print("MUTATION SUMMARY  CAUGHT %d / MISSED %d / INVALID %d  （共 %d 处）"
          % (caught, missed, invalid, len(muts)))
    return 0 if (missed == 0 and invalid == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
