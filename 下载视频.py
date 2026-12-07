import argparse
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.request


def checksum(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def download(entry, destination):
    relative = Path(entry['path'])
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError('不安全的文件路径：' + entry['path'])
    target = destination / relative
    target.resolve().relative_to(destination.resolve())
    if target.exists():
        if target.stat().st_size == entry['size'] and checksum(target) == entry['sha256']:
            print('已校验，跳过：' + entry['path'], flush=True)
            return
        raise FileExistsError('已存在内容不同的文件，不覆盖：' + str(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + '.downloading')
    digest = hashlib.sha256()
    with temporary.open('xb') as output:
        for part in entry['parts']:
            for attempt in range(3):
                offset = output.tell()
                previous_digest = digest.copy()
                try:
                    count = 0
                    request = urllib.request.Request(part['url'], headers={'User-Agent': 'evidence-download'})
                    with urllib.request.urlopen(request, timeout=180) as response:
                        while True:
                            block = response.read(1024 * 1024)
                            if not block:
                                break
                            output.write(block)
                            digest.update(block)
                            count += len(block)
                    if count != part['size']:
                        raise IOError('分片长度错误：' + part['name'])
                    break
                except (OSError, urllib.error.URLError):
                    output.seek(offset)
                    output.truncate()
                    digest = previous_digest
                    if attempt == 2:
                        raise
                    time.sleep(3 * (attempt + 1))
        if output.tell() != entry['size'] or digest.hexdigest() != entry['sha256']:
            raise IOError('完整文件 SHA-256 校验失败：' + entry['path'])
    temporary.replace(target)
    print('下载并校验成功：' + entry['path'], flush=True)


def main():
    parser = argparse.ArgumentParser(description='下载原始证据视频，合并分片并校验 SHA-256；不覆盖已有文件。')
    parser.add_argument('--destination', type=Path, default=Path('下载的视频'))
    parser.add_argument('--filter', default='', help='仅下载原始路径包含指定文字的视频')
    args = parser.parse_args()
    manifest = json.loads(Path(__file__).with_name('文件清单.json').read_text(encoding='utf-8'))
    for entry in manifest['files']:
        if entry['storage'] == 'release' and args.filter in entry['path']:
            download(entry, args.destination)


if __name__ == '__main__':
    main()
