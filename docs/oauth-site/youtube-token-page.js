// youtube-token.html の画面処理。暗号処理は youtube-token-crypto.js。
import { authUrl, extractCode, newKeyPair, newRequestId, openToken, sealCode } from "./youtube-token-crypto.js";

const $ = (id) => document.getElementById(id);
let state = null; // { requestId, privateKey } このタブのメモリだけ

const say = (text, ok = true) => { $("msg").textContent = text; $("msg").className = ok ? "ok" : "err"; };
const guard = (fn) => async () => { try { await fn(); } catch (e) { say(String(e.message || e), false); } };

$("gen").onclick = guard(async () => {
  const kp = await newKeyPair();
  state = { requestId: newRequestId(), privateKey: kp.privateKey };
  $("rid").value = state.requestId;
  $("pub").value = kp.publicKeyInput;
  say("依頼 ID と鍵を作りました（秘密鍵はこのタブの中だけ）");
});

$("auth").onclick = guard(async () => {
  if (!state) throw new Error("先に 1 を行ってください");
  window.open(authUrl($("cid").value.trim(), state.requestId), "_blank", "noopener,noreferrer");
});

$("seal").onclick = guard(async () => {
  if (!state) throw new Error("先に 1 を行ってください");
  const code = extractCode($("code").value, state.requestId);
  const comment = await sealCode($("runner").value, state.requestId, code);
  await navigator.clipboard.writeText(comment);
  $("code").value = "";
  say("暗号化したコメント本文をクリップボードに入れました（認可コードの入力欄は消しました）");
});

$("open").onclick = guard(async () => {
  if (!state) throw new Error("このタブで作った鍵がありません（1 からやり直し）");
  const { header, token } = await openToken(state.privateKey, $("result").value, state.requestId);
  await navigator.clipboard.writeText(token);
  $("result").value = "";
  say(`照合済み: チャンネル ${header.channel_id}／権限 3 つ。トークンをクリップボードに入れました（画面には出していません）`);
});
