"""P05 measurements. No worker exit status is an approval or QA verdict."""

import json, math

REQUIRED = {
    "technical": {
        "FILE_SET",
        "COMPONENTS",
        "GEOMETRY",
        "DIMENSIONS",
        "ORIGIN",
        "TRANSFORM",
        "MATERIAL_UV",
        "GLB_ROUNDTRIP",
    },
    "godot": {"GODOT_SMOKE", "COLLISION"},
    "visual": {"VISUAL"},
}


def close(a, b):
    return len(a) == len(b) and all(abs(x - y) < 1e-5 for x, y in zip(a, b))


def reports(target, m, files, spec):
    by_role = {a["role"]: a for a in files}
    evidence = [by_role["stats"]]

    def item(code, ok, value, expected, artifacts=None):
        return dict(
            code=code,
            result="not_applicable" if ok is None else "pass" if ok else "fail",
            severity="advisory" if ok is None else "blocking",
            observed=json.dumps(value, sort_keys=True),
            expected=expected,
            evidence=artifacts or evidence,
        )

    def report(kind, checks, version):
        return dict(
            target=target,
            qa_kind=kind,
            checks=checks,
            tool_version=version,
            summary="blocked"
            if any(x["result"] == "fail" for x in checks)
            else "passed",
        )

    src = m["source_mesh"]
    roles = {"blend", "glb", "preview", "front", "right", "top", "stats"}
    dimensions = spec["dimensions_m"]
    target_size = [dimensions[k] for k in ("width", "depth", "height")]
    tol = dimensions["tolerance_fraction"]
    budget = spec["triangle_budget"]
    center = [(a + b) / 2 for a, b in zip(m["min"], m["max"])]
    origin = [*center[:2], m["min"][2]]
    components = sorted(spec["required_components"])
    finite = all(math.isfinite(x) for x in m["min"] + m["max"])
    mesh = [src, m]
    no_images = m["image_count"] == 0
    checks = [
        item(
            "FILE_SET",
            set(by_role) == roles and all(a["bytes"] > 0 for a in files),
            {k: v["bytes"] for k, v in by_role.items()},
            "Verified bytes, signatures and SHA-256 for " + str(sorted(roles)),
            files,
        ),
        item(
            "COMPONENTS",
            all(x["components"] == components for x in mesh),
            [x["components"] for x in mesh],
            str(components),
        ),
        item(
            "GEOMETRY",
            finite
            and all(
                0 < x["triangles"] <= budget and x["minimum_area"] >= 1e-10
                for x in mesh
            ),
            dict(finite=finite, faces=m["triangles"], min_area=m["minimum_area"]),
            f"finite, 0 < triangles <= {budget}, triangle area >= 1e-10",
        ),
        item(
            "DIMENSIONS",
            all(abs(x - t) <= t * tol + 1e-6 for x, t in zip(m["size"], target_size)),
            m["size"],
            f"XYZ metres {target_size}, tolerance {tol}",
        ),
        item(
            "ORIGIN",
            spec["origin"] == "base_center" and close(origin, [0, 0, 0]),
            origin,
            "base center [0,0,0] ±1e-5 m",
        ),
        item(
            "TRANSFORM",
            all(x["minimum_det"] > 0 and x["right_front"] for x in mesh),
            [[x["minimum_det"], x["right_front"]] for x in mesh],
            "positive determinants and panel at +X/-Y before and after import",
        ),
        item(
            "MATERIAL_UV",
            no_images
            and all(x["materials"] for x in mesh)
            and len(src["materials"]) == len(m["materials"]),
            dict(
                source=src["materials"],
                imported=m["materials"],
                images=m["image_count"],
            ),
            "Nonempty pure-color material slots on every mesh, same material count, no image dependencies",
        ),
        item(
            "UV",
            None if no_images else False,
            m["image_count"],
            "UV not required for untextured P05; textured input unsupported",
        ),
        item(
            "LOD",
            False if spec["lod_required"] else None,
            spec["lod_required"],
            "P05 requires lod_required=false",
        ),
        item(
            "GLB_ROUNDTRIP",
            m["external_buffers"] == 0
            and src["triangles"] == m["triangles"]
            and all(close(src[k], m[k]) for k in ("min", "max")),
            dict(
                source=[src["min"], src["max"], src["triangles"]],
                imported=[m["min"], m["max"], m["triangles"]],
                external=m["external_buffers"],
            ),
            "self-contained, matching clean-import triangles and bounds ±1e-5 m",
            [by_role["glb"], *evidence],
        ),
    ]
    yield "technical", report("technical", checks, m["version"])
    engine = m["godot"]
    runs = engine.get("runs", [])
    size = [m["size"][i] for i in (0, 2, 1)]
    smoke = len(runs) == 2 and all(
        x["right_front"]
        and abs(x["base"]) < 1e-5
        and close(x["center"], [0, size[1] / 2, 0])
        and x["triangles"] == m["triangles"]
        and close(x["size"], size)
        for x in runs
    )
    collision = (
        spec["collision_policy"] == "box"
        and len(runs) == 2
        and all(
            close(x["collision_size"], size)
            and close(x["collision_center"], [0, size[1] / 2, 0])
            for x in runs
        )
    )
    yield (
        "godot",
        report(
            "godot_smoke",
            [
                item(
                    "GODOT_SMOKE",
                    smoke,
                    engine,
                    f"two imports, base=0, +X/+Z panel, {m['triangles']} triangles, XYZ {size}",
                ),
                item(
                    "COLLISION",
                    collision,
                    [[r["collision_size"], r["collision_center"]] for r in runs]
                    or engine,
                    f"two box wrappers size {size}, center [0,{size[1] / 2},0]",
                ),
            ],
            engine.get("version", "unavailable"),
        ),
    )
