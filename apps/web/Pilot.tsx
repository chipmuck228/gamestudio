import React, { useEffect, useRef, useState } from "react";
import { Preview } from "./Preview";
import "./pilot.css";

type Ref = { kind: string; revision_id: string; content_sha256: string };
type FileRef = { role: string; sha256: string };
type Job = {
  record: {
    job_id: string;
    job_type: string;
    status: string;
    row_version: number;
    error_code: string;
    attempts: unknown[];
    created_at: string;
    updated_at: string;
  };
  log: string[];
};
type Snapshot = {
  version: number;
  defaults: unknown;
  draft: unknown;
  heads: Record<string, Ref>;
  records: Record<string, { payload: any }>;
  approved: string[];
  reviews: Record<string, Ref>;
  history: Ref[];
  jobs: Record<string, Job>;
  sessions: Record<string, { base: Ref; used: boolean }>;
  library: Ref[];
};
const gates = [
  ["style_profile", "style", "风格"],
  ["scene_reference", "scene", "场景"],
  ["asset_manifest", "manifest", "资产清单"],
  ["asset_spec", "spec", "规格"],
  ["model_plan", "plan", "建模计划"],
  ["asset_revision", "model", "模型"],
  ["release_candidate", "publication", "发布"],
];
const active = [
  "queued",
  "running",
  "retry_wait",
  "paused",
  "cancel_requested",
];
const asset = "assets/P05/";
export function Pilot({
  pid,
  csrf,
  stage,
}: {
  pid: string;
  csrf: string;
  stage: number;
}) {
  const base = "/api/v1/projects/" + pid + "/";
  const [s, S] = useState<Snapshot>(),
    [text, T] = useState(""),
    [reason, R] = useState(""),
    [error, E] = useState(""),
    [busy, B] = useState(false),
    [seen, V] = useState(""),
    [image, I] = useState(""),
    [confirmed, F] = useState(false);
  const [detail, D] = useState<unknown>(),
    [library, L] = useState<unknown>();
  const gen = useRef(0),
    locked = useRef(false);
  const slot = "pilot:" + pid;
  const [pending, P] = useState(sessionStorage.getItem(slot));
  async function get(path: string) {
    const r = await fetch(base + path);
    if (!r.ok) throw Error("读取失败 " + r.status + " · 请刷新检查会话");
    return r.json();
  }
  async function refresh(reset = false) {
    const ticket = ++gen.current;
    const state = await get("assets/P05");
    if (ticket !== gen.current) return;
    S(state);
    if (reset) T(JSON.stringify(state.draft ?? state.defaults, null, 2));
    if (state.library.length) L(await get("catalog"));
  }
  useEffect(() => {
    refresh(true).catch((e) => E(e.message));
    return () => {
      gen.current++;
    };
  }, []);
  const running = Object.values(s?.jobs ?? {}).some((j) =>
    active.includes(j.record.status),
  );
  useEffect(() => {
    if (running && !busy) {
      const t = setInterval(() => refresh().catch((e) => E(e.message)), 1400);
      return () => clearInterval(t);
    }
  }, [running, busy]);
  async function send(path: string, body: unknown, replay = false) {
    if (locked.current || (pending && !replay)) return;
    locked.current = true;
    B(true);
    E("");
    const snapshot = JSON.stringify({ path, body, key: crypto.randomUUID() });
    const raw = replay ? pending! : snapshot;
    const op = JSON.parse(raw);
    sessionStorage.setItem(slot, raw);
    P(raw);
    try {
      if (!/^[A-Za-z0-9_/-]+$/.test(op.path)) throw Error("路径无效");
      const res = await fetch(base + op.path, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
          "Idempotency-Key": op.key,
        },
        body: JSON.stringify(op.body),
        signal: AbortSignal.timeout(30000),
      });
      const data = await res.json();
      if (res.ok || (!replay && res.status < 500 && res.status !== 408)) {
        sessionStorage.removeItem(slot);
        P(null);
      }
      if (!res.ok) throw Error(data.error?.code + " · 请核对输入与最新版本");
      R("");
      F(false);
      D(undefined);
    } catch (e) {
      E((e as Error).message);
    } finally {
      await refresh().catch((e) => E(e.message));
      locked.current = false;
      B(false);
    }
  }
  if (!s) return <p>{error || "读取 P05…"}</p>;
  const h = s.heads,
    model = h.asset_revision,
    records = s.records;
  const command = (path: string, command: string, payload: unknown) =>
    send(path, { command, payload });
  const file = (a: FileRef) => base + "artifacts/" + a.sha256 + "/content";
  const files: FileRef[] = records.asset_revision?.payload.artifacts ?? [];
  const byRole = (role: string) => file(files.find((a) => a.role === role)!);
  const gate = gates.find(([k]) => !s.approved.includes(k));
  const outdated =
    model &&
    records.asset_revision.payload.plan.revision_id !==
      h.model_plan.revision_id;
  const blocked =
    model &&
    (outdated ||
      records.godot.payload.summary !== "passed" ||
      records.technical.payload.summary !== "passed");
  const candidateCurrent =
    h.release_candidate &&
    s.approved.includes("asset_revision") &&
    records.release_candidate.payload.model_approval.revision_id ===
      s.reviews.asset_revision.revision_id;
  const cas = { expected_row_version: s.version };
  const ready = !!s.draft && !running;
  const review = (decision: string) => {
    if (!gate) return;
    const [k, g] = gate;
    command("reviews", "submit_review", {
      gate: g,
      target_ref: h[k],
      decision,
      reason,
      evidence_refs:
        g === "model" || g === "publication" ? [h.technical, h.godot] : [],
      waived_advisory_codes: [],
      ...cas,
    });
  };
  const prepare = () =>
    command(asset + "release-candidates", "prepare_release", {
      asset_revision_ref: model,
      model_approval_ref: s.reviews.asset_revision,
      technical_qa_ref: h.technical,
      visual_qa_ref: h.visual,
      godot_qa_ref: h.godot,
      ...cas,
    });
  return (
    <div className="pilot">
      <h2>P05 · 红色自动售货机</h2>
      <p>
        {
          [
            "",
            "原创手工风格 · 无 AI 生成",
            "原创街景立面 · 场景输入",
            "单体定义与实例 · P05",
            "无需追加视图的理由与建模计划",
            "独立 Blender 构建任务",
            "手工副本、模型与视觉审核",
            "候选包、发布审批与版本",
          ][stage]
        }
      </p>
      <p>
        阶段 {stage} / 7 · {gate ? "待审核：" + gate[2] : "发布审批完成"} · 版本{" "}
        {s.version}
      </p>
      {error && <p className="error">{error}</p>}
      {pending && !busy && (
        <>
          <p>
            结果未知 · {pid} · {JSON.parse(pending).path}
          </p>
          <button onClick={() => send("", {}, true)}>重试原请求</button>
          <button
            onClick={() => {
              sessionStorage.removeItem(slot);
              P(null);
            }}
          >
            放弃重试（不撤销事务）
          </button>
        </>
      )}
      <fieldset disabled={busy || !!pending}>
        {model && (
          <>
            <div className="studio">
              <Preview
                key={model.revision_id}
                url={byRole("glb")}
                loaded={() => V(model.revision_id)}
              />
              <img
                key={model.revision_id}
                onLoad={() => I(model.revision_id)}
                src={byRole("preview")}
              />
            </div>
            <details>
              <summary>正面 / 右侧 / 顶部 · Blender</summary>
              <div className="views">
                {["front", "right", "top"].map((role) => (
                  <img key={role} alt={role} src={byRole(role)} />
                ))}
              </div>
            </details>
            <p>
              {model.revision_id} · {model.content_sha256} ·{" "}
              {records.asset_revision.payload.origin}
            </p>
            <details>
              <summary>
                技术 QA · {records.technical.payload.summary} / Godot ·{" "}
                {records.godot.payload.summary}
              </summary>
              <pre>
                {JSON.stringify([records.technical, records.godot], null, 2)}
              </pre>
            </details>
          </>
        )}
        {!!s.draft && (
          <img
            className="street"
            src={file(records.scene_reference.payload.image)}
          />
        )}
        <details open={!s.draft}>
          <summary>编辑规格与 ModelPlan · DSL Candidate</summary>
          <textarea value={text} onChange={(e) => T(e.target.value)} />
          <button
            disabled={running}
            onClick={() => {
              try {
                send(asset + "draft", { draft: JSON.parse(text), ...cas });
              } catch {
                E("无效 JSON");
              }
            }}
          >
            {s.draft ? "保存输入新修订" : "创建 P05 草稿"}
          </button>
        </details>
        {gates.map(
          ([k, , label]) =>
            records[k] && (
              <details key={k}>
                <summary>
                  {s.approved.includes(k) ? "✓" : "○"} {label} ·{" "}
                  {h[k].revision_id}
                </summary>
                <pre>
                  {h[k].content_sha256}
                  {"\n"}
                  {JSON.stringify(records[k], null, 2)}
                </pre>
              </details>
            ),
        )}
        {blocked && (
          <p className="error">
            {outdated
              ? "模型输入已过期，请重新构建"
              : "QA 阻断，请查看技术与 Godot 报告"}
          </p>
        )}
        {candidateCurrent && (
          <p>
            候选包 SHA-256 · {records.release_candidate.payload.package_sha256}
          </p>
        )}
        {gate &&
          h[gate[0]] &&
          (gate[1] !== "publication" || candidateCurrent) && (
            <>
              <p>
                审核 · {gate[2]} · {h[gate[0]].content_sha256}
              </p>
              <input
                placeholder="审核意见 / 无需额外视图的理由"
                value={reason}
                onChange={(e) => R(e.target.value)}
              />
              <label>
                <input
                  type="checkbox"
                  checked={confirmed}
                  onChange={(e) => F(e.target.checked)}
                />
                我已核对本修订、尺寸、面数预算、原创权利与 Godot 4
                目标，模型审核已查看三维及渲染。
              </label>
              <div className="line">
                <button
                  className="primary"
                  disabled={
                    !confirmed ||
                    !reason.trim() ||
                    !ready ||
                    (gate[1] === "model" &&
                      (!!blocked ||
                        seen !== model.revision_id ||
                        image !== model.revision_id))
                  }
                  onClick={() => review("approve")}
                >
                  批准{gate[2]}
                </button>
                {["request_changes", "reject", "revoke"].map((d) => (
                  <button
                    key={d}
                    disabled={!reason.trim()}
                    onClick={() => review(d)}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </>
          )}
        {model && records.asset_revision.payload.origin === "manual_edit" && (
          <p>
            已保护人工版本。后续修改请创建新的工作副本，在最新基底上手工重放差异。
          </p>
        )}
        {s.approved.includes("model_plan") && (
          <button
            disabled={
              !ready || records.asset_revision?.payload.origin === "manual_edit"
            }
            onClick={() =>
              command(asset + "build", "queue_build", {
                plan_ref: h.model_plan,
                rerun_nonce: model ? crypto.randomUUID() : null,
              })
            }
          >
            提交 Blender 构建
          </button>
        )}
        {Object.values(s.jobs).map(({ record: r, log }) => (
          <details open={active.includes(r.status)} key={r.job_id}>
            <summary>
              {r.job_type} · {r.status} · {r.error_code} ·{" "}
              {Math.floor(
                ((active.includes(r.status)
                  ? Date.now()
                  : Date.parse(r.updated_at)) -
                  Date.parse(r.created_at)) /
                  1000,
              )}{" "}
              s（自入队）
            </summary>
            <pre>
              {JSON.stringify(r, null, 2)}
              {"\n"}
              {log?.join("\n")}
            </pre>
            <div className="line">
              {(active.includes(r.status)
                ? [r.status === "paused" ? "resume" : "pause", "cancel"]
                : ["retry"]
              ).map((action) => (
                <button
                  key={action}
                  onClick={() =>
                    command("jobs/" + r.job_id + "/action", "job_action", {
                      job_id: r.job_id,
                      action,
                      reason: "local operator",
                      expected_row_version: r.row_version,
                      rerun_nonce: crypto.randomUUID(),
                      evidence_refs: [],
                    })
                  }
                >
                  {action}
                </button>
              ))}
            </div>
          </details>
        ))}
        {model && (
          <button
            disabled={!ready}
            onClick={() =>
              command(asset + "edit-sessions", "create_edit_session", {
                base_model_ref: model,
                ...cas,
              })
            }
          >
            创建人工编辑副本
          </button>
        )}
        {Object.entries(s.sessions).map(
          ([id, x]) =>
            !x.used && (
              <div key={id}>
                <p>
                  projects/{pid}/working/manual/{id}/asset.blend
                </p>
                <button
                  onClick={async () => {
                    try {
                      const note = prompt("修改说明");
                      if (note)
                        command(
                          asset + "edit-sessions/" + id + "/submit",
                          "submit_edit",
                          {
                            session_id: id,
                            base_model_ref: x.base,
                            artifact_ref: await get(
                              "edit-sessions/" + id + "/artifact",
                            ),
                            note,
                            ...cas,
                          },
                        );
                    } catch (e) {
                      E(String(e));
                    }
                  }}
                >
                  提交人工修订
                </button>
              </div>
            ),
        )}
        {s.approved.includes("asset_revision") && (
          <button disabled={!ready} onClick={prepare}>
            准备发布候选
          </button>
        )}
        {s.approved.includes("release_candidate") && (
          <button
            disabled={!ready}
            onClick={() =>
              command(asset + "publish", "publish", {
                candidate_ref: h.release_candidate,
                publication_approval_ref: s.reviews.release_candidate,
                ...cas,
              })
            }
          >
            正式发布
          </button>
        )}
        <details>
          <summary>撤回已有批准</summary>
          {s.approved.map((k) => (
            <button
              key={k}
              onClick={() => {
                const note = prompt("撤回原因");
                if (note)
                  command("reviews", "submit_review", {
                    gate: gates.find((row) => row[0] === k)![1],
                    target_ref: h[k],
                    decision: "revoke",
                    reason: note,
                    evidence_refs: [],
                    waived_advisory_codes: [],
                    ...cas,
                  });
              }}
            >
              撤回 {k}
            </button>
          ))}
        </details>
        <details>
          <summary>修订历史</summary>
          {s.history.map((r) => (
            <button
              key={r.revision_id}
              onClick={() =>
                get("records/" + r.revision_id)
                  .then(D)
                  .catch((e) => E(e.message))
              }
            >
              {r.kind} · {r.revision_id}
            </button>
          ))}
          <pre>{JSON.stringify(detail, null, 2)}</pre>
        </details>
        {library != null && (
          <>
            <h2>正式资产库</h2>
            <pre>{JSON.stringify(library, null, 2)}</pre>
          </>
        )}
      </fieldset>
    </div>
  );
}
