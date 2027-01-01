"""コマンドライン。

    python -m storyengine <command> [--series series/<id>] ...

commands:
  brief     次の話を書くための設定・履歴の要約を表示
  scaffold  次の話の下書きひな形を drafts/epNNN.json に作成
  validate  下書きを検証（ディスクは変更しない）
  commit    検証に通った下書きを登録し、履歴（state.json）を更新
  render    保存済みエピソードの episode.md / production.json を作り直す
  rebuild   保存済みエピソードから state.json を作り直す
  status    次の話数と履歴の整合を表示
  persist   生成済み画像を永続保存先へ送る（以前の版も含む）
  restore   永続保存した画像を取り戻す（生成はしない）
  import-zip 記録と一致する画像だけを ZIP から戻す
  images    カットの開始画像を生成（--dry-run で確認のみ。生成サービス未接続なら生成しない）
"""
from __future__ import annotations

import argparse
import datetime as _dt
import shutil
import tempfile
import hashlib
import json
import subprocess
import os
import sys
from pathlib import Path
from typing import Any

from .commit import commit, plan_commit, rebuild_state
from .integrations import NotConfiguredError
from .media import GenerationError
from .render import build_production, render_markdown
from .series import Series, load_series
from .state import HistoryError, load_episodes, replay
from .storage import LockBusyError, atomic_write_json, atomic_write_text, read_json

DEFAULT_SERIES = "series/midnight-vending-machine"


def _load_draft(path: str) -> dict[str, Any]:
    try:
        return read_json(Path(path))
    except json.JSONDecodeError as e:
        raise SystemExit(f"JSON の構文エラー: {path}: {e}")


def _print_errors(errors: list[str]) -> None:
    print(f"検証失敗（{len(errors)}件）:")
    for e in errors:
        print(f"  - {e}")


def cmd_brief(series: Series, args) -> int:
    cfg = series.config
    state = replay(series, load_episodes(series))
    fmt = series.format
    out: list[str] = []
    a = out.append
    a(f"# 制作ブリーフ: {cfg['title']}（次は第{state['next_episode']}話）\n")
    a("## 作品の前提\n" + cfg.get("premise", "") + "\n")
    if cfg.get("series_arc"):
        a("## 連載全体の方向性\n" + cfg["series_arc"] + "\n")
    a("## 形式")
    a(f"- {fmt['aspect_ratio']} / {fmt['total_seconds']}秒 / カット尺 {fmt['cut_durations']}")
    a(f"- せりふ・ナレーション・字幕: {'可' if fmt.get('spoken_text_allowed') else '使わない'}\n")
    a("## 制作ルール")
    for r in cfg.get("writing_rules", []):
        a(f"- {r}")
    a("\n## 人物（外見は固定）")
    for cid, c in series.characters.items():
        st = state["characters"][cid]["status"]
        a(f"- `{cid}` {c['name']}（{c.get('role', '')}）現在: {st}")
        for x in c.get("appearance_ja", []):
            a(f"    - {x}")
    a("\n## 場所")
    for lid, l in series.locations.items():
        a(f"- `{lid}` {l['name']}: " + " / ".join(l.get("appearance_ja", [])))
        if l.get("fixed_layout"):
            a(f"    - 位置関係: {l['fixed_layout']}")
        props = {k: v for k, v in (l.get("proportions") or {}).items() if not k.startswith("_")}
        if props:
            a("    - 比率: " + ", ".join(f"{k}={v}" for k, v in props.items()))
    a("\n## 関係")
    for r in state["relationships"].values():
        a(f"- {'×'.join(r['between'])}: {r['status']}（第{r['since_episode']}話〜）")
    a("\n## 登場済みの品物（性質は変更禁止。同じ品物・同名は新規に使えない）")
    for oid, o in state["featured_objects"].items():
        a(f"- `{oid}` {o['name']}（第{o['first_episode']}話）持ち主: {o['owner']}")
        for p in o["properties"]:
            a(f"    - {p}")
    a("\n## 確定した出来事（正史）")
    for f in state["canon_facts"]:
        a(f"- [{'初期設定' if f['episode'] == 0 else '第' + str(f['episode']) + '話'}] {f['text']}")
    a("\n## 未回収の謎")
    for mid, m in state["mysteries"].items():
        if m["status"] == "open":
            notes = " / ".join(f"第{x['episode']}話: {x['note']}" for x in m["notes"])
            a(f"- `{mid}` {m['text']}" + (f"（進展: {notes}）" if notes else ""))
    a("\n## 今後の構想（未確定。採用しても、しなくてもよい）")
    for iid, i in state["future_ideas_non_canon"].items():
        a(f"- `{iid}` {i['text']}（第{i['proposed_in']}話で提案）")
    a("\n## 直近の話")
    for e in state["episodes"][-args.recent:]:
        a(f"- 第{e['episode_number']}話「{e['title']}」: {e['summary']}")
    a(f"\n## 前話の終わりの状況（次話はここから続ける）\n{state['last_end_state']}\n")
    a(f"## 次の作業\n- 下書き: {os.path.relpath(series.draft_path(state['next_episode']))}")
    print("\n".join(out))
    return 0


def cmd_scaffold(series: Series, args) -> int:
    state = replay(series, load_episodes(series))
    n = state["next_episode"]
    path = series.draft_path(n)
    if path.exists() and not args.force:
        print(f"下書きがすでにあります: {path}（上書きするには --force）")
        return 1
    tmpl = read_json(Path(__file__).parent / "templates" / "episode_template.json")
    tmpl["series_id"] = series.id
    tmpl["episode_number"] = n
    base_cut = tmpl.pop("cuts")[0]
    tmpl["cuts"] = []
    for i, d in enumerate(series.format["cut_durations"], start=1):
        c = json.loads(json.dumps(base_cut))
        c["cut_number"] = i
        c["duration_sec"] = d
        tmpl["cuts"].append(c)
    atomic_write_json(path, tmpl)
    print(f"ひな形を作成しました: {path}")
    return 0


def cmd_validate(series: Series, args) -> int:
    draft = _load_draft(args.draft)
    plan = plan_commit(series, draft, replace=args.replace)
    if not plan.ok:
        _print_errors(plan.errors)
        return 1
    if plan.action == "unchanged":
        print(f"検証成功: 第{plan.episode_number}話は同じ内容で登録済みです（再登録しても変化なし）")
    else:
        total = sum(c["duration_sec"] for c in draft["cuts"])
        print(f"検証成功: 第{plan.episode_number}話「{draft['title']}」"
              f" {len(draft['cuts'])}カット / 合計{total:g}秒 / 登録時の動作: {plan.action}")
    return 0


def _publish_gate(series: Series, n: int, what: str) -> bool:
    """前の話の公開準備が終わっていなければ止める（予算の関門とは別に確認する）。"""
    from . import publish
    try:
        publish.assert_can_generate(series, n)
    except publish.GateError as e:
        print(f"エラー: {e}（{what}を中止）", file=sys.stderr)
        print("  前の話を公開（publish record）または取り下げてから進めてください。", file=sys.stderr)
        return False
    return True


def cmd_commit(series: Series, args) -> int:
    draft = _load_draft(args.draft)
    n_new = draft.get("episode_number") if isinstance(draft, dict) else None
    latest = max((e["episode_number"] for e in load_episodes(series)), default=0)
    if isinstance(n_new, int) and n_new > latest and not _publish_gate(series, n_new, "新しい話の登録"):
        return 1
    plan, notes = commit(series, draft, replace=args.replace)
    for n in notes:
        print(f"[復旧] {n}")
    if not plan.ok:
        _print_errors(plan.errors)
        print("履歴は変更していません。")
        return 1
    msg = {"create": "登録しました", "replace": "差し替えました",
           "unchanged": "同じ内容で登録済みのため、変更はありません"}[plan.action]
    print(f"第{plan.episode_number}話: {msg}")
    print(f"  {series.episode_dir(plan.episode_number)}")
    print(f"  次の話数: {plan.state_after['next_episode']}")
    return 0


def cmd_render(series: Series, args) -> int:
    eps = load_episodes(series)
    targets = eps if args.episode is None else [e for e in eps if e["episode_number"] == args.episode]
    if not targets:
        print("対象のエピソードがありません")
        return 1
    for ep in targets:
        d = series.episode_dir(ep["episode_number"])
        atomic_write_text(d / "episode.md", render_markdown(series, ep))
        atomic_write_json(d / "production.json", build_production(series, ep))
        print(f"作り直しました: {d}")
    return 0


def cmd_rebuild(series: Series, args) -> int:
    state = rebuild_state(series)
    print(f"state.json を作り直しました（登録済み {len(state['episodes'])}話 / 次は第{state['next_episode']}話）")
    return 0


def cmd_status(series: Series, args) -> int:
    eps = load_episodes(series)
    state = replay(series, eps)
    print(f"連載: {series.config['title']} ({series.id})")
    print(f"登録済み: {len(eps)}話 / 次の話数: {state['next_episode']}")
    if not series.state_path.exists():
        print("state.json: 未作成（rebuild で作成できます）")
        return 0
    if read_json(series.state_path) == state:
        print("state.json: 保存済みエピソードと一致")
        return 0
    print("state.json: 保存済みエピソードと不一致（python -m storyengine rebuild で修復できます）")
    return 1


def _latest_episode(series: Series) -> int:
    eps = load_episodes(series)
    if not eps:
        raise HistoryError("登録済みのエピソードがありません")
    return eps[-1]["episode_number"]


IMAGE_INPUT_MARGIN_USD = 0.05  # 参照画像・指示文の入力分（実績は約$0.04）を安全側に見込む


def _image_budget_guard(series: Series, n: int, generator, args):
    from . import budget

    def guard(plan):
        est = generator.estimate(plan.spec) or {}
        refs = max(len(plan.spec.get("references", [])), 1)
        # 入力（参照画像・指示文）の見込み: 実績は参照3枚で約 $0.041、4枚で約 $0.053。1枚あたり $0.0125＋指示文 $0.01 で上限側に見込む
        usd = (est.get("output_usd") or 0.0) + max(IMAGE_INPUT_MARGIN_USD, 0.0125 * refs + 0.01)
        budget.check(usd, series=series.id, episode=n, allow_over_episode=args.allow_over_episode_cap)
        _paid_approval_guard(series, n, usd)
        from . import auto
        try:
            auto.before_paid_image(series, n, plan.slot)   # 事前承認のときだけ: 試行回数・費用不明の確認
        except auto.AutoError as e:
            raise budget.BudgetError(str(e)) from None
    return guard


def _paid_approval_guard(series: Series, n: int, next_usd: float) -> None:
    """pipeline approve-paid の承認額がある話は、その話の画像の実際の消費＋次の1枚の見込みが承認額を超えたら送らない。"""
    from . import pipeline
    from .media import load_records
    from . import auto
    paid = ((pipeline.load_approvals(series)["episodes"].get(str(n)) or {}).get("paid") or {}).get("images") \
        or auto.standing_paid(series, n)
    if not paid:
        return
    spent = sum(v.get("cost_usd") or 0.0 for slot, e in load_records(series, n)["slots"].items()
                if slot.endswith("_start") for v in e.get("versions", []))
    if spent + next_usd > paid["max_usd"] + 1e-9:
        from . import budget
        raise budget.BudgetError(f"第{n}話の画像の承認額 ${paid['max_usd']} を超えるため送りません"
                                 f"（消費 ${spent:.4f} ＋ 次の見込み ${next_usd:.4f}）")


def cmd_ig_first(series, args) -> int:
    """Instagram 先行: 受け渡し票の確認・UNSCRIPTED AI の票づくり・Work の Buffer 実予約の記録（Buffer は操作しない）。"""
    from . import ig_first
    base, layout = ig_first.base_for(args.work)
    try:
        if args.action == "check":
            errs = ig_first.handoff_errors(base, layout, args.episode)
            print(json.dumps({"episode": args.episode, "errors": errs}, ensure_ascii=False, indent=1))
            return 0 if not errs else 3
        if args.action == "handoff-ailab":
            if layout != "ailab":
                raise ValueError("handoff-ailab は unscripted-ai だけ")
            h = ig_first.build_ailab_handoff(base, args.episode, cover_sec=args.cover_sec, manifest=args.manifest,
                                             target_at=args.at)
            errs = ig_first.handoff_errors(base, layout, args.episode)
            print(json.dumps({"handoff": h, "errors": errs}, ensure_ascii=False, indent=1))
            return 0 if not errs else 3
        r = ig_first.record_receipt(base, layout, args.episode, buffer_post_id=args.buffer_post_id, account=args.account,
                                    at=args.at, mode=args.mode, video_sha256=args.video_sha256, verified=args.verified)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    except ValueError as e:
        print(f"記録しません: {e}", file=sys.stderr)
        return 2


def cmd_reserve_one_off(series, args) -> int:
    from . import budget
    try:
        r = budget.reserve_one_off(args.usd, series=args.work_series, episode=args.episode, holder=args.holder,
                                   approval_id=args.approval, note=args.note)
    except budget.BudgetError as e:
        print(f"送りません: {e}", file=sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


def cmd_budget(series: Series, args) -> int:
    from . import budget

    try:
        s = budget.summary(month=args.month, series=series.id, episode=args.episode)
        policy, ledger = budget.load(month=s["month"])
        rows = budget.spends(policy=policy, ledger=ledger)
    except budget.BudgetError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    print(f"{s['month']} の制作費（1ドル={s['rate']}円で換算）")
    print(f"  消費: {s['month_spent_jpy']:.0f}円（${s['month_spent_usd']:.4f}）/ 月の上限 {s['monthly_cap_jpy']}円"
          f" / 残り {s['month_remaining_jpy']:.0f}円")
    _rleft = max(0.0, s['reserve_jpy'] - min(s.get('reserve_used_jpy') or 0, s['reserve_jpy']))
    print(f"  うち予備の残り {_rleft:.0f}円（自動では使わない）／自動の制作に使える残り {s['month_remaining_jpy'] - _rleft:.0f}円")
    if s.get("reserve_used_jpy"):
        print(f"  予備からの充当（利用者が個別に許可）: {s['reserve_used_jpy']:.0f}円 / 予備 {s['reserve_jpy']}円"
              f" / 予備の残り {s['reserve_jpy'] - s['reserve_used_jpy']:.0f}円")
    for w, cap in (s.get("series_caps_jpy") or {}).items():
        sp = (s.get("by_work_jpy") or {}).get(w, 0.0)
        print(f"  作品 {w}: 消費 {sp:.0f}円 / 上限 {cap}円 / 残り {cap - sp:.0f}円")
    if s.get("reserved_open_jpy"):
        print(f"  予約中（実行中・結果不明）: {s['reserved_open_jpy']:.0f}円")
    per_ep: dict = {}
    for r in rows:
        if r["month"] == s["month"]:
            k = (r.get("series"), r.get("episode"))
            per_ep[k] = per_ep.get(k, 0.0) + r["usd"]
    for (sid, ep), usd in sorted(per_ep.items(), key=lambda x: (str(x[0][0]), x[0][1] or 0)):
        cap = budget.episode_cap(policy, sid)
        print(f"  {sid} 第{ep}話: {usd * s['rate']:.0f}円（${usd:.4f}）/ 1本の上限 {cap}円（原則）")
    print("  前払いの入金（消費とは別）:")
    for d in s["deposits"]:
        if "face_value" in d:
            fv, paid = d["face_value"], d.get("paid") or {}
            shown = paid.get("shown_on_purchase_screen") or {}
            receipt = paid.get("receipt")
            paid_txt = (f"領収書 {receipt}" if receipt else
                        f"購入画面 {shown.get('jpy')}円（${shown.get('usd')}）・{paid.get('status', '')}")
            print(f"    {d.get('month', '')} {d['provider']} 額面 {fv.get('credits')}クレジット（${fv.get('usd')}）"
                  f" / 支払額 {paid_txt} / 自動入金:{'ON' if d.get('auto_topup') else 'OFF'}")
        else:
            print(f"    {d.get('month', d.get('date', ''))} {d['provider']} {d['amount']} {d['currency']} 自動入金:{'ON' if d.get('auto_topup') else 'OFF'}")
    for d in s["planned_deposits"]:
        print(f"    予定 {d['provider']} {d['amount']} {d['currency']}（{d['status']}）")
    return 0


def cmd_images(series: Series, args) -> int:
    from . import media
    from .integrations import NotConfiguredError, create_asset_store, create_image_generator

    n = args.episode or _latest_episode(series)
    cuts = [int(x) for x in args.cuts.split(",")] if args.cuts else None
    gen_cfg = series.config.get("generation", {}).get("image")
    store_cfg = series.config.get("asset_storage")
    try:
        generator = create_image_generator(gen_cfg)
        store = create_asset_store(store_cfg)
    except NotConfiguredError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    model = media.model_descriptor(gen_cfg)
    print(f"第{n}話 画像生成{'（dry-run：確認のみ）' if args.dry_run else ''}")
    print(f"  画像生成サービス: {model['provider'] or '未接続'} / モデル: {model['model'] or '未設定'}"
          f" / シード: {'記録する' if generator and generator.supports_seed else '使わない（未対応または未接続）'}")
    if store is None:
        print("  永続保存先: 未設定（生成しても保存完了になりません）")
    else:
        try:
            _, cap = store.check_capacity(0)
        except Exception as e:  # noqa: BLE001
            cap = f"接続・容量を確認できません（{e}）"
        print(f"  永続保存先: {store.provider} / {cap}")
    print(f"  パスの基準: {os.path.relpath(series.root)}/（連載ディレクトリ）")

    if args.dry_run:
        plans, notes = media.plan_images(series, n, cuts=cuts, store=store)
    elif generator is not None and generator.paid and not args.allow_paid:
        plans, notes = media.plan_images(series, n, cuts=cuts, store=store)
        todo = [p for p in plans if p.action not in ("reuse", "restore", "blocked")]
        if todo and not _publish_gate(series, n, "画像生成"):
            return 1
        if todo:
            print(f"  有料の生成が {len(todo)} カット分必要です。見積もりを確認してから --allow-paid を付けて実行してください。")
            print("  （--dry-run で見積もりを表示できます。--cuts 1 で1カットだけに絞れます）")
            return 2
        if todo and not _publish_gate(series, n, "画像生成"):
            return 1
        result = media.run_images(series, n, generator, store=store, cuts=cuts,
                                  before_paid=_image_budget_guard(series, n, generator, args))
        notes = result.notes
    else:
        result = media.run_images(series, n, generator, store=store, cuts=cuts)
        notes = result.notes
        plans, _ = media.plan_images(series, n, cuts=cuts, store=store)
    for note in notes:
        print(f"  [注意] {note}")
    for p in plans:
        print(f"\n  カット{p.cut_number}（{p.slot}）: {media.ACTION_LABEL[p.action]}")
        if p.reason:
            print(f"    理由: {p.reason}")
        if p.references:
            for r in p.references:
                if r.get("kind") == "generated":
                    print(f"    参照画像: {r.get('path') or '（未完成）'}（生成済み {r['slot']}、{'あり' if r.get('path') else 'なし'}）")
                    continue
                mark = "なし" if r["path"] in p.missing_references else "あり"
                print(f"    参照画像: {r['path']}（{r['subject']}、{mark}）")
        else:
            print("    参照画像: 未登録（series.json の reference_images に追加すると使われます）")
        print(f"    保存先: {p.planned_file}")
        if generator is not None and p.action not in ("reuse", "restore", "blocked"):
            est = generator.estimate(p.spec)
            if est:
                out = f"約${est['output_usd']:.5f}（{est['output_tokens']} トークン）" if est.get("output_usd") is not None else "未確定"
                print(f"    見積もり: {est['model']} {est['size']} quality={est['quality']} / 出力 {out}"
                      f" / 入力（参照画像{est['reference_images']}枚＋指示文）未確定")
        if p.current:
            print(f"    永続保存: {(p.current.get('storage') or {}).get('status', 'local_only')}")
        for old in p.previous:
            print(f"    以前の画像（保持）: {old}")
        print(f"    条件キー: {p.key}")
    print()
    if not args.dry_run:
        for c in result.done:
            print(f"  カット{c}: 完了")
        for c, err in result.failed:
            print(f"  カット{c}: 失敗 — {err}")
    print(media.storage_summary(plans, store))
    if not args.dry_run and result.failed:
        print("成功したカットは記録済みです。原因を直して同じコマンドを再実行すると、続きから再開します。")
        return 1
    return 0


def cmd_persist(series: Series, args) -> int:
    from . import media
    from .integrations import NotConfiguredError, create_asset_store

    try:
        store = create_asset_store(series.config.get("asset_storage"))
    except (NotConfiguredError, RuntimeError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    if store is None:
        print("永続保存先が未設定です（series.json の asset_storage.provider）。保存完了ではありません。")
        return 2
    eps = [args.episode] if args.episode else [e["episode_number"] for e in load_episodes(series)]
    results = media.persist_all(series, store, eps)
    for f, status, detail in results:
        print(f"  {f}: {status} {detail}")
    if not results:
        print("  未保存の完成画像はありません。")
    return 1 if any(st != "persisted" for _, st, _ in results) else 0


def cmd_archive(series: Series, args) -> int:
    """作品のファイルを Google ドライブの指定フォルダ（非公開）へ保存し、ダウンロードして一致を確かめる。
    公開リンクは作らない。結果（フォルダ ID・ファイル ID・sha256）を --manifest に書く。生成・投稿はしない。"""
    from . import google_drive

    base = Path(args.base).resolve()
    store = google_drive.GoogleDriveStore({"params": {"folder_name": args.folder}})
    files = []
    try:
        for f in args.files:
            p = Path(f).resolve()
            rel = p.relative_to(base).as_posix()
            data = p.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            uri = store.upload(p, rel)              # 保存後にダウンロードして照合済み（違えば DriveError）
            tmp = Path(tempfile.mkdtemp()) / "check"
            store.download(uri, tmp)                # 念のためもう一度取り出して照合
            ok = hashlib.sha256(tmp.read_bytes()).hexdigest() == digest
            shutil.rmtree(tmp.parent, ignore_errors=True)
            if not ok:
                raise google_drive.DriveError(f"取り出した内容が一致しません: {rel}")
            files.append({"path": rel, "bytes": len(data), "sha256": digest, "uri": uri, "verified": True})
            print(f"  保存・照合 OK: {rel}（{len(data)} バイト）")
        man = {"provider": "google-drive", "folder_name": args.folder, "folder_id": store.folder_id(),
               "visibility": "private（共有・公開リンクなし）",
               "saved_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(), "files": files}
    except (google_drive.DriveError, ValueError, OSError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    Path(args.manifest).write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"フォルダ「{args.folder}」（ID {man['folder_id']}）に {len(files)} 件を保存し、全件一致を確認しました → {args.manifest}")
    return 0


def cmd_restore(series: Series, args) -> int:
    from . import media
    from .integrations import NotConfiguredError, create_asset_store

    try:
        store = create_asset_store(series.config.get("asset_storage"))
    except (NotConfiguredError, RuntimeError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    if store is None:
        print("永続保存先が未設定です。")
        return 2
    eps = [args.episode] if args.episode else [e["episode_number"] for e in load_episodes(series)]
    results = media.restore_all(series, store, eps, check_all=args.check)
    for f, status, detail in results:
        print(f"  {f}: {status} {detail}")
    if not results:
        print("  永続保存済みの画像がありません。")
    return 1 if any(st == "failed" for _, st, _ in results) or not results else 0


def cmd_archive_restore(series: Series, args, store=None) -> int:
    """archive で保存したファイルを、目録（--manifest）の記録どおりに Google ドライブから取り出す。
    手元に同じ sha256 のファイルがあれば通信しない。取り出したら大きさと sha256 を照合し、一致したときだけ置く。
    生成・アップロード・削除・共有の変更はしない。"""
    from . import google_drive

    man_path = Path(args.manifest)
    try:
        man = json.loads(man_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"エラー: 目録を読めません: {e}", file=sys.stderr)
        return 2
    base = Path(args.base).resolve()
    entries = {f["path"]: f for f in man.get("files", [])}
    want = list(args.paths) or list(entries)
    missing = [w for w in want if w not in entries]
    if missing:
        print(f"エラー: 目録にないパス: {', '.join(missing)}", file=sys.stderr)
        return 2
    code = 0
    for rel in want:
        ent = entries[rel]
        dest = (base / rel).resolve()
        if base not in dest.parents:
            print(f"エラー: 基準ディレクトリの外は書きません: {rel}", file=sys.stderr)
            return 2
        if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == ent["sha256"]:
            print(f"  手元にあり一致（通信なし）: {rel}")
            continue
        if store is None:
            store = google_drive.GoogleDriveStore({"params": {"folder_name": man.get("folder_name") or "archive"}})
        tmpdir = Path(tempfile.mkdtemp())
        try:
            tmp = store.download(ent["uri"], tmpdir / "part")
            data = Path(tmp).read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest != ent["sha256"] or (ent.get("bytes") is not None and len(data) != int(ent["bytes"])):
                print(f"  不一致のため置かない: {rel}（{len(data)} バイト、sha256 先頭 {digest[:12]}）", file=sys.stderr)
                code = 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            part = dest.with_name(dest.name + ".part")
            part.write_bytes(data)
            os.chmod(part, 0o600)
            os.replace(part, dest)
            print(f"  取り出し・照合 OK: {rel}（{len(data)} バイト、sha256 先頭 {digest[:12]}）")
        except (google_drive.DriveError, OSError) as e:
            print(f"  取り出せません: {rel}: {e}", file=sys.stderr)
            code = 1
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
    return code


def cmd_import_zip(series: Series, args) -> int:
    from . import media

    eps = [args.episode] if args.episode else [e["episode_number"] for e in load_episodes(series)]
    results = media.import_zip(series, Path(args.zip), eps)
    for f, status in results:
        print(f"  {f}: {status}")
    return 0


def cmd_drive_token(series: Series, args) -> int:
    from . import drive_token as dt
    from . import google_drive

    if args.action == "begin":
        print(json.dumps(dt.begin(args.mode), ensure_ascii=False, indent=2))
        return 0
    if args.action == "cleanup":
        print(f"削除した依頼: {dt.cleanup_all()} 件")
        return 0
    # finish
    if not args.request_id or not args.log:
        print("エラー: --request-id と --log が必要です", file=sys.stderr)
        return 2
    try:
        token, header = dt.finish(args.request_id, Path(args.log))
    except dt.TokenError as e:
        print(f"エラー: {e}（秘密鍵とログファイルは削除しました）", file=sys.stderr)
        return 1
    try:
        digest = hashlib.sha256(token.encode()).hexdigest()[:12]
        print(f"復号成功: mode={header['mode']} / 依頼ID一致 / 改ざんなし / トークン長 {len(token)} 文字（SHA-256 先頭 {digest}）")
        if header.get("quota"):
            q = header["quota"]
            if q.get("limit"):
                free = (int(q["limit"]) - int(q.get("usage") or 0)) / 1024 ** 3
                print(f"  Actions 側でのドライブ確認: 空き {free:.2f} GB")
        then = list(args.then or [])
        if not then:
            return 0
        if header["mode"] != "google":
            print("dummy のトークンでは後続のコマンドを実行しません")
            return 0
        google_drive.set_session_token(token, header["issued_at"] + int(header["expires_in"]) - 120)
        # 「+」で区切って複数のコマンドを順に実行する（失敗したらそこで止める）
        commands, cur = [], []
        for a in then:
            if a == "+":
                commands.append(cur)
                cur = []
            else:
                cur.append(a)
        commands.append(cur)
        code = 0
        for c in (c for c in commands if c):
            print(f"--- {' '.join(c)}")
            code = main(["--series", str(series.root), *c])
            if code != 0:
                break
        return code
    finally:
        google_drive.clear_session_token()
        del token


def cmd_animatic(series: Series, args) -> int:
    from . import animatic

    n = args.episode or _latest_episode(series)
    try:
        res = animatic.build(series, n)
    except animatic.AnimaticError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    v = res["version"]
    print(f"第{n}話の構成確認用動画（{'再利用' if res['action'] == 'reuse' else '作成'}）: {v['file']}")
    print(f"  {v['width']}x{v['height']} / {v['duration']:.2f}秒 / {v['bytes'] / 1024 ** 2:.1f}MB / 費用 $0（追加の生成なし）")
    for c in v["conditions"]["cuts"]:
        print(f"  カット{c['cut_number']}: {c['duration_sec']}秒 zoom {c['move']['zoom']} focus {c['move']['focus']}")
    print(f"  永続保存: {v['storage']['status']}（persist で Google ドライブへ）")
    return 0


def cmd_roughcut(series: Series, args) -> int:
    from . import roughcut

    n = args.episode or _latest_episode(series)
    spec_path = args.spec or f"edits/ep{n:03d}_roughcut.json"
    try:
        spec = roughcut.load_spec(series, spec_path)
        res = roughcut.build(series, n, spec)
    except roughcut.RoughcutError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    v = res["version"]
    print(f"第{n}話の仮編集（{'再利用' if res['action'] == 'reuse' else '作成'}）: {v['file']}")
    print(f"  {v['width']}x{v['height']} / {v['duration']:.2f}秒 / {v['bytes'] / 1024 ** 2:.1f}MB / 費用 $0（追加の生成なし）")
    for p in spec.get("placeholders", []):
        print(f"  仮: {p}")
    print(f"  永続保存: {v['storage']['status']}（persist で Google ドライブへ）")
    return 0


def cmd_brand(series: Series, args) -> int:
    from . import publish

    try:
        brand = publish.load_brand(series)
        ctx = publish.context(series)
        root = publish.repo_root(series)
        out = root / "brand" / "out"
        made = []
        for t in sorted((root / "brand" / "templates").glob("*.md")):
            atomic_write_text(out / t.name, publish.render_template(t, ctx))
            made.append(out / t.name)
        tdir = series.root / "publish" / "templates"
        for name in ("intro_ja.md", "intro_en.md"):
            if (tdir / name).exists():
                atomic_write_text(out / f"{series.id}_{name}", publish.render_template(tdir / name, ctx))
                made.append(out / f"{series.id}_{name}")
        logo = publish.logo_png(brand, out / "logo.png")
    except publish.PublishError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    print(f"作者ブランド: {brand['name_ja']} / {brand['name_en']}（{'確定' if brand.get('status') == 'final' else '仮'}）")
    for m in made + [logo]:
        print(f"  {os.path.relpath(m)}")
    return 0


def _instagram_pack(series: Series, n: int, args) -> int:
    """Instagram（Buffer 経由）へ渡す素材一式（専用版の動画・表紙フレーム・投稿文・受け渡し記録）。投稿・予約はしない。"""
    from . import google_drive, instagram_pack as ip
    try:
        h = ip.build(series, n)
    except (ip.PackError, KeyError, StopIteration) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    print(f"第{n}話 Instagram 素材（{h['destination']['account']}・{h['destination']['route']}）")
    print(f"  動画: {h['video']['file']}（sha256 {h['video']['sha256'][:16]}…・作者表記 {h['video']['logo']}）")
    r = h["cover"]["recommended"]
    print(f"  表紙: {r['time_sec']}秒（フレーム {r['frame_index']}・{r['timecode']}）{r['label']}")
    print(f"  投稿文: {h['caption']['file']}（ハッシュタグ {len(h['caption']['hashtags'])} 個）")
    for q in h["qa"]["items"]:
        print(f"  [{'OK' if q['ok'] else 'NG'}] {q['item']} {q.get('value', '')}")
    s = h["schedule"]
    print(f"  投稿候補: {s['status']} " + " / ".join(c['at'] + (f"（{'・'.join(c['conflict'])}）" if c['conflict'] else '') for c in s.get('candidates', [])))
    if not h["qa"]["ok"]:
        print("品質確認に不合格の項目があります。保存しません。", file=sys.stderr)
        return 1
    if args.persist:
        try:
            res = ip.persist(series, n)
        except (google_drive.DriveError, OSError) as e:
            print(f"エラー: Drive への保存・照合に失敗: {e}", file=sys.stderr)
            return 1
        print(f"  Drive「{res['folder']}」に {len(res['files'])} 件＋受け渡し記録を保存し、読み戻して一致を確認")
    print(f"受け渡し記録: {os.path.relpath(ip.handoff_path(series, n))}")
    return 0


def cmd_publish(series: Series, args) -> int:
    from . import publish

    n = args.episode or _latest_episode(series)
    try:
        if args.action == "status":
            for line in publish.status_lines(series):
                print(line)
            return 0
        if args.action == "manual":
            print(f"手動投稿用シート: {os.path.relpath(publish.manual_sheet(series, n))}")
            return 0
        if args.action == "instagram-pack":
            return _instagram_pack(series, n, args)
        if args.action == "package":
            man = publish.build_package(series, n)
            print(f"第{n}話の投稿パッケージ: {os.path.relpath(publish.package_dir(series, n))}/manifest.json")
            print(f"  投稿版（ロゴあり）: {man['video']['post']['file']}（自動確認 {'合格' if man['video']['post']['checks_ok'] else '不合格'}）")
            print(f"  原版（ロゴなし）: {man['video']['master']['file']}")
            print(f"  表紙: {len(man['covers'])} 案（選択: {man.get('cover_choice') or '未選択'}） / 静止画: {len(man['stills'])} 枚")
            print(f"  文章: {', '.join(man['texts'])}")
            print(f"  作者ブランド: {man['brand']['name_ja']}（{'確定' if man['brand']['status'] == 'final' else '仮。承認できません'}）")
            print(f"  パッケージ: {man['package_sha256'][:23]}")
            return 0
        if args.action == "request-review":
            e = publish.request_review(series, n)
            print(f"第{n}話: 確認待ちにしました。投稿版 sha256 先頭: {e['post_sha256'][:12]}")
            print("  利用者が確認したら: publish approve --episode N --sha <先頭8文字以上>")
            return 0
        if args.action == "approve":
            e = publish.approve(series, n, args.sha or "", note=args.note or "")
            print(f"第{n}話: 承認しました（投稿版 {e['approved']['post_sha256'][:12]}）")
            return 0
        if args.action == "check":
            man = publish.assert_can_post(series, n, args.platform)
            print(f"第{n}話 → {args.platform}: 投稿できます（{man['video']['post']['file']}）")
            return 0
        if args.action == "record":
            if args.done:
                print("エラー: --done（全投稿先がそろわなくても公開済みにする）は使えません。次の話へ進む条件は "
                      "publish/config.json の next_episode_gate で決めます", file=sys.stderr)
                return 1
            e = publish.record_post(series, n, args.platform, url=args.url, post_id=args.post_id,
                                    verified_sha=args.sha if args.sha and len(args.sha) == 64 else None,
                                    verification="manual" + ("_declared_sha" if args.sha else ""))
            print(f"第{n}話 → {args.platform}: 投稿を記録しました（状態: {e['status']}）")
            return 0
    except publish.PublishError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    except FileNotFoundError as e:
        print(f"エラー: {e}（先に publish package を実行）", file=sys.stderr)
        return 1
    return 2


def cmd_instagram(series: Series, args) -> int:
    from . import instagram, publish
    from .integrations import create_asset_store

    n = args.episode or _latest_episode(series)
    try:
        if args.action == "inspect":
            try:
                instagram.inspect(instagram.from_env(), request_id=args.request_id or "")
            except instagram.InstagramError as ex:   # 使えない状態も結果行で返す（tick が読んで判断する）
                instagram._emit(args.request_id or "", {"mode": "inspect", "status": "error", "error": str(ex)[:300]}, print)
                raise
            return 0
        if args.action == "plan":
            pl = instagram.plan(series, n, args.sha or "")
            print(f"第{n}話 → Instagram（リール）の送信計画（通信なし）")
            print(f"  動画: {pl['video_file']}（sha256 {pl['video_sha256'][:16]}… / 保存先 {pl['video_uri']}）")
            print(f"  表紙: {pl['cover_file'] or 'なし'}")
            print(f"  キャプション: {len(pl['caption'])} 文字")
            print("  GitHub Actions の instagram-publish に渡す入力:")
            print(f"    episode={n} sha={pl['video_sha256'][:16]} mode=check|container|publish request_id=<16進32文字>")
            return 0
        if args.action == "run":   # GitHub Actions の中で使う（トークンは環境変数から）
            store = create_asset_store(series.config.get("asset_storage"))
            res = instagram.run(series, n, mode=args.mode, expected_sha=args.sha or "", client=instagram.from_env(),
                                store=store, request_id=args.request_id or "")
            return 0 if res.get("status") else 1
        if args.action == "record":
            e = instagram.record_from_log(series, n, Path(args.log), args.request_id or "")
            print(f"第{n}話 → instagram: 投稿を記録しました（状態: {e['status']} / {e['posts']['instagram']['url']}）")
            return 0
    except (instagram.InstagramError, publish.PublishError, FileNotFoundError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    return 2


def cmd_youtube(series: Series, args) -> int:
    from . import publish, youtube
    from .integrations import create_asset_store

    n = args.episode or _latest_episode(series)
    ch = getattr(args, "channel", None) or "legacy"
    try:
        pf = youtube.channel_cfg(series, ch).get("ledger_platform") or ""
        if args.action == "plan":
            pl = youtube.plan(series, n, args.sha or "", ch)
            sn = pl["meta"]["snippet"]
            print(f"第{n}話 → YouTube の送信計画（通信なし。常に「非公開」で送る）")
            print(f"  動画: {pl['video_file']}（sha256 {pl['video_sha256'][:16]}…）")
            print(f"  タイトル（{len(sn['title'])} 文字）: {sn['title']}")
            print(f"  説明: {len(sn['description'])} 文字 / タグ: {len(sn['tags'])} 個 / カテゴリ: 映画とアニメ")
            print("  GitHub Actions の youtube-publish に渡す入力:")
            print(f"    episode={n} sha={pl['video_sha256'][:16]} mode=check|upload channel={ch} request_id=<16進32文字>")
            return 0
        if args.action == "record":
            e = youtube.record_from_log(series, n, Path(args.log), args.request_id or "", ch)
            if pf in (e.get("posts") or {}):
                p = e["posts"][pf]
                print(f"第{n}話 → {pf}: 公開を記録しました（{p['url']} / 動画 ID {p['post_id']} / 状態: {e['status']}）")
            else:
                up = e["uploads"][pf]
                print(f"第{n}話 → {pf}: 非公開アップロードを記録しました（動画 ID {up['video_id']} / {up['url']}。公開済みにはしていません）")
            return 0
        if args.action == "run":   # GitHub Actions の中で使う（認証情報は環境変数から）
            store = create_asset_store(series.config.get("asset_storage"))
            cc = youtube.channel_cfg(series, ch)
            res = youtube.run(series, n, mode=args.mode, expected_sha=args.sha or "",
                              client=youtube.from_env(token_env=cc["token_env"]),
                              store=store, request_id=args.request_id or "", channel=ch)
            return 0 if res.get("status") else 1
    except (youtube.YouTubeError, publish.PublishError, FileNotFoundError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    return 2


def cmd_pipeline(series: Series, args) -> int:
    from . import pipeline

    try:
        if args.action == "status":
            r = pipeline.status(series, args.episode)
            if args.json:
                print(json.dumps(r, ensure_ascii=False, indent=1))
                return 0
            print(f"第{r['episode']}話の準備状況（読み取りだけ。外部 API・有料処理・公開は呼ばない）")
            mark = {"done": "済", "ready": "可", "waiting": "待", "blocked": "止", "not_started": "－"}
            for x in r["stages"]:
                print(f"  [{mark.get(x['status'], '?')}] {x['stage']:9} {x['detail']}")
                if x["next"] and x["status"] in ("waiting", "blocked", "ready"):
                    print(f"            → {x['next']}")
            print(f"  止まっている工程: {r['stopped_at'] or 'なし'}")
            return 0
        if args.action == "run":
            r = pipeline.run(series, args.episode or pipeline.status(series)["episode"])  # 既定は制作中の話
            print(f"実行した工程: {', '.join(r['ran']) or 'なし'} / 止まった工程: {r['stopped_at']}（{r.get('reason', '')}）")
            if r.get("next"):
                print(f"  → {r['next']}")
            return 0
        n = args.episode or pipeline.status(series)["episode"]
        if args.action == "approve-draft":
            e = pipeline.approve_draft(series, n, note=args.note or "")
            print(f"第{n}話の下書きを承認済みとして記録（sha256 {e['draft']['sha256'][:12]}。制作・有料生成・公開の承認ではない）")
            return 0
        if args.action == "approve-paid":
            e = pipeline.approve_paid(series, n, max_usd=args.max_usd, note=args.note or "")
            print(f"第{n}話の画像の有料生成を承認額 ${e['paid']['images']['max_usd']} で記録")
            return 0
        if args.action == "due":
            print(json.dumps(pipeline.schedule_due(series), ensure_ascii=False))
            return 0
        if args.action == "mark-started":
            print(json.dumps(pipeline.mark_started(series), ensure_ascii=False))
            return 0
        if args.action == "next":
            print(json.dumps(pipeline.next_draft(series), ensure_ascii=False))
            return 0
    except pipeline.PipelineError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    return 2


def _tick_error():
    from .tick import TickError
    return TickError


def cmd_auto(series: Series, args) -> int:
    from . import auto, pipeline

    def show(x):
        print(json.dumps(x, ensure_ascii=False, indent=1))
    try:
        a = args.action
        if a == "status":
            st = auto.load_standing(series)
            n = args.episode or pipeline.status(series)["episode"]
            ok, why = auto.standing_active(series, n)
            show({"episode": n, "standing_active": ok, "reason": why, "standing": st,
                  "lock": auto.lock_status(series) if args.remote else "（--remote で確認）"})
            return 0
        if a == "next":
            show(auto.next_action(series))
            return 0
        if a == "lock-acquire":
            show(auto.lock_acquire(series, args.holder, args.branch or _current_branch()))
            return 0
        if a == "lock-release":
            show({"released": auto.lock_release(series, args.holder, args.branch or _current_branch())})
            return 0
        if a == "lock-status":
            show(auto.lock_status(series))
            return 0
        if a == "tick":
            from . import tick
            r = tick.run(series, dry_run=args.dry_run)
            show(r)
            return 3 if r.get("stops") else 0
        if a == "sync-tick":
            from . import tick
            na = auto.next_action(series)
            if na.get("action") != "sync":
                show({"posted": None, "reason": "確認待ちの予約公開はない", "next": na})
                return 0
            r = tick.sync_tick(series, na["episode"], na["platform"], video_id=na.get("video_id"))
            show(r)
            return 0 if r["posted"] else 3
        if a == "selftest":
            from . import tick
            r = tick.selftest(series)
            show(r)
            return 0 if r["ok"] else 3
        if a == "notify-test":
            from . import tick
            ok = tick.notify_test()
            print("通知テスト: " + ("Issue に書いた" if ok else "失敗"))
            return 0 if ok else 3
        if a == "post-publish-due":
            show(auto.post_publish_due(series))
            return 0
        n = args.episode
        if not n:
            print("エラー: --episode が必要", file=sys.stderr)
            return 2
        if a == "approve-draft":
            show(auto.approve_draft(series, n))
        elif a == "qa":
            checks = json.loads(Path(args.checks).read_text(encoding="utf-8"))
            r = auto.qa_record(series, n, args.stage, passed=args.result == "pass", checks=checks, notes=args.note or "")
            show({"stage": args.stage, "passed": r["passed"]})
            if not r["passed"]:
                print("品質確認に不合格: 停止して報告する", file=sys.stderr)
                return 3
        elif a == "approve-publish":
            e = auto.approve_publish(series, n)
            show({"status": e["status"], "post_sha256": e["approved"]["post_sha256"][:16]})
        elif a in ("publish", "post-publish") and auto.scheduler_enabled(series):
            # 公開・後処理は Actions の auto tick だけが行う（Claude の定期タスクや手作業から二重に送らない）
            print("エラー: production/scheduler.json が有効。公開・後処理は Actions の auto tick が行う（auto sync-tick で起動できる）",
                  file=sys.stderr)
            return 2
        elif a == "publish":
            show(auto.publish_episode(series, n))
        elif a == "post-publish":
            show(auto.post_publish(series, n))
        elif a == "merge":
            show(auto.merge_record_pr(series, n, args.pr))
        elif a == "reserve":
            from . import budget
            show(budget.reserve(args.usd, series=series.id, episode=n, holder=args.holder))
        elif a == "settle":
            from . import budget
            show(budget.close_reservation(args.id, args.close or "settled", note=args.note or ""))
        elif a == "exception-request":
            from . import exceptions
            r = exceptions.create_request(work=args.work, action=args.note or "", max_cost_jpy=args.usd_jpy or 0,
                                          remaining_jpy=budget_remaining(series), effect=args.effect or "",
                                          target=json.loads(args.target or "{}"), ttl_hours=args.ttl or 24)
            show({"id": r["id"], "message": exceptions.message(r)})
        elif a == "exception-reply":
            from . import exceptions
            show(exceptions.apply_reply(args.text or ""))
        elif a == "analytics-due":
            show(auto.analytics_due(series))
        elif a == "analytics":
            show(auto.collect_analytics(series, n, args.kind))
        elif a == "allowlist":
            show(auto.merge_allowlist(series, n))
        return 0
    except (auto.AutoError, subprocess.CalledProcessError, _tick_error()) + publish_errors() as e:
        print(f"停止: {e}", file=sys.stderr)
        return 3


def auto_error():
    from . import auto
    return auto.AutoError


def budget_remaining(series: Series) -> float:
    from . import budget
    s = budget.summary(series=series.id)
    return (s.get("work_cap_jpy") or 0) - (s.get("work_spent_jpy") or 0)


def _current_branch() -> str:
    return subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()


def publish_errors():
    from . import budget, instagram, publish, youtube
    return (publish.PublishError, budget.BudgetError, youtube.YouTubeError, instagram.InstagramError)


def cmd_site(series: Series, args) -> int:
    from . import publish, site

    out = Path(args.out) if args.out else publish.repo_root(series) / "site_draft"
    try:
        files = site.build(series, out, public_only=args.public_only)
    except publish.PublishError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    print(f"サイトの下書き（{'公開済みの話だけ' if args.public_only else '全話・確認用の印つき'}。公開はしていません）:")
    for f in files:
        print(f"  {os.path.relpath(f)}")
    return 0


def cmd_cover(series: Series, args) -> int:
    from . import cover, roughcut

    n = args.episode or _latest_episode(series)
    try:
        spec = roughcut.load_spec(series, args.spec or f"edits/ep{n:03d}_covers.json")
        res = cover.build(series, n, spec, preview_dir=Path(args.preview) if args.preview else None)
    except (cover.CoverError, roughcut.RoughcutError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    labels = {c["name"]: c.get("label", c["name"]) for c in spec["covers"]}
    for r in res:
        v = r["version"]
        name = v["conditions"]["cover"]["name"]
        print(f"  {labels[name]}: {v['file']}（{v['width']}x{v['height']}、{'再利用' if r['action'] == 'reuse' else '作成'}）")
    if args.preview:
        print(f"  見本（黄: 3:4 の切り取り範囲、水色: 1:1）: {Path(args.preview) / 'covers_preview.png'}")
    return 0


def cmd_finalize(series: Series, args) -> int:
    from . import finalize

    n = args.episode or _latest_episode(series)
    try:
        if args.check:
            res = finalize.check(Path(args.check), dict(series.format), series.config.get("publish_export"))
            v = {"file": args.check, "checks": res}
            print(f"確認: {args.check}")
        else:
            out = finalize.export(series, n, source_slot=args.source, note=args.note or "")
            v = out["version"]
            print(f"第{n}話の投稿用MP4（{'再利用' if out['action'] == 'reuse' else '書き出し'}）: {v['file']}")
            print(f"  元: {v['source_file']} / {v['bytes'] / 1024 ** 2:.1f}MB / 費用 $0")
    except (finalize.FinalizeError, OSError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    for it in v["checks"]["items"]:
        print(f"  {'OK ' if it['ok'] else 'NG '} {it['item']}: {it['value']}")
    print(f"  総合: {'すべて合格' if v['checks']['ok'] else '不合格の項目あり'}")
    return 0 if v["checks"]["ok"] else 1


def cmd_video_trial(series: Series, args) -> int:
    from . import video_trial as vt
    from .integrations import NotConfiguredError, create_asset_store, create_video_generator

    n = args.episode or _latest_episode(series)
    if args.review:
        try:
            data = json.loads(Path(args.review).read_text(encoding="utf-8"))
            v = vt.review(series, n, args.cut, data.pop("sha256"), data)
        except (vt.TrialError, OSError, ValueError, KeyError) as e:
            print(f"エラー: {e}", file=sys.stderr)
            return 1
        r = v["review"]
        print(f"点検結果を記録: {v['file']} / {'採用' if r['adopted'] else '不採用'}（{r['use']}）/ 項目 {len(r['checks'])}")
        return 0
    try:
        from . import auto
        gen = create_video_generator(auto.video_config_for(series, n, series.config.get("generation", {}).get("video")))
        store = create_asset_store(series.config.get("asset_storage"))
        pl = vt.plan(series, n, args.cut, gen)
    except (vt.TrialError, NotConfiguredError, RuntimeError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    t = pl["trial"]
    print(f"第{n}話 カット{args.cut} 動画の試作（{t.get('purpose', '')}）")
    print(f"  開始画像: {pl['init_image']}")
    print(f"  長さ: {pl['spec']['duration_sec']}秒 / 縦横: {pl['spec']['aspect_ratio']}")
    est = pl["estimate"]
    if est:
        print(f"  見積もり: {est['model']} ${est['usd']:.2f}（1回の上限 ${est['max_cost_usd']:.2f}、"
              f"{'範囲内' if est['within_cap'] else '上限超過のため送らない'}）")
    else:
        print("  動画生成サービス: 未接続")
    for o in t.get("omitted", []):
        print(f"  省く動き: {o}")
    if t.get("unresolved"):
        print(f"  未解決: {t['unresolved']}")
    if pl["previous_attempts"]:
        print(f"  同じ条件の依頼: {len(pl['previous_attempts'])} 回（自動では作り直さない）")
    if args.dry_run:
        print("  dry-run のため送っていません。")
        return 0
    if gen is None:
        print("エラー: 動画生成サービスが未接続です", file=sys.stderr)
        return 2
    if args.resume_task:
        try:
            res = vt.run(series, n, args.cut, gen, store=store, resume_task=args.resume_task)
        except vt.TrialError as e:
            print(f"エラー: {e}", file=sys.stderr)
            return 1
        v = res["version"]
        print(f"  取り直し完了（新しい依頼なし）: {v['file']}（{v['duration']}秒、永続保存: {(v.get('storage') or {}).get('status')}）")
        return 0
    if gen.paid and not args.allow_paid:
        print("  有料です。見積もりを確認してから --allow-paid を付けて実行してください。")
        return 2
    from .media import load_records
    why = auto.video_approval_block(series, n, pl["spec"]["duration_sec"], load_records(series, n), args.again)
    if why:
        print(f"エラー: {why}", file=sys.stderr)
        return 1
    if not _publish_gate(series, n, "動画の試作"):
        return 1
    from . import budget
    try:
        budget.check(est["usd"], series=series.id, episode=n, allow_over_episode=args.allow_over_episode_cap)
    except budget.BudgetError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    try:
        res = vt.run(series, n, args.cut, gen, store=store, again=args.again)
    except vt.TrialError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1
    v = res["version"]
    print(f"  {'再利用' if res['action'] == 'reuse' else '完成'}: {v['file']}（{v['duration']}秒、"
          f"永続保存: {(v.get('storage') or {}).get('status')}）")
    return 0


def cmd_ailab(args) -> int:
    """UNSCRIPTED AI。費用のかかる生成はここでは行わない（予約だけ）。送信は Actions の ailab-publish で行う。"""
    from . import ailab, auto, budget, tick, youtube

    def show(x):
        print(json.dumps(x, ensure_ascii=False, indent=1))
    try:
        a = args.action
        if a == "next":
            show(ailab.next_action())
        elif a == "sync-tick":   # 予約時刻を過ぎて公開の記録がない回だけ。auto-tick を起動して記録を待つ（補助）
            from . import tick
            na = ailab.next_action()
            if na.get("action") != "sync":
                show({"posted": None, "reason": "確認待ちの予約公開はない（何もしない）", "next": na})
                return 0
            r = tick.sync_tick(None, na["episode"], na["platform"], ledger_path=ailab.WORK_DIR / "ledger.json",
                               video_id=na.get("video_id"))
            show({"work": ailab.config()["work"], "episode": na["episode"], "video_id": na.get("video_id"), **r})
            return 0 if r["posted"] else 3
        elif a == "publish":
            show(ailab.publish_episode(args.episode))
        elif a == "run":   # Actions の中だけ（チャンネル ID で固定。トークンは YOUTUBE_AILAB_REFRESH_TOKEN だけ）
            cfg = ailab.config()
            client = youtube.from_env(token_env=cfg["token_env"])
            ailab.remote_run(args.episode, args.mode, client, request_id=args.request_id)
        elif a.startswith("ig-"):   # Instagram（@moyrr_ailab）。ig-run は Actions の中だけ
            from . import ailab_instagram as ig
            if a == "ig-plan":
                show({"plan": ig.plan(args.episode), "caption": ig.caption(args.episode), "auto_enabled": ig.enabled()})
            elif a == "ig-run":
                store = None
                if args.mode == "publish":
                    from .google_drive import GoogleDriveStore
                    store = GoogleDriveStore({"params": {"folder_name": ig.cfg()["drive_folder"]}})
                try:
                    client = ig.client_from_env()
                except ig.AilabInstagramError as e:   # 未登録でも結果行を出す（呼び出し側が理由を読めるように）
                    print(f"{ig.RESULT_PREFIX} {args.request_id} " + json.dumps(
                        {"episode": args.episode or None, "mode": args.mode, "status": "error", "error": str(e)},
                        ensure_ascii=False, sort_keys=True))
                    return 3
                r = ig.remote_run(args.episode or None, args.mode, client, store, request_id=args.request_id)
                return 0 if r.get("status") not in ("error",) else 3
            elif a in ("ig-inspect", "ig-find", "ig-check"):   # 読み取りだけ（送信なし）を Actions で
                res, rid = ig.dispatch(args.episode, a[3:])
                show({"request_id": rid, "result": res})
                return 0 if res and res.get("status") != "error" else 3
            elif a == "ig-post":   # 1回だけ送って記録（結果不明は照合だけ）
                show(ig.post_episode(args.episode))
            elif a == "ig-reconcile":
                show(ig.reconcile(args.episode))
        elif a == "reserve":
            show(budget.reserve(args.usd, series=ailab.config()["work"], episode=args.episode, holder=args.holder))
        elif a == "settle":
            show(budget.close_reservation(args.id, args.close or "settled"))
        elif a == "merge":
            show(ailab.merge_record_pr(args.episode, args.pr))
        return 0
    except (ailab.AilabError, auto.AutoError, budget.BudgetError, youtube.YouTubeError, tick.TickError,
            subprocess.CalledProcessError) as e:
        print(f"停止: {e}", file=sys.stderr)
        return 3
    except RuntimeError as e:   # ailab_instagram.AilabInstagramError など
        print(f"停止: {e}", file=sys.stderr)
        return 3


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="storyengine", description="連載ショート動画の制作管理")
    p.add_argument("--series", default=DEFAULT_SERIES, help=f"連載ディレクトリ（既定: {DEFAULT_SERIES}）")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("brief"); b.add_argument("--recent", type=int, default=5)
    s = sub.add_parser("scaffold"); s.add_argument("--force", action="store_true")
    for name in ("validate", "commit"):
        x = sub.add_parser(name)
        x.add_argument("draft")
        x.add_argument("--replace", action="store_true", help="内容の違う最新話を差し替える")
    r = sub.add_parser("render"); r.add_argument("--episode", type=int)
    sub.add_parser("rebuild")
    ps = sub.add_parser("persist", help="完成済みでまだ永続保存されていない生成画像を保存先へ送る")
    ps.add_argument("--episode", type=int)
    rs = sub.add_parser("restore", help="永続保存した画像を取り戻す（生成はしない）。--check で全件を照合")
    rs.add_argument("--episode", type=int)
    rs.add_argument("--check", action="store_true", help="手元にある画像も保存先からダウンロードして照合する")
    ar = sub.add_parser("archive", help="ファイルを Google ドライブの指定フォルダ（非公開）へ保存し、取り出して照合する")
    ar.add_argument("--folder", required=True, help="保存先のフォルダ名（なければ作る。あれば再利用）")
    ar.add_argument("--base", required=True, help="保存名の基準ディレクトリ（ここからの相対パスで保存）")
    ar.add_argument("--manifest", required=True, help="結果（フォルダ ID・ファイル ID・sha256）を書くファイル")
    ar.add_argument("files", nargs="+")
    arr = sub.add_parser("archive-restore", help="archive で保存したファイルを目録どおりに Google ドライブから取り出し、sha256 を照合する（生成・送信なし）")
    arr.add_argument("--manifest", required=True, help="archive が書いた目録（例: works/ai-model/storage_manifest.json）")
    arr.add_argument("--base", required=True, help="目録のパスの基準ディレクトリ（例: works/ai-model）")
    arr.add_argument("paths", nargs="*", help="取り出すパス（目録の path）。省略すると目録の全件")
    iz = sub.add_parser("import-zip", help="記録と一致する画像だけを ZIP から手元に戻す（生成・通信なし）")
    iz.add_argument("zip")
    iz.add_argument("--episode", type=int)
    dtp = sub.add_parser("drive-token", help="GitHub Actions から暗号化した Google ドライブ用トークンを受け取る")
    dtp.add_argument("action", choices=["begin", "finish", "cleanup"])
    dtp.add_argument("--mode", choices=["dummy", "google"], default="dummy")
    dtp.add_argument("--request-id")
    dtp.add_argument("--log", help="ワークフローのログを保存したファイル（処理後に削除）")
    dtp.add_argument("--then", nargs=argparse.REMAINDER, default=[],
                     help="最後に置く。トークンを使って続けて実行する storyengine のコマンド。複数は + で区切る（例: --then images --dry-run + restore --check）")
    bp = sub.add_parser("brand", help="作者ブランドのプロフィール・作品紹介・文字ロゴを brand/out に作る（無料）")
    pb = sub.add_parser("publish", help="投稿パッケージ・確認・承認・投稿記録（公開そのものはしない）")
    pb.add_argument("action", choices=["status", "package", "request-review", "approve", "check", "record", "manual", "instagram-pack"])
    pb.add_argument("--persist", action="store_true", help="instagram-pack: 受け渡しフォルダ（Drive）へ保存し読み戻して照合（drive-token の --then で使う）")
    pb.add_argument("--episode", type=int)
    pb.add_argument("--sha", help="approve: 利用者が確認した投稿版の sha256 の先頭8文字以上 / record: 手元に投稿版が無いときだけ、投稿した版の sha256（64文字。承認と完全一致のときだけ記録）")
    pb.add_argument("--platform", help="check / record: youtube・instagram・tiktok・note・x")
    pb.add_argument("--url", help="record: 投稿した URL")
    pb.add_argument("--post-id", help="record: 投稿の ID")
    pb.add_argument("--done", action="store_true", help="record: 予定の投稿先がそろわなくても公開済みにする")
    pb.add_argument("--note", help="approve: メモ")
    ig = sub.add_parser("instagram", help="承認済みの投稿版を Instagram リールへ（plan は通信なし、run は Actions 用）")
    ig.add_argument("action", choices=["plan", "run", "record", "inspect"])
    ig.add_argument("--episode", type=int)
    ig.add_argument("--sha", help="承認済み投稿版の sha256 の先頭16文字以上")
    ig.add_argument("--mode", choices=["check", "container", "publish", "find"], default="check")
    ig.add_argument("--request-id", help="依頼 ID（結果の行と対応付ける）")
    ig.add_argument("--log", help="record: Actions のジョブログを保存したファイル")
    yt = sub.add_parser("youtube", help="承認済みの投稿版を YouTube へ非公開で送る（plan は通信なし、run は Actions 用）")
    yt.add_argument("action", choices=["plan", "run", "record"])
    yt.add_argument("--log", help="record: Actions のジョブログを保存したファイル")
    yt.add_argument("--episode", type=int)
    yt.add_argument("--sha", help="承認済み投稿版の sha256 の先頭16文字以上")
    yt.add_argument("--mode", choices=["check", "upload", "publish", "inspect", "playlist", "auto", "find", "whoami", "hide-legacy", "stats", "schedule", "status"], default="check")
    yt.add_argument("--channel", choices=["legacy", "midnight", "ailab"], default="legacy",
                    help="送信先チャンネル（legacy=旧チャンネル。台帳の投稿先名とトークンを分ける）")
    yt.add_argument("--request-id", help="依頼 ID（結果の行と対応付ける）")
    pp = sub.add_parser("pipeline", help="次の話の準備状況（status は読み取りだけ）・承認の記録・承認済みの範囲だけの実行")
    pp.add_argument("action", choices=["status", "run", "approve-draft", "approve-paid", "due", "mark-started", "next"])
    pp.add_argument("--episode", type=int)
    pp.add_argument("--max-usd", type=float, help="approve-paid: 利用者が承認した上限額（ドル）")
    pp.add_argument("--note", help="承認のメモ")
    pp.add_argument("--json", action="store_true", help="status: JSON で出す")
    ap = sub.add_parser("auto", help="事前承認による自動制作・自動公開の関門（production/standing_approval.json。無効なら従来の承認制）")
    ap.add_argument("action", choices=["status", "next", "lock-acquire", "lock-release", "lock-status", "approve-draft",
                                       "qa", "approve-publish", "publish", "post-publish", "post-publish-due", "tick", "sync-tick", "notify-test", "selftest", "merge", "allowlist",
                                       "analytics-due", "analytics",
                                       "reserve", "settle", "exception-request", "exception-reply"])
    ap.add_argument("--episode", type=int)
    ap.add_argument("--dry-run", dest="dry_run", action="store_true", help="tick: 予定だけ表示（送信・記録しない）")
    ap.add_argument("--holder", default="", help="lock: 持ち主の名前（セッション ID など）")
    ap.add_argument("--stage", choices=["images", "video"])
    ap.add_argument("--result", choices=["pass", "fail"])
    ap.add_argument("--checks", help="qa: 確認項目の JSON（[{item, ok, note}]）")
    ap.add_argument("--note")
    ap.add_argument("--pr", type=int)
    ap.add_argument("--kind", help="analytics: day7 または month_end:YYYY-MM")
    ap.add_argument("--usd", type=float, help="reserve: この工程の最大額（ドル）")
    ap.add_argument("--id", help="settle: 予約 ID")
    ap.add_argument("--work", help="exception-request: 対象作品")
    ap.add_argument("--usd-jpy", dest="usd_jpy", type=float, help="exception-request: 最大費用（円）")
    ap.add_argument("--effect", help="exception-request: 許可すると何が起きるか")
    ap.add_argument("--target", help="exception-request: 承認の対象（JSON。内容が変われば許可を流用しない）")
    ap.add_argument("--ttl", type=float, help="exception-request: 有効期限（時間）")
    ap.add_argument("--text", help="exception-reply: 利用者の返信そのまま（「許可 A123」など）")
    ap.add_argument("--close", choices=["settled", "released"], help="settle: settled（消費を記録した）／released（使わなかった）")
    ap.add_argument("--branch", help="lock: ロックの PR に使う作業ブランチ（既定は今のブランチ）")
    ap.add_argument("--remote", action="store_true", help="status: GitHub のロックも確認する")
    sp = sub.add_parser("site", help="作品サイトのローカル下書き（静的 HTML）を作る。公開はしない")
    sp.add_argument("--out", help="出力先（既定 site_draft/）")
    sp.add_argument("--public-only", action="store_true", help="公開済みの話だけを載せる")
    cv = sub.add_parser("cover", help="完成動画の1コマ＋文字で投稿用の表紙案を作る（無料）")
    cv.add_argument("--episode", type=int)
    cv.add_argument("--spec", help="表紙の指示 JSON（既定 edits/epNNN_covers.json）")
    cv.add_argument("--preview", help="切り取り範囲を示した見本の保存先フォルダ")
    fz = sub.add_parser("finalize", help="投稿用MP4を書き出し、仕様・音量・音割れ・同期の長さを確認する（無料）")
    fz.add_argument("--episode", type=int)
    fz.add_argument("--source", default="roughcut", help="元にする生成記録の枠（既定 roughcut）")
    fz.add_argument("--note", help="記録に残すメモ")
    fz.add_argument("--check", help="書き出さず、このMP4の確認だけを行う")
    rcp = sub.add_parser("roughcut", help="既存素材だけで合成・音・編集を入れた仮編集の動画を作る（無料）")
    rcp.add_argument("--episode", type=int)
    rcp.add_argument("--spec", help="編集指示 JSON（連載ディレクトリからの相対パス。既定 edits/epNNN_roughcut.json）")
    an = sub.add_parser("animatic", help="採用済みの開始画像だけで構成確認用の動画を作る（無料）")
    an.add_argument("--episode", type=int)
    vtp = sub.add_parser("video-trial", help="カット単位の動画の試作（技術確認）。有料は --allow-paid が必要、自動で作り直さない")
    vtp.add_argument("--episode", type=int)
    vtp.add_argument("--cut", type=int, required=True)
    vtp.add_argument("--dry-run", action="store_true")
    vtp.add_argument("--allow-paid", action="store_true")
    vtp.add_argument("--again", action="store_true", help="同じ条件で依頼済みでも、利用者の明示の指示でもう一度だけ送る")
    vtp.add_argument("--allow-over-episode-cap", action="store_true")
    vtp.add_argument("--review", help="点検結果の JSON（sha256・adopted・use・checks）を、完成した試作の記録に付ける。生成はしない")
    vtp.add_argument("--resume-task", help="記録済みのタスクの結果を取り直す（新しい生成依頼は送らない）")
    ro = sub.add_parser("reserve-one-off", help="利用者が個別に承認した予備からの単発充当で1工程を予約（budget/exceptions.json の reserve_approvals）")
    ro.add_argument("--approval", required=True)
    ro.add_argument("--work-series", dest="work_series", required=True, help="作品（例 ai-model）")
    ro.add_argument("--episode", type=int, required=True)
    ro.add_argument("--usd", type=float, required=True, help="この工程の最大額（ドル）")
    ro.add_argument("--holder", required=True)
    ro.add_argument("--note", default="")
    ig = sub.add_parser("ig-first", help="Instagram 先行: check（受け渡し票）／handoff-ailab（票づくり）／record（Work の Buffer 実予約を照合して記録）")
    ig.add_argument("action", choices=["check", "handoff-ailab", "record"])
    ig.add_argument("--work", required=True, choices=["midnight-vending-machine", "unscripted-ai"])
    ig.add_argument("--episode", type=int, required=True)
    ig.add_argument("--buffer-post-id", dest="buffer_post_id", default="")
    ig.add_argument("--account", default="")
    ig.add_argument("--at", default="", help="予約日時（タイムゾーン付き。例 2027-01-05T19:00:00+09:00）")
    ig.add_argument("--mode", default="")
    ig.add_argument("--video-sha256", dest="video_sha256", default="")
    ig.add_argument("--verified", default="", help="確認者・確認日時・方法（例: Work 2027-01-05T16:05+09:00 Buffer Queue で確認）")
    ig.add_argument("--cover-sec", dest="cover_sec", type=float, default=None)
    ig.add_argument("--manifest", default="", help="handoff-ailab: Drive 保存の目録（作品ディレクトリからの相対）")
    bp = sub.add_parser("budget", help="今月の制作費（消費）と上限、前払いの入金を表示")
    bp.add_argument("--month", help="YYYY-MM（既定: 今月）")
    bp.add_argument("--episode", type=int)
    im = sub.add_parser("images", help="カットの開始画像を生成（--dry-run で確認のみ）")
    im.add_argument("--episode", type=int, help="話数（既定: 最新話）")
    im.add_argument("--cuts", help="対象カット（例: 1,3）。既定: 全カット")
    im.add_argument("--dry-run", action="store_true", help="生成せず、対象・参照画像・保存先・再利用可否・見積もりを表示")
    im.add_argument("--allow-paid", action="store_true", help="費用のかかる生成サービスで実際に生成する（見積もり確認後に指定）")
    im.add_argument("--allow-over-episode-cap", action="store_true", help="1本の上限（原則）を超えることを利用者が明示的に認めた場合だけ")
    sub.add_parser("status")
    al = sub.add_parser("ailab", help="UNSCRIPTED AI（works/unscripted-ai）の公開・記録（自販機とは別の台帳）")
    al.add_argument("action", choices=["next", "sync-tick", "publish", "run", "reserve", "settle", "merge",
                                       "ig-plan", "ig-run", "ig-inspect", "ig-check", "ig-find", "ig-post", "ig-reconcile"])
    al.add_argument("--pr", type=int)
    al.add_argument("--episode", type=int)
    al.add_argument("--mode", choices=["check", "find", "auto", "schedule", "inspect", "publish"], default="check")
    al.add_argument("--request-id", dest="request_id", default="")
    al.add_argument("--usd", type=float, help="reserve: この工程の最大額（ドル）")
    al.add_argument("--holder", default="")
    al.add_argument("--id", help="settle: 予約 ID")
    al.add_argument("--close", choices=["settled", "released"])
    am = sub.add_parser("aimodel", help="AIモデル（works/ai-model）の Instagram（読み取りだけ）")
    am.add_argument("action", choices=["ig-run", "ig-plan", "ig-inspect", "ig-list", "ig-find", "ig-post", "ig-reconcile"])
    am.add_argument("--mode", choices=["inspect", "list", "find", "publish"], default="inspect")
    am.add_argument("--post", default="", help="投稿の ID（works/ai-model/posts/<ID>.json。例: look01）")
    am.add_argument("--request-id", dest="request_id", default="")
    args = p.parse_args(argv)
    if args.cmd == "aimodel":
        from . import aimodel_instagram as amig
        out = lambda o: print(json.dumps(o, ensure_ascii=False, indent=1))  # noqa: E731
        try:
            if args.action == "ig-run":       # Actions の中だけ
                return amig.run_cli(args.mode, args.request_id, args.post)
            if args.action == "ig-plan":      # 通信なし
                out({"plan": amig.plan(args.post), "state": amig.state(args.post)})
            elif args.action in ("ig-inspect", "ig-list", "ig-find"):   # 読み取りだけを Actions で
                res, rid = amig.dispatch(args.action[3:], args.post)
                out({"request_id": rid, "result": res})
                return 0 if res and res.get("status") != "error" else 3
            elif args.action == "ig-post":    # 1回だけ送って記録（結果不明は照合だけ）
                out(amig.post_once(args.post))
            elif args.action == "ig-reconcile":
                out({"recorded": amig.reconcile(args.post)})
        except amig.AimodelInstagramError as e:
            print(f"停止: {e}", file=sys.stderr)
            return 3
        return 0
    if args.cmd == "ailab":
        return cmd_ailab(args)

    handlers = {"brief": cmd_brief, "scaffold": cmd_scaffold, "validate": cmd_validate,
                "commit": cmd_commit, "render": cmd_render, "rebuild": cmd_rebuild, "status": cmd_status, "images": cmd_images, "persist": cmd_persist,
                "restore": cmd_restore, "archive": cmd_archive, "archive-restore": cmd_archive_restore, "import-zip": cmd_import_zip,
                "drive-token": cmd_drive_token, "animatic": cmd_animatic, "roughcut": cmd_roughcut, "finalize": cmd_finalize, "cover": cmd_cover, "brand": cmd_brand, "publish": cmd_publish, "site": cmd_site, "instagram": cmd_instagram, "youtube": cmd_youtube, "pipeline": cmd_pipeline, "auto": cmd_auto,
                "video-trial": cmd_video_trial, "budget": cmd_budget, "reserve-one-off": cmd_reserve_one_off, "ig-first": cmd_ig_first}
    try:
        series = load_series(args.series)
        return handlers[args.cmd](series, args)
    except LockBusyError as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
    except (HistoryError, FileNotFoundError, ValueError, GenerationError, NotConfiguredError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 2
