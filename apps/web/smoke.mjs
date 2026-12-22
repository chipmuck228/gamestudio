import { chromium } from "playwright";
import { mkdtempSync, readFileSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";
const root = mkdtempSync(tmpdir() + "/studio-");
const env = { ...process.env, DATA_ROOT: root, PORT: "8766" };
function script(op, extra = {}) {
  return execFileSync("scripts/" + op + ".sh", [], {
    env: { ...env, ...extra },
    encoding: "utf8",
  }).trim();
}
const browser = await chromium.launch({
  executablePath: process.env.CHROME_BIN,
});
const p = await browser.newPage({ viewport: { width: 1440, height: 920 } });
p.setDefaultTimeout(10000);
const click = (name) => p.getByRole("button", { name, exact: true }).click();
const title = (name) => p.getByRole("heading", { name, exact: true }).waitFor();
const shot = (name) =>
  p.screenshot({ path: "docs/phases/screens/" + name + ".png" });
async function pair() {
  await p.goto("http://127.0.0.1:8766");
  await p.locator("input").fill(readFileSync(root + "/pair.key", "utf8"));
  await click("连接");
}
mkdirSync("docs/phases/screens", { recursive: true });
try {
  const started = script("start");
  assert.equal(script("start"), started);
  assert.equal(script("status"), started);
  assert.throws(() => script("start", { PORT: "8767" }));
  assert.throws(() => script("start", { DATA_ROOT: root + "/second" }));
  assert.throws(() => script("start", { HOST: "0.0.0.0" }));
  console.log("instance checks OK");
  await pair();
  await click("新建项目");
  await p.locator("input").fill("Sakura Town · 测试");
  await p.locator("form button.primary").click();
  await title("Sakura Town · 测试");
  await click("全部项目");
  await shot("projects");
  await p.locator("button.row").first().click();
  await click("重命名");
  await p.locator("input").fill("Sakura Town · 重启测试");
  await p.locator("form button.primary").click();
  await title("Sakura Town · 重启测试");
  await p.reload();
  await title("Sakura Town · 重启测试");
  script("stop");
  script("start");
  await pair();
  await title("Sakura Town · 重启测试");
  await p.getByText("服务就绪").waitFor();
  await shot("overview");
  for (const name of [
    "风格建议",
    "场景参考图",
    "资产提取",
    "模型计划与参考视图",
    "Blender 模型构建",
    "人工修改与审核",
    "资产库与版本存储",
  ]) {
    await click(name);
    await title(name);
    await title("此阶段尚未开放");
  }
  await click("环境与设置");
  await p.locator(".row").nth(5).waitFor();
  console.log(await p.locator("article").innerText());
  await shot("environment");
  await click("Sakura Town · 重启测试");
  await click("归档项目");
  await p.locator("form button.primary").click();
  await title("创建第一个游戏项目");
  script("stop");
  const record = execFileSync(
    ".venv/bin/python",
    [
      "-c",
      "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('select name,row_version,archived from projects').fetchall())",
      root + "/studio.sqlite",
    ],
    { encoding: "utf8" },
  ).trim();
  assert.equal(record, "[('Sakura Town · 重启测试', 2, 1)]");
  console.log("archive preserved", record);
} finally {
  await browser.close();
  script("stop");
}
