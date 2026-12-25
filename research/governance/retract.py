# -*- coding: utf-8 -*-
"""retract.py —— 追加 ARTIFACT_RETRACTED 事件（版本不得参与 current/candidate 解析）。

不删除任何字节；旧版本保留在账本中并标 RETRACTED。
若 current/legacy 别名仍指向该版本，G1 会判红（需先 ALIAS_SET 切换）。

用法：
  python research/governance/retract.py --artifact <id> --label <label> \
      --reason <why> --decided-by <who>
"""
from __future__ import annotations

import argparse
import os
import sys

GOV_DIR = os.path.dirname(os.path.abspath(__file__))
if GOV_DIR not in sys.path:
    sys.path.insert(0, GOV_DIR)
import ledger as L  # noqa: E402
import build_registry as BR  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifact", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--reason", required=True)
    ap.add_argument("--decided-by", required=True)
    ap.add_argument("--root")
    ap.add_argument("--ts")
    args = ap.parse_args(argv)
    root_dir = L.root(args.root)
    try:
        with L.WriterLock(root_dir):
            events = L.load_events(root_dir)
            proj = L.replay(events)
            art = proj["artifacts"].get(args.artifact)
            v = art["versions"].get(args.label) if art else None
            if not v:
                raise L.LedgerError("未知版本：%s@%s" % (args.artifact, args.label))
            if v.get("status") == "RETRACTED":
                raise L.LedgerError("版本已撤回：%s@%s" % (args.artifact, args.label))
            for alias, a in art["aliases"].items():
                if a["label"] == args.label:
                    raise L.LedgerError(
                        "别名 %s 仍指向 %s@%s；请先 ALIAS_SET 切换再撤回"
                        % (alias, args.artifact, args.label))
            seq, prev = L.next_seq_and_prev(root_dir)
            ev = L.make_event(
                seq, prev, "ARTIFACT_RETRACTED", args.ts or L.now_ts(),
                target_seq=v["source_event_seq"], artifact_id=args.artifact,
                label=args.label, reason=args.reason, decided_by=args.decided_by)
            rec = L.append_event(root_dir, ev)
            L.apply_event(proj, ev)
            outputs, info = BR.build_all(root_dir, full=False)
            for rel, text in outputs.items():
                L.write_text_lf(L.p(root_dir, rel), text)
        print("PASS: ARTIFACT_RETRACTED seq=%d %s@%s（target_seq=%d）；registry through_seq=%d"
              % (rec["seq"], args.artifact, args.label,
                 v["source_event_seq"], info["through_seq"]))
        return 0
    except L.LedgerError as exc:
        print("FAIL: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
