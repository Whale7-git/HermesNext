#!/usr/bin/env python3
"""Execute the generated persistence code with filesystem fault injection (Swift + Foundation)."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "App/Model/FollowUps.swift").read_text()
preloaded_src = (ROOT / "Packages/HermesKit/Sources/HermesKit/Storage/PreloadedReads.swift").read_text().replace("import Foundation\n", "")
start = source.index("enum FollowUpQueueStore {")
stop = source.index("// MARK: - Settings", start)
assert "stageWaitingMigration" in source[start:stop], "Run the release overlays first"

stubs = r"""
import Foundation

enum HermesStorage {
    static var supportRoot = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
    static func supportItemToRead(_ path: String, isDirectory: Bool, usable: (URL) -> Bool) -> URL {
        supportRoot.appending(path: path)
    }
}

struct MessageParts: Codable, Equatable { let text: String }
struct ImageAttachment {
    let id = UUID()
    let jpegData: Data
    init?(jpegData: Data) {
        guard !jpegData.isEmpty else { return nil }
        self.jpegData = jpegData
    }
}
struct FileAttachment {
    let id = UUID()
    let name: String
    let data: Data
}
struct UpNextNote {
    let storedKey: String
    init?(storedKey: String?) {
        guard let storedKey else { return nil }
        self.storedKey = storedKey
    }
}
struct QueuedFollowUp {
    var id: UUID
    var text: String
    var parts: MessageParts?
    var skills: [String]
    var images: [ImageAttachment]
    var files: [FileAttachment]
    var isHeld: Bool
    var note: UpNextNote?
}
struct OutboxItem {
    var message: QueuedFollowUp
    var sentAt: Date
    var knownNewestID: Int?
}
struct WaitingChat: Codable {
    var key: String
}
"""
test = r"""
@MainActor
extension FollowUpQueueStore {
    // Test-only barrier: await the actual asynchronous persistence chain before inspecting disk.
    static func drainFixtureWrites() async { await lastWrite?.value }
}

func check(_ condition: @autoclosure () -> Bool, _ detail: String) {
    guard condition() else { fatalError(detail) }
}
func path(_ value: String) -> URL { HermesStorage.supportRoot.appending(path: value) }

@MainActor
func exercise() async throws {
    let fs = FileManager.default
    let id = UUID()
    let message = QueuedFollowUp(id: id, text: "kept", parts: MessageParts(text: "quote"),
        skills: ["test"], images: [ImageAttachment(jpegData: Data([1, 2]))!],
        files: [FileAttachment(name: "test.txt", data: Data([3, 4]))], isHeld: true,
        note: UpNextNote(storedKey: "held"))
    let item = OutboxItem(message: message, sentAt: Date(timeIntervalSince1970: 100), knownNewestID: 45)
    check(FollowUpQueueStore.save([message], key: "old"), "seed queue")
    check(FollowUpQueueStore.saveOutbox([item], key: "old"), "seed outbox")
    await FollowUpQueueStore.drainFixtureWrites()
    check(FollowUpQueueStore.migrationQueue(key: "old")?.first?.id == id, "seed queue committed on disk")
    check(FollowUpQueueStore.migrationOutbox(key: "old")?.first?.knownNewestID == 45, "seed outbox committed on disk")
    let gateway = UUID()
    check(WaitingChatStore.save([WaitingChat(key: "old")], gateway: gateway), "seed waiting index")

    try fs.createDirectory(at: path("Outbox"), withIntermediateDirectories: true)
    try Data([9]).write(to: path("Outbox/new")) // parent path is a file: fails after saving the new queue
    check(!FollowUpQueueStore.stageWaitingMigration([message], outbox: [item], to: "new"),
          "outbox write fault cannot report success")
    check(FollowUpQueueStore.load(key: "new").first?.id == id, "queue copy had committed")
    check(WaitingChatStore.load(gateway: gateway).first?.key == "old", "old key still authoritative")
    check(FollowUpQueueStore.loadOutbox(key: "old").first?.knownNewestID == 45, "old outbox survived")
    try fs.removeItem(at: path("Outbox/new"))

    check(FollowUpQueueStore.stageWaitingMigration([message], outbox: [item], to: "new"),
          "partial migration retry is idempotent")
    check(FollowUpQueueStore.stageWaitingMigration([message], outbox: [item], to: "new"),
          "repeating a completed stage doesn't duplicate")
    check(FollowUpQueueStore.loadOutbox(key: "new").count == 1, "one outbox record after repeat")
    check(WaitingChatStore.load(gateway: gateway).first?.key == "old", "stage alone never commits pointer")
    check(WaitingChatStore.save([WaitingChat(key: "new")], gateway: gateway), "publish destination pointer")
    check(FollowUpQueueStore.save([], key: "old"), "clear old queue after commit")
    check(FollowUpQueueStore.saveOutbox([], key: "old"), "clear old outbox after commit")
    await FollowUpQueueStore.drainFixtureWrites()
    check(FollowUpQueueStore.migrationQueue(key: "old")?.isEmpty == true, "old queue cleared on disk")
    check(FollowUpQueueStore.migrationOutbox(key: "old")?.isEmpty == true, "old outbox cleared on disk")
    check(WaitingChatStore.load(gateway: gateway).first?.key == "new", "restart reads new index")
    check(FollowUpQueueStore.load(key: "new").first?.files.first?.data == Data([3, 4]), "attachments retained")

    var unrelated = message
    unrelated.id = UUID()
    check(!FollowUpQueueStore.stageWaitingMigration([unrelated], outbox: [], to: "new"),
          "migration cannot overwrite unrelated destination")
    let blob = try fs.contentsOfDirectory(at: path("FollowUpQueues/new"), includingPropertiesForKeys: nil)
        .first { $0.pathExtension == "blob" }!
    try fs.removeItem(at: blob)
    check(FollowUpQueueStore.migrationQueue(key: "new") == nil, "missing attachment must not look complete")
}

defer { try? FileManager.default.removeItem(at: HermesStorage.supportRoot) }
try await exercise()
print("Executable Swift storage fault scenarios passed")
"""
with tempfile.TemporaryDirectory(prefix="hn-queue-migration-") as d:
    file = Path(d) / "main.swift"
    # The app uses SWIFT_DEFAULT_ACTOR_ISOLATION = MainActor. Mirror the store\'s
    # isolation explicitly in the standalone fixture, rather than racing its static dictionary.
    store = source[start:stop].replace("enum FollowUpQueueStore {", "@MainActor\nenum FollowUpQueueStore {", 1)
    file.write_text(stubs + "\n" + preloaded_src + "\n" + store + test)
    executable = Path(d) / "queue-migration-test"
    subprocess.run(["swiftc", str(file), "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True)
