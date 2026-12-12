# -*- coding: utf-8 -*-
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build as BD
CFG = json.load(open(os.path.join(ROOT, "_doccfg.json"), encoding="utf-8"))
r = BD.build(ROOT, CFG)
print("BUILD_DOCS", r)
