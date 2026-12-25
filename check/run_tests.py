# Tiny stand-in for pytest, so nothing has to be installed on the test machine.
import sys, os, inspect, tempfile, traceback, pathlib
os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.join(os.getcwd(),'tests'))
class MP:
    def __init__(s): s.u=[]
    def setattr(s,o,n,v): s.u.append((o,n,getattr(o,n))); setattr(o,n,v)
    def setenv(s,k,v): s.u.append((None,k,os.environ.get(k))); os.environ[k]=v
    def undo(s):
        for o,n,v in reversed(s.u):
            if o is not None: setattr(o,n,v)
            elif v is None: os.environ.pop(n,None)
            else: os.environ[n]=v
import test_core as t
bad=0; n=0
for name,f in list(vars(t).items()):
    if not name.startswith('test_') or not callable(f): continue
    m=MP(); kw={}
    for a in inspect.signature(f).parameters:
        kw[a]=pathlib.Path(tempfile.mkdtemp()) if a=='tmp_path' else m if a=='monkeypatch' else None
    n+=1
    try: f(**kw)
    except Exception: bad+=1; print('FAILED',name); traceback.print_exc()
    finally: m.undo()
print(n,'tests,',bad,'failed'); sys.exit(1 if bad else 0)
