#!/usr/bin/env python3
"""GSB-1131 同案复跑：来源排除诊断 + 两种归档签验方式之一的接入对照。

腿 A（正常归档）：dock/aisle 各 7 条配对，每条最初来自独立触发 D0..D6 / A0..A6；
  走 open -> intake -> seal -> review -> prepare(separate + gate=exclusion)
  -> take-cover -> take-annexes -> verify，并用 HTTP 调一次 robustness。

腿 B（证据变更后续领）：另开同一案例，prepare 后先收封面，再经 CLI 登记一张合法
  更正单把 A1..A4 合并为同一次采集；随后用全新的 CLI 进程按原封面回执
  resume-order / take-annexes 续领，对照两区证据、正文范围与旧封面验签。
  最后再开一个未启用诊断的 manual 订单，证明人工归档链路保持可用。

用法：
    PYTHONPATH=src python3 scripts/replay_1131.py
"""

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / 'src'
sys.path.insert(0, str(SRC))

from inkproof.http import create_server  # noqa: E402

CASE = 'gsb-1131-replay'
READER = 'archive-desk'

# 三元组依次为：应读字数、控制板缺字数、候选板缺字数。
DOCK = [(12, 4, 1), (12, 5, 2), (12, 3, 1), (12, 3, 4),
        (12, 6, 3), (12, 6, 3), (12, 4, 1)]
AISLE = [(12, 2, 1), (16, 8, 1), (20, 10, 2), (12, 8, 2),
         (16, 9, 2), (10, 3, 2), (14, 2, 1)]
MERGED_TRIGGER = 'A-PULSE-A1-A4'
CORRECTION_NOTICE = 'device-log-aisle-A1-A4'
REPORT_PATH = REPO / 'docs' / 'REPLAY-1131.md'
WORK_DIR = Path(os.environ.get('INKPROOF_REPLAY_DIR', '/tmp/inkproof-gsb-1131'))


def pair_rows(prefix, triples, zone):
    return [{
        'key': f'{prefix}{i}', 'zone': zone, 'trigger': f'{prefix}{i}',
        'expected': expected, 'control_missing': control, 'trial_missing': trial,
    } for i, (expected, control, trial) in enumerate(triples)]


def cli(book_path, command, payload):
    """Run one InkProof CLI operation in a fresh process on the shared book."""
    env = dict(os.environ, PYTHONPATH=str(SRC))
    proc = subprocess.run(
        [sys.executable, '-m', 'inkproof', '--book', str(book_path),
         command, '--json', json.dumps(payload, ensure_ascii=False)],
        cwd=str(REPO), env=env, capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'CLI {command} failed (rc={proc.returncode}):\n'
                           f'stderr={proc.stderr}\nstdout={proc.stdout}')
    return json.loads(proc.stdout)


def case_payload(**extra):
    return {'case': CASE, **extra}


def setup_via_cli(book_path, tag_name):
    """Register, import, seal and get paper approval for both zones."""
    cli(book_path, 'open', case_payload(
        station='cold-room-north', title=f'GSB-1131 replay {tag_name}',
        zones=[
            {'key': 'dock', 'shelf': 'rack-D07', 'target': 7},
            {'key': 'aisle', 'shelf': 'rack-A07', 'target': 7},
        ]))
    cli(book_path, 'intake', case_payload(
        batch=f'{tag_name}-dock-batch', scanner='dual-board-dock',
        pairs=pair_rows('D', DOCK, 'dock')))
    cli(book_path, 'intake', case_payload(
        batch=f'{tag_name}-aisle-batch', scanner='dual-board-aisle',
        pairs=pair_rows('A', AISLE, 'aisle')))
    cli(book_path, 'seal', case_payload())
    for zone in ('dock', 'aisle'):
        cli(book_path, 'review', case_payload(
            zone=zone, audit=f'paper-check-{zone}', supervisor='shift-chief',
            state='approved', note='Printed dual-board card compared by supervisor.'))


def frac(wire):
    return f"{wire['numerator']}/{wire['denominator']}"


def pct(wire):
    return f"{wire['numerator'] / wire['denominator']:.4f}"


def witness_line(bound):
    w = bound['witness']
    return (f"[{frac(bound['rate_diff'])} ≈ {pct(bound['rate_diff'])}] "
            f"排除来源 `{bound['source']}`（成员 {', '.join(w['members'])}；"
            f"剩余 {w['remaining_pairs']} 对 / 应读 {w['remaining_expected']} 字；"
            f"控制缺 {w['control_missing']}、候选缺 {w['trial_missing']}）")


def robustness_via_http(book_path, zone):
    from inkproof.book import Book
    book = Book(book_path)
    server = create_server(book, '127.0.0.1', 0)
    thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
    thread.start()
    try:
        routes = json.load(urlopen(
            f'http://127.0.0.1:{server.server_port}/routes', timeout=5))
        assert routes['operations']['/v1/robustness'] == 'query'
        request = Request(
            f'http://127.0.0.1:{server.server_port}/v1/robustness',
            data=json.dumps(case_payload(zone=zone)).encode('utf-8'),
            headers={'Content-Type': 'application/json'}, method='POST')
        with urlopen(request, timeout=5) as response:
            return json.load(response)['zones'][0]
    finally:
        server.shutdown()
        thread.join(2)
        server.server_close()


def run_leg_a(book_path):
    setup_via_cli(book_path, 'normal')
    rob = cli(book_path, 'robustness', case_payload())
    evidence = {row['zone']: row for row in rob['zones']}

    prepared = cli(book_path, 'prepare', case_payload(
        order='order-normal', reader=READER, policy='separate', gate='exclusion'))
    assert prepared['gate'] == 'exclusion'
    cover = cli(book_path, 'take-cover', case_payload(order='order-normal', reader=READER))
    cover_receipt = cover['acknowledgement']['receipt']
    cover_proof = cover['cover']['proof']
    taken = cli(book_path, 'take-annexes', case_payload(
        order='order-normal', reader=READER, receipt=cover_receipt))
    assert taken['state'] == 'received', taken
    assert taken['received_zones'] == ['aisle', 'dock']
    assert len(taken['annexes']) == 2
    verifications = []
    for receipt in taken['new_receipts']:
        checked = cli(book_path, 'verify', case_payload(
            order='order-normal', proof=receipt['annex'], receipt=receipt['receipt']))
        assert checked['valid'], checked
        verifications.append({'proof': receipt['annex'], 'zones': checked['zones'],
                              'valid': checked['valid']})
    cover_check = cli(book_path, 'verify', case_payload(
        order='order-normal', proof=cover_proof, receipt=cover_receipt))
    assert cover_check['valid'] and cover_check['kind'] == 'cover'
    inspection = cli(book_path, 'inspect-order', case_payload(order='order-normal'))
    assert inspection['problems'] == [], inspection['problems']

    http_dock = robustness_via_http(book_path, 'dock')
    assert http_dock['interval'] == evidence['dock']['interval']

    return {
        'robustness': evidence,
        'http_dock_interval': http_dock['interval'],
        'cover': {'proof': cover_proof, 'receipt': cover_receipt,
                  'edition': cover['cover']['body']['edition']},
        'take': taken,
        'verifications': verifications,
        'cover_check': {k: cover_check[k] for k in ('kind', 'valid', 'problems')},
        'problems': inspection['problems'],
    }


def run_leg_b(book_path):
    setup_via_cli(book_path, 'corrected')
    cli(book_path, 'prepare', case_payload(
        order='order-resume', reader=READER, policy='separate', gate='exclusion'))
    cover = cli(book_path, 'take-cover', case_payload(order='order-resume', reader=READER))
    cover_receipt = cover['acknowledgement']['receipt']
    cover_proof = cover['cover']['proof']
    cover_edition = cover['cover']['body']['edition']

    correction = cli(book_path, 'correct', case_payload(
        notice=CORRECTION_NOTICE, zone='aisle',
        sources=['A1', 'A2', 'A3', 'A4'], merged=MERGED_TRIGGER,
        note='Device log shows A1-A4 fired from one capture trigger.'))
    assert correction['created'] is True
    assert correction['current_edition'] == 1
    assert correction['affected_pairs'] == 4

    # 全新进程：先按原回执恢复订单，再续领正文。
    resumed = cli(book_path, 'resume-order',
                  case_payload(order='order-resume', reader=READER))
    assert resumed['cover_receipt']['receipt'] == cover_receipt
    assert resumed['gate'] == 'exclusion'
    assert [hold['zone'] for hold in resumed['gate_holds']] == ['aisle']
    assert resumed['gate_holds'][0]['reasons'] == ['threshold-crossed']
    assert resumed['pending_zones'] == ['aisle', 'dock']

    aisle_ed0 = cli(book_path, 'robustness',
                    case_payload(zone='aisle', edition=0))['zones'][0]
    dock_ed0 = cli(book_path, 'robustness',
                   case_payload(zone='dock', edition=0))['zones'][0]
    dock_latest = cli(book_path, 'robustness',
                      case_payload(zone='dock'))['zones'][0]
    aisle_latest = cli(book_path, 'robustness',
                       case_payload(zone='aisle'))['zones'][0]
    assert aisle_ed0['verdict']['certified'] is True
    assert aisle_latest['verdict']['certified'] is False
    assert aisle_latest['verdict']['reasons'] == ['threshold-crossed']
    assert dock_ed0['lineage'] == dock_latest['lineage']
    assert dock_ed0['interval'] == dock_latest['interval']
    assert dock_latest['verdict']['certified'] is True

    taken = cli(book_path, 'take-annexes', case_payload(
        order='order-resume', reader=READER, receipt=cover_receipt))
    assert taken['state'] == 'partially-received', taken
    assert taken['received_zones'] == ['dock']
    assert taken['pending_zones'] == ['aisle']
    assert taken['waiting_evidence'] == ['aisle']
    assert [hold['zone'] for hold in taken['gate_holds']] == ['aisle']
    assert len(taken['annexes']) == 1 and taken['annexes'][0]['zones'] == ['dock']
    assert len(taken['new_receipts']) == 1

    again = cli(book_path, 'take-annexes', case_payload(
        order='order-resume', reader=READER, receipt=cover_receipt))
    assert again['new_receipts'] == []
    assert [doc['proof'] for doc in again['annexes']] == [doc['proof'] for doc in taken['annexes']]

    dock_receipt = taken['new_receipts'][0]
    dock_check = cli(book_path, 'verify', case_payload(
        order='order-resume', proof=dock_receipt['annex'], receipt=dock_receipt['receipt']))
    assert dock_check['valid'] is True, dock_check
    assert dock_check['lineage'][0]['lineage_matches'] is True

    old_cover_check = cli(book_path, 'verify', case_payload(
        order='order-resume', proof=cover_proof, receipt=cover_receipt))
    assert old_cover_check['kind'] == 'cover'
    assert old_cover_check['valid'] is True, old_cover_check
    assert old_cover_check['problems'] == []

    inspection = cli(book_path, 'inspect-order', case_payload(order='order-resume'))
    assert inspection['problems'] == [], inspection['problems']

    # 未启用诊断的人工归档订单：纸面审批仍有效，两区正文照常各发一份签验件。
    cli(book_path, 'prepare', case_payload(
        order='order-manual', reader=READER, policy='separate'))
    manual_cover = cli(book_path, 'take-cover',
                       case_payload(order='order-manual', reader=READER))
    manual_taken = cli(book_path, 'take-annexes', case_payload(
        order='order-manual', reader=READER,
        receipt=manual_cover['acknowledgement']['receipt']))
    assert manual_taken['state'] == 'received'
    assert manual_taken['received_zones'] == ['aisle', 'dock']
    assert len(manual_taken['annexes']) == 2

    return {
        'correction': correction,
        'cover': {'proof': cover_proof, 'receipt': cover_receipt, 'edition': cover_edition},
        'resumed': {
            'cover_receipt_matches': True,
            'gate_holds': resumed['gate_holds'],
            'pending_zones': resumed['pending_zones'],
        },
        'evidence': {
            'aisle_edition_0': aisle_ed0,
            'aisle_latest': aisle_latest,
            'dock_edition_0': dock_ed0,
            'dock_latest': dock_latest,
        },
        'take': taken,
        'retry_new_receipts': len(again['new_receipts']),
        'dock_check': {k: dock_check[k] for k in ('valid', 'zones', 'lineage')},
        'old_cover_check': {k: old_cover_check[k] for k in ('kind', 'valid', 'problems')},
        'problems': inspection['problems'],
        'manual_order': {'state': manual_taken['state'],
                         'received_zones': manual_taken['received_zones'],
                         'annex_count': len(manual_taken['annexes'])},
    }


def bound_cell(bound):
    if not bound:
        return '—'
    return f"`{bound['source']}` {frac(bound['rate_diff'])}"


def evidence_table(title, report):
    lines = [f'### {title}', '',
             '| 区 | 谱系版 | 原始配对总差 ΔC−T | 原始率差 | 排除区间（精确） | 结论 | 下界见证 | 上界见证 |',
             '|---|---:|---:|---:|---|---|---|---|']
    for zone in ('dock', 'aisle'):
        row = report[zone]
        verdict = row['verdict']
        if verdict['certified']:
            direction = '候选板少缺' if verdict['direction'] == 'trial' else '控制板少缺'
            conclusion = f"✅ 可签发（方向：{direction}，所有排除情形 ≥1/8）"
        else:
            conclusion = f"⛔ 证据不足（{', '.join(verdict['reasons'])}）"
        orig = row['original']
        lines.append(
            f"| `{zone}` | {row['edition']}（latest {row['latest']}） | "
            f"{orig['observed_delta']}（C {orig['control_missing']} / T {orig['trial_missing']}，"
            f"分母 {orig['expected']}） | {frac(orig['rate_diff'])} | "
            f"[{frac(row['interval']['lower'])}, {frac(row['interval']['upper'])}] | "
            f"{conclusion} | {bound_cell(row['bounds']['lower'])} | "
            f"{bound_cell(row['bounds']['upper'])} |")
    lines.append('')
    return '\n'.join(lines)


def write_report(leg_a, leg_b, dir_a, dir_b):
    a_ev = leg_a['robustness']
    b_ev = leg_b['evidence']
    b_aisle = b_ev['aisle_latest']
    b_dock = b_ev['dock_latest']
    report = f"""# GSB-1131 同案复跑报告：采集来源排除诊断与归档续领

生成日期：{date.today().isoformat()}
复跑命令：`PYTHONPATH=src python3 scripts/replay_1131.py`
账本 A（正常归档）：`{dir_a}`
账本 B（更正后续领）：`{dir_b}`

## 1. 诊断口径

- 每区计算 **控制板缺字率 − 候选板缺字率**：`r = (Σ control_missing − Σ trial_missing) / Σ expected`。
- 逐一排除**整个当前有效采集来源**（谱系活动分组），分母换成剩余配对的应读总字数；原始配对不重新采集。
- 门槛为精确分数 **1/8**（Fraction 比较，等号通过）。只有所有排除情形下同一块板都至少少缺 1/8，该区才 `certified`：
  - 所有 `r ≥ +1/8` → 候选板（trial）方向成立；
  - 所有 `r ≤ −1/8` → 控制板（control）方向成立；
  - 来源不足 2 个、区间穿过 ±1/8 门槛或方向不稳 → `insufficient-evidence` 并给出原因。
- 每个上下界都带 `witness`（来源键、成员配对、剩余对数/字数、两板缺字合计、精确率差与复核公式），可直接重跑 `robustness` 复核。

## 2. 两区证据对照

{evidence_table('腿 A：正常归档（更正前，edition 0；D0–D6、A0–A6 各自独立触发）', a_ev)}
{evidence_table('腿 B：登记 A1–A4 合并更正后（aisle edition 1；dock 不受区外更正影响）', {
    'dock': b_dock, 'aisle': b_aisle})}

### 关键见证

- **dock（两版不变）**：原始总差 +16（C=31, T=15, 应读 84），原始率差 `16/84 = 4/21 ≈ 0.1905`。
  七个逐一排除结果落在 **[13/72, 17/72] ≈ [0.1806, 0.2361]**：下界由排除 `D0` 给出
  （`D0/D1/D4/D5/D6` 同为 13/72），上界由排除 `D3`（唯一负差配对，Δ=−1）给出 `17/72`。
  所有值 ≥ 1/8（=9/72），且 `dock` edition 0 与 edition 1 的谱系摘要 `lineage` 完全一致
  （更正单只作用于 aisle 区），HTTP `POST /v1/robustness` 与 CLI 结果一致。
- **aisle 更正前**：原始总差 +31（C=42, T=11, 应读 100），原始率差 `31/100 = 0.31`。
  区间 **[25/88, 15/43] ≈ [0.2841, 0.3488]**，下界见证 `A3`、上界见证 `A6`，全部远超 1/8。
- **aisle 更正后**：合法更正单 `{CORRECTION_NOTICE}` 把 `A1,A2,A3,A4` 合并为来源
  `{MERGED_TRIGGER}`（影响 4 对，edition 0→1，活动来源 7→4）。再次逐一整源排除：
  排除 `A0` → `15/44`；排除合并源 `{MERGED_TRIGGER}`（剩余仅 A0/A5/A6，应读 36、总差 3）
  → **`1/12 ≈ 0.0833`**；排除 `A5` → `1/3`；排除 `A6` → `15/43`。
  精确区间变为 **[1/12, 15/43]**，下界见证就是合并采集源；`1/12 < 1/8`，
  区间穿过 +1/8 门槛 → 判定 `threshold-crossed`，**aisle 当前证据不足，不能签发诊断约束下的正文**。

## 3. 归档签验接入（选择 `separate` 区域终端策略）

站台两种签验方式均保持不变：`bound` 旧归档器每单一份完整正文、一次签验；`separate`
区域终端每区一份附件、各自签验。本复跑把新诊断以**可选订单承诺 `gate="exclusion"`**
接入 `separate`：`prepare` 时写入订单头，`take-annexes` 按**当时有效谱系**的判定过滤附件；
不传 `gate` 的订单仍是原来的人工纸面审批归档，行为完全不变。

### 腿 A：正常归档（订单 `order-normal`）

- 封面在 edition 0 生成（`cover.body.edition = {leg_a['cover']['edition']}`），回执与封面摘要绑定。
- 两区诊断均 `certified / trial`，`take-annexes` 一次发出 **2 份分区附件 = 2 份签验件**：
  `{', '.join(zone for doc in leg_a['take']['annexes'] for zone in doc['zones'])}`，订单状态 `received`。
- 两份附件 `verify` 全部 `valid=true`；旧封面 `verify` = `cover / valid=true / problems=[]`；
  `inspect-order` 无问题。

### 腿 B：先收封面、后更正、重开进程按原回执续领（订单 `order-resume`）

- 封面与原回执在更正前取得：cover `{leg_b['cover']['proof'][:16]}…`，
  更正后在全新 CLI 进程中 `resume-order` 仍返回同一封面回执
  （`cover_receipt_matches={leg_b['resumed']['cover_receipt_matches']}`）。
- `resume-order` 的 `gate_holds` 明确列出 `aisle`：`threshold-crossed`、区间下界 `1/12`；
  待交范围 `pending_zones = {leg_b['resumed']['pending_zones']}`。
- 用**原封面回执**调 `take-annexes`：诊断门只放行 `dock`，发出 **1 份 dock 附件 = 1 份签验件**
  （proof `{leg_b['take']['annexes'][0]['proof'][:16]}…`）；`aisle` 进入 `waiting_evidence=['aisle']`，
  订单状态 `partially-received`。重复续领幂等（新增回执 {leg_b['retry_new_receipts']} 份，附件不重复）。
- dock 附件 `verify valid={leg_b['dock_check']['valid']}`，且其证据版与当前 dock 谱系
  `lineage_matches={leg_b['dock_check']['lineage'][0]['lineage_matches']}`（区外更正不改变 dock 谱系）。
- **原封面验签**：`verify`（proof=原封面、receipt=原回执）→
  `kind={leg_b['old_cover_check']['kind']}`、`valid={leg_b['old_cover_check']['valid']}`、
  `problems={leg_b['old_cover_check']['problems']}`；`inspect-order` problems=`{leg_b['problems']}`。
  原封面与已收到的 dock 文件均可继续核对。
- 人工归档保留：同账本另开**未启用诊断**的订单 `order-manual`（仅靠主管 `approved` 纸面审批），
  更正后仍正常发出 **2 份分区附件**（状态 `{leg_b['manual_order']['state']}`，
  范围 `{leg_b['manual_order']['received_zones']}`，附件数 {leg_b['manual_order']['annex_count']}）。

## 4. 结论

1. **dock 的优势不依赖任何单次采集**：无论排除 D0–D6 中哪一个整源，候选板少缺率都在
   `[13/72, 17/72]` 内且全部 ≥ 1/8；A1–A4 合并更正不触及 dock，dock 可继续按区签发正文（1 份签验件）。
2. **aisle 的表面优势依赖 A1–A4 这一次合并采集**：把该源整体排除后率差跌到 `1/12 < 1/8`，
   区间穿过门槛；在证据补齐（例如拆分/复核更正单或补充采集）之前，诊断约束下 aisle 正文必须等待。
3. 归档台按订单承诺的诊断门执行：正常证据下 separate 单案发两区两份签验件；证据变更后续领
   只发通过核验的 dock 一份，aisle 列入等待范围；原封面回执在重启后继续有效，旧封面与已收文件验签不受影响。
4. 未启用 `gate="exclusion"` 的人工归档链路原样保留。
"""
    REPORT_PATH.write_text(report, encoding='utf-8')
    return report


def main():
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    dir_a = WORK_DIR / 'normal.book.json'
    dir_b = WORK_DIR / 'corrected.book.json'
    for path in (dir_a, dir_b):
        if path.exists():
            path.unlink()
        lock = path.with_name(path.name + '.lock')
        if lock.exists():
            lock.unlink()

    print(f'[1/2] 腿 A 正常归档：{dir_a}')
    leg_a = run_leg_a(dir_a)
    print(f"  dock 区间 {leg_a['robustness']['dock']['interval']} "
          f"cert={leg_a['robustness']['dock']['verdict']['certified']}")
    print(f"  aisle 区间 {leg_a['robustness']['aisle']['interval']} "
          f"cert={leg_a['robustness']['aisle']['verdict']['certified']}")
    print(f"  归档状态 {leg_a['take']['state']}，附件 {len(leg_a['take']['annexes'])} 份，"
          f"全部 verify={all(v['valid'] for v in leg_a['verifications'])}")

    print(f'[2/2] 腿 B 更正 + 重启续领：{dir_b}')
    leg_b = run_leg_b(dir_b)
    b = leg_b['evidence']
    print(f"  aisle ed0 区间 {b['aisle_edition_0']['interval']} cert=True")
    print(f"  aisle ed1 区间 {b['aisle_latest']['interval']} "
          f"cert={b['aisle_latest']['verdict']['certified']} reasons={b['aisle_latest']['verdict']['reasons']}")
    print(f"  dock ed1 区间 {b['dock_latest']['interval']} cert={b['dock_latest']['verdict']['certified']}")
    print(f"  续领状态 {leg_b['take']['state']}，收到 {leg_b['take']['received_zones']}，"
          f"等待 {leg_b['take']['waiting_evidence']}，附件 {len(leg_b['take']['annexes'])} 份")
    print(f"  旧封面验签 valid={leg_b['old_cover_check']['valid']}；"
          f"dock 验签 valid={leg_b['dock_check']['valid']}；"
          f"人工订单附件 {leg_b['manual_order']['annex_count']} 份")

    write_report(leg_a, leg_b, dir_a, dir_b)
    summary = {
        'book_normal': str(dir_a), 'book_corrected': str(dir_b),
        'report': str(REPORT_PATH),
        'dock_ed0': leg_a['robustness']['dock']['interval'],
        'aisle_ed0': leg_a['robustness']['aisle']['interval'],
        'aisle_ed1': b['aisle_latest']['interval'],
        'aisle_ed1_reasons': b['aisle_latest']['verdict']['reasons'],
        'leg_a_annexes': len(leg_a['take']['annexes']),
        'leg_b_issued_zones': leg_b['take']['received_zones'],
        'leg_b_waiting': leg_b['take']['waiting_evidence'],
        'old_cover_valid': leg_b['old_cover_check']['valid'],
        'manual_order_annexes': leg_b['manual_order']['annex_count'],
    }
    print('\n' + json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
