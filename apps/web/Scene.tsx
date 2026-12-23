import React, { useEffect, useRef, useState } from "react";

const blank = () => ({
  style: null,
  title: "",
  prompt: "",
  negative_prompt: "",
  image: null,
  width_px: 0,
  height_px: 0,
  provenance: {
    source_type: "user",
    source_label: "手工上传",
    rights: "owned",
    evidence: [],
    provider: null,
    model: null,
    prompt_sha256: null,
  },
});

export function Scene({
  pid,
  csrf,
  onDirty,
  onBackStyle,
}: {
  pid: string;
  csrf: string;
  onDirty?: (dirty: boolean) => void;
  onBackStyle?: () => void;
}) {
  const url = "/api/v1/projects/" + pid + "/scenes";
  const [s, set] = useState<any>();
  const [d, edit] = useState<any>(blank);
  const [ref, pick] = useState<any>(null);
  const [drafting, setDrafting] = useState(false);
  const [brief, typeBrief] = useState("");
  const [sceneTemplates, setSceneTemplates] = useState<any[]>([]);
  const [reason, note] = useState("");
  const [err, error] = useState("");
  const [busy, wait] = useState(false);
  const gen = useRef(0);
  const booted = useRef(false);
  useEffect(() => {
    fetch("/api/v1/templates/scenes")
      .then((r) => r.json())
      .then(setSceneTemplates)
      .catch(() => {});
  }, []);
  const fileRef = useRef<HTMLInputElement>(null);

  async function load(savedId?: string) {
    const g = ++gen.current;
    const r = await fetch(url);
    if (!r.ok) throw Error("读取失败，请检查会话");
    const data = await r.json();
    if (g !== gen.current) return;
    set(data);
    if (savedId) {
      const item = data.history.find(
        (x: any) => x.ref.revision_id === savedId,
      );
      if (item) open(item, true);
    } else if (!booted.current) {
      booted.current = true;
      if (data.current_valid && data.current) {
        const item = data.history.find(
          (x: any) => x.ref.revision_id === data.current.revision_id,
        );
        if (item) open(item, true);
      }
    }
  }
  function open(x?: any, force = false) {
    if (
      !force &&
      dirty() &&
      !confirm("当前有未保存修改，切换将丢弃这些修改。继续？")
    )
      return;
    pick(x?.ref ?? null);
    edit(x?.record.payload ?? blank());
    setDrafting(x === undefined);
    note("");
  }
  function dirty() {
    if (!ref) return JSON.stringify(d) !== JSON.stringify(blank());
    const original = s.history.find(
      (x: any) => x.ref.revision_id === ref?.revision_id,
    );
    return (
      !!original &&
      JSON.stringify(original.record.payload) !== JSON.stringify(d)
    );
  }
  useEffect(() => {
    load().catch((e) => error(e.message));
  }, []);
  useEffect(() => {
    if (
      busy ||
      !s?.jobs?.some((j: any) => ["queued", "running"].includes(j.record.status))
    )
      return;
    const timer = setTimeout(() => load().catch(() => {}), 1200);
    return () => clearTimeout(timer);
  }, [s, busy]);
  useEffect(() => {
    onDirty?.(dirty());
  }, [d, ref, s]);
  useEffect(() => {
    if (!dirty()) return;
    const h = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [d, ref, s]);
  async function send(path: string, command: string, payload: any, confirmation = "") {
    if (busy) return;
    wait(true);
    error("");
    try {
      const r = await fetch(url + "/" + path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          "Idempotency-Key": crypto.randomUUID(),
          "X-Confirm": confirmation,
        },
        body: JSON.stringify({ command, payload }),
      });
      const parsed = await r.json();
      if (!r.ok) throw Error(parsed?.error?.code || "请求失败");
      await load(parsed.record_ref?.revision_id);
    } catch (e) {
      error((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function upload(file: File) {
    wait(true);
    error("");
    try {
      const data = new Uint8Array(await file.arrayBuffer());
      const r = await fetch(url + "/upload", {
        method: "POST",
        headers: {
          "X-CSRF-Token": csrf,
          "Idempotency-Key": crypto.randomUUID(),
          "X-Artifact-Mime": file.type || "image/png",
          "Content-Type": "application/octet-stream",
        },
        body: data,
      });
      const art = await r.json();
      if (!r.ok) throw Error(art?.error?.code || "上传失败");
      edit({
        ...d,
        image: {
          role: art.role,
          relative_path: art.relative_path,
          sha256: art.sha256,
          bytes: art.bytes,
          mime: art.mime,
        },
        width_px: art.width_px ?? 0,
        height_px: art.height_px ?? 0,
      });
    } catch (e) {
      error((e as Error).message);
    } finally {
      wait(false);
    }
  }
  if (!s) return <p>{err || "正在读取场景…"}</p>;
  const gallery = Object.values(s.scoped_heads || {})
    .map((ref: any) =>
      s.history.find((x: any) => x.ref.revision_id === ref.revision_id),
    )
    .filter(Boolean);
  const style = s.style;
  const styleCurrent = style?.current;
  const styleApproved =
    styleCurrent &&
    style.reviews[styleCurrent.entity_id]?.decision === "approve";
  const showGate = !styleCurrent || !styleApproved;
  const stylePayload = styleCurrent
    ? style.history.find(
        (x: any) => x.ref.revision_id === styleCurrent.revision_id,
      )?.record.payload
    : null;
  const effectiveBrief = brief.trim() || "通用场景参考图";
  const buildPrompt = () => {
    if (!stylePayload) return { positive: "", negative: "" };
    const camera = stylePayload.camera || {};
    return {
      positive:
        `${stylePayload.art_direction || ""}。${effectiveBrief}。` +
        `${camera.projection || "orthographic"} 镜头，俯视 ${camera.pitch_degrees ?? 45}°、` +
        `水平 ${camera.yaw_degrees ?? 0}°。几何：${stylePayload.geometry_style || ""}；` +
        `材质：${stylePayload.material_style || ""}；色板：${(stylePayload.palette || []).join("、")}。`,
      negative: (stylePayload.negative_constraints || []).join("、"),
    };
  };
  const composed = buildPrompt();
  const current = ref;
  const head = current && s.heads[current.entity_id];
  const old = current && head?.revision_id !== current?.revision_id;
  const approved =
    current && !old && s.reviews[current.entity_id]?.decision === "approve";
  const currentItem = current
    ? s.history.find((x: any) => x.ref.revision_id === current.revision_id)
    : null;
  const historyVersions = s.history.filter(
    (x: any) =>
      x.ref.kind === "scene_reference" &&
      x.ref.entity_id === current?.entity_id,
  );
  const decisionOf = (x: any) => {
    let decision = "";
    for (const h of s.history)
      if (
        h.record.payload?.target?.revision_id === x.ref.revision_id &&
        h.record.payload?.decision
      )
        decision = h.record.payload.decision;
    return decision;
  };
  const statusOf = (x: any) => {
    if (!x?.ref) return "草稿";
    if (x.ref.revision_id === s.current?.revision_id && !s.current_valid) {
      return x.invalid_reason === "image" ? "图片失效" : "风格失效";
    }
    const dec = decisionOf(x);
    if (dec === "approve") {
      return x.ref.revision_id === s.current?.revision_id ? "当前生效" : "已批准";
    }
    if (dec === "reject") return "已拒绝";
    if (dec === "request_changes") return "退回修改";
    if (dec === "revoke") return "已撤销批准";
    return s.heads[x.ref.entity_id]?.revision_id !== x.ref.revision_id
      ? "历史版本"
      : "草稿";
  };
  function review(decision: string) {
    send(
      "reviews",
      "submit_review",
      {
        gate: "scene",
        target_ref: current,
        decision,
        reason,
        evidence_refs: [],
        waived_advisory_codes: [],
        expected_row_version: s.version,
      },
      decision === "approve" ? "scene-production-" + current.content_sha256 : "",
    );
  }
  return (
    <div className="direction scene">
      <div className="modebar">
        <b>{s.mode === "synthetic" ? "Synthetic · 合成测试" : "Manual · 手工上传"}</b>
        <span>{s.hint}</span>
      </div>
      {!showGate && stylePayload && (
        <div className="scene-stylebar">
          <div>
            <p className="kicker">当前项目风格</p>
            <h3>{stylePayload.name}</h3>
            <p>{stylePayload.art_direction}</p>
            <p>
              {stylePayload.camera?.projection} · 俯视{" "}
              {stylePayload.camera?.pitch_degrees}° · 水平{" "}
              {stylePayload.camera?.yaw_degrees}°
            </p>
            <div className="mini-swatches">
              {stylePayload.palette.map((c: string) => (
                <i key={c} style={{ background: c }} />
              ))}
            </div>
          </div>
          <button onClick={onBackStyle}>查看风格 / 返回风格建议</button>
        </div>
      )}
      {err && <p className="error">{err}</p>}
      {showGate ? (
        <section className="stage-empty">
          <h2>场景参考图需要先选定美术风格</h2>
          <p>请先回到「风格建议」，创建、批准并选用一个美术风格。</p>
        </section>
      ) : (
        <div className="style-layout">
          <div className="style-list">
            <div className="style-list-head">
              <p className="kicker">统一创作入口</p>
              <input
                aria-label="场景创作简报"
                placeholder="场景补充描述（可选，缺省使用通用场景）"
                value={brief}
                onChange={(e) => typeBrief(e.target.value)}
              />
              {sceneTemplates.length > 0 && (
                <select
                  aria-label="场景模板"
                  defaultValue=""
                  onChange={(e) => {
                    const t = sceneTemplates.find((x) => x.id === e.target.value);
                    if (t)
                      typeBrief(
                        `${t.title}，${t.theme}。元素：${t.elements.join("、")}；` +
                          `${t.composition}；${t.time}；范围：${t.scope}。${t.creative_requirements}`,
                      );
                  }}
                >
                  <option value="">选择场景模板</option>
                  {sceneTemplates.map((t) => (
                    <option key={t.id} value={t.id}>{t.title}</option>
                  ))}
                </select>
              )}
              <button
                className="primary"
                disabled={busy || s.mode !== "synthetic"}
                onClick={() =>
                  send("generate", "generate_scene", {
                    style_ref: styleCurrent,
                    brief: effectiveBrief,
                    source_artifacts: [],
                    prompt_overrides: null,
                  })
                }
              >
                {busy ? "处理中…" : s.mode === "synthetic" ? "生成候选图" : "生成候选图（未开启）"}
              </button>
              <button
                disabled={busy}
                onClick={() => {
                  open();
                  setTimeout(() => fileRef.current?.click(), 0);
                }}
              >
                上传已有参考图
              </button>
              <button disabled={busy} onClick={() => open()}>
                ＋ 新候选（手动）
              </button>
              <details className="prompt-box">
                <summary>继承的提示词（来自当前项目风格）</summary>
                <p>正向：{composed.positive}</p>
                <p>反向：{composed.negative}</p>
                <button
                  type="button"
                  onClick={() =>
                    navigator.clipboard?.writeText(
                      composed.positive + "\n--negative\n" + composed.negative,
                    )
                  }
                >
                  复制提示词
                </button>
              </details>
            </div>
            {gallery.map((x: any) => (
              x.ref && (
              <button
                key={x.ref.revision_id}
                disabled={busy}
                className={
                  "style-chip" + (x.ref.revision_id === ref?.revision_id ? " on" : "")
                }
                onClick={() => open(x)}
              >
                <b>{x.record.payload.title}</b>
                <span className={"tag " + statusOf(x)}>{statusOf(x)}</span>
              </button>
              )
            ))}
          </div>
          <div className="style-editor">
            {current || drafting ? (
              <>
                <div className="editor-head">
                  <h2>{d.title || "未命名场景"}</h2>
                  <span className={"tag " + (current ? statusOf(currentItem) : "草稿")}>
                    {current ? statusOf(currentItem) : "新草稿"}
                  </span>
                </div>
                {current && historyVersions.length > 1 && (
                  <label>
                    历史修订
                    <select
                      value={current.revision_id}
                      onChange={(e) =>
                        open(
                          s.history.find(
                            (x: any) => x.ref.revision_id === e.target.value,
                          ),
                        )
                      }
                    >
                      {historyVersions.map((x: any) => (
                        <option key={x.ref.revision_id} value={x.ref.revision_id}>
                          {x.record.payload.title} · {x.record.created_at}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <fieldset disabled={busy || !!old}>
                  <label>
                    场景标题
                    <input
                      value={d.title}
                      onChange={(e) => edit({ ...d, title: e.target.value })}
                    />
                  </label>
                  <label>
                    正向提示词
                    <textarea
                      value={d.prompt}
                      onChange={(e) => edit({ ...d, prompt: e.target.value })}
                    />
                  </label>
                  <label>
                    反向提示词
                    <textarea
                      value={d.negative_prompt}
                      onChange={(e) =>
                        edit({ ...d, negative_prompt: e.target.value })
                      }
                    />
                  </label>
                  <div className="scene-image">
                    {d.image && (
                      <img
                        src={
                          url + "/artifacts/" + d.image.sha256 + "/content"
                        }
                        alt={d.title}
                      />
                    )}
                    <input
                      ref={fileRef}
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      onChange={(e) =>
                        e.target.files?.[0] && upload(e.target.files[0])
                      }
                    />
                    <button type="button" onClick={() => fileRef.current?.click()}>
                      上传图片
                    </button>
                  </div>
                  <p className="mono">
                    {d.image?.sha256} · {d.width_px}×{d.height_px}
                  </p>
                  <button
                    className="primary"
                    disabled={busy || !d.title || !d.image}
                    onClick={() =>
                      send("records", "new_revision", {
                        kind: "scene_reference",
                        entity_id: current?.entity_id ?? null,
                        base_ref: current,
                        input_refs: [],
                        expected_row_version: s.version,
                        payload: {
                          ...d,
                          style: styleCurrent,
                          prompt: d.prompt || composed.positive,
                          negative_prompt: d.negative_prompt,
                        },
                      })
                    }
                  >
                    {busy ? "处理中…" : "保存为新修订"}
                  </button>
                </fieldset>
                {current && !old && !dirty() && (
                  <div className="review-box">
                    <label>
                      审核理由
                      <input
                        placeholder="说明为何采用或退回这个场景"
                        value={reason}
                        onChange={(e) => note(e.target.value)}
                      />
                    </label>
                    {Object.entries(
                      approved
                        ? { revoke: "撤销批准" }
                        : {
                            approve: "批准此版本",
                            reject: "拒绝",
                            request_changes: "退回修改",
                          },
                    ).map(([k, v]) => (
                      <button
                        disabled={busy || !reason.trim()}
                        key={k}
                        onClick={() => review(k)}
                      >
                        {v}
                      </button>
                    ))}
                    {approved && (
                      <button
                        className="primary"
                        disabled={busy}
                        onClick={() =>
                          send("select", "select_scene", {
                            target_ref: current,
                            expected_row_version: s.version,
                          })
                        }
                      >
                        选用为项目场景
                      </button>
                    )}
                  </div>
                )}
                {current && current.revision_id === s.current?.revision_id && (
                  s.current_valid ? (
                    <p className="next-stage">
                      场景已选用。下一阶段「资产提取」尚未开放。
                    </p>
                  ) : (
                    <p className="next-stage invalid">
                      当前场景依赖或图片已失效，不能进入下一阶段。
                    </p>
                  )
                )}
              </>
            ) : (
              <section className="stage-empty">
                <h2>创建或选择一个场景</h2>
                <p>左侧是已保存的场景方向。</p>
              </section>
            )}
          </div>
        </div>
      )}
      {s.jobs?.length > 0 && (
        <details className="jobs-panel">
          <summary>生成任务 · {s.jobs.length}</summary>
          {s.jobs.map((j: any) => (
            <div className="job-row" key={j.record.job_id}>
              <p>
                {j.provider} · {j.record.status}
                {j.record.error_code ? " · " + j.record.error_code : ""}
              </p>
              {j.audit.map((row: string[], i: number) => (
                <p className="audit-line" key={i}>
                  {row.join(" · ")}
                </p>
              ))}
            </div>
          ))}
        </details>
      )}
    </div>
  );
}
