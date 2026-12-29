"""Only the supervisor which spawned llama-server can stop it."""

import fcntl, json, os, secrets, shutil, socket, subprocess, sys, time, signal
from contextlib import contextmanager
from .config import state, root, settings, active, connect
from .inference import Client

info = state / "server.json"
lock = state / "owner.lock"
stopfile = state / "stop"
heartbeat = state / "activity"


@contextmanager
def locked(path, blocking=False):
    with path.open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield


def running():
    try:
        with locked(lock):
            return False
    except BlockingIOError:
        return True


def free_port():
    with socket.socket() as s:
        s.settimeout(2)
        if s.connect_ex(("127.0.0.1", 8080)) == 0:
            raise RuntimeError("port 8080 occupied. Stop the other service manually.")


def check_auth():
    try:
        Client("invalid", 3).post("/tokenize", {})
    except RuntimeError as exc:
        if str(exc).endswith("HTTP 401"):
            return
        raise
    raise RuntimeError("server did not enforce authentication")


def client(touch=True):
    if not running() or not info.exists():
        raise RuntimeError("managed server unavailable")
    data = json.loads(info.read_text())
    if not data["ready"]:
        raise RuntimeError("model loading")
    check_auth()
    c = Client(data["key"], 3)
    if c.post("/health")["status"] != "ok" or "field-local" not in [
        x["id"] for x in c.post("/v1/models")["data"]
    ]:
        raise RuntimeError("unexpected service")
    if not running() or json.loads(info.read_text()) != data:
        raise RuntimeError("server changed")
    if touch:
        heartbeat.touch()

    def unchanged():
        if not running() or not info.exists() or json.loads(info.read_text()) != data:
            raise RuntimeError("model stopped during request")

    return Client(data["key"], seconds=300, guard=unchanged)


def serve(model, threads):
    os.umask(0o077)
    with locked(lock):
        free_port()
        stopfile.unlink(missing_ok=True)
        info.unlink(missing_ok=True)
        token = secrets.token_hex(32)
        key = state / "api.key"
        key.write_text(token + "\n")
        args = [
            shutil.which("llama-server")
            or "/data/data/com.termux/files/usr/bin/llama-server",
            "--offline",
            "--log-disable",
            "-m",
            str(model),
            "--alias",
            "field-local",
            "--host",
            "127.0.0.1",
            "--port",
            "8080",
            "-c",
            "4096",
            "-np",
            "1",
            "-t",
            str(threads),
            "-ngl",
            "0",
            "--reasoning",
            "off",
            "--api-key-file",
            str(key),
        ]
        idle = settings().idle

        def publish(ready):
            tmp = state / "server.tmp"
            tmp.write_text(json.dumps(dict(key=token, ready=ready, threads=threads)))
            tmp.replace(info)

        def cancel(*_):
            stopfile.touch()

        signal.signal(signal.SIGTERM, cancel)
        heartbeat.touch()
        with subprocess.Popen(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ) as child:
            try:
                publish(False)
                deadline = time.monotonic() + 90
                while child.poll() is None and not stopfile.exists():
                    if time.monotonic() > deadline:
                        raise TimeoutError("model startup")
                    try:
                        if Client(token, 2).post("/health")["status"] == "ok":
                            break
                    except Exception:
                        pass
                    time.sleep(0.4)
                if child.poll() is not None or stopfile.exists():
                    return
                check_auth()
                Client(token, 30).probe()
                heartbeat.touch()
                publish(True)
                while child.poll() is None and not stopfile.exists():
                    if time.time() - heartbeat.stat().st_mtime > max(idle, 310):
                        break
                    time.sleep(0.5)
            finally:
                info.unlink(missing_ok=True)
                key.unlink(missing_ok=True)
                child.terminate()
                try:
                    child.wait(5)
                except subprocess.TimeoutExpired:
                    child.kill()


def stop():
    if running():
        stopfile.touch()
        for _ in range(160):
            if not running():
                return
            time.sleep(0.25)
        raise TimeoutError("stop pending")


def start(path=None, threads=None, explicit=False):
    with locked(state / "startup.lock"):
        if running():
            if path is not None:
                raise RuntimeError("Another model session is active")
            return client()
        free_port()
        cfg = settings()
        if path is None:
            asset = active(connect(), "model")
            if not asset or not asset.verified:
                raise RuntimeError("no verified model")
            path = root / asset.path
        if not (cfg.auto or explicit):
            raise RuntimeError("automatic startup disabled")
        wake = os.environ.get("FIELD_WAKE")
        if wake:
            import re

            if not re.fullmatch("/work/state/wake[.][a-zA-Z0-9]{8}/request", wake):
                raise RuntimeError("invalid startup channel")
            with os.fdopen(os.open(wake, os.O_WRONLY | os.O_NONBLOCK), "w") as pipe:
                print("start", file=pipe)
            observed = False
            try:
                for _ in range(360):
                    if running():
                        observed = True
                        if info.exists() and json.loads(info.read_text())["ready"]:
                            return client()
                    elif observed:
                        raise RuntimeError(
                            "startup failed. Run field model foreground."
                        )
                    time.sleep(0.25)
                raise TimeoutError("cold start")
            except BaseException:
                if observed and running():
                    stopfile.touch()
                raise
        with (state / "startup.log").open("w") as log:
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "field.server",
                    str(path),
                    str(threads or cfg.threads),
                ],
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
            )
        try:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(
                        "startup failed. Check state/startup.log or try foreground."
                    )
                if (
                    running()
                    and info.exists()
                    and json.loads(info.read_text())["ready"]
                ):
                    return client()
                time.sleep(0.25)
            raise TimeoutError("cold start")
        except BaseException:
            proc.terminate()
            raise


if __name__ == "__main__":
    serve(sys.argv[1], int(sys.argv[2]))
