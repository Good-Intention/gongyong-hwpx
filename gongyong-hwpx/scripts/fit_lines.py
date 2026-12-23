# -*- coding: utf-8 -*-
"""줄 맞춤(Fitter의 일부): 문단 통째 자간을 좁혀 끝 줄·벌어진 줄을 당기기, 그래도 오른쪽이 7% 넘게 비는 줄은 줄마다 자간(-18~+2%, 한 문단
안에서는 거의 같게 — 사용자 2026-12-23 조판 기준 4), 기호 바로 뒤 「 앞 빈칸 줄이기(기준 3), 둘째 줄 자리(조문 번호·화살표 뒤). 줄 바꿈을
넣지 않는다(v2.18). 못 고친 줄은 글을 고치라고 알린다."""
from fit_base import *  # noqa: F401,F403 — 상수·공통 함수(HWPUNIT_PER_MM, T, re, copy …)
from hwpx_lib import edit_run_text, fixed_head, plain_run, quote_indent  # noqa: E402
from spaces import line_spacing, set_corner, shift_spacing  # noqa: E402


LONG_PARTICLE_RE = re.compile(r"\S+?(으로써|으로서|으로|에서|에게|에는|에도|까지|부터|보다|처럼|하여|되어|이라는|라는|이므로|하므로|하는|되는)$")


def loose_hint(chs, s, e, used, avail):
    """벌어진 줄(s~e)을 고칠 자리 — 다음 줄 첫 낱말이 넘어가 생긴 것이므로 그 낱말과 모자란 폭(글자 수), 이 줄에서 줄일 거리
    (쉼표·긴 조사·띄어쓰기)를 짧은 글로(받은 요청 2026-11-22 9번: 정돈 뒤 남은 줄마다 고칠 낱말 위치와 고쳐 쓸 후보를 함께).
    글은 도구가 고치지 않는다 — 쓰는 쪽이 고를 거리."""
    body = [c for c in chs[s:e] if c[0] not in (" ", "⎵", "⍽", NL)]
    if not body:
        return ""
    em = max(c[2] for c in body)
    k = e
    while k < len(chs) and chs[k][0] in " ⎵⍽":
        k += 1
    w_end = k
    while w_end < len(chs) and chs[w_end][0] not in (" ", "⎵", "⍽", NL):
        w_end += 1
    word = "".join(c[0] for c in chs[k:w_end])
    if not word:
        return ""
    space = next((c[1] for c in chs[s:e] if c[0] == " "), em / 2)
    need = (sum(c[1] for c in chs[k:w_end]) + space - (avail - used)) / em
    line = "".join(c[0] for c in chs[s:e]).replace("⎵", " ").replace("⍽", " ")
    words = line.split()
    longs = [w.rstrip(",.·") for w in words if LONG_PARTICLE_RE.match(w.rstrip(",.·"))][:3]
    cand = []
    if line.count(","):
        cand.append(f"쉼표 {line.count(',')}곳")
    if longs:
        cand.append("·".join(f"‘{w}’" for w in longs))
    if len(words) > 1:
        cand.append(f"띄어쓰기 {len(words) - 1}곳 중 붙여 쓸 곳")
    return (f"‘{word}’가 넘어감 — 이 줄을 {max(need, 0.1):.1f}자 줄이면 올라감"
            + (f"(줄일 거리: {', '.join(cand)})" if cand else ""))


def loose_line(chs, s, e, used, avail):
    """빈칸이 크게 벌어지는 줄인가: 덜 찬 줄(LOOSE 밑)이거나, 빈칸이 적어 빈칸 하나가 글자 폭의 SPREAD_EM배 넘게 늘어나는 줄
    (소하천 문서 71번 — 87.7% 찼지만 빈칸 셋이 1.4글자씩 벌어짐, 검사만이 놓쳤음 2026-11-15)."""
    if used / avail < LOOSE:
        return True
    seg = chs[s:e]
    while seg and seg[-1][0] == " ":
        seg = seg[:-1]
    spaces = sum(1 for c in seg if c[0] == " ")
    body = [c for c in seg if c[0] not in (" ", "⎵", "⍽", NL)]
    if not body or spaces <= 0:
        return False
    em = max(c[2] for c in body)  # 글자 크기(HWPUNIT — chars의 셋째 칸은 1/100pt)
    return (avail - used) / spaces / em >= SPREAD_EM


class LineFit:
    # ------------------------------------------------------------ 줄 맞춤
    def checked(self, p):
        """자간을 바꿔도 되는 문단인가: 한글로 줄 바꿈을 맞대어 본 글꼴(휴먼명조·중고딕)만 쓴 문단.
        다른 글꼴(HY헤드라인M 등)은 어림 오차가 2%를 넘은 적이 있어(2026-10-31 실측) 자간을 건드리지 않는다."""
        faces = {self.st.char.get(r.get("charPrIDRef"), {}).get("font") for r in para_runs(p)
                 if r.find(T("hp:t")) is not None and run_text(r).strip()}
        return bool(faces) and all(self.lay.m.checked(f) for f in faces)

    def set_delta(self, p, d):
        """문단 통째 자간을 d만큼(좁히기) — 이름표까지는 그대로 두고 뒤 내용만, 둘째 줄 자리도 새 폭으로(spaces.shift_spacing)."""
        shift_spacing(p, d, self.st, self.b.hedit, self.lay, FLOOR)

    def corner_gaps(self):
        """머리 기호 바로 뒤가 「이면 둘째 줄은 '기호 뒤 한 칸' 자리 그대로 두고 「 앞 빈칸만 줄인다(사용자 2026-12-23 조판 기준 3 — 「 앞이
        한 칸 더 빈 것처럼 보이는 착시를 없앰). 한글이 빈칸에 줄 수 있는 자간은 -50%까지라 빈칸 폭의 절반만큼 당겨진다."""
        n = sum(set_corner(p, self.st, self.b.hedit) for p, _ in self.text_boxes() if self.checked(p))
        if n:
            self.notes.append(f"머리 기호 바로 뒤가 「인 문단 {n}개는 「 앞 빈칸을 줄였습니다(둘째 줄은 기호 뒤 한 칸 자리 그대로).")

    def fit_lines(self):
        self.corner_gaps()
        done = []
        for p, box_w in self.text_boxes():
            if not self.checked(p):
                continue
            chs, lines = self.lay.para_lines(p, box_w)
            if len(lines) < 2:
                continue
            s, e, used, _ = lines[-1]
            full = lines[0][3]  # 첫 줄 폭 기준(이름표 뒤로 내어쓴 둘째 줄은 좁아 비율이 커 보임)
            words = len("".join(c[0] for c in chs[s:e]).split())
            if used > full * SHORT_LAST and words > 1:
                continue
            d = self._pull_line(p, box_w, chs, lines)
            if d is not None:
                self.set_delta(p, d)
                done.append(d)
        if done:
            self.notes.append(f"마지막 줄에 짧은 낱말만 남던 문단 {len(done)}개는 자간을 조금 줄여"
                              f"({pct_range(done)}) 한 줄을 줄였습니다.")
        self.fit_quotes()
        self.fit_sparse()

    def _pull_line(self, p, box_w, chs, lines):
        """한 줄을 없애는 자간 가운데 가장 덜 줄이는 값(없으면 None). 한 줄을 없애느라 오른쪽이 7% 넘게 비는 줄이 새로 생기는 값은 뺀다 —
        끝 줄 한두 낱말보다 조판 기준 4(사용자 2026-12-23)가 먼저. 이것이 없어 만든 문서를 다시 다듬으면 첫 줄이 11% 비었음."""
        was = bool(self.loose_lines(p, chs, lines))
        for d in range(-1, FLOOR - 1, -1):
            c2, l2 = self.lay.para_lines(p, box_w, delta=d, shrink=SLACK, floor=FLOOR)
            if len(l2) < len(lines) and (was or not self.loose_lines(p, c2, l2)):
                return d
        return None

    @staticmethod
    def _orphan(cs, ls):
        """마지막 줄에 짧은 낱말 하나만 남는가."""
        s, e, used, _ = ls[-1]
        return (len(ls) > 1 and used < ls[0][3] * SHORT_LAST
                and len("".join(c[0] for c in cs[s:e]).split()) <= 1)

    @staticmethod
    def _quote_score(cs, ls):
        """끝 줄을 뺀 줄들 가운데 가장 덜 찬 줄의 채움 비율(한 줄이면 1.0). 줄 바꿈으로 끝나는 줄은 한글이 벌리지 않아 뺀다."""
        fills = [used / avail for _, e, used, avail in ls[:-1]
                 if avail and "\n" not in (cs[e - 1][0] if e else "", cs[e][0] if e < len(cs) else "")]
        return min(fills) if fills else 1.0

    def _quote_hang(self, p):
        """조문 상자의 항·호·목 번호 줄(①·1.·가. 등)은 왼쪽 끝에서 시작하고 둘째 줄을 기호 뒤 첫 글자 밑에(사용자 2026-11-10 견본 두 벌을 보고
        '1번 내어쓰기'). '제○조(…)' 줄은 그대로.
        들임은 단계마다(사용자 2026-11-11): 항(①)은 왼쪽 끝, 호(1.)는 두 칸(글자 하나 폭), 목(가.)은 네 칸 — 계획의 앞 빈칸은 빼고 여백으로.
        내어쓰기나 들임을 바꿨으면 True."""
        lvl = quote_indent(para_text(p))
        moved = False
        if lvl is not None:
            for r in para_runs(p):  # 앞 빈칸은 여백이 맡음(그대로 두면 여백에 더해 두 번 들어감)
                t = run_text(r)
                if r.find(T("hp:t")) is None or not plain_run(r):
                    if t.strip():
                        break
                    continue
                lead = len(t) - len(t.lstrip(" 	⎵⍽　"))
                if lead:
                    edit_run_text(r, t[lead:], self.b.tab_proto)
                if t[lead:]:
                    break
            size = next((self.st.char.get(r.get("charPrIDRef"), {}).get("size", 10) for r in para_runs(p) if run_text(r).strip()), 10)
            want = int(round(self.b.law_paras.get(p, 0) + lvl * size * 100))  # 상자 없는 참고 근거법령은 ○ 글자 자리부터
            pp = self.st.para.get(p.get("paraPrIDRef"), {})
            if abs(pp.get("left", 0) - want) > 1:
                p.set("paraPrIDRef", self.b.hedit.para_margin(p.get("paraPrIDRef"), "left", want))
                moved = True
        k = len(split_marker(para_text(p))[0])
        if not k:
            return moved
        hang = sum(c[1] for c in self.lay.chars(p)[:k])
        pp = self.st.para.get(p.get("paraPrIDRef"), {})
        if abs(-pp.get("intent", 0) - hang) <= 1:
            return moved
        # 표 칸 글머리표 규칙의 1.5mm 띄움은 조문 상자에 걸지 않으므로(_bullet_cells) 위 단계별 들임에서 시작
        p.set("paraPrIDRef", self.b.hedit.para_hang(p.get("paraPrIDRef"), hang))
        return True

    def fit_quotes(self):
        """제목 걸친 상자(조문 발췌) 안 인용 글은 양쪽 정렬이라, 줄이 덜 차면 그만큼 낱말 사이가 벌어진다(사용자 2026-11-10 '조문 상자 안의
        끝도 양끝이 맞아야 한다 … 이 그림에서 「예산안을」은 올릴 수 있었다'). 인용 글이라 낱말을 빼지 않고 문단 통째 자간만 좁힌다 —
        하한(FLOOR)까지 바꿔 보며 끝 줄을 뺀 줄 가운데 가장 덜 찬 줄을 잰다. 그 줄이 이미 97%(PULL) 차면 그대로, 아니면 97%에 닿는 값
        가운데 가장 덜 바꾸는 값, 닿는 값이 없으면 가장 많이 차는 값(0.5%p 안이면 덜 바꾸는 값). 끝 줄에 외톨이 낱말이 새로 생기는 값은
        뺀다. 자간은 0보다 넓히지 않는다(v2.18). 되풀이해도 같다(지금 값이 늘 후보)."""
        done, hung = [], 0
        for p, box_w in self.quote_boxes():
            if not self.checked(p) or self.st.para.get(p.get("paraPrIDRef"), {}).get("align") not in ("JUSTIFY", "DISTRIBUTE"):
                continue
            hung += self._quote_hang(p)  # 줄 나눔이 바뀌므로 자간을 재기 전에
            chs, lines = self.lay.para_lines(p, box_w)
            if not lines:
                continue
            was_orphan = self._orphan(chs, lines)
            cur = self._content_spacing(p)
            scored = []
            for d in range(FLOOR - cur, max(0, -cur) + 1):
                c2, l2 = self.lay.para_lines(p, box_w, delta=d, shrink=SLACK, floor=FLOOR)
                if not l2 or len(l2) > len(lines) or (self._orphan(c2, l2) and not was_orphan):
                    continue  # 줄 수는 늘리지 않음(정돈 quote_fit과 같은 셈)
                scored.append((self._quote_score(c2, l2), d))
            if not scored:
                continue
            # 목표는 줄마다 PULL(97%) — 이미 차 있으면 그대로, 못 미치면 닿는 값 가운데 가장 덜 바꾸는 값, 끝내 못 닿으면 가장 많이 차는
            # 값(0.5%p 안이면 덜 바꾸는 값). '가장 많이 차는 값'만 고르면 98% 찬 문단도 0.5%p를 더 채우려 -18%로 조였음(시안 회귀 bsc)
            top = max(s for s, _ in scored)
            goal = min(top, PULL) - 0.005
            d = min((d for s, d in scored if s >= goal), key=lambda v: (abs(v), v))
            if d:
                self.set_delta(p, d)
                done.append(self._content_spacing(p))
        if done:
            self.notes.append(f"조문 발췌(제목 걸친 상자·참고 근거법령) 글 {len(done)}문단은 양쪽 정렬로 두고 문단 자간을 바꿔({pct_range(done)}) "
                              "줄마다 끝선까지 고르게 채웠습니다(인용 글은 그대로).")
        if hung:
            self.notes.append(f"조문 발췌(제목 걸친 상자·참고 근거법령)의 항·호·목 번호 줄 {hung}개는 항은 조문 왼쪽 끝, 호 두 칸·목 네 칸 들이고 "
                              "둘째 줄을 번호 뒤 첫 글자 밑에 맞췄습니다.")

    def _content_spacing(self, p):
        """문단에서 글자 수가 가장 많은 자간 — 줄 맞춤이 이미 바꾼 값을 알아보는 기준."""
        count = {}
        for r in para_runs(p):
            t = run_text(r)
            if r.find(T("hp:t")) is not None and t:
                sp = self.st.char.get(r.get("charPrIDRef"), {}).get("spacing", 0)
                if sp >= FLOOR:  # 옛 판이 따옴표·가운데점에 준 조각(-25% 등)은 빼고 잼
                    count[sp] = count.get(sp, 0) + len(t)
        return max(count, key=count.get) if count else 0

    def _sparse_pass(self):
        """다음 낱말이 넘어가 양쪽 정렬로 빈칸이 벌어질 줄(쓴 폭 < 97%)이 있으면 문단 통째 자간을 줄여(-18%까지) 다음 낱말을 그 줄로 당겨 본다
        (사용자 수정본 규칙: 넘친 글자는 자간을 줄여 한 줄에). 당길 수 없으면 그대로 두고 알린다 — 자간을 늘리지 않음(v2.18).
        돌려주는 것: 줄인 값들."""
        pulled = []
        for p, box_w in self.text_boxes():
            if not self.checked(p):
                continue
            chs, lines = self.lay.para_lines(p, box_w)
            if len(lines) < 2:
                continue

            def sparse(ls, limit):
                # 강제 줄 바꿈으로 끝나는 줄은 한글이 벌리지 않으므로 성긴 줄로 치지 않는다
                return any(used / avail < limit and "\n" not in (chs[e - 1][0], chs[e][0] if e < len(chs) else "")
                           for _, e, used, avail in ls[:-1])

            if not sparse(lines, PULL):
                continue
            was_orphan = self._orphan(chs, lines)
            for d in range(-1, FLOOR - 1, -1):
                c2, l2 = self.lay.para_lines(p, box_w, delta=d, shrink=SLACK, floor=FLOOR)
                if self._orphan(c2, l2) and not was_orphan:
                    continue  # 당기면 마지막 줄에 외톨이 낱말이 생김 → 이 값은 쓰지 않음
                if len(l2) <= len(lines) and not sparse(l2, PULL):
                    self.set_delta(p, d)
                    pulled.append(d)
                    break
        return pulled

    def _line_plan(self, p, box_w, r, s0, chs_at):
        """기준 값 r(지금 문단 자간 s0에 더할 값) 둘레 ±LINE_WIN 안에서 줄마다 자간을 골라 줄을 위에서부터 다시 짠다. 줄마다: 이미 93% 차면
        기준 값, 아니면 다음 낱말을 끌어올리는 값 가운데 가장 덜 줄이는 값(어림 여유 SLACK 안), 그것도 안 되면 넓혀서(+2%까지) 93%에 닿는
        가장 작은 값, 다 안 되면 기준 값. 돌려주는 것: (줄 첫 글자 번호들, 줄마다 더할 값, 줄 목록, 끝 줄 뺀 줄의 가장 낮은 채움) 또는 None."""
        lo, hi = max(FLOOR - s0, r - LINE_WIN), min(LINE_CEIL - s0, r + LINE_WIN)
        if lo > hi:
            return None
        ref = min(max(r, lo), hi)
        condense = self.st.para.get(p.get("paraPrIDRef"), {}).get("condense", 0)
        n = len(chs_at(0))
        pos, starts, deltas, lines, rest_w = 0, [], [], [], None

        def one(d):
            cs = chs_at(d)
            fw = self.lay.widths(p, box_w, d)[0] if not lines else rest_w
            s, e, used, _ = self.lay.wrap(cs[pos:], fw, fw, condense)[0]
            return pos + e, used, fw

        while pos < n:
            e0, u0, fw = one(ref)
            pick = ref
            if e0 < n and u0 / fw < LINE_GOAL:
                pulls = [d for d in range(lo, ref) if (lambda x: x[0] > e0 and x[1] <= x[2] * SLACK)(one(d))]
                if pulls:
                    pick = max(pulls)
                else:
                    pick = next((d for d in range(ref + 1, hi + 1) if (lambda x: x[0] == e0 and x[1] / x[2] >= LINE_GOAL)(one(d))), ref)
            e, used, fw = one(pick)
            if e <= pos:
                return None
            if not lines:
                rest_w = self.lay.widths(p, box_w, pick)[1]
            starts.append(pos)
            deltas.append(pick)
            lines.append((pos, e, used, fw))
            pos = e
            cs = chs_at(pick)
            while pos < n and cs[pos][0] in (" ", "　"):
                pos += 1
        fills = [u / a for _, _, u, a in lines[:-1]]
        return starts, deltas, lines, (min(fills) if fills else 1.0)

    def fit_line_spacing(self):
        """문단 통째 자간으로도 오른쪽이 7% 넘게 비는 줄(끝 줄 빼고)이 남으면 줄마다 자간을 따로 잡는다(사용자 2026-12-23 조판 기준 4 — 윗줄
        자간을 줄여 아랫줄 글을 끌어올리는 것이 먼저, 넓힘은 +2%까지, 줄임은 -18%까지, 한 문단 안에서는 줄마다 거의 같게). 기준 값을 0에서
        한 칸씩 줄여 가며 모든 줄이 93% 차는 첫 값을 쓴다 — 줄 수가 늘거나 끝 줄에 외톨이 낱말이 새로 생기는 값은 뺀다. 자간만으로 안 되면
        그대로 두고 글을 고치라고 알린다(fit_sparse). 줄 바꿈·탭이 든 문단은 그대로."""
        done = []
        for p, box_w in self.text_boxes():
            text = para_text(p)
            if not self.checked(p) or "\n" in text or "\t" in text:
                continue
            if self.st.para.get(p.get("paraPrIDRef"), {}).get("align") not in ("LEFT", "JUSTIFY", "DISTRIBUTE"):
                continue
            chs, lines = self.lay.para_lines(p, box_w)
            if len(lines) < 2 or min(u / a for _, _, u, a in lines[:-1]) >= LINE_GOAL:
                continue
            s0 = self._content_spacing(p)
            was = self._orphan(chs, lines)
            cache = {}

            def chs_at(d):
                if d not in cache:
                    cache[d] = self.lay.chars(p, d, FLOOR)
                return cache[d]

            for r in range(0, FLOOR - s0 - 1, -1):
                got = self._line_plan(p, box_w, r, s0, chs_at)
                if got is None:
                    continue
                starts, deltas, ls, low = got
                if len(ls) > len(lines) or (self._orphan(chs, ls) and not was) or low < LINE_GOAL:
                    continue
                line_spacing(p, starts, deltas, self.st, self.b.hedit, self.lay, FLOOR, LINE_CEIL)
                done.append(sorted({s0 + d for d in deltas}))
                break
        if done:
            spread = sorted({v for vs in done for v in vs})
            self.notes.append(f"오른쪽이 7% 넘게 비던 줄이 있는 문단 {len(done)}개는 줄마다 자간을 따로 잡아(자간 {spread[0]:+d}~{spread[-1]:+d}%, "
                              "한 문단 안에서는 4%p 안) 아랫줄 글을 끌어올렸습니다.")

    def loose_lines(self, p, chs, lines):
        """끝 줄을 뺀 덜 찬 줄 번호들. 양쪽 정렬이면 빈칸이 크게 벌어지는 줄(loose_line), 왼쪽 정렬로 둔 본문 줄(build_rules.body_left —
        머리 기호·이름표가 있는 줄)이면 85%도 안 차 오른쪽 끝이 크게 비는 줄. 가운데 정렬 등은 보지 않는다. 줄 바꿈으로 끝나는 줄은 한글이
        벌리지 않으므로 세지 않음(만든 뒤 검사만이 '빈칸 큰 줄'로 보던 것 — 평가 2026-11-09)."""
        align, text = self.st.para.get(p.get("paraPrIDRef"), {}).get("align"), para_text(p)
        left = align == "LEFT" and p.getparent().tag != T("hp:subList") and bool(marker_level(text) or fixed_head(text))
        if align not in ("JUSTIFY", "DISTRIBUTE") and not left:
            return []
        # 왼쪽 정렬 본문 줄은 오른쪽이 7% 넘게 비면(사용자 2026-12-23 조판 기준 4 — 옛 기준 85%)
        return [k for k, (s, e, used, avail) in enumerate(lines[:-1])
                if (used / avail < LINE_GOAL if left else loose_line(chs, s, e, used, avail))
                and "\n" not in (chs[e - 1][0], chs[e][0] if e < len(chs) else "")]

    def fit_sparse(self):
        """벌어질 줄 당기기 → 화살표 뒤 둘째 줄 자리 → 끝 줄 한두 낱말 당기기. 남은 벌어진 줄·짧은 끝 줄은 글을 고치라고 알린다."""
        pulled = self._sparse_pass()
        if pulled:
            self.notes.append(f"다음 낱말이 넘어가 빈칸이 크게 벌어질 문단 {len(pulled)}개는 문단 자간을 줄여"
                              f"({pct_range(pulled)}) 그 낱말을 앞줄로 당겼습니다.")
        if getattr(self.b, "arrow_hang", False):  # 계획 arrow_hang: true일 때만(기본은 기호 다음 첫 글자 — 사용자 2026-12-23)
            self.arrow_hangs()
        self.pull_short_ends()
        self._sparse_pass()  # 둘째 줄 자리가 바뀐 문단을 다시 — 안 재면 두 번째 다듬기가 또 바꿨음(평가 2026-11-09)
        self.fit_line_spacing()
        loose = []
        for p, box_w in self.text_boxes():
            chs, lines = self.lay.para_lines(p, box_w)
            bad = self.loose_lines(p, chs, lines)
            if bad:
                text = para_text(p)
                # 상자·표 칸 안 문단이면 밝힌다 — 같은 글이 본문에도 있으면 어느 쪽인지 알 수 없었음(시험 2026-11-12: 표지 개요 상자의 줄)
                inside = "(상자·표 칸 안) " if any(a.tag == T("hp:tc") for a in p.iterancestors()) else ""
                hint = loose_hint(chs, *lines[bad[0]])  # 고칠 낱말 위치·모자란 폭·줄일 거리(받은 요청 2026-11-22 9번)
                loose.append(f"‘{inside}{text[head_length(text):].replace('⎵', ' ').strip()[:14]}…’"
                             + (f"({bad[0] + 1}째 줄 끝 — {hint})" if hint else ""))
        if loose:
            self.notes.append(fix_note(f"그래도 덜 찬 줄(오른쪽 끝이 크게 비거나 빈칸이 크게 벌어지는 줄)이 남은 문단 {len(loose)}개 — 긴 낱말이 다음 줄로 넘어감. "
                              "낱말을 줄이거나 순서를 바꾸거나 두 줄로 나누면 좋아집니다(고쳐 쓴 글은 --try로 미리 시험): "
                              + ", ".join(loose)))
        if not getattr(self, "defer_hints", False):
            self.report_short_ends()

    def _cut_need(self, p, lines):
        """두 줄 문단이 몇 자만 줄이면(자간 -18%까지 줄인 상태에서) 한 줄에 들어가는지 — 낱말 하나(CUT_MAX자 안)로 되면 그 글자 수, 아니면 0.
        없어도 되는 낱말 하나를 빼는 편이 낫다(사용자 원칙 2026-11-01: '인간은 컨텍스트로 이해할 수 있다'). 낱말을 고르는 것은 글을 쓰는
        쪽(Claude)이 한다."""
        if len(lines) != 2 or not self.checked(p):
            return 0
        chs = self.lay.chars(p, delta=FLOOR, floor=FLOOR)
        need = sum(c[1] for c in chs if c[0] != NL) - lines[0][3] * SLACK
        body = [c[1] for c in chs[head_length(para_text(p)):] if c[0] not in (" ", NL, "⎵", "⍽")]
        if need <= 0 or not body:
            return 0
        n = int(need / (sum(body) / len(body))) + 1
        return n if n <= CUT_MAX else 0

    def _short_end(self, p, box_w):
        """끝 줄에 한두 낱말(두서너 자)만 남은 두 줄 이상 문단이면 그 줄들, 아니면 None."""
        if self.st.para.get(p.get("paraPrIDRef"), {}).get("align") not in ("JUSTIFY", "DISTRIBUTE", "LEFT"):
            return None
        chs, lines = self.lay.para_lines(p, box_w)
        if len(lines) < 2:
            return None
        s, e, used, _ = lines[-1]
        words = len("".join(c[0] for c in chs[s:e]).split())
        return lines if used < lines[0][3] * SHORT_LAST and words <= 2 else None

    def report_short_ends(self):
        """자간으로도 못 올린 짧은 끝 줄 — 낱말 하나를 빼면 되는 문단은 '한 줄 줄이기 후보'로, 나머지는 따로 알린다. 줄 바꿈을 넣어 위 줄
        낱말을 함께 내리던 것은 하지 않는다(v2.18 — 사람이 글을 고치면 줄 가운데가 끊김)."""
        hints, short = [], []
        for p, box_w in self.text_boxes():
            lines = self._short_end(p, box_w)
            if lines is None:
                continue
            text = para_text(p)
            n = self._cut_need(p, lines)
            if n:
                hints.append((re.sub(r"\s+", " ", (split_marker(text)[2] or text).replace("⎵", " ").replace("⍽", " ")).strip()[:22], n))
            else:
                short.append(text[head_length(text):].replace("⎵", " ").strip()[:14])
        if hints:
            self.notes.append(fix_note(f"한 줄 줄이기 후보 {len(hints)}개 — 없어도 되는 낱말 하나(조사·꾸밈말·겹친 말)를 빼면 "
                              "한 줄에 들어갑니다(뜻·숫자·이름은 그대로, 지금은 끝 줄에 한두 낱말만 남음): "
                              + ", ".join(f"‘{t}…’(약 {n}자)" for t, n in hints)))
        if short:
            self.notes.append(fix_note(f"끝 줄에 한두 낱말만 남은 문단 {len(short)}개 — 자간으로도 당기지 못했습니다. 글을 조금 줄이거나 "
                              "낱말 순서를 바꾸면 됩니다: " + ", ".join(f"‘{t}…’" for t in short)))

    def arrow_hangs(self):
        """화살표(⇒ → ➜)가 든 두 줄 이상 문단: 글은 한 줄을 채우고 내려온다(사용자 원칙 2026-11-04). 화살표 뒤 내용이 둘째 줄로 이어지면
        둘째 줄부터를 화살표 뒤 첫 글자 밑에 맞춘다(사용자 수정본·결정 2026-11-01 — 화살표가 첫 줄 앞쪽 ARROW_HANG_AT 안에 있고 줄 수가
        늘지 않을 때, 문단 내어쓰기로만). 머리 기호·이름표·괄호 안의 화살표는 보지 않는다."""
        hung = 0
        for p, box_w in self.text_boxes():
            if not self.checked(p):
                continue
            if self.st.para.get(p.get("paraPrIDRef"), {}).get("align") not in ("JUSTIFY", "DISTRIBUTE", "LEFT"):
                continue
            chs, lines = self.lay.para_lines(p, box_w)
            if len(lines) < 2 or any(c[0] == "\n" for c in chs):
                continue
            s1, e1, _, _ = lines[0]
            head = head_length(para_text(p))
            depth, inside = 0, set()  # 괄호 안 글자 자리 — '(’25년 316대 → ’26년 336대)'처럼 괄호 안 화살표는 범위·변화 표시라
            for i, c in enumerate(chs):  # 글의 갈래가 아니다(둘째 줄을 그 뒤 82mm에 맞추던 것, 사용자 작업 2026-11-06)
                if c[0] in "(（[〔":
                    depth += 1
                elif c[0] in ")）]〕":
                    depth = max(0, depth - 1)
                elif depth:
                    inside.add(i)
            arrows = [i for i in range(s1, e1) if chs[i][0] in ARROWS and i > head and i not in inside]
            if not arrows:
                continue
            a = arrows[-1]  # 첫 줄의 마지막 화살표 — 그 뒤 내용이 둘째 줄로 갈라짐
            if a == 0 or chs[a - 1][0] != " ":
                continue
            k = a + 1
            while k < len(chs) and chs[k][0] in " ⎵⍽":
                k += 1
            hang = sum(c[1] for c in chs[:k])
            if k >= len(chs) or hang > box_w * ARROW_HANG_AT:
                continue
            pid0 = p.get("paraPrIDRef")
            p.set("paraPrIDRef", self.b.hedit.para_hang(pid0, hang))
            if len(self.lay.para_lines(p, box_w)[1]) > len(lines):
                p.set("paraPrIDRef", pid0)
                continue
            hung += 1
        if hung:
            self.notes.append(f"화살표 뒤 내용이 다음 줄로 이어지는 문단 {hung}개는 둘째 줄부터를 화살표 뒤 첫 글자 밑에 맞췄습니다.")

    def pull_short_ends(self):
        """끝 줄에 한두 낱말(두서너 자)만 남은 문단은 문단 자간을 줄여 한 줄을 없애 본다 — 앞 단계(벌어진 줄 당기기·화살표 자리)로 줄이 달라진
        문단까지 다시. 안 되면 글을 고치라고 알린다(report_short_ends)."""
        for p, box_w in self.text_boxes():
            lines = self._short_end(p, box_w) if self.checked(p) else None
            if lines is None:
                continue
            d = self._pull_line(p, box_w, self.lay.para_lines(p, box_w)[0], lines)
            if d is not None:
                self.set_delta(p, d)
