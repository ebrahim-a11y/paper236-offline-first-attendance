"""Start a real uvicorn subprocess with a fresh SQLite DB per experiment."""
import os, signal, socket, subprocess, sys, tempfile, time
import httpx

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

class Server:
    def __init__(self, workdir=None):
        self.dir = workdir or tempfile.mkdtemp(prefix="paper236_")
        os.makedirs(self.dir, exist_ok=True)
        self.db_path = os.path.join(self.dir, "server.db")
        self.port = free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.proc = None
    def start(self):
        env = {**os.environ, "ATTENDANCE_DB": self.db_path, "PORT": str(self.port),
               "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))}
        # Log to a file, never an unread PIPE: uvicorn access logs would fill
        # the pipe buffer (~64KB, ~900 requests) and deadlock the server.
        self._log = open(os.path.join(self.dir, "server.log"), "w")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "backend.app"], env=env,
            stdout=self._log, stderr=subprocess.STDOUT, text=True,
            start_new_session=True)
        for _ in range(100):
            try:
                if httpx.get(f"{self.base_url}/health", trust_env=False, timeout=2).status_code == 200:
                    return self
            except httpx.HTTPError:
                time.sleep(0.1)
        raise RuntimeError(f"server did not start; see {self.dir}/server.log")
    def stop(self):
        if self.proc:
            try: os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError: pass
            try: self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL); self.proc.wait(timeout=10)
    def __enter__(self): return self.start()
    def __exit__(self, *a): self.stop()
