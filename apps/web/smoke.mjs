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
p.on("pageerror", (e) => console.log("PAGEERROR", e.message));
p.on("console", (m) => console.log("CONSOLE", m.type(), m.text()));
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
  await title("风格建议");
  await title("你的游戏是什么样的？");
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
    if (name === "风格建议") {
      await title("你的游戏是什么样的？");
      assert.equal(await p.locator(".pilot").count(), 0);
    } else if (name === "场景参考图") {
      await p.locator(".scene").waitFor();
      assert.equal(await p.locator(".scene").count(), 1);
      assert.equal(await p.locator(".pilot").count(), 0);
      await shot("stage-scene");
    } else {
      assert.equal(await p.locator(".stage-empty").count(), 1);
      assert.equal(await p.locator(".pilot").count(), 0);
    }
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
    await title("你的游戏是什么样的？");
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
  await p.unroute("**/projects/*");
  const storage = () =>
    p.evaluate(() => JSON.parse(sessionStorage.getItem("studio.pending.v1")));
  const rows = () =>
    p.evaluate(async () => (await (await fetch("/projects")).json()).items);
  const select = async (id) => {
    await p.evaluate((id) => localStorage.setItem("project", id), id);
    await p.reload();
    await p.locator("main").getByText(id).first().waitFor();
  };
  const rename = async (name) => {
    await click("重命名");
    await p.locator("form input").fill(name);
    await p.locator("form button.primary").click();
  };
  const [a, b] = (await rows()).map((r) => r.project_id);
  for (const id of [a, b]) {
    await select(id);
    await rename("Twin");
    await title("Twin");
  }
  const writes = [];
  let mode = "drop";
  await p.route("**/projects/*", async (route) => {
    const r = route.request();
    if (r.method() !== "PATCH") return route.continue();
    writes.push([
      r.url(),
      r.method(),
      r.postData(),
      r.headers()["idempotency-key"],
    ]);
    const response = await route.fetch(
      mode === "invalid"
        ? { postData: { name: "", expected_row_version: 1 } }
        : {},
    );
    if (mode === "drop") {
      assert.equal(response.status(), 200);
      return route.abort("connectionreset");
    }
    await route.fulfill({ response });
  });
  await select(a);
  await rename("Changed");
  await p.getByText(/网络中断/).waitFor();
  const original = await storage();
  assert.equal(original.projectId, a);
  await select(b);
  await p.locator("form").getByText(new RegExp(a)).waitFor();
  assert.equal(await p.locator("form input").isEditable(), false);
  await p.locator("form input").pressSequentially("bad");
  assert.equal(await p.locator("form input").inputValue(), "Changed");
  assert.deepEqual(await storage(), original);
  mode = "normal";
  await p.context().clearCookies();
  await click("重试原请求");
  await title("连接本地工作台");
  assert.deepEqual(await storage(), original);
  script("pair");
  await p.locator("input").fill(readFileSync(root + "/pair.key", "utf8"));
  await click("连接");
  await p.locator("form").getByText(new RegExp(a)).waitFor();
  await click("重试原请求");
  await title("Changed");
  assert.equal(writes.length, 3);
  assert.deepEqual(writes[0], writes[1]);
  assert.deepEqual(writes[0], writes[2]);
  assert.deepEqual(
    (await rows()).map((r) => [r.name, r.row_version]),
    [
      ["Changed", 2],
      ["Twin", 1],
    ],
  );
  console.log(
    "same-name targets, read-only recovery, 401 and re-pair replay OK",
  );
  mode = "drop";
  await rename("Another");
  await p.getByText(/网络中断/).waitFor();
  await select(b);
  await click("放弃重试");
  assert.equal(await storage(), null);
  mode = "normal";
  await rename("Another");
  await title("Another");
  const [first, next] = writes.slice(-2);
  assert.ok(first[0].endsWith("/" + a) && next[0].endsWith("/" + b));
  assert.notEqual(first[3], next[3]);
  assert.equal(JSON.parse(first[2]).expected_row_version, 2);
  assert.equal(JSON.parse(next[2]).expected_row_version, 1);
  console.log("abandon and independent target/version/key OK");
  // A second real writer makes the visible version stale.
  await p.evaluate(async (id) => {
    const { csrf } = await (await fetch("/session")).json();
    const r = await fetch("/projects/" + id, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrf,
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify({ name: "Latest", expected_row_version: 2 }),
    });
    if (!r.ok) throw Error("concurrent update failed");
  }, b);
  await rename("Stale");
  await p.getByText(/版本冲突/).waitFor();
  await title("Latest");
  assert.equal(await storage(), null);
  await p.reload();
  await title("Latest");
  assert.equal(await p.locator("form").count(), 0);
  mode = "invalid";
  await rename("Invalid");
  await p.getByText(/请检查输入格式/).waitFor();
  assert.equal(await storage(), null);
  await p.reload();
  await title("Latest");
  assert.equal(await p.locator("form").count(), 0);
  console.log("409 refresh and 422 cleanup OK");
} finally {
  await browser.close();
  script("stop");
}
