# -*- coding: utf-8 -*-
"""set_alias.py —— 追加 ALIAS_SET 事件（支持 current / legacy / candidate / 回滚）。

别名键 = `(artifact_id, alias)`；`previous` 必须等于当前值（乐观并发）。
`legacy*` 必须带 owner / reason / expires_on；过期由 G4 判红。
回滚 = 把 current 的 previous 写回旧 label（旧版本字节不动，只新增事件）。

用法：
  python research/governance/set_alias.py --artifact <id> --alias current \
      --label <label> --previous <old_label|null> --decided-by <who> \
      --reason <why> --gate-run <gate>
"""
from __future__ import annotations

import argparse
import os
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402


def append_alias(root_dir, proj, artifact_id, alias, label, previous,
                 decided_by, decided_at, reason, gate_run,
                 owner=None, expires_on=None, ts=None):
    art = proj["artifacts"].get(artifact_id)
    if not art:
        raise L.LedgerError("未知 artifact_id：%s" % artifact_id)
    if label not in art["versions"]:
        raise L.LedgerError("未知版本：%s@%s" % (artifact_id, label))
    if art["versions"][label].get("status") == "RETRACTED":
        raise L.LedgerError("不得把别名指向已撤回版本：%s@%s" % (artifact_id, label))
    cur = art["aliases"].get(alias)
    cur_label = cur["label"] if cur else None
    if previous != cur_label:
        raise L.LedgerError("previous 与当前别名不一致：当前=%r 传入=%r"
                            % (cur_label, previous))
    if alias.startswith("legacy"):
        if not owner or not reason or not expires_on:
            raise L.LedgerError("legacy 别名必须提供 owner / reason / expires_on")
    seq, prev = L.next_seq_and_prev(root_dir)
    fields = dict(alias=alias, artifact_id=artifact_id, label=label,
                  previous=previous, decided_by=decided_by,
                  decided_at=decided_at, reason=reason, gate_run=gate_run)
    if alias.startswith("legacy"):
        fields["owner"] = owner
        fields["expires_on"] = expires_on
    ev = L.make_event(seq, prev, "ALIAS_SET", ts or L.now_ts(), **fields)
    rec = L.append_event(root_dir, ev)
    L.apply_event(proj, ev)
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifact", required=True)
    ap.add_argument("--alias", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--previous", default="__AUTO__")
    ap.add_argument("--decided-by", required=True)
    ap.add_argument("--decided-at", default=L.today_iso())
    ap.add_argument("--reason", required=True)
    ap.add_argument("--gate-run", required=True)
    ap.add_argument("--owner")
    ap.add_argument("--expires-on")
    ap.add_argument("--root")
    ap.add_argument("--ts")
    args = ap.parse_args(argv)
    root_dir = L.root(args.root)
    try:
        with L.WriterLock(root_dir):
            events = L.load_events(root_dir)
            proj = L.replay(events)
            art = proj["artifacts"].get(args.artifact)
            cur = art["aliases"].get(args.alias) if art else None
            previous = cur["label"] if cur else None
            if args.previous != "__AUTO__" and args.previous != "null":
                previous = args.previous
            rec = append_alias(
                root_dir, proj, args.artifact, args.alias, args.label, previous,
                args.decided_by, args.decided_at, args.reason, args.gate_run,
                owner=args.owner, expires_on=args.expires_on, ts=args.ts)
            # 重生成注册表
            import build_registry as BR
            outputs, info = BR.build_all(root_dir, full=False)
            for rel, text in outputs.items():
                L.write_text_lf(L.p(root_dir, rel), text)
        print("PASS: ALIAS_SET seq=%d %s@%s → %s（previous=%r）；registry through_seq=%d"
              % (rec["seq"], args.artifact, args.alias, args.label, previous,
                 info["through_seq"]))
        return 0
    except L.LedgerError as exc:
        print("FAIL: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
