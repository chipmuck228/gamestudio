import { chromium } from "playwright";
import { mkdtempSync, readFileSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";
const root = mkdtempSync(tmpdir() + "/studio-");
const env = {
  ...process.env,
  DATA_ROOT: root,
  PORT: process.env.SMOKE_PORT || "19877",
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
p.setDefaultTimeout(30000);
const click = (name) => p.getByRole("button", { name, exact: true }).click();
const title = (name) =>
  p.getByRole("heading", { name, exact: true }).first().waitFor();
const shot = (name) =>
  process.env.SCREENSHOTS &&
  p.screenshot({ path: "docs/phases/screens/" + name + ".png" });
async function pair() {
  await p.goto("http://127.0.0.1:" + env.PORT);
  await p.locator("input").fill(readFileSync(root + "/pair.key", "utf8"));
  await click("连接");
}
console.log(root);
p.on("pageerror", (e) => console.log(e.message));
p.on("response", async (r) => {
  if (r.url().includes("/api/v1") && !r.ok())
    console.log(r.status(), await r.text());
});
async function approval(label) {
  const btn = p.getByRole("button", { name: "批准" + label, exact: true });
  await btn.waitFor();
  await p
    .locator(".pilot input[placeholder]")
    .fill("Isolated regression only · authored dimensions, no extra views");
  await p.locator(".pilot input[type=checkbox]").check();
  await btn.click();
  await btn.waitFor({ state: "hidden" });
}
async function openPilot() {
  await click("环境与设置");
  await click("打开 P05 Pilot");
  await title("P05 · 红色自动售货机");
}
try {
  script("start");
  await pair();
  await click("新建项目");
  await p.locator("input").fill("P05 · isolated test");
  await p.locator("form button.primary").click();
  await title("风格建议");
  await openPilot();
  await click("创建 P05 草稿");
  for (const label of ["风格", "场景", "资产清单", "规格", "建模计划"])
    await approval(label);
  console.log("input flow OK");
  await click("提交 Blender 构建");
  await p.getByText(/三角面 · XYZ/).waitFor();
  for (const name of [
    "正面",
    "右侧",
    "顶部",
    "包围盒",
    "线框",
    "线框",
    "包围盒",
    "透视",
  ])
    await click(name);
  await p.locator(".studio").scrollIntoViewIfNeeded();
  await shot("pilot");
  await p.locator(".pilot input[placeholder]").fill("Isolated test: revise");
  await click("request_changes");
  await p
    .getByText(/review_asset_revision/)
    .first()
    .waitFor({ state: "attached", timeout: 500 })
    .catch(() => {});
  await click("提交 Blender 构建");
  await p
    .locator("summary")
    .filter({ hasText: "build · succeeded" })
    .nth(1)
    .waitFor();
  await click("创建人工编辑副本");
  const relative = await p
    .locator(".pilot p")
    .filter({ hasText: "working/manual/" })
    .innerText();
  const copy = root + "/" + relative;
  execFileSync(
    env.BLENDER_PATH || "/Applications/Blender.app/Contents/MacOS/Blender",
    [
      "-b",
      "--factory-startup",
      "--disable-autoexec",
      copy,
      "--python-exit-code",
      "1",
      "--python",
      "tests/pilot/edit_copy.py",
    ],
    { env: { HOME: root, PATH: "/usr/bin:/bin" } },
  );
  p.once("dialog", (dialog) => dialog.accept("Isolated copy recolor"));
  await click("提交人工修订");
  await p
    .getByText(/· manual_edit/)
    .first()
    .waitFor();
  console.log("manual QA revision OK");
  await approval("模型");
  await click("准备发布候选");
  await approval("发布");
  script("stop");
  execFileSync("cp", ["-R", root, root + "-prepared"]);
  script("start");
  await pair();
  await title("P05 · isolated test");
  await openPilot();
  await click("正式发布");
  await title("正式资产库");
  await p
    .getByText(/"state": "published"/)
    .first()
    .waitFor();
  script("stop");
  script("start");
  await pair();
  await title("P05 · isolated test");
  await openPilot();
  await title("正式资产库");
  console.log("publication survives restart");
} catch (e) {
  console.log((await p.locator("body").innerText()).slice(-1100));
  throw e;
} finally {
  await browser.close();
  script("stop");
}
