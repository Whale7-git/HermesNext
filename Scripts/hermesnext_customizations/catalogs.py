"""Localization catalog merging and ToolDescriptor localization overlays."""
import json
import re

from .common import patch, warning


def _load_reviewed_catalog(source):
    local = json.loads(source.read_text())
    overlay = source.parent / "Localizable.overlay.xcstrings"
    if source.name == "Localizable.xcstrings":
        if overlay.is_file():
            extra = json.loads(overlay.read_text())
            for key, entry in extra.get("strings", {}).items():
                local["strings"][key] = entry
        for extra_json in sorted(source.parent.glob("zh-Hans-*.json")):
            mapping = json.loads(extra_json.read_text())
            for key, value in mapping.items():
                if isinstance(value, str) and value:
                    local["strings"][key] = {
                        "localizations": {
                            "zh-Hans": {
                                "stringUnit": {
                                    "state": "translated",
                                    "value": value,
                                }
                            }
                        }
                    }
    # Draft/unreviewed translations never enter the compiled fork resource.
    for entry in local["strings"].values():
        zh = entry.get("localizations", {}).get("zh-Hans")
        if zh and zh.get("stringUnit", {}).get("state") != "translated":
            del entry["localizations"]["zh-Hans"]
    return local


def _merge_or_write_catalog(local, search_dir, default_target, table_name, root):
    catalogs = sorted(search_dir.rglob(f"{table_name}.xcstrings"))
    legacy = list(search_dir.rglob(f"{table_name}.strings")) + list(search_dir.rglob(f"{table_name}.stringsdict"))
    if legacy or len(catalogs) > 1:
        warning(f"upstream {table_name} layout in {search_dir.relative_to(root)} changed; leaving upstream resources untouched")
        return None
    if catalogs:
        target = catalogs[0]
        original = json.loads(target.read_text())
        if original.get("sourceLanguage") != local.get("sourceLanguage"):
            warning(f"upstream development language in {target.relative_to(root)} changed; keeping upstream catalog")
            return None
        for key, entry in local["strings"].items():
            existing = original["strings"].get(key)
            if existing is None:
                original["strings"][key] = entry
            elif existing.get("shouldTranslate", True):
                incoming = entry.get("localizations", {}).get("zh-Hans")
                if incoming:
                    existing.setdefault("localizations", {}).setdefault("zh-Hans", incoming)
        target.write_text(json.dumps(original, ensure_ascii=False, indent=2) + "\n")
    else:
        target = default_target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(local, ensure_ascii=False, indent=2) + "\n")
    return str(target.relative_to(root))


def apply_catalog(root):
    app = root / "App"
    source = root / "Customizations/Localization/Localizable.xcstrings"
    local = _load_reviewed_catalog(source)
    return _merge_or_write_catalog(local, app, app / "Resources/Localizable.xcstrings", "Localizable", root)


def _extract_module_patterns(module_dir):
    """Collect regex patterns for String(localized:) literals used in a Swift package target."""
    patterns = []
    literal_re = re.compile(r'String\(localized:\s*"((?:[^"\\]|\\.)*)"')
    interp_re = re.compile(r'\\\([^)]*\)')
    for swift_file in sorted(module_dir.rglob("*.swift")):
        text = swift_file.read_text(errors="replace")
        for m in literal_re.finditer(text):
            raw = m.group(1)
            parts = interp_re.split(raw)
            unescaped = [p.replace('\\"', '"').replace('\\n', '\n').replace('\\\\', '\\') for p in parts]
            regex = "^" + r"%(?:\d+\$)?(?:ll|l)?[@dfs]".join(re.escape(p) for p in unescaped) + "$"
            patterns.append(re.compile(regex))
    return patterns


def apply_hermespush_catalog(root):
    """Inject only HermesPush-scoped reviewed strings into HermesPush's Bundle.module resources.

    Scoping to keys actually referenced by HermesPush avoids Xcode 27 GenerateStringSymbols
    case-collision errors from unrelated main-app strings.
    """
    push_dir = root / "Packages/HermesKit/Sources/HermesPush"
    push_res = push_dir / "Resources"
    if not push_res.is_dir():
        warning("HermesPush Resources dir missing; skipping module catalog")
        return None
    source = root / "Customizations/Localization/Localizable.xcstrings"
    local = _load_reviewed_catalog(source)
    patterns = _extract_module_patterns(push_dir)
    scoped_strings = {}
    for key, entry in local["strings"].items():
        if any(pat.match(key) for pat in patterns):
            scoped_strings[key] = entry
    scoped = {
        "sourceLanguage": local["sourceLanguage"],
        "strings": scoped_strings,
        "version": local.get("version", "1.0"),
    }
    return _merge_or_write_catalog(scoped, push_res, push_res / "Localizable.xcstrings", "Localizable", root)


def apply_widgets_catalog(root):
    """Inject Chinese string catalog into Push/Widgets so Dynamic Island and Lock Screen cards localize cleanly."""
    widgets_dir = root / "Push/Widgets"
    if not widgets_dir.is_dir():
        warning("Push/Widgets dir missing; skipping widgets catalog")
        return None
    translations = {
        "Waiting": "等待确认",
        "Needs you": "需要你确认",
        "Done": "已完成",
        "Done · %@": "已完成 · %@",
        "Didn't finish": "未完成",
        "Deny": "拒绝",
        "Allow Once": "允许一次",
        "Step %lld of %lld": "第 %1$lld 步 / 共 %2$lld 步",
        "Working": "处理中",
        "Continuing": "继续执行",
        "Connecting": "连接中",
        "Listening": "聆听中",
        "Speaking": "说话中",
        "Muted": "已静音",
        "On hold": "保持中",
        "Mute": "静音",
        "Unmute": "取消静音",
        "End": "结束",
        "Hermes needs you": "Hermes 需要你处理",
        "Answer Hermes": "回应 Hermes",
        "Allows or denies the command Hermes is waiting on.": "允许或拒绝 Hermes 正在等待确认的命令。",
        "End the Call": "结束通话",
        "Mute or Unmute the Call": "静音或取消静音通话",
        "Starts a call with Hermes or one of your Bots.": "与 Hermes 或你的任意 Bot 发起通话。",
        "Starts a call with Hermes.": "与 Hermes 发起通话。",
        "Talk to Hermes": "与 Hermes 通话",
        "Talk to ${bot}": "与 ${bot} 通话",
        "Chat with %@": "与 %@ 聊天",
        "Bot": "Bot",
        "Chat or talk to a Bot.": "与 Bot 聊天或通话。",
        "No gateway yet": "暂无网关",
        "Chat": "聊天",
        "Talk": "通话",
        "Add Gateway": "添加网关",
        "1 helper running": "1 个助手运行中",
        "%lld helpers running": "%lld 个助手运行中",
        "1 helper": "1 个助手",
        "%lld helpers": "%lld 个助手",
        "Open the card to answer": "打开卡片回复",
        "End call": "结束通话",
        "Talk to Bot": "与 Bot 通话",
        "Send to Bot": "发送给 Bot",
        "Opens Hermes to a Bot with your message ready to send.": "打开 Hermes 并将消息填入指定 Bot 准备发送。",
        "Gateway": "网关",
        "Request": "请求",
        "Allow": "允许",
        "Message": "消息",
    }
    local = {
        "sourceLanguage": "en",
        "version": "1.0",
        "strings": {
            key: {
                "localizations": {
                    "zh-Hans": {
                        "stringUnit": {
                            "state": "translated",
                            "value": value,
                        }
                    }
                }
            }
            for key, value in translations.items()
        },
    }
    return _merge_or_write_catalog(local, widgets_dir, widgets_dir / "Localizable.xcstrings", "Localizable", root)


def apply_notification_content_catalog(root):
    """Inject Chinese string catalog into Push/NotificationContent so rich notification cards localize cleanly."""
    notif_dir = root / "Push/NotificationContent"
    if not notif_dir.is_dir():
        warning("Push/NotificationContent dir missing; skipping notification content catalog")
        return None
    translations = {
        "%@ needs your permission": "%@ 需要你的授权",
        "Run this command?": "要运行这条命令吗？",
        "%@ needs you": "%@ 需要你处理",
        "%lld questions. Answer the first here, or open Hermes for all of them.": "共 %lld 个问题。可在此先回答第一个，或打开 Hermes 查看全部。",
        "Reply answers it on the card, and the card goes back to Ready.": "回复后会更新到卡片上，卡片将回到「就绪」状态。",
        "This question has expired.": "该问题已过期。",
        "Hermes is waiting for your answer.": "Hermes 正在等待你的回复。",
        "Hermes is paused until you answer.": "Hermes 已暂停，等待你回复后继续。",
        "Preview": "预览",
        "Fill your card on %@?": "要在 %@ 上填充你的银行卡吗？",
        "Fill your card?": "要填充你的银行卡吗？",
        "Save this to memory?": "要将此内容保存到记忆吗？",
        "A command needs your OK": "有一条命令需要你确认",
        "%@ on %@": "%1$@（位于 %2$@）",
    }
    local = {
        "sourceLanguage": "en",
        "version": "1.0",
        "strings": {
            key: {
                "localizations": {
                    "zh-Hans": {
                        "stringUnit": {
                            "state": "translated",
                            "value": value,
                        }
                    }
                }
            }
            for key, value in translations.items()
        },
    }
    return _merge_or_write_catalog(local, notif_dir, notif_dir / "Localizable.xcstrings", "Localizable", root)


def apply_share_catalog(root):
    """Inject Chinese string catalog into Share/ so HermesShare.appex localizes cleanly (#128)."""
    share_dir = root / "Share"
    if not share_dir.is_dir():
        warning("Share dir missing; skipping share extension catalog")
        return None
    translations = {
        "Add a note": "添加备注",
        "Connect Hermes first": "请先连接 Hermes",
        "Contact card": "联系人名片",
        "Files go through a gateway. Connect one in Hermes, then share again.": "文件需要通过网关发送。请先在 Hermes 中连接网关，然后再重新分享。",
        "Hermes can’t take contact cards": "Hermes 暂不支持接收联系人名片",
        "Hermes takes files up to %@. Share a smaller copy, or a link to it.": "Hermes 支持最大 %@ 的文件。请分享更小的副本或文件链接。",
        "Hermes takes up to %lld photos in one message. The first %lld go.": "Hermes 单条消息最多支持 %1$lld 张照片，将发送前 %2$lld 张。",
        "More Bots and chats": "更多 Bot 与聊天",
        "No Bot or chat here can read photos": "这里没有支持查看照片的 Bot 或聊天",
        "No Bot or chat here can take files": "这里没有支持接收文件的 Bot 或聊天",
        "No Bots or chats match “%@”": "没有匹配「%@」的 Bot 或聊天",
        "Note, optional": "备注（可选）",
        "Open Hermes": "打开 Hermes",
        "Open Hermes and connect it to your gateway. Then share this again.": "请打开 Hermes 并连接到你的网关，然后再重新分享。",
        "Open in Hermes": "在 Hermes 中打开",
        "Recent chats": "最近聊天",
        "Search Bots and chats": "搜索 Bot 和聊天",
        "Share a link, text, photos or a file up to %@.": "分享链接、文本、照片或最大 %@ 的文件。",
        "Sharing": "分享",
        "Text · %@": "文本 · %@",
        "Text, %@": "文本，%@",
        "The app you shared from didn’t hand it over. Share it again.": "来源应用未能传递该内容，请重新分享。",
        "Their models take text only. Choose a model that reads images in Hermes, then share again.": "它们的模型仅支持文本。请在 Hermes 中切换支持识图的模型后再重新分享。",
        "Too large": "文件过大",
        "Try a different word. New chats start in Hermes.": "请换个关键词试试；新聊天请在 Hermes 中发起。",
        "“%@” couldn’t be read": "无法读取「%@」",
        "Photo": "照片",
        "More": "更多",
        "Back": "返回",
        "Close": "关闭",
        "Clear search": "清除搜索",
    }
    local = {
        "sourceLanguage": "en",
        "version": "1.0",
        "strings": {
            key: {
                "localizations": {
                    "zh-Hans": {
                        "stringUnit": {
                            "state": "translated",
                            "value": value,
                        }
                    }
                }
            }
            for key, value in translations.items()
        },
    }
    return _merge_or_write_catalog(local, share_dir, share_dir / "Localizable.xcstrings", "Localizable", root)


def apply_infoplist_catalog(root):
    """Inject reviewed InfoPlist.xcstrings for iOS system permission prompts."""
    source = root / "Customizations/Localization/InfoPlist.xcstrings"
    if not source.is_file():
        return None
    app = root / "App"
    local = _load_reviewed_catalog(source)
    return _merge_or_write_catalog(local, app, app / "Resources/InfoPlist.xcstrings", "InfoPlist", root)


def apply_tool_descriptor_localization(root):
    """Localize ToolDescriptor activeTitle/doneTitle via Bundle.main so single tool steps appear in Simplified Chinese."""
    expected = (
        "    public init(activeTitle: String, doneTitle: String, symbol: String) {\n"
        "        self.activeTitle = activeTitle\n"
        "        self.doneTitle = doneTitle\n"
        "        self.symbol = symbol\n"
        "    }"
    )
    replacement = (
        "    public init(activeTitle: String, doneTitle: String, symbol: String) {\n"
        "        self.activeTitle = Bundle.main.localizedString(forKey: activeTitle, value: activeTitle, table: nil)\n"
        "        self.doneTitle = Bundle.main.localizedString(forKey: doneTitle, value: doneTitle, table: nil)\n"
        "        self.symbol = symbol\n"
        "    }"
    )
    return patch(root, "Packages/HermesKit/Sources/HermesKit/Transcript/ToolDescriptor.swift", expected, replacement, "tool descriptor localization")
