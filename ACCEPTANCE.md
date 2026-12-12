# ACCEPTANCE — 逐条验收标准判定

每条 AC 的四元组：**原文 / 判定方式 / 复核命令 / 实际输出原文**。
「实际输出原文」是 `python tools/verify.py` 在交付包内的真实 stdout，逐字抄录、未经修改。

## AC1

**原文**：sop-lint 检查通过，导入后可以成功发布

**判定方式**：sop-lint 检查通过，导入后可以成功发布 —— 另用两条独立验证路径：路径一跑 sop_lint 命令行，路径二用引擎 lint_template() 重算（V03）；边界压在 E03 取 2 个步骤（下限 7）与 E04 取 1 条检查项（下限 2，差一）上；反向对照：检查器恒返回无错后 test_ac1_lint_e01_missing_field 必须变红（变异 M9 实测 CAUGHT）；全称断言：13 类规则逐条各有一条反例、四个断言逐个比对。

**复核命令**：`python tools/verify.py`

**实际输出原文**：

[PASS] [AC1] V01 sop-lint 0 error rc=0 lint=LINT 0 error / 0 warn
[PASS] [AC1] V02 发布成功 PUBLISH OK {"version": "1.0.0", "warns": 0}
[PASS] [AC1] V03 模板零 error（引擎自算） errors=0
[PASS] [AC1] V04 lint 正反向用例 lint pytest 19 passed 0 failed
[PASS] [AC1] V40 全量 pytest 47 passed / 0 failed
[PASS] [AC1] V50 PII 扫描 0 命中 hits=0

## AC2

**原文**：集成测试：虚构的 staff.offboarding_started 事件生成实例，第①步派给该员工所在会所的运营主管

**判定方式**：集成测试：虚构的 staff.offboarding_started 事件生成实例，第①步派给该员工所在会所的运营主管 —— 另用两条独立验证路径：路径一读生成实例第①步的 assignee（V11），路径二换一个会所运营主管重新生成（V12）并断言跟着换；边界压在「主管空串」与「正常姓名」两个值上（V13 空串必须抛 ValueError），另测 S06 落在最后工作日 2026-07-15 而 S01 落在发起日 2026-07-01；反向对照：把 assignee 写死常量后 test_ac2_supervisor_comes_from_event 必须变红（变异 M7 实测 CAUGHT）；全称断言：7 个步骤逐个断言 status=pending、两两不同。

**复核命令**：`python tools/verify.py`

**实际输出原文**：

[PASS] [AC2] V10 实例生成且步骤数正确 bind=staff steps=7
[PASS] [AC2] V11 第一步派给绑定对象责任人 assignee='虚拟运营主管甲'
[PASS] [AC2] V12 责任人来自事件而非常量 换人后 assignee='虚拟责任人乙'
[PASS] [AC2] V13 缺责任人抛错 ValueError=True
[PASS] [AC2] V14 正本声明的触发与绑定 event=staff.offboarding_started bind=staff steps=7

## AC3

**原文**：第④步执行后被交接员工名下未完成待办数为 0（测试）

**判定方式**：第④步执行后被交接员工名下未完成待办数为 0 —— 另用两条独立验证路径：路径一读实例上下文里的剩余待办读数（P01），路径二断言两个桩接口 mock_calls 的实际调用次数（P02）；边界压在转交 7/7 与 5/7 两个值上（5/7 必须被门禁拒并保持剩余 7，差 2 条），另测本来就是 0 条时转交 0 必须通过（P04）；反向对照：去掉「转交数量必须覆盖全部」这条守卫后 P03 必须变红（变异 M2 实测 CAUGHT）；全称断言：7 条待办逐条核对、剩余 pending 剩余 0。

**复核命令**：`python tools/verify.py`

**实际输出原文**：

[PASS] [AC3] P01 转交前待办数=7、转交 7 条后待办数=0 转交前=7 转交后=0 code=ok
[PASS] [AC3] P02 两个桩接口各被调用恰好 1 次 todo.batch_transfer=1 次 / crm.owner_change=1 次
[PASS] [AC3] P03 反证：只转交 5/7 被拒且待办仍为 7 code=custom_guard_failed detail={'转交数量': 5, '应转交': 7} 剩余=7
[PASS] [AC3] P04 边界：名下本就 0 条时转交 0 应通过 code=ok

## AC4

**原文**：未启用企业微信时第⑤步自动跳过（测试）

**判定方式**：未启用企业微信时第⑤步自动跳过 —— 另用两条独立验证路径：路径一读第⑤步 status（P05），路径二读 skip_reason 原文与 i['skipped'] 列表（P06）；边界压在 wx_enabled=False 与 True 两个值上（False 必须 skipped、True 必须 pending，两者互斥）；反向对照：把条件 expect 改反后 P05 必须变红（变异 M4 实测 CAUGHT）；全称断言：7 个步骤逐个断言状态、跳过原因逐字相等。

**复核命令**：`python tools/verify.py`

**实际输出原文**：

[PASS] [AC4] P05 未启用企业微信时第⑤步 skipped wx=False -> status=skipped
[PASS] [AC4] P06 跳过原因逐字等于模板声明 原因='未启用企业微信，客户继承步骤自动跳过'
[PASS] [AC4] P07 反证：启用企业微信时第⑤步仍 pending wx=True -> status=pending
[PASS] [AC4] P08 已跳过的第⑤步不能再被完成 code=step_not_pending

## AC5

**原文**：遗留未转交数大于 0 时第⑦步无法完成（测试）

**判定方式**：遗留未转交数大于 0 时第⑦步无法完成 —— 另用两条独立验证路径：路径一读第⑦步 status（P09），路径二读调用返回的 detail 里的遗留未转交数（P09）；边界压在遗留 2 条与 0 条两个值上（2 必须被拒、0 必须通过，差 2 条），另测「连字段都不填」必须被 missing_required_fields 拦下（P11）；反向对照：去掉「遗留必须为 0」这条守卫后 P09 必须变红（变异 M3 实测 CAUGHT）；全称断言：7 个步骤逐个断言状态、剩余 pending 剩余 0。

**复核命令**：`python tools/verify.py`

**实际输出原文**：

[PASS] [AC5] P09 遗留=2 时第⑦步被拒且仍 pending code=custom_guard_failed detail={'遗留未转交数': 2} status=pending
[PASS] [AC5] P10 遗留=0 时第⑦步可完成 code=ok status=done
[PASS] [AC5] P11 边界：不填遗留字段被门禁拦（不当 0） code=missing_required_fields

## 汇总

```
SUMMARY 30/30 PASS
MUTATION SUMMARY  CAUGHT 12 / MISSED 0 / INVALID 0
```
