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
const click = (name) => p.getByRole("button", { name, exact: true }).click();
const title = (name) => p.getByRole("heading", { name, exact: true }).waitFor();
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
  await click("新建项目");
  await p.locator("input").fill("Sakura Town · S1");
  await p.locator("form button.primary").click();
  await title("Sakura Town · S1");
  await click("风格建议");
  await p.getByLabel("风格名称").fill("春日");
  await p.getByLabel("美术方向").fill("樱花与暖色街道");
  await click("保存草稿");
  await click("春日 · #1");
  await p.getByLabel("色彩0").fill("#fbcabc");
  await p.getByLabel("三角面", { exact: true }).fill("2000");
  await click("保存草稿");
  await click("春日 · #2");
  p.on("dialog", (d) => d.accept());
  await p.getByPlaceholder("审核理由").fill("确认性能预算与来源");
  await click("批准此版本");
  await click("设为项目风格");
  const current = () => p.getByText("当前生效 · 春日").waitFor();
  await current();
  await p.reload();
  script("stop");
  script("start");
  await pair();
  await title("Sakura Town · S1");
  await click("风格建议");
  await current();
  await click("春日 · #2");
  await shot("style-manual");
  console.log("manual revision approval selection restart OK");
  if (process.env.STYLE_TEST === "1") {
    const suggest = async () => {
      await p.getByLabel("创意简报").fill("春日小镇，正交镜头");
      await click("请求风格建议");
    };
    await suggest();
    await click("Synthetic · 春光 · #4");
    await p.getByLabel("风格名称").fill("新春");
    await click("保存草稿");
    await click("新春 · #5");
    await p.getByPlaceholder("审核理由").fill("测试确认");
    await click("批准此版本");
    await p.getByRole("button", { name: "设为项目风格" }).waitFor();
    await suggest();
    await click("Synthetic · 春光 · #7");
    await current();
    await click("新春 · #5");
    await p.getByRole("button", { name: "设为项目风格" }).waitFor();
    await shot("style-synthetic");
    console.log(
      "synthetic draft edit approval and independent second draft OK",
    );
  }
} finally {
  await browser.close();
  script("stop");
}
