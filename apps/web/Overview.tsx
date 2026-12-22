import React, { useEffect, useState } from "react";
import { ArrowRight, Palette, Folder } from "lucide-react";

export function Overview({
  pid,
  name,
  created_at,
  onContinue,
}: {
  pid: string;
  name: string;
  created_at: string;
  onContinue: () => void;
}) {
  const [s, set] = useState<any>();
  const [err, setErr] = useState("");
  useEffect(() => {
    fetch("/api/v1/projects/" + pid + "/styles")
      .then((r) => {
        if (!r.ok) throw Error("读取失败");
        return r.json();
      })
      .then(set)
      .catch((e) => setErr(e.message));
  }, [pid]);
  if (!s) return <p>{err || "正在读取项目总览…"}</p>;
  const profiles = s.history.filter((x: any) => x.ref.kind === "style_profile");
  const current = s.history.find(
    (x: any) => x.ref.revision_id === s.current?.revision_id,
  );
  const styleCount = Object.keys(s.heads).length;
  const stageDone = !!current;
  return (
    <div className="overview">
      <div className="overview-grid">
        <section className="card hero">
          <p className="kicker">项目总览</p>
          <h2>{name}</h2>
          <p>
            Godot 4 · 创建于 {created_at.slice(0, 10)} · 项目 ID {pid}
          </p>
          <button className="primary" onClick={onContinue}>
            继续创作 <ArrowRight />
          </button>
        </section>
        <section className="card">
          <p className="kicker">当前有效美术风格</p>
          {current ? (
            <div className="current-style">
              <Palette />
              <div>
                <h3>{current.record.payload.name}</h3>
                <p>{current.record.payload.art_direction}</p>
                <div className="mini-swatches">
                  {current.record.payload.palette.map((c: string) => (
                    <i key={c} style={{ background: c }} />
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <p className="muted">尚未选定美术风格。</p>
          )}
        </section>
        <section className="card">
          <p className="kicker">创作进度</p>
          <div className="counts">
            <div>
              <b>{styleCount}</b>
              <span>美术风格</span>
            </div>
            <div>
              <b>0</b>
              <span>场景</span>
            </div>
            <div>
              <b>0</b>
              <span>资产</span>
            </div>
          </div>
          <p className="muted">
            仅统计通用创作流程；开发验证的 P05 数据不计入。
          </p>
        </section>
      </div>
      <section className="card roadmap">
        <p className="kicker">七阶段生产流程</p>
        {[
          ["风格建议", stageDone ? "已完成" : "待创作"],
          ["场景参考图", "待开放"],
          ["资产提取", "待开放"],
          ["模型计划与参考视图", "待开放"],
          ["Blender 模型构建", "待开放"],
          ["人工修改与审核", "待开放"],
          ["资产库与版本存储", "待开放"],
        ].map(([label, state], i) => (
          <div className="road-row" key={label}>
            <i>{i + 1}</i>
            <b>{label}</b>
            <em>{state}</em>
          </div>
        ))}
      </section>
      <p className="overview-next">
        {stageDone
          ? "美术风格已就绪。下一阶段「场景参考图」尚未实现，请在左侧查看后续阶段说明。"
          : "从「美术风格」开始，描述你的游戏并生成或手工创建方向。"}
      </p>
    </div>
  );
}
