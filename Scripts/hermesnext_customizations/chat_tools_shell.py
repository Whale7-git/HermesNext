"""Chat message export (#72) and ChatScreen shell build-time overlays."""
from __future__ import annotations

import pathlib

from .chat_tools_common import _replace_once, _warn


def apply_chat_message_export(root: pathlib.Path) -> tuple[bool, dict[pathlib.Path, str]]:
    """#72: Add 'Multi-Select Messages' contextMenu entry across UserBubble, VoiceMessageBubble, and AssistantTurnView."""
    ub_path = root / "App/Views/Chat/UserBubble.swift"
    vm_path = root / "App/Views/Chat/VoiceMessageViews.swift"
    at_path = root / "App/Views/Chat/AssistantTurnView.swift"
    if not (ub_path.is_file() and vm_path.is_file() and at_path.is_file()):
        _warn("chat_message_export", "Bubble view files not found")
        return False, {}

    ub_orig = ub_path.read_text(encoding="utf-8")
    vm_orig = vm_path.read_text(encoding="utf-8")
    at_orig = at_path.read_text(encoding="utf-8")

    if (
        "hermesNextStartMultiSelect" in ub_orig
        and "hermesNextStartMultiSelect" in vm_orig
        and "hermesNextStartMultiSelect" in at_orig
    ):
        return True, {}

    # 1. UserBubble.swift: env + text bubble menu + imageGrid menu
    ub_step1, ok1 = _replace_once(
        ub_orig,
        "    @Environment(\\.quoteActions) private var quoteActions",
        "    @Environment(\\.quoteActions) private var quoteActions\n"
        "    @Environment(\\.hermesNextStartMultiSelect) private var hermesNextStartMultiSelect",
    )
    if not ok1:
        _warn("chat_message_export", "UserBubble env anchor mismatch")
        return False, {}

    ub_step2, ok2 = _replace_once(
        ub_step1,
        "            if !images.isEmpty {\n                imageGrid\n            }",
        "            if !images.isEmpty {\n"
        "                imageGrid\n"
        "                    .contextMenu {\n"
        "                        if let hermesNextStartMultiSelect, !entry.id.hasPrefix(\"local-\") {\n"
        "                            Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                                hermesNextStartMultiSelect(entry.id)\n"
        "                            }\n"
        "                        }\n"
        "                    }\n"
        "            }",
    )
    if not ok2:
        _warn("chat_message_export", "UserBubble imageGrid anchor mismatch")
        return False, {}

    ub_new, ok3 = _replace_once(
        ub_step2,
        "                    ShareLink(item: parts.plainText)\n                }",
        "                    ShareLink(item: parts.plainText)\n"
        "                    if let hermesNextStartMultiSelect, !entry.id.hasPrefix(\"local-\") {\n"
        "                        Divider()\n"
        "                        Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                            hermesNextStartMultiSelect(entry.id)\n"
        "                        }\n"
        "                    }\n"
        "                }",
    )
    if not ok3:
        _warn("chat_message_export", "UserBubble contextMenu anchor mismatch")
        return False, {}

    # 2. VoiceMessageViews.swift: env + VoiceMessageBubble contextMenu
    vm_step1, ok4 = _replace_once(
        vm_orig,
        "    var fill = Theme.surface\n\n    @Environment(\\.clipBackend) private var backend",
        "    var fill = Theme.surface\n\n    @Environment(\\.clipBackend) private var backend\n"
        "    @Environment(\\.hermesNextStartMultiSelect) private var hermesNextStartMultiSelect",
    )
    if not ok4:
        _warn("chat_message_export", "VoiceMessageBubble env anchor mismatch")
        return False, {}

    vm_new, ok5 = _replace_once(
        vm_step1,
        "            if let url = model?.localURL {\n"
        "                Button(\"Save Audio…\", systemImage: \"square.and.arrow.down\") { exporting = true }\n"
        "                ShareLink(item: url)\n"
        "            }\n"
        "        }",
        "            if let url = model?.localURL {\n"
        "                Button(\"Save Audio…\", systemImage: \"square.and.arrow.down\") { exporting = true }\n"
        "                ShareLink(item: url)\n"
        "            }\n"
        "            if let hermesNextStartMultiSelect, !entry.id.hasPrefix(\"local-\") {\n"
        "                Divider()\n"
        "                Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                    hermesNextStartMultiSelect(entry.id)\n"
        "                }\n"
        "            }\n"
        "        }",
    )
    if not ok5:
        _warn("chat_message_export", "VoiceMessageBubble contextMenu anchor mismatch")
        return False, {}

    # 3. AssistantTurnView.swift: env + replyMenu
    at_step1, ok6 = _replace_once(
        at_orig,
        "    @Environment(\\.quoteActions) private var quoteActions",
        "    @Environment(\\.quoteActions) private var quoteActions\n"
        "    @Environment(\\.hermesNextStartMultiSelect) private var hermesNextStartMultiSelect",
    )
    if not ok6:
        _warn("chat_message_export", "AssistantTurnView env anchor mismatch")
        return False, {}

    at_new, ok7 = _replace_once(
        at_step1,
        "        ShareLink(item: turn.copyableText) { Label(\"Share…\", systemImage: \"square.and.arrow.up\") }",
        "        ShareLink(item: turn.copyableText) { Label(\"Share…\", systemImage: \"square.and.arrow.up\") }\n"
        "        if let hermesNextStartMultiSelect, !turn.isWorking {\n"
        "            Button(String(localized: \"Multi-Select Messages\"), systemImage: \"checklist\") {\n"
        "                hermesNextStartMultiSelect(turn.id)\n"
        "            }\n"
        "        }",
    )
    if not ok7:
        _warn("chat_message_export", "AssistantTurnView replyMenu anchor mismatch")
        return False, {}

    ub_path.write_text(ub_new, encoding="utf-8")
    vm_path.write_text(vm_new, encoding="utf-8")
    at_path.write_text(at_new, encoding="utf-8")
    return True, {ub_path: ub_orig, vm_path: vm_orig, at_path: at_orig}


def apply_chat_screen_shell(
    root: pathlib.Path,
    *,
    ctx_ok: bool,
    outline_ok: bool,
    export_ok: bool,
) -> bool:
    """Wire the unified HermesNextChatTools shell into ChatScreen.swift using ONLY succeeded features."""
    if not (ctx_ok or outline_ok or export_ok):
        return True

    cs_path = root / "App/Views/Chat/ChatScreen.swift"
    if not cs_path.is_file():
        _warn("chat_tools_shell", "ChatScreen.swift not found")
        return False

    original = cs_path.read_text(encoding="utf-8")
    if "hermesNextChatSheet" in original:
        return True

    # 1. State property
    step1, ok1 = _replace_once(
        original,
        "    @State private var showsPermissions = false",
        "    @State private var showsPermissions = false\n"
        "    @State private var hermesNextChatSheet: HermesNextChatSheet?",
    )
    if not ok1:
        _warn("chat_tools_shell", "ChatScreen state anchor mismatch")
        return False

    # 2. Presenter modifier + optional jump notice alert
    can_compact_expr = "conversation.hermesNextCanCompactSafely" if ctx_ok else "false"
    compact_reason_expr = "conversation.hermesNextCompactUnavailableReason" if ctx_ok else "nil"
    on_compact_expr = "{ conversation.hermesNextCompactSafely() }" if ctx_ok else "nil"
    on_jump_expr = (
        "{ rowID, displayID, isReply in conversation.hermesNextJumpTarget = .init(nonce: UUID(), rowID: rowID, displayID: displayID, isReply: isReply) }"
        if outline_ok
        else "nil"
    )
    jump_notice_args = (
        ",\n"
        "                jumpNotice: Binding(get: { conversation.hermesNextJumpNotice }, set: { conversation.hermesNextJumpNotice = $0 }),\n"
        "                jumpNoticeIsReply: conversation.hermesNextJumpNoticeIsReply"
        if outline_ok
        else ""
    )

    presenter_inject = (
        "        .modifier(CheckpointSheets(model: conversation.checkpoints))\n"
        "        .modifier(\n"
        "            HermesNextChatToolsPresenter(\n"
        "                conversation: conversation,\n"
        "                activeSheet: $hermesNextChatSheet,\n"
        f"                availability: HermesNextChatToolsAvailability(contextUsage: {'true' if ctx_ok else 'false'}, questionsOutline: {'true' if outline_ok else 'false'}, messageExport: {'true' if export_ok else 'false'}),\n"
        f"                canCompact: {can_compact_expr},\n"
        f"                compactUnavailableReason: {compact_reason_expr},\n"
        f"                onCompact: {on_compact_expr},\n"
        f"                onJumpToRow: {on_jump_expr}{jump_notice_args}\n"
        "            )\n"
        "        )"
    )
    step2, ok2 = _replace_once(
        step1,
        "        .modifier(CheckpointSheets(model: conversation.checkpoints))",
        presenter_inject,
    )
    if not ok2:
        _warn("chat_tools_shell", "ChatScreen CheckpointSheets anchor mismatch")
        return False

    # 3. Toolbar: macOS branch
    mac_anchor = (
        "        ToolbarItem(placement: .primaryAction) {\n"
        "            newChatButton\n"
        "        }\n"
        "        .hidden(isBotChat)"
    )
    mac_ring = (
        "        ToolbarItem(placement: .primaryAction) {\n"
        "            HermesNextContextUsageRingButton(conversation: conversation) { hermesNextChatSheet = .contextUsage }\n"
        "        }\n"
        "        .hidden(windowIsNarrow || dynamicTypeSize.isAccessibilitySize)\n"
        if ctx_ok
        else ""
    )
    mac_inject = (
        mac_ring
        + "        ToolbarItem(placement: .primaryAction) {\n"
        "            hermesNextNormalChatToolsMenu\n"
        "        }\n"
        "        .hidden(isBotChat)\n"
        + mac_anchor
    )
    step3, ok3 = _replace_once(step2, mac_anchor, mac_inject)
    if not ok3:
        _warn("chat_tools_shell", "ChatScreen macOS toolbar anchor mismatch")
        return False

    # 4. Toolbar: iOS horizontal branch
    ios_anchor = (
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                if isBotChat {\n"
        "                    botMenu\n"
        "                } else {\n"
        "                    newChatButton\n"
        "                }\n"
        "            }"
    )
    ios_ring = (
        "            if !windowIsNarrow, !dynamicTypeSize.isAccessibilitySize {\n"
        "                ToolbarItem(placement: .primaryAction) {\n"
        "                    HermesNextContextUsageRingButton(conversation: conversation) { hermesNextChatSheet = .contextUsage }\n"
        "                }\n"
        "            }\n"
        if ctx_ok
        else ""
    )
    ios_inject = (
        ios_ring
        + "            if !isBotChat {\n"
        "                ToolbarItem(placement: .primaryAction) {\n"
        "                    hermesNextNormalChatToolsMenu\n"
        "                }\n"
        "            }\n"
        + ios_anchor
    )
    step4, ok4 = _replace_once(step3, ios_anchor, ios_inject)
    if not ok4:
        _warn("chat_tools_shell", "ChatScreen iOS horizontal toolbar anchor mismatch")
        return False

    # 5. Toolbar: iPhone Duo verticalToolbar branch
    duo_anchor = (
        "        if isBotChat {\n"
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                botMenu\n"
        "            }\n"
        "        }"
    )
    duo_ring = (
        "        if !windowIsNarrow, !dynamicTypeSize.isAccessibilitySize {\n"
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                HermesNextContextUsageRingButton(conversation: conversation) { hermesNextChatSheet = .contextUsage }\n"
        "            }\n"
        "        }\n"
        if ctx_ok
        else ""
    )
    duo_inject = (
        duo_ring
        + "        if !isBotChat {\n"
        "            ToolbarItem(placement: .primaryAction) {\n"
        "                hermesNextNormalChatToolsMenu\n"
        "            }\n"
        "        }\n"
        + duo_anchor
    )
    step5, ok5 = _replace_once(step4, duo_anchor, duo_inject)
    if not ok5:
        _warn("chat_tools_shell", "ChatScreen verticalToolbar anchor mismatch")
        return False

    # 6. Bot chat ··· menu + helper property for normal chat menu
    bot_menu_anchor = (
        "                Button(\"Compact Chat\", systemImage: \"arrow.down.right.and.arrow.up.left\") {\n"
        "                    conversation.draft = \"/compact\"\n"
        "                    conversation.send()\n"
        "                }\n"
        "                .disabled(conversation.isWorking || conversation.sessionID == nil)\n"
    )
    bot_compact_button = (
        "                Button(\"Compact Chat\", systemImage: \"arrow.down.right.and.arrow.up.left\") {\n"
        "                    conversation.hermesNextCompactSafely()\n"
        "                }\n"
        "                .disabled(!conversation.hermesNextCanCompactSafely)\n"
        if ctx_ok
        else
        "                Button(\"Compact Chat\", systemImage: \"arrow.down.right.and.arrow.up.left\") {\n"
        "                    conversation.draft = \"/compact\"\n"
        "                    conversation.send()\n"
        "                }\n"
        "                .disabled(conversation.isWorking || conversation.sessionID == nil)\n"
    )
    bot_menu_inject = (
        bot_compact_button
        + "                Divider()\n"
        "                HermesNextChatToolsMenuItems(\n"
        f"                    availability: HermesNextChatToolsAvailability(contextUsage: {'true' if ctx_ok else 'false'}, questionsOutline: {'true' if outline_ok else 'false'}, messageExport: {'true' if export_ok else 'false'}),\n"
        "                    onOpenContextUsage: { hermesNextChatSheet = .contextUsage },\n"
        "                    onOpenQuestionsOutline: { hermesNextChatSheet = .questionsOutline },\n"
        "                    onOpenMessageExport: { hermesNextChatSheet = .messageExport(preselectID: nil) },\n"
        "                    effectiveModel: HermesNextContextFormatters.effectiveModelName(for: conversation),\n"
        "                    onOpenMagpieQuota: { hermesNextChatSheet = .magpieQuota },\n"
        "                    onOpenMagpie: { hermesNextChatSheet = .magpie(tab: $0) },\n"
        "                    onOpenMagpieSettings: { hermesNextChatSheet = .magpieSettings }\n"
        "                )\n"
    )
    step6, ok6 = _replace_once(step5, bot_menu_anchor, bot_menu_inject)
    if not ok6:
        _warn("chat_tools_shell", "ChatScreen botMenu anchor mismatch")
        return False

    helper_anchor = "    private var newChatButton: some View {"
    helper_inject = (
        "    private var hermesNextNormalChatToolsMenu: some View {\n"
        "        HermesNextNormalChatToolsMenu(\n"
        f"            availability: HermesNextChatToolsAvailability(contextUsage: {'true' if ctx_ok else 'false'}, questionsOutline: {'true' if outline_ok else 'false'}, messageExport: {'true' if export_ok else 'false'}),\n"
        "            onOpenContextUsage: { hermesNextChatSheet = .contextUsage },\n"
        "            onOpenQuestionsOutline: { hermesNextChatSheet = .questionsOutline },\n"
        "            onOpenMessageExport: { hermesNextChatSheet = .messageExport(preselectID: nil) },\n"
        "            effectiveModel: HermesNextContextFormatters.effectiveModelName(for: conversation),\n"
        "            onOpenMagpieQuota: { hermesNextChatSheet = .magpieQuota },\n"
        "            onOpenMagpie: { hermesNextChatSheet = .magpie(tab: $0) },\n"
        "            onOpenMagpieSettings: { hermesNextChatSheet = .magpieSettings }\n"
        "        )\n"
        "    }\n\n"
        + helper_anchor
    )
    step7, ok7 = _replace_once(step6, helper_anchor, helper_inject)
    if not ok7:
        _warn("chat_tools_shell", "ChatScreen newChatButton anchor mismatch")
        return False

    cs_path.write_text(step7, encoding="utf-8")
    return True
