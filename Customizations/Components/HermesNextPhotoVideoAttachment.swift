import AVFoundation
import CoreTransferable
import Foundation
import HermesKit
import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

/// Disk-backed video loaded from `PhotosPickerItem` so large 4K clips are never read wholly into RAM.
nonisolated struct HermesNextPickedVideo: Transferable, Sendable {
    let url: URL
    let originalName: String

    static var transferRepresentation: some TransferRepresentation {
        FileRepresentation(importedContentType: .movie) { received in
            let originalName = received.file.lastPathComponent
            let ext = received.file.pathExtension.isEmpty ? "mov" : received.file.pathExtension
            let dest = FileManager.default.temporaryDirectory
                .appendingPathComponent("hermes-video-\(UUID().uuidString).\(ext)")
            try FileManager.default.copyItem(at: received.file, to: dest)
            return Self(url: dest, originalName: originalName)
        }
    }
}

/// Video attachment loader & progressive MP4 compressor for the 20 MB `file.attach` ceiling.
nonisolated enum HermesNextVideoAttachment {
    private static let passthroughExtensions: Set<String> = ["mp4", "mov", "m4v"]

    /// Presets tried in descending quality order when a picked video exceeds `maxBytes`.
    /// Avoids `fileLengthLimit` (which truncates duration) so the full clip is preserved.
    private static let compressionPresets: [String] = [
        AVAssetExportPreset960x540,
        AVAssetExportPresetMediumQuality,
        AVAssetExportPresetLowQuality,
    ]

    /// True when a `PhotosPickerItem` represents a video rather than a still photo or Live Photo.
    static func isVideoItem(_ item: PhotosPickerItem) -> Bool {
        let types = item.supportedContentTypes
        return types.contains(where: { $0.conforms(to: .movie) })
            && !types.contains(where: { $0.conforms(to: .image) })
    }

    static func cleanDisplayName(_ raw: String, preferredExtension: String? = nil) -> String {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        let base: String
        if trimmed.isEmpty || trimmed.hasPrefix("hermes-video-") {
            base = "video"
        } else {
            let stem = (trimmed as NSString).deletingPathExtension
            base = stem.isEmpty ? "video" : stem
        }
        let ext: String
        if let preferredExtension, !preferredExtension.isEmpty {
            ext = preferredExtension
        } else {
            let existing = (trimmed as NSString).pathExtension.lowercased()
            ext = existing.isEmpty ? "mp4" : existing
        }
        return "\(base).\(ext)"
    }

    /// Loads a picked video directly when already within `maxBytes` (MP4/MOV), or transcodes it
    /// to an MP4 fitting under `maxBytes` via `AVAssetExportSession`.
    static func prepareFileAttachment(
        from inputURL: URL,
        originalName: String,
        maxBytes: Int = FileAttachment.maximumSize
    ) async throws -> FileAttachment {
        let ext = inputURL.pathExtension.lowercased()
        let directName = cleanDisplayName(originalName, preferredExtension: ext.isEmpty ? "mov" : ext)
        let inputSize = (try? inputURL.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? Int.max

        if inputSize <= maxBytes, passthroughExtensions.contains(ext) {
            let data = try Data(contentsOf: inputURL)
            if data.count <= maxBytes {
                return FileAttachment(name: directName, data: data)
            }
        }

        let mp4Name = cleanDisplayName(originalName, preferredExtension: "mp4")
        let asset = AVURLAsset(url: inputURL)
        var lastError: (any Error)?

        for preset in compressionPresets {
            try Task.checkCancellation()
            guard await AVAssetExportSession.compatibility(
                ofExportPreset: preset,
                with: asset,
                outputFileType: .mp4
            ), let exporter = AVAssetExportSession(asset: asset, presetName: preset) else {
                continue
            }

            let outputURL = FileManager.default.temporaryDirectory
                .appendingPathComponent("hermes-video-out-\(UUID().uuidString).mp4")
            defer { try? FileManager.default.removeItem(at: outputURL) }

            exporter.shouldOptimizeForNetworkUse = true
            do {
                try await exporter.export(to: outputURL, as: .mp4)
            } catch {
                lastError = error
                continue
            }

            let outSize = (try? outputURL.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? Int.max
            if outSize <= maxBytes {
                let data = try Data(contentsOf: outputURL)
                if data.count <= maxBytes {
                    return FileAttachment(name: mp4Name, data: data)
                }
            }
        }

        if let lastError, inputSize <= maxBytes {
            throw FileAttachment.LoadError.unreadable(mp4Name, lastError)
        }
        throw FileAttachment.LoadError.tooLarge(mp4Name)
    }
}

extension ConversationModel {
    /// Handles a photo or video chosen from `PhotosPicker`: photos keep the upstream image path;
    /// videos load via disk-backed `FileRepresentation` and auto-compress under 20 MB if needed.
    func attachPhotoPickerItem(_ item: PhotosPickerItem) async {
        guard HermesNextVideoAttachment.isVideoItem(item) else {
            await attachPicture(try? await item.loadTransferable(type: Data.self))
            return
        }

        guard usesGateway else {
            attachProblems.append(.attachNotText(name: "video.mp4"))
            return
        }

        guard let picked = try? await item.loadTransferable(type: HermesNextPickedVideo.self) else {
            attachProblems.append(.attachPickFailed(nil))
            return
        }
        defer { try? FileManager.default.removeItem(at: picked.url) }

        do {
            let file = try await HermesNextVideoAttachment.prepareFileAttachment(
                from: picked.url,
                originalName: picked.originalName
            )
            files.append(file)
        } catch let error as FileAttachment.LoadError {
            attachProblems.append(error.problem)
        } catch is CancellationError {
            return
        } catch {
            let fallbackName = HermesNextVideoAttachment.cleanDisplayName(picked.originalName)
            attachProblems.append(.attachUnreadable(name: fallbackName, error: error))
        }
    }
}
