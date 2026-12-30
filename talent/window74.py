"""Windows launcher placement for the specific app window opened by Start.cmd."""
import json
import secrets
import subprocess
import threading
import time
from pathlib import Path

def valid(value):
    if not isinstance(value,dict) or type(value.get('maximized')) is not bool:return False
    r=value.get('rect')
    if not isinstance(r,list) or len(r)!=4 or any(type(x)!=int or abs(x)>100000 for x in r):return False
    return 180<=r[2]-r[0]<=32768 and 100<=r[3]-r[1]<=32768

def load(path):
    try:
        value=json.loads(path.read_text(encoding='utf8'))
        if valid(value):return value
    except (OSError,ValueError):pass
    return None

def save(path,value):
    if not valid(value) or load(path)==value:return
    tmp=path.with_name(path.name+'.'+secrets.token_hex(6)+'.tmp')
    try:
        tmp.write_text(json.dumps(value),encoding='utf8')
        tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)

def launch(exe,url,folder):
    token=secrets.token_hex(8)
    path=Path(folder)/'window.json'
    saved=load(path)
    args=[str(exe),'--app='+url+'#ts-window-'+token]
    if not saved or saved['maximized']:args.append('--start-maximized')
    else:
        x,y,r,b=saved['rect']
        args.append(f'--window-size={r-x},{b-y}')
    subprocess.Popen(args)
    threading.Thread(target=watch,args=(token,path,saved),daemon=True,name='app-placement').start()

def watch(token,path,saved):
    import ctypes as c
    import ctypes.wintypes as w
    class Placement(c.Structure):
        _fields_=[('length',w.UINT),('flags',w.UINT),('showCmd',w.UINT),
                  ('ptMinPosition',w.POINT),('ptMaxPosition',w.POINT),('normal',w.RECT)]
    u=c.WinDLL('user32',use_last_error=True)
    callback=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    u.EnumWindows.argtypes=[callback,w.LPARAM]
    u.GetWindowTextW.argtypes=u.GetClassNameW.argtypes=[w.HWND,w.LPWSTR,c.c_int]
    u.GetWindowPlacement.argtypes=u.SetWindowPlacement.argtypes=[w.HWND,c.POINTER(Placement)]
    u.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
    u.IsWindowVisible.argtypes=u.IsIconic.argtypes=[w.HWND]
    def owner(hwnd):
        pid=w.DWORD()
        return (u.GetWindowThreadProcessId(hwnd,c.byref(pid)),pid.value)
    matches=[]
    @callback
    def match(hwnd,_):
        if not u.IsWindowVisible(hwnd):return True
        name=c.create_unicode_buffer(256)
        u.GetClassNameW(hwnd,name,256)
        if name.value!='Chrome_WidgetWin_1':return True
        u.GetWindowTextW(hwnd,name,256)
        if 'TalentScholar · '+token in name.value:
            matches.append(hwnd)
            return False
        return True
    for _ in range(200):
        u.EnumWindows(match,0)
        if matches:break
        time.sleep(.1)
    if not matches:return
    hwnd=matches[0]
    key=owner(hwnd)
    state=Placement()
    state.length=c.sizeof(state)
    if not key[1] or not u.GetWindowPlacement(hwnd,c.byref(state)):return
    if saved:state.normal=w.RECT(*saved['rect'])
    state.flags=0
    state.showCmd=3 if not saved or saved['maximized'] else 1
    if not u.SetWindowPlacement(hwnd,c.byref(state)):return
    last=saved
    while owner(hwnd)==key:
        time.sleep(.35)
        if owner(hwnd)!=key or u.IsIconic(hwnd) or not u.IsWindowVisible(hwnd):continue
        if not u.GetWindowPlacement(hwnd,c.byref(state)):break
        if state.showCmd not in (1,3):continue
        rect=state.normal
        current=dict(maximized=state.showCmd==3,rect=[rect.left,rect.top,rect.right,rect.bottom])
        if current!=last:
            try:save(path,current)
            except OSError:return
            last=current
