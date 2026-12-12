# -*- coding: utf-8 -*-
"""五单共用的文档构建器：由实跑结果生成 README / DATA_PROVENANCE / ACCEPTANCE。

三个数字一律不手写：断言条数与通过数从 verify 的 SUMMARY 行取，变异数从
spec.json 的 mutations 取，PII 命中数从 pii_scan 的 stdout 取。
抓不到就写「（未取到——视为未通过）」，绝不填空泛的「已通过」。
"""
import json
import os
import re
import subprocess
import sys

MISS = "（未取到对应行——视为未通过）"


def run(args, cwd):
    p = subprocess.run([sys.executable] + args, cwd=cwd, capture_output=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("WROTE %s %d bytes" % (os.path.basename(path), os.path.getsize(path)))


def build(root, spec_doc):
    """spec_doc: {title, intro, scale, engine_rel, render_rel, files, acs, deps, fiction,
                 nondeterministic_note, mutations(list), verify_cmd}"""
    docs = os.path.join(root, "docs")
    # 1) 实跑 verify 取真实输出
    rc, vout = run([os.path.join("tools", "verify.py")], root)
    vlines = vout.strip().splitlines()
    n_all = n_pass = 0
    m = re.search(r"SUMMARY (\d+)/(\d+) PASS", vout)
    if m:
        n_pass, n_all = int(m.group(1)), int(m.group(2))
    else:
        n_all = len([l for l in vlines if l.startswith("[PASS]") or l.startswith("[FAIL]")])
        n_pass = len([l for l in vlines if l.startswith("[PASS]")])
    n_mut = len(spec_doc.get("mutations") or [])
    mut_log = ""
    p_mut = os.path.join(root, "_mut.log")
    if os.path.exists(p_mut):
        mut_log = open(p_mut, encoding="utf-8", errors="replace").read()
    mm = re.search(r"CAUGHT (\d+) / MISSED (\d+) / INVALID (\d+)", mut_log)
    mut_sum = "CAUGHT %s / MISSED %s / INVALID %s" % mm.groups() if mm else "（未取到）"

    # 2) ACCEPTANCE：逐条 AC 从 verify 输出里按 [ACn] 抓
    L = ["# ACCEPTANCE — 逐条验收标准判定", "",
         "每条 AC 的四元组：**原文 / 判定方式 / 复核命令 / 实际输出原文**。",
         "「实际输出原文」是 `python tools/verify.py` 在交付包内的真实 stdout，逐字抄录、未经修改。", ""]
    for cid, src, how, prefixes in spec_doc["acs"]:
        picked = [l for l in vlines if l.startswith(tuple(prefixes))]
        L += ["## %s" % cid, "",
              "**原文**：%s" % src, "",
              "**判定方式**：%s" % how, "",
              "**复核命令**：`python tools/verify.py`", "",
              "**实际输出原文**：", ""]
        L += picked or [MISS]
        L += [""]
    L += ["## 汇总", "", "```", "SUMMARY %d/%d PASS" % (n_pass, n_all),
          "MUTATION SUMMARY  %s" % mut_sum, "```", ""]
    write(os.path.join(root, "ACCEPTANCE.md"), "\n".join(L))

    # 3) DATA_PROVENANCE
    rc2, pout = run([os.path.join("tools", "pii_scan.py")], root)
    mp = re.search(r"scanned=(\d+) hits=(\d+)", pout)
    scanned, hits = (mp.group(1), mp.group(2)) if mp else ("?", "?")
    import hashlib

    def sha(rel):
        with open(os.path.join(root, rel), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    P = ["# DATA_PROVENANCE — 数据来源与可复核性", "",
         "本包**不含任何真实个人信息或企业信息**，全部示例数据由脚本生成、可完整重放。", "",
         "| 项 | 值 |", "| --- | --- |",
         "| 生成脚本 | `tools/gen.py`（写出全部交付物） |",
         "| 引擎 sha256 | `%s`" % sha(spec_doc["engine_rel"]),
         "| 渲染脚本 sha256 | `%s`" % sha(spec_doc["render_rel"]),
         "| 随机性 | 无随机数生成器；%s |" % spec_doc["nondeterministic_note"],
         "| 种子 | 不适用（无随机） |",
         "| 重跑命令 | `python tools/gen.py` |",
         "| 产出规模 | %s |" % spec_doc["scale"],
         "| PII 扫描 | `scanned=%s hits=%s`（手机号/邮箱/身份证/银行卡四类正则） |"
         % (scanned, hits),
         "", "## 虚构声明", "", spec_doc["fiction"], "",
         "## 数据可复核方式", "",
         "1. 运行 `python tools/gen.py`，全部交付物由引擎重新生成；",
         "2. 运行 `python -m pytest tests -q`，用例把页面/文档内容与**手写字面量**逐项比对"
         "（字面量写在测试文件里，不读引擎常量，避免同源自证）；",
         "3. 运行 `python tools/verify.py` 复看逐条 AC 的实测输出。", ""]
    write(os.path.join(root, "DATA_PROVENANCE.md"), "\n".join(P))

    # 4) README
    R = ["# %s" % spec_doc["title"], "", spec_doc["intro"], ""]
    R += ["## 一条命令复跑", "", "```",
          "python tools/gen.py        # 重新生成全部交付物（幂等，两侧字节一致）",
          "python -m pytest tests -q  # 用例逐条比对（%d 条断言来自 verify，用例另计）" % n_all,
          "python tools/verify.py     # 逐条 AC 断言 + 交叉核对（%d/%d PASS）" % (n_pass, n_all),
          "python tools/mutate.py     # 变异测试：改坏 %d 处，每处都必须让测试变红" % n_mut,
          "python tools/build_docs.py # 由实跑结果重建本 README 与 ACCEPTANCE",
          "python tools/make_zip.py   # 打包并生成 SHA256SUMS", "```", ""]
    if spec_doc.get("deps"):
        R += ["## 环境依赖", ""] + ["- " + x for x in spec_doc["deps"]] + [""]
    R += ["## 目录与交付物", "", "| 路径 | 内容 |", "| --- | --- |"]
    R += ["| `%s` | %s |" % (p, d) for p, d in spec_doc["files"]]
    R += ["", "## 自检读数（本包实测）", "",
          "| 项 | 读数 |", "| --- | --- |",
          "| verify 断言 | %d/%d PASS |" % (n_pass, n_all),
          "| 变异测试 | %s（共 %d 处） |" % (mut_sum, n_mut),
          "| PII 扫描 | scanned=%s hits=%s |" % (scanned, hits),
          "| pytest | 见 `python -m pytest tests -q` 输出 |", "",
          "## 跨平台说明", "",
          "全部文本文件显式以 LF（newline 参数设为换行符）写出，Windows 与 Ubuntu 两侧生成物字节一致；",
          "校验和只覆盖文本产物（截图等渲染产物不进校验和——它们随浏览器版本变化）。", ""]
    write(os.path.join(root, "README.md"), "\n".join(R))
    return {"verify": (n_pass, n_all), "mut": mut_sum, "pii": (scanned, hits)}
