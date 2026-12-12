#!/usr/bin/env python3
"""Regenerate the HermesNext SideStore feed from the latest public stable release."""
import argparse, hashlib, json, os, pathlib, plistlib, re, shutil, tempfile, urllib.request, zipfile

REPO = 'Whale7-git/HermesNext'
BUNDLE = 'com.whale7.hermesnext'
GITHUB = f'https://github.com/{REPO}'
ICON = f'https://raw.githubusercontent.com/{REPO}/refs/tags/build30/App/Resources/Assets.xcassets/AppIcon.appiconset/AppIcon.png'

def request(url, token=None):
    headers = {'User-Agent': 'HermesNext-SideStore-Source'}
    if token:
        headers.update({'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json'})
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=90)

def load_release():
    with request(f'https://api.github.com/repos/{REPO}/releases/latest', os.getenv('GH_TOKEN')) as response:
        return json.load(response)

def release_notes(release, tag, version):
    body = (release.get('body') or '').replace('\r\n', '\n').replace('\r', '\n')
    body = re.sub(r'<!--.*?-->', '', body, flags=re.DOTALL)
    # The build pipeline appends provenance after the human-facing release notes.
    body = re.split(r'(?m)^[ \t]*source=[a-fA-F0-9]{7,40}[ \t]*$', body, maxsplit=1)[0].strip()
    localized = pathlib.Path(__file__).with_name('release-notes-zh.json')
    overrides = json.loads(localized.read_text(encoding='utf-8')) if localized.exists() else {}
    zh = overrides.get(tag)
    if isinstance(zh, str) and zh.strip():
        body = zh.strip()
    else:
        zh_heading = re.search(r'(?mi)^(#{1,6})\s+(?:简体中文|中文更新说明|zh-CN)\s*$', body)
        if zh_heading:
            rest = body[zh_heading.end():]
            next_heading = re.search(r'(?m)^#{1,' + str(len(zh_heading[1])) + r'}\s+', rest)
            body = (rest[:next_heading.start()] if next_heading else rest).strip()
        boilerplate = 'Tracked upstream product source unchanged. Unsigned; re-signing required.'
        if boilerplate in body:
            body = body.split(boilerplate, 1)[0].strip()
    if len(body) > 3700:
        excerpt = body[:3700]
        last_line = excerpt.rfind('\n')
        if last_line > 2700:
            excerpt = excerpt[:last_line]
        body = excerpt.rstrip() + '\n\n…'
    if not body:
        body = f'HermesNext {version} · {tag}。本次发布没有附更新说明。'
    from translate_notes import needs_translation, translate_or_cached
    if os.getenv('HERMESNEXT_TRANSLATE') == '1' and needs_translation(body):
        body = translate_or_cached(tag, body)
        body += '\n\n（英文发布说明自动翻译，原文见下方链接。）'
    return f'{body}\n\n[GitHub 完整发布说明]({GITHUB}/releases/tag/{tag})'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--release-json', type=pathlib.Path)
    ap.add_argument('--ipa', type=pathlib.Path)
    ap.add_argument('--output', type=pathlib.Path, default=pathlib.Path('source.json'))
    args = ap.parse_args()
    release = json.loads(args.release_json.read_text()) if args.release_json else load_release()
    tag = release['tag_name']
    if release['draft'] or release['prerelease'] or not re.fullmatch(r'build[1-9][0-9]*', tag):
        raise SystemExit(f'Not a public stable HermesNext build: {tag}')
    asset_name = f'HermesNext-{tag}-unsigned.ipa'
    asset = next(a for a in release['assets'] if a['name'] == asset_name and a['state'] == 'uploaded')
    url = f'{GITHUB}/releases/download/{tag}/{asset_name}'
    if asset['browser_download_url'] != url or not re.fullmatch(r'sha256:[a-f0-9]{64}', asset.get('digest') or ''):
        raise SystemExit('Unexpected IPA URL or missing release digest')
    size = asset['size']
    if not 0 < size <= 250 * 1024 * 1024:
        raise SystemExit('Unexpected IPA size')
    prior = json.loads(args.output.read_text()) if args.output.exists() else None
    if prior:
        old_app = prior['apps'][0]
        if old_app['bundleIdentifier'] != BUNDLE:
            raise SystemExit('Existing source bundle identifier changed')
        old = old_app['versions'][0]
        if int(old['buildVersion']) > int(tag[5:]):
            raise SystemExit(f'Refusing to roll back {old["buildVersion"]} to {tag}')
        if old['downloadURL'] == url and old['sha256'] == asset['digest'][7:] and old['size'] == size:
            notes = release_notes(release, tag, old['version'])
            if old.get('localizedDescription') != notes:
                old['localizedDescription'] = notes
                args.output.write_text(json.dumps(prior, ensure_ascii=False, indent=2) + '\n')
                print(f'{tag}: updated release notes without changing the IPA')
            else:
                print(f'{tag}: source already current')
            return
    with tempfile.TemporaryDirectory() as td:
        ipa = args.ipa or pathlib.Path(td) / asset_name
        if not args.ipa:
            with request(url) as response, ipa.open('wb') as fp:
                shutil.copyfileobj(response, fp)
        if ipa.stat().st_size != size:
            raise SystemExit('IPA does not match the release asset size')
        with ipa.open('rb') as fp:
            digest = hashlib.file_digest(fp, 'sha256').hexdigest()
        if 'sha256:' + digest != asset['digest']:
            raise SystemExit('IPA digest mismatch')
        with zipfile.ZipFile(ipa) as z:
            entries = [n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
            if len(entries) != 1:
                raise SystemExit('Expected exactly one application Info.plist')
            info = plistlib.loads(z.read(entries[0]))
    version, build, min_os = (str(info[k]) for k in ['CFBundleShortVersionString', 'CFBundleVersion', 'MinimumOSVersion'])
    if info['CFBundleIdentifier'] != BUNDLE or build != tag[5:] or not re.fullmatch(r'\d+\.\d+\.\d+', version) or not re.fullmatch(r'\d+(\.\d+){0,2}', min_os):
        raise SystemExit('IPA metadata does not match the HermesNext release')
    if prior and tuple(map(int, version.split('.'))) < tuple(map(int, old['version'].split('.'))):
        raise SystemExit('Refusing to roll back the marketing version')
    source = {
        'name': 'HermesNext', 'identifier': 'com.whale7.hermesnext.source', 'iconURL': ICON, 'website': GITHUB,
        'description': 'HermesNext 的公开正式版软件源。',
        'apps': [{
            'name': 'HermesNext', 'bundleIdentifier': BUNDLE, 'developerName': 'Whale7',
            'subtitle': 'HermesNext iOS', 'localizedDescription': 'HermesNext iOS 客户端。通过 SideStore 安装和续签。',
            'iconURL': ICON, 'tintColor': '222222',
            'versions': [{'version': version, 'buildVersion': build, 'date': release['published_at'],
                          'localizedDescription': release_notes(release, tag, version),
                          'downloadURL': url, 'size': size, 'minOSVersion': min_os, 'sha256': digest}]
        }], 'news': []
    }
    args.output.write_text(json.dumps(source, ensure_ascii=False, indent=2) + '\n')
    print(f'HermesNext {version} ({build}) · iOS {min_os}+ · {size} bytes')

if __name__ == '__main__':
    main()
