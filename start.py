"""TalentScholar • local multi-account source launcher."""
import os
import sys
from pathlib import Path
import webbrowser
from talent.window74 import launch

def open_window(url,folder):
    if os.name=='nt' and '--browser' not in sys.argv:
        for program in (r'Google\Chrome\Application\chrome.exe',r'Microsoft\Edge\Application\msedge.exe'):
            for env in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
                base=os.environ.get(env)
                if base and (Path(base)/program).is_file():
                    try:
                        launch(Path(base)/program,url,folder)
                        return
                    except OSError:
                        pass
    webbrowser.open(url)
import certifi
os.environ.setdefault('SSL_CERT_FILE',certifi.where())
from talent.server import Server

def data_folder(parent):
    """Publish a checked snapshot of the previous Windows profile, once."""
    import shutil, sqlite3, tempfile, socket
    from contextlib import closing
    parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    target=parent/'TalentScholar'
    db='accounts-v2.sqlite3'
    spaces='accounts-v2.workspaces'
    if target.exists() and any(target.iterdir()):
        if not (target/db).is_file():
            raise RuntimeError('Nonempty data folder without accounts database. Check '+str(target))
        return target
    # Older installations used a three-character organisation prefix.
    # Refuse ambiguous imports to keep workspaces isolated.
    sources=[p for p in parent.glob('???_TalentScholar') if p.is_dir() and
             not p.is_symlink() and (p/db).is_file()]
    if len(sources)>1:
        raise RuntimeError('Multiple previous profiles found. No data was changed. Check '+str(parent))
    if sources:
        old=sources[0]
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1',8765))==0:
                raise RuntimeError('Stop the previous server before upgrading.')
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            stage=Path(tmp)/target.name
            stage.mkdir(mode=0o700)
            if (old/spaces).exists():
                shutil.copytree(old/spaces,stage/spaces)
            shutil.copy2(old/db,stage/db)
            for suffix in ('-wal','-journal'):
                if (old/(db+suffix)).exists():shutil.copy2(old/(db+suffix),stage/(db+suffix))
            for file in stage.rglob('*.sqlite3'):
                with closing(sqlite3.connect(file)) as conn:
                    if conn.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                        raise RuntimeError('Local database check failed. Original retained.')
                    if file.name==db:
                        users=conn.execute('SELECT uid FROM users').fetchall()
                        if any(not (stage/spaces/(uid+'.sqlite3')).is_file() for uid, in users):
                            raise RuntimeError('Workspaces missing. Check the previous installation.')
            if target.exists():target.rmdir()
            stage.rename(target)
        print('Profile copied. Previous local files retained.')
    target.mkdir(mode=0o700,exist_ok=True)
    return target

def main():
    from talent import desktop91
    os.umask(0o077)
    base=Path.home()/'.local/share'
    if sys.platform=='darwin':base=Path.home()/'Library/Application Support'
    elif os.name=='nt':base=Path(os.environ.get('LOCALAPPDATA',base))
    parent=base/'TalentScholarSource'
    folder=parent/'TalentScholar.control'
    if '--desktop' in sys.argv or '--stop' in sys.argv:
        flags=[s for s in ('--no-browser','--browser') if s in sys.argv]
        return desktop91.start(Path(__file__).resolve(),folder,'--stop' in sys.argv,flags)
    data=data_folder(parent)
    try:
        server=Server(data/'accounts-v2.sqlite3',8765)
    except OSError:
        print('Port 8765 is occupied. Close the previous TalentScholar server or check the port.')
        return 1
    url='http://'+server.host+'/'
    print('TalentScholar v1.0.0-rc.4  |  '+url+'\nKeep this window open. Press Ctrl+C to stop.')
    print('Local data:',data)
    def show():
        if '--no-browser' not in sys.argv:open_window(url,data)
    control=None
    try:
        show()
        if '--background' in sys.argv:
            control=desktop91.Control(folder,sys.argv[sys.argv.index('--background')+1],server,show)
        server.serve_forever(poll_interval=.25)
    except KeyboardInterrupt:
        print('Stopping. Waiting for in-flight requests...')
    finally:
        server.server_close()
        server.app.close()
        if control:control.close()
    return 0

if __name__=='__main__':
    raise SystemExit(main())
