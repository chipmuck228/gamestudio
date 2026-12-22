import { chromium } from "playwright";
import { mkdtempSync, readFileSync, mkdirSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import assert from "node:assert/strict";
const root = mkdtempSync(tmpdir() + "/studio-");
const env = {
  ...process.env,
  DATA_ROOT: root,
  PORT: process.env.SMOKE_PORT || "18766",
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
try {
  const started = script("start");
  assert.equal(script("start"), started);
  assert.equal(script("status"), started);
  assert.throws(() => script("start", { PORT: String(Number(env.PORT) + 1) }));
  assert.throws(() => script("start", { DATA_ROOT: root + "/second" }));
  assert.throws(() => script("start", { HOST: "0.0.0.0" }));
  console.log("instance checks OK");
  await pair();
  await title("创建第一个游戏项目");
  script("pair");
  assert.equal(script("status").split("\n")[0], started.split("\n")[0]);
  await p.context().clearCookies();
  await pair();
  await title("创建第一个游戏项目");
  const attempts = [];
  const intercept = async (route) => {
    const request = route.request();
    if (request.method() !== "POST") return route.continue();
    attempts.push([request.headers()["idempotency-key"], request.postData()]);
    const response = await route.fetch();
    assert.equal(response.status(), 201);
    if (attempts.length === 1) return route.abort("connectionreset");
    await route.fulfill({ response });
  };
  await p.route("**/projects", intercept);
  await click("新建项目");
  await p.locator("input").fill("Sakura Town · 测试");
  await p.locator("form").evaluate((form) => {
    form.requestSubmit();
    form.requestSubmit();
  });
  await p.getByText(/网络中断或超时/).waitFor();
  assert.equal(attempts.length, 1);
  await p.reload();
  await p.getByText(/上次写入结果未知/).waitFor();
  await p.locator("form button.primary").click();
  await title("Sakura Town · 测试");
  await click("全部项目");
  await shot("projects");
  assert.equal(attempts.length, 2);
  assert.deepEqual(attempts[0], attempts[1]);
  assert.equal(await p.locator("button.row").count(), 1);
  await p.unroute("**/projects", intercept);
  console.log("re-pair, double submit, lost response and reload retry OK");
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
  script("start");
  await pair();
  for (const name of ["First", "Second"]) {
    await click("全部项目");
    await click("新建项目");
    await p.locator("input").fill(name);
    await p.locator("form button.primary").click();
    await title(name);
  }
  await click("全部项目");
  let release, arrived;
  const hold = new Promise((resolve) => (release = resolve));
  const received = new Promise((resolve) => (arrived = resolve));
  await p.route("**/projects/*", async (route) => {
    const response = await route.fetch();
    if ((await response.json()).name === "First") {
      arrived();
      await hold;
    }
    await route.fulfill({ response });
  });
  await p.locator("button.row").first().click();
  await received;
  await p.locator("button.row").last().click();
  await title("Second");
  release();
  await p.getByText("服务就绪").waitFor();
  await title("Second");
  await p.reload();
  await title("Second");
  console.log("out-of-order detail responses OK");
} finally {
  await browser.close();
  script("stop");
}
