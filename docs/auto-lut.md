# 自动场景 LUT（开发中）

基于 Wonder Lantern Community License 的本地修改版功能。发布时须免费、同许可公开源码并保留版权与许可声明，不得冒充官方发布。

## 目标

根据取景信号推荐照片 LUT 槽位（LUT01–LUT16），分两级落地：

1. **仅推荐（recommend）**：显示建议槽位，由用户确认切换。先做这一级。
2. **自动应用（auto）**：仅在真机验证切换时序、直方图是否受当前 LUT 影响之后启用。

## 当前状态

- 规则引擎：`src/zfc_extensions/features/photo/auto_lut_rules.py`，纯 Python，可离线回放。
- 信号：人物模式 + 有效脸数、直方图暗/亮占比、焦距；未知信号不等于无人。
- 防抖：连续命中才切换（滞回）、手动覆盖优先、空槽回退到通用槽或关闭。
- 配置模型：`features/photo/auto_lut_config.py`（AutoLutConfig）。字节格式复用共享 WLCF 容器（host.config 的 pack_config/unpack_config），独立 tag `WAU1`；四字负载为模式（0 关/1 推荐/2 自动）、五场景各 5 位槽位（0=关，1..16，与现有照片 LUT 的 16 槽一致）、两个保留零字。
- 菜单页：`features/photo/auto_lut_ui.py`（6 行：模式 + 五场景槽位，PAGE_INDEX 977），经 `features/menu/framework.py:336-338` 注册（仅当 photo-lut 同时启用），分类挂在 Image effects（framework.py:30）；构建开关 `auto-photo-lut`（build.py FEATURE_ORDER/MENU_FEATURES，framework 传入点 build.py:147）。行标签/标记共享 choice6 池（slots.py SHARED_POOLS）；ROOT/CURRENT 用 video 块超出其 3 行页面的两个预留槽 233/234（slots.py autolut_root/autolut_value，video 块由 11 缩为 9）。
- **该功能列为 EXPERIMENTAL（build.py EXPERIMENTAL_FEATURES），full 预设默认不包含**，须显式选 `auto-photo-lut` 预设，且菜单页注册要求同时启用 `photo-lut`（`full auto-photo-lut` 由 full 带入；独立构建须写 `photo-lut auto-photo-lut`，只选 auto-photo-lut 不会出现菜单项）；菜单页未经构建/真机验证前不进默认包。
- 测试：rules 22 + config 5 + ui 纯逻辑 5，共 32 个。

运行测试：

```bash
PYTHONPATH=src python3 -m unittest tests.test_auto_lut_rules tests.test_auto_lut_config tests.test_auto_lut_ui -v
```

## 未验证（重要）

- 构建已验证（2026-12-27）：官方固件 `Z_fc_0181.bin`（SHA-256 与 building.md 一致）+ zfc-patchkit `tables.json`（SHA-256 一致）就位后，`patch.py --card --menu-tab full auto-photo-lut` 成功生成 EG198581.BIN 与 ZFC/WL.PATCH，restore check 全部 OK。构建过程修复了菜单页四处问题：文本资源参数顺序（英文键+中文翻译）、ROOT/CURRENT 不能用共享池槽、缺 autolut_open/page_labels、selected_max 立即数不可编码（改 0x2000000）。**仍未真机验证**：菜单页 ARM 代码、choice6 共享槽、233/234 槽、PAGE_INDEX 977、配置持久化路径（WL.CFG/WAU1）均未在机身上跑过，上机前保持 EXPERIMENTAL。
- 机身信号未验证：脸框数据通路、直方图来源及其是否受当前 LUT 影响、LUT 切换时序。验证前 auto 模式保持默认关，recommend 亦仅为配置项，尚无取景信号接入规则引擎。
- 构图引导（脸框/眼点）与 HALD 反推 .cube 工具链的接入文档。

## 与上游同步

原版克隆保持干净作参照；本副本在 `feature/auto-lut-pose` 分支开发，新功能尽量放新文件、少改上游文件，降低合并冲突。上游更新时先更新原版克隆，再把 `origin/main` 合并进功能分支并跑测试。

## Update (ghost-and-polish)

- Live-view indicator: when the configured mode is recommend/auto, a small
  bar at the top right shows amber (recommend, one pip) or green (auto, two
  pips). Scene detection is still not connected, so the indicator shows the
  configured mode only and never claims a judged scene.
- Quick off: row 7 of the Auto photo LUT page sets the mode to Off in one
  press (persisted). Row labels share the choice6 pool; the quick-off label
  borrows one choice2 pool slot, its value slot is the shared empty slot.
- LUT strength already exists upstream: Image effects → LUT strength
  (100/75/50/25%, page 988, SWAR blending in photo_lut.py, included in
  `full` via photo-lut). Verified by tests/test_photo_lut_strength.py; no
  duplicate control was added. Preview mixing is scaled by
  PREVIEW_MIX_QUARTERS, so live-view strength may look weaker than capture.

## 真自动判定（2026-12-27，未真机验证）
模式=推荐/自动时，取景 overlay 每 250ms 采样：人脸数（检测表 kind=1）、焦距（0xC2016FF4，0.1mm）、亮度（LCD Y 平面 8x6 格 1Hz，暗<64/亮>192 占比，门控同 frame-probe）。
优先级：人像（有脸）> 高反差（暗>=30% 且亮>=20%）> 暗调（暗>=60%）> 广角（焦距<=24mm）> 通用。
同场景连续 3 次确认（离开人像需 5 次），切换冷却 3s。推荐模式只显示不切换；自动模式 RAM 切槽（不落盘）+预览刷新。
指示条：琥珀=推荐、绿=自动；白色点数=场景（1人像 2高反差 3暗调 4广角 5通用）。
手动改槽后自动暂停（latch），在菜单重新切换模式解除。一键关闭照常。
未验证：0 脸语义、亮度是否受当前 LUT 预览污染、apply_preview 在 draw 上下文耗时、EVF 下亮度不可用（回退焦距/通用）。
