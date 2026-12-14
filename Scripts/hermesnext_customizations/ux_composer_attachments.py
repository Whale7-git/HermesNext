"""Composer attachment send-race build-time overlay."""
from .ux_common import _apply_atomic_patches


def apply_composer_attachment_send_race(root):
    """Track in-flight photo/file loads and wait before sending so text and attachments stay in one message (#57)."""
    conv = root / "App/Model/ConversationModel.swift"
    composer = root / "App/Views/Composer/ComposerView.swift"

    conv_patches = [
        (
            "    var attachments: [ImageAttachment] = []\n"
            "    /// Documents going with the next message.\n"
            "    var files: [FileAttachment] = []",
            "    var attachments: [ImageAttachment] = []\n"
            "    /// Number of photos/files currently being loaded or transcoded into the draft.\n"
            "    private(set) var pendingAttachmentLoads = 0\n"
            "    @ObservationIgnored private var deferredSendTask: Task<Void, Never>?\n"
            "    /// Documents going with the next message.\n"
            "    var files: [FileAttachment] = []\n"
            "\n"
            "    func beginAttachmentLoad(count: Int = 1) {\n"
            "        guard count > 0 else { return }\n"
            "        pendingAttachmentLoads += count\n"
            "    }\n"
            "\n"
            "    func endAttachmentLoad(count: Int = 1) {\n"
            "        guard count > 0 else { return }\n"
            "        pendingAttachmentLoads = max(0, pendingAttachmentLoads - count)\n"
            "    }\n"
            "\n"
            "    private func cancelDeferredSend() {\n"
            "        deferredSendTask?.cancel()\n"
            "        deferredSendTask = nil\n"
            "    }",
        ),
        (
            "    func send() {\n"
            "        if let target = helperSteerTarget, hasDraftText {",
            "    func send() {\n"
            "        if pendingAttachmentLoads > 0 {\n"
            "            if deferredSendTask == nil {\n"
            "                let problemsBefore = attachProblems.count\n"
            "                let draftSnapshot = draft\n"
            "                let editingID = editingQueued?.original.id\n"
            "                deferredSendTask = Task { @MainActor [weak self] in\n"
            "                    let deadline = ContinuousClock.now + .seconds(5)\n"
            "                    while let self, !Task.isCancelled, self.pendingAttachmentLoads > 0, ContinuousClock.now < deadline {\n"
            "                        try? await Task.sleep(for: .milliseconds(50))\n"
            "                    }\n"
            "                    guard let self, !Task.isCancelled else { return }\n"
            "                    self.deferredSendTask = nil\n"
            "                    guard self.draft == draftSnapshot, self.editingQueued?.original.id == editingID else { return }\n"
            "                    guard self.attachProblems.count == problemsBefore else { return }\n"
            "                    guard self.pendingAttachmentLoads == 0 else {\n"
            '                        self.addReceipt(String(localized: "Not sent · attachments are still loading. Try sending again."), symbol: "info.circle")\n'
            "                        return\n"
            "                    }\n"
            "                    self.send()\n"
            "                }\n"
            "            }\n"
            "            return\n"
            "        }\n"
            "        if let target = helperSteerTarget, hasDraftText {",
        ),
        (
            "    func sendFollowUp(_ mode: FollowUpMode? = nil) {\n"
            "        guard editingQueued != nil || canSendFollowUp else { return }",
            "    func sendFollowUp(_ mode: FollowUpMode? = nil) {\n"
            "        if pendingAttachmentLoads > 0 {\n"
            "            if deferredSendTask == nil {\n"
            "                let problemsBefore = attachProblems.count\n"
            "                let draftSnapshot = draft\n"
            "                let editingID = editingQueued?.original.id\n"
            "                deferredSendTask = Task { @MainActor [weak self] in\n"
            "                    let deadline = ContinuousClock.now + .seconds(5)\n"
            "                    while let self, !Task.isCancelled, self.pendingAttachmentLoads > 0, ContinuousClock.now < deadline {\n"
            "                        try? await Task.sleep(for: .milliseconds(50))\n"
            "                    }\n"
            "                    guard let self, !Task.isCancelled else { return }\n"
            "                    self.deferredSendTask = nil\n"
            "                    guard self.draft == draftSnapshot, self.editingQueued?.original.id == editingID else { return }\n"
            "                    guard self.attachProblems.count == problemsBefore else { return }\n"
            "                    guard self.pendingAttachmentLoads == 0 else {\n"
            '                        self.addReceipt(String(localized: "Not sent · attachments are still loading. Try sending again."), symbol: "info.circle")\n'
            "                        return\n"
            "                    }\n"
            "                    self.sendFollowUp(mode)\n"
            "                }\n"
            "            }\n"
            "            return\n"
            "        }\n"
            "        guard editingQueued != nil || canSendFollowUp else { return }",
        ),
        (
            "    func editQueued(_ item: QueuedFollowUp) {\n"
            "        guard rowActions(for: item).edit else { return }",
            "    func editQueued(_ item: QueuedFollowUp) {\n"
            "        guard rowActions(for: item).edit else { return }\n"
            "        cancelDeferredSend()",
        ),
        (
            "    func cancelEditingQueued() {\n"
            "        guard editingQueued != nil else { return }",
            "    func cancelEditingQueued() {\n"
            "        cancelDeferredSend()\n"
            "        guard editingQueued != nil else { return }",
        ),
        (
            "    func cancelAll() {\n"
            "        deliveryWatch?.cancel()",
            "    func cancelAll() {\n"
            "        cancelDeferredSend()\n"
            "        deliveryWatch?.cancel()",
        ),
    ]

    composer_patches = [
        (
            '                        onPasteFiles: { urls in await conversation.attachFiles(urls) }',
            '                        onPasteFiles: { count in\n                            let owner = conversation\n                            owner.beginAttachmentLoad(count: count)\n                            return { urls in\n                                defer { owner.endAttachmentLoad(count: count) }\n                                guard !Task.isCancelled, urls.count == count else {\n                                    owner.attachProblems.append(.attachPickFailed(nil))\n                                    return\n                                }\n                                await owner.attachFiles(urls)\n                            }\n                        }',
        ),
        (
            "        .onChange(of: photoSelection) { _, items in\n"
            "            guard !items.isEmpty else { return }\n"
            "            photoSelection = []\n"
            "            Task {\n"
            "                for item in items {\n"
            "                    // A photo that didn't load is said, never dropped (`docs/errors.md` §10.1).\n"
            "                    await conversation.attachPicture(try? await item.loadTransferable(type: Data.self))\n"
            "                }\n"
            "            }\n"
            "        }",
            "        .onChange(of: photoSelection) { _, items in\n"
            "            guard !items.isEmpty else { return }\n"
            "            photoSelection = []\n"
            "            conversation.beginAttachmentLoad(count: items.count)\n"
            "            Task {\n"
            "                for item in items {\n"
            "                    defer { conversation.endAttachmentLoad() }\n"
            "                    // A photo that didn't load is said, never dropped (`docs/errors.md` §10.1).\n"
            "                    await conversation.attachPicture(try? await item.loadTransferable(type: Data.self))\n"
            "                }\n"
            "            }\n"
            "        }",
        ),
        (
            "            case .success(let urls):\n"
            "                Task { await conversation.attachFiles(urls) }",
            "            case .success(let urls):\n"
            "                conversation.beginAttachmentLoad(count: urls.count)\n"
            "                Task {\n"
            "                    defer { conversation.endAttachmentLoad(count: urls.count) }\n"
            "                    await conversation.attachFiles(urls)\n"
            "                }",
        ),
        (
            "            CameraPicker { data in\n"
            "                Task { await conversation.attachPicture(data) }\n"
            "            }",
            "            CameraPicker { data in\n"
            "                conversation.beginAttachmentLoad()\n"
            "                Task {\n"
            "                    defer { conversation.endAttachmentLoad() }\n"
            "                    await conversation.attachPicture(data)\n"
            "                }\n"
            "            }",
        ),
        (
            "            if !conversation.attachments.isEmpty {\n"
            "                AttachmentStrip(attachments: $conversation.attachments)",
            "            if !conversation.attachments.isEmpty || conversation.pendingAttachmentLoads > 0 {\n"
            "                AttachmentStrip(attachments: $conversation.attachments, pendingCount: conversation.pendingAttachmentLoads)",
        ),
        (
            "        Task {\n"
            "            for image in images {\n"
            "                // Encoded off the main thread: a full-size photo took a noticeable moment.\n"
            "                #if os(iOS)\n"
            "                let data = await Task.detached(priority: .userInitiated, operation: { image.pngData() }).value\n"
            "                #else\n"
            "                let data = image.tiffRepresentation\n"
            "                #endif\n"
            "                await conversation.attachPicture(data)\n"
            "            }\n"
            "        }",
            "        conversation.beginAttachmentLoad(count: images.count)\n"
            "        Task {\n"
            "            for image in images {\n"
            "                defer { conversation.endAttachmentLoad() }\n"
            "                // Encoded off the main thread: a full-size photo took a noticeable moment.\n"
            "                #if os(iOS)\n"
            "                let data = await Task.detached(priority: .userInitiated, operation: { image.pngData() }).value\n"
            "                #else\n"
            "                let data = image.tiffRepresentation\n"
            "                #endif\n"
            "                await conversation.attachPicture(data)\n"
            "            }\n"
            "        }",
        ),
        (
            '            Button("Paste", systemImage: "doc.on.clipboard") {\n'
            "                let data = Pasteboard.imageData()\n"
            "                Task { await conversation.attachPicture(data) }\n"
            "            }",
            '            Button("Paste", systemImage: "doc.on.clipboard") {\n'
            "                let data = Pasteboard.imageData()\n"
            "                conversation.beginAttachmentLoad()\n"
            "                Task {\n"
            "                    defer { conversation.endAttachmentLoad() }\n"
            "                    await conversation.attachPicture(data)\n"
            "                }\n"
            "            }",
        ),
        (
            "struct AttachmentStrip: View {\n"
            "    @Binding var attachments: [ImageAttachment]",
            "struct AttachmentStrip: View {\n"
            "    @Binding var attachments: [ImageAttachment]\n"
            "    var pendingCount: Int = 0",
        ),
        (
            "                        .transition(.scale.combined(with: .opacity))\n"
            "                }\n"
            "            }\n"
            "        }\n"
            "    }\n"
            "}",
            "                        .transition(.scale.combined(with: .opacity))\n"
            "                }\n"
            "                ForEach(0..<pendingCount, id: \\.self) { _ in\n"
            "                    RoundedRectangle(cornerRadius: 14, style: .continuous)\n"
            "                        .fill(Theme.surface)\n"
            "                        .frame(width: 64, height: 64)\n"
            "                        .overlay {\n"
            "                            ProgressView()\n"
            "                                .controlSize(.small)\n"
            "                        }\n"
            '                        .accessibilityLabel("Loading image")\n'
            "                        .transition(.scale.combined(with: .opacity))\n"
            "                }\n"
            "            }\n"
            "        }\n"
            "    }\n"
            "}",
        ),
        (
            "            if provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) {\n"
            "                _ = provider.loadObject(ofClass: URL.self) { url, error in\n"
            "                    Task { @MainActor in\n"
            "                        if let url {\n"
            "                            await conversation.attachFiles([url])\n"
            "                        } else {\n"
            "                            conversation.attachProblems.append(.attachPickFailed(error))\n"
            "                        }\n"
            "                    }\n"
            "                }\n"
            "            } else if provider.hasItemConformingToTypeIdentifier(UTType.image.identifier) {\n"
            "                provider.loadDataRepresentation(forTypeIdentifier: UTType.image.identifier) { data, _ in\n"
            "                    Task { @MainActor in await conversation.attachPicture(data, name: name) }\n"
            "                }\n"
            "            }",
            "            if provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) {\n"
            "                Task { @MainActor in conversation.beginAttachmentLoad() }\n"
            "                _ = provider.loadObject(ofClass: URL.self) { url, error in\n"
            "                    Task { @MainActor in\n"
            "                        defer { conversation.endAttachmentLoad() }\n"
            "                        if let url {\n"
            "                            await conversation.attachFiles([url])\n"
            "                        } else {\n"
            "                            conversation.attachProblems.append(.attachPickFailed(error))\n"
            "                        }\n"
            "                    }\n"
            "                }\n"
            "            } else if provider.hasItemConformingToTypeIdentifier(UTType.image.identifier) {\n"
            "                Task { @MainActor in conversation.beginAttachmentLoad() }\n"
            "                provider.loadDataRepresentation(forTypeIdentifier: UTType.image.identifier) { data, _ in\n"
            "                    Task { @MainActor in\n"
            "                        defer { conversation.endAttachmentLoad() }\n"
            "                        await conversation.attachPicture(data, name: name)\n"
            "                    }\n"
            "                }\n"
            "            }",
        ),
    ]

    pill = root / "App/Views/Composer/PillTextView.swift"
    pill_patches = [
        (
            '    var pasteImages: (([UIImage]) -> Void)?\n    var pasteFiles: (([URL]) async -> Void)?',
            '    var pasteImages: (([UIImage]) -> Void)?\n    var pasteFiles: ((Int) -> (([URL]) async -> Void)?)?',
        ),
        (
            '    var pasteImages: (([NSImage]) -> Void)?\n    var pasteFiles: (([URL]) async -> Void)?',
            '    var pasteImages: (([NSImage]) -> Void)?\n    var pasteFiles: ((Int) -> (([URL]) async -> Void)?)?',
        ),
        (
            '        case .files:\n            Task { [pasteFiles] in\n                let pasted = await PastedFiles.copy(files)\n                await pasteFiles?(pasted.urls)\n                pasted.remove()\n            }',
            '        case .files:\n            guard let finish = pasteFiles?(files.count) else { return }\n            Task {\n                let pasted = await PastedFiles.copy(files)\n                defer { pasted.remove() }\n                await finish(pasted.urls)\n            }',
        ),
        (
            '            Task { [pasteFiles] in await pasteFiles?(urls) }',
            '            guard let finish = pasteFiles?(urls.count) else { return }\n            Task { await finish(urls) }',
        ),
        (
            '    var onPasteFiles: ([URL]) async -> Void = { _ in }',
            '    var onPasteFiles: (Int) -> (([URL]) async -> Void)? = { _ in nil }',
        ),
        (
            'view.pasteFiles = { [weak coordinator] in await coordinator?.parent.onPasteFiles($0) }',
            'view.pasteFiles = { [weak coordinator] in coordinator?.parent.onPasteFiles($0) }',
        ),
        (
            'textView.pasteFiles = { [weak coordinator] in await coordinator?.parent.onPasteFiles($0) }',
            'textView.pasteFiles = { [weak coordinator] in coordinator?.parent.onPasteFiles($0) }',
        ),
    ]
    return _apply_atomic_patches(
        [(conv, conv_patches), (composer, composer_patches), (pill, pill_patches)],
        "composer attachment send race",
    )
