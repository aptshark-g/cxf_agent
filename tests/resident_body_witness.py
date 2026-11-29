"""Bounded synthetic text stream on a distinct mTLS connection, used only by the LAN benchmark."""
from hashlib import sha256
import socket
import time
from resident_checkpoint import context


def stream_body(cfg,route,stop):
    ctx=context(cfg,True)
    body=(b'authorized synthetic agent text\n'*1024)
    while not stop.is_set():
        try:
            with socket.create_connection(tuple(route),timeout=2) as raw, ctx.wrap_socket(raw,server_side=True) as conn:
                if sha256(conn.getpeercert(binary_form=True)).hexdigest()!=cfg['client_sha256']:
                    continue
                conn.settimeout(3)
                if conn.recv(1)!=b'G':
                    continue
                for _ in range(1024):
                    if stop.is_set():break
                    conn.sendall(body)
                    time.sleep(.008)
        except OSError:
            stop.wait(.15)
