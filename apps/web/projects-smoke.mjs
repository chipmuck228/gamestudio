import { chromium } from "playwright";
import { mkdtempSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";

const root = mkdtempSync(tmpdir() + "/studio-");
const env = { ...process.env, DATA_ROOT: root, PORT: process.env.SMOKE_PORT || "19885" };
function script(op, extra = {}) {
  return execFileSync("scripts/" + op + ".sh", [], { env: { ...env, ...extra }, encoding: "utf8" }).trim();
}
const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
const p = await browser.newPage({ viewport: { width: 1440, height: 920 } });
p.setDefaultTimeout(10000);
const errors = [];
p.on("pageerror", (e) => errors.push(e.message));
const click = (name) => p.getByRole("button", { name, exact: true }).click();
const title = (name) => p.getByRole("heading", { name, exact: true }).first().waitFor();
const chip = (text) => p.locator(".style-chip").filter({ hasText: text });
async function pair() {
  await p.goto("http://127.0.0.1:" + env.PORT);
  await p.locator("input").fill(readFileSync(root + "/pair.key", "utf8"));
  await click("连接");
}
async function createProject(name) {
  await click("全部项目");
  await click("新建项目");
  await p.locator("input").fill(name);
  await p.locator("form button.primary").click();
  await title("你的游戏是什么样的？");
}
async function defineStyle(name, direction) {
  await click("手工创建风格");
  await p.getByLabel("风格名称").fill(name);
  await p.getByLabel("美术方向概述").fill(direction);
  await click("保存为新修订");
  await chip(name).last().click();
  await p.locator(".review-box input").fill("确认");
  p.once("dialog", (d) => d.accept());
  await click("批准此版本");
  await click("选用为项目风格");
  await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
}
async function defineScene(styleName, titleText, briefText) {
  await click("场景参考图");
  await p.locator(".scene-stylebar").waitFor();
  assert.equal((await p.locator(".scene-stylebar h3").innerText()), styleName);
  await click("＋ 新候选（手动）");
  await p.getByLabel("场景标题").fill(titleText);
  await p.locator('input[type="file"]').setInputFiles("tests/scene/fixture.png");
  await p.locator(".scene-image img").waitFor();
  await click("保存为新修订");
  await chip(titleText).last().click();
  await p.locator(".review-box input").fill("确认");
  await click("批准此版本");
  await click("选用为项目场景");
  await chip(titleText).locator(".tag", { hasText: "当前生效" }).waitFor();
}
try {
  script("start");
  await pair();
  await title("创建第一个游戏项目");
  await createProject("项目A");
  await defineStyle("风格A", "暖色街道");
  await defineScene("风格A", "场景A", "");
  await createProject("项目B");
  await defineStyle("风格B", "冷色夜晚");
  await defineScene("风格B", "场景B", "");
  // Overviews reflect distinct contexts
  await click("全部项目");
  await p.locator("button.row").filter({ hasText: "项目A" }).click();
  await p.locator(".project-current").getByText("风格A").waitFor();
  await p.locator(".project-current").getByText("场景A").waitFor();
  await click("全部项目");
  await p.locator("button.row").filter({ hasText: "项目B" }).click();
  await p.locator(".project-current").getByText("风格B").waitFor();
  await p.locator(".project-current").getByText("场景B").waitFor();
  assert.deepEqual(errors, []);
  console.log("two project isolated contexts OK");
} finally {
  await browser.close();
  script("stop");
}
