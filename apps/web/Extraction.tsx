import React, { useEffect, useMemo, useState } from "react";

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
  const [obs, setObs] = useState("待补充观察");
  const [bbox, setBbox] = useState([0.1, 0.1, 0.3, 0.3]);
  const [dims, setDims] = useState([1, 1, 1]);
  const [tris, setTris] = useState(500);
  const [jsonImport, setJsonImport] = useState("");
  const [disposition, setDisposition] = useState("include");
  const [dispositions, setDispositions] = useState<Record<string, string>>({});

  async function load() {
    const r = await fetch(url);
    if (!r.ok) throw Error("读取失败");
    set(await r.json());
  }
  useEffect(() => {
    load().catch((e) => error(e.message));
  }, [pid]);

  const scenePayload = useMemo(() => {
    if (!s?.current_scene) return null;
    return s.scene.history.find(
      (x: any) => x.ref.revision_id === s.current_scene.revision_id,
    )?.record.payload;
  }, [s]);
  const imageUrl = scenePayload
    ? "/api/v1/projects/" + pid + "/scenes/artifacts/" + scenePayload.image.sha256 + "/content"
    : null;
  const specs = useMemo(
    () =>
      (s?.history || []).filter(
        (x: any) =>
          x.ref.kind === "asset_spec" &&
          s.heads[x.ref.entity_id]?.revision_id === x.ref.revision_id &&
          (!s.current_scene || x.record.payload.scene?.revision_id === s.current_scene.revision_id),
      ),
    [s],
  );
  const manifests = useMemo(
    () =>
      (s?.history || []).filter(
        (x: any) =>
          x.ref.kind === "asset_manifest" &&
          s.heads[x.ref.entity_id]?.revision_id === x.ref.revision_id &&
          (!s.current_scene || x.record.payload.scene?.revision_id === s.current_scene.revision_id),
      ),
    [s],
  );
  useEffect(() => {
    if (!manifests.length) return;
    const latest = manifests[manifests.length - 1].record.payload;
    setDispositions(
      Object.fromEntries(
        latest.definitions.map((d: any) => [d.spec.entity_id, d.disposition]),
      ),
    );
  }, [manifests]);

  async function send(path: string, body: any, confirm = "") {
    wait(true);
    error("");
    try {
      const r = await fetch(url + "/" + path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          "Idempotency-Key": crypto.randomUUID(),
          "X-Confirm": confirm,
        },
        body: JSON.stringify(body),
      });
      const data = await r.json();
      if (!r.ok) throw Error(data?.error?.code || "请求失败");
      await load();
      return data;
    } catch (e) {
      error((e as Error).message);
    } finally {
      wait(false);
    }
  }

  function specPayload(assetId?: string) {
    return {
      asset_id: assetId || "pending",
      name,
      category,
      style: s.current_style,
      scene: s.current_scene,
      regions: [
        {
          image_sha256: scenePayload.image.sha256,
          bbox_xywh_norm: bbox,
          occlusion: "none",
          confidence: "medium",
          observed: obs,
          inferred: [],
        },
      ],
      observations: [obs],
      inferences: [],
      dimensions_m: {
        width: dims[0],
        depth: dims[1],
        height: dims[2],
        tolerance_fraction: 0.1,
        basis: "estimated",
      },
      required_components: ["body"],
      excluded_components: [],
      reference_views: [],
      reference_mode: "not_required",
      build_route: "manual",
      triangle_budget: tris,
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
  }

  async function saveSpec() {
    const ok = await send("records", {
      command: "new_revision",
      payload: {
        kind: "asset_spec",
        entity_id: null,
        base_ref: null,
        input_refs: [],
        expected_row_version: s.version,
        payload: specPayload(),
      },
    });
    if (ok) {
      setName("");
      setObs("待补充观察");
    }
  }

  async function approve(ref: any, kind: string) {
    await send(
      "reviews",
      {
        command: "submit_review",
        payload: {
          target_ref: ref,
          decision: "approve",
          gate: kind,
          reason: "人工确认",
          evidence_refs: [],
          waived_advisory_codes: [],
          expected_row_version: s.version,
        },
      },
      "extraction-production-" + ref.content_sha256,
    );
  }

  async function saveManifest() {
    await send("records", {
      command: "new_revision",
      payload: {
        kind: "asset_manifest",
        entity_id: null,
        base_ref: null,
        input_refs: [],
        expected_row_version: s.version,
        payload: {
          scene: s.current_scene,
          definitions: specs.map((x: any) => ({
            asset_id: x.record.payload.asset_id,
            name: x.record.payload.name,
            category: x.record.payload.category,
            spec: x.ref,
            priority: "P1",
            disposition: dispositions[x.ref.entity_id] || "include",
            variant_of: null,
          })),
          instances: [],
        },
      },
    });
  }

  async function importJson() {
    wait(true);
    error("");
    try {
      const parsed = JSON.parse(jsonImport);
      for (const item of parsed) {
        const page = await (await fetch(url)).json();
        const payload = {
          asset_id: "pending",
          name: item.name || "导入资产",
          category: item.category || "prop",
          style: page.current_style,
          scene: page.current_scene,
          regions: item.regions || [],
          observations: item.observations || ["外部导入"],
          inferences: item.inferences || [],
          dimensions_m: item.dimensions_m || {
            width: 1, depth: 1, height: 1, tolerance_fraction: 0.1, basis: "estimated",
          },
          required_components: item.required_components || ["body"],
          excluded_components: item.excluded_components || [],
          reference_views: item.reference_views || [],
          reference_mode: item.reference_mode || "not_required",
          build_route: item.build_route || "manual",
          triangle_budget: item.triangle_budget || 500,
          texture_max_edge: item.texture_max_edge || 512,
          collision_policy: item.collision_policy || "box",
          lod_required: !!item.lod_required,
          origin: "base_center",
          orientation: "blender_z_up_front_minus_y",
          provenance: item.provenance || [
            {
              source_type: "user", source_label: "外部导入", rights: "owned",
              evidence: [], provider: null, model: null, prompt_sha256: null,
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
              expected_row_version: page.version,
              payload,
            },
          }),
        });
        if (!r.ok) throw Error((await r.json())?.error?.code || "导入失败");
      }
      setJsonImport("");
      await load();
    } catch (e) {
      error("JSON 导入失败：" + (e as Error).message);
    } finally {
      wait(false);
    }
  }

  const promptText = specs
    .map(
      (x: any) =>
        `${x.record.payload.name}：${x.record.payload.category}；观察：${x.record.payload.observations.join("；")}；尺寸：` +
        `${x.record.payload.dimensions_m.width}×${x.record.payload.dimensions_m.depth}×${x.record.payload.dimensions_m.height}m`,
    )
    .join("\n");

  if (!s) return <p>{err || "正在读取资产提取…"}</p>;
  if (!s.current_scene)
    return (
      <div className="stage-empty">
        <h2>资产提取需要先选定有效场景参考图</h2>
        <button onClick={onBackScene}>返回场景参考图</button>
      </div>
    );
  return (
    <div className="direction extraction">
      {err && <p className="error">{err}</p>}
      <div className="extract-grid">
        <div className="scene-image">
          {imageUrl && <img src={imageUrl} alt="当前场景" />}
          <p className="mono">{scenePayload?.image.sha256}</p>
        </div>
        <div className="extract-form">
          <h2>新增资产元素</h2>
          <div className="strip">
            <input aria-label="资产名称" placeholder="资产名称" value={name} onChange={(e) => setName(e.target.value)} />
            <select value={category} onChange={(e) => setCategory(e.target.value)}>
              {["prop", "building", "vegetation", "infrastructure", "vehicle", "ground", "other"].map((c) => <option key={c}>{c}</option>)}
            </select>
            <select value={disposition} onChange={(e) => setDisposition(e.target.value)}>
              <option value="include">include</option>
              <option value="defer">defer</option>
              <option value="exclude">exclude</option>
            </select>
          </div>
          <div className="strip">
            {bbox.map((v, i) => (
              <input
                key={i}
                type="number"
                min={0}
                max={1}
                step={0.01}
                aria-label={"bbox" + i}
                value={v}
                onChange={(e) => setBbox(bbox.map((b, j) => (j === i ? +e.target.value : b)))}
              />
            ))}
          </div>
          <label>观察 <input aria-label="观察" value={obs} onChange={(e) => setObs(e.target.value)} /></label>
          <div className="strip">
            {dims.map((v, i) => (
              <input key={i} type="number" step={0.1} aria-label={"dim" + i} value={v} onChange={(e) => setDims(dims.map((d, j) => (j === i ? +e.target.value : d)))} />
            ))}
            <input type="number" aria-label="三角面" value={tris} onChange={(e) => setTris(+e.target.value)} />
          </div>
          <button className="primary" disabled={busy || !name.trim()} onClick={saveSpec}>保存资产规格</button>
        </div>
      </div>
      <section>
        <h2>资产规格（当前图）</h2>
        {specs.map((x: any) => (
          <div className="job-row" key={x.ref.revision_id}>
            <p>{x.record.payload.name} · {x.record.payload.category} · {s.reviews[x.ref.entity_id]?.decision || "草稿"}</p>
            <select
              value={dispositions[x.ref.entity_id] || "include"}
              onChange={(e) => setDispositions({ ...dispositions, [x.ref.entity_id]: e.target.value })}
            >
              <option value="include">include</option>
              <option value="defer">defer</option>
              <option value="exclude">exclude</option>
            </select>
            <button disabled={busy || s.reviews[x.ref.entity_id]?.decision === "approve"} onClick={() => approve(x.ref, "spec")}>批准规格</button>
          </div>
        ))}
        <button className="primary" disabled={busy || specs.length === 0} onClick={saveManifest}>保存资产清单</button>
        {manifests.map((x: any) => (
          <div className="job-row" key={x.ref.revision_id}>
            <p>清单 {s.reviews[x.ref.entity_id]?.decision || "草稿"}</p>
            <button disabled={busy || s.reviews[x.ref.entity_id]?.decision === "approve"} onClick={() => approve(x.ref, "manifest")}>批准清单</button>
          </div>
        ))}
      </section>
      <section>
        <h2>提取提示词 / 导入</h2>
        <textarea aria-label="JSON 导入" placeholder="外部 AI 提取 JSON" value={jsonImport} onChange={(e) => setJsonImport(e.target.value)} />
        <button disabled={busy} onClick={importJson}>导入并保存</button>
        <pre>{promptText}</pre>
        <button onClick={() => navigator.clipboard?.writeText(promptText)}>复制提取提示词</button>
      </section>
    </div>
  );
}
