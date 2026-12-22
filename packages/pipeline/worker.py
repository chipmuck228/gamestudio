import json, math, os, signal, struct, subprocess, time, shutil
from pathlib import Path
from .core import require, sha, encode, read, put, artifact, validate, Fault
from .draft import PARTS

SCRIPT = Path("workers/blender/build.py").resolve()
CHECK = SCRIPT.with_name("check.gd")
REGISTRY = dict(
    builder_id="box_builder",
    builder_version="0.1",
    dsl_version="0.1-candidate",
    operations=["box"],
    max_boxes=240,
    export="GLB_Y_UP",
    source=sha(SCRIPT.read_bytes()),
    engine_check=sha(CHECK.read_bytes()),
    bounds_m=5,
)


def check(plan, spec):
    require(
        all(
            plan[k] == REGISTRY[k]
            for k in ("builder_id", "builder_version", "dsl_version")
        )
        and plan["route"] == "procedural"
        and plan["references"] is None
        and plan["external_input"] is None,
        "builder",
    )
    mats = plan["materials"]
    ops = plan["operations"]
    ids = {m["material_id"] for m in mats}
    require(
        len(ids) == len(mats) <= 32
        and all(
            m["alpha_mode"] == "opaque" and not m["base_color_texture"] for m in mats
        ),
        "materials",
    )
    require(
        len({o["op_id"] for o in ops}) == len(ops) <= 240
        and len(ops) * 12 <= spec["triangle_budget"] <= 10000,
        "budget",
    )
    require(
        set(spec["required_components"])
        == {o["component_id"] for o in ops}
        == set(PARTS),
        "components",
    )
    for o in ops:
        require(
            o["op"] == "box"
            and o["material_id"] in ids
            and o["rotation_deg_xyz"] == [0, 0, 0],
            "unsupported_operation",
        )
        require(
            all(math.isfinite(x) and abs(x) <= 5 for x in o["location_m"])
            and all(0.0005 <= x <= 5 for x in o["params"]["size_m"]),
            "bounds",
        )


def tool(name):
    binary = (
        os.getenv(name.upper() + "_PATH")
        or shutil.which(name.lower())
        or "/Applications/" + name + ".app/Contents/MacOS/" + name
    )

    path = Path(binary)
    require(path.is_absolute() and path.name.lower() == name.lower(), "invalid_tool")
    return binary


def execute(argv, root, log, pulse, timeout=90):
    env = {
        "HOME": str(root),
        "PATH": "/usr/bin:/bin",
        "TMPDIR": str(root),
        "LANG": "en_US.UTF-8",
    }
    with log.open("ab") as f:
        p = subprocess.Popen(
            argv,
            env=env,
            cwd=root,
            start_new_session=True,
            stdout=f,
            stderr=f,
            stdin=subprocess.DEVNULL,
        )
        start = time.monotonic()
        try:
            while True:
                pulse(p.pid)
                require(time.monotonic() - start < timeout, "timeout")
                require(
                    sum(
                        x.lstat().st_size for x in root.rglob("*") if not x.is_symlink()
                    )
                    < 128 * 1024**2,
                    "disk_limit",
                )
                try:
                    p.wait(timeout=0.6)
                    break
                except subprocess.TimeoutExpired:
                    pass
            require(p.returncode == 0, "worker_exit")
            require(
                sum(x.lstat().st_size for x in root.rglob("*") if not x.is_symlink())
                < 128 * 1024**2,
                "disk_limit",
            )
        finally:
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait()


def godot(root, glb, pulse, stats):
    exe = tool("Godot")
    if not Path(exe).is_file():
        return {"blocked": "Godot unavailable"}
    runs = []
    for n in range(2):
        temp = root / ("engine" + str(n))
        temp.mkdir()
        put(temp / "asset.glb", glb)
        put(
            temp / "project.godot",
            b'config_version=5\n[application]\nconfig/name="Pilot"\n',
        )
        put(temp / "verify.gd", read(CHECK, REGISTRY["engine_check"]))
        log = temp / "engine.log"
        for args in [["--import"], ["--script", "res://verify.gd"]]:
            execute(
                [exe, "--headless", "--path", str(temp), *args], root, log, pulse, 45
            )
        text = log.read_text()
        require("ERROR:" not in text, "godot_error")
        report = json.loads(
            next(x[6:] for x in text.splitlines() if x.startswith("PILOT "))
        )
        require(
            report["right_front"]
            and report["triangles"] == stats["triangles"]
            and all(
                abs(x - y) < 0.0001
                for x, y in zip(report["size"], [stats["size"][i] for i in [0, 2, 1]])
            ),
            "godot_bounds",
        )
        runs.append(report)
    return dict(version=text.splitlines()[0], runs=runs)


def build(root, plan, spec, pulse, manual=None, job=None):
    check(plan, spec)
    root.mkdir(parents=True)
    out = root / "output"
    out.mkdir()
    log = root / "build.log"
    if job:
        r = job["record"]
        a = r["attempts"][-1]
        require(job["registry"] == REGISTRY, "registry_change")
        execute([tool("Blender"), "--version"], root, root / "version.log", pulse, 10)
        version = read(root / "version.log").decode().splitlines()[0]
        envelope = dict(
            schema_version="0.1",
            job_id=r["job_id"],
            attempt_id=a["attempt_id"],
            fence=a["fence"],
            job_type="build",
            subject_id="P05",
            project_id=r["project_id"],
            input_refs=r["input_refs"],
            input_artifacts=[job["extra"]["artifact_ref"]] if manual else [],
            tool_profile=dict(
                tool_id="blender",
                version=version,
                builder_id=REGISTRY["builder_id"],
                builder_version=REGISTRY["builder_version"],
                fingerprint=sha(encode(REGISTRY)),
            ),
            seed=plan["seed"],
            limits=dict(
                timeout_seconds=90,
                max_output_bytes=64 * 1024**2,
                max_triangles=spec["triangle_budget"],
            ),
            output_rel_dir="output",
        )
        validate(envelope, "worker-policy")
        put(root / "job.json", encode(envelope))
    data = encode(dict(plan=plan, spec=spec))
    put(root / "input.json", data)
    if manual:
        require(manual.startswith(b"BLENDER"), "blend")
        put(root / "manual.blend", manual)
    mode = "manual" if manual else "build"
    for stage in (mode, "roundtrip"):
        read(SCRIPT, REGISTRY["source"])
        read(root / "input.json", sha(data))
        if manual:
            read(root / "manual.blend", sha(manual))
        execute(
            [
                tool("Blender"),
                "--background",
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "--python",
                str(SCRIPT),
                "--",
                stage,
                str(root),
            ],
            root,
            log,
            pulse,
        )
        if stage == "roundtrip":
            read(out / "asset.glb", sha(glb))
        if stage == mode:
            glb = read(out / "asset.glb")
            require(
                glb[:4] == b"glTF"
                and struct.unpack_from("<II", glb, 4) == (2, len(glb)),
                "glb",
            )
            doc = json.loads(glb[20 : 20 + struct.unpack_from("<I", glb, 12)[0]])
            require(
                not doc.get("images") and all("uri" not in b for b in doc["buffers"]),
                "external",
            )
    stats = json.loads(read(out / "roundtrip.json"))
    original = json.loads(read(out / (mode + ".json")))
    dimensions = spec["dimensions_m"]
    size = [b - a for a, b in zip(stats["min"], stats["max"])]
    stats["size"] = size
    require(
        stats["triangles"] == original["triangles"] <= spec["triangle_budget"]
        and set(stats["components"]) == set(PARTS),
        "geometry",
    )
    require(
        all(
            abs(a - b) < 1e-5
            for k in ["min", "max"]
            for a, b in zip(stats[k], original[k])
        ),
        "roundtrip",
    )
    require(
        all(
            abs(x - dimensions[k])
            <= dimensions[k] * dimensions["tolerance_fraction"] + 1e-6
            for x, k in zip(size, ["width", "depth", "height"])
        ),
        "dimensions",
    )
    require(
        abs(stats["min"][2]) < 1e-5
        and all(abs(stats["min"][i] + stats["max"][i]) < 1e-5 for i in [0, 1]),
        "origin",
    )
    try:
        stats["godot"] = godot(root, glb, pulse, stats)
    except (Fault, StopIteration, OSError) as e:
        if isinstance(e, Fault) and e.code == "fenced":
            raise
        stats["godot"] = {"blocked": str(e)[:120]}
    stats["registry"] = REGISTRY
    put(out / "stats.json", encode(stats))
    files = []
    for name, role, mime, magic in [
        ("asset.blend", "blend", "application/octet-stream", b"BLENDER"),
        ("asset.glb", "glb", "model/gltf-binary", b"glTF"),
        ("preview.png", "preview", "image/png", b"\x89PNG"),
        ("stats.json", "stats", "application/json", b"{"),
    ]:
        content = read(out / name)
        require(content.startswith(magic), "file_type")
        if role == "glb":
            require(content == glb, "glb_tamper")
        files.append(artifact(name, content, role, mime))
    for role in ("front", "right", "top"):
        name = role + ".png"
        data = read(out / name)
        require(data.startswith(b"\x89PNG"), "file_type")
        files.append(artifact(name, data, role, "image/png"))
    return stats, files
