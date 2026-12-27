## HermesNext 1.0

独立构建版 HermesNext，在保持上游源码零差异的前提下，以构建期叠加方式提供完整简体中文、独立 `hermesnext://` 深链、本地灵动岛与后台保活、聊天增强工具及多项稳定性修复。

- **独立并存与深链隔离**：独立 Bundle ID（`com.whale7.hermesnext`）与专属 `hermesnext://` URL Scheme，可与官方 Hermes 并行安装，共享扩展、小组件与看板深链均独占回跳 HermesNext。
- **本地灵动岛与后台通知**：无需 APNs 即可使用本地灵动岛（含步数/计划进度、单行计时器与 3 km 粗略定位按需保活）及独立后台完成/审批本地通知。
- **聊天增强与多网关体验**：支持上下文用量详情与安全压缩、我的提问大纲跳转、多选消息导出 Markdown/TXT、Magpie 控制台、Bot 模型切换、多网关队列隔离与桌面快捷方式置顶。

### Build 77 (December 27, 2026)

- **Upstream sync (`vburojevic/hermes@c8272da`)**: Integrates 30 upstream commits since `ca83208`, including native `created_source` classification for `local` sessions (resolving #180), per-gateway persisted Chats/Bots filters (`InboxFilterPreferences`), redesigned Voice & Audio settings with inline voice previews and provider error messages, full live call captions/transcripts with per-chat call deletion (`CallLinesStore`), microphone readiness diagnostics and accurate live-fallback notices, post-compaction paging fix, native `ComposerDraft` queued-edit preservation, Bot chat launch loading fix, Widget `views.json` sealed migration fixes, and `MEMORY_APP` lock-screen notification category.
- **Overlay adaptations & localization**: Adapted `resting_and_local_items_fix`, `composer_attachment_send_race`, `persist_queue_paused`, `helper_store_session_reset_fix` (`fetchLatest`), and `waiting_queue_migration` (`SavedChatsMerge.joining` + `TalkCenter.shared.keepCalls`) to upstream `c8272da`; recognized upstream's native `InboxFilterPreferences` and `ComposerDraft` implementations; added 54 Simplified Chinese UI translations covering the new Voice & Audio, Talk Captions, microphone diagnostics, and Bot Mode sign-in screens.

### Build 76 (December 22, 2026)

- **Stability & Swift `-O` safety (#193, #194, #195)**: Rewrote the injected `PushCenter.swift` away-presence `Task` closure to use a single return point (avoiding `swiftlang/swift#92698` `-O` miscompile) and wired `Scripts/check-awaited-result.py` as a hard gate across `hermesnext-ios.yml`, `upstream-sync.yml`, `codemagic.yaml`, and `HermesNext-CI`; preserved existing Keychain `accessHeaders` when re-adding a gateway with the same URL; replaced `Dictionary(uniqueKeysWithValues:)` in card-style Chats pagination with `uniquingKeysWith:` plus `stableID` deduplication in `HermesNextChatBucket.group`.
- **Composer & Bot defaults (#197, #198)**: Added `ok != false` validation before clearing Bot session model overrides in `HermesNextBotModelControls.swift` and tracked `HermesNextBotModelSettings.shared.revision` in `ComposerView.resolveModelAnchor()` so Edit Bot changes refresh the composer immediately; fixed the `AttachmentLoader.load` begin/end async race with `await begun.value` and included `pendingAttachmentLoads` in compact `ComposerCargo`.
- **Localization, tooling & docs (#196, #199, #200)**: Added 44 Simplified Chinese translations covering all 10 new `5be79fe..ca83208` UI strings (Inspector Review Desk, `MachineToken`) plus Composer Model Anchor and Outcome Work Summary; fixed 4 Python 3.14 `SyntaxWarning` escape sequences with a `py_compile -W error::SyntaxWarning` CI gate; updated `docs/HANDOFF.md` baseline to Build 75 and removed stale `branchBanner` references.

### Build 75 (December 22, 2026)

- **Upstream sync (`vburojevic/hermes@ca83208`)**: Integrates 10 upstream commits since `5be79fe`, including iPad Inspector Review Desk (50/50, Wide Desk, full screen), small-screen Composer keyboard-safe layout and readable error banners, faster Mac gateway switching, animated PNG inside SVG support, off-main-thread skill editor diffing, Version History scroll-to-build, and raw-number widget chart consistency.
- **Overlay adaptations**: Adapted `chat_list_style` (lazy `limit` paging in `SidebarView`), `composer_attachment_send_race` (`!rowsAreChips` guard in `ComposerView`), `waiting_queue_migration` (`PreloadedReads` and `WaitingChatStore` serial `disk.sync`), `bot_compact_single_flight` (`problem(error, .backend)`), and the executable Swift queue-migration test fixture (`PreloadedReads.swift`). All 59 overlays verified active with zero upstream Git diff.

### Build 74 (December 22, 2026)

- **Release repair**: Match app MainActor isolation in the executable Swift queue-migration fixture, wait for actual asynchronous persistence before disk fault injection and cleanup, and compile then execute the fixture. Preserve the storage fault cases and add on-disk assertions.
- **Parallel release safety**: hosted publication recognizes an existing same-source Release and refuses to overwrite a different source. Build 73 retries had already targeted a different immutable SHA; reserve Build 74 for these changes.

### Build 73 (December 22, 2026)

- **Full upstream sync**: `vburojevic/hermes@5be79fe` (27 additional commits after Build 72's baseline), including multi-provider live voice, chat pins, detachable Inspector results, unified model/effort composer, task delivery diagnostics and improved Bot credential recovery.
- **Compatibility**: use upstream session mutations and model defaults for Bot model controls and effort settings; preserve confirmation tokens and migrate legacy preferences. Adapt retryable error cleanup, attachment-load gating, queue reconciliation, reconnect and compaction checks to the new lifecycle. Retain upstream delegated-voice token ownership.
- **Localization and validation**: 116 new Simplified Chinese entries; strict integration checks require all 59 overlay IDs and zero protected-path diff. iOS build and device-level verification are separate release gates.

### Build 72 (December 22, 2026)

- **Upstream Sync (#188)**: Sync upstream `vburojevic/hermes@615b2e7` (3 commits).
- **Bot Mode connection**: Stop early WebSocket upgrade rejection from hanging connection setup; classify Edit Gateway sign-in refusals using the same connection handling as live Bot Mode.
- **Restored navigation**: Return to the list if the gateway confirms that the Bot for a restored chat was deleted; do not decide from a cached roster.
- Later upstream changes remain pending overlay compatibility validation; no new HermesNext overlays are introduced in this build.

### Build 71 (December 20, 2026)

- Prevented settled-question receipts with missing non-nil anchors from attaching to the newest Assistant reply; receipts wait while earlier pages remain unloaded and are pruned once history is fully loaded (#179).
- Persisted the selected Chats origin filter (`InboxShow`) across app launches in Release, falling back safely to This App when unset or invalid (#183).
- Added a per-block Wrap / Unwrap toggle to `CodeBlockView` while keeping >400-char safety wrapping and full-code Copy intact (#182).
- Refreshed `docs/HANDOFF.md` to match the current release and dual-channel CI workflow (#187).

### Build 70 (December 20, 2026)

- **Upstream Sync (#175)**: Sync upstream `vburojevic/hermes@33dce88` (2 commits: `CHANGELOG.md` and relay cleartext test ciphertext filtering).
- **CI & Overlay Hygiene**: Switch `upstream-sync.yml` to real `check-hermesnext-overlays.py --allow-degraded` validation instead of grepping unit-test `::warning::` output; remove unused `PushCenter.swift` dead anchor guard from `live_activity.py`; update self-hosted `HermesNext-CI` (`build-hermesnext.yml`) to skip duplicate same-SHA releases, trigger `hermesnext-sidestore-source.yml`, and send optional Bark notifications.

### Build 69 (December 20, 2026)

- **Bot Reasoning Picker & Storage Cleanup (#171)**: Clamp `HermesNextBotEditModelSection` reasoning effort selection against the active model's declared efforts to prevent blank Picker tags after switching default models; remove orphaned `FollowUpQueues/` and `Outbox/` directories on gateway deletion (`FollowUpQueueStore.hermesNextRemoveAll`), clean gateway-scoped chat storage on single chat / Bot other-chat deletion, guard legacy `parts.` removal in `letGoForFreshStart()`, and resolve `HermesNextContextUsage` gateway ID with `roster?.botID ?? workspace?.bot.id`.
- **Overlay & Localization Consolidation (#172)**: Unify duplicated overlay patch helpers (`ux_common.py`, `stability_common.py`, `chat_tools_common.py`) onto `common.py` and fold `zh-Hans-b64.json` / `zh-Hans-b65.json` into `zh-Hans-upstream-additions.json`.

### Build 68 (December 20, 2026)

- **Push APNs Re-Registration (#151)**: Re-register for remote notifications in `PushCenter.refreshAuthorization()` whenever notification permission is enabled in iOS Settings and `deviceToken` is still `nil`, avoiding a cold restart.
- **Duplicate Gateway & Push Mapping Guard (#154)**: Deduplicate same-`baseURL` gateways in `AppModel.addBot` and prevent `PushShared.remember` from overwriting an active gateway's `installationID → appID` mapping.
- **Widget Key Reload, Concurrent Away Sync & Scoped Withdraw (#157)**: Reload stale Widget `DeviceKey` cache on decrypt failure, execute `PushCenter.reportAway` concurrently within a 10 s budget, and scope `removeDelivered(requests:)` by gateway installation ID.
- **Gateway-Scoped Chat Storage & Cleanup (#167)**: Scope `parts`, `processes.cleared`, and `QuoteMemory` keys by gateway UUID to prevent cross-gateway collisions on shared Bot names, and clean up `goal.` / `parts.` / `processes.cleared.` / `quotes.` prefixes on gateway deletion.

### Build 67 (December 20, 2026)

- **Chat Lifecycle (#162–#165):** 集中修复 4 项聊天残留状态与跨网关串态问题：
  - **Retryable Error (#162):** 远端/其他设备开始运行或落库更新回复后，自动清除过期的可重试 `turnError` 失败卡片，避免误重发旧消息。
  - **Aside & Background (#163):** 会话休眠（`session.reclaimed`）或新会话重置时自动清理未完成的 Ask Aside 与后台运行等待项，并为 `BackgroundStartedLine` 增加手动关闭按钮。
  - **Goal Isolation (#164):** `/goal` 置顶目标栏在 `UserDefaults` 中按网关 UUID 隔离存储，彻底避免多网关同名 Bot 串态。
  - **HelperStore (#165):** `latestTeamID`（`⌥⌘T`）优先打开活跃或已锚定的助手团队，并在 Bot 压缩生效或新会话重置时清理旧 `HelperStore` 内存态。

### Build 66 (December 20, 2026)

- **Helpers (#159):** 修复历史已失败的助手团队卡片反复黏附到后续每一条新回复上（杀掉 App 重开仍复现）且耗时持续增长的问题：`HelperStore.unanchoredTeamIDs` 改为仅挂载仍在运行（`isLive`）的未锚定团队，`HelperTracker.reconcile` 优先采用 `completed_at` 作为团队完成时间。

### Build 65 (December 19, 2026)

- **Upstream (#148):** 同步上游至 `vburojevic/hermes@8e751d5`（8 commits），涵盖 Tailscale 配对与 Serve MagicDNS 检测、iPhone Duo 欢迎页适配、设置页网关弹窗路由优化、以及 Bot Mode 网关 4513 stall 自动重连（#391）；适配 `gateway_order` 与 `language_entry.phone_welcome` 两处新锚点，补齐新增 9 条简体中文词条，并解除 `HermesNextAboutView` 对可选组件的编译硬耦合（OV-02）。
- **Queue Migration (#149):** 修复正常会话旧队列迁移 `loadAndMigrate` 两处数据丢失风险：将 `queue` 与 `outbox` 拆分独立迁移避免互斥跳过，并改用 `FollowUpQueueStore.saveSync` / `saveOutboxSync` 同步落盘 + 直读磁盘校验后才清理旧键。
- **Context Usage (#150):** 修复上下文用量查询遇 RPC 4001 时未清空失效 `runtimeSessionID` 导致重试无效的问题，现通过 `hermesNextEnsureRuntime(forceRefresh: true)` 强制重连运行时。
- **Local Live Activity (#153):** 修复本地模式灵动岛强杀重启后残留过期活动的问题，启动时自动清理无运行态对应的遗留本地活动，并为本地模式设置 15 分钟刷新式 `staleDate`。
- **CI & Security (#152, #155, #156):** 禁止 `allow_degraded_overlays` 降级诊断构建晋升为正式 Release 并标记 `degraded=true`；修复 `manifest` 中 `prepare` 状态硬编码、`upstream-sync` 漏检 `prepare.log` 警告及 `chat_tools` 漏列 `HermesNextMagpieQuota.swift`；Bark 测试推送改为同源重定向限制，防止跨源 302 泄露密钥（同时保留局域网/Tailscale 自建 `http://` 支持）。

### Build 64 (December 18, 2026)

- **Background Keep-Alive (#144):** 为本地后台保活新增统一 180 秒断连熔断看门狗，覆盖仅开后台通知、划掉灵动岛及实时活动未启用的全部路径；收紧 `usesLocalKeepAlive` 并在无活跃灵动岛与后台通知需求时立即停止定位，杜绝「直到任务完成」档位断连后无限期耗电。
- **Plugins (#143):** 修复多 Profile 插件巡检 4 处边界缺陷：半途退出取消巡检后重进页面自动续扫缺口；修复 `connected()` 在 `work != nil` 期间吞掉重连补检信号；从 `missingProfiles` 剔除 `.refused` 等非 `.unread` 永久错误避免无效重试；仅在巡检中或尚无快照时显示骨架屏并消除悬空 `· `，红卡转圈按本轮目标 Profile 精准显示。
- **Magpie (#145):** 修复 Magpie 设置页密码框键入后退格清空，点保存会静默删除 Keychain 已绑定只读密钥的问题，将清除密钥语义严格收敛至显式清除按钮。
- **Bot Models (#146):** 编辑 Bot 默认模型/思考深度以及会话内 `/reasoning` 现会同步至该 Bot 在 `loadedChatConversations` 中所有已打开的空闲会话，且不再误实例化未打开的主 Bot Chat。
- **Localization (#147):** 补齐 Widgets（桌面 Bot 小组件、灵动岛助手数、AppIntents）、NotificationContent（富通知预览与卡片填充）、Share（`Photo`、`More` 与无障碍标签）及主应用共 44 条简体中文词条。
- **UITests (#142):** 新增轻量构建期补丁，适配 `BotChatTitle` 改为下拉菜单后的 `ToolbarButtonsUITests.testTheBotsTitleOpensItsSettings`。

### Build 63 (December 18, 2026)

- **Plugins (#139):** 修复多 Profile 插件巡检体验缺陷：保留串行巡检避免后端 Python GIL 竞争，改为逐 Profile 增量合并并实时显示检查进度（`正在检查 X…（n/N）`）；单张红卡「重新检查」改为定向重查该 Profile 并新增加载旋转与防连点禁用态；遇到 WebSocket 断连立即熔断止损、保留已有绿勾条目，重连后自动定向补检未完成/失败 Profile。

### Build 62 (December 18, 2026)

- **Upstream:** 同步上游至 `vburojevic/hermes@2f91a8e`（37 commits）：涵盖冷启动提速与 Keychain 批量读取、聊天与缓存内存上限治理、空闲唤醒与后台轮询降耗、公式/图表/卡片滚动缓存复用、FollowUp 队列异步后台写入、Talk 语音回复兜底播放、macOS 本地环回 Bot 重连恢复以及无 Key 网关的 Bot 推送与灵动岛路由。
- **Overlays:** 适配 10 处上游重构锚点（`resting_and_local_items_fix`、`chinese_voice_barge_in`、`composer_attachment_send_race`、`queue_store_safe_write`、`bot_forwarded_queue`、`waiting_queue_migration`、`chat_message_export`、`bot_reconnect_refresh`、`local_live_activity`、`badge_quick_actions`）；在保留上游异步队列写入性能的同时，保持等待队列迁移同步落盘校验，全部构建期叠加 0 降级通过。
- **Security & Perf:** 加固原生 Magpie 控制台 WebView 的导航策略（拦截非 `http`/`https`/`about` 协议跳转并统一同源判定逻辑），并将聊天工具栏 Key 存在态检查切换为缓存读取以消除主线程同步 Keychain IPC。

### Build 61 (December 15, 2026)

- **Upstream:** 同步上游至 `vburojevic/hermes@a13a06d`（2 commits）：Sparkle 升级至 2.11.0（Mac），并引入 Inbox 列表按行订阅、输入框打字隔离重绘与 Inspector 懒加载性能优化。
- **Magpie Quota (#136):** 修复钱包型额度窗口（如 `qwenwork` 返回数字 `balance`）导致整包解码失败的 P0 阻塞与假 `100%` 进度条错显，新增逐卡/逐窗容错解码与独立解码错误提示；将「设置 → 关于 → Magpie 控制台」保存入口移至 Key 分区下方并新增顶栏保存按钮；缓存 Keychain 存在态避免菜单重绘同步 IPC，修复相对时间中英混排并补充主窗过期标记。
- **Overlays:** 适配 `chat_list_style`（`ChatSessionRows` / `workspace.selected`）与 `bot_model_controls`（`conversation.offersOpenScreen`）上游锚点，优化原生「Magpie 额度」缺 Key 跳设置保存后的自动回跳。

### Build 60 (December 15, 2026)

- **Magpie:** 聊天 `···` 菜单新增原生「Magpie 额度」视图（仅读取 `/v1/magpie/quotas?kept=1` 缓存，零上游风控请求），按当前会话模型自动匹配 Antigravity（`Gemini` / `Claude & GPT` 分池）等订阅卡片，并支持本机 Keychain 主机绑定只读 Gateway Key 与连接测试（#134）。

### Build 59 (December 15, 2026)

- **Localization:** 补齐上游 `8edd8e2` 新增的约 190 条简体中文词条，并新增 `HermesShare` 共享扩展独立中文词库注入（#128）。
- **Bots:** 修复 Bot 多会话（`isOtherBotChat`）初始化未按自身 `botchat:` 键重载 `queuePaused` 的串态/丢失问题（#129）。
- **Quick Actions:** 桌面图标长按角标快捷方式新增 `botchat:<bot>:<id>` 解析与路由支持（#130）。
- **Version History:** 修复 Build 100+ 字符串排序隐患（改为 HermesNext 分区数值降序），将 `CHANGELOG.md` 叠加纳入强校验门禁并修正历史条目（#131）。
- **Share & CI:** 同步将 `HermesMacShare` 路由至 `hermesnext://`（#132），并在主仓 CI 边界校验纳入 `Share/` 与 `CHANGELOG.md`。

### Build 58 (December 15, 2026)

- **Upstream:** 同步上游至 `vburojevic/hermes@8edd8e2`（28 commits）：引入 iOS/Mac 共享扩展、主屏/锁屏 Bot 小组件、版本历史页、Bot 存档重开与多会话、Skills 开关、公式/图表/链接卡片小组件及自定义请求头。
- **Share & Widgets:** 为 `HermesShare.appex` 与 `BotWidget` 适配 `hermesnext://` 独立深链路由，并在 CI 流水线补齐 `HermesShare.appex` 打包与 Bundle ID 强校验。
- **Version History:** 构建期叠加注入 HermesNext 与上游双层更新日志，在「设置 → 关于 → 版本历史」优先展示 HermesNext 构建记录并保留完整上游历史。
- **Overlays:** 适配 7 处上游重构锚点（聊天菜单、队列键、分屏设置、关于页、通知路由、休眠清理、根视图小组件任务），全部定制叠加严格通过校验。

### Build 57 (December 15, 2026)

- **Chat:** 网关转发队列接入 `prompt.receipt` 核销与非文本消息指纹匹配，修复 Bot 图片归属延迟绑定与上下文用量冷开刷新（#111–#115）。
- **Live Activity:** 后台本地灵动岛与保活断连判定优先读取 Bot WebSocket 连接态，展开态右上角计时器强制单行防折行（#113、#118）。
- **Build:** 新增全量 Overlay 强校验门禁与纯 Foundation Swift 逻辑单测直编（#116、#117）。

### Build 56 (December 14, 2026)

- **Chat:** 修复非 `session_authority` 后端下「由此分支 / 编辑并重发」报错 4000（移除旧版 `session.branch` 请求中服务端未开放的 `omit_messages` 字段，#109）。
