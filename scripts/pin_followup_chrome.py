"""Install Google's fixed Chrome-for-Testing build inside this repository.

Redirect only Playwright's chrome-channel executable lookup through an environment
variable. Benchmark src/, flags, tools, prompts and checkers remain byte-identical.
The original dependency file and distribution change are explicitly recorded.
"""
import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import urllib.request
import zipfile

import certifi
import playwright

ROOT=Path(__file__).resolve().parents[1]


def main():
    assert Path.cwd().resolve()==ROOT
    version=json.loads(Path('results/followup_v4/runtime_environment.json').read_text())['chrome']
    target=ROOT/'.runtime/pinned_chrome';target.mkdir(exist_ok=True)
    archive=target/f'chrome-{version}-mac-arm64.zip'
    metadata=target/'download.json'
    url=f'https://storage.googleapis.com/chrome-for-testing-public/{version}/mac-arm64/chrome-mac-arm64.zip'
    if not archive.exists():
        ctx=ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(url,context=ctx,timeout=45) as r, archive.with_suffix('.part').open('wb') as out:
            headers=r.headers
            while chunk:=r.read(1024*1024):out.write(chunk)
        archive.with_suffix('.part').replace(archive)
    if not metadata.exists():
        ctx=ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(urllib.request.Request(url,method='HEAD'),context=ctx,timeout=30) as r:headers=r.headers
        assert archive.stat().st_size==int(headers['Content-Length'])
        md5s=[x.strip()[4:] for value in headers.get_all('x-goog-hash',[]) for x in value.split(',') if x.strip().startswith('md5=')]
        if md5s:assert hashlib.md5(archive.read_bytes()).digest()==base64.b64decode(md5s[0])
        metadata.write_text(json.dumps({'url':url,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
                                      'content_length_verified':True,'google_md5_verified':bool(md5s)},indent=2)+'\n')
    download=json.loads(metadata.read_text())
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==download['sha256']
    destination=target/version
    if not destination.exists():
        with zipfile.ZipFile(archive) as z:
            assert all(not Path(x.filename).is_absolute() and '..' not in Path(x.filename).parts for x in z.infolist())
        destination.mkdir()
        subprocess.run(['ditto','-x','-k',str(archive),str(destination)],check=True)
    executables=list(destination.glob('chrome-mac-arm64/*.app/Contents/MacOS/*'))
    assert len(executables)==1
    executable=executables[0]
    registry=Path(playwright.__file__).parent/'driver/package/lib/coreBundle.js'
    original=target/'coreBundle.original.js'
    before='"darwin": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",'
    after='"darwin": process.env.FOLLOWUP_CHROME_EXECUTABLE || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",'
    content=registry.read_text()
    if after not in content:
        assert content.count(before)==1 and not original.exists()
        original.write_bytes(registry.read_bytes())
        registry.write_text(content.replace(before,after))
    else:assert original.exists() and content==original.read_text().replace(before,after)
    os.environ['FOLLOWUP_CHROME_EXECUTABLE']=str(executable)
    async def smoke():
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            b=await p.chromium.launch(channel='chrome',headless=True)
            assert b.version==version,(b.version,version)
            page=await b.new_page()
            await page.goto('data:text/html,<title>fixed-browser</title><button id="x">ok</button>')
            await page.click('#x');assert await page.title()=='fixed-browser'
            await b.close()
    asyncio.run(smoke())
    receipt={'chrome_version':version,'distribution':'Chrome for Testing, official Google mac-arm64',
             'executable_relative_to_repo':str(executable.relative_to(ROOT)),
             'official_download':download,'executable_sha256':hashlib.sha256(executable.read_bytes()).hexdigest(),
             'playwright_registry_original_sha256':hashlib.sha256(original.read_bytes()).hexdigest(),
             'playwright_registry_patched_sha256':hashlib.sha256(registry.read_bytes()).hexdigest(),
             'registry_change':'Only the chrome-channel macOS executable lookup gets an optional environment override.',
             'scientific_src_changed':False,'global_chrome_installation_changed':False,
             'runtime_caveat':'Initial episodes used installed Google Chrome; resumed episodes use Chrome for Testing at the exact same version. Distribution is a possible timing confound; report a same-distribution paired sensitivity.',
             'version_and_dom_smoke_passed':True}
    Path('reports/followup_v4/browser_pin.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'pinned_version':version,'dom_smoke':True,'global_installation_changed':False}))


if __name__=='__main__':main()
