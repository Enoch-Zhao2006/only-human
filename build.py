"""Build and verify the Windows x64 directory distribution."""
from pathlib import Path
import hashlib
import importlib.metadata as metadata
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parent
VERSION='0.1.0'
ASSET=f'OnlyHuman-v{VERSION}-Windows-x64.zip'


def bundle_notices(folder):
    target=folder/'licenses'
    target.mkdir()
    python=Path(sys.base_prefix)
    shutil.copy2(python/'LICENSE.txt',target/'Python.txt')
    shutil.copy2(python/'tcl'/'tk8.6'/'license.terms',target/'Tcl-Tk.txt')
    for name in ['qrcode','colorama','psutil','pyinstaller']:
        dist=metadata.distribution(name)
        src=next(f for f in dist.files if f.name.lower() in ('license','license.txt','copying.txt'))
        shutil.copyfile(dist.locate_file(src),target/(name+'-'+dist.version+'.txt'))
    shutil.copy2(ROOT/'THIRD_PARTY.md',folder)
    (folder/'快速开始.txt').write_text((ROOT/'先读我.txt').read_text(encoding='utf8'),encoding='utf-8-sig')


def verify(folder):
    exe=folder/'OnlyHuman.exe'
    if not exe.exists() or not (folder/'快速开始.txt').is_file():
        raise RuntimeError('Missing game files')
    # Run with a system-only search path, from outside the game directory.
    env={k:v for k,v in os.environ.items()
         if k.upper() in ('SYSTEMROOT','WINDIR','TMP','TEMP','USERPROFILE','APPDATA','LOCALAPPDATA',
                          'PROGRAMDATA','SYSTEMDRIVE','PROCESSOR_ARCHITECTURE','COMSPEC')}
    env['PATH']=os.path.join(env['SYSTEMROOT'],'System32')+';'+env['SYSTEMROOT']
    with tempfile.TemporaryDirectory(prefix='OnlyHuman-cwd-') as cwd:
        subprocess.run([str(exe.resolve()),'--self-test'],cwd=cwd,env=env,timeout=60,check=True)


def main():
    if sys.platform!='win32' or sys.maxsize<2**32 or platform.machine().lower() not in ('amd64','x86_64'):
        raise SystemExit('Please use a Windows x64 Python build.')
    if os.getenv('GITHUB_REF_TYPE')=='tag' and os.getenv('GITHUB_REF_NAME')!='v'+VERSION:
        raise SystemExit('Tag and application version do not match.')
    os.chdir(ROOT)
    out=ROOT/'release'
    out.mkdir(exist_ok=True)
    build=ROOT/'build'
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build,prefix='package-') as temp:
        base=Path(temp)
        dest=base/'out'
        args=[sys.executable,'-m','PyInstaller','--noconfirm','--onedir','--windowed',
              '--disable-windowed-traceback','--noupx','--log-level','WARN',
              '--distpath',str(dest),'--workpath',str(base/'obj'),'--specpath',str(base),
              '--name','OnlyHuman','--icon',str(ROOT/'assets'/'OnlyHuman.ico'),
              '--version-file',str(ROOT/'windows-version.txt')]
        for item in ['index.html','style.css','ui.js','animals.js','icon.svg','assets']:
            args.extend(['--add-data',str(ROOT/item)+';'+('assets' if item=='assets' else '.')])
        args.append(str(ROOT/'launcher.py'))
        subprocess.run(args,check=True)
        folder=dest/'OnlyHuman'
        bundle_notices(folder)
        package=base/ASSET
        with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
            for f in sorted(folder.rglob('*')):
                if f.is_file():
                    z.write(f,f.relative_to(dest))
        with tempfile.TemporaryDirectory(prefix='中文 免安装 ') as scratch:
            with zipfile.ZipFile(package) as z:
                if z.testzip() is not None:
                    raise RuntimeError('Corrupt archive')
                z.extractall(scratch)
            verify(Path(scratch)/'OnlyHuman')
        checksum=hashlib.sha256(package.read_bytes()).hexdigest()
        package.replace(out/ASSET)
        (out/'SHA256SUMS.txt').write_text(f'{checksum}  {ASSET}\n',encoding='ascii',newline='\n')
        print('Verified ZIP',ASSET,(out/ASSET).stat().st_size,checksum)


if __name__=='__main__':
    main()
