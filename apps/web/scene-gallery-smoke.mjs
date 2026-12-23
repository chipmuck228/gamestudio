import { chromium } from "playwright";
import { mkdtempSync, readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";

const root = mkdtempSync(tmpdir() + "/studio-");
const env = { ...process.env, DATA_ROOT: root, PORT: process.env.SMOKE_PORT || "19886" };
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
async function style(name, direction) {
  if (await p.getByRole("button", { name: "手工创建风格", exact: true }).count())
    await click("手工创建风格");
  else await click("＋ 新方向");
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
async function scene(name) {
  await click("场景参考图");
  await click("＋ 新候选（手动）");
  await p.getByLabel("场景标题").fill(name);
  await p.locator('input[type="file"]').setInputFiles("tests/scene/fixture.png");
  await p.locator(".scene-image img").waitFor();
  await click("保存为新修订");
  await chip(name).last().click();
  await p.locator(".review-box input").fill("确认");
  await click("批准此版本");
  await click("选用为项目场景");
  await chip(name).locator(".tag", { hasText: "当前生效" }).waitFor();
}
try {
  script("start");
  await pair();
  await click("新建项目");
  await p.locator("input").fill("Gallery");
  await p.locator("form button.primary").click();
  await title("你的游戏是什么样的？");
  await style("风格A", "暖色");
  await scene("图A1");
  await click("风格建议");
  await style("风格B", "冷色");
  await scene("图B1");
  await click("风格建议");
  // select style A again
  await chip("风格A").last().click();
  await click("选用为项目风格");
  await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
  await click("场景参考图");
  await chip("图A1").locator(".tag", { hasText: "当前生效" }).waitFor();
  assert.equal(await chip("图B1").count(), 0);
  await p.reload();
  await click("场景参考图");
  await chip("图A1").locator(".tag", { hasText: "当前生效" }).waitFor();
  assert.deepEqual(errors, []);
  console.log("style-scoped scene gallery isolation and restore OK");
} finally {
  await browser.close();
  script("stop");
}
