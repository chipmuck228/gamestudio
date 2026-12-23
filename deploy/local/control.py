import os, sys, fcntl, subprocess, time, socket, threading, json, secrets
from pathlib import Path
import uvicorn
from apps.api.main import build
from packages.storage.local import Store

os.umask(0o077)
if Path(".env").exists():
    for line in Path(".env").read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            key, value = line.split("=", 1)
            if key not in ("PORT", "HOST", "DATA_ROOT", "BLENDER_PATH", "GODOT_PATH","STYLE_PROVIDER","STYLE_TEST","STYLE_API_KEY","STYLE_PAID","STYLE_MODEL","STYLE_PRICING","SCENE_PROVIDER","SCENE_TEST","AI_GEMINI_API_KEY","AI_GEMINI_TEXT_MODEL","AI_GEMINI_VISION_MODEL","AI_GEMINI_IMAGE_MODEL","AI_GEMINI_PROXY","AI_DEEPSEEK_API_KEY","AI_DEEPSEEK_TEXT_MODEL","AI_DEEPSEEK_VISION_MODEL","AI_DEEPSEEK_PROXY","AI_OPENAI_API_KEY","AI_OPENAI_TEXT_MODEL","AI_OPENAI_VISION_MODEL","AI_OPENAI_IMAGE_MODEL","AI_OPENAI_PROXY"):
                sys.exit("Unknown configuration: " + key)
            os.environ.setdefault(key, value)
port = int(os.getenv("PORT", "8766"))
if os.getenv("HOST", "127.0.0.1") != "127.0.0.1" or not 1 <= port <= 65535:
    sys.exit("Invalid loopback configuration")
root = Path(os.getenv("DATA_ROOT", ".local")).expanduser().resolve()
if root.is_relative_to(Path("apps/web").resolve()):
    sys.exit("DATA_ROOT must be outside web files")
root.mkdir(mode=0o700, parents=True, exist_ok=True)
if root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
    sys.exit("DATA_ROOT must be private (0700) and owned by current user")
state = root / "instance.json"
stop = root / "stop"
lock = (root / "lock").open("a")


def locked():
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(lock, fcntl.LOCK_UN)
        return False
    except BlockingIOError:
        return True


def serve():
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))

    def owns_lock():
        return (
            not lock.closed
            and os.fstat(lock.fileno()).st_ino == (root / "lock").stat().st_ino
            if (root / "lock").exists()
            else False
        )

    from packages.pipeline.coordinator import launch
    store = Store(root)
    app = build(store, port, owns_lock)
    launch(store)
    from packages.pipeline import style_jobs
    style_jobs.launch(store)
    from packages.pipeline import scene_jobs
    scene_jobs.launch(store)
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, proxy_headers=False))
    info = dict(pid=os.getpid(), port=port, nonce=secrets.token_hex(16))

    def watch():
        while not server.started:
            time.sleep(0.05)
        temp = root / "instance.tmp"
        temp.write_text(json.dumps(info))
        temp.replace(state)
        while True:
            time.sleep(0.1)
            if stop.exists() and stop.read_text() == info["nonce"]:
                server.should_exit = True
                return

    threading.Thread(target=watch, daemon=True).start()
    try:
        server.run(sockets=[sock])
    finally:
        state.unlink(missing_ok=True)


def active():
    if locked() and state.exists():
        info = json.loads(state.read_text())
        proc = subprocess.run(
            ["ps", "-p", str(info["pid"]), "-o", "uid=,command="],
            capture_output=True,
            text=True,
        )
        parts = proc.stdout.strip().split(maxsplit=1)
        if (
            len(parts) == 2
            and parts[0] == str(os.getuid())
            and parts[1].endswith("-m deploy.local.control serve")
        ):
            return info
    return None


cmd = sys.argv[1]
if cmd == "serve":
    serve()
    sys.exit()
info = active()
if cmd == "stop":
    if info:
        stop.write_text(info["nonce"])
        for _ in range(100):
            if not locked():
                break
            time.sleep(0.1)
    sys.exit("Unverified or busy instance" if locked() else 0)
if info and info["port"] != port:
    sys.exit("Data root already active on another port")
if not info and cmd == "start":
    if locked():
        sys.exit("Coordinator lock busy")
    with (root / "studio.log").open("ab") as log:
        child = subprocess.Popen(
            [sys.executable, "-m", "deploy.local.control", "serve"],
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    for _ in range(100):
        time.sleep(0.1)
        if child.poll() is not None:
            break
        info = active()
        if info and info["pid"] == child.pid:
            break
    if not info or info["pid"] != child.pid:
        sys.exit(f"Startup failed. Check port and migration log {root}/studio.log")
if not info:
    sys.exit("Stopped")
if cmd == "pair":
    from apps.api.pairing import issue

    issue(root)
print(f"Running PID {info['pid']} http://127.0.0.1:{port}")
if (root / "pair.key").exists():
    print("One-time pairing file:", root / "pair.key")
