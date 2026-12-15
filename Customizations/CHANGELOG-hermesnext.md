## HermesNext 1.0

独立构建版 HermesNext，在保持上游源码零差异的前提下，以构建期叠加方式提供完整简体中文、独立 `hermesnext://` 深链、本地灵动岛与后台保活、聊天增强工具及多项稳定性修复。

- **独立并存与深链隔离**：独立 Bundle ID（`com.whale7.hermesnext`）与专属 `hermesnext://` URL Scheme，可与官方 Hermes 并行安装，共享扩展、小组件与看板深链均独占回跳 HermesNext。
- **本地灵动岛与后台通知**：无需 APNs 即可使用本地灵动岛（含步数/计划进度、单行计时器与 3 km 粗略定位按需保活）及独立后台完成/审批本地通知。
- **聊天增强与多网关体验**：支持上下文用量详情与安全压缩、我的提问大纲跳转、多选消息导出 Markdown/TXT、Magpie 控制台、Bot 模型切换、多网关队列隔离与桌面快捷方式置顶。

### Build 58 (December 15, 2026)

- **Upstream:** 同步上游至 `vburojevic/hermes@8edd8e2`（28 commits）：引入 iOS/Mac 共享扩展、主屏/锁屏 Bot 小组件、版本历史页、Bot 存档重开与多会话、Skills 开关、公式/图表/链接卡片小组件及自定义请求头。
- **Share & Widgets:** 为 `HermesShare.appex` 与 `BotWidget` 适配 `hermesnext://` 独立深链路由，并在 CI 流水线补齐 `HermesShare.appex` 打包与 Bundle ID 强校验。
- **Version History:** 构建期叠加注入 HermesNext 与上游双层更新日志，在「设置 → 关于 → 版本历史」优先展示 HermesNext 构建记录并保留完整上游历史。
- **Overlays:** 适配 7 处上游重构锚点（聊天菜单、队列键、分屏设置、关于页、通知路由、休眠清理、根视图小组件任务），全部 43 项定制叠加严格通过校验。

### Build 57 (December 14, 2026)

- **Chat:** 网关转发队列接入 `prompt.receipt` 核销与非文本消息指纹匹配，修复 Bot 图片归属延迟绑定与上下文用量冷开刷新。
- **Live Activity:** 后台本地灵动岛与保活断连判定优先读取 Bot WebSocket 连接态，展开态右上角计时器强制单行防折行。
- **Build:** 新增全量 43 项 Overlay 强校验门禁与纯 Foundation Swift 逻辑单测直编。

### Build 56 (December 12, 2026)

- **Chat:** 新增上下文用量详情页与安全压缩、我的提问大纲跳转、多选消息导出 Markdown/TXT。
- **Stability:** 修复休眠提示残留、孤儿本地项排序、助手团队去重与模型设置持久化。
