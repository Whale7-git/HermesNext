"""Local Live Activity, location keep-alive, and background notifications overlay."""
import plistlib
import shutil

from .common import warning


def apply_local_live_activity(root):
    """Add opt-in local Live Activity fallback (pushType: nil) with SideStore Keychain bypass, compact step counter (e.g. 3/5), local completion notification, plan progress, questions, multi-task badge, 2-line steps, and configurable 3km keep-alive."""
    source = root / "Customizations/Components/HermesNextLocalLiveActivity.swift"
    destination = root / "App/HermesNext/HermesNextLocalLiveActivity.swift"
    plist_path = root / "App/Resources/Info.plist"
    controller_path = root / "Push/App/TurnActivityController.swift"
    widget_path = root / "Push/Widgets/HermesWidgets.swift"
    activity_model_path = root / "Packages/HermesKit/Sources/HermesPush/TurnActivity.swift"
    push_center_path = root / "Push/App/PushCenter.swift"
    roster_path = root / "App/Model/BotRoster.swift"
    if not source.is_file() or destination.exists():
        warning("local live activity component unavailable; keeping upstream")
        return False
    if not plist_path.is_file() or not controller_path.is_file() or not widget_path.is_file() or not activity_model_path.is_file() or not push_center_path.is_file() or not roster_path.is_file():
        warning("local live activity: source missing; keeping upstream")
        return False

    controller_patches = [
        (
            "        observeBoardWork()\n"
            "        #if DEBUG",
            "        observeBoardWork()\n"
            "        cleanupOrphanedLocalActivities()\n"
            "        #if DEBUG",
        ),
        (
            "    private var pendingStart: Task<Void, Never>?\n"
            "    private var isBackground = false",
            "    private var pendingStart: Task<Void, Never>?\n"
            "    private var localSyncTasks: [String: Task<Void, Never>] = [:]\n"
            "    private var localNeedsYouTask: Task<Void, Never>?\n"
            "    private var localNeedsYouGeneration: UInt64 = 0\n"
            "    private var localOfflineWatchdogTask: Task<Void, Never>?\n"
            "    private var localOfflineWatchdogGeneration: UInt64 = 0\n"
            "    private var isBackground = false",
        ),
        (
            "    private var enabled: Bool {\n"
            "        center.preferences.liveActivity && ActivityAuthorizationInfo().areActivitiesEnabled && center.deviceToken != nil\n"
            "    }",
            "    private var usesLocalFallback: Bool {\n"
            "        center.deviceToken == nil && HermesNextLocalLiveActivitySettings.shared.isEnabled\n"
            "    }\n\n"
            "    private var usesLocalBackgroundAlerts: Bool {\n"
            "        center.deviceToken == nil && HermesNextLocalLiveActivitySettings.shared.localCompletionNotificationEnabled\n"
            "    }\n\n"
            "    private var usesLocalKeepAlive: Bool {\n"
            "        (usesLocalFallback && ActivityAuthorizationInfo().areActivitiesEnabled) || usesLocalBackgroundAlerts\n"
            "    }\n\n"
            "    private var hasActiveLocalKeepAliveDemand: Bool {\n"
            "        usesLocalBackgroundAlerts || (usesLocalFallback && !localSyncTasks.isEmpty)\n"
            "    }\n\n"
            "    private var enabled: Bool {\n"
            "        ActivityAuthorizationInfo().areActivitiesEnabled\n"
            "            && ((center.preferences.liveActivity && center.deviceToken != nil) || usesLocalFallback)\n"
            "    }",
        ),
        (
            "    func turnStarted(in conversation: ConversationModel, gatewayID: UUID, at date: Date) {\n"
            "        running[ObjectIdentifier(conversation)] = Running(conversation: conversation, gatewayID: gatewayID, startedAt: date)\n"
            "        scheduleStart()\n"
            "    }",
            "    func turnStarted(in conversation: ConversationModel, gatewayID: UUID, at date: Date) {\n"
            "        running[ObjectIdentifier(conversation)] = Running(conversation: conversation, gatewayID: gatewayID, startedAt: date)\n"
            "        if isBackground {\n"
            "            if hasActiveLocalKeepAliveDemand {\n"
            "                HermesNextLocationKeepAlive.shared.beginKeepAlive()\n"
            "                if localOfflineWatchdogTask == nil { startLocalOfflineWatchdog() }\n"
            "            }\n"
            "            if usesLocalBackgroundAlerts, localNeedsYouTask == nil {\n"
            "                startLocalNeedsYouMonitor()\n"
            "            }\n"
            "        }\n"
            "        scheduleStart()\n"
            "    }",
        ),
        (
            "    func turnFinished(in conversation: ConversationModel, ok: Bool, result: String?) {\n"
            "        guard running.removeValue(forKey: ObjectIdentifier(conversation)) != nil, let session = conversation.sessionID else { return }\n"
            "        for activity in Activity<TurnActivityAttributes>.activities where !activity.attributes.isBoard && activity.attributes.sessionID == session {\n"
            "            let current = activity.content.state.state(keys: center.shared.keys(for: activity.attributes.gatewayID), token: center.shared.activityToken(creating: false))\n"
            "            var state = TurnActivityState(phase: .done, startedAt: current.startedAt, title: current.title, result: result, ok: ok)\n"
            "            state.endedAt = .now\n"
            "            let id = activity.id\n"
            "            Task { await Self.end(id, with: state, dismissal: .after(.now.addingTimeInterval(240))) }\n"
            "            forget(activity)\n"
            "        }\n"
            "    }",
            "    func turnFinished(in conversation: ConversationModel, ok: Bool, result: String?) {\n"
            "        guard let finished = running.removeValue(forKey: ObjectIdentifier(conversation)) else { return }\n"
            "        if !pruneAndCheckActiveTurns() {\n"
            "            HermesNextLocationKeepAlive.shared.endKeepAlive()\n"
            "            stopLocalNeedsYouMonitor()\n"
            "            stopLocalOfflineWatchdog()\n"
            "        }\n"
            "        guard let session = conversation.sessionID else { return }\n"
            "        let localMode = usesLocalFallback\n"
            "        if usesLocalBackgroundAlerts, isBackground {\n"
            '            let ws = center.model?.workspaces[finished.gatewayID]\n'
            '            let chatTitle = ws.map { center.chatTitle(of: conversation, in: $0) } ?? "HermesNext"\n'
            '            let gatewayName = ws?.bot.name ?? "HermesNext"\n'
            "            let isMuted = ws?.unread.isMuted(conversation.stableKey ?? session) ?? false\n"
            "            HermesNextLocalNotification.postTurnFinished(title: chatTitle, body: result, ok: ok, sessionID: session, gatewayID: finished.gatewayID, gatewayName: gatewayName, isMuted: isMuted)\n"
            "        }\n"
            "        let dismissSeconds: TimeInterval = localMode ? TimeInterval(HermesNextLocalLiveActivitySettings.shared.doneDismissDuration.rawValue) : 240\n"
            "        for activity in Activity<TurnActivityAttributes>.activities where !activity.attributes.isBoard && activity.attributes.sessionID == session && activity.attributes.gatewayID == finished.gatewayID {\n"
            "            let current = activity.content.state.state(keys: center.shared.keys(for: activity.attributes.gatewayID), token: center.shared.activityToken(creating: false))\n"
            "            var state = TurnActivityState(phase: .done, startedAt: current.startedAt, title: current.title, result: result, ok: ok)\n"
            "            state.endedAt = .now\n"
            "            let id = activity.id\n"
            "            Task { await Self.end(id, with: state, dismissal: .after(.now.addingTimeInterval(dismissSeconds)), localMode: localMode) }\n"
            "            forget(activity)\n"
            "        }\n"
            "    }",
        ),
        (
            "    /// An approval on the activity was answered: back to working until the gateway says more.\n"
            "    func requestsResolved(_ ids: [String]) {\n"
            "        for activity in Activity<TurnActivityAttributes>.activities {\n"
            "            let state = activity.content.state.state(keys: center.shared.keys(for: activity.attributes.gatewayID), token: center.shared.activityToken(creating: false))\n"
            "            guard state.phase == .needsYou, let request = state.requestID, ids.contains(request) else { continue }\n"
            "            var next = state\n"
            "            next.phase = .working\n"
            "            next.command = nil\n"
            "            next.question = nil\n"
            "            next.requestID = nil\n"
            '            next.step = String(localized: "Continuing")\n'
            "            let id = activity.id\n"
            "            Task { await Self.update(id, to: next) }\n"
            "        }\n"
            "    }",
            "    /// An approval on the activity was answered: back to working until the gateway says more.\n"
            "    func requestsResolved(_ ids: [String]) {\n"
            "        let localMode = usesLocalFallback\n"
            "        for activity in Activity<TurnActivityAttributes>.activities {\n"
            "            let state = activity.content.state.state(keys: center.shared.keys(for: activity.attributes.gatewayID), token: center.shared.activityToken(creating: false))\n"
            "            guard state.phase == .needsYou, let request = state.requestID, ids.contains(request) else { continue }\n"
            "            var next = state\n"
            "            next.phase = .working\n"
            "            next.command = nil\n"
            "            next.question = nil\n"
            "            next.requestID = nil\n"
            '            next.step = String(localized: "Continuing")\n'
            "            let id = activity.id\n"
            "            Task { await Self.update(id, to: next, localMode: localMode) }\n"
            "        }\n"
            "    }",
        ),
        (
            "    /// Leaving: still in front for a moment, the last chance to start an activity.\n"
            "    func appWillResignActive() {\n"
            "        if enabled { _ = startDue() }\n"
            "    }\n\n"
            "    func appDidEnterBackground() {\n"
            "        isBackground = true\n"
            "        pendingStart?.cancel()\n"
            "        pendingStart = nil\n"
            "    }\n\n"
            "    func appDidBecomeActive() {\n"
            "        isBackground = false\n"
            "        scheduleStart()\n"
            "    }",
            "    /// Leaving: still in front for a moment, the last chance to start an activity.\n"
            "    func appWillResignActive() {\n"
            "        if enabled { _ = startDue(immediateOnLeave: true) }\n"
            "        if hasActiveLocalKeepAliveDemand, pruneAndCheckActiveTurns() {\n"
            "            HermesNextLocationKeepAlive.shared.beginKeepAlive()\n"
            "        }\n"
            "    }\n\n"
            "    func appDidEnterBackground() {\n"
            "        isBackground = true\n"
            "        pendingStart?.cancel()\n"
            "        pendingStart = nil\n"
            "        if pruneAndCheckActiveTurns() {\n"
            "            if hasActiveLocalKeepAliveDemand {\n"
            "                HermesNextLocationKeepAlive.shared.beginKeepAlive()\n"
            "                startLocalOfflineWatchdog()\n"
            "            }\n"
            "            if usesLocalBackgroundAlerts {\n"
            "                startLocalNeedsYouMonitor()\n"
            "            }\n"
            "        }\n"
            "    }\n\n"
            "    func appDidBecomeActive() {\n"
            "        isBackground = false\n"
            "        HermesNextLocationKeepAlive.shared.endKeepAlive()\n"
            "        stopLocalNeedsYouMonitor()\n"
            "        stopLocalOfflineWatchdog()\n"
            "        scheduleStart()\n"
            "    }",
        ),
        (
            "    private func startDue() -> Double? {\n"
            "        var nextWait: Double?\n"
            "        let newest = Dictionary(grouping: running.values.filter { $0.conversation?.isWorking == true }, by: \\.gatewayID)\n"
            "            .compactMapValues { $0.max { $0.startedAt < $1.startedAt } }\n"
            "        for (gatewayID, turn) in newest {\n"
            "            let elapsed = Date.now.timeIntervalSince(turn.startedAt)\n"
            "            guard elapsed >= 15 else {\n"
            "                nextWait = min(nextWait ?? .infinity, 15 - elapsed)\n"
            "                continue\n"
            "            }",
            "    private func startDue(immediateOnLeave: Bool = false) -> Double? {\n"
            "        var nextWait: Double?\n"
            "        let threshold: Double = (immediateOnLeave && usesLocalFallback) ? 0.0 : 15.0\n"
            "        let newest = Dictionary(grouping: running.values.filter { $0.conversation?.isWorking == true }, by: \\.gatewayID)\n"
            "            .compactMapValues { $0.max { $0.startedAt < $1.startedAt } }\n"
            "        for (gatewayID, turn) in newest {\n"
            "            let elapsed = Date.now.timeIntervalSince(turn.startedAt)\n"
            "            guard elapsed >= threshold else {\n"
            "                nextWait = min(nextWait ?? .infinity, threshold - elapsed)\n"
            "                continue\n"
            "            }",
        ),
        (
            "            if existing.contains(where: { $0.attributes.sessionID == session && $0.activityState == .active }) { continue }",
            "            if let active = existing.first(where: { $0.attributes.sessionID == session && $0.activityState == .active }) {\n"
            "                if usesLocalFallback, localSyncTasks[active.id] == nil, let workspace = center.model?.workspaces[gatewayID] {\n"
            "                    let title = center.chatTitle(of: conversation, in: workspace)\n"
            "                    observeLocalUpdates(of: active, conversation: conversation, workspace: workspace, gatewayID: gatewayID, startedAt: turn.startedAt, title: title)\n"
            "                }\n"
            "                continue\n"
            "            }",
        ),
        (
            "        do {\n"
            "            let activity = try Activity.request(\n"
            "                attributes: attributes, content: .init(state: .init(state, token: Self.token), staleDate: .now.addingTimeInterval(900), relevanceScore: 50),\n"
            "                pushType: .token\n"
            "            )\n"
            "            observeToken(of: activity, workspace: workspace, session: session)\n"
            "        } catch {\n"
            "            center.recordActivityError(Self.refusal(error), error)\n"
            "        }",
            "        do {\n"
            "            let localMode = usesLocalFallback\n"
            "            let initialState = localMode ? buildLocalState(for: conversation, workspace: workspace, gatewayID: gatewayID, startedAt: startedAt, title: title) : state\n"
            "            let activity = try Activity.request(\n"
            "                attributes: attributes, content: .init(state: .init(initialState, token: localMode ? nil : Self.token), staleDate: .now.addingTimeInterval(900), relevanceScore: 50),\n"
            "                pushType: localMode ? nil : .token\n"
            "            )\n"
            "            if localMode {\n"
            "                observeLocalUpdates(of: activity, conversation: conversation, workspace: workspace, gatewayID: gatewayID, startedAt: startedAt, title: title)\n"
            "            } else {\n"
            "                observeToken(of: activity, workspace: workspace, session: session)\n"
            "            }\n"
            "        } catch {\n"
            "            center.recordActivityError(Self.refusal(error), error)\n"
            "        }",
        ),
        (
            "    private func forget(_ activity: Activity<TurnActivityAttributes>) {\n"
            "        tokenTasks.removeValue(forKey: activity.id)?.cancel()\n"
            "        stateTasks.removeValue(forKey: activity.id)?.cancel()\n"
            "        guard let workspace = center.model?.workspaces[activity.attributes.gatewayID] else { return }",
            "    private func buildLocalState(for conversation: ConversationModel, workspace: BotWorkspace, gatewayID: UUID, startedAt: Date, title: String, stepOverride: String? = nil) -> TurnActivityState {\n"
            "        let otherRunning = running.values.filter { $0.gatewayID == gatewayID && $0.conversation !== conversation && $0.conversation?.isWorking == true }.count\n"
            '        let gatewaySubtitle = otherRunning > 0 ? String(localized: "\\(workspace.bot.name) · \\(otherRunning) more running") : workspace.bot.name\n'
            "        let progress: TurnActivityState.Progress? = conversation.live.flatMap { live in\n"
            "            live.turn.plan.isEmpty ? nil : TurnActivityState.Progress(\n"
            "                done: live.turn.plan.filter { $0.status == .completed }.count,\n"
            "                total: live.turn.plan.count\n"
            "            )\n"
            "        }\n"
            "        let question = Self.pendingQuestion(in: conversation)\n"
            "        let command = conversation.pendingApproval?.command\n"
            "        let requestID = conversation.pendingApproval.flatMap { $0.smartDenied || $0.isPaymentFill ? nil : $0.requestID }\n"
            "        let needsYou = (conversation.pendingApproval != nil || question != nil) && stepOverride == nil\n"
            '        let step = stepOverride ?? LiveActivity.line(for: conversation)?.text ?? conversation.liveStatus ?? String(localized: "Working")\n'
            "        return TurnActivityState(\n"
            "            phase: needsYou ? .needsYou : .working,\n"
            "            step: step,\n"
            "            startedAt: startedAt,\n"
            "            title: title,\n"
            "            progress: progress,\n"
            "            command: command,\n"
            "            question: command == nil ? question : nil,\n"
            "            requestID: requestID,\n"
            "            gateway: gatewaySubtitle\n"
            "        )\n"
            "    }\n\n"
            "    private func pruneAndCheckActiveTurns() -> Bool {\n"
            "        running = running.filter { $0.value.conversation?.isWorking == true }\n"
            "        return !running.isEmpty\n"
            "    }\n\n"
            "    private static func pendingQuestion(in conversation: ConversationModel) -> String? {\n"
            "        conversation.requests.first.map { request in\n"
            "            switch request.kind {\n"
            "            case .clarify(let questions):\n"
            "                return questions.first?.question ?? ConversationModel.title(of: request)\n"
            "            case .choose(let choice):\n"
            "                return choice.question\n"
            "            case .secret, .sudo, .vaultUnlock, .vaultSaveLogin, .vaultCode, .connection:\n"
            "                return ConversationModel.title(of: request)\n"
            "            }\n"
            "        }\n"
            "    }\n\n"
            "    private static func pendingNeedsYouID(in conversation: ConversationModel) -> String? {\n"
            "        if let approval = conversation.pendingApproval { return approval.requestID }\n"
            "        if let request = conversation.requests.first { return request.id }\n"
            "        return nil\n"
            "    }\n\n"
            "    private static func isChannelOnline(in workspace: BotWorkspace) -> Bool {\n"
            "        if let roster = workspace.roster {\n"
            "            return roster.state.isOnline\n"
            "        }\n"
            "        return workspace.connection.isOnline\n"
            "    }\n\n"
            "    private func hasOtherOnlineLocalWork(excluding activityID: String) -> Bool {\n"
            "        if localSyncTasks.keys.contains(where: { $0 != activityID }) { return true }\n"
            "        return running.values.contains { turn in\n"
            "            guard let conv = turn.conversation, conv.isWorking,\n"
            "                  let ws = center.model?.workspaces[turn.gatewayID], Self.isChannelOnline(in: ws) else { return false }\n"
            "            return true\n"
            "        }\n"
            "    }\n\n"
            "    private func startLocalNeedsYouMonitor() {\n"
            "        guard usesLocalBackgroundAlerts else { return }\n"
            "        localNeedsYouGeneration &+= 1\n"
            "        let generation = localNeedsYouGeneration\n"
            "        localNeedsYouTask?.cancel()\n"
            "        let initiallyPending = Set(running.values.compactMap { turn -> String? in\n"
            "            guard let conversation = turn.conversation, conversation.isWorking, let session = conversation.sessionID, let reqID = Self.pendingNeedsYouID(in: conversation) else { return nil }\n"
            "            return \"\\(turn.gatewayID.uuidString)::\\(session)::\\(reqID)\"\n"
            "        })\n"
            "        localNeedsYouTask = Task { [weak self] in\n"
            "            var notified = initiallyPending\n"
            "            while let self, !Task.isCancelled, self.isBackground, self.localNeedsYouGeneration == generation {\n"
            "                try? await Task.sleep(for: .seconds(2))\n"
            "                guard !Task.isCancelled, self.isBackground, self.localNeedsYouGeneration == generation else { break }\n"
            "                var activeRequestIDs = Set<String>()\n"
            "                var hasWorkingTurn = false\n"
            "                for (_, turn) in self.running {\n"
            "                    guard let conversation = turn.conversation, conversation.isWorking else { continue }\n"
            "                    hasWorkingTurn = true\n"
            "                    let question = Self.pendingQuestion(in: conversation)\n"
            "                    let command = conversation.pendingApproval?.command\n"
            "                    if let reqID = Self.pendingNeedsYouID(in: conversation), let session = conversation.sessionID, (conversation.pendingApproval != nil || question != nil) {\n"
            "                        let scopedKey = \"\\(turn.gatewayID.uuidString)::\\(session)::\\(reqID)\"\n"
            "                        activeRequestIDs.insert(scopedKey)\n"
            "                        if !notified.contains(scopedKey),\n"
            "                           let ws = self.center.model?.workspaces[turn.gatewayID] {\n"
            "                            notified.insert(scopedKey)\n"
            "                            let chatTitle = self.center.chatTitle(of: conversation, in: ws)\n"
            "                            HermesNextLocalNotification.postNeedsYou(title: chatTitle, body: command ?? question, isApproval: command != nil, sessionID: session, gatewayID: turn.gatewayID, gatewayName: ws.bot.name, requestID: reqID)\n"
            "                        }\n"
            "                    }\n"
            "                }\n"
            "                notified.formIntersection(activeRequestIDs)\n"
            "                if !hasWorkingTurn {\n"
            "                    HermesNextLocationKeepAlive.shared.endKeepAlive()\n"
            "                    break\n"
            "                }\n"
            "            }\n"
            "            if self?.localNeedsYouGeneration == generation { self?.localNeedsYouTask = nil }\n"
            "        }\n"
            "    }\n\n"
            "    private func stopLocalNeedsYouMonitor() {\n"
            "        localNeedsYouGeneration &+= 1\n"
            "        localNeedsYouTask?.cancel()\n"
            "        localNeedsYouTask = nil\n"
            "    }\n\n"
            "    private func startLocalOfflineWatchdog() {\n"
            "        localOfflineWatchdogGeneration &+= 1\n"
            "        let generation = localOfflineWatchdogGeneration\n"
            "        localOfflineWatchdogTask?.cancel()\n"
            "        localOfflineWatchdogTask = Task { [weak self] in\n"
            "            var offlineSince: Date?\n"
            "            while let self, !Task.isCancelled, self.isBackground, self.localOfflineWatchdogGeneration == generation {\n"
            "                try? await Task.sleep(for: .seconds(2))\n"
            "                guard !Task.isCancelled, self.isBackground, self.localOfflineWatchdogGeneration == generation else { break }\n"
            "                guard HermesNextLocationKeepAlive.shared.isKeepingAlive else { break }\n"
            "                if !self.pruneAndCheckActiveTurns() || !self.hasActiveLocalKeepAliveDemand {\n"
            "                    HermesNextLocationKeepAlive.shared.endKeepAlive()\n"
            "                    self.stopLocalNeedsYouMonitor()\n"
            "                    break\n"
            "                }\n"
            "                let anyOnline = self.running.values.contains { turn in\n"
            "                    guard let conv = turn.conversation, conv.isWorking,\n"
            "                          let ws = self.center.model?.workspaces[turn.gatewayID] else { return false }\n"
            "                    return Self.isChannelOnline(in: ws)\n"
            "                }\n"
            "                if anyOnline {\n"
            "                    offlineSince = nil\n"
            "                } else {\n"
            "                    let since = offlineSince ?? .now\n"
            "                    offlineSince = since\n"
            "                    if Date.now.timeIntervalSince(since) >= 180 {\n"
            "                        HermesNextLocationKeepAlive.shared.endKeepAlive()\n"
            "                        self.stopLocalNeedsYouMonitor()\n"
            "                        break\n"
            "                    }\n"
            "                }\n"
            "            }\n"
            "            if self?.localOfflineWatchdogGeneration == generation { self?.localOfflineWatchdogTask = nil }\n"
            "        }\n"
            "    }\n\n"
            "    private func stopLocalOfflineWatchdog() {\n"
            "        localOfflineWatchdogGeneration &+= 1\n"
            "        localOfflineWatchdogTask?.cancel()\n"
            "        localOfflineWatchdogTask = nil\n"
            "    }\n\n"
            "    private func observeLocalUpdates(of activity: Activity<TurnActivityAttributes>, conversation: ConversationModel, workspace: BotWorkspace, gatewayID: UUID, startedAt: Date, title: String) {\n"
            "        let activityID = activity.id\n"
            "        localSyncTasks[activityID]?.cancel()\n"
            "        localSyncTasks[activityID] = Task { [weak self, weak conversation, weak workspace] in\n"
            "            var lastState: TurnActivityState?\n"
            "            var offlineSince: Date?\n"
            "            while let self, !Task.isCancelled {\n"
            "                try? await Task.sleep(for: .seconds(2))\n"
            "                guard !Task.isCancelled, let conversation, let workspace else { break }\n"
            "                guard Self.activity(activityID)?.activityState == .active else { break }\n"
            "                guard conversation.isWorking else { break }\n"
            "                var stepOverride: String?\n"
            "                if Self.isChannelOnline(in: workspace) {\n"
            "                    offlineSince = nil\n"
            "                } else {\n"
            "                    let since = offlineSince ?? .now\n"
            "                    offlineSince = since\n"
            "                    let offlineSeconds = Date.now.timeIntervalSince(since)\n"
            "                    if offlineSeconds >= 180 {\n"
            '                        let stopped = self.buildLocalState(for: conversation, workspace: workspace, gatewayID: gatewayID, startedAt: startedAt, title: title, stepOverride: String(localized: "Disconnected · Keep-alive stopped"))\n'
            "                        await Self.update(activityID, to: stopped, localMode: true)\n"
            "                        self.localSyncTasks.removeValue(forKey: activityID)\n"
            "                        if !self.hasOtherOnlineLocalWork(excluding: activityID) {\n"
            "                            HermesNextLocationKeepAlive.shared.endKeepAlive()\n"
            "                        }\n"
            "                        break\n"
            "                    } else if offlineSeconds >= 10 {\n"
            '                        stepOverride = String(localized: "Connection interrupted · Reconnecting…")\n'
            "                    }\n"
            "                }\n"
            "                let next = self.buildLocalState(for: conversation, workspace: workspace, gatewayID: gatewayID, startedAt: startedAt, title: title, stepOverride: stepOverride)\n"
            "                guard next != lastState else { continue }\n"
            "                lastState = next\n"
            "                await Self.update(activityID, to: next, localMode: true)\n"
            "            }\n"
            "            if !Task.isCancelled, let self {\n"
            "                self.localSyncTasks.removeValue(forKey: activityID)\n"
            "                if !self.hasActiveLocalKeepAliveDemand {\n"
            "                    HermesNextLocationKeepAlive.shared.endKeepAlive()\n"
            "                    self.stopLocalOfflineWatchdog()\n"
            "                }\n"
            "            }\n"
            "        }\n"
            "    }\n\n"
            "    private func forget(_ activity: Activity<TurnActivityAttributes>) {\n"
            "        tokenTasks.removeValue(forKey: activity.id)?.cancel()\n"
            "        stateTasks.removeValue(forKey: activity.id)?.cancel()\n"
            "        localSyncTasks.removeValue(forKey: activity.id)?.cancel()\n"
            "        if usesLocalFallback { return }\n"
            "        guard let workspace = center.model?.workspaces[activity.attributes.gatewayID] else { return }",
        ),
        (
            "    @concurrent nonisolated private static func end(_ id: String, with state: TurnActivityState?, dismissal: ActivityUIDismissalPolicy) async {\n"
            "        await activity(id)?.end(state.map { .init(state: .init($0, token: token), staleDate: nil) }, dismissalPolicy: dismissal)\n"
            "    }\n\n"
            "    @concurrent nonisolated private static func update(_ id: String, to state: TurnActivityState) async {\n"
            "        await activity(id)?.update(.init(state: .init(state, token: token), staleDate: nil))\n"
            "    }",
            "    @concurrent nonisolated private static func end(_ id: String, with state: TurnActivityState?, dismissal: ActivityUIDismissalPolicy, localMode: Bool = false) async {\n"
            "        await activity(id)?.end(state.map { .init(state: .init($0, token: localMode ? nil : token), staleDate: nil) }, dismissalPolicy: dismissal)\n"
            "    }\n\n"
            "    private func cleanupOrphanedLocalActivities() {\n"
            "        let orphanIDs = Activity<TurnActivityAttributes>.activities.compactMap { activity -> String? in\n"
            "            guard !activity.attributes.isBoard, activity.pushToken == nil else { return nil }\n"
            "            return activity.id\n"
            "        }\n"
            "        guard !orphanIDs.isEmpty else { return }\n"
            "        Task {\n"
            "            for id in orphanIDs {\n"
            "                await Self.end(id, with: nil, dismissal: .immediate, localMode: true)\n"
            "            }\n"
            "        }\n"
            "    }\n\n"
            "    @concurrent nonisolated private static func update(_ id: String, to state: TurnActivityState, localMode: Bool = false) async {\n"
            "        await activity(id)?.update(.init(state: .init(state, token: localMode ? nil : token), staleDate: localMode ? .now.addingTimeInterval(900) : nil))\n"
            "    }",
        ),
    ]

    widget_patches = [
        (
            "        #if DEBUG\n"
            '        let scheme = "hermesapp-dev"\n'
            "        #else\n"
            '        let scheme = "hermesapp"\n'
            "        #endif",
            "        #if DEBUG\n"
            '        let scheme = "hermesapp-dev"\n'
            "        #else\n"
            '        let scheme = "hermesnext"\n'
            "        #endif",
        ),
        (
            "            let gateway = attributes.gatewayName.isEmpty ? state.gateway : attributes.gatewayName",
            "            let gateway = state.gateway ?? (attributes.gatewayName.isEmpty ? nil : attributes.gatewayName)",
        ),
        (
            "        case .working:\n"
            "            if let started = state.startedAt {\n"
            "                Text(timerInterval: started...Date.distantFuture, countsDown: false)\n"
            "                    .font(.subheadline.monospacedDigit().weight(.semibold))\n"
            "                    .foregroundStyle(.white)\n"
            "                    .multilineTextAlignment(.trailing)\n"
            "                    .frame(maxWidth: 52, alignment: .trailing)\n"
            "            }",
            "        case .working:\n"
            "            if let progress = state.progress, progress.total > 1 {\n"
            '                Text("\\(progress.done)/\\(progress.total)")\n'
            "                    .font(.subheadline.monospacedDigit().weight(.semibold))\n"
            "                    .foregroundStyle(.white)\n"
            "                    .lineLimit(1)\n"
            "                    .minimumScaleFactor(0.75)\n"
            "                    .multilineTextAlignment(.trailing)\n"
            "                    .fixedSize(horizontal: expanded, vertical: false)\n"
            "                    .frame(minWidth: expanded ? 48 : nil, maxWidth: expanded ? 68 : 52, alignment: .trailing)\n"
            "            } else if let started = state.startedAt {\n"
            "                Text(timerInterval: started...Date.distantFuture, countsDown: false)\n"
            "                    .font(.subheadline.monospacedDigit().weight(.semibold))\n"
            "                    .foregroundStyle(.white)\n"
            "                    .lineLimit(1)\n"
            "                    .minimumScaleFactor(0.75)\n"
            "                    .multilineTextAlignment(.trailing)\n"
            "                    .frame(minWidth: expanded ? 48 : nil, maxWidth: expanded ? 68 : 52, alignment: .trailing)\n"
            "            }",
        ),
    ]

    activity_model_expected = "            if let local, let token, let expected, token == expected { return local }"
    activity_model_replacement = "            if let local, (sealed == nil && token == nil) || (token != nil && token == expected) { return local }"
    # Upstream NoticeGateway.resolve natively resolves raw workspace UUIDs (UUID(uuidString: id)).
    push_center_expected = "        return NoticeGateway.resolve("

    roster_patches = [
        (
            "    private var isAwayOnPhone: Bool {\n"
            "        #if os(iOS)\n"
            "        isInBackground\n"
            "        #else\n"
            "        false\n"
            "        #endif\n"
            "    }",
            "    private var isAwayOnPhone: Bool {\n"
            "        #if os(iOS)\n"
            "        isInBackground && !HermesNextLocationKeepAlive.shared.isKeepingAlive\n"
            "        #else\n"
            "        false\n"
            "        #endif\n"
            "    }",
        ),
        (
            "    #if os(iOS)\n"
            "    /// The app's time in the background, spent keeping the socket open (`didEnterBackground`).\n"
            "    @ObservationIgnored private let backgroundHold = BackgroundActivity()\n"
            "    #endif",
            "    #if os(iOS)\n"
            "    /// The app's time in the background, spent keeping the socket open (`didEnterBackground`).\n"
            "    @ObservationIgnored private let backgroundHold = BackgroundActivity()\n"
            "    @ObservationIgnored private var hermesNextKeepAliveObserver: (any NSObjectProtocol)?\n"
            "    #endif",
        ),
        (
            "        #endif\n"
            "        // A photo memory pressure dropped is fetched again when a face next asks for it.",
            "        #endif\n"
            "        #if os(iOS)\n"
            "        hermesNextKeepAliveObserver = NotificationCenter.default.addObserver(\n"
            "            forName: .hermesNextLocationKeepAliveDidEnd, object: nil, queue: .main\n"
            "        ) { [weak self] _ in\n"
            "            MainActor.assumeIsolated {\n"
            "                self?.hermesNextKeepAliveEnded()\n"
            "            }\n"
            "        }\n"
            "        #endif\n"
            "        // A photo memory pressure dropped is fetched again when a face next asks for it.",
        ),
        (
            "        #if os(macOS)\n"
            "        if let activationObserver { NotificationCenter.default.removeObserver(activationObserver) }\n"
            "        activationObserver = nil\n"
            "        #endif",
            "        #if os(macOS)\n"
            "        if let activationObserver { NotificationCenter.default.removeObserver(activationObserver) }\n"
            "        activationObserver = nil\n"
            "        #endif\n"
            "        #if os(iOS)\n"
            "        if let hermesNextKeepAliveObserver { NotificationCenter.default.removeObserver(hermesNextKeepAliveObserver) }\n"
            "        hermesNextKeepAliveObserver = nil\n"
            "        #endif",
        ),
        (
            "    private func backgroundTimeRanOut() {\n"
            "        guard isInBackground, !isTornDown, socket != nil else { return }\n"
            '        ConnectionLog.logger.notice("bots: background time is up")\n'
            "        pause()\n"
            "    }",
            "    private func backgroundTimeRanOut() {\n"
            "        guard isInBackground, !isTornDown, socket != nil else { return }\n"
            "        if HermesNextLocationKeepAlive.shared.isKeepingAlive {\n"
            '            ConnectionLog.logger.notice("bots: background time is up, keeping socket alive via location keep-alive")\n'
            "            return\n"
            "        }\n"
            '        ConnectionLog.logger.notice("bots: background time is up")\n'
            "        pause()\n"
            "    }\n\n"
            "    private func hermesNextKeepAliveEnded() {\n"
            "        guard isInBackground, !isTornDown, socket != nil else { return }\n"
            '        ConnectionLog.logger.notice("bots: location keep-alive ended in background; pausing socket")\n'
            "        pause()\n"
            "        backgroundHold.end()\n"
            "    }",
        ),
        (
            "        if isInBackground, state.isOnline, !isTornDown, !Self.needsThePerson(error ?? GatewaySocket.Failure.notConnected, link: link) {",
            "        if isInBackground, !HermesNextLocationKeepAlive.shared.isKeepingAlive, state.isOnline, !isTornDown, !Self.needsThePerson(error ?? GatewaySocket.Failure.notConnected, link: link) {",
        ),
    ]

    c_text = controller_path.read_text()
    w_text = widget_path.read_text()
    m_text = activity_model_path.read_text()
    p_text = push_center_path.read_text()
    r_text = roster_path.read_text()
    if (
        any(c_text.count(e) != 1 for e, _ in controller_patches)
        or any(w_text.count(e) != 1 for e, _ in widget_patches)
        or any(r_text.count(e) != 1 for e, _ in roster_patches)
        or m_text.count(activity_model_expected) != 1
        or p_text.count(push_center_expected) != 1
    ):
        warning("local live activity: anchor changed; keeping upstream")
        return False

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    for e, r in controller_patches:
        c_text = c_text.replace(e, r, 1)
    controller_path.write_text(c_text)
    for e, r in widget_patches:
        w_text = w_text.replace(e, r, 1)
    widget_path.write_text(w_text)
    activity_model_path.write_text(m_text.replace(activity_model_expected, activity_model_replacement, 1))
    # PushCenter.swift already resolves raw workspace UUIDs via NoticeGateway.resolve; no rewrite needed.
    for e, r in roster_patches:
        r_text = r_text.replace(e, r, 1)
    roster_path.write_text(r_text)

    with plist_path.open("rb") as f:
        plist = plistlib.load(f)
    bg_modes = plist.get("UIBackgroundModes")
    if not isinstance(bg_modes, list):
        bg_modes = []
        plist["UIBackgroundModes"] = bg_modes
    if "location" not in bg_modes:
        bg_modes.append("location")
    usage = "Used only on demand (3 km coarse accuracy) when Local Live Activity runs in the background to keep long-running task updates alive; stops automatically once the task finishes."
    plist["NSLocationWhenInUseUsageDescription"] = usage
    plist["NSLocationAlwaysAndWhenInUseUsageDescription"] = usage
    with plist_path.open("wb") as f:
        plistlib.dump(plist, f, sort_keys=False)
    return True
