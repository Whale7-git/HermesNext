"""About Customizations view and HermesNextBuildManifest generator."""
import json
import os
import shutil

from .common import patch, warning


def apply_about_customizations(root):
    """Add Settings -> About -> HermesNext 定制 entry and standalone detail views."""
    source = root / "Customizations/Components/HermesNextAboutView.swift"
    destination = root / "App/HermesNext/HermesNextAboutView.swift"
    if not source.is_file() or destination.exists():
        warning("about customizations component unavailable; keeping upstream")
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    expected = (
        "            AboutVersionRow(version: SettingsView.versionString)\n"
        "            VersionHistoryRow()\n"
        '            AboutLinkRow(title: "Source code on GitHub",'
    )
    replacement = (
        "            AboutVersionRow(version: SettingsView.versionString)\n"
        "            VersionHistoryRow()\n"
        "            HermesNextAboutEntryRow()\n"
        '            AboutLinkRow(title: "Source code on GitHub",'
    )
    ok = patch(root, "App/Views/Settings/SettingsView.swift", expected, replacement, "about customizations")
    if not ok and destination.exists():
        destination.unlink()
        return False
    # OV-02 (#148): Ensure optional settings components referenced by HermesNextAboutView.swift
    # are always present even if their upstream view anchors degraded under --allow-degraded.
    for dep in (
        "HermesNextGatewayOrder.swift",
        "HermesNextLocalLiveActivity.swift",
        "HermesNextMagpieConsole.swift",
    ):
        dep_src = root / "Customizations/Components" / dep
        dep_dst = root / "App/HermesNext" / dep
        if dep_src.is_file() and not dep_dst.exists():
            shutil.copyfile(dep_src, dep_dst)
    return ok


def apply_changelog_overlay(root):
    """Prepend Customizations/CHANGELOG-hermesnext.md onto CHANGELOG.md and fix Build 100+ sort in Changelog.swift (#131)."""
    hn_changelog = root / "Customizations/CHANGELOG-hermesnext.md"
    upstream_changelog = root / "CHANGELOG.md"
    changelog_swift = root / "Packages/HermesKit/Sources/HermesKit/Support/Changelog.swift"
    if not hn_changelog.is_file() or not upstream_changelog.is_file() or not changelog_swift.is_file():
        warning("changelog overlay: source missing; keeping upstream")
        return False

    up_text = upstream_changelog.read_text(encoding="utf-8")
    hn_text = hn_changelog.read_text(encoding="utf-8").strip()
    swift_text = changelog_swift.read_text(encoding="utf-8")

    marker = "\n## 1.0 beta\n"
    swift_expected = (
        "    public var builds: [ChangelogBuild] {\n"
        "        versions.flatMap(\\.builds).sorted { $0.number > $1.number }\n"
        "    }"
    )
    swift_replacement = (
        "    public var builds: [ChangelogBuild] {\n"
        "        versions.flatMap(\\.builds).sorted { lhs, rhs in\n"
        '            let lNext = lhs.version.hasPrefix("HermesNext")\n'
        '            let rNext = rhs.version.hasPrefix("HermesNext")\n'
        "            if lNext != rNext { return lNext }\n"
        "            let lNum = Int(lhs.number) ?? 0\n"
        "            let rNum = Int(rhs.number) ?? 0\n"
        "            if lNum != rNum { return lNum > rNum }\n"
        "            return lhs.number > rhs.number\n"
        "        }\n"
        "    }"
    )

    already_prepended = "## HermesNext " in up_text
    already_patched_swift = 'lhs.version.hasPrefix("HermesNext")' in swift_text
    if already_prepended and already_patched_swift:
        return True
    if not already_prepended and up_text.count(marker) != 1:
        warning("changelog overlay: CHANGELOG.md marker changed; keeping upstream")
        return False
    if not already_patched_swift and swift_text.count(swift_expected) != 1:
        warning("changelog overlay: Changelog.swift builds sort anchor changed; keeping upstream")
        return False

    if not already_prepended:
        upstream_changelog.write_text(
            up_text.replace(marker, "\n" + hn_text + "\n" + marker, 1),
            encoding="utf-8",
        )
    if not already_patched_swift:
        changelog_swift.write_text(
            swift_text.replace(swift_expected, swift_replacement, 1),
            encoding="utf-8",
        )
    return True


def _status_bool(value):
    if isinstance(value, dict):
        return bool(value) and all(bool(v) for v in value.values())
    return bool(value)


def _prepare_applied(root, result):
    if "prepare" in result:
        return _status_bool(result.get("prepare"))
    project_yml = root / "project.yml"
    if not project_yml.is_file():
        return False
    text = project_yml.read_text(encoding="utf-8")
    return "INFOPLIST_KEY_CFBundleDisplayName: HermesNext" in text and "com.whale7.hermesnext" in text


def write_build_manifest(root, result):
    """Generate App/HermesNext/HermesNextBuildManifest.swift from actual build-time patch outcomes."""
    release_file = root / "Scripts/hermesnext-release.json"
    release = json.loads(release_file.read_text()) if release_file.is_file() else {}
    version = os.environ.get("MARKETING_VERSION", "").strip() or str(release.get("version", "1.0.0"))
    build = os.environ.get("BUILD_NUMBER", "").strip() or str(release.get("build", "1"))
    upstream = (
        os.environ.get("HERMES_UPSTREAM_SHA", "").strip()[:7]
        or str(release.get("upstream_sha", "")).strip()[:7]
        or "0a1ccde"
    )

    specs = [
        ("prepare", "Build Identity & Standalone Config", "project.yml", _prepare_applied(root, result)),
        ("catalog", "Main App & HermesKit Chinese Catalog", "App/Resources/Localizable.xcstrings", _status_bool(result.get("catalog"))),
        ("hermespush_catalog", "HermesPush Chinese Catalog", "HermesPush/Resources", _status_bool(result.get("hermespush_catalog"))),
        ("widgets_catalog", "Dynamic Island & Lock Screen Catalog", "Push/Widgets/Localizable.xcstrings", _status_bool(result.get("widgets_catalog"))),
        ("notification_content_catalog", "Notification Content Chinese Catalog", "Push/NotificationContent/Localizable.xcstrings", _status_bool(result.get("notification_content_catalog"))),
        ("share_catalog", "Share Extension Chinese Catalog", "Share/Localizable.xcstrings", _status_bool(result.get("share_catalog"))),
        ("infoplist_catalog", "System Permission Prompts Localization", "App/Resources/InfoPlist.xcstrings", _status_bool(result.get("infoplist_catalog"))),
        ("native_language_settings", "iOS Settings Language Entry", "App/Resources/Info.plist", _status_bool(result.get("native_language_settings"))),
        ("theme", "Theme Color Palette Overlay", "App/Design/Theme.swift", _status_bool(result.get("theme"))),
        ("language_entry", "In-App Language Switcher", "SettingsView · WelcomeTour", _status_bool(result.get("language_entry"))),
        ("keyboard_send", "iOS Keyboard Return-to-Send", "App/Views/Composer/PillTextView.swift", _status_bool(result.get("keyboard_send"))),
        ("chat_list_style", "iPhone Compact Card Chat List", "App/Views/Sidebar/SidebarView.swift", _status_bool(result.get("chat_list_style"))),
        ("gateway_order", "Gateway Drag-and-Drop Reorder", "SettingsView · SidebarView", _status_bool(result.get("gateway_order"))),
        ("usage_millions", "Million-Scale Token M Format", "App/Views/Chat/TurnExtras.swift", _status_bool(result.get("usage_millions"))),
        ("bot_reconnect_refresh", "Bot Re-Login & Credentials Manager", "AppModel · BotRoster · BotEditorView", _status_bool(result.get("bot_reconnect_refresh"))),
        ("url_scheme", "Dedicated hermesnext:// Scheme", "Info.plist · PairingLink · BoardModel", _status_bool(result.get("url_scheme"))),
        ("local_live_activity", "Local Live Activity & Location Keep-Alive", "TurnActivityController · BotRoster · HermesWidgets · PushCenter", _status_bool(result.get("local_live_activity"))),
        ("tool_descriptor_localization", "Tool Step Title Localization", "HermesKit/Transcript/ToolDescriptor.swift", _status_bool(result.get("tool_descriptor_localization"))),
        ("chinese_voice_end_call", "Chinese Voice End-Call Phrases", "HermesKit/Voice/EndCallIntent.swift", _status_bool(result.get("chinese_voice_end_call"))),
        ("magpie_console", "Magpie Gateway Console (WKWebView)", "ChatScreen · SettingsView · Info.plist", _status_bool(result.get("magpie_console"))),
        ("badge_quick_actions", "Badge Unread & Needs-You Quick Actions", "BotQuickActions · HermesApp · RootView · PushCenter", _status_bool(result.get("badge_quick_actions"))),
        ("bot_model_controls", "Bot Chat Model Switch & Edit Bot Default Model", "ConversationModel · SlashCatalog · ChatScreen · BotSheet · AppModel · ModelPicker", _status_bool(result.get("bot_model_controls"))),
        ("about_customizations", "About Customizations Center & Bark Helper", "App/Views/Settings/SettingsView.swift", _status_bool(result.get("about_customizations"))),
        ("changelog_overlay", "Overlaid Version History & Build 100+ Sort", "CHANGELOG.md · Changelog.swift", _status_bool(result.get("changelog_overlay"))),
    ]

    stability_report = root / ".hermesnext-stability-report.json"
    stability = json.loads(stability_report.read_text()) if stability_report.is_file() else {}
    voice_report = root / ".hermesnext-voice-report.json"
    voice = json.loads(voice_report.read_text()) if voice_report.is_file() else {}
    ux_report = root / ".hermesnext-ux-report.json"
    ux = json.loads(ux_report.read_text()) if ux_report.is_file() else {}
    chat_tools_report = root / ".hermesnext-chat-tools-report.json"
    chat_tools = json.loads(chat_tools_report.read_text()) if chat_tools_report.is_file() else {}
    specs.extend([
        ("chinese_voice_barge_in", "Chinese Voice Barge-In & Stop Phrases", "HermesKit/Voice/TalkEars.swift", bool(voice.get("chinese_voice_barge_in"))),
        ("apps_and_tools_cancel_fix", "Apps & Tools Refresh Cancellation Fix", "App/Model/AppsAndToolsModel.swift", bool(ux.get("apps_and_tools_cancel_fix"))),
        ("relative_time_localization", "Relative Time Units Localization", "App/Support/Formatting.swift", bool(ux.get("relative_time_localization"))),
        ("session_branch_omit_messages_fix", "Legacy session.branch Parameter Compatibility", "App/Model/ConversationModel.swift", bool(ux.get("session_branch_omit_messages_fix"))),
        ("composer_attachment_send_race", "Composer Attachment Load & Send Sync", "ConversationModel · ComposerView", bool(ux.get("composer_attachment_send_race"))),
        ("edit_queued_draft_restore", "Edit Queued Draft Attachment & Skill Restore", "App/Model/ConversationModel.swift", bool(ux.get("edit_queued_draft_restore"))),
        ("gateway_scoped_queue_key", "Gateway-Scoped Queue & Outbox Isolation", "ConversationModel · BotWorkspace", bool(ux.get("gateway_scoped_queue_key"))),
        ("persist_queue_paused", "Persist Queue Paused State Across Relaunch", "ConversationModel · BotWorkspace", bool(ux.get("persist_queue_paused"))),
        ("queue_store_safe_write", "Safe Transactional Queue Store Write", "App/Model/FollowUps.swift", bool(ux.get("queue_store_safe_write"))),
        ("bot_image_ownership", "Bot Photo Ownership & Send-Again Guard", "ImageAttachment · ConversationModel", bool(ux.get("bot_image_ownership"))),
        ("bot_forwarded_queue", "Bot Gateway-Forwarded Queue Ledger", "HermesNextForwardedQueue · ConversationModel", bool(ux.get("bot_forwarded_queue"))),
        ("waiting_queue_migration", "Safe Waiting Queue Legacy Migration", "FollowUps · ConversationModel · BotWorkspace", bool(ux.get("waiting_queue_migration"))),
        ("plugin_survey_resilience", "Resilient Multi-Profile Plugin Survey", "AppPlugins · AppPluginsModel · PluginProfilesView", bool(ux.get("plugin_survey_resilience"))),
        ("bot_chat_title_uitest_fix", "Bot Chat Title Menu UITest Fix", "UITests/ToolbarButtonsUITests.swift", bool(ux.get("bot_chat_title_uitest_fix"))),
        ("helper_team_dedup", "Helper Team Deduplication", "HelperTracker", bool(stability.get("helper_team_dedup"))),
        ("resting_and_local_items_fix", "Resting & Local Items Stability Fix", "ConversationModel · TranscriptView", bool(stability.get("resting_and_local_items_fix"))),
        ("inspector_team_tab_fix", "Inspector Team Tab Resilience", "InspectorModel · TeamViews", bool(stability.get("inspector_team_tab_fix"))),
        ("helper_team_completeness_fix", "Helper Team Completeness Fix", "HelperTracker · HelperStore", bool(stability.get("helper_team_completeness_fix"))),
        ("helper_team_unanchored_live_fix", "Unanchored Helper Team Live-Only & Timestamp Fix", "HelperStore · HelperTracker", bool(stability.get("helper_team_unanchored_live_fix"))),
        ("retryable_turn_error_cleanup", "Clear Stale Retryable Turn Error on Newer Turns", "ConversationModel", bool(stability.get("retryable_turn_error_cleanup"))),
        ("aside_and_background_stale_fix", "Aside & Background Stale Cleanup & Dismiss", "ConversationModel · FollowUpTranscript", bool(stability.get("aside_and_background_stale_fix"))),
        ("goal_gateway_scope_fix", "Gateway-Scoped /goal Storage Isolation", "ConversationModel", bool(stability.get("goal_gateway_scope_fix"))),
        ("helper_store_session_reset_fix", "HelperStore Session Reset & Live Team Priority", "HelperStore · ConversationModel", bool(stability.get("helper_store_session_reset_fix"))),
        ("push_apns_reregister_fix", "Re-Register APNs After Settings Authorization", "Push/App/PushCenter.swift", bool(stability.get("push_apns_reregister_fix"))),
        ("push_duplicate_gateway_guard", "Duplicate Gateway & Push Mapping Isolation", "AppModel · PushShared · PushCenter", bool(stability.get("push_duplicate_gateway_guard"))),
        ("push_widget_and_away_hardening", "Widget Key Reload, Concurrent Away & Scoped Withdraw", "HermesWidgets · PushCenter · PushResponder", bool(stability.get("push_widget_and_away_hardening"))),
        ("chat_storage_gateway_scope_fix", "Gateway-Scoped Parts, Processes & Quotes Storage", "ConversationModel · TranscriptView · AppModel", bool(stability.get("chat_storage_gateway_scope_fix"))),
        ("model_settings_fix", "Model Settings & Effort Persistence Fix", "ConversationModel", bool(stability.get("model_settings_fix"))),
        ("chat_context_usage", "Context Usage Breakdown & Safe Compact", "ChatScreen · ConversationModel", bool(chat_tools.get("chat_context_usage"))),
        ("bot_compact_single_flight", "Bot Compaction Single-Flight & No Auto-Replay", "ConversationModel", bool(chat_tools.get("bot_compact_single_flight"))),
        ("chat_questions_outline", "My Questions Outline & Row Jump", "ChatScreen · TranscriptView", bool(chat_tools.get("chat_questions_outline"))),
        ("chat_message_export", "Multi-Select Message Markdown/TXT Export", "ChatScreen · User/Voice/Assistant Bubbles", bool(chat_tools.get("chat_message_export"))),
        ("settled_question_missing_anchor_fix", "Settled Question Missing Anchor Guard", "SettledQuestion · ConversationModel", bool(stability.get("settled_question_missing_anchor_fix"))),
        ("persist_inbox_show", "Persist Selected Chats Filter Across Launches", "InboxList · BotWorkspace", bool(ux.get("persist_inbox_show"))),
        ("code_block_wrap_toggle", "Code Block Wrap Lines Toggle", "App/Views/Markdown/CodeBlockView.swift", bool(ux.get("code_block_wrap_toggle"))),
        ("photo_video_attachment", "Photo Library Video Picker & Auto-Compression", "ComposerView · FileAttachment · HermesNextPhotoVideoAttachment", bool(ux.get("photo_video_attachment"))),
    ])

    rows = []
    for item_id, title, target, applied in specs:
        rows.append(
            f'        HermesNextPatchItem(id: {json.dumps(item_id)}, '
            f'title: {json.dumps(title, ensure_ascii=False)}, '
            f'target: {json.dumps(target, ensure_ascii=False)}, '
            f'applied: {"true" if applied else "false"}),'
        )

    swift = (
        "import Foundation\n\n"
        "struct HermesNextPatchItem: Identifiable, Sendable {\n"
        "    let id: String\n"
        "    let title: String\n"
        "    let target: String\n"
        "    let applied: Bool\n"
        "}\n\n"
        "enum HermesNextBuildManifest {\n"
        f"    static let version = {json.dumps(version)}\n"
        f"    static let build = {json.dumps(build)}\n"
        f"    static let upstreamCommit = {json.dumps(upstream)}\n"
        "    static let items: [HermesNextPatchItem] = [\n"
        + "\n".join(rows) + "\n"
        "    ]\n"
        "    static var appliedCount: Int { items.filter(\\.applied).count }\n"
        "    static var totalCount: Int { items.count }\n"
        "    static var allApplied: Bool { appliedCount == totalCount }\n"
        "    static func isApplied(_ id: String) -> Bool {\n"
        "        items.first(where: { $0.id == id })?.applied ?? false\n"
        "    }\n"
        "}\n"
    )
    dest = root / "App/HermesNext/HermesNextBuildManifest.swift"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(swift)
    return str(dest.relative_to(root))
