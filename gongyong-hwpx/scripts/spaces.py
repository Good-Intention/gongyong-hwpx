# -*- coding: utf-8 -*-
"""빈칸과 자간 — 작성(build.py)·정돈(tidy.py) 공통.

사람이 이어서 고칠 수 있는 문서(v2.18, 사용자 2026-12-17 '재편집은 상당히 어렵게 되어 있다 … 빈칸은 띄워쓰기로 만들어야하는데',
2026-12-18 '인간 사용자가 사용하지 않는 방법으로 문서를 예쁘게 만들었던 방식이 있다면 전면 개편'):
- 빈칸은 스페이스로 친 보통 빈칸만 쓴다. 고정폭 빈칸(Alt+Space)·묶음 빈칸·장평을 바꾼 빈칸을 넣지 않는다.
- 자간은 문단(표 칸) 통째 한 값, 좁히기만 한다. 글자·낱말마다 따로 주지 않는다. 다만 이름표 '(현    황)'까지는 그대로 두고 뒤 내용만 좁힌다 —
  문단마다 자간이 달라도 이름표 괄호가 위아래로 맞게(사용자 2026-12-20 '사업계획 좌우의 괄호와 맞춰서 위아래로').
- 머리 기호 앞 줄머리 빈칸은 문단 왼쪽 여백(또는 첫 줄 들여쓰기)으로 옮긴다 — 자리는 같고, 자간을 바꿔도 시작 자리가 움직이지 않는다.
"""
import copy
import re

from hwpx_lib import T, edit_run_text, fixed_cut, para_runs, para_text, plain_run, run_tabs, run_text, set_run_text
from layout import corner_gap, head_width, spacing_after  # noqa: F401 — head_width는 build_rules가 여기서 가져감

FW = "⎵"
_GAP = " ⎵⍽　\u00a0\u202f"
CORNER_SP = -50  # 기호 바로 뒤 「 앞 빈칸의 자간(한글이 주는 하한 -50% — 빈칸 폭의 절반만큼 당김)


def cut_runs(p, cuts):
    """글자 번호 cuts 자리에 조각 경계를 만든다(글만 든 보통 조각만 — 조종 글자가 든 조각은 그대로). 표가 든 조각은 글자 번호에 넣지 않음
    (layout.chars와 같은 셈)."""
    cuts = sorted(set(c for c in cuts if c > 0))
    pos = 0
    for r in [r for r in para_runs(p) if r.find(T("hp:tbl")) is None]:
        t = run_text(r)
        at, pos = pos, pos + len(t)
        inner = [c - at for c in cuts if at < c < pos]
        if not inner or r.find(T("hp:t")) is None or not plain_run(r):
            continue
        tabs, cur = run_tabs(r), r
        pieces = [t[a:b] for a, b in zip([0] + inner, inner + [len(t)])]
        used = pieces[0].count("\t")
        for piece in pieces[1:]:
            n = piece.count("\t")
            nxt = copy.deepcopy(r)
            set_run_text(nxt, piece, None, tabs[used:used + n])
            used += n
            cur.addnext(nxt)
            cur = nxt
        set_run_text(r, pieces[0], None, tabs[:pieces[0].count("\t")])


def set_corner(p, styles, hedit):
    """기호 바로 뒤 「 앞 빈칸 하나만 자간 CORNER_SP로(둘째 줄 자리·문단 자간은 그대로). 바꿨으면 True."""
    g = corner_gap(para_text(p))
    if g < 0:
        return False
    cut_runs(p, [g, g + 1])
    pos = 0
    for r in [r for r in para_runs(p) if r.find(T("hp:tbl")) is None]:
        t = run_text(r)
        at, pos = pos, pos + len(t)
        if at == g and t == " " and r.find(T("hp:t")) is not None:
            cid = r.get("charPrIDRef")
            if styles.char.get(cid, {}).get("spacing", 0) == CORNER_SP:
                return False
            r.set("charPrIDRef", hedit.char_spacing(cid, CORNER_SP))
            return True
    return False


def line_spacing(p, starts, deltas, styles, hedit, lay, floor, ceil):
    """줄마다 자간(사용자 2026-12-23 조판 기준 4 — '줄마다 자간을 따로 잡되 줄임은 -18%까지, 넓힘은 +2%까지, 한 문단 안에서는 줄마다
    거의 같게'). starts: 줄마다 첫 글자 번호(첫 줄은 0), deltas: 줄마다 지금 자간에 더할 값. 이름표까지는 그대로(fixed_cut), 첫 줄 머리
    기호 폭이 바뀌면 둘째 줄 자리도 옮긴다. 이미 하한 밑인 조각(기호 뒤 「 앞 빈칸 등)은 그대로. 바꿨으면 True."""
    intent = lay.intent_at(p, deltas[0], floor)
    runs = [r for r in para_runs(p) if r.find(T("hp:tbl")) is None]
    head = fixed_cut(runs)
    cut_runs(p, list(starts[1:]) + ([head] if head else []))
    hit, pos = False, 0
    for r in [r for r in para_runs(p) if r.find(T("hp:tbl")) is None]:
        t = run_text(r)
        at, pos = pos, pos + len(t)
        if r.find(T("hp:t")) is None or not t or pos <= head:
            continue
        k = max(i for i, s in enumerate(starts) if s <= at)
        cid = r.get("charPrIDRef")
        base = styles.char.get(cid, {}).get("spacing", 0)
        new = spacing_after(base, deltas[k], floor, ceil)
        if new != base:
            r.set("charPrIDRef", hedit.char_spacing(cid, new))
            hit = True
    if hit and abs(intent - styles.para.get(p.get("paraPrIDRef"), {}).get("intent", 0)) >= 1:
        p.set("paraPrIDRef", hedit.para_hang(p.get("paraPrIDRef"), -intent))
    return hit


def _cum(lay, p, k):
    return sum(c[1] for c in lay.chars(p)[:k])


def _solid(text, k):
    """앞 k글자 가운데 빈칸이 아닌 글자 수."""
    return sum(1 for ch in text[:k] if ch not in _GAP)


def plain_gaps(p, styles, hedit, lay, tab_proto):
    """문단의 고정폭·묶음 빈칸을 보통 빈칸으로(폭이 거의 같게 — 고정폭 둘 = 보통 하나, 장평 두 배 고정폭 하나 = 보통 하나). 글자 폭이
    달라져 둘째 줄 자리(내어쓰기)가 어긋나면 그만큼 옮긴다. 바꿨으면 True. 견본(앞 판이 만든 문서 등)을 새 문서로 쓸 때만 부른다 —
    다른 사람이 쓴 문서를 정돈할 때는 원래 있던 것을 그대로 둔다."""
    text = para_text(p)
    if not any(ch in text for ch in "⎵⍽\u00a0\u202f"):
        return False
    pp = styles.para.get(p.get("paraPrIDRef"), {})
    hang = -pp.get("intent", 0)
    k = lay.hang_pos(p, hang, tol=0.6) if hang > 0 else 0
    old_w, solid = (_cum(lay, p, k), _solid(text, k)) if k else (0.0, 0)
    changed = False
    for r in para_runs(p):
        t = run_text(r)
        if r.find(T("hp:t")) is None or not plain_run(r) or not any(ch in t for ch in "⎵⍽\u00a0\u202f"):
            continue
        cid = r.get("charPrIDRef")
        ratio = styles.char.get(cid, {}).get("ratio", 100)
        if not t.strip(_GAP) and ratio >= 150:  # 옛 판(v2.17까지)의 '장평 두 배 고정폭 빈칸' 조각
            new = t.replace(FW, " ")
            r.set("charPrIDRef", hedit.char_ratio(cid, max(50, int(round(ratio / 2)))))
        else:
            new = re.sub(FW + "+", lambda m: " " * max(1, int(round(len(m.group(0)) / 2))), t)
        edit_run_text(r, re.sub("[⍽\u00a0\u202f]", " ", new), tab_proto)
        changed = True
    if changed and k:
        text, n, k2 = para_text(p), 0, 0
        for i, ch in enumerate(text):
            if ch in _GAP:
                continue
            if n == solid:
                k2 = i
                break
            n += 1
        d = _cum(lay, p, k2) - old_w if k2 else 0
        if abs(d) > 1:
            p.set("paraPrIDRef", hedit.para_hang(p.get("paraPrIDRef"), hang + d))
    return changed


def one_spacing(p, styles, hedit, lay):
    """문단 안에 자간이 여러 값이면(머리 기호·낫표 앞 글자에 따로 준 자간 — 앞 판이 만든 문서 등) 글자가 가장 많이 쓴 한 값으로. 머리 폭이
    달라진 만큼 둘째 줄 자리(내어쓰기)도 옮긴다. 위·아래 첨자 조각은 뺌. 견본을 새 문서로 쓸 때만 부른다. 바꿨으면 True."""
    seen, runs = {}, []
    for r in para_runs(p):
        t = run_text(r)
        c = styles.char.get(r.get("charPrIDRef"), {})
        if r.find(T("hp:t")) is None or r.find(T("hp:tbl")) is not None or not t or not plain_run(r):
            continue
        runs.append(r)
        n = len(t.strip(_GAP))
        seen[c.get("spacing", 0)] = seen.get(c.get("spacing", 0), 0) + n
    if len(seen) < 2:
        return False
    want = max(seen, key=lambda k: (seen[k], -abs(k)))
    hang = -styles.para.get(p.get("paraPrIDRef"), {}).get("intent", 0)
    k = lay.hang_pos(p, hang, tol=0.6) if hang > 0 else 0
    old_w = _cum(lay, p, k) if k else 0.0
    for r in runs:
        cid = r.get("charPrIDRef")
        if styles.char.get(cid, {}).get("spacing", 0) != want:
            r.set("charPrIDRef", hedit.char_spacing(cid, want))
    if k:
        d = _cum(lay, p, k) - old_w
        if abs(d) > 1:
            p.set("paraPrIDRef", hedit.para_hang(p.get("paraPrIDRef"), hang + d))
    return True


def shift_spacing(p, d, styles, hedit, lay, floor):
    """문단(칸 글) 통째로 자간을 d만큼 — 낱말·글자마다 나누지 않고 한 값으로(사람이 글을 잡고 자간을 줄이는 것과 같게). 이름표가 있으면
    이름표까지는 그대로 두고 뒤 내용만(fixed_cut — 이름표와 내용이 한 조각이면 그 자리에서 둘로 나눔). 이름표가 없는 문단은 머리 기호
    폭도 줄므로 둘째 줄 자리(내어쓰기)를 새 폭에 맞춘다. 바꿨으면 True."""
    intent = lay.intent_at(p, d, floor)
    hit = False
    runs = [r for r in para_runs(p) if r.find(T("hp:tbl")) is None]
    head, pos = fixed_cut(runs), 0
    for r in runs:
        t = run_text(r)
        at, pos = pos, pos + len(t)
        if r.find(T("hp:t")) is None or pos <= head:
            continue
        cid = r.get("charPrIDRef")
        base = styles.char.get(cid, {}).get("spacing", 0)
        new = spacing_after(base, d, floor)
        if new == base:
            continue
        if at < head:
            tabs, tail = run_tabs(r), copy.deepcopy(r)
            n = t[:head - at].count("\t")
            set_run_text(r, t[:head - at], None, tabs[:n])
            set_run_text(tail, t[head - at:], None, tabs[n:])
            r.addnext(tail)
            r = tail
        r.set("charPrIDRef", hedit.char_spacing(cid, new))
        hit = True
    if hit and abs(intent - styles.para.get(p.get("paraPrIDRef"), {}).get("intent", 0)) >= 1:
        p.set("paraPrIDRef", hedit.para_hang(p.get("paraPrIDRef"), -intent))
    return hit


def lead_to_margin(p, styles, hedit, lay, split, fonts_ok, tab_proto, w, plain=False):
    """머리 기호 앞 줄머리 빈칸(보통·고정폭)을 지우고 그 폭만큼 문단 여백으로 — 첫 줄 자리·둘째 줄 자리 모두 그대로.
    plain이면 머리 기호 없이 빈칸으로 들인 문단('      (갑설) …')도(첫 줄 들여쓰기로 — 옛 판은 빈칸 조각만 자간 0으로 갈랐음).
    fonts_ok(p): 보통 빈칸 폭을 믿을 수 있는 글꼴인가(고정폭 빈칸만이면 묻지 않음). 옮겼으면 True."""
    text = para_text(p)
    m = re.match(r"^[ ⎵⍽]+", text)
    if not m or not (split(text)[1] or (plain and text.strip(_GAP) and "\t" not in text)):
        return False
    pp = styles.para.get(p.get("paraPrIDRef"), {})
    if pp.get("align") in ("CENTER", "RIGHT"):
        return False
    lead = m.group(0)
    if lead.strip(FW) and not fonts_ok(p):
        return False
    chs, _ = lay.para_lines(p, w)
    # 기호 없이 들인 줄은 자간 0%일 때의 폭으로 — 줄마다 자간이 달라도 (갑설)·(을설)의 시작 자리가 같게(받은 글 2026-11-26 5번)
    width = sum(c[4] if plain and not split(text)[1] and len(c) > 4 else c[1] for c in chs[:len(lead)])
    left_n, todo = len(lead), []
    for r in para_runs(p):
        if not left_n:
            break
        t = run_text(r)
        if not t:
            continue
        if not (plain_run(r)):
            return False
        cut = min(left_n, len(t))
        todo.append((r, t[cut:]))
        left_n -= cut
    if left_n:
        return False
    for r, t in todo:
        edit_run_text(r, t, tab_proto)
    left, intent = pp.get("left", 0), pp.get("intent", 0)
    first = left + max(intent, 0) + width
    rest = left + max(-intent, 0)
    pid = hedit.para_margin(p.get("paraPrIDRef"), "left", min(first, rest))
    pid = hedit.para_hang(pid, rest - first if rest > first else -(first - rest))
    p.set("paraPrIDRef", pid)
    return True
