import React from "react";
import { Boxes } from "lucide-react";

export type StageMeta = {
  title: string;
  purpose: string;
  inputs: string[];
  outputs: string[];
  prerequisite: string;
  status: string;
};

export const stageMeta: StageMeta[] = [
  {
    title: "风格建议",
    purpose: "把创作意图沉淀为一套可复用的美术方向。",
    inputs: ["自然语言创作意图"],
    outputs: ["已批准并选定的美术风格"],
    prerequisite: "无",
    status: "已实现",
  },
  {
    title: "场景参考图",
    purpose: "基于已选定的风格生成或导入场景参考。",
    inputs: ["已选定的美术风格", "场景创作意图"],
    outputs: ["已批准的参考图与镜头说明"],
    prerequisite: "选定美术风格",
    status: "尚未实现",
  },
  {
    title: "资产提取",
    purpose: "从场景中识别资产清单、尺寸与实例关系。",
    inputs: ["已批准的场景参考"],
    outputs: ["资产清单与规格"],
    prerequisite: "场景参考已批准",
    status: "尚未实现",
  },
  {
    title: "模型计划与参考视图",
    purpose: "为每个资产制定建模计划与参考视图。",
    inputs: ["已批准的资产规格"],
    outputs: ["建模计划与参考视图"],
    prerequisite: "资产规格已批准",
    status: "尚未实现",
  },
  {
    title: "Blender 模型构建",
    purpose: "按计划在隔离环境构建并导出 GLB。",
    inputs: ["已批准的建模计划"],
    outputs: ["可编辑模型与 GLB 产物"],
    prerequisite: "建模计划已批准",
    status: "尚未实现",
  },
  {
    title: "人工修改与审核",
    purpose: "人工修改、技术/视觉 QA 与模型批准。",
    inputs: ["模型产物"],
    outputs: ["已批准模型修订"],
    prerequisite: "模型构建完成",
    status: "尚未实现",
  },
  {
    title: "资产库与版本存储",
    purpose: "发布不可变资产版本并建立资产库。",
    inputs: ["已批准模型与审批证据"],
    outputs: ["已发布资产版本"],
    prerequisite: "模型已批准",
    status: "尚未实现",
  },
];

export function StageEmpty({ index }: { index: number }) {
  const meta = stageMeta[index - 1];
  return (
    <section className="stage-empty">
      <div className="stage-hero">
        <Boxes />
        <div>
          <h2>{meta.title}</h2>
          <p>{meta.purpose}</p>
        </div>
      </div>
      <dl className="stage-facts">
        <div>
          <dt>开发状态</dt>
          <dd>{meta.status}</dd>
        </div>
        <div>
          <dt>前置条件</dt>
          <dd>{meta.prerequisite}</dd>
        </div>
        <div>
          <dt>所需输入</dt>
          <dd>{meta.inputs.join(" · ")}</dd>
        </div>
        <div>
          <dt>预期产出</dt>
          <dd>{meta.outputs.join(" · ")}</dd>
        </div>
      </dl>
      <p className="stage-note">
        该阶段尚未在产品中开放，当前没有可执行的生成能力。
      </p>
    </section>
  );
}
