import React, { useEffect, useState } from "react";
import { ArrowRight, Palette, Image } from "lucide-react";

const stages = [
  "风格建议",
  "场景参考图",
  "资产提取",
  "模型计划与参考视图",
  "Blender 模型构建",
  "人工修改与审核",
  "资产库与版本存储",
];

export function Overview({
  pid,
  name,
  created_at,
  onOpen,
}: {
  pid: string;
  name: string;
  created_at: string;
  onOpen: (stage: number) => void;
}) {
  const [styles, setStyles] = useState<any>();
  const [scenes, setScenes] = useState<any>();
  const [err, setErr] = useState("");
  useEffect(() => {
    Promise.all([
      fetch("/api/v1/projects/" + pid + "/styles").then((r) => r.json()),
      fetch("/api/v1/projects/" + pid + "/scenes").then((r) => r.json()),
    ])
      .then(([a, b]) => {
        setStyles(a);
        setScenes(b);
      })
      .catch((e) => setErr(e.message));
  }, [pid]);
  if (!styles || !scenes) return <p>{err || "正在读取项目总览…"}</p>;
  const styleCurrent = styles.current
    ? styles.history.find((x: any) => x.ref.revision_id === styles.current.revision_id)
    : null;
  const sceneCurrent = scenes.current_valid ? scenes.current : null;
  const sceneItem = sceneCurrent
    ? scenes.history.find((x: any) => x.ref.revision_id === sceneCurrent.revision_id)
    : null;
  const styleCount = Object.keys(styles.heads).length;
  const sceneCount = Object.keys(scenes.heads).length;
  const stageStates = [
    styleCurrent ? "已完成" : "待创作",
    sceneCurrent ? "已完成" : styleCurrent ? "待创作" : "未开放",
    "未开放",
    "未开放",
    "未开放",
    "未开放",
    "未开放",
  ];
  const next = !styleCurrent ? 1 : !sceneCurrent ? 2 : 3;
  return (
    <div className="overview">
      <section className="card project-shell">
        <div className="project-hero">
          <p className="kicker">项目总览</p>
          <h2>{name}</h2>
          <p>Godot 4 · 创建于 {created_at.slice(0, 10)} · {pid}</p>
          <button className="primary" onClick={() => onOpen(next)}>
            继续创作 <ArrowRight />
          </button>
        </div>
        <div className="project-current">
          <div className="current-block">
            <p className="kicker">当前项目风格</p>
            {styleCurrent ? (
              <div className="current-style">
                <Palette />
                <div>
                  <h3>{styleCurrent.record.payload.name}</h3>
                  <p>{styleCurrent.record.payload.art_direction}</p>
                  <div className="mini-swatches">
                    {styleCurrent.record.payload.palette.map((c: string) => (
                      <i key={c} style={{ background: c }} />
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <p className="muted">尚未选定项目风格。</p>
            )}
          </div>
          <div className="current-block">
            <p className="kicker">当前有效场景</p>
            {sceneItem ? (
              <div className="current-style">
                <Image />
                <div>
                  <h3>{sceneItem.record.payload.title}</h3>
                  <p>{sceneItem.record.payload.prompt}</p>
                </div>
              </div>
            ) : (
              <p className="muted">尚未选定场景参考图。</p>
            )}
          </div>
          <div className="current-block">
            <p className="kicker">真实进度</p>
            <div className="counts">
              <div><b>{styleCount}</b><span>风格</span></div>
              <div><b>{sceneCount}</b><span>场景候选</span></div>
              <div><b>0</b><span>资产</span></div>
            </div>
          </div>
        </div>
      </section>
      <section className="card roadmap">
        <p className="kicker">七阶段生产流程</p>
        {stages.map((label, i) => (
          <button className="road-row" key={label} onClick={() => onOpen(i + 1)}>
            <i>{i + 1}</i>
            <b>{label}</b>
            <em>{stageStates[i]}</em>
            <ArrowRight />
          </button>
        ))}
        <p className="muted">P05 Pilot 为独立开发验证入口，不参与通用生产统计。</p>
      </section>
    </div>
  );
}
