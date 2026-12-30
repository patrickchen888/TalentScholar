"""Desktop lifecycle via per-profile files. No HTTP management endpoint."""
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import time

def instance(folder):
    try:
        tag=(folder/'active').read_text('ascii')
    except FileNotFoundError:
        return ''
    return tag if re.fullmatch('[0-9a-f]{32}',tag) else ''

def request(folder,stop,timeout):
    tag=instance(folder)
    if not tag:return False
    signal=folder/(('stop-' if stop else 'open-')+tag)
    signal.touch()
    try:
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            if stop and instance(folder)!=tag:return True
            if not stop and not signal.exists():return True
            time.sleep(.08)
        return False
    finally:
        signal.unlink(missing_ok=True)

def start(script,folder,stop=False,flags=()):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if request(folder,stop,12 if stop else 1.8):return 0
    if stop:
        print('No responding background instance. Check whether the app is still stopping or in debug mode.')
        return 1
    tag=secrets.token_hex(16)
    proc=subprocess.Popen([sys.executable,'-B','-X','utf8',str(script),'--background',tag,*flags],
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        if proc.poll() is not None:
            if request(folder,False,2):return 0
            print('Server failed to start. Close the previous version, check port 8765 or run Start.cmd debug.')
            return 1
        if instance(folder)==tag:return 0
        time.sleep(.08)
    print('Startup is taking longer than expected. Check the app before retrying.')
    return 1

class Control:
    def __init__(self,folder,tag,server,show):
        if not re.fullmatch('[0-9a-f]{32}',tag):raise ValueError('Invalid instance')
        self.folder,self.tag,self.server,self.show=folder,tag,server,show
        self.stopping=False
        server.service_actions=self.poll
        temp=folder/('ready-'+tag)
        temp.write_text(tag,'ascii')
        temp.replace(folder/'active')

    def poll(self):
        if self.stopping:return
        if (self.folder/('stop-'+self.tag)).exists():
            self.stopping=True
            threading.Thread(target=self.server.shutdown,daemon=True).start()
            return
        signal=self.folder/('open-'+self.tag)
        if signal.exists():
            try:
                self.show()
                signal.unlink(missing_ok=True)
            except OSError:
                pass

    def close(self):
        if instance(self.folder)==self.tag:(self.folder/'active').unlink(missing_ok=True)
        for name in ('open-','stop-'):(self.folder/(name+self.tag)).unlink(missing_ok=True)
