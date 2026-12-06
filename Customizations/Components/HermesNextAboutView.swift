import HermesKit
import SwiftUI
#if os(iOS)
import UIKit
#elseif os(macOS)
import AppKit
#endif

/// One-line entry injected into Settings -> About.
struct HermesNextAboutEntryRow: View {
    var body: some View {
        NavigationLink {
            HermesNextCustomizationsView()
        } label: {
            HStack(spacing: 12) {
                HermesNextIconTile(symbol: "sparkles")
                VStack(alignment: .leading, spacing: 2) {
                    Text("HermesNext 定制")
                        .foregroundStyle(Theme.primaryText)
                    Text(statusSubtitle)
                        .font(.caption)
                        .foregroundStyle(HermesNextBuildManifest.allApplied ? Theme.secondaryText : Theme.warning)
                }
            }
        }
    }

    private var statusSubtitle: String {
        let applied = HermesNextBuildManifest.appliedCount
        let total = HermesNextBuildManifest.totalCount
        if applied == total {
            return "开关与构建补丁状态 · \(applied) 项已生效"
        }
        return "开关与构建补丁状态 · \(applied)/\(total) 生效，\(total - applied) 项已降级"
    }
}

/// Dedicated secondary page for HermesNext UI toggles, Bark deep-link helper, local Live Activity, built-in enhancements, and release links.
struct HermesNextCustomizationsView: View {
    @Bindable private var prefs = HermesNextPreferences.shared
    @Bindable private var gatewayOrder = HermesNextGatewayOrder.shared
    @Bindable private var localLiveActivity = HermesNextLocalLiveActivitySettings.shared

    var body: some View {
        Form {
            Section {
                HStack(spacing: 12) {
                    HermesNextIconTile(symbol: "sparkles", size: 42, cornerRadius: 11)
                    VStack(alignment: .leading, spacing: 4) {
                        HStack(spacing: 6) {
                            Text("HermesNext \(HermesNextBuildManifest.version) (\(HermesNextBuildManifest.build))")
                                .font(.headline)
                                .foregroundStyle(Theme.primaryText)
                            HermesNextStatusPill(
                                text: HermesNextBuildManifest.allApplied
                                    ? "\(HermesNextBuildManifest.appliedCount)/\(HermesNextBuildManifest.totalCount) 生效"
                                    : "\(HermesNextBuildManifest.appliedCount)/\(HermesNextBuildManifest.totalCount) · 有降级",
                                ok: HermesNextBuildManifest.allApplied
                            )
                        }
                        Text("上游基线 \(HermesNextBuildManifest.upstreamCommit) · 上游源码零差异")
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }
                .padding(.vertical, 2)
            }

            Section {
                Toggle(isOn: $prefs.chatCardStyleEnabled) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("紧凑卡片式会话列表")
                        Text("按时间分组并展示独立浅色卡片，关闭立即恢复原版列表")
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }
                Toggle(isOn: $gatewayOrder.isEnabled) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("自定义网关排序")
                        Text("按手动拖拽顺序显示设置页与顶部网关切换菜单")
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }
            } header: {
                Text("外观与交互开关")
            } footer: {
                Text("仅提供视觉与偏好类开关；汉化词库、软键盘回车发送与连接修复始终启用。")
            }

            Section {
                NavigationLink {
                    HermesNextBarkHelperView()
                } label: {
                    HStack(spacing: 12) {
                        HermesNextIconTile(symbol: "bell.badge")
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Bark 通知跳转配置")
                                .foregroundStyle(Theme.primaryText)
                            Text("测试 hermesnext:// 拉起与复制网关 UUID")
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                        }
                    }
                }
                #if os(iOS)
                NavigationLink {
                    HermesNextLocalLiveActivityView()
                } label: {
                    HStack(spacing: 12) {
                        HermesNextIconTile(symbol: "platter.filled.top.iphone")
                        VStack(alignment: .leading, spacing: 2) {
                            Text("本地灵动岛与定位保活")
                                .foregroundStyle(Theme.primaryText)
                            Text(localLiveActivity.isEnabled ? "已开启 · 保活上限 \(localLiveActivity.keepAliveDuration.label)" : "已关闭 · 无需 APNs 的原生灵动岛实验功能")
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                        }
                    }
                }
                #endif
            } header: {
                Text("通知、灵动岛与深链")
            } footer: {
                Text("Bark 负责远程通知与完成提醒，本地灵动岛负责锁屏与灵动岛进度展示，两者共享 hermesnext:// 跳转协议，互不冲突。")
            }

            Section {
                builtInRow(title: "简体中文完整词库", detail: "主应用、推送模块、灵动岛扩展与系统弹窗", applied: HermesNextBuildManifest.isApplied("catalog") && HermesNextBuildManifest.isApplied("widgets_catalog"))
                builtInRow(title: "iOS 软键盘回车发送", detail: "同步系统发送键，中文拼音组字不误触", applied: HermesNextBuildManifest.isApplied("keyboard_send"))
                builtInRow(
                    title: "Bot 重登刷新 & 百万 Token",
                    detail: "重登即时生效 · ≥1M 自动显示为 x.xM",
                    applied: HermesNextBuildManifest.isApplied("bot_reconnect_refresh") && HermesNextBuildManifest.isApplied("usage_millions")
                )
                builtInRow(title: "hermesnext:// 专属深链", detail: "独立 URL Scheme，与官方版互不抢占", applied: HermesNextBuildManifest.isApplied("url_scheme"))
                builtInRow(title: "本地灵动岛与按需定位保活", detail: "紧凑态步骤计数、进度条、提问、本地完成提醒与保活控制", applied: HermesNextBuildManifest.isApplied("local_live_activity"))
                NavigationLink {
                    HermesNextPatchReportView()
                } label: {
                    Text("查看全部 \(HermesNextBuildManifest.totalCount) 项构建补丁")
                }
            } header: {
                Text("已内置增强与修复")
            }

            Section {
                externalLinkRow(
                    title: "HermesNext Releases",
                    symbol: "arrow.down.circle",
                    url: URL(string: "https://github.com/Whale7-git/HermesNext/releases")!
                )
                externalLinkRow(
                    title: "定制功能清单（GitHub）",
                    symbol: "list.bullet.rectangle",
                    url: URL(string: "https://github.com/Whale7-git/HermesNext/blob/main/Customizations/README.md")!
                )
            } header: {
                Text("项目与发布")
            }
        }
        .formStyle(.grouped)
        .navigationTitle("HermesNext 定制")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
    }

    private func builtInRow(title: String, detail: String, applied: Bool) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .foregroundStyle(Theme.primaryText)
                Text(detail)
                    .font(.caption)
                    .foregroundStyle(Theme.secondaryText)
            }
            Spacer(minLength: 8)
            HermesNextStatusPill(text: applied ? "已生效" : "已降级", ok: applied)
        }
    }

    private func externalLinkRow(title: String, symbol: String, url: URL) -> some View {
        Link(destination: url) {
            HStack(spacing: 12) {
                HermesNextIconTile(symbol: symbol)
                Text(title)
                    .foregroundStyle(Theme.primaryText)
                Spacer(minLength: 8)
                Image(systemName: "arrow.up.right")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(Theme.tertiaryText)
                    .accessibilityHidden(true)
            }
        }
    }
}

#if os(iOS)
/// Settings page for local Live Activity fallback, on-demand 3 km location keep-alive, and local completion banner.
struct HermesNextLocalLiveActivityView: View {
    @Bindable private var settings = HermesNextLocalLiveActivitySettings.shared
    @Bindable private var keepAlive = HermesNextLocationKeepAlive.shared

    var body: some View {
        Form {
            Section {
                Toggle(isOn: $settings.isEnabled) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("启用本地灵动岛（无需 APNs）")
                        Text("发消息后秒锁屏或切出 App，立即显示原生 Hermes 灵动岛（多步任务紧凑态显示进度如 3/5）与锁屏卡片")
                            .font(.caption)
                            .foregroundStyle(Theme.secondaryText)
                    }
                }
                if settings.isEnabled {
                    Picker("完成后卡片停留", selection: $settings.doneDismissDuration) {
                        ForEach(HermesNextDoneDismissDuration.allCases) { option in
                            Text(option.label).tag(option)
                        }
                    }
                    Toggle(isOn: $settings.locationKeepAliveEnabled) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text("按需低精度定位保活")
                            Text("仅在长任务退后台期间开启 3km 粗定位保活，任务完成或断连超过 3 分钟自动停止")
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                        }
                    }
                    if settings.locationKeepAliveEnabled {
                        Picker("保活时长上限", selection: $settings.keepAliveDuration) {
                            ForEach(HermesNextKeepAliveDuration.allCases) { option in
                                Text(option.label).tag(option)
                            }
                        }
                    }
                    Toggle(isOn: $settings.localCompletionNotificationEnabled) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text("后台完成时发本地通知")
                            Text("默认关闭以避免与 Bark 重复；适合纯局域网/Tailscale 不走公网时响铃提醒")
                                .font(.caption)
                                .foregroundStyle(Theme.secondaryText)
                        }
                    }
                }
            } header: {
                Text("功能开关")
            } footer: {
                Text("本地灵动岛支持紧凑态步骤计数、分段进度条、Agent 提问与多任务数；平时关闭「后台完成时发本地通知」即可与 Bark 完美互补，不重复弹窗。")
            }

            Section {
                HStack {
                    Text("系统实时活动权限")
                    Spacer()
                    HermesNextStatusPill(
                        text: keepAlive.areActivitiesEnabled ? "已开启" : "未开启",
                        ok: keepAlive.areActivitiesEnabled
                    )
                }
                HStack {
                    Text("定位权限状态")
                    Spacer()
                    Text(keepAlive.authorizationLabel)
                        .font(.caption)
                        .foregroundStyle(Theme.secondaryText)
                }
                if keepAlive.authorizationStatus == .notDetermined || keepAlive.authorizationStatus == .authorizedWhenInUse {
                    Button(keepAlive.authorizationStatus == .notDetermined ? "请求定位权限" : "升级为「始终允许」以隐藏蓝标") {
                        keepAlive.requestPermission()
                    }
                }
                Button("前往 iOS 系统设置") {
                    if let url = URL(string: UIApplication.openSettingsURLString) {
                        UIApplication.shared.open(url)
                    }
                }
            } header: {
                Text("权限与状态")
            } footer: {
                Text("提示：SideStore 安装时须保留 HermesWidgets 扩展（不能在 LiveContainer 内运行）。授予「始终允许」定位后，退后台保活不会出现蓝色定位胶囊。")
            }
        }
        .formStyle(.grouped)
        .navigationTitle("本地灵动岛与定位保活")
        .navigationBarTitleDisplayMode(.inline)
    }
}
#endif

/// Bark push deep-link helper: stores local Bark endpoint, lists each gateway's local UUID,
/// sends a live test push with `hermesnext://chat?...`, and copies a ready-to-paste prompt for Hermes.
struct HermesNextBarkHelperView: View {
    @Environment(AppModel.self) private var app
    @AppStorage("hermesnext.barkEndpoint") private var barkEndpoint = ""
    @State private var sendingBotID: UUID?
    @State private var copiedBotID: UUID?
    @State private var statusMessage: String?
    @State private var statusIsError = false

    private var orderedBots: [BotConfiguration] {
        HermesNextGatewayOrder.shared.ordered(app.bots)
    }

    var body: some View {
        Form {
            Section {
                TextField("https://api.day.app/你的Key 或自建地址", text: $barkEndpoint)
                    .autocorrectionDisabled()
                    #if os(iOS)
                    .textInputAutocapitalization(.never)
                    .keyboardType(.URL)
                    #endif
            } header: {
                Text("Bark 推送地址")
            } footer: {
                Text("填完整 Bark 推送地址（含 Key），仅保存在本机，用于发送测试通知验证 hermesnext:// 跳转。")
            }

            if let statusMessage {
                Section {
                    Label(statusMessage, systemImage: statusIsError ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                        .font(.footnote)
                        .foregroundStyle(statusIsError ? Theme.warning : Theme.success)
                }
            }

            Section {
                if orderedBots.isEmpty {
                    Text("尚未添加网关")
                        .foregroundStyle(Theme.secondaryText)
                } else {
                    ForEach(orderedBots) { bot in
                        VStack(alignment: .leading, spacing: 8) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(bot.name)
                                    .font(.body.weight(.medium))
                                    .foregroundStyle(Theme.primaryText)
                                Text(bot.id.uuidString)
                                    .font(.caption2.monospaced())
                                    .foregroundStyle(Theme.tertiaryText)
                                    .textSelection(.enabled)
                            }
                            HStack(spacing: 10) {
                                Button {
                                    Task { await sendTestPush(for: bot) }
                                } label: {
                                    if sendingBotID == bot.id {
                                        ProgressView()
                                            .controlSize(.small)
                                    } else {
                                        Label("测试通知", systemImage: "paperplane")
                                    }
                                }
                                .buttonStyle(.bordered)
                                .controlSize(.small)
                                .disabled(barkEndpoint.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || sendingBotID != nil)

                                Button {
                                    copyPrompt(for: bot)
                                } label: {
                                    Label(copiedBotID == bot.id ? "已复制" : "复制给 Hermes", systemImage: copiedBotID == bot.id ? "checkmark" : "doc.on.doc")
                                }
                                .buttonStyle(.borderedProminent)
                                .controlSize(.small)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }
            } header: {
                Text("网关深链 UUID")
            } footer: {
                Text("点「复制给 Hermes」后直接粘贴发给对应网关的 Hermes，让它把 url 字段补进现有 Bark 推送脚本即可（普通对话与 Bot 单聊支持精准跳转，群聊将安全落回会话列表）。")
            }
        }
        .formStyle(.grouped)
        .navigationTitle("Bark 通知跳转配置")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
    }

    private func copyPrompt(for bot: BotConfiguration) {
        let endpoint = barkEndpoint.trimmingCharacters(in: .whitespacesAndNewlines)
        let endpointNote = endpoint.isEmpty ? "" : "\n- Bark 地址：\(endpoint)"
        let prompt = """
        请更新你现有的 Bark 推送脚本：发给 Bark 时改用 POST JSON，并在 payload 里补充以下字段，使点击通知直接拉起 HermesNext 对应对话：
        - url: "hermesnext://chat?gateway=\(bot.id.uuidString)&session=<当前session_id>"
        - group: "HermesNext"\(endpointNote)
        （gateway 固定为本机网关「\(bot.name)」的 UUID：\(bot.id.uuidString)，session 替换为触发通知的真实 session_id。）
        """
        #if os(iOS)
        UIPasteboard.general.string = prompt
        #elseif os(macOS)
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(prompt, forType: .string)
        #endif
        copiedBotID = bot.id
        statusIsError = false
        statusMessage = "已复制「\(bot.name)」的 Bark 配置指令，直接粘贴发给 Hermes 即可。"
    }

    private func sendTestPush(for bot: BotConfiguration) async {
        let trimmed = barkEndpoint.trimmingCharacters(in: .whitespacesAndNewlines).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard let url = URL(string: trimmed), let scheme = url.scheme?.lowercased(), scheme == "http" || scheme == "https" else {
            statusIsError = true
            statusMessage = "请先填写有效的 http:// 或 https:// Bark 推送地址。"
            return
        }
        sendingBotID = bot.id
        defer { sendingBotID = nil }

        let sessionID = app.workspaces[bot.id]?.allSessions.first?.stableID ?? "test"
        let encodedSession = sessionID.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? sessionID
        let deepLink = "hermesnext://chat?gateway=\(bot.id.uuidString)&session=\(encodedSession)"
        let payload: [String: String] = [
            "title": "HermesNext 跳转测试",
            "body": "点此通知验证拉起「\(bot.name)」",
            "url": deepLink,
            "group": "HermesNext",
        ]

        do {
            var request = URLRequest(url: url)
            request.httpMethod = "POST"
            request.timeoutInterval = 15
            request.setValue("application/json; charset=utf-8", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONSerialization.data(withJSONObject: payload)
            let (_, response) = try await URLSession.shared.data(for: request)
            if let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) {
                statusIsError = false
                statusMessage = "测试通知已发送，切到桌面或锁屏点击横幅即可验证跳转。"
            } else {
                let code = (response as? HTTPURLResponse)?.statusCode ?? -1
                statusIsError = true
                statusMessage = "Bark 返回状态码 \(code)，请检查地址与 Key。"
            }
        } catch {
            statusIsError = true
            statusMessage = "发送失败：\(error.localizedDescription)"
        }
    }
}

/// Third-level read-only report generated at build time from apply-hermesnext-customizations.py.
struct HermesNextPatchReportView: View {
    var body: some View {
        Form {
            Section {
                ForEach(HermesNextBuildManifest.items) { item in
                    HStack(spacing: 10) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(item.title)
                                .foregroundStyle(Theme.primaryText)
                            Text(item.target)
                                .font(.caption2.monospaced())
                                .foregroundStyle(Theme.tertiaryText)
                        }
                        Spacer(minLength: 8)
                        HermesNextStatusPill(text: item.applied ? "已生效" : "已降级", ok: item.applied)
                    }
                }
            } header: {
                Text("本次打包补丁状态（\(HermesNextBuildManifest.appliedCount)/\(HermesNextBuildManifest.totalCount)）")
            } footer: {
                Text("状态由构建脚本在打包时自动写入，与仓库 Customizations/README.md 一一对应。若未来上游改动导致某项锚点失配，此处会标黄提示“已降级”。")
            }
        }
        .formStyle(.grouped)
        .navigationTitle("构建期补丁状态")
        #if os(iOS)
        .navigationBarTitleDisplayMode(.inline)
        #endif
    }
}

private struct HermesNextIconTile: View {
    let symbol: String
    var size: CGFloat = 30
    var cornerRadius: CGFloat = 8

    var body: some View {
        Image(systemName: symbol)
            .font(.system(size: size * 0.48, weight: .semibold))
            .foregroundStyle(.white)
            .frame(width: size, height: size)
            .background(
                RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
                    .fill(Theme.ink)
            )
            .accessibilityHidden(true)
    }
}

private struct HermesNextStatusPill: View {
    let text: String
    let ok: Bool

    var body: some View {
        Text(text)
            .font(.caption2.weight(.semibold))
            .foregroundStyle(ok ? Theme.success : Theme.warning)
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(
                Capsule()
                    .fill((ok ? Theme.success : Theme.warning).opacity(0.14))
            )
    }
}
