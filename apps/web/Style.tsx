import React, { useState, useEffect, useRef } from "react";
import "./style-board.css";
const blank = () => ({
  name: "",
  art_direction: "",
  geometry_style: "简洁轮廓",
  material_style: "哑光",
  negative_constraints: ["无商标"],
  palette: ["#21334a", "#739895", "#e9daba", "#efaaa8", "#ac525a"],
  character_heads: null as number | null,
  camera: { pitch_degrees: 45, yaw_degrees: 0, projection: "orthographic" },
  target: "godot4",
  unit: "m",
  reference_images: [],
  budgets: [
    {
      category: "prop",
      max_triangles: 1500,
      max_texture_edge: 1024,
      lod_required: false,
    },
  ],
});
const categories =
  "building vegetation prop infrastructure vehicle character ground other".split(
    " ",
  );
export function Style({
  pid,
  csrf,
  onDirty,
  onEnterScene,
}: {
  pid: string;
  csrf: string;
  onDirty?: (dirty: boolean) => void;
  onEnterScene?: () => void;
}) {
  const url = "/api/v1/projects/" + pid + "/styles";
  const [s, set] = useState<any>(),
    [d, edit] = useState(blank),
    [ref, pick] = useState<any>(null),
    [reason, note] = useState(""),
    [err, error] = useState(""),
    [busy, wait] = useState(false);
  const [brief, typeBrief] = useState(""),
    [compare, against] = useState("");
  const [drafting, setDrafting] = useState(false);
  const [templates, setTemplates] = useState<any[]>([]);
  const [templateId, setTemplateId] = useState("");
  const generation = useRef(0);
  const slot = "style-mutation:" + pid;
  const [pending, remember] = useState<any>(() =>
    JSON.parse(localStorage.getItem(slot) || "null"),
  );
  const [verified, verify] = useState("");
  const sending = useRef(false);
  useEffect(() => {
    fetch("/api/v1/templates/styles")
      .then((r) => r.json())
      .then(setTemplates)
      .catch(() => {});
  }, []);
  function adoptTemplate() {
    const t = templates.find((x) => x.name === templateId);
    if (!t) return;
    pick(null);
    edit(t);
    setDrafting(true);
  }
  function forget(key: string) {
    if (JSON.parse(localStorage.getItem(slot) || "null")?.key === key)
      localStorage.removeItem(slot);
    remember(null);
    verify("");
  }
  async function reconcile(op: any) {
    verify("");
    const response = await fetch(
      url + "/pending/" + encodeURIComponent(op.key),
    );
    if (!response.ok) throw Error("核对失败，请重新连接");
    const { result } = await response.json();
    await load();
    verify(
      result
        ? "已登记 · " +
            (result.job_id || result.record_ref?.revision_id || "已提交")
        : "暂无回执，原请求仍可能已送达",
    );
  }
  function open(x?: any, force = false) {
    if (
      !force &&
      dirty &&
      !confirm("当前有未保存修改，切换将丢弃这些修改。继续？")
    )
      return;
    pick(x?.ref ?? null);
    edit(x?.record.payload ?? blank());
    note("");
    setDrafting(x === undefined);
  }
  async function load(savedId?: string) {
    const g = ++generation.current;
    const r = await fetch(url);
    if (!r.ok) throw Error("读取失败，请检查会话");
    const data = await r.json();
    if (g !== generation.current) return;
    set(data);
    if (savedId)
      open(data.history.find((x: any) => x.ref.revision_id === savedId), true);
  }
  useEffect(() => {
    (pending ? reconcile(pending) : load()).catch((e) => error(e.message));
  }, []);
  async function send(
    path: string,
    command: string,
    payload: any,
    confirmation = "",
  ) {
    if (busy || sending.current || pending) return;
    sending.current = true;
    ++generation.current;
    const body = JSON.stringify({ command, payload });
    const key = crypto.randomUUID();
    wait(true);
    error("");
    try {
      const hash = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(body),
      );
      const digest = Array.from(new Uint8Array(hash), (x) =>
        x.toString(16).padStart(2, "0"),
      ).join("");
      const previous = localStorage.getItem(slot);
      if (previous) {
        const op = JSON.parse(previous);
        remember(op);
        await reconcile(op);
        return;
      }
      const op = {
        pid,
        path: url + "/" + path,
        command,
        key,
        digest,
        category: path,
        version: payload.expected_row_version ?? s.version,
        target:
          payload.target_ref ?? payload.base_ref ?? payload.job_id ?? s.current,
      };
      localStorage.setItem(slot, JSON.stringify(op));
      remember(op);
      const r = await fetch(url + "/" + path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          "Idempotency-Key": key,
          "X-Confirm": confirmation,
        },
        body,
      });
      if (r.status >= 500) throw Error();
      if ([401, 408, 429].includes(r.status)) throw Error();
      let parsed: any;
      try {
        parsed = await r.json();
      } catch {
        throw Error("响应损坏，已保留未决记录，请核对服务器");
      }
      if (!r.ok) {
        const code = parsed?.error?.code;
        error(
          code === "budget_breach"
            ? "预算异常需人工处理，已阻断新的收费请求"
            : r.status === 409
              ? "版本或审批冲突，请核对最新修订"
              : "未保存，请检查内容与权限",
        );
        forget(key);
        return;
      }
      forget(key);
      await load(parsed.record_ref?.revision_id);
    } catch {
      error("请求结果待核对，未自动重发");
      const saved = localStorage.getItem(slot);
      if (saved)
        await reconcile(JSON.parse(saved)).catch(() =>
          error("核对失败，请重新连接"),
        );
    } finally {
      sending.current = false;
      wait(false);
    }
  }
  useEffect(() => {
    if (
      busy ||
      pending ||
      !s?.jobs.some((j: any) => ["queued", "running"].includes(j.record.status))
    )
      return;
    const timer = setTimeout(() => load().catch((e) => error(e.message)), 1200);
    return () => clearTimeout(timer);
  }, [s, busy, pending]);
  const original = s?.history.find(
    (x: any) => x.ref.revision_id === ref?.revision_id,
  );
  const dirty = ref
    ? !!original && JSON.stringify(original.record.payload) !== JSON.stringify(d)
    : JSON.stringify(d) !== JSON.stringify(blank());
  useEffect(() => {
    onDirty?.(dirty);
    return () => onDirty?.(false);
  }, [dirty]);
  useEffect(() => {
    if (!dirty) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);
  if (!s) return <p>{err || "正在读取风格…"}</p>;
  const version = { expected_row_version: s.version },
    head = ref && s.heads[ref.entity_id],
    old = ref && head.revision_id !== ref.revision_id;
  const approved =
    ref && !old && s.reviews[ref.entity_id]?.decision === "approve";
  const patch = (x: Partial<typeof d>) => edit({ ...d, ...x });
  function review(decision: string) {
    if (
      decision === "approve" &&
      !confirm("确认该修订的分类预算及来源，并同意用于后续资产生产？")
    )
      return;
    send(
      "reviews",
      "submit_review",
      {
        ...version,
        gate: "style",
        decision,
        reason,
        target_ref: ref,
        evidence_refs: [],
        waived_advisory_codes: [],
      },
      "budget-production-" + ref.content_sha256,
    );
  }
  const versions = s.history.filter((x: any) => x.ref.kind === "style_profile");
  const other = versions.find((x: any) => x.ref.revision_id === compare)?.record
    .payload;
  const modeLabel: Record<string, string> = {
    manual: "Manual · 手工创作",
    synthetic: "Synthetic · 合成测试",
    openai_disabled: "OpenAI 未启用",
    openai_enabled: "OpenAI 已启用",
  };
  const canGenerate = s.enabled;
  const showEmpty = versions.length === 0 && !drafting;
  const decisionOf = (x: any) => {
    let decision = "";
    for (const h of s.history) {
      if (
        h.record.payload?.target?.revision_id === x.ref.revision_id &&
        h.record.payload?.decision
      )
        decision = h.record.payload.decision;
    }
    return decision;
  };
  const statusOf = (x: any) => {
    if (x.ref.revision_id === s.current?.revision_id) return "当前生效";
    const decision = decisionOf(x);
    if (decision === "approve") return "已批准";
    if (decision === "reject") return "已拒绝";
    if (decision === "request_changes") return "退回修改";
    if (decision === "revoke") return "已撤销批准";
    if (s.heads[x.ref.entity_id]?.revision_id !== x.ref.revision_id)
      return "历史版本";
    return "草稿";
  };
  function suggest() {
    let authorization = "";
    if (s.pricing) {
      if (
        !confirm(
          "同意发送简报至 OpenAI，本次预计预留 USD " +
            s.pricing.single / 1e9 +
            "（实际费用以供应商账单为准）。" +
            (s.risk.length
              ? "已有结果未知的请求，可能重复收费。确认按新任务发送？"
              : "确认付费？"),
        )
      )
        return;
      authorization = [
        "paid",
        s.version,
        s.pricing.version,
        s.risk.join(","),
      ].join(":");
    }
    send(
      "suggest",
      "suggest_style",
      { brief, source_artifacts: [] },
      authorization,
    );
  }
  return (
    <div className="direction product">
      <div className="modebar">
        <b>{modeLabel[s.mode] || "未知模式"}</b>
        <span>{s.hint}</span>
      </div>
      {err && (
        <p role="alert" className="error">
          {err}{" "}
          <button onClick={() => load().catch((e) => error(e.message))}>
            重新读取
          </button>
        </p>
      )}
      {pending && !busy && (
        <section className="pending-card">
          <h3>未决操作 · {pending.command}</h3>
          <p>{verified}</p>
          <button onClick={() => reconcile(pending).catch((e) => error(e.message))}>
            核对服务器
          </button>
          <button
            disabled={!verified}
            onClick={() => {
              if (
                confirm(
                  "仅放弃本地记录，不撤销服务器任务或费用。新请求可能重复计费。",
                )
              ) {
                forget(pending.key);
                error("");
              }
            }}
          >
            放弃本地记录
          </button>
        </section>
      )}
      {showEmpty ? (
        <section className="creative-empty">
          <p className="kicker">第 1 步 · 定义美术方向</p>
          <h2>你的游戏是什么样的？</h2>
          <p>
            用自然语言描述题材、镜头、比例、色彩与禁用元素，我会据此生成可编辑的美术方案。
          </p>
          <textarea
            className="brief"
            aria-label="创意简报"
            placeholder="例如：春日小镇的温馨 RPG，正交镜头，人物三头身，暖色街道，避免商标与复杂有机造型…"
            value={brief}
            onChange={(e) => typeBrief(e.target.value)}
          />
          <div className="creative-actions">
            <button
              className="primary"
              disabled={busy || !!pending || !canGenerate || !brief.trim()}
              onClick={suggest}
            >
              {busy ? "处理中…" : pending ? "待核对…" : "生成风格建议"}
            </button>
            <button disabled={busy || !!pending} onClick={() => open()}>
              手工创建风格
            </button>
          </div>
          {templates.length > 0 && (
            <div className="strip">
              <select value={templateId} onChange={(e) => setTemplateId(e.target.value)}>
                <option value="">选择风格模板</option>
                {templates.map((t) => (
                  <option key={t.name} value={t.name}>{t.name}</option>
                ))}
              </select>
              <button disabled={busy || !!pending || !templateId} onClick={adoptTemplate}>
                使用模板创建草稿
              </button>
            </div>
          )}
          <p className="mode-note">{s.hint}</p>
        </section>
      ) : (
        <div className="style-layout">
          <div className="style-list">
            <div className="style-list-head">
              <button
                className="primary"
                disabled={busy || !!pending}
                onClick={() => open()}
              >
                ＋ 新方向
              </button>
              {canGenerate && (
                <button
                  disabled={busy || !!pending || !brief.trim()}
                  onClick={suggest}
                >
                  {busy ? "处理中…" : pending ? "待核对…" : "生成建议"}
                </button>
              )}
              {canGenerate && (
                <input
                  aria-label="生成建议简报"
                  disabled={busy || !!pending}
                  placeholder="生成建议的简短描述"
                  value={brief}
                  onChange={(e) => typeBrief(e.target.value)}
                />
              )}
            </div>
            {versions.map((x: any, i: number) => (
              <button
                key={x.ref.revision_id}
                className={
                  "style-chip" + (x.ref.revision_id === ref?.revision_id ? " on" : "")
                }
                disabled={busy || !!pending}
                onClick={() => open(x)}
              >
                <b>{x.record.payload.name}</b>
                <span className={"tag " + statusOf(x)}>{statusOf(x)}</span>
                <div className="mini-swatches">
                  {x.record.payload.palette.map((c: string) => (
                    <i key={c} style={{ background: c }} />
                  ))}
                </div>
              </button>
            ))}
          </div>
          <div className="style-editor">
            {ref || drafting ? (
              <>
                <div className="editor-head">
                  <div>
                    <p className="kicker">
                      {drafting ? "新草稿" : statusOf(original)}
                    </p>
                    <h2>{d.name || "未命名风格"}</h2>
                  </div>
                  {old ? (
                    <span className="tag 历史版本">只读历史</span>
                  ) : (
                    <span className="tag 草稿">
                      {dirty ? "已修改" : "草稿"}
                    </span>
                  )}
                </div>
                <fieldset disabled={busy || !!pending || !!old}>
                  <label>
                    风格名称
                    <input
                      value={d.name}
                      onChange={(e) => patch({ name: e.target.value })}
                    />
                  </label>
                  <label>
                    美术方向概述
                    <textarea
                      value={d.art_direction}
                      onChange={(e) => patch({ art_direction: e.target.value })}
                    />
                  </label>
                  <label>
                    色板
                    <div className="swatches">
                      {d.palette.map((c, i) => (
                        <label key={i}>
                          <input
                            aria-label={"色彩" + i}
                            type="color"
                            value={c}
                            onChange={(e) =>
                              patch({
                                palette: d.palette.map((v, j) =>
                                  i === j ? e.target.value : v,
                                ),
                              })
                            }
                          />
                          <span>{c}</span>
                        </label>
                      ))}
                    </div>
                    <div className="mini-actions">
                      <button
                        type="button"
                        disabled={d.palette.length >= 24}
                        onClick={() =>
                          patch({ palette: [...d.palette, "#ffffff"] })
                        }
                      >
                        ＋ 色彩
                      </button>
                      <button
                        type="button"
                        disabled={d.palette.length === 1}
                        onClick={() =>
                          patch({ palette: d.palette.slice(0, -1) })
                        }
                      >
                        移除末色
                      </button>
                    </div>
                  </label>
                  <div className="strip">
                    <label>
                      人物比例 · 头身
                      <input
                        type="number"
                        value={d.character_heads ?? ""}
                        onChange={(e) =>
                          patch({
                            character_heads: e.target.value
                              ? +e.target.value
                              : null,
                          })
                        }
                      />
                    </label>
                    <label>
                      镜头投影
                      <select
                        value={d.camera.projection}
                        onChange={(e) =>
                          patch({
                            camera: { ...d.camera, projection: e.target.value },
                          })
                        }
                      >
                        <option>orthographic</option>
                        <option>perspective</option>
                      </select>
                    </label>
                    {(["pitch_degrees", "yaw_degrees"] as const).map((k, i) => (
                      <label key={k}>
                        {i ? "水平" : "俯视"} °
                        <input
                          type="number"
                          value={d.camera[k]}
                          onChange={(e) =>
                            patch({
                              camera: { ...d.camera, [k]: +e.target.value },
                            })
                          }
                        />
                      </label>
                    ))}
                  </div>
                  <div className="strip">
                    <label>
                      几何语言
                      <input
                        value={d.geometry_style}
                        onChange={(e) =>
                          patch({ geometry_style: e.target.value })
                        }
                      />
                    </label>
                    <label>
                      材质表现
                      <input
                        value={d.material_style}
                        onChange={(e) =>
                          patch({ material_style: e.target.value })
                        }
                      />
                    </label>
                  </div>
                  <label>
                    负约束 · 每行一项
                    <textarea
                      value={d.negative_constraints.join("\n")}
                      onChange={(e) =>
                        patch({
                          negative_constraints: e.target.value.split("\n"),
                        })
                      }
                    />
                  </label>
                  <details className="advanced">
                    <summary>高级设置 · 性能预算</summary>
                    {d.budgets.map((b, i) => {
                      const update = (x: Partial<typeof b>) =>
                        patch({
                          budgets: d.budgets.map((a, j) =>
                            i === j ? { ...b, ...x } : a,
                          ),
                        });
                      return (
                        <div className="strip" key={i}>
                          <select
                            value={b.category}
                            onChange={(e) =>
                              update({ category: e.target.value })
                            }
                          >
                            {categories.map((c) => (
                              <option key={c}>{c}</option>
                            ))}
                          </select>
                          <label>
                            三角面
                            <input
                              type="number"
                              value={b.max_triangles}
                              onChange={(e) =>
                                update({ max_triangles: +e.target.value })
                              }
                            />
                          </label>
                          <label>
                            贴图边长
                            <input
                              type="number"
                              value={b.max_texture_edge}
                              onChange={(e) =>
                                update({ max_texture_edge: +e.target.value })
                              }
                            />
                          </label>
                          <label>
                            LOD
                            <input
                              type="checkbox"
                              checked={b.lod_required}
                              onChange={(e) =>
                                update({ lod_required: e.target.checked })
                              }
                            />
                          </label>
                          <button
                            type="button"
                            disabled={d.budgets.length === 1}
                            onClick={() =>
                              patch({
                                budgets: d.budgets.filter((_, j) => j !== i),
                              })
                            }
                          >
                            移除
                          </button>
                        </div>
                      );
                    })}
                    <button
                      type="button"
                      disabled={d.budgets.length >= 8}
                      onClick={() =>
                        patch({
                          budgets: [
                            ...d.budgets,
                            {
                              ...d.budgets[0],
                              category: categories.find(
                                (c) =>
                                  !d.budgets.some((b) => b.category === c),
                              )!,
                            },
                          ],
                        })
                      }
                    >
                      ＋ 分类
                    </button>
                  </details>
                  <button
                    className="primary"
                    disabled={busy || !!pending || !d.name || !d.art_direction}
                    onClick={() =>
                      send("records", "new_revision", {
                        ...version,
                        kind: "style_profile",
                        base_ref: ref,
                        entity_id: ref?.entity_id ?? null,
                        input_refs: [],
                        payload: d,
                      })
                    }
                  >
                    {busy ? "处理中…" : pending ? "待核对…" : "保存为新修订"}
                  </button>
                </fieldset>
                {ref && (
                  <div className="revision-meta">
                    <p>
                      {s.jobs.find(
                        (j: any) =>
                          j.record.output_refs[0]?.revision_id ===
                          ref.revision_id,
                      )?.provider ?? "人工编辑"}{" "}
                      · {original?.record.created_at}
                    </p>
                    <p className="mono">{ref.content_sha256}</p>
                    <label>
                      对比历史版本
                      <select
                        value={compare}
                        onChange={(e) => against(e.target.value)}
                      >
                        <option value="">不比较</option>
                        {versions.map((x: any) => (
                          <option key={x.ref.revision_id} value={x.ref.revision_id}>
                            {x.record.payload.name} · {x.record.created_at}
                          </option>
                        ))}
                      </select>
                    </label>
                    {other &&
                      Object.entries(d).map(
                        ([k, v]) =>
                          JSON.stringify(v) !== JSON.stringify(other[k]) && (
                            <p className="diff-line" key={k}>
                              {k} · {JSON.stringify(other[k])} →{" "}
                              {JSON.stringify(v)}
                            </p>
                          ),
                      )}
                  </div>
                )}
                {ref && !old && !dirty && (
                  <div className="review-box">
                    <label>
                      审核理由
                      <input
                        placeholder="说明为何采用或退回这个方向"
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
                        disabled={busy || !!pending || !reason.trim()}
                        key={k}
                        onClick={() => review(k)}
                      >
                        {v}
                      </button>
                    ))}
                    {approved && (
                      <button
                        className="primary"
                        disabled={busy || !!pending}
                        onClick={() =>
                          send("select", "select_style", {
                            ...version,
                            target_ref: ref,
                          })
                        }
                      >
                        选用为项目风格
                      </button>
                    )}
                  </div>
                )}
                {ref && ref.revision_id === s.current?.revision_id && (
                  <div className="next-stage">
                    <p>美术风格已选用为当前项目风格。</p>
                    <button className="primary" onClick={onEnterScene}>
                      进入场景参考图
                    </button>
                  </div>
                )}
                {ref &&
                  s.history
                    .filter(
                      (x: any) =>
                        x.record.payload.target?.revision_id ===
                        ref.revision_id,
                    )
                    .map((x: any) => (
                      <p className="audit-line" key={x.ref.revision_id}>
                        {x.record.payload.decision} · {x.record.payload.reason}
                      </p>
                    ))}
              </>
            ) : (
              <section className="stage-empty">
                <h2>选择或创建一个美术方向</h2>
                <p>左侧是已保存的方向，点击即可查看与编辑。</p>
              </section>
            )}
          </div>
        </div>
      )}
      {s.jobs.length > 0 && (
        <details className="jobs-panel">
          <summary>生成任务与费用 · {s.jobs.length}</summary>
          {s.jobs.map((j: any) => {
            const r = j.record,
              a = r.attempts.at(-1);
            const actions: Record<string, string[]> = {
              queued: ["pause", "cancel"],
              paused: ["resume", "cancel"],
              unknown_outcome: ["reconcile"],
              budget_breach: ["acknowledge"],
            };
            return (
              <div className="job-row" key={r.job_id}>
                <p>
                  <b>{j.provider}</b> · {r.status}
                  {r.error_code ? " · " + r.error_code : ""} · {r.created_at}
                </p>
                <p>
                  {j.model} · 预留{" "}
                  {j.rates ? j.reserved / 1e9 + " USD" : j.reserved + " 测试额度"}{" "}
                  · 未知占用{" "}
                  {j.rates ? (j.hold || 0) / 1e9 + " USD" : "0"} · 估算{" "}
                  {j.estimated_cost === null || j.estimated_cost === undefined
                    ? "未知"
                    : j.estimated_cost / 1e9 + " USD"}{" "}
                  · {j.billing}
                </p>
                <p className="mono">
                  {r.job_id} · {j.client_id || a?.provider_request_id || "—"}
                </p>
                {j.audit.map((row: string[], i: number) => (
                  <p className="audit-line" key={i}>
                    {row.join(" · ")}
                  </p>
                ))}
                {actions[r.status]?.map((action) => (
                  <button
                    key={action}
                    disabled={busy || !!pending}
                    onClick={() =>
                      send("action", "job_action", {
                        job_id: r.job_id,
                        action,
                        reason: action,
                        expected_row_version: r.row_version,
                        rerun_nonce: null,
                        evidence_refs: [],
                      })
                    }
                  >
                    {action}
                  </button>
                ))}
              </div>
            );
          })}
        </details>
      )}
    </div>
  );
}
