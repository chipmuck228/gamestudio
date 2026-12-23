import { Style } from "./Style";
import { Scene } from "./Scene";
import { Extraction } from "./Extraction";
import { Pilot } from "./Pilot";
import { Overview } from "./Overview";
import { StageEmpty } from "./Stages";
import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Box,
  Palette,
  Image,
  Scan,
  Layers,
  Boxes,
  Stamp,
  Library,
  Settings,
  Folder,
  Plus,
  ArrowUpRight,
  ChevronRight,
  Pencil,
  Archive,
  LayoutGrid,
} from "lucide-react";
import "./style.css";
import {
  outcome,
  useRequests,
  prepare,
  pending,
  forget,
  Mutation,
} from "./requests";

type Project = {
  project_id: string;
  name: string;
  created_at: string;
  row_version: number;
  target: string;
};
type Tool = {
  available: boolean;
  path: string;
  version: string;
  reason: string;
};
const stages = [
  "风格建议",
  "场景参考图",
  "资产提取",
  "模型计划与参考视图",
  "Blender 模型构建",
  "人工修改与审核",
  "资产库与版本存储",
];
const icons = [Palette, Image, Scan, Layers, Boxes, Stamp, Library];
let csrf = "";
function App() {
  const [blockers, setBlockers] = useState<string[] | null>(null);
  const [auth, setAuth] = useState<boolean | null>(null),
    { generation, run, invalidate, error, setError, busy } = useRequests();
  const [projects, setProjects] = useState<Project[]>([]),
    [current, setCurrent] = useState<Project>(),
    [view, setView] = useState(-1);
  const [modal, setModal] = useState(""),
    [name, setName] = useState(""),
    [tools, setTools] = useState<Record<string, any>>(),
    [styleMode, setStyleMode] = useState<{ mode: string; hint: string }>(),
    [aiProviders, setAiProviders] = useState<Record<string, any>>(),
    [styleDirty, setStyleDirty] = useState(false),
    [sceneDirty, setSceneDirty] = useState(false),
    [status, setStatus] = useState("");
  async function api(path: string, op?: Mutation, retry = false) {
    const ticket = generation.current;
    const headers: Record<string, string> = { "X-CSRF-Token": csrf };
    if (path === "/pair") headers["X-Pair"] = name.trim();
    if (op) {
      if (
        path !==
          (op.method === "POST" ? "/projects" : "/projects/" + op.projectId) ||
        !/^\/projects(?:\/[A-Za-z][A-Za-z0-9_-]{1,79})?$/.test(path)
      )
        throw Error("未决项目路径无效，请取消此操作");
      headers["Idempotency-Key"] = op.key;
      if (op.body) headers["Content-Type"] = "application/json";
      if (op.etag !== undefined) headers["If-Match"] = '"' + op.etag + '"';
    }
    const res = await fetch(path, {
      method: op?.method ?? (path === "/pair" ? "POST" : "GET"),
      body: op?.body,
      headers,
      signal: AbortSignal.timeout(15000),
    });
    const data =
      res.status === 204
        ? null
        : await res.json().catch(() => {
            throw new TypeError("Incomplete response");
          });
    if (!op && ticket !== generation.current)
      throw new DOMException("stale", "AbortError");
    const result = outcome(res.status, retry);
    if (op && result !== "unknown") forget(op);
    if (res.status === 401) {
      setAuth(false);
      setModal("");
      setName("");
      throw Error("请使用有效的一次性配对码");
    }
    if (!res.ok && path !== "/ready") {
      if (
        op &&
        result === "unknown" &&
        res.status === 409 &&
        op.projectId &&
        data?.error?.code === "stale"
      ) {
        await load();
        throw Error(
          "重试版本冲突，已刷新列表。原操作结果仍未知，请核对后处理。",
        );
      }
      if (op && result === "unknown")
        throw Error("本次请求未确认成功，原操作结果未知。请核对后重试。");
      if (data?.error?.code === "key_conflict")
        throw Error("幂等键冲突，请核对项目后开始新操作");
      if (data?.error?.code === "paid_attention")
        throw Error(
          "项目存在需人工处理的收费任务、未知费用或预算异常，请先到风格建议处理后再归档。",
        );
      if (op && res.status === 409 && op.projectId) {
        setModal("");
        try {
          await load(op.projectId);
        } catch {
          throw Error("版本冲突，读取最新版本失败，请刷新后核对。");
        }
        throw Error("版本冲突，已刷新项目列表，请核对最新版本后重新操作。");
      }
      throw Error(
        res.status === 422
          ? "请检查输入格式后重新提交"
          : "请求被拒绝，请核对权限后重试 · " + res.status,
      );
    }
    return data;
  }
  function restore() {
    const op = pending();
    if (op) {
      setName(op.name);
      setModal(op.label);
      setError("上次写入结果未知，请核对后重试。放弃重试仅清除本地记录。");
    }
  }
  async function load(id = localStorage.getItem("project")) {
    const items: Project[] = [];
    let cursor = "";
    do {
      const page = await api(
        "/projects" + (cursor ? "?cursor=" + encodeURIComponent(cursor) : ""),
      );
      items.push(...page.items);
      cursor = page.next_cursor;
    } while (cursor);
    setProjects(items);
    const selected = items.find((p) => p.project_id === id);
    setCurrent(selected);
    setView(selected ? 0 : -1);
    if (selected) localStorage.setItem("project", selected.project_id);
    else localStorage.removeItem("project");
    await check();
  }
  async function check() {
    setBlockers(null);
    const health = await api("/health"),
      ready = await api("/ready");
    setBlockers(ready.blockers);
    setStatus(
      health.alive && ready.ready
        ? "服务就绪"
        : "未就绪 · " + ready.blockers.join(", "),
    );
  }
  useEffect(() => {
    run(async () => {
      csrf = (await api("/session")).csrf;
      setAuth(true);
      restore();
      await load();
    });
  }, []);
  function navigate(i: number) {
    if (
      (styleDirty || sceneDirty) &&
      i !== view &&
      !confirm("当前风格有未保存修改，离开将丢弃这些修改。继续？")
    )
      return;
    invalidate();
    setView(i);
    setError("");
    if (i === 8)
      run(async () => {
        setTools(undefined);
        await check();
        setTools(await api("/capabilities"));
        setStyleMode(await api("/style/mode"));
        setAiProviders(await api("/api/v1/ai/providers"));
      });
  }
  function edit(action: string) {
    if (pending()) {
      restore();
      return;
    }
    invalidate();
    setName(action === "新建项目" ? "" : current!.name);
    setModal(action);
    setError("");
  }
  function save() {
    run(async () => {
      if (!auth) {
        csrf = (await api("/pair")).csrf;
        setName("");
        setAuth(true);
        restore();
        await load();
        return;
      }
      const original = pending();
      if (JSON.stringify(original) !== JSON.stringify(snapshot)) {
        restore();
        throw Error("未决记录已变化，请重新核对后操作。");
      }
      const op =
        original ??
        prepare(modal, name, current?.project_id, current?.row_version);
      const result = await api(op.path, op, !!original);
      try {
        await load(result?.project_id ?? null);
        if (modal === "新建项目") setView(1);
      } catch (e) {
        if (e instanceof TypeError || e instanceof DOMException)
          throw Error("写入已成功，重新读取失败。请刷新页面。");
        throw e;
      } finally {
        setModal("");
      }
    }, true);
  }
  const snapshot = auth && modal ? pending() : null;
  const form = (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save();
      }}
    >
      <h2>{modal || "连接本地工作台"}</h2>
      {!auth && (
        <p>
          打开启动脚本提示的 pair.key 文件，粘贴一次性配对码。有效期 5
          分钟，失效后运行 scripts/pair.sh 重新配对。
        </p>
      )}
      {snapshot && (
        <p>
          原始目标：{snapshot.projectId ?? "新建项目"} · {snapshot.name}
          。放弃本地重试不会撤销服务端事务。
        </p>
      )}
      {modal === "归档项目" ? (
        <p>将「{name}」移出项目列表。历史记录和文件将保留。</p>
      ) : (
        <input
          disabled={busy}
          readOnly={!!snapshot}
          autoFocus
          type={auth ? "text" : "password"}
          autoComplete="off"
          placeholder={auth ? "项目名称" : "一次性配对码"}
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={120}
        />
      )}
      {error && <p className="error">{error}</p>}
      <button
        className="primary"
        disabled={busy || (!name.trim() && modal !== "归档项目")}
      >
        {busy ? "处理中…" : snapshot ? "重试原请求" : modal || "连接"}
      </button>
      {auth && (
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            if (snapshot) forget(snapshot);
            setModal("");
            setError("");
          }}
        >
          {snapshot ? "放弃重试" : "取消"}
        </button>
      )}
    </form>
  );
  const logo = (
    <strong>
      <Box /> Game Asset Studio
    </strong>
  );
  if (!auth)
    return (
      <div className="pair">
        {logo}
        {auth === null && !error ? "连接中…" : form}
      </div>
    );
  const title =
    view === 8
      ? "环境与设置"
      : view === 9
        ? "开发验证 · P05 Pilot"
      : view === -1
        ? "我的项目"
        : view === 0
          ? current?.name
          : stages[view - 1];
  return (
    <>
      <aside className="app-sidebar" inert={!!modal}>
        {logo}
        <button
          className={view === -1 ? "on" : ""}
          onClick={() => navigate(-1)}
        >
          <LayoutGrid />
          全部项目
        </button>
        <button
          disabled={!current}
          className={view === 0 ? "on" : ""}
          onClick={() => navigate(0)}
        >
          <Folder />
          <span>{current?.name || "尚未打开项目"}</span>
        </button>
        <small>生产流程</small>
        {stages.map((s, i) => {
          const Icon = icons[i];
          return (
            <button
              disabled={!current}
              key={s}
              className={view === i + 1 ? "on" : ""}
              onClick={() => navigate(i + 1)}
            >
              <Icon />
              {s}
            </button>
          );
        })}
        <footer>
          <button
            className={view === 8 ? "on" : ""}
            onClick={() => navigate(8)}
          >
            <Settings />
            环境与设置
          </button>
        </footer>
      </aside>
      <main inert={!!modal}>
        <header>
          本地工作区 <ChevronRight />
          {view === 8 ? "系统" : view === -1 ? "项目" : current?.name}
          <em>{busy ? "加载中…" : status}</em>
        </header>
        <article>
          {error && !modal && <p className="error">{error}</p>}
          <div className="line">
            <h1>{title}</h1>
            {view === -1 ? (
              <button className="primary" onClick={() => edit("新建项目")}>
                <Plus />
                新建项目
              </button>
            ) : view === 0 ? (
              <>
                <button onClick={() => edit("重命名")}>
                  <Pencil />
                  重命名
                </button>
                <button onClick={() => edit("归档项目")}>
                  <Archive />
                  归档项目
                </button>
              </>
            ) : view === 8 ? (
              <button disabled={busy} onClick={() => navigate(8)}>
                重新检测
              </button>
            ) : null}
          </div>
          {view === -1 ? (
            projects.length ? (
              projects.map((p) => (
                <button
                  className="row"
                  key={p.project_id}
                  onClick={() =>
                    run(async () => {
                      setCurrent(await api("/projects/" + p.project_id));
                      localStorage.setItem("project", p.project_id);
                      navigate(0);
                    })
                  }
                >
                  <Folder />
                  {p.name}
                  <em>Godot 4 · {p.created_at.slice(0, 10)}</em>
                  <ArrowUpRight />
                </button>
              ))
            ) : (
              <section>
                <Folder />
                <h2>创建第一个游戏项目</h2>
                <p>新项目保存在这台设备上。</p>
              </section>
            )
          ) : view === 8 ? (
            <>
              <p>本地模式 · {location.origin}</p>
              {styleMode && (
                <div className="card mode-card">
                  <p className="kicker">AI 运行模式</p>
                  <h3>{styleMode.mode}</h3>
                  <p>{styleMode.hint}</p>
                </div>
              )}
              {aiProviders && (
                <div className="card">
                  <p className="kicker">AI Provider 配置</p>
                  {Object.entries(aiProviders).map(([name, p]: any) => (
                    <div className="row" key={name}>
                      {name}
                      <em>
                        {p.key_set ? "已配置 Key" : "未配置 Key"} ·{" "}
                        {Object.values(p.models).join(", ") || "无模型"} · {p.proxy || "直连"}
                      </em>
                    </div>
                  ))}
                  <p className="muted">真实收费调用默认关闭；Key 仅服务端保存。</p>
                </div>
              )}
              {blockers && (
                <>
                  <div className="row">
                    FastAPI<em>在线</em>
                  </div>
                  <div className="row">
                    SQLite
                    <em>
                      {blockers.includes("sqlite")
                        ? "读写失败"
                        : blockers.includes("migration")
                          ? "迁移未完成"
                          : "可读写 · 迁移版本 2"}
                    </em>
                  </div>
                  <div className="row">
                    本地文件存储
                    <em>
                      {blockers.includes("storage") ? "读写失败" : "可读写"}
                    </em>
                  </div>
                  <div className="row">
                    本地协调器
                    <em>
                      {blockers.includes("coordinator") ? "锁异常" : "已锁定"}
                    </em>
                  </div>
                </>
              )}
              {tools &&
                Object.entries(tools).map(([key, t]) => (
                  <div key={key} className="row">
                    {key}
                    <em>
                      {t.available ? t.version : t.reason}
                      <br />
                      {t.path}
                    </em>
                  </div>
                ))}
              <p>路径通过 .env 设置。工具检测仅运行 --version。</p>
              <section className="card dev-verify">
                <p className="kicker">开发验证</p>
                <h3>P05 Pilot</h3>
                <p>独立 P05 生产、审核、修改与发布闭环，仅供开发验证。</p>
                <button disabled={!current} onClick={() => navigate(9)}>
                  打开 P05 Pilot
                </button>
              </section>
            </>
          ) : (
            <>
              {view !== 9 && (
                <p>
                  {view === 0
                    ? "项目总览   /   Godot 4   ·   创建于 " +
                      current?.created_at.slice(0, 10) +
                      "   ·   修订 " +
                      current?.row_version
                    : "生产流程   /   0" + view + "  ·  07"}
                </p>
              )}
              {view === 0 && current ? (
                <Overview
                  pid={current.project_id}
                  name={current.name}
                  created_at={current.created_at}
                  onOpen={navigate}
                />
              ) : view === 1 && current ? (
                <Style
                  key={"style" + current.project_id}
                  pid={current.project_id}
                  csrf={csrf}
                  onDirty={setStyleDirty}
                  onEnterScene={() => navigate(2)}
                />
              ) : view === 2 && current ? (
                <Scene
                  key={"scene" + current.project_id}
                  pid={current.project_id}
                  csrf={csrf}
                  onDirty={setSceneDirty}
                  onBackStyle={() => navigate(1)}
                />
              ) : view === 3 && current ? (
                <Extraction
                  key={"extraction" + current.project_id}
                  pid={current.project_id}
                  csrf={csrf}
                  onBackScene={() => navigate(2)}
                />
              ) : view === 9 && current ? (
                <>
                  <p className="dev-note">
                    开发验证入口 · P05 数据不参与通用项目资产统计
                  </p>
                <Pilot
                  key={current.project_id}
                  pid={current.project_id}
                  csrf={csrf}
                    stage={3}
                />
                </>
              ) : (
                <StageEmpty index={view} />
              )}
            </>
          )}
        </article>
      </main>
      {modal && <div className="overlay">{form}</div>}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
