"""Loopback HTTP transport: concurrent socket handling, serial main-thread model calls."""
from concurrent.futures import Future
from queue import Queue, Empty
from http.server import ThreadingHTTPServer
import threading,time
import kr_web

class SocketServer(ThreadingHTTPServer):
    daemon_threads=True
    block_on_close=False
    def get_request(self):
        sock,addr=super().get_request();sock.settimeout(10);return sock,addr

class MainThreadInference:
    def __init__(self,engine):
        self.engine=engine;self.q=Queue(maxsize=16);self.records=[];self.guard=threading.Lock()
    def note(self,event,**fields):
        with self.guard:
            if len(self.records)<1000:self.records.append(dict(event=event,monotonic=time.monotonic(),**fields))
    def predict(self,mid,x):
        f=Future();self.q.put((mid,x,f),timeout=5);self.note('queued',model=mid)
        return f.result(timeout=120)
    def pump(self,timeout=.1):
        try:mid,x,f=self.q.get(timeout=timeout)
        except Empty:return
        if not f.set_running_or_notify_cancel():return
        self.note('inference_start',model=mid);start=time.monotonic()
        try:
            p=self.engine.predict(mid,x);f.set_result(p);self.note('inference_end',model=mid,seconds=time.monotonic()-start)
        except Exception as e:
            f.set_exception(e);self.note('inference_error',model=mid,error_type=type(e).__name__)
    def snapshot(self):
        with self.guard:return list(self.records)

def server_for(engine,html,thresholds,port=0):
    # Reuse exact reviewed validation/headers/handler. Only replace socket server class.
    proxy=MainThreadInference(engine);old=kr_web.HTTPServer
    try:
        kr_web.HTTPServer=SocketServer
        server=kr_web.create_server(proxy,html,thresholds,port)
    finally:kr_web.HTTPServer=old
    # Record transport stage only, never request body, profiles, or participant data.
    handler=server.RequestHandlerClass
    original_post=handler.do_POST;original_reply=handler.reply
    def post(self):
        proxy.note('post_received',path='predict' if self.path=='/api/kr/predict' else 'other')
        return original_post(self)
    def reply(self,status,data,ctype='application/json; charset=utf-8'):
        proxy.note('response',status=status,path='predict' if self.path=='/api/kr/predict' else 'other')
        return original_reply(self,status,data,ctype)
    handler.do_POST=post;handler.reply=reply
    return server,proxy
