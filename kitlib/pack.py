# -*- coding: utf-8 -*-
"""打包 + 校验和。四类跨平台坑在此一次性掐死：
  1) 文本 CRLF —— 上游用 newline="\n" 写；
  2) SHA256SUMS 不列自身（列了 sha256sum -c 恒 1 条 FAIL）；
  3) report/ 是打包时快照，不参与校验（买家跑一遍就 mismatch）；
  4) zip 条目固定 date_time / create_system / STORED，使两侧字节可比。
"""
import hashlib
import os
import sys
import zipfile

# dist/ 是本包自身的产物目录（dist/sop2584.zip）：不进 zip，否则重跑一次就把上一版
# zip 套进新版 zip，SHA256SUMS 也会因自我引用而恒假。report/ 同为打包时快照，同理跳过。
SKIP_DIRS = {"__pycache__", ".git", "report", "dist", ".pytest_cache", ".hypothesis",
             "_frames"}
SKIP_FILES = {"SHA256SUMS.txt"}
# 以 _ 开头的一律是本地工作件（投标私有件、调试脚本、变异日志），
# 「列举前缀」必然漏，改为通配 + 白名单例外（这条坑已复发多次）。
KEEP_NAMES = {"__init__.py", "__main__.py"}
# 不进 SHA256SUMS **但仍在 zip 里**的文件：xlsx 是 zip、条目带本地时间与
# create_system，openpyxl 每次写出的字节都不同（实测重跑 gen 后恰好 1 条不一致）。
# 对它做字节校验只会得到恒假的「失败」，正确做法是改比单元格值（另出 CSV 转储）。
SUMS_SKIP_EXT = {".xlsx"}
# 进 zip 但不进 SHA256SUMS 的路径前缀：截图是浏览器渲染产物，换浏览器/换平台
# 重新生成后字节就会变，列进校验和会让买家跑一遍 gen 就 mismatch（#2757 实测）。
SUMS_SKIP_PREFIX = ("docs/shots/", "docs/_frames/")
FIXED_DT = (2026, 1, 1, 0, 0, 0)


def sha(path):
    h = hashlib.sha256()
    h.update(open(path, "rb").read())
    return h.hexdigest()


def walk(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
        for fn in sorted(fns):
            if fn in SKIP_FILES or fn.endswith(".pyc"):
                continue
            if fn.startswith("_") and fn not in KEEP_NAMES:
                continue
            fp = os.path.join(dp, fn)
            yield os.path.join(fp), os.path.relpath(fp, root).replace(os.sep, "/")


def write_sums(root, items):
    lines = ["%s  %s" % (sha(fp), rel) for fp, rel in items]
    path = os.path.join(root, "SHA256SUMS.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
        f.write("# 本文件不列出自身；report/ 为打包时快照，不参与校验。\n")
    return path, len(lines)


def build(root, zip_path):
    items = list(walk(root))
    non_ascii = [rel for _, rel in items if not rel.isascii()]
    if non_ascii:
        print("NON-ASCII FILENAME", non_ascii)
        return 2
    keep = [it for it in items
            if os.path.splitext(it[0])[1].lower() not in SUMS_SKIP_EXT
            and not it[1].startswith(SUMS_SKIP_PREFIX)]
    sums, n = write_sums(root, keep)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as z:
        for fp, rel in items + [(sums, "SHA256SUMS.txt")]:
            zi = zipfile.ZipInfo(rel, date_time=FIXED_DT)
            zi.create_system = 0
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = 0o600 << 16
            z.writestr(zi, open(fp, "rb").read())
    print("FILES %d  SHA256SUMS %d  ZIP %d bytes  sha256 %s"
          % (len(items) + 1, n, os.path.getsize(zip_path), sha(zip_path)))
    return 0


def verify_sums(root):
    """返回 (条数, 不一致列表)。"""
    path = os.path.join(root, "SHA256SUMS.txt")
    n, bad = 0, []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        n += 1
        h, _, rel = ln.partition("  ")
        fp = os.path.join(root, rel)
        if not os.path.exists(fp) or sha(fp) != h:
            bad.append(rel)
    return n, bad


if __name__ == "__main__":
    sys.exit(build(sys.argv[1], sys.argv[2]))
