"""Look up a paired, wired iPhone's CoreDevice tunnel, bound by exact UDID."""
from pathlib import Path
import ipaddress, json, os, subprocess as sp, tempfile, sys, socket, socketserver, threading
from lab import P
def environment():
    env=dict(os.environ,DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
    for key in ('CPATH','SDKROOT','LIBRARY_PATH'):env.pop(key,None)
    return env

def wired(expected):
    with tempfile.TemporaryDirectory(dir=P) as tmp:
        f=Path(tmp)/'devices.json'
        sp.run(['/usr/bin/xcrun','devicectl','list','devices','--json-output',str(f)],
               stdout=sp.DEVNULL,stderr=sp.DEVNULL,check=True,env=environment(),timeout=12)
        items=json.loads(f.read_text())['result']['devices']
    matches=[]
    for d in items:
        u=d['hardwareProperties'].get('udid','')
        if u.lower().replace('-','')!=expected:continue
        info=d['connectionProperties']
        if info.get('transportType')!='wired' or info.get('pairingState')!='paired':continue
        if info.get('tunnelState')!='connected' or not info.get('tunnelIPAddress'):continue
        host=ipaddress.ip_address(info['tunnelIPAddress'])
        if host.version==6 and host.is_private and not host.is_loopback and not host.is_unspecified:
            matches.append((u,str(host)))
    if len(matches)!=1:raise RuntimeError('No paired USB tunnel')
    return matches[0]

class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with socket.create_connection((self.server.ip,8100),timeout=4) as phone:
                phone.settimeout(35)
                self.request.settimeout(35)
                def pipe(a,b):
                    try:
                        while True:
                            chunk=a.recv(65536)
                            if not chunk:break
                            b.sendall(chunk)
                    except OSError:pass
                    try:b.shutdown(socket.SHUT_WR)
                    except OSError:pass
                t=threading.Thread(target=pipe,args=(self.request,phone),daemon=True)
                t.start()
                pipe(phone,self.request)
        except OSError:pass

if __name__=='__main__':
    from wda_session import bound,paths
    role=sys.argv[1]
    udid,ip=wired(bound(role))
    if sys.argv[2]!=udid or sys.argv[3]!=ip:raise RuntimeError('Wired tunnel changed')
    class Server(socketserver.ThreadingTCPServer):
        daemon_threads=True
        allow_reuse_address=True
    with Server(('127.0.0.1',paths(role)[0]),Relay) as server:
        server.ip=ip
        server.serve_forever()
