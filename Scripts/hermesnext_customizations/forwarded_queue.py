"""#101: keep Bot gateway-forwarded messages out of single-slot GatewayHeldQueue drop logic.

When Hermes responds with `SubmitAnswer.queuedOnGateway(admissionID:)`, the message waits in
the gateway's own queue (`owner_forward.py`), which `session.resume` does not report in its
single-slot `queued` head. Tracking forwarded items in `HermesNextForwardedQueue` keyed by
`admission_id` keeps them in wait state across reconnects and reconciles them only on explicit
`pending_submissions` termination or newly stored user rows.
"""

COMPONENT = "Customizations/Components/HermesNextForwardedQueue.swift"
COMPONENT_TARGET = "App/HermesNext/HermesNextForwardedQueue.swift"
MODEL = "App/Model/ConversationModel.swift"


def _replace(text, old, new, label):
    if text.count(old) != 1:
        raise ValueError(f"{label}: anchor changed")
    return text.replace(old, new, 1)


OLD_QUEUE_PROP = """    private(set) var gatewayHeld = GatewayHeldQueue<QueuedFollowUp>()

    /// The tray's lines for what the gateway holds.
    var gatewayQueued: [String] { gatewayHeld.lines }
"""

NEW_QUEUE_PROP = """    private(set) var gatewayHeld = GatewayHeldQueue<QueuedFollowUp>()

    /// Bot messages forwarded to the gateway's own queue (`SubmitAnswer.queuedOnGateway`, #101),
    /// tracked independently by `admission_id` so `session.resume` never marks them dropped.
    private(set) var hermesNextForwarded = HermesNextForwardedQueue<QueuedFollowUp>()

    /// The tray's lines for what the gateway holds.
    var gatewayQueued: [String] { gatewayHeld.lines + hermesNextForwarded.lines }
"""

OLD_UPNEXT_WAIT = """                      heldOnGateway: !gatewayHeld.isEmpty || waitingOnGateway > 0, allHeld: !queue.isEmpty && queue.allSatisfy(\\.isHeld))"""

NEW_UPNEXT_WAIT = """                      heldOnGateway: !gatewayHeld.isEmpty || !hermesNextForwarded.isEmpty || waitingOnGateway > 0, allHeld: !queue.isEmpty && queue.allSatisfy(\\.isHeld))"""

OLD_EVICT = """            hasGatewayHeld: !gatewayHeld.isEmpty,"""

NEW_EVICT = """            hasGatewayHeld: !gatewayHeld.isEmpty || !hermesNextForwarded.isEmpty,"""

OLD_REBUILD = """        rowsGeneration += 1
        let existing = Set(items.map(\\.id))
        rawMessages = messages
"""

NEW_REBUILD = """        rowsGeneration += 1
        let existing = Set(items.map(\\.id))
        rawMessages = messages
        if !hermesNextForwarded.isEmpty {
            _ = hermesNextForwarded.reconcile(stored: messages)
        }
"""

OLD_SEND_HELD = """                if SubmitAnswer(result: result).startedItsTurn {
                    // The reply had ended: it started a turn of its own.
                    animateRows { _ = gatewayHeld.release(item.line) }
                }
"""

NEW_SEND_HELD = """                if SubmitAnswer(result: result).startedItsTurn {
                    // The reply had ended: it started a turn of its own.
                    animateRows { _ = gatewayHeld.release(item.line) }
                } else if case .queuedOnGateway(let admissionID) = SubmitAnswer(result: result) {
                    if let idx = expectedFromGateway.firstIndex(where: { $0.kind == .fromQueue && $0.text == item.line }) {
                        expectedFromGateway.remove(at: idx)
                    }
                    animateRows {
                        _ = gatewayHeld.release(item.line)
                        holdForwardedOnGateway(item.line, item: item, admissionID: admissionID)
                    }
                }
"""

OLD_HOLD_HELPER = """    private func holdOnGateway(_ text: String, item: QueuedFollowUp? = nil, voiceRedirectToken: UUID? = nil) {
        // Words alone join Hermes's head envelope; photos, files and skills are envelopes of their own.
        // `after`: where the turn they wait behind starts, should Hermes drop them while away.
        gatewayHeld.hold(text, item: item, isTextOnly: item.map { !$0.hasAttachments && $0.skills.isEmpty } ?? true,
                         after: turnBaseline?.newest ?? newestBeforeTurn, voiceRedirectToken: voiceRedirectToken)
        captionsByText[text] = .fromQueue
        expectedFromGateway.append(ExpectedGatewayTurn(text: text, kind: .fromQueue, voiceRedirectToken: voiceRedirectToken))
    }
"""

NEW_HOLD_HELPER = """    private func holdOnGateway(_ text: String, item: QueuedFollowUp? = nil, voiceRedirectToken: UUID? = nil) {
        // Words alone join Hermes's head envelope; photos, files and skills are envelopes of their own.
        // `after`: where the turn they wait behind starts, should Hermes drop them while away.
        gatewayHeld.hold(text, item: item, isTextOnly: item.map { !$0.hasAttachments && $0.skills.isEmpty } ?? true,
                         after: turnBaseline?.newest ?? newestBeforeTurn, voiceRedirectToken: voiceRedirectToken)
        captionsByText[text] = .fromQueue
        expectedFromGateway.append(ExpectedGatewayTurn(text: text, kind: .fromQueue, voiceRedirectToken: voiceRedirectToken))
    }

    private func holdForwardedOnGateway(_ text: String, item: QueuedFollowUp? = nil, admissionID: String?) {
        let fileNames = item?.files.map(\\.name) ?? []
        let isVoice = fileNames.contains(where: { VoiceMessageFile.isVoiceMessage($0) })
        hermesNextForwarded.hold(
            text,
            item: item,
            admissionID: admissionID,
            after: turnBaseline?.newest ?? newestBeforeTurn ?? rawMessages.compactMap(\\.id).max(),
            rawText: item?.text ?? "",
            imageCount: item?.images.count ?? 0,
            fileNames: fileNames,
            isVoice: isVoice
        )
    }

    private func returnTerminatedForwarded(_ entries: [HermesNextForwardedQueue<QueuedFollowUp>.Entry]) {
        guard !entries.isEmpty else { return }
        animateRows {
            queue.insert(contentsOf: entries.map { entry in
                var item = entry.item ?? QueuedFollowUp(text: entry.line)
                item.isHeld = true
                item.note = .droppedByGateway
                return item
            }, at: 0)
        }
    }

    private func verifyMissingForwardedAdmissions(_ admissionIDs: [String]) {
        guard !admissionIDs.isEmpty, let roster = gatewayRoster, roster.state.isOnline else { return }
        Task { @MainActor [weak self] in
            for aid in admissionIDs {
                guard let self, !Task.isCancelled else { return }
                guard self.hermesNextForwarded.entries.contains(where: { $0.admissionID == aid }) else { continue }
                do {
                    let receipt = try await roster.request("prompt.receipt", ["admission_id": .string(aid)], timeout: .seconds(10))
                    let status = receipt["status"]?.stringValue ?? receipt["state"]?.stringValue ?? ""
                    if let returned = self.hermesNextForwarded.applyReceipt(admissionID: aid, status: status) {
                        self.returnTerminatedForwarded([returned])
                    }
                } catch let rpc as GatewayRPCError where rpc.code == -32601 {
                    break
                } catch {
                    continue
                }
            }
        }
    }
"""

OLD_RESUME = """        attachedExecutionGeneration = resumedGeneration
        // Reconcile the reported queue against `runningPrompt` (`inflight` or authority
"""

NEW_RESUME = """        attachedExecutionGeneration = resumedGeneration
        if !hermesNextForwarded.isEmpty {
            hermesNextForwarded.markPendingConfirmation()
        }
        // Reconcile the reported queue against `runningPrompt` (`inflight` or authority
"""

OLD_HERMES_TOOK = """            // In the tray until its turn starts; Hermes sends it after the one running.
            if outcome.isQueued { holdOnGateway(item.line, item: item, voiceRedirectToken: repurposed?.heldToken) }
"""

NEW_HERMES_TOOK = """            // In the tray until its turn starts; Hermes sends it after the one running.
            // Delegated voice keeps upstream's token-aware queue ownership.
            if case .queuedOnGateway(let admissionID) = outcome, repurposed?.heldToken == nil {
                holdForwardedOnGateway(item.line, item: item, admissionID: admissionID)
            } else if outcome.isQueued {
                holdOnGateway(item.line, item: item, voiceRedirectToken: repurposed?.heldToken)
            }
"""

OLD_SESSION_INFO = """            // A message waiting in the gateway's own queue (`SubmitAnswer.queuedOnGateway`).
            if let pending = GatewayQueue.pendingOnGateway(in: event.payload), pending.count != waitingOnGateway {
                waitingOnGateway = pending.count
            }
"""

NEW_SESSION_INFO = """            // A message waiting in the gateway's own queue (`SubmitAnswer.queuedOnGateway`).
            if let pending = GatewayQueue.pendingOnGateway(in: event.payload), pending.count != waitingOnGateway {
                waitingOnGateway = pending.count
            }
            let terminatedForwarded = hermesNextForwarded.applyPendingSubmissions(in: event.payload)
            returnTerminatedForwarded(terminatedForwarded)
            let missingForwarded = hermesNextForwarded.missingAdmissionIDs(in: event.payload)
            if !missingForwarded.isEmpty {
                verifyMissingForwardedAdmissions(missingForwarded)
            }
"""


def transform_model(text):
    """Patch `ConversationModel` to track gateway-forwarded items independently (#101)."""
    for old, new, label in (
        (OLD_QUEUE_PROP, NEW_QUEUE_PROP, "forwarded queue property"),
        (OLD_UPNEXT_WAIT, NEW_UPNEXT_WAIT, "forwarded queue upNextWait"),
        (OLD_EVICT, NEW_EVICT, "forwarded queue canEvictFromCache"),
        (OLD_REBUILD, NEW_REBUILD, "forwarded queue rebuild reconcile"),
        (OLD_SEND_HELD, NEW_SEND_HELD, "forwarded queue sendHeldToGateway"),
        (OLD_HOLD_HELPER, NEW_HOLD_HELPER, "forwarded queue hold helper"),
        (OLD_RESUME, NEW_RESUME, "forwarded queue session.resume"),
        (OLD_HERMES_TOOK, NEW_HERMES_TOOK, "forwarded queue hermesTook"),
        (OLD_SESSION_INFO, NEW_SESSION_INFO, "forwarded queue session.info"),
    ):
        text = _replace(text, old, new, label)
    return text


def transform(root):
    """Return patched sources or raise ValueError if any anchor changed."""
    model = root / MODEL
    return {
        model: transform_model(model.read_text()),
    }


def component_source(root):
    return root / COMPONENT


def component_target(root):
    return root / COMPONENT_TARGET
