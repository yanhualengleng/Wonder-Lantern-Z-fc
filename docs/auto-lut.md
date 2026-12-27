# 自动场景 LUT（开发中）

基于 Wonder Lantern Community License 的本地修改版功能。发布时须免费、同许可公开源码并保留版权与许可声明，不得冒充官方发布。

## 目标

根据取景信号推荐照片 LUT 槽位（LUT01–LUT16），分两级落地：

1. **仅推荐（recommend）**：显示建议槽位，由用户确认切换。先做这一级。
2. **自动应用（auto）**：仅在真机验证切换时序、直方图是否受当前 LUT 影响之后启用。

## 当前状态

- 规则引擎已落地为纯 Python 模块 `src/zfc_extensions/features/photo/auto_lut_rules.py`，与机身补丁代码解耦，可离线回放测试。
- 信号：人物模式 + 有效脸数、直方图暗/亮占比、焦距；未知信号不等于无人。
- 防抖：连续命中才切换（滞回）、手动覆盖优先、空槽回退到通用槽或关闭。
- 测试：`tests/test_auto_lut_rules.py`（22 个用例）。

运行测试：

```bash
PYTHONPATH=src python3 -m unittest tests.test_auto_lut_rules -v
```

## 未完成

- 菜单项与配置持久化（开关、场景→槽位映射）接入扩展菜单。
- 机身信号真机验证：脸框数据通路、直方图来源与 LUT 影响、切换时序。
- 构图引导（脸框/眼点）与 HALD 反推 .cube 工具链的接入文档。

## 与上游同步

原版克隆保持干净作参照；本副本在 `feature/auto-lut-pose` 分支开发，新功能尽量放新文件、少改上游文件，降低合并冲突。上游更新时先更新原版克隆，再把 `origin/main` 合并进功能分支并跑测试。
