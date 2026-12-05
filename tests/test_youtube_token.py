"""youtube-token（新チャンネル用リフレッシュトークンの暗号化発行）の模擬テスト。

- ワークフロー（.github/workflows/youtube-token.yml）に埋め込んだ Python をそのまま取り出して実行する。
- 依頼者側は、補助ページが使う docs/oauth-site/youtube-token-crypto.js を Node（Web Crypto）でそのまま動かす。
- Google と GitHub の API は 127.0.0.1 の模擬サーバー。外部への通信・費用なし。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "youtube-token.yml"
CRYPTO_JS = ROOT / "docs" / "oauth-site" / "youtube-token-crypto.js"
EXPECTED = "UCm8qhXwyx3mC4whT5Sk3uDw"
SCOPES = ("https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly "
          "https://www.googleapis.com/auth/youtube.force-ssl")
SECRET = "GOCSPX-test-client-secret-value"
CODE = "4/0AeaYSHtestAuthorizationCode_value-123"
ACCESS = "ya29." + "a" * 300
REFRESH = "1//0g" + "R" * 120


def exchanger_script() -> str:
    text = WORKFLOW.read_text(encoding="utf-8")
    m = re.search(r"\n( *)# --- BEGIN YOUTUBE TOKEN EXCHANGER.*?\n(.*?)\n *# --- END YOUTUBE TOKEN EXCHANGER ---", text, re.S)
    indent = len(m.group(1))
    return "\n".join(line[indent:] for line in m.group(2).splitlines())


# 依頼者（ブラウザー）役。補助ページと同じモジュールを読み込み、1つのプロセスで鍵を持ち続ける。
NODE_CLIENT = r"""
const yt = await import(process.env.CRYPTO_URL);
const { default: readline } = await import("node:readline");
const kp = await yt.newKeyPair();
const rid = process.env.RID || yt.newRequestId();
console.log(JSON.stringify({ rid, pub: kp.publicKeyInput }));
const rl = readline.createInterface({ input: process.stdin });
for await (const line of rl) {
  const msg = JSON.parse(line);
  try {
    if (msg.op === "seal") console.log(JSON.stringify({ comment: await yt.sealCode(msg.runner, rid, yt.extractCode(msg.code, rid)) }));
    if (msg.op === "open") console.log(JSON.stringify(await yt.openToken(kp.privateKey, msg.line, rid)));
    if (msg.op === "auth") console.log(JSON.stringify({ url: yt.authUrl(msg.cid, rid) }));
  } catch (e) { console.log(JSON.stringify({ error: String(e.message || e) })); }
}
"""


class Fake(BaseHTTPRequestHandler):
    cfg: dict = {}

    def log_message(self, *a):
        pass

    def _json(self, code, obj=None):
        body = json.dumps(obj).encode() if obj is not None else b""
        self.send_response(code)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        c = Fake.cfg
        if self.path.startswith("/repos/"):
            c["github_auth"].append(self.headers.get("Authorization"))
            return self._json(200, [x for x in c["comments"] if x["id"] not in c["deleted"]])
        if self.path.startswith("/channels"):
            if c.get("channels_error"):
                return self._json(403, {"error": "forbidden"})
            ok = self.headers.get("Authorization") == f"Bearer {ACCESS}"
            return self._json(200 if ok else 401, {"items": [{"id": i} for i in c["channel_ids"]]} if ok else None)
        self._json(404)

    def do_DELETE(self):
        m = re.match(r"/repos/.+/issues/comments/(\d+)$", self.path)
        if m:
            Fake.cfg["deleted"].add(int(m.group(1)))
            return self._json(204)
        self._json(404)

    def do_POST(self):
        c = Fake.cfg
        form = urllib.parse.parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
        if self.path == "/token":
            c["token_calls"].append(form)
            if c.get("token_error"):
                return self._json(400, {"error": c.get("token_error_kind", "invalid_grant"),
                                        "error_description": "SECRET_DESCRIPTION_SHOULD_NOT_LEAK"})
            body = {"access_token": ACCESS, "refresh_token": REFRESH, "expires_in": 3599,
                    "scope": c["scope"], "token_type": "Bearer"}
            if c.get("no_refresh"):
                body.pop("refresh_token")
            return self._json(200, body)
        if self.path == "/revoke":
            c["revoked"].append(form.get("token", [""])[0])
            return self._json(200, {})
        self._json(404)


@unittest.skipUnless(shutil.which("node") and shutil.which("openssl"), "node と openssl が必要")
class YoutubeTokenFlow(unittest.TestCase):
    def setUp(self):
        Fake.cfg = {"comments": [], "deleted": set(), "token_calls": [], "revoked": [], "github_auth": [],
                    "channel_ids": [EXPECTED], "scope": SCOPES}
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        self.node = subprocess.Popen(["node", "--input-type=module", "-e", NODE_CLIENT], text=True,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     env={"PATH": os.environ.get("PATH", ""), "CRYPTO_URL": CRYPTO_JS.as_uri()})
        hello = json.loads(self.node.stdout.readline())
        self.rid, self.pub = hello["rid"], hello["pub"]

    def tearDown(self):
        self.node.kill()
        self.node.wait()
        self.node.stdin.close()
        self.node.stdout.close()
        self.srv.shutdown()
        self.srv.server_close()

    def ask(self, **msg):
        self.node.stdin.write(json.dumps(msg) + "\n")
        self.node.stdin.flush()
        return json.loads(self.node.stdout.readline())

    def start(self, **extra):
        env = {"PATH": os.environ.get("PATH", ""), "REQUEST_ID": self.rid, "PUBLIC_KEY_B64": self.pub,
               "ISSUE_NUMBER": "41", "GH_TOKEN": "ghs_testtoken", "REPO": "airplane0726/midnight-vending-machine",
               "REPO_OWNER": "airplane0726", "YOUTUBE_CLIENT_ID": "123-abc.apps.googleusercontent.com",
               "YOUTUBE_CLIENT_SECRET": SECRET, "YT_GITHUB_API": self.base, "YT_TOKEN_URL": f"{self.base}/token",
               "YT_REVOKE_URL": f"{self.base}/revoke", "YT_CHANNELS_URL": f"{self.base}/channels?part=id&mine=true",
               "YT_POLL_INTERVAL": "0.05", "YT_POLL_TIMEOUT": "20", **extra}
        return subprocess.Popen([sys.executable, "-I", "-c", exchanger_script()], env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def runner_line(self, proc):
        line = proc.stdout.readline()
        if line.startswith("YT_TOKEN_INFO client_fp="):      # 先頭の照合用ハッシュ行は読み飛ばす
            self.client_fp_line = line
            line = proc.stdout.readline()
        self.assertTrue(line.startswith(f"YT_RUNNER_PUBKEY {self.rid} "), line)
        return line

    def post_code(self, proc, login="airplane0726", code=CODE, comment_id=7):
        sealed = self.ask(op="seal", runner=self.runner_line(proc),
                          code=f"https://developers.google.com/oauthplayground/?state={self.rid}&code={urllib.parse.quote(code)}&scope=x")
        self.assertNotIn("error", sealed)
        Fake.cfg["comments"].append({"id": comment_id, "user": {"login": login}, "body": sealed["comment"]})
        return sealed["comment"]

    def finish(self, proc):
        out, err = proc.communicate(timeout=60)
        return proc.returncode, out, err

    def assert_no_plaintext(self, *texts):
        for t in texts:
            for secret in (CODE, ACCESS, REFRESH, SECRET):
                self.assertNotIn(secret, t)
            self.assertNotIn("PRIVATE KEY", t)

    def test_success_round_trip(self):
        proc = self.start()
        comment = self.post_code(proc)
        self.assert_no_plaintext(comment)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 0, out + err)
        self.assertIn(f"YT_TOKEN_OK channel={EXPECTED}", out)
        self.assert_no_plaintext(out, err)
        self.assertEqual(Fake.cfg["deleted"], {7})                     # 読んだコメントは消す
        self.assertEqual(len(Fake.cfg["token_calls"]), 1)             # 交換は1回だけ
        form = Fake.cfg["token_calls"][0]
        self.assertEqual(form["code"], [CODE])
        self.assertEqual(form["redirect_uri"], ["https://developers.google.com/oauthplayground"])
        self.assertEqual(form["client_secret"], [SECRET])
        self.assertEqual(Fake.cfg["revoked"], [])
        line = next(l for l in out.splitlines() if l.startswith("YT_TOKEN_ENVELOPE "))
        opened = self.ask(op="open", line=line)
        self.assertEqual(opened.get("token"), REFRESH)
        self.assertEqual(opened["header"]["channel_id"], EXPECTED)

    def test_wrong_channel_discards_without_revoke(self):
        Fake.cfg["channel_ids"] = ["UCGznhN3RnFBtcNFat21hQNA"]  # 旧チャンネルを選んでしまった場合
        proc = self.start()
        self.post_code(proc)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("channel mismatch", out)
        self.assertIn("discarded", out)
        self.assertNotIn("YT_TOKEN_ENVELOPE", out)
        self.assertEqual(Fake.cfg["revoked"], [])          # revoke は自動で呼ばない
        self.assert_no_plaintext(out, err)

    def test_ailab_target_requires_ailab_channel(self):
        # target=ailab では UNSCRIPTED AI の ID だけ受け付ける（自販機のチャンネルを選んでも捨てて止める）
        proc = self.start(YT_TARGET="ailab")
        self.post_code(proc)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("channel mismatch", out)
        self.assertIn("UC8WV84HPTfKe48jRAqjCI7A", out)
        self.assertNotIn("YT_TOKEN_ENVELOPE", out)
        self.assertEqual(Fake.cfg["revoked"], [])
        self.assert_no_plaintext(out, err)

    def test_missing_scope_discards_without_revoke(self):
        Fake.cfg["scope"] = "https://www.googleapis.com/auth/youtube.upload"
        proc = self.start()
        self.post_code(proc)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("missing scopes", out)
        self.assertIn("discarded", out)
        self.assertEqual(Fake.cfg["revoked"], [])          # revoke は自動で呼ばない
        self.assert_no_plaintext(out, err)
        self.assertNotIn("YT_TOKEN_ENVELOPE", out)

    def test_token_error_is_not_retried(self):
        Fake.cfg["token_error"] = True
        proc = self.start()
        self.post_code(proc)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("not retried", out)
        self.assertIn("error=invalid_grant", out)          # 種類名だけを出す
        self.assertEqual(len(Fake.cfg["token_calls"]), 1)
        self.assertEqual(Fake.cfg["revoked"], [])
        self.assert_no_plaintext(out, err)

    def test_unknown_token_error_kind_is_not_echoed(self):
        Fake.cfg["token_error"] = True
        Fake.cfg["token_error_kind"] = "weird<script>"
        proc = self.start()
        self.post_code(proc)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("error=other", out)
        self.assertNotIn("weird", out + err)
        self.assertNotIn("SECRET_DESCRIPTION_SHOULD_NOT_LEAK", out + err)
        self.assertRegex(self.client_fp_line, r"^YT_TOKEN_INFO client_fp=[0-9a-f]{8}$")
        self.assert_no_plaintext(out, err)

    def test_missing_refresh_token_discards_without_revoke(self):
        Fake.cfg["no_refresh"] = True
        proc = self.start()
        self.post_code(proc)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("no refresh_token", out)
        self.assertEqual(Fake.cfg["revoked"], [])
        self.assertNotIn("YT_TOKEN_ENVELOPE", out)
        self.assert_no_plaintext(out, err)

    def test_channels_error_discards_without_revoke(self):
        Fake.cfg["channels_error"] = True
        proc = self.start()
        self.post_code(proc)
        rc, out, err = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("channels.list HTTP 403", out)
        self.assertEqual(Fake.cfg["revoked"], [])
        self.assert_no_plaintext(out, err)

    def test_comment_from_other_user_is_ignored(self):
        proc = self.start(YT_POLL_TIMEOUT="1")
        self.post_code(proc, login="someone-else")
        rc, out, _ = self.finish(proc)
        self.assertEqual(rc, 1)
        self.assertIn("timed out", out)
        self.assertEqual(Fake.cfg["token_calls"], [])

    def test_state_mismatch_is_rejected_in_browser(self):
        proc = self.start(YT_POLL_TIMEOUT="1")
        r = self.ask(op="seal", runner=self.runner_line(proc),
                     code="https://developers.google.com/oauthplayground/?state=deadbeef&code=abc")
        self.assertIn("state", r["error"])
        self.finish(proc)

    def test_result_for_other_request_is_rejected(self):
        proc = self.start(YT_POLL_TIMEOUT="1")
        line = self.runner_line(proc).replace(self.rid, "0" * 32)
        self.assertIn("error", self.ask(op="seal", runner=line, code=CODE))
        self.finish(proc)

    def test_auth_url_requests_offline_consent_and_three_scopes(self):
        url = self.ask(op="auth", cid="123-abc.apps.googleusercontent.com")["url"]
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        self.assertEqual(q["access_type"], ["offline"])
        self.assertIn("consent", q["prompt"][0])
        self.assertEqual(q["state"], [self.rid])
        self.assertEqual(set(q["scope"][0].split()), set(SCOPES.split()))
        self.assertEqual(q["redirect_uri"], ["https://developers.google.com/oauthplayground"])


class WorkflowShape(unittest.TestCase):
    def test_permissions_and_secrets(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("permissions: {}", text)
        self.assertIn("issues: write", text)
        self.assertNotIn("contents: write", text)
        used = set(re.findall(r"secrets\.([A-Z_]+)", text))
        self.assertEqual(used, {"YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"})  # 読むだけ。ほかのシークレットは使わない
        self.assertNotRegex(text, r"(?i)gh secret set|/actions/secrets")         # シークレットを書き込まない
        self.assertNotRegex(text, r"upload-artifact|actions/cache")              # 成果物・キャッシュに残さない
        self.assertIn('"midnight": "UCm8qhXwyx3mC4whT5Sk3uDw"', text)
        self.assertIn('"ailab": "UC8WV84HPTfKe48jRAqjCI7A"', text)
        self.assertIn("options: [midnight, ailab]", text)
        self.assertNotIn("oauth2.googleapis.com/revoke", text)                   # revoke の宛先を持たない
        self.assertNotRegex(text, r"(?i)YT_REVOKE_URL|def revoke")

    def test_page_does_not_send_anything(self):
        html = (ROOT / "docs" / "oauth-site" / "youtube-token.html").read_text(encoding="utf-8")
        self.assertIn("connect-src 'none'", html)
        js = CRYPTO_JS.read_text(encoding="utf-8") + (ROOT / "docs" / "oauth-site" / "youtube-token-page.js").read_text(encoding="utf-8")
        self.assertNotRegex(js, r"fetch\(|XMLHttpRequest|localStorage|sessionStorage|indexedDB")
        self.assertIn("false, [\"encrypt\", \"decrypt\"]", js)  # 秘密鍵は取り出せない設定


if __name__ == "__main__":
    unittest.main()
