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
export function Style({ pid, csrf }: { pid: string; csrf: string }) {
  const url = "/api/v1/projects/" + pid + "/styles";
  const [s, set] = useState<any>(),
    [d, edit] = useState(blank),
    [ref, pick] = useState<any>(null),
    [reason, note] = useState(""),
    [err, error] = useState(""),
    [busy, wait] = useState(false);
  const [brief, typeBrief] = useState(""),
    [compare, against] = useState("");
  const generation = useRef(0);
  const pending = useRef<any>(null);
  function open(x?: any) {
    pick(x?.ref ?? null);
    edit(x?.record.payload ?? blank());
    note("");
  }
  async function load(savedId?:string) {
    const g = ++generation.current;
    const r = await fetch(url);
    if (!r.ok) throw Error("读取失败，请检查会话");
    const data = await r.json();
    if (g !== generation.current) return;
    set(data);
    if (savedId)
      open(
        data.history.find((x: any) => x.ref.revision_id === savedId),
      );
  }
  useEffect(() => {
    load().catch((e) => error(e.message));
  }, []);
  async function send(
    path: string,
    command: string,
    payload: any,
    confirmation = "",
  ) {
    if (busy) return;
    ++generation.current;
    const body = JSON.stringify({ command, payload });
    if (pending.current && pending.current.body !== body) {
      error("请先核对未决操作");
      return;
    }
    const key = pending.current?.key ?? crypto.randomUUID();
    pending.current = { body, key };
    wait(true);
    error("");
    try {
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
      pending.current = null;
      if (!r.ok) {
        error(
          r.status === 409
            ? "版本或审批冲突，请核对最新修订"
            : "未保存，请检查内容与权限",
        );
        return;
      }
      await load((await r.json()).record_ref?.revision_id);
    } catch {
      error("请刷新核对结果，未自动重发");
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    if (
      busy ||
      !s?.jobs.some((j: any) => ["queued", "running"].includes(j.record.status))
    )
      return;
    const timer = setTimeout(() => load().catch((e) => error(e.message)), 1200);
    return () => clearTimeout(timer);
  }, [s, busy]);
  if (!s) return <p>{err || "正在读取风格…"}</p>;
  const version = { expected_row_version: s.version },
    head = ref && s.heads[ref.entity_id],
    old = ref && head.revision_id !== ref.revision_id;
  const approved =
    ref && !old && s.reviews[ref.entity_id]?.decision === "approve";
  const patch = (x: Partial<typeof d>) => edit({ ...d, ...x });
  const original = s.history.find(
    (x: any) => x.ref.revision_id === ref?.revision_id,
  );
  const dirty =
    original && JSON.stringify(original.record.payload) !== JSON.stringify(d);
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
  return (
    <div className="direction">
      <h2>美术风格</h2>
      <p>
        当前生效 ·{" "}
        {s.history.find(
          (x: any) => x.ref.revision_id === s.current?.revision_id,
        )?.record.payload.name ?? "尚未选定或需重新批准"}
      </p>
      {err && (
        <p role="alert">
          {err}{" "}
          <button onClick={() => load().catch((e) => error(e.message))}>
            重新读取
          </button>
        </p>
      )}
      <fieldset disabled={busy}>
        <details open={s.enabled}>
          <summary>创意简报 · {s.provider}</summary>
          <textarea
            aria-label="创意简报"
            placeholder="游戏类型、构图、镜头、比例、预算与禁用元素…"
            value={brief}
            onChange={(e) => typeBrief(e.target.value)}
          />
          <button
            className="primary"
            disabled={!s.enabled || !brief.trim()}
            onClick={() =>
              send("suggest", "suggest_style", { brief, source_artifacts: [] })
            }
          >
            请求风格建议
          </button>
          {s.enabled && (
            <p>
              测试数据 · 已用 {s.jobs.length}/20 次 · 同时占用上限 2 · 不联网
            </p>
          )}
          {s.jobs.map((j: any) => {
            const r = j.record,
              a = r.attempts.at(-1);
            const actions: Record<string, string[]> = {
              queued: ["pause", "cancel"],
              paused: ["resume", "cancel"],
              unknown_outcome: ["reconcile"],
            };
            return (
              <details key={r.job_id}>
                <summary>
                  {j.provider} · {r.status} ·{" "}
                  {j.actual === null ? "费用待核对" : "费用 0"} · {r.created_at}
                </summary>
                <p>
                  {j.model} · {r.job_id} · {a?.provider_request_id} · 预留{" "}
                  {j.reserved} 测试额度
                </p>
                <p>提示词 SHA-256 · {j.digest}</p>
                {a && (
                  <p>
                    耗时{" "}
                    {Math.round(
                      ((a.finished_at
                        ? Date.parse(a.finished_at)
                        : Date.now()) -
                        Date.parse(a.started_at)) /
                        1000,
                    )}{" "}
                    秒
                  </p>
                )}
                {j.audit.map((row: string[], i: number) => (
                  <p key={i}>{row.join(" · ")}</p>
                ))}
                {r.status === "unknown_outcome" && (
                  <p>
                    结果未知，保留占用，不自动重发。仅已存可验证回执可核账。
                  </p>
                )}
                {actions[r.status]?.map((action) => (
                  <button
                    key={action}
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
              </details>
            );
          })}
        </details>
        <div>
          <button onClick={() => open()}>＋ 新方向</button>
          {s.history.map(
            (x: any, i: number) =>
              x.ref.kind === "style_profile" && (
                <button key={i} onClick={() => open(x)}>
                  {x.record.payload.name} · #{i + 1}
                </button>
              ),
          )}
        </div>
        {ref && (
          <p>
            {s.jobs.find(
              (j: any) =>
                j.record.output_refs[0]?.revision_id === ref.revision_id,
            )?.provider ?? "人工编辑"}{" "}
            · {original.record.created_at} ·{" "}
            {old ? "历史" : s.reviews[ref.entity_id]?.decision ?? "草稿"}
          </p>
        )}
        <label>
          比较版本
          <select value={compare} onChange={(e) => against(e.target.value)}>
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
                <p key={k}>
                  {k} · {JSON.stringify(other[k])} → {JSON.stringify(v)}
                </p>
              ),
          )}
        <fieldset disabled={!!old}>
          <label>
            风格名称
            <input
              value={d.name}
              onChange={(e) => patch({ name: e.target.value })}
            />
          </label>
          <label>
            美术方向
            <textarea
              value={d.art_direction}
              onChange={(e) => patch({ art_direction: e.target.value })}
            />
          </label>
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
                {c}
              </label>
            ))}
          </div>
          <button
            disabled={d.palette.length >= 24}
            onClick={() => patch({ palette: [...d.palette, "#ffffff"] })}
          >
            ＋ 色彩
          </button>
          <button
            disabled={d.palette.length === 1}
            onClick={() => patch({ palette: d.palette.slice(0, -1) })}
          >
            移除末色
          </button>
          <div className="strip">
            <label>
              几何
              <input
                value={d.geometry_style}
                onChange={(e) => patch({ geometry_style: e.target.value })}
              />
            </label>
            <label>
              材质
              <input
                value={d.material_style}
                onChange={(e) => patch({ material_style: e.target.value })}
              />
            </label>
            <label>
              头身
              <input
                type="number"
                value={d.character_heads ?? ""}
                onChange={(e) =>
                  patch({
                    character_heads: e.target.value ? +e.target.value : null,
                  })
                }
              />
            </label>
            <label>
              投影
              <select
                value={d.camera.projection}
                onChange={(e) =>
                  patch({ camera: { ...d.camera, projection: e.target.value } })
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
                    patch({ camera: { ...d.camera, [k]: +e.target.value } })
                  }
                />
              </label>
            ))}
          </div>
          <label>
            负约束 · 每行一项
            <textarea
              value={d.negative_constraints.join("\n")}
              onChange={(e) =>
                patch({ negative_constraints: e.target.value.split("\n") })
              }
            />
          </label>
          <h3>性能预算 · Godot 4 / m</h3>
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
                  onChange={(e) => update({ category: e.target.value })}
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
                    onChange={(e) => update({ max_triangles: +e.target.value })}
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
                    onChange={(e) => update({ lod_required: e.target.checked })}
                  />
                </label>
                <button
                  disabled={d.budgets.length === 1}
                  onClick={() =>
                    patch({ budgets: d.budgets.filter((_, j) => j !== i) })
                  }
                >
                  移除
                </button>
              </div>
            );
          })}
          <button
            disabled={d.budgets.length >= 8}
            onClick={() =>
              patch({
                budgets: [
                  ...d.budgets,
                  {
                    ...d.budgets[0],
                    category: categories.find(
                      (c) => !d.budgets.some((b) => b.category === c),
                    )!,
                  },
                ],
              })
            }
          >
            ＋ 分类
          </button>
          <button
            className="primary"
            disabled={!d.name || !d.art_direction}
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
            保存草稿
          </button>
        </fieldset>
        {ref && (
          <>
            <small>
              {old ? "只读历史" : "当前修订"} · {ref.content_sha256}
            </small>
            {s.history
              .filter(
                (x: any) =>
                  x.record.payload.target?.revision_id === ref.revision_id,
              )
              .map((x: any) => (
                <p key={x.ref.revision_id}>
                  {x.record.payload.decision} · {x.record.payload.actor_id} ·{" "}
                  {x.record.payload.reason} · {x.record.created_at}
                </p>
              ))}
            {!old && !dirty && (
              <>
                <input
                  placeholder="审核理由"
                  value={reason}
                  onChange={(e) => note(e.target.value)}
                />
                {Object.entries(
                  approved
                    ? { revoke: "撤销批准" }
                    : {
                        approve: "批准此版本",
                        reject: "拒绝",
                        request_changes: "退回",
                      },
                ).map(([k, v]) => (
                  <button
                    disabled={!reason.trim()}
                    key={k}
                    onClick={() => review(k)}
                  >
                    {v}
                  </button>
                ))}
                {approved && (
                  <button
                    onClick={() =>
                      send("select", "select_style", {
                        ...version,
                        target_ref: ref,
                      })
                    }
                  >
                    设为项目风格
                  </button>
                )}
              </>
            )}
          </>
        )}
      </fieldset>
    </div>
  );
}
