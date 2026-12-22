from .core import INPUTS, artifact, require

# Original schematic scene, never used as the rendered asset.
SCENE = b"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400"><path fill="#bddbe5" d="M0 0h640v400H0z"/><path fill="#eccfa5" d="M0 45h640v300H0z"/><path fill="#596572" d="M0 340h640v60H0zM30 100h230v240H30z"/><path fill="#cc2937" d="M400 100h120v240H400z"/><path fill="#edfafe" d="M410 112h100v90H410z"/><path fill="#273343" d="M490 212h20v45h-20zM420 270h80v28h-80z"/></svg>"""
PARTS = ["body", "display", "panel", "slot", "feet"]


def plan():
    colors = dict(
        red="#CC1933",
        trim="#851431",
        ink="#172232",
        ice="#BEEBEB",
        cream="#FFF5D3",
        gold="#FFB22E",
        mint="#10A58F",
        blue="#3571DF",
    )
    ops = []

    def box(c, m, x, y, z, w, d, h):
        ops.append(
            dict(
                op_id="op_" + str(len(ops)),
                op="box",
                component_id=c,
                material_id=m,
                location_m=[x, y, z],
                rotation_deg_xyz=[0, 0, 0],
                params={"size_m": [w, d, h]},
            )
        )

    box("body", "red", 0, 0.025, 0.97, 0.95, 0.70, 1.76)
    box("body", "trim", 0, -0.329, 0.96, 0.89, 0.01, 1.68)
    box("display", "ice", 0, -0.338, 1.395, 0.834, 0.016, 0.73)
    for j in range(3):
        z = 1.07 + j * 0.233
        box("display", "ink", 0, -0.354, z, 0.82, 0.03, 0.054)
        for i in range(7):
            x = (i - 3) * 0.114
            box(
                "display",
                ["red", "mint", "gold", "blue"][(i + j) % 4],
                x,
                -0.356,
                z + 0.105,
                0.076,
                0.026,
                0.139,
            )
            box("display", "cream", x, -0.371, z + 0.11, 0.058, 0.004, 0.034)
            box("display", "cream", x, -0.356, z + 0.18, 0.045, 0.02, 0.01)
            box("display", "gold", x, -0.371, z, 0.051, 0.006, 0.016)
    box("panel", "ink", 0.273, -0.35, 0.812, 0.288, 0.032, 0.342)
    box("panel", "mint", 0.273, -0.37, 0.909, 0.214, 0.01, 0.067)
    for i in range(3):
        box("panel", "gold", 0.195 + i * 0.078, -0.37, 0.79, 0.052, 0.01, 0.052)
    box("panel", "cream", 0.28, -0.37, 0.695, 0.17, 0.01, 0.018)
    box("slot", "ink", 0, -0.35, 0.418, 0.699, 0.035, 0.219)
    box("slot", "trim", 0, -0.37, 0.46, 0.60, 0.01, 0.095)
    for x in [-0.35, 0.35]:
        for y in [-0.25, 0.25]:
            box("feet", "ink", x, y, 0.045, 0.14, 0.13, 0.09)
    return dict(
        dsl_version="0.1-candidate",
        route="procedural",
        builder_id="box_builder",
        builder_version="0.1",
        seed=0,
        materials=[
            dict(
                material_id=m,
                base_color=c,
                roughness=0.47,
                metallic=0.12,
                alpha_mode="opaque",
                base_color_texture=None,
            )
            for m, c in colors.items()
        ],
        operations=ops,
        external_input=None,
        notes="Original box construction",
        references=None,
    )


def defaults():
    return dict(
        name="P05 · 赤潮",
        art_direction="日式街角，饱和红漆与浅青陈列窗",
        dimensions_m=dict(
            width=0.95,
            depth=0.75,
            height=1.85,
            tolerance_fraction=0.01,
            basis="authored",
        ),
        triangle_budget=3000,
        reason="按原创几何尺寸建模，不需要附加视图",
        plan=plan(),
    )


def draft(c, d):
    require(set(d) == set(defaults()) and d["reason"].strip(), "draft")
    require(set(d["plan"]) == set(plan()), "plan_keys")
    previous = c.h.copy()
    art = artifact("street.svg", SCENE, "scene", "image/svg+xml")
    c.blob(art, SCENE)
    provenance = dict(
        source_type="procedural",
        source_label="Original street elevation and box design",
        rights="owned",
        evidence=[art["sha256"]],
        provider=None,
        model=None,
        prompt_sha256=None,
    )
    style = c.add(
        "style_profile",
        dict(
            name="Street",
            art_direction=d["art_direction"],
            negative_constraints=["No logos"],
            palette=["#CC1933", "#BEEBEB"],
            geometry_style="low poly",
            material_style="flat PBR",
            character_heads=None,
            camera=dict(pitch_degrees=0, yaw_degrees=0, projection="orthographic"),
            unit="m",
            target="godot4",
            budgets=[
                dict(
                    category="prop",
                    max_triangles=d["triangle_budget"],
                    max_texture_edge=1024,
                    lod_required=False,
                )
            ],
            reference_images=[],
        ),
        [],
    )
    scene = c.add(
        "scene_reference",
        dict(
            style=style,
            title="Street elevation",
            prompt="Original vending machine beside a storefront",
            negative_prompt="no brands",
            image=art,
            width_px=640,
            height_px=400,
            provenance=provenance,
        ),
        [style],
    )
    region = dict(
        image_sha256=art["sha256"],
        bbox_xywh_norm=[0.625, 0.25, 0.1875, 0.60],
        occlusion="none",
        confidence="high",
        observed="Red cabinet to right of door",
        inferred=["Rear surface"],
    )
    spec = c.add(
        "asset_spec",
        dict(
            asset_id="P05",
            name=d["name"],
            category="prop",
            style=style,
            scene=scene,
            regions=[region],
            observations=[region["observed"]],
            inferences=[d["reason"]],
            dimensions_m=d["dimensions_m"],
            required_components=PARTS,
            excluded_components=["building"],
            reference_views=[],
            reference_mode="not_required",
            build_route="procedural",
            triangle_budget=d["triangle_budget"],
            texture_max_edge=1024,
            collision_policy="box",
            lod_required=False,
            origin="base_center",
            orientation="blender_z_up_front_minus_y",
            provenance=[provenance],
        ),
        [style, scene],
    )
    manifest = c.add(
        "asset_manifest",
        dict(
            scene=scene,
            definitions=[
                dict(
                    asset_id="P05",
                    name=d["name"],
                    category="prop",
                    spec=spec,
                    priority="P0",
                    disposition="include",
                    variant_of=None,
                )
            ],
            instances=[
                dict(
                    instance_id="P05_01",
                    asset_id="P05",
                    region=region,
                    estimated_transform=None,
                    confidence="high",
                )
            ],
        ),
        [scene, spec],
    )
    c.add(
        "model_plan", dict(d["plan"], style=style, spec=spec), [style, spec, manifest]
    )
    for k in INPUTS:
        if previous.get(k) != c.h[k]:
            for changed in INPUTS[INPUTS.index(k) :] + [
                "asset_revision",
                "release_candidate",
            ]:
                c.s["reviews"].pop(changed, None)
            break
    c.s.update(draft=d)
