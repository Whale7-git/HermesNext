"""Pinned, offline English-to-Simplified-Chinese translation for a public release note."""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

MODEL_URL = 'https://argos-net.com/v1/translate-en_zh-1_9.argosmodel'
MODEL_SHA = '433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab'
ROOT = 'translate-en_zh-1_9/'
FILES = ('sentencepiece.model', 'model/config.json', 'model/model.bin', 'model/shared_vocabulary.json')
CACHE = pathlib.Path(__file__).with_name('release-notes-auto-cache.json')
HAN = re.compile(r'[\u3400-\u9fff]')
PROTECTED = re.compile(r'(\x60+[^\x60\n]+\x60+|(?<=\]\()[^)]+(?=\))|https?://[^\s<>)]+|\b(?:HermesNext|HermesKit|SideStore|LiveContainer|GitHub|iPhone|iPad|iOS|Bark|URLComponents|UI|API|IPA|SDK|VPN|SHA|build[0-9]+|[0-9]+(?:[.,][0-9]+)+)\b)')
PREFIX = re.compile(r'^(\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+|>\s*)?)')

def needs_translation(text):
    # Keep Chinese or bilingual notes supplied by the release author.
    return len(HAN.findall(text)) < 6 and bool(re.search(r'[A-Za-z]{3,}', text))

def translate_lines(text, render):
    output, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(('\x60\x60\x60', '~~~')):
            fenced = not fenced
            output.append(line)
            continue
        if fenced or not line.strip():
            output.append(line)
            continue
        prefix = PREFIX.match(line)[0]
        body = line[len(prefix):]
        parts = PROTECTED.split(body)
        known_heading = {'fixes': '修复', 'bug fixes': '问题修复', 'improvements': '改进',
                         'features': '新功能', "what's new": '更新内容', 'changes': '变更'}
        if prefix.lstrip().startswith('#') and body.strip().lower() in known_heading:
            output.append(prefix + known_heading[body.strip().lower()])
            continue
        if needs_translation(body) and len(parts) > 1:
            names = [(f'[ZZX{i}]', part) for i, part in enumerate(parts[1::2])]
            masked = ''.join(part if i % 2 == 0 else names[i // 2][0] for i, part in enumerate(parts))
            candidate = render(masked)
            if all(candidate.count(marker) == 1 for marker, _ in names):
                for marker, part in names:
                    candidate = candidate.replace(marker, part)
                output.append(prefix + candidate)
                continue
        for i in range(0, len(parts), 2):
            value = parts[i]
            if not needs_translation(value):
                continue
            lead = value[:len(value) - len(value.lstrip())]
            tail = value[len(value.rstrip()):]
            parts[i] = lead + render(value.strip()).strip() + tail
        output.append(prefix + ''.join(parts))
    result = '\n'.join(output)
    if not HAN.search(result):
        raise RuntimeError('Translation did not produce Chinese text')
    return result

def model_translate(path, text):
    import ctranslate2
    import sentencepiece
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(path) as archive:
        directory = pathlib.Path(folder)
        for name in FILES:
            target = directory / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(ROOT + name))
        sp = sentencepiece.SentencePieceProcessor(model_file=str(directory / 'sentencepiece.model'))
        model = ctranslate2.Translator(str(directory / 'model'), device='cpu', inter_threads=1, intra_threads=2)
        def render(line):
            tokens = sp.encode(line, out_type=str)
            if not tokens:
                return line
            decoded = []
            for start in range(0, len(tokens), 200):
                piece = tokens[start:start + 200]
                answer = model.translate_batch([piece], beam_size=3, max_decoding_length=300)[0].hypotheses[0]
                decoded.append(sp.decode(answer).replace('▁', ' ').strip())
            return ''.join(decoded)
        return translate_lines(text, render)

def translate_or_cached(tag, body):
    key = hashlib.sha256(body.encode('utf-8')).hexdigest()
    old = json.loads(CACHE.read_text(encoding='utf-8')) if CACHE.exists() else {}
    if old.get('tag') == tag and old.get('source_sha256') == key and HAN.search(old.get('zh', '')):
        return old['zh']
    env = {k: v for k, v in os.environ.items() if k not in {'GH_TOKEN', 'GITHUB_TOKEN'}}
    env['PIP_DISABLE_PIP_VERSION_CHECK'] = '1'
    with tempfile.TemporaryDirectory() as work:
        root = pathlib.Path(work)
        venv = root / 'venv'
        subprocess.run([sys.executable, '-m', 'venv', str(venv)], check=True, timeout=45, env=env)
        python = venv / 'bin/python'
        subprocess.run([str(python), '-m', 'pip', 'install', '--only-binary=:all:',
                        'ctranslate2==4.6.0', 'sentencepiece==0.2.1'],
                       check=True, timeout=120, env=env)
        path = root / 'en-zh.argosmodel'
        subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                        '--proto', '=https', '--proto-redir', '=https', '--retry', '2',
                        '--max-time', '55', '--max-filesize', str(75 * 1024 * 1024),
                        MODEL_URL, '--output', str(path)], check=True, timeout=85, env=env)
        with path.open('rb') as model:
            if hashlib.file_digest(model, 'sha256').hexdigest() != MODEL_SHA:
                raise RuntimeError('English-to-Chinese model digest mismatch')
        result = subprocess.run([str(python), str(pathlib.Path(__file__).resolve()), str(path)],
                                input=body, text=True, stdout=subprocess.PIPE, check=True,
                                timeout=90, env=env).stdout.strip()
    if not HAN.search(result):
        raise RuntimeError('Translation did not produce Chinese text')
    CACHE.write_text(json.dumps({'tag': tag, 'source_sha256': key, 'zh': result},
                                ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result

if __name__ == '__main__':
    print(model_translate(sys.argv[1], sys.stdin.read()))
