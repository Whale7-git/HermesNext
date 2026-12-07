# HermesNext 构建期定制功能清单

HermesNext 坚持**上游源码零差异**原则：Git 仓库中所有上游受保护路径（`App/`、`Packages/`、`Push/`、`UITests/`、`project.yml`、`Hermes.xcodeproj`）均与上游 [`vburojevic/hermes`](https://github.com/vburojevic/hermes) 保持完全一致。所有定制修改仅在构建阶段由 `Scripts/prepare-hermesnext.py` 与 `Scripts/apply-hermesnext-customizations.py` 注入到临时工作区。

- **当前已验证上游基线**：`vburojevic/hermes@5cf0a54`
- **当前对应发布版本**：`1.0.22 (build22)`

## 定制功能总表

| 功能 ID | 注入脚本 / 函数 | 功能说明 | 接入位置（上游文件） | 外部依赖 | 兼容状态 | 失效 / 降级行为 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `prepare` | `prepare-hermesnext.py` | 替换 Bundle ID（`com.whale7.hermesnext`）、App 名称（`HermesNext`）、版本号/构建号，关闭 iCloud KV Sync 与 Sparkle 更新源 | `project.yml` | `Scripts/hermesnext-release.json` | ✅ `5cf0a54` 已验证 | **强阻断**：任一预期配置项缺失时直接 `sys.exit` 中止构建 |
| `catalog` | `apply_catalog` | 将已审核（`state == "translated"`）的简体中文词条合并或写入主应用词库 | `App/Resources/Localizable.xcstrings` | `Customizations/Localization/Localizable.xcstrings` | ✅ `5cf0a54` 已验证 | 存在旧版 `.strings`/`.stringsdict`、多份目录或源语言变更时，打 `::warning::` 并跳过，保留上游英文 |
| `hermespush_catalog` | `apply_hermespush_catalog` | 仅提取 `HermesPush` 实际引用的 `String(localized:)` 键注入其 `Bundle.module`（避免 Xcode 27 符号大小写冲突） | `Packages/HermesKit/Sources/HermesPush/Resources/Localizable.xcstrings` | `Customizations/Localization/Localizable.xcstrings` | ✅ `5cf0a54` 已验证 | `Resources` 目录缺失或布局变更时打 `::warning::` 并跳过，保留上游英文 |
| `widgets_catalog` | `apply_widgets_catalog` | 向 `Push/Widgets` 注入灵动岛与锁屏卡片简体中文词库（等待确认、需要你确认、已完成、未完成、拒绝/允许等） | `Push/Widgets/Localizable.xcstrings` | 无 | ✅ `5cf0a54` 已验证 | `Push/Widgets` 目录缺失或布局变更时打 `::warning::` 并跳过，保留上游英文 |
| `infoplist_catalog` | `apply_infoplist_catalog` | 注入 iOS 相机、麦克风、通知等系统权限弹窗的简体中文说明 | `App/Resources/InfoPlist.xcstrings` | `Customizations/Localization/InfoPlist.xcstrings` | ✅ `5cf0a54` 已验证 | 源文件缺失时静默跳过；布局变更时打 `::warning::` 并保留上游权限文案 |
| `native_language_settings` | `apply` | 向 `Info.plist` 写入 `UIPrefersShowingLanguageSettings = true`，启用 iOS 系统设置内语言切换 | `App/Resources/Info.plist` | 无 | ✅ `5cf0a54` 已验证 | 直接写入 `Info.plist`（若文件缺失将抛出异常中止脚本） |
| `theme` | `apply_theme` | 按行精准替换 `Theme.swift` 中的颜色/主题 Token | `App/Design/Theme.swift` | `Customizations/Theme/tokens.json` | ✅ `5cf0a54` 已验证 | **整套原子回退**：任一 Token 匹配次数不等于 1 时，打 `::warning::` 并完整保留上游主题 |
| `language_entry` | `apply_language_entry` | 在 iPhone 设置、分屏设置、Mac 设置及欢迎页（iPhone/iPad）注入应用内语言切换入口 | `App/Views/Settings/SettingsView.swift`<br>`App/Views/Settings/MacSettingsView.swift`<br>`App/Views/Welcome/WelcomeTour.swift` | `Customizations/Components/HermesNextLanguageSettings.swift` | ✅ `5cf0a54` 已验证 | 目标组件路径被占用时整项跳过；各 UI 入口逐个独立匹配，单处锚点变更仅跳过该入口并打 `::warning::` |
| `keyboard_send` | `apply_keyboard_send` | 将 `sendWithReturn` 同步至 iOS 软键盘 `returnKeyType`（`.send`/`.default`），并在非输入法组字状态下拦截换行直接发送 | `App/Views/Composer/PillTextView.swift` | 无 | ✅ `5cf0a54` 已验证 | **3 处锚点原子回退**：任一锚点失配则整项跳过并打 `::warning::`，退回上游换行行为 |
| `chat_list_style` | `apply_chat_list_style` | 仅在紧凑宽度（iPhone）且非 Bot 列表、非搜索态下启用 3 胶囊快捷栏 + 置顶/今天/昨天/更早分组 + 14pt 独立浅色卡片（支持在「关于 → HermesNext 定制」中随时开关） | `App/Views/Sidebar/SidebarView.swift` | `Customizations/Components/HermesNextChatListStyle.swift` | ✅ `5cf0a54` 已验证 | **4 处锚点原子回退**：任一锚点失配时删除已复制组件并打 `::warning::`，完整保留上游列表 |
| `gateway_order` | `apply_gateway_order` | 在设置页 `Hermes Gateways` 增加 `Reorder/Done` 拖拽排序，并通过 `UserDefaults` 同步至左上角网关切换菜单（支持在「关于 → HermesNext 定制」中随时开关，已防重复 UUID） | `App/Views/Settings/SettingsView.swift`<br>`App/Views/Sidebar/SidebarView.swift` | `Customizations/Components/HermesNextGatewayOrder.swift` | ✅ `5cf0a54` 已验证 | **跨双文件原子回退**：任一文件锚点失配时不修改两份文件、删除组件并打 `::warning::`，保留上游顺序 |
| `usage_millions` | `apply_usage_millions` | `UsageFooter.compact` 对 `>= 1,000,000` 的 Token 数显示 `M` 后缀（如 `9.7M` 替代 `9,742.0K`） | `App/Views/Chat/TurnExtras.swift` | 无 | ✅ `5cf0a54` 已验证 | 锚点失配时打 `::warning::` 并保留上游 `K` 格式 |
| `bot_reconnect_refresh` | `apply_bot_reconnect_refresh` | 切换登录方式/地址/用户名或凭据被拒时主动清理旧 Bot 凭据；密码模式按 URL+用户名绑定存入本机 Keychain 并在 Cookie 过期时单次静默重登；编辑网关保存遇拒时明确标红提示而不静默关闭，且 `BotRoster.reconnectNow()` 始终重载最新 Keychain 凭据 | `App/Model/AppModel.swift`<br>`App/Model/BotRoster.swift`<br>`App/Views/Onboarding/BotEditorView.swift` | `Customizations/Components/HermesNextBotPasswordStore.swift` | ✅ `5cf0a54` 已验证 | **跨三文件原子回退**：任一文件锚点失配时不修改文件、不复制组件并打 `::warning::`，保留上游逻辑 |
| `url_scheme` | `apply_url_scheme` | 在 `Info.plist` 追加 `hermesnext` URL Scheme 并加入 `PairingLink.acceptedSchemes`，供 Bark 推送等外部深链独占拉起 HermesNext | `App/Resources/Info.plist`<br>`Packages/HermesKit/Sources/HermesKit/Storage/PairingLink.swift` | 无 | ✅ `5cf0a54` 已验证 | `PairingLink.swift` 锚点失配时跳过，不修改 `Info.plist`，保留上游 `hermesapp://` |
| `local_live_activity` | `apply_local_live_activity` | 无 APNs 时降级为本地 Live Activity（修复免费签名无共享 Keychain 导致动态内容不显示的 Bug，0s 秒锁屏上岛、灵动岛紧凑态显示多步计数如 `3/5`、计划进度条/提问/多任务副标题、2 行步骤、可选后台完成本地通知、断连提示与 3 分钟自动停保活、可调保活上限与完成后停留时长），Widget 点击跳 `hermesnext://` | `Push/App/TurnActivityController.swift`<br>`Push/Widgets/HermesWidgets.swift`<br>`Packages/HermesKit/Sources/HermesPush/TurnActivity.swift`<br>`App/Resources/Info.plist` | `Customizations/Components/HermesNextLocalLiveActivity.swift` | ✅ `5cf0a54` 已验证 | **跨四文件原子回退**：任一锚点失配时不修改文件、不写入定位权限并打 `::warning::`，保留上游 APNs-only 逻辑 |
| `about_customizations` | `apply_about_customizations` + `write_build_manifest` | 在「设置 → 关于」增加 `HermesNext 定制` 入口，集中提供 UI 开关（卡片列表、网关排序）、Bark 通知跳转助手、本地灵动岛与定位保活（含保活上限、完成后停留时长与本地完成通知开关）、自动生成的构建期补丁体检表与 Releases 链接 | `App/Views/Settings/SettingsView.swift` | `Customizations/Components/HermesNextAboutView.swift` | ✅ `5cf0a54` 已验证 | 单锚点失配时删除已复制组件并打 `::warning::`，保留上游「关于」页 |

## 维护与上游同步核对约定

1. **新增或修改补丁**：每当在 `Scripts/apply-hermesnext-customizations.py` 或 `Scripts/prepare-hermesnext.py` 中增删改功能时，需同步更新本清单与 `Scripts/test-hermesnext-customizations.py`。
2. **同步上游后排查**：合并 `vburojevic/hermes` 新提交后，先对照上表「接入位置」检查是否命中变更文件，再运行单元测试并在构建日志中搜索 `::warning::HermesNext UI overlay:`，确认无预期外的静默降级。
3. **版本发布配置**：版本号、构建号与发布说明统一维护在 `Scripts/hermesnext-release.json`。
