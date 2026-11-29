"""A reverse-connected mTLS session for a single pinned Windows summary deployment."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import socket
import sqlite3
import ssl
import struct
import threading
import time

from windows_summary import LIMIT, serve_one, wire

ACTIONS=('sync','heartbeat','id')


def context(config,server):
    purpose=ssl.Purpose.CLIENT_AUTH if server else ssl.Purpose.SERVER_AUTH
    ctx=ssl.create_default_context(purpose,cafile=config['ca'])
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.verify_mode=ssl.CERT_REQUIRED
    ctx.load_cert_chain(config['cert'],config['key'])
    return ctx


def read_exact(sock,n):
    data=bytearray()
    while len(data)<n:
        chunk=sock.recv(n-len(data))
        if not chunk:
            raise EOFError('checkpoint session closed')
        data.extend(chunk)
    return bytes(data)


def receive(sock):
    size,=struct.unpack('!I',read_exact(sock,4))
    if not 0<size<=LIMIT:
        raise ValueError('invalid checkpoint frame length')
    return json.loads(read_exact(sock,size))


def send(sock,value):
    data=wire(value)
    if not 0<len(data)<=LIMIT:
        raise ValueError('oversized checkpoint frame')
    sock.sendall(struct.pack('!I',len(data))+data)


class Controller:
    def __init__(self,config):
        self.sock=None
        self.lock=threading.Lock()
        ctx=context(config,False)
        deadline=time.monotonic()+12
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            listener.bind((config['bind'],config['port']))
            listener.listen(4)
            while time.monotonic()<deadline:
                listener.settimeout(max(.01,deadline-time.monotonic()))
                conn,_=listener.accept()
                with closing(conn):
                    conn.settimeout(min(3,max(.01,deadline-time.monotonic())))
                    try:
                        stream=ctx.wrap_socket(conn,server_hostname=config['server_name'])
                    except ssl.SSLError:
                        continue
                    self.sock=stream
                    self.sock.settimeout(12)
                    return
        raise TimeoutError('no authenticated checkpoint worker')

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock=None

    def exchange(self,request):
        with self.lock:
            if self.sock is None:
                raise ConnectionError('checkpoint session unavailable')
            try:
                send(self.sock,request)
                return receive(self.sock)
            except (OSError,EOFError,ValueError) as exc:
                self.close()
                raise ConnectionError('checkpoint response unavailable') from exc


def dial(root,config,target,stop,on_request,after):
    ctx=context(config,True)
    while not stop.is_set():
        try:
            with socket.create_connection(tuple(target),timeout=2) as raw:
                with ctx.wrap_socket(raw,server_side=True) as stream:
                    if sha256(stream.getpeercert(binary_form=True)).hexdigest()!=config['client_sha256']:
                        continue
                    stream.settimeout(90)
                    while not stop.is_set():
                        req=receive(stream)
                        if not isinstance(req,dict) or req.get('action') not in ACTIONS:
                            raise ValueError('unexpected checkpoint action')
                        on_request(req)
                        result=serve_one(root,req)
                        after(req,result)
                        send(stream,result)
        except (OSError,EOFError,ValueError,KeyError,TypeError,sqlite3.Error):
            stop.wait(.15)


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config',type=Path,help='Private TLS config in the Windows summary deployment directory')
    args=parser.parse_args()
    path=args.config.resolve(strict=True)
    cfg=json.loads(path.read_bytes())
    root=path.parent
    for name in ('ca','cert','key'):
        cfg[name]=str(root/cfg[name])
    deployment=json.loads((root/'deployment.json').read_bytes())
    if not deployment.get('standby') or not deployment.get('lease_seconds'):
        parser.error('expected a lease-enabled deployment')
    stop=threading.Event()
    try:
        dial(root,cfg,cfg['controller'],stop,lambda request:None,lambda request,result:None)
    except KeyboardInterrupt:
        stop.set()


if __name__=='__main__':
    main()
