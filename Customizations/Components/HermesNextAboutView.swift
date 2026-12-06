import SwiftUI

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

/// Dedicated secondary page for HermesNext UI toggles, built-in enhancements, and release links.
struct HermesNextCustomizationsView: View {
    @Bindable private var prefs = HermesNextPreferences.shared
    @Bindable private var gatewayOrder = HermesNextGatewayOrder.shared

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
                builtInRow(title: "简体中文完整词库", detail: "主应用、推送模块与系统权限弹窗", applied: HermesNextBuildManifest.isApplied("catalog"))
                builtInRow(title: "iOS 软键盘回车发送", detail: "同步系统发送键，中文拼音组字不误触", applied: HermesNextBuildManifest.isApplied("keyboard_send"))
                builtInRow(
                    title: "Bot 重登刷新 & 百万 Token",
                    detail: "重登即时生效 · ≥1M 自动显示为 x.xM",
                    applied: HermesNextBuildManifest.isApplied("bot_reconnect_refresh") && HermesNextBuildManifest.isApplied("usage_millions")
                )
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
