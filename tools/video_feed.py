"""Fetch the two bound WDA JPEG streams over local USB tunnels. Old frames expire."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import socket,threading,subprocess as sp,time
from wda_session import device,bound,R,ready,pid,paths
from wired import wired
from preview import Phone,demand

class Stream:
    def __init__(self,address,resolve=None):
        self.address=address
        self.resolve=resolve
        self.lock=threading.Lock()
        self.socket=None
        self.last=0;self.frame=b'';self.count=0;self.stop=False
        self.thread=threading.Thread(target=self.pump,daemon=True)
        self.thread.start()
    def close(self):
        self.stop=True
        with self.lock:
            if self.socket is not None:
                try:self.socket.shutdown(socket.SHUT_RDWR)
                except OSError:pass
        self.thread.join(timeout=1)
    def read(self):
        with self.lock:
            return (self.count,self.frame) if self.fresh() and not self.stop else None
    def pump(self):
        reconnect=False
        while not self.stop:
            try:
                # A replug can change the CoreDevice tunnel. Never pick another
                # phone by enumeration order, even when just one is available.
                addr=self.resolve() if reconnect and self.resolve else self.address
                reconnect=True
                if self.stop:break
                with socket.create_connection(addr,3) as sock:
                    # WDA may temporarily pause JPEG output while looking up
                    # contacts. Keep the transport while the page signals lag.
                    sock.settimeout(8)
                    with self.lock:
                        if self.stop:break
                        self.socket=sock
                    sock.sendall(b'GET / HTTP/1.0\r\n\r\n')
                    with sock.makefile('rb') as f:
                        while not self.stop:
                            line=f.readline(2048)
                            if not line:break
                            if not line.lower().startswith(b'content-length:'):continue
                            n=int(line.split(b':')[-1])
                            if not 200<n<12000000:break
                            f.readline()
                            buf=f.read(n)
                            if len(buf)!=n or not buf.startswith(b'\xff\xd8'):break
                            with self.lock:
                                self.frame=buf;self.last=time.monotonic();self.count+=1
            except (OSError,ValueError,RuntimeError,sp.SubprocessError):pass
            finally:
                with self.lock:self.socket=None
            time.sleep(.25)
    def fresh(self):return self.last>0 and time.monotonic()-self.last<1.6

@contextmanager
def feeds():
    with ExitStack() as stack:
        streams={}
        for role in 'AB':
            demand(ready(role),'Check WDA for '+role)
            p=Phone(role,True)
            old=p.req('/appium/settings')
            opts={'mjpegServerFramerate':4,'mjpegScalingFactor':45,'mjpegServerScreenshotQuality':50}
            p.req('/appium/settings',{'settings':opts})
            def restore(p=p,old=old):
                try:
                    import json,re
                    result=p.request('/status',full=True)
                    sid=result.get('sessionId')
                    data={'settings':{k:old[k] for k in opts if k in old}}
                    if sid and re.fullmatch('[a-zA-Z0-9-]{8,80}',sid):
                        p.request('/session/'+sid+'/appium/settings',data)
                    else:p.req('/appium/settings',data)
                except Exception:pass
            stack.callback(restore)
            uid=device(role)
            resolve=None
            if not pid(paths(role)[2],'wired.py') and uid in sp.check_output([R/'ios/bin/idevice_id','-l'],text=True).splitlines():
                with socket.socket() as test:
                    test.bind(('127.0.0.1',0))
                    host=test.getsockname()
                proxy=sp.Popen([R/'ios/bin/iproxy','-u',uid,'-s','127.0.0.1',str(host[1])+':9100'],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
                def close(proxy=proxy):
                    proxy.terminate();proxy.wait(timeout=3)
                stack.callback(close)
                time.sleep(.38)
                demand(proxy.poll() is None,'USB relay unavailable')
            else:
                def resolve(role=role,expected=bound(role)):
                    demand(bound(role)==expected,'Phone binding changed')
                    return wired(expected)[1],9100
                host=resolve()
            feed=Stream(host,resolve)
            streams[role]=feed
            stack.callback(feed.close)
        for i in range(60):
            if all(f.fresh() and f.count>2 for f in streams.values()):break
            time.sleep(.15)
        else:raise RuntimeError('No fresh frames from both phones')
        yield streams
