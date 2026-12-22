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
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [projects, setProjects] = useState<Project[]>([]),
    [current, setCurrent] = useState<Project>(),
    [view, setView] = useState(-1);
  const [modal, setModal] = useState(""),
    [name, setName] = useState(""),
    [tools, setTools] = useState<Record<string, Tool>>(),
    [status, setStatus] = useState("");
  async function api(
    path: string,
    method = "GET",
    data?: unknown,
    etag?: number,
  ) {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      "X-CSRF-Token": csrf,
      "Idempotency-Key": crypto.randomUUID(),
    };
    if (path === "/pair") headers["X-Pair"] = name.trim();
    if (etag !== undefined) headers["If-Match"] = '"' + etag + '"';
    const res = await fetch(path, {
      method,
      headers,
      body: JSON.stringify(data),
    });
    if (res.status === 401) {
      setAuth(false);
      setModal("");
      setName("");
      throw Error("请使用有效的一次性配对码");
    }
    if (!res.ok && path != "/ready")
      throw Error(
        res.status === 409
          ? "项目已更新，请刷新后重试"
          : res.status === 422
            ? "请检查输入格式"
            : "请求失败 · " + res.status,
      );
    return res.status === 204 ? null : res.json();
  }
  async function run(fn: () => Promise<void>) {
    setError("");
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(
        e instanceof TypeError
          ? "连接失败，请检查本地服务"
          : (e as Error).message,
      );
    } finally {
      setBusy(false);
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
    setStatus("检测中");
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
      await load();
    });
  }, []);
  function navigate(i: number) {
    setView(i);
    setError("");
    if (i === 8)
      run(async () => {
        setTools(undefined);
        await check();
        setTools(await api("/capabilities"));
      });
  }
  function edit(action: string) {
    setName(action === "重命名" ? current!.name : "");
    setModal(action);
    setError("");
  }
  function save() {
    run(async () => {
      if (!auth) {
        csrf = (await api("/pair", "POST")).csrf;
        setName("");
        setAuth(true);
        await load();
        return;
      }
      const path = "/projects/" + current?.project_id;
      const result =
        modal === "新建项目"
          ? await api("/projects", "POST", { name, target: "godot4" })
          : modal === "重命名"
            ? await api(path, "PATCH", {
                name,
                expected_row_version: current!.row_version,
              })
            : await api(path, "DELETE", undefined, current!.row_version);
      setModal("");
      await load(result?.project_id ?? null);
    });
  }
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
          打开启动脚本提示的 pair.key
          文件，粘贴一次性配对码。已使用时请重启服务。
        </p>
      )}
      {modal === "归档项目" ? (
        <p>将「{current?.name}」移出项目列表。历史记录和文件将保留。</p>
      ) : (
        <input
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
        {busy ? "处理中…" : modal || "连接"}
      </button>
      {auth && (
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            setModal("");
            setError("");
          }}
        >
          取消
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
      : view === -1
        ? "我的项目"
        : view === 0
          ? current?.name
          : stages[view - 1];
  return (
    <>
      <aside>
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
      <main>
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
                          : "可读写 · 迁移版本 1"}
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
            </>
          ) : (
            <>
              <p>
                {view === 0
                  ? "项目概览   /   Godot 4   ·   创建于 " +
                    current?.created_at.slice(0, 10) +
                    "   ·   修订 " +
                    current?.row_version
                  : "生产流程   /   0" + view + "  ·  07"}
              </p>
              <section>
                <Boxes />
                <h2>{view === 0 ? "资产工作区" : "此阶段尚未开放"}</h2>
                <p>
                  {view === 0
                    ? "暂无资产，模型预览将在后续阶段开放。"
                    : "当前版本支持项目管理与环境检测。"}
                </p>
              </section>
              {view === 0 && (
                <div className="row">
                  项目 ID<em>{current?.project_id}</em>
                </div>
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
