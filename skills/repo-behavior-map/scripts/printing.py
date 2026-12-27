"""Optional local print companions. Never run a command from the analyzed checkout."""
import os
from pathlib import Path
import subprocess
import tempfile

from sources import need


def installed(candidates, root):
    for p in candidates:
        if p.is_absolute() and root not in p.parents and p.is_file() and os.access(p, os.X_OK):
            path = p.resolve()
            if root not in path.parents:
                return p
    return None


def engines():
    for name in ('chrome-headless-shell', 'chromium', 'chromium-browser', 'google-chrome-stable'):
        yield Path('/usr/bin') / name
    for cache in ('Library/Caches/ms-playwright', '.cache/ms-playwright'):
        for host in ('chrome-headless-shell-mac-arm64', 'chrome-headless-shell-mac-x64',
                     'chrome-headless-shell-linux64', 'chrome-linux'):
            yield from sorted((Path.home()/cache).glob(
                'chromium_headless_shell-*/' + host + '/chrome-headless-shell'), reverse=True)
    yield Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    yield Path('/Applications/Chromium.app/Contents/MacOS/Chromium')


def convert(folder, root, mode):
    """Keep machine-specific output outside the reproducible ZIP."""
    if mode == 'off':
        return {}
    engine = installed(engines(), root)
    if not engine:
        need(mode != 'required', '未找到本机可用的无头浏览器，无法生成要求的 PDF')
        return {'print_note': '未找到本机打印引擎，保留可打印 HTML 与矢量图。'}
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        scratch = Path(tmp)
        # Only a static, escaped reader, never the review JSON, scripts or user-supplied HTML.
        body = (folder/'report.html').read_text(encoding='utf-8').split('<div id="technical"', 1)[0]
        (scratch/'print.html').write_text(body + '</body></html>', encoding='utf-8')
        env = {k:v for k,v in os.environ.items() if k in ('HOME','LANG','LC_ALL','TMPDIR','SYSTEMROOT')}
        env['PATH'] = '/usr/bin:/bin:/usr/sbin:/sbin'
        def run(args):
            try:
                result = subprocess.run(args, cwd=tmp, timeout=45, env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return result.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                return False
        pdf = scratch/'report.pdf'
        args = [str(engine), '--headless', '--no-first-run', '--disable-background-networking',
                '--disable-sync', '--disable-extensions', '--disable-component-update', '--disable-javascript',
                '--no-pdf-header-footer', '--user-data-dir='+str(scratch/'profile'),
                '--print-to-pdf='+str(pdf), (scratch/'print.html').as_uri()]
        if not (run(args) and pdf.is_file() and pdf.read_bytes().startswith(b'%PDF-')):
            need(mode != 'required', '本机打印引擎未生成 PDF')
            return {'print_note':'打印不可用，保留可打印 HTML 与矢量图。'}
        result = {'pdf': pdf.name}
        # This is just a first-page thumbnail, not an application screenshot.
        poppler = installed([Path('/usr/bin/pdftoppm'), Path('/opt/homebrew/bin/pdftoppm'),
                             Path('/usr/local/bin/pdftoppm'), Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/bin/pdftoppm'], root)
        png = scratch/'preview.png'
        if (poppler and run([str(poppler),'-singlefile','-scale-to','2100','-png',str(pdf),str(png.with_suffix(''))])
                and png.is_file() and png.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')):
            png.replace(folder/png.name)
            result['preview'] = png.name
        pdf.replace(folder/pdf.name)
        return result
