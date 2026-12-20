# -*- coding: utf-8 -*-
"""사용자 원칙에 따른 자동 맞춤(한글 프로그램 없이 layout.py 어림 계산으로).

줄 맞춤은 fit_lines.py, 표 맞춤은 fit_tables.py, 쪽 맞춤·참고 쪽은 fit_pages.py에 있고 이 파일의 Fitter가 셋을 합친다.
상수·공통 함수(cover_end 등)는 fit_base.py. 다른 파일은 지금처럼 `from fit import Fitter, cover_end, ARROWS …`로 쓴다.
"""
from fit_base import *  # noqa: F401,F403
from fit_lines import LineFit  # noqa: E402
from fit_pages import PageFit  # noqa: E402
from fit_tables import TableFit  # noqa: E402


class Fitter(LineFit, TableFit, PageFit):
    def __init__(self, builder):
        self.b = builder
        self.st = builder.styles
        self.lay = Layout(builder.styles, builder.metrics)
        pg = page_info(builder.sec)
        self.body_w = pg["body_width"] * HWPUNIT_PER_MM
        self.body_h = (pg["height"] - pg["top"] - pg["bottom"] - pg["header"] - pg["footer"]) * HWPUNIT_PER_MM
        self.forced = set()  # force_breaks가 쪽 나눔을 넣은 문단(묶음째 다음 쪽으로 넘김)
        self.min_line = MIN_LINE  # 쪽 맞춤 줄 간격 하한
        self.notes = []

    def paras(self):
        return [p for p in self.b.sec if p.tag == T("hp:p")]

    def text_boxes(self):
        """자동 줄 맞춤 대상 글 문단과 그 문단이 쓸 수 있는 폭: 본문 문단 + 한 칸짜리 상자(제목·요약 상자) 안 문단."""
        out = []
        for p in self.paras():
            tables = para_tables(p)
            if not tables:
                if para_text(p).strip() and p not in self.b.law_paras:  # 참고 근거법령 조문은 인용 글(quote_boxes)
                    out.append((p, self.body_w))
                continue
            for tbl in tables:
                grid = table_grid(tbl)
                if len(grid) != 1:
                    continue
                tc = grid[0][4]
                w = int(tc.find(T("hp:cellSz")).get("width", "0")) - self._cell_margin(tbl, tc)
                for cp in cell_paras(tc):
                    if para_text(cp).strip():
                        out.append((cp, w))
        return out

    def quote_boxes(self):
        """제목 걸친 상자(조문 발췌 등) 본문 칸의 글 문단과 그 칸 안쪽 폭. text_boxes와 따로 둔다 — 인용 글이라 화살표·연결어·끝 줄
        내리기 같은 줄 바꿈 넣기와 '낱말 빼기' 알림을 쓰지 않고, 자간으로만 끝선을 맞춘다(fit_quotes, 사용자 2026-11-10)."""
        out = []
        for p in self.paras():
            if p in self.b.law_paras:  # 상자 없이 둔 참고 근거법령 조문 줄(build_rules.law_refs) — 본문 폭에서
                out.append((p, self.body_w))
                continue
            for tbl in para_tables(p):
                tc = self._caption_content(tbl, table_grid(tbl))
                if tc is None:
                    continue
                w = int(tc.find(T("hp:cellSz")).get("width", "0")) - self._cell_margin(tbl, tc)
                for cp in cell_paras(tc):
                    if para_text(cp).strip() and not para_tables(cp):
                        out.append((cp, w))
        return out

    # ------------------------------------------------------------ 표지
    def fit_cover(self):
        """표지(첫 쪽: 시 슬로건 그림 + 제목 띠 + 개요 상자 + 대구시 마크·부서명)의 위아래 자리를 빈 줄로 맞춘다(문단 위 간격을 쓰지 않음 —
        v2.18, 사람이 Enter로 넣고 빼는 것과 같게). 대구시 문서 표지를 본뜸(사용자 2026-11-01): 슬로건은 쪽 맨 위, 제목 띠는 본문 높이의
        COVER_TITLE_AT쯤, 마크·부서명은 쪽 아래(8mm 안팎), 정사각형 개요 상자는 제목 띠와 마크 사이 가운데."""
        paras = self.paras()
        end = cover_end(paras)
        if end is None:
            return
        for p in [p for p in paras[:end] if is_blank(p)]:  # 계획에 든 빈 줄은 빼고 다시 놓음
            self.b.sec.remove(p)
            paras.remove(p)
            end -= 1
        cover = paras[:end]
        tbls = [i for i, p in enumerate(cover) if para_tables(p)]
        last_pic = max((i for i, p in enumerate(cover) if para_pics(p)), default=None)
        if not tbls or last_pic is None or last_pic < tbls[0]:
            return
        band = tbls[0]
        box = next((i for i in tbls[1:] if i < last_pic), None)
        if box is not None:
            self._widen_cover_box(para_tables(cover[box])[0])
        spots = [i for i in (band, box, last_pic) if i is not None]
        for i in spots:
            self.b._no_gap(cover[i])
        unit = self.b.blank_para("line")
        if unit is None:
            return
        h = self.lay.para_height(unit, self.body_w)[0]
        total = sum(self.lay.para_height(p, self.body_w)[0] for p in cover)
        top = sum(self.lay.para_height(p, self.body_w)[0] for p in cover[:band])
        room = int((self.body_h - COVER_BOTTOM_GAP - total) // h)  # 넣을 수 있는 빈 줄 수
        rest = len(spots) - 1
        if room < len(spots):
            if self.body_h - SAFETY / 2 - total < len(spots) * h:
                self.notes.append(fix_note("표지 글이 길어 한 쪽에 다 들어가지 않을 수 있습니다 — 개요 상자 글을 줄이세요."))
            room = max(0, min(len(spots), int((self.body_h - SAFETY / 2 - total) // h)))
        above = min(max(1, round((self.body_h * COVER_TITLE_AT - top) / h)), max(0, room - rest))
        left = room - above
        counts = [above] + ([left // 2, left - left // 2] if rest == 2 else [left])
        for i, n in zip(spots, counts):
            for _ in range(n):
                cover[i].addprevious(copy.deepcopy(unit))
        first = self.paras()[0]
        if first is not cover[0]:  # 슬로건 없는 표지 — 쪽 설정(secPr)은 늘 문서 첫 문단에 있어야 한글이 연다
            k = 0
            for r in [r for r in para_runs(cover[0]) if any(is_struct(ch) for ch in r)]:
                if not all(is_struct(ch) for ch in r):
                    r0, r = r, copy.deepcopy(r)
                    for ch in [ch for ch in r if not is_struct(ch)]:
                        r.remove(ch)
                    for ch in [ch for ch in r0 if is_struct(ch)]:
                        r0.remove(ch)
                first.insert(k, r)
                k += 1
        self.notes.append(f"표지: 제목 띠는 위에서 {(top + above * h) / HWPUNIT_PER_MM:.0f}mm, "
                          + ("개요 상자는 제목 띠와 기관 마크 사이 가운데, " if box is not None else "")
                          + f"마크·부서명은 쪽 아래에 두었습니다(빈 줄 {sum(counts)}개로).")

    def _widen_cover_box(self, tbl):
        """표지 개요 상자: 가장 긴 줄이 칸 폭을 넘으면 상자를 COVER_BOX_MAX까지 넓힌다(○ 줄이 두 줄로 꺾이지 않게)."""
        grid = table_grid(tbl)
        if len(grid) != 1:
            return
        tc = grid[0][4]
        cur = int(tc.find(T("hp:cellSz")).get("width", "0"))
        need = max((self._natural(tbl, tc), cur))
        new = min(need, COVER_BOX_MAX)
        if new <= cur:
            return
        tc.find(T("hp:cellSz")).set("width", str(int(new)))
        tbl.find(T("hp:sz")).set("width", str(int(new)))
        self.notes.append(f"표지 개요 상자를 글에 맞춰 {new / HWPUNIT_PER_MM:.0f}mm로 넓혔습니다"
                          + ("(상한 — 긴 ○ 줄은 줄여 쓰세요)." if need > COVER_BOX_MAX else "."))

    def order_hints(self):
        """□ 묶음마다 줄 수가 달라 쪽 아래가 비거나 묶음이 두 쪽에 걸치면, 이웃한 □ 두 묶음의 순서를 바꿔 보고 쪽이 더
        꽉 차는 바꿈을 알린다(사용자 허락 2026-11-01: 내용을 크게 바꾸지 않는 한 순서를 바꿔도 됨). 순서를 실제로 바꿀지는
        뜻을 아는 글쓴이가 정한다 — 첫 묶음(근거법령)·로마자 장 제목 묶음·참고는 움직이지 않는다. 쪽 맞춤(fit_pages)이
        쪽 나눔을 박기 전에 불러 두 차례를 같은 조건으로 어림한다(어림이므로 숫자는 참고)."""
        paras = self.paras()
        heads = self.heads()
        ref_i = next((i for i, p in enumerate(paras) if self._is_ref_head(p)), len(paras))
        body0 = cover_end(paras) or 0
        starts = sorted(i for i, p in enumerate(paras) if p in heads and body0 <= i < ref_i)
        if len(starts) < 3:
            return
        blocks = [(s, starts[k + 1] if k + 1 < len(starts) else ref_i) for k, s in enumerate(starts)]
        lim = self.body_h - SAFETY

        def score(seq):
            where, used = self.lay.paginate(seq, self.body_w, lim, heads, BLOCK_GAP)
            first, last = where[body0][0], where[len(seq) - 1][1]
            gaps = [max(0.0, lim - used[k]) / self.body_h for k in range(first, last)]
            return len(self.lay.split), last - first, round(sum(g * g for g in gaps), 4), gaps

        def label(s):
            return re.sub(r"^[□\s⎵⍽]+", "", para_text(paras[s])).strip()[:12]

        try:
            base_seq = paras[:ref_i]
            base = score(base_seq)
            best = None
            for k in range(1, len(blocks) - 1):
                (a0, a1), (b0, b1) = blocks[k], blocks[k + 1]
                if any(re.match(r"\s*[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]", para_text(paras[s])) for s in (a0, b0)):
                    continue  # 로마자 장 제목은 움직이지 않음
                seq = paras[:a0] + paras[b0:b1] + paras[a0:a1] + paras[b1:ref_i]
                sc = score(seq)
                if sc[:3] < base[:3] and (best is None or sc[:3] < best[0][:3]):
                    best = (sc, a0, b0)
        finally:
            self.lay.paginate(paras, self.body_w, lim, heads, BLOCK_GAP)  # split 등을 지금 차례로 되돌림
        if best is None:
            return
        sc, a0, b0 = best
        worst = max(base[3], default=0)
        after = max(sc[3], default=0)
        why = []
        if sc[0] < base[0]:
            why.append(f"두 쪽에 걸친 □ 묶음 {base[0]}→{sc[0]}개")
        if sc[1] < base[1]:
            why.append(f"본문 {base[1] + 1}→{sc[1] + 1}쪽")
        if worst - after > 0.02:
            why.append(f"가장 빈 쪽 아래 {worst * 100:.0f}%→{after * 100:.0f}%")
        if not why:
            return
        self.notes.append(f"쪽을 꽉 채우려면 순서 바꾸기를 검토하세요: □ ‘{label(a0)}’와 □ ‘{label(b0)}’를 맞바꾸면 "
                          + ", ".join(why) + "(쪽 맞춤 전 어림) — 뜻이 그대로일 때만 계획에서 순서를 바꿉니다(내용을 크게 바꾸지 않는 한 됨).")
        self._order_hint = (self.notes[-1], sc[0], sc[1], body0, ref_i)

    def drop_moot_order_hint(self):
        """쪽 맞춤을 끝낸 문서가 이미 '순서를 바꾼 것'만큼 좋으면(걸친 묶음 수·본문 쪽 수가 같거나 적음) 순서 바꾸기 알림을 뺀다 —
        맞춤 전 어림으로 '본문 3→2쪽'이라 알리는데 맞춘 문서가 이미 2쪽이면 할 일이 없는 알림이고, 글 쓰는 쪽은 번번이 따져 본다
        (시험 2026-11-12: 두 주문 모두 이 알림을 읽고 '바꾸지 않음'으로 끝남)."""
        hint = getattr(self, "_order_hint", None)
        if not hint or hint[0] not in self.notes:
            return
        note, splits, pages, body0, ref_i = hint
        paras = self.paras()
        ref_now = next((i for i, p in enumerate(paras) if self._is_ref_head(p)), len(paras))
        if ref_now <= body0:
            return
        try:
            where, used = self.lay.paginate(paras[:ref_now], self.body_w, self.body_h - SAFETY, self.heads(), BLOCK_GAP)
            first, last = where[body0][0], where[ref_now - 1][1]
            now = (len(self.lay.split), last - first)
        finally:
            self.lay.paginate(paras, self.body_w, self.body_h - SAFETY, self.heads(), BLOCK_GAP)
        if now[0] <= splits and now[1] <= pages:
            self.notes.remove(note)

    def report(self):
        """어림 쪽 수와 쪽마다 채운 비율."""
        where, used = self.lay.paginate(self.paras(), self.body_w, self.body_h, self.heads(), BLOCK_GAP)
        fill = ", ".join(f"{k + 1}쪽 {min(100, round(u / self.body_h * 100))}%" for k, u in enumerate(used))
        if cover_end(self.paras()) is not None:  # 쪽 번호는 종이 차례(표지가 1쪽, 본문 쪽 번호는 2쪽부터 1로 찍힘)
            fill = "1쪽 표지" + fill[fill.index(","):] if "," in fill else "1쪽 표지"
        unknown = sorted(self.lay.m.unknown)
        msg = f"어림 쪽 수 {len(used)}쪽({fill})"
        if self.lay.split:
            paras = self.paras()
            names = ", ".join(f"‘{para_text(paras[s]).strip()[:12]}’" for s in self.lay.split)
            msg += (f" — 두 쪽에 걸친 □ 묶음 {len(self.lay.split)}개({names}): 줄 간격으로도 한 쪽에 안 들어가니 "
                    "그 묶음 글을 줄이거나 앞 묶음을 줄이세요")
        if unknown:
            msg += f" — 폭 표에 없는 글꼴({', '.join(unknown)})은 어림값으로 계산함"
        return fix_note(msg) if self.lay.split else msg
