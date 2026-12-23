import React, { useEffect, useState } from "react";

export function Extraction({
  pid,
  csrf,
  onBackScene,
}: {
  pid: string;
  csrf: string;
  onBackScene?: () => void;
}) {
  const url = "/api/v1/projects/" + pid + "/extraction";
  const [s, set] = useState<any>();
  const [err, error] = useState("");
  const [busy, wait] = useState(false);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("prop");
  async function load() {
    const r = await fetch(url);
    if (!r.ok) throw Error("读取失败");
    set(await r.json());
  }
  useEffect(() => {
    load().catch((e) => error(e.message));
  }, [pid]);
  async function saveSpec() {
    wait(true);
    error("");
    try {
      const scene = s.scene.current;
      const style = s.style.current;
      const payload = {
        asset_id: "a_" + Math.random().toString(36).slice(2, 10),
        name,
        category,
        style,
        scene,
        regions: [],
        observations: ["待补充观察"],
        inferences: [],
        dimensions_m: {
          width: 1,
          depth: 1,
          height: 1,
          tolerance_fraction: 0.1,
          basis: "estimated",
        },
        required_components: ["body"],
        excluded_components: [],
        reference_views: [],
        reference_mode: "not_required",
        build_route: "manual",
        triangle_budget: 500,
        texture_max_edge: 512,
        collision_policy: "box",
        lod_required: false,
        origin: "base_center",
        orientation: "blender_z_up_front_minus_y",
        provenance: [
          {
            source_type: "user",
            source_label: "手工提取",
            rights: "owned",
            evidence: [],
            provider: null,
            model: null,
            prompt_sha256: null,
          },
        ],
      };
      const r = await fetch(url + "/records", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: JSON.stringify({
          command: "new_revision",
          payload: {
            kind: "asset_spec",
            entity_id: null,
            base_ref: null,
            input_refs: [],
            expected_row_version: s.version,
            payload,
          },
        }),
      });
      if (!r.ok) throw Error((await r.json())?.error?.code || "保存失败");
      await load();
      setName("");
    } catch (e) {
      error((e as Error).message);
    } finally {
      wait(false);
    }
  }
  if (!s) return <p>{err || "正在读取资产提取…"}</p>;
  const specs = s.history.filter((x: any) => x.ref.kind === "asset_spec");
  return (
    <div className="direction extraction">
      {!s.scene.current_valid && (
        <div className="stage-empty">
          <h2>资产提取需要先选定有效场景参考图</h2>
          <button onClick={onBackScene}>返回场景参考图</button>
        </div>
      )}
      {err && <p className="error">{err}</p>}
      <section className="extract-grid">
        <div className="scene-image">
          {s.scene.current && (
            <img
              src={
                "/api/v1/projects/" +
                pid +
                "/scenes/artifacts/" +
                s.history.find(
                  (x: any) => x.ref.revision_id === s.scene.current?.revision_id,
                )?.record.payload.image.sha256 +
                "/content"
              }
              alt="当前场景"
            />
          )}
        </div>
        <div>
          <h2>资产规格</h2>
          <div className="strip">
            <input
              aria-label="资产名称"
              placeholder="资产名称"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              {["prop", "building", "vegetation", "infrastructure", "vehicle", "ground", "other"].map(
                (c) => (
                  <option key={c}>{c}</option>
                ),
              )}
            </select>
            <button className="primary" disabled={busy || !name.trim()} onClick={saveSpec}>
              {busy ? "处理中…" : "保存资产规格"}
            </button>
          </div>
          {specs.map((x: any) => (
            <div className="job-row" key={x.ref.revision_id}>
              <p>
                {x.record.payload.name} · {x.record.payload.category} ·{" "}
                {s.reviews[x.ref.entity_id]?.decision || "草稿"}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
