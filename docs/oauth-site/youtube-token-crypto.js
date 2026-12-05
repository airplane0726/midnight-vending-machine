// youtube-token の補助ページ（youtube-token.html）が使う暗号処理。ブラウザーの Web Crypto だけを使う。
// 形式はワークフロー（.github/workflows/youtube-token.yml）と同じ:
//   64バイトの鍵を RSA-OAEP(SHA-256) で包み、本文は AES-256-CBC、改ざん検出は HMAC-SHA256（h|k|iv|ct）。
// 秘密鍵は extractable=false で作り、ページのメモリの外へは出さない（保存しない・表示しない）。

export const SCOPES = [
  "https://www.googleapis.com/auth/youtube.upload",
  "https://www.googleapis.com/auth/youtube.readonly",
  "https://www.googleapis.com/auth/youtube.force-ssl",
];
export const TARGETS = { midnight: "UCm8qhXwyx3mC4whT5Sk3uDw", ailab: "UC8WV84HPTfKe48jRAqjCI7A" };
export const EXPECTED_CHANNEL_ID = TARGETS.midnight;
export const REDIRECT_URI = "https://developers.google.com/oauthplayground";

const subtle = globalThis.crypto.subtle;
const enc = new TextEncoder();
const dec = new TextDecoder();
const OAEP = { name: "RSA-OAEP", hash: "SHA-256" };

const b64 = (u8) => {
  let s = "";
  for (const x of u8) s += String.fromCharCode(x);
  return btoa(s);
};
const unb64 = (s) => {
  if (!/^[A-Za-z0-9+/=]+$/.test(s)) throw new Error("not base64");
  return Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
};
const join = (parts) => {
  const sep = enc.encode("|");
  const len = parts.reduce((n, p) => n + p.length, 0) + sep.length * (parts.length - 1);
  const out = new Uint8Array(len);
  let o = 0;
  parts.forEach((p, i) => {
    if (i) { out.set(sep, o); o += sep.length; }
    out.set(p, o); o += p.length;
  });
  return out;
};
const pemToDer = (pem) => unb64(pem.replace(/-----[^-]+-----/g, "").replace(/\s+/g, ""));
const derToPem = (der) => `-----BEGIN PUBLIC KEY-----\n${b64(der).match(/.{1,64}/g).join("\n")}\n-----END PUBLIC KEY-----\n`;

export function newRequestId() {
  const r = globalThis.crypto.getRandomValues(new Uint8Array(16));
  return Array.from(r, (x) => x.toString(16).padStart(2, "0")).join("");
}

// 依頼者の鍵: 秘密鍵は取り出せない（extractable=false）。公開鍵だけを Actions の入力用に base64(PEM) で返す。
export async function newKeyPair() {
  const kp = await subtle.generateKey({ ...OAEP, modulusLength: 3072, publicExponent: new Uint8Array([1, 0, 1]) },
    false, ["encrypt", "decrypt"]);
  const spki = new Uint8Array(await subtle.exportKey("spki", kp.publicKey));
  return { privateKey: kp.privateKey, publicKeyInput: b64(enc.encode(derToPem(spki))) };
}

export function authUrl(clientId, requestId) {
  if (!/^[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com$/.test(clientId)) throw new Error("client id の形式が違います");
  const q = new URLSearchParams({
    client_id: clientId, redirect_uri: REDIRECT_URI, response_type: "code", scope: SCOPES.join(" "),
    access_type: "offline", prompt: "consent select_account", include_granted_scopes: "false", state: requestId,
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${q}`;
}

// 戻り先の URL（または code の値）から code を取り出す。state が依頼 ID と違えば拒否する。
export function extractCode(input, requestId) {
  const s = input.trim();
  if (/^https?:\/\//.test(s)) {
    const u = new URL(s);
    if (u.searchParams.get("state") !== requestId) throw new Error("state が依頼 ID と一致しません");
    const c = u.searchParams.get("code");
    if (!c) throw new Error("URL に code がありません");
    return c;
  }
  return s;
}

async function seal(publicKey, header, plaintextU8) {
  const key = globalThis.crypto.getRandomValues(new Uint8Array(64));
  const iv = globalThis.crypto.getRandomValues(new Uint8Array(16));
  const wrapped = new Uint8Array(await subtle.encrypt(OAEP, publicKey, key));
  const aes = await subtle.importKey("raw", key.slice(0, 32), "AES-CBC", false, ["encrypt"]);
  const ct = new Uint8Array(await subtle.encrypt({ name: "AES-CBC", iv }, aes, plaintextU8));
  const hb = enc.encode(JSON.stringify(header));
  const hk = await subtle.importKey("raw", key.slice(32), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = new Uint8Array(await subtle.sign("HMAC", hk, join([hb, wrapped, iv, ct])));
  key.fill(0);
  return b64(enc.encode(JSON.stringify({ h: b64(hb), k: b64(wrapped), iv: b64(iv), ct: b64(ct), mac: b64(mac) })));
}

// ログの「YT_RUNNER_PUBKEY <id> <base64>」行と認可コードから、Issue に貼るコメント本文を作る。
export async function sealCode(runnerLine, requestId, code) {
  const m = runnerLine.trim().match(/YT_RUNNER_PUBKEY ([0-9a-f]{32}) ([A-Za-z0-9+/=]+)/);
  if (!m || m[1] !== requestId) throw new Error("ランナーの公開鍵の行が、この依頼のものではありません");
  const pub = await subtle.importKey("spki", pemToDer(dec.decode(unb64(m[2]))), OAEP, false, ["encrypt"]);
  const header = { issued_at: Math.floor(Date.now() / 1000), purpose: "youtube_auth_code", request_id: requestId, v: 1 };
  return `YT_CODE_ENVELOPE ${requestId} ${await seal(pub, header, enc.encode(code))}`;
}

// ログの「YT_TOKEN_ENVELOPE <id> <base64>」行を秘密鍵で開く。チャンネル ID と権限を照合してから値を返す。
export async function openToken(privateKey, line, requestId, target = "midnight") {
  const m = line.trim().match(/YT_TOKEN_ENVELOPE ([0-9a-f]{32}) ([A-Za-z0-9+/=]+)/);
  if (!m || m[1] !== requestId) throw new Error("結果の行が、この依頼のものではありません");
  const env = JSON.parse(dec.decode(unb64(m[2])));
  const [hb, wrapped, iv, ct, mac] = ["h", "k", "iv", "ct", "mac"].map((k) => unb64(env[k]));
  const key = new Uint8Array(await subtle.decrypt(OAEP, privateKey, wrapped));
  const hk = await subtle.importKey("raw", key.slice(32), { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  if (!(await subtle.verify("HMAC", hk, mac, join([hb, wrapped, iv, ct])))) throw new Error("改ざん検出に失敗しました");
  const header = JSON.parse(dec.decode(hb));
  if (header.request_id !== requestId || header.purpose !== `youtube_${target}_refresh_token`) throw new Error("依頼が一致しません");
  if (header.channel_id !== TARGETS[target]) throw new Error(`チャンネル ID が違います: ${header.channel_id}`);
  if (SCOPES.some((s) => !(header.scopes || []).includes(s))) throw new Error("権限がそろっていません");
  const aes = await subtle.importKey("raw", key.slice(0, 32), "AES-CBC", false, ["decrypt"]);
  const token = dec.decode(await subtle.decrypt({ name: "AES-CBC", iv }, aes, ct));
  key.fill(0);
  return { header, token };
}
