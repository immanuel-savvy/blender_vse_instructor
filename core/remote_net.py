import bpy
import json
import threading
import queue
import urllib.request
from typing import Callable, Dict, Optional
try:
    import websocket
except ImportError:
    websocket = None

from .schema import ObjectRecord

class MainThreadDispatcher:
    _q: "queue.Queue[Callable]" = queue.Queue()
    _running = False
    @classmethod
    def post(cls, fn: Callable):
        cls._q.put(fn)
    @classmethod
    def _tick(cls):
        for _ in range(200):
            try:
                cls._q.get_nowait()()
            except queue.Empty:
                break
            except Exception as e:
                print("[RemoteObjects] dispatch error:", e)
        return 0.05 if cls._running else None
    @classmethod
    def start(cls):
        if not cls._running:
            if not bpy.app.timers.is_registered(cls._tick):
                bpy.app.timers.register(cls._tick, persistent=True)
            cls._running = True
    @classmethod
    def stop(cls):
        cls._running = False
        if bpy.app.timers.is_registered(cls._tick):
            bpy.app.timers.unregister(cls._tick)

class HttpApi:
    def __init__(self, base_url: str, token: str):
        self.base, self.token = base_url.rstrip("/"), token
    def get_object(self, object_id: str) -> ObjectRecord:
        req = urllib.request.Request(f"{self.base}/objects/{object_id}",
                    headers={"Authorization": f"Bearer {self.token}"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return ObjectRecord.from_json(json.loads(r.read()))

class ServiceClient:
    status = "disconnected"
    session_id = ""
    _ws = None
    _thread: Optional[threading.Thread] = None
    _stop = threading.Event()
    _url = ""
    _token = ""
    _blender_version = "unknown"
    on_message: Optional[Callable[[dict], None]] = None

    @classmethod
    def connect(cls, ws_url: str, token: str):
        if websocket is None:
            cls.status = "error"
            raise RuntimeError("websocket-client not available")
        cls.disconnect()
        cls._url, cls._token = ws_url, token
        cls._blender_version = bpy.app.version_string
        cls._stop.clear()
        cls._thread = threading.Thread(target=cls._run, daemon=True)
        cls._thread.start()

    @classmethod
    def disconnect(cls):
        cls._stop.set()
        if cls._ws:
            try: cls._ws.close()
            except Exception: pass
        cls.status = "disconnected"

    @classmethod
    def send(cls, msg: dict) -> bool:
        if cls.status != "connected" or not cls._ws:
            return False
        try:
            cls._ws.send(json.dumps(msg))
            return True
        except Exception:
            return False

    @classmethod
    def _run(cls):
        backoff = 1
        while not cls._stop.is_set():
            cls.status = "connecting"
            try:
                cls._ws = websocket.create_connection(
                    cls._url, header=[f"Authorization: Bearer {cls._token}"], timeout=15)
                cls._ws.settimeout(None)
                cls.status, backoff = "connected", 1
                cls.send({"type": "hello", "client": "blender", "version": cls._blender_version})
                from .remote_events import MessageRouter
                MainThreadDispatcher.post(MessageRouter.resubscribe_all)
                while not cls._stop.is_set():
                    raw = cls._ws.recv()
                    if not raw:
                        break
                    msg = json.loads(raw)
                    MainThreadDispatcher.post(lambda m=msg: MessageRouter.dispatch(m))
            except Exception as e:
                cls.status = "error"
                MainThreadDispatcher.post(lambda e=e: print("[RemoteObjects] ws:", e))
            finally:
                if cls._ws:
                    try:
                        cls._ws.close()
                    except Exception:
                        pass
                    cls._ws = None

            if not cls._stop.is_set():
                cls._stop.wait(backoff)
                backoff = min(backoff * 2, 30)
            cls.status = "disconnected"