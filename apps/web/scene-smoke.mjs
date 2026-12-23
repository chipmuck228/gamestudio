import { chromium } from "playwright";
import { mkdtempSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";

const root = mkdtempSync(tmpdir() + "/studio-");
const env = {
  ...process.env,
  DATA_ROOT: root,
  PORT: process.env.SMOKE_PORT || "19884",
};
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
const errors = [];
p.on("pageerror", (e) => errors.push(e.message));
const click = (name) => p.getByRole("button", { name, exact: true }).click();
const title = (name) =>
  p.getByRole("heading", { name, exact: true }).first().waitFor();
const chip = (text) => p.locator(".style-chip").filter({ hasText: text });
const shot = (name) =>
  process.env.SCREENSHOTS &&
  p.screenshot({ path: "docs/phases/screens/" + name + ".png" });
async function pair() {
  await p.goto("http://127.0.0.1:" + env.PORT);
  await p.locator("input").fill(readFileSync(root + "/pair.key", "utf8"));
  await click("连接");
}
try {
  script("start");
  await pair();
  await title("创建第一个游戏项目");
  await click("新建项目");
  await p.locator("input").fill("Scene Test");
  await p.locator("form button.primary").click();
  await title("你的游戏是什么样的？");
  await click("手工创建风格");
  await p.getByLabel("风格名称").fill("春日");
  await p.getByLabel("美术方向概述").fill("樱花街道");
  await click("保存为新修订");
  await chip("春日").first().waitFor();
  await chip("春日").last().click();
  await p.locator(".review-box input").fill("确认");
  p.once("dialog", (d) => d.accept());
  await click("批准此版本");
  await click("选用为项目风格");
  await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
  await click("场景参考图");
  await title("场景参考图");
  await click("＋ 新候选（手动）");
  await p.getByLabel("场景标题").fill("街角清晨");
  await p.getByLabel("正向提示词").fill("暖色街道，正交镜头");
  await p.locator('input[type="file"]').setInputFiles("tests/scene/fixture.png");
  await p.locator(".scene-image img").waitFor();
  assert.ok(
    (await p.locator(".scene-image img").evaluate((img) => img.naturalWidth)) > 0,
  );
  await click("保存为新修订");
  await chip("街角清晨").first().waitFor();
  await chip("街角清晨").last().click();
  await p.locator(".review-box input").fill("确认场景");
  await click("批准此版本");
  await click("选用为项目场景");
  await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
  await shot("scene");
  await p.reload();
  await title("Scene Test");
  await click("场景参考图");
  await chip("街角清晨").locator(".tag", { hasText: "当前生效" }).waitFor();
  assert.deepEqual(errors, []);
  console.log("manual scene upload approve select restart OK");
  if (process.env.SCENE_TEST === "1") {
    await p.getByLabel("场景创作简报").fill("黄昏街道");
    await click("生成候选图");
    await chip("合成测试 · 黄昏街道").first().waitFor();
    await chip("合成测试 · 黄昏街道").last().click();
    await p.waitForFunction(() => {
      const img = document.querySelector(".scene-image img");
      return !!img && img.complete && img.naturalWidth > 0;
    });
    await p.locator(".review-box input").fill("确认合成场景");
    await click("批准此版本");
    await click("选用为项目场景");
    await chip("合成测试 · 黄昏街道")
      .locator(".tag", { hasText: "当前生效" })
      .waitFor();
    await p.reload();
    await title("Scene Test");
    await click("场景参考图");
    await chip("合成测试 · 黄昏街道")
      .locator(".tag", { hasText: "当前生效" })
      .waitFor();
    console.log("synthetic scene generate auto-refresh approve select restart OK");
  }
} finally {
  await browser.close();
  script("stop");
}
