// 用 CDP 打开棱镜页面，展开角色锚定块，校验控件与粘贴解析，并截图。
// 用法: node test-ui-anchor.mjs [port]
const PORT = process.argv[2] || "18899";
const BASE = `http://127.0.0.1:${PORT}`;
const CDP_PORT = 9333;
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const EDGE = [
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
].find(p => fs.existsSync(p));

async function main() {
  if (!EDGE) throw new Error("找不到 Edge/Chrome");
  const udd = path.join(os.tmpdir(), "prism_cdp_" + Date.now());
  const proc = spawn(EDGE, [
    `--remote-debugging-port=${CDP_PORT}`,
    `--user-data-dir=${udd}`,
    "--headless=new", "--disable-gpu", "--no-first-run",
    "--window-size=1500,1100", "about:blank",
  ], { stdio: "ignore" });

  const sleep = ms => new Promise(r => setTimeout(r, ms));
  let target = null;
  for (let i = 0; i < 60 && !target; i++) {
    await sleep(300);
    try {
      const list = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json();
      target = list.find(t => t.type === "page");
    } catch {}
  }
  if (!target) throw new Error("CDP 没起来");

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  const send = (method, params = {}) => new Promise((res, rej) => {
    const mid = ++id;
    pending.set(mid, { res, rej });
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const { res, rej } = pending.get(m.id);
      pending.delete(m.id);
      m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
    }
  };
  await new Promise(r => ws.onopen = r);

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Page.navigate", { url: BASE });
  await sleep(2500);

  const evaluate = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 500));
    return r.result.value;
  };

  const check = await evaluate(`(() => {
    const sel = document.querySelector('#aScope');
    if (!sel) return {ok:false, err:'#aScope 不存在'};
    sel.closest('details').open = true;
    const opts = [...sel.options].map(o => o.value || '(空)');
    // 模拟粘贴官方格式
    const txt = [
      '【目标底模】：Krea2',
      '【模式】：Mode 1',
      '【原始提示词／生成元数据】：1girl, solo',
      '【目标角色 LoRA 锚定信息】',
      '触发词：YASHU',
      '角色公共描述：YASHU, fair skin, turquoise blue eyes.',
      '默认服装描述：She is wearing a glossy white dress.',
      '【接管范围】：整套换人（如果只想头部…）',
    ].join('\\n');
    const p = splitAnchorBlock(txt);
    applyAnchor(p.anchor);
    return {ok:true, opts, scope: sel.value, rest: p.rest,
            trig: document.querySelector('#aTrigger').value,
            char: document.querySelector('#aChar').value,
            outfit: document.querySelector('#aOutfit').value};
  })()`);
  console.log("CHECK:", JSON.stringify(check, null, 1));

  const shot = await send("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync("ui_anchor.png", Buffer.from(shot.data, "base64"));
  console.log("SHOT: ui_anchor.png");
  ws.close();
  proc.kill();
}

main().catch(e => { console.error("ERR:", e.message); process.exit(1); });