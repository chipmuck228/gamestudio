import { chromium } from "playwright";
import { mkdtempSync, readFileSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";

const root = mkdtempSync(tmpdir() + "/studio-");
const env = {
  ...process.env,
  DATA_ROOT: root,
  PORT: process.env.SMOKE_PORT || "19881",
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
const pageErrors = [];
p.on("pageerror", (e) => pageErrors.push(e.message));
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
mkdirSync("docs/phases/screens", { recursive: true });
p.on("pageerror", (e) => console.log(e.message));
p.on("response", (r) => {
  if (r.status() >= 400) console.log(r.url(), r.status());
});
try {
  script("start");
  await pair();
  await title("创建第一个游戏项目");
  for (const width of [1280, 1440, 1920]) {
    await p.setViewportSize({ width, height: 900 });
    assert.equal(await p.locator(".app-sidebar").isVisible(), true);
    assert.equal(
      await p.getByRole("button", { name: "全部项目" }).isVisible(),
      true,
    );
    await click("全部项目");
    await title("我的项目");
  }
  await p.setViewportSize({ width: 1440, height: 920 });
  await click("新建项目");
  await p.locator("input").fill("Sakura Town · S1");
  await p.locator("form button.primary").click();
  await title("你的游戏是什么样的？");
  await shot("style-empty");
  console.log("new project guides into style workspace OK");
  await click("全部项目");

  const calls = [];
  p.on("request", (req) => {
    if (req.url().includes("/api/v1/projects/")) calls.push(req.url());
  });
  for (let i = 0; i < 3; i++) {
    calls.length = 0;
    await click("风格建议");
    await title("你的游戏是什么样的？");
    assert.equal(await p.locator(".direction").count(), 1);
    assert.equal(await p.locator(".pilot").count(), 0);
    assert.equal(calls.length, 1);
    assert.ok(calls[0].endsWith("/styles"));
    if (i === 2) break;
    await click("资产提取");
    await title("资产提取");
    assert.equal(await p.locator(".stage-empty").count(), 1);
    assert.equal(await p.locator(".pilot").count(), 0);
    if (i === 1) {
      await p.reload();
      await title("Sakura Town · S1");
    }
  }
  console.log("exclusive routing and independent stage pages OK");

  await click("手工创建风格");
  await p.getByLabel("风格名称").fill("春日");
  await p.getByLabel("美术方向概述").fill("樱花与暖色街道");
  await click("保存为新修订");
  await chip("春日").first().waitFor();
  await chip("春日").last().click();
  await p.getByText("高级设置 · 性能预算").click();
  await p.getByLabel("三角面", { exact: true }).fill("2000");
  await click("保存为新修订");
  await chip("春日").nth(1).waitFor();
  await chip("春日").last().click();
  await p.locator(".review-box input").fill("确认性能预算与来源");
  p.once("dialog", (d) => d.accept());
  await click("批准此版本");
  await click("选用为项目风格");
  await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
  await click("＋ 新方向");
  await p.getByLabel("风格名称").fill("夏夜");
  await p.getByLabel("美术方向概述").fill("蓝紫夜色街道");
  await click("保存为新修订");
  await chip("夏夜").first().waitFor();
  await chip("夏夜").last().click();
  const paletteCount = await p.locator(".swatches input[type=color]").count();
  await click("＋ 色彩");
  assert.equal(
    await p.locator(".swatches input[type=color]").count(),
    paletteCount + 1,
  );
  await click("移除末色");
  assert.equal(
    await p.locator(".swatches input[type=color]").count(),
    paletteCount,
  );
  await p.locator(".advanced").evaluate((el) => el.setAttribute("open", ""));
  const budgetCount = await p.locator(".advanced .strip").count();
  await click("＋ 分类");
  assert.equal(
    await p.locator(".advanced .strip").count(),
    budgetCount + 1,
  );
  await p
    .getByLabel("对比历史版本")
    .selectOption({ index: 1 });
  await p.locator(".diff-line").first().waitFor();
  await chip("春日").locator(".tag", { hasText: "当前生效" }).waitFor();
  await chip("夏夜").locator(".tag", { hasText: "草稿" }).waitFor();
  // revoke overwrites approve in list/detail status
  p.once("dialog", (d) => d.accept());
  await chip("春日").last().click();
  await p.locator(".review-box input").fill("撤销原因");
  await click("撤销批准");
  await chip("春日").locator(".tag", { hasText: "已撤销批准" }).waitFor();
  await p.locator(".review-box input").fill("重新批准");
  p.once("dialog", (d) => d.accept());
  await click("批准此版本");
  await click("选用为项目风格");
  await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
  // dirty protection: cancel keeps edits, accept switches
  await chip("夏夜").last().click();
  const budgetBefore = await p.locator(".advanced .strip").count();
  await p.locator(".advanced").evaluate((el) => el.setAttribute("open", ""));
  await click("＋ 分类");
  p.once("dialog", (d) => d.dismiss());
  await chip("春日").last().click();
  assert.equal(await p.getByLabel("风格名称").inputValue(), "夏夜");
  assert.equal(
    await p.locator(".advanced .strip").count(),
    budgetBefore + 1,
  );
  p.once("dialog", (d) => d.accept());
  await chip("春日").last().click();
  await chip("春日").locator(".tag", { hasText: "当前生效" }).waitFor();
  await p.reload();
  script("stop");
  script("start");
  await pair();
  await title("Sakura Town · S1");
  await click("风格建议");
  await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
  await shot("style-manual");
  console.log("manual revision approval selection restart OK");

  if (process.env.STYLE_TEST === "1") {
    const generate = async () => {
      await p.getByLabel("生成建议简报").fill("春日小镇，正交镜头");
      await click("生成建议");
    };
    let requests = 0;
    await p.route("**/styles/suggest", async (route) => {
      requests++;
      await route.fetch();
      await route.abort("connectionreset");
    });
    await generate();
    await p.getByText(/已登记 ·/).waitFor();
    await p.reload();
    await title("Sakura Town · S1");
    await click("风格建议");
    await p.getByText(/已登记 ·/).waitFor();
    assert.equal(requests, 1);
    assert.ok(
      await p
        .locator(".style-list-head button")
        .filter({ hasText: "待核对" })
        .isDisabled(),
    );
    assert.ok(
      await p.locator(".style-chip").first().isDisabled(),
    );
    await p.unroute("**/styles/suggest");
    p.once("dialog", (d) => d.accept());
    await click("放弃本地记录");
    console.log("lost response reconciled after reload without replay");

    await p.reload();
    await title("Sakura Town · S1");
    await click("风格建议");
    await chip("Synthetic · 春光").first().waitFor();
    await p.locator(".jobs-panel").waitFor();
    assert.equal(
      await p.locator(".jobs-panel summary").isVisible(),
      true,
    );
    await chip("Synthetic · 春光").last().click();
    await shot("style-synthetic-proposal");
    await p.getByLabel("风格名称").fill("新春");
    await click("保存为新修订");
    await chip("新春").last().click();
    await p.locator(".review-box input").fill("测试确认");
    p.once("dialog", (d) => d.accept());
    await click("批准此版本");
    await click("选用为项目风格");
    await p.locator(".tag", { hasText: "当前生效" }).first().waitFor();
    const chipCount = await p.locator(".style-chip").count();
    await generate();
    await p.locator(".style-chip").nth(chipCount).waitFor();
    await shot("style-synthetic");
    console.log(
      "synthetic generate edit approve select and independent second draft OK",
    );
  }
  assert.deepEqual(pageErrors, []);
} finally {
  await browser.close();
  script("stop");
}
