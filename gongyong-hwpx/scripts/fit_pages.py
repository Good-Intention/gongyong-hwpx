# -*- coding: utf-8 -*-
"""쪽 맞춤(Fitter의 일부): □·○ 묶음 한 쪽에, 줄 간격·빈 줄·그래프 높이, 한 쪽 넘는 표, 빈 쪽 채우기, 참고 쪽 채우기."""
from fit_base import *  # noqa: F401,F403 — 상수·공통 함수(HWPUNIT_PER_MM, T, re, copy …)

DITTO = ("〃", "″", '"', "＂")  # '위와 같음' 표시만 든 칸


class PageFit:
    # ------------------------------------------------------------ 쪽 맞춤
    def spacers(self):
        """쪽 맞춤이 줄 간격을 100%로 좁혀 볼 수 있는 빈 줄(□ 사이 한 줄 빈 줄) — 좁은 빈 줄은 빼고. 빈 줄이 한 가지뿐인 올린 견본은 그대로 둔다."""
        kinds = {round(self.b._pitch(p)) for p in self.b.protos if is_blank(p)}
        if not getattr(self.b, "blank_rhythm", False) and len(kinds) < 2:
            return []
        low = min(kinds, default=0)
        return [p for p in self.paras() if is_blank(p) and para_runs(p) and self.b._pitch(p) > max(low, NARROW_MAX)
                and self.st.para.get(p.get("paraPrIDRef"), {}).get("line_type") == "PERCENT"
                and self.st.para.get(p.get("paraPrIDRef"), {}).get("line", 0) > SPACER_LINE]

    def heads(self):
        """큰 묶음의 첫 문단: Ⅰ.·□ 제목(바로 앞도 제목이면 그 앞 제목부터)과 참고 머리표(한 줄짜리 여러 칸 표).
        큰 묶음은 다음 큰 묶음 앞까지 — 가급적 한 쪽에 들어가게 한다(사용자 원칙 9, 2026-10-31)."""
        out, prev_head = set(), False
        for p in self.paras():
            if is_blank(p):
                continue  # Ⅰ. 제목·참고 머리표와 그 아래 □ 사이 좁은 빈 줄
            tables = para_tables(p)
            is_head = ((marker_level(para_text(p)) == 1 and not is_table_title(p)) if not tables
                       else tables[0].get("rowCnt") == "1" and tables[0].get("colCnt") != "1")
            if is_head and not prev_head:
                out.add(p)
            prev_head = is_head
        return out

    def badness(self, seg):
        where, used = self.lay.paginate(seg, self.body_w, self.body_h - SAFETY, self.heads(), BLOCK_GAP)
        gaps = sum(self.body_h - u for u in used[:-1] if self.body_h - u > self.body_h * BIG_GAP)
        # 한 쪽에 들어갈 만한 □ 묶음이 두 쪽에 걸치면(끝 ○ 하나만 다음 쪽으로 떨어지는 등) 줄 간격을 줄여서라도
        # 한 쪽에 넣는다 — '(시제품) 줄이 다음 장으로 넘어감' 사용자 지적(2026-10-31). 쪽 수를 늘리는 것보다는 가볍게 친다.
        split = len(self.lay.split) * self.body_h * 2
        return len(used) * self.body_h * 10 + split + gaps, len(used)

    def fit_pages(self):
        """본문 줄 간격(5%씩, 140%까지)·□ 사이 빈 줄·요약 상자 아래 빈 줄을 **문서 전체에 한 값으로** 바꿔 보고, 쪽 수가 줄거나 쪽 아래 큰 빈 곳·
        두 쪽에 걸친 □ 묶음이 주는 것 가운데 가장 덜 바꾼 것을 고른다(쪽·묶음마다 다른 줄 간격을 주지 않음 — v2.18, 사람이 이어서 고칠 때
        같은 종류 줄의 줄 간격이 모두 같게). 그래프 높이는 그래프마다."""
        segs, cur = [], []
        for p in self.paras():
            if p.get("pageBreak") == "1" and cur:
                segs.append(cur)
                cur = []
            cur.append(p)
        if cur:
            segs.append(cur)
        fixed = getattr(self, "fixed_rhythm", False)
        # 계획 line_pct로 본문 줄 간격을 정한 문서는 빈 줄도 그대로 둔다(받은 글 2026-11-26 2번: 190% 의뢰서에서 쪽 맞춤이 빈 줄 15개를
        # 100%로 좁힘) — 쪽 맞춤은 그래프 높이·묶음 나누기만
        spacers = [] if fixed else self.spacers()
        summary_gap = None if fixed or not segs else self._summary_gap(segs[0])
        if summary_gap in spacers:
            spacers.remove(summary_gap)
        elif not getattr(self.b, "blank_rhythm", False):
            summary_gap = None
        texts = [p for p in self.paras() if not para_tables(p) and para_text(p).strip()
                 and self.st.para.get(p.get("paraPrIDRef"), {}).get("line_type") == "PERCENT"]
        paras = self.paras()
        narrows = [] if fixed or not getattr(self.b, "blank_rhythm", False) else [  # ○ 묶음 사이 등 좁은 빈 줄
            p for p in paras if is_blank(p) and self.b._pitch(p) <= NARROW_MAX]
        saved = {p: (p.get("paraPrIDRef"), [r.get("charPrIDRef") for r in para_runs(p)])
                 for p in spacers + texts + narrows + ([summary_gap] if summary_gap is not None else [])}
        figs = [[(t, cells) for p in seg for t in para_tables(p) for cells in [self._figure_cells(t)] if cells] for seg in segs]
        size_of = lambda el: el.find(T("hp:cellSz" if el.tag == T("hp:tc") else "hp:sz"))  # noqa: E731
        fig_h = {el: int(size_of(el).get("height", "0")) for seg in figs for t, cells in seg for el in [t, *cells]}

        def restore():
            for p, (pid, cids) in saved.items():
                p.set("paraPrIDRef", pid)
                for r, c in zip(para_runs(p), cids):
                    r.set("charPrIDRef", c)

        def restore_figs(seg):
            for t, cells in seg:
                for el in [t, *cells]:
                    size_of(el).set("height", str(fig_h[el]))

        def shrink_fig(t, cells, pct):
            # 표가 한두 줄 넘쳐 거의 빈 쪽이 생길 때는 그 묶음의 그래프 높이를 줄인다(사용자 2026-11-04
            # '이럴땐 그래프의 높이를 줄이면 되죠') — 그림 칸(크기에 맞춤 채우기)만 낮추고 그래프 제목 칸·너비는 그대로
            cut = 0
            for tc in cells:
                new = int(round(fig_h[tc] * (100 - pct) / 100))
                size_of(tc).set("height", str(new))
                cut += fig_h[tc] - new
            size_of(t).set("height", str(fig_h[t] - cut))

        lines_now = [self.st.para.get(saved[p][0], {}).get("line", 0) for p in texts]
        body = max(set(lines_now), key=lines_now.count) if lines_now else 0  # 본문 줄 간격(가장 많이 쓴 값)
        narrow = self.b.blank_para("narrow") if summary_gap is not None else None

        def line_to(v):
            # 본문 줄 간격(가장 많이 쓴 값)을 v로 낮추고, 그보다 넓은 줄(제목 250·190·170% 등)은 같은 폭(본문 − v)만큼만
            # 낮춰 위계를 지킨다 — 옛 판은 v보다 넓은 줄을 모두 v로 맞춰 제목이 본문과 같아졌음(사용자 작업 2026-11-06)
            for p in texts:
                pid = saved[p][0]
                cur = self.st.para.get(pid, {}).get("line", 0)
                new = cur - (body - v) if cur >= body else (v if cur > v else cur)
                if p in self.b.law_paras or p in self.b.law_notes:  # 참고 근거법령은 160%까지만(사용자 2026-11-18)
                    new = max(new, min(cur, LAW_LINE_MIN))
                if new != cur:
                    p.set("paraPrIDRef", self.b.hedit.para_line(pid, new))

        def apply(v, sp, summ, half=False):
            restore()
            if v != body:
                line_to(v)
            if sp:
                # 한 줄 빈 줄을 좁은 빈 줄(8pt)로 바꾸면 □ 사이가 너무 좁다는 사용자 의견(2026-10-31)
                # → 글자 크기는 두고 줄 간격만 100%로(14pt 기준 약 7.9mm → 4.9mm)
                for p in spacers:
                    p.set("paraPrIDRef", self.b.hedit.para_line(saved[p][0], SPACER_LINE))
            if summ:
                # 요약 상자 아래 빈 줄(근거법령 위)만 좁은 빈 줄로 — 다른 □ 사이·○ 사이는 그대로(사용자 2026-11-05)
                summary_gap.set("paraPrIDRef", narrow.get("paraPrIDRef"))
                for r in para_runs(summary_gap):
                    r.set("charPrIDRef", para_runs(narrow)[0].get("charPrIDRef"))
            if half:
                for p in narrows + ([summary_gap] if summ else []):
                    for r in para_runs(p):
                        cid = r.get("charPrIDRef")
                        r.set("charPrIDRef", self.b.hedit.char_size(cid, -self.st.char.get(cid, {}).get("size", 8) / 2))

        memo, narrow_set, spacer_set = {}, set(narrows), set(spacers)

        def seg_best(k, v, sp, summ, half):
            """묶음 k의 (나쁨, 쪽 수, 그래프 값, 그래프 안) — 지금 적용된 줄 간격에서. 그 묶음과 상관없는 선택은 다시 재지 않음."""
            seg = segs[k]
            key = (k, v, sp and any(p in spacer_set for p in seg), summ and k == 0, half and any(p in narrow_set for p in seg))
            if key in memo:
                return memo[key]
            best = self.badness(seg) + (0, None)
            for t, cells in figs[k]:
                for pct in FIG_SHRINK:
                    shrink_fig(t, cells, pct)
                    bad, pages = self.badness(seg)
                    if bad < best[0] - 1 or (abs(bad - best[0]) <= 1 and pct * FIG_COST < best[2]):
                        best = (bad, pages, pct * FIG_COST, (t, cells, pct))
                    restore_figs([(t, cells)])
            memo[key] = best
            return best

        def score(v, sp, summ, half=False):
            apply(v, sp, summ, half)
            rows = [seg_best(k, v, sp, summ, half) for k in range(len(segs))]
            cost = (body - v) + SPACER_COST * sp + SUMMARY_GAP_COST * summ + NARROW_HALF_COST * half + sum(r[2] for r in rows)
            return sum(r[0] for r in rows), cost, sum(r[1] for r in rows), (v, sp, summ, half), [r[3] for r in rows]

        steps = [] if fixed or body <= self.min_line else list(range(body - 5, self.min_line - 1, -5))
        self.lay.row_cache, self.lay.row_nocache = {}, {t for seg in figs for t, _ in seg}
        best = None
        for v in [body] + steps:
            for sp in ([0, 1] if spacers else [0]):
                for summ in ([0, 1] if summary_gap is not None else [0]):
                    got = score(v, sp, summ)
                    if best is None or got[0] < best[0] - 1 or (abs(got[0] - best[0]) <= 1 and got[1] < best[1]):
                        best = got
        if steps and narrows:  # 마지막 수단: 좁은 빈 줄을 반 높이로 — 쪽 수가 줄 때만
            got = score(steps[-1], int(bool(spacers)), int(summary_gap is not None), True)
            if got[2] < best[2] and got[0] < best[0] - 1:
                best = got
        self.lay.row_cache = None
        v, sp, summ, half = best[3]
        apply(v, sp, summ, half)
        done = []
        if v != body:
            done.append(f"본문 줄 간격 {body}→{v}%(문서 전체)")
        if sp:
            done.append("□ 사이 빈 줄 조금 좁힘(문서 전체)")
        if summ:
            done.append("요약 상자 아래는 좁은 빈 줄")
        if half:
            done.append("좁은 빈 줄(○ 사이 등) 반으로(문서 전체)")
        pcts = []
        for pick in best[4]:
            if pick:
                shrink_fig(*pick)
                pcts.append(pick[2])
        if pcts:
            done.append("그래프 높이 " + "·".join(f"{x}%" for x in pcts) + " 줄임")
        if done:
            self.notes.append("쪽이 애매하게 넘어가지 않도록 맞췄습니다: " + ", ".join(done) + ".")
        self.force_breaks()

    def _summary_gap(self, seg):
        """그 묶음(첫 쪽)에서 요약 상자 바로 아래 빈 줄 — 제목 상자(한 칸 표) → 날짜·부서 줄 → 요약 상자(한 칸 표) → 빈 줄. 없으면 None."""
        head = seg[:6]
        for k, p in enumerate(head):
            if k == 0 or k + 1 >= len(head) or para_tables(p) or not DATE_HEAD_RE.match(para_text(p)):
                continue
            box = head[k + 1]
            tables = para_tables(box)
            if not tables or tables[0].get("rowCnt") != "1" or tables[0].get("colCnt") != "1":
                return None
            nxt = head[k + 2] if k + 2 < len(head) else None
            return nxt if nxt is not None and is_blank(nxt) else None
        return None

    def force_breaks(self):
        """묶음(□·○와 그 아래 -·*·※·표)이 쪽 끝에 다 들어가지 않아 다음 쪽으로 넘어갈 자리에는 쪽 나눔을 직접 넣는다.
        한글의 '다음 문단과 함께'는 표가 든 문단에서 묶음을 다 끌고 가지 않을 때가 있어(실측), 계산한 대로 쪽을 나눈다."""
        paras = self.paras()
        heads = self.heads()
        # 쪽 맞춤(badness)과 같은 높이(본문 - SAFETY)로 나눈다 — 높이가 다르면 □ 블록 가운데에 쪽 나눔이 들어감(2026-10-31).
        # 묶음 나누기가 마지막에 잰 어림을 그대로 씀(같은 문서를 한 번 더 재면 긴 표 문서에서 0.6초쯤 더 걸림)
        where = self._loosen_chains(paras, heads)
        if where is None:
            where, _ = self.lay.paginate(paras, self.body_w, self.body_h - SAFETY, heads, BLOCK_GAP)
        # 쪽 나눔은 묶음 머리(□·○·이름표 문단·표 묶음)에만 박는다 — 이어지는 '-' 문단(논증 둘째 문단 등)은 한글이 스스로 넘기게
        # (받은 요청 2026-11-22 1번: 의뢰서 갑설 둘째 '-' 문단에 쪽 나눔이 박힘 — 문단 보호가 걸린 문단이 쪽 끝에 안 들어가 넘어간 것을
        #  쪽 나눔으로 박으면 글을 고친 뒤에도 그 자리에 남음)
        targets = {i for i in self.lay.moved if self._break_head(paras, i)}
        # 어림으로 쪽 맨 위에서 시작하는 □·참고 묶음도 쪽 나눔을 박아 둔다: 한글 쪽 내용이 어림보다 조금 짧으면
        # □ 제목과 표 머리 줄만 앞 쪽 끝에 남는 일이 있었음(2026-10-31 시험 문서 참고1)
        for i, p in enumerate(paras):
            if p in heads and i > 0 and where[i][0] > 0:
                k = i - 1
                while k >= 0 and self._blank(paras[k]):
                    k -= 1
                if k >= 0 and where[k][1] < where[i][0]:
                    targets.add(i)
        n, dropped = 0, 0
        for i in sorted(targets):
            if i > 0 and paras[i].get("pageBreak") != "1":
                paras[i].set("pageBreak", "1")
                self.forced.add(paras[i])
                n += 1
            # 쪽 나눔 바로 앞 빈 줄은 앞 쪽 끝에 남거나 빈 쪽을 만들 뿐이라 뺀다
            k = i - 1
            while k > 0 and self._blank(paras[k]) and paras[k].get("pageBreak") != "1":
                self.b.sec.remove(paras[k])
                dropped += 1
                k -= 1
        if n:
            self.notes.append(f"쪽 끝에 다 들어가지 않는 묶음 {n}곳은 묶음째 다음 쪽에서 시작하게 했습니다.")

    def _keeps(self, p):
        return self.st.para.get(p.get("paraPrIDRef"), {}).get("keep_next", False)

    def _lead(self, p):
        t = para_text(p)
        return bool(para_tables(p)) or bool(UNIT_RE.match(t)) or t.lstrip().startswith("■")

    def _break_head(self, paras, i):
        """쪽 나눔을 박아도 되는 묶음 머리인가: 표·■ 제목·단위 줄, □·○, 참고 머리표, 이름표로 시작하는 문단((갑설)·〔부서 검토의견〕
        ·'- (세부) …' 등), '질의…' 문단, 또는 묶음 안에 표가 든 것(한글의 '다음 문단과 함께'가 표를 다 끌고 가지 않을 때가 있음)."""
        p = paras[i]
        if self._lead(p) or self._is_ref_head(p):
            return True
        text = para_text(p)
        if marker_level(text) in (1, 2):
            return True
        rest = split_marker(text)[2].lstrip(" ⎵⍽\t*")
        if re.match(r"[(〔［\[][^)〕］\]\n]{1,14}[)〕］\]]", rest) or rest.startswith("질의"):
            return True
        j = i
        while j + 1 < len(paras) and self._keeps(paras[j]) and paras[j + 1].get("pageBreak") != "1":
            j += 1
            if self._lead(paras[j]):
                return True
        return False

    def _loosen_chains(self, paras, heads):
        """'다음 문단과 함께'로 묶인 글 묶음(○와 그 아래 - 문단들)이 쪽 끝에 다 들어가지 않아 통째로 다음 쪽으로 가면 앞 쪽이
        3분의 1 넘게 빌 때는 넘기지 않고 나눈다 — 머리 문단과 첫 아랫문단만 붙여 두고 그 아래 '-' 문단 사이의 묶음을 푼다
        (받은 요청 2026-11-22 2번: 의뢰서 1쪽이 반쯤 빔). 표·■ 제목이 든 묶음은 그대로 통째로(사용자 원칙 2026-11-04 '큰 표는 밑으로
        내려 한 장에'). □ 제목부터 이어진 묶음(□ → ○ → - …)도 같게 — □·○와 첫 '-'까지는 붙여 둠(의뢰서 '□ 자문 배경'이 통째로 넘어가
        1쪽이 47%만 참, 2026-11-22 사용자 문서로 다시 만들어 봄)."""
        lim = self.body_h - SAFETY
        n = 0
        for _ in range(8):
            where, used = self.lay.paginate(paras, self.body_w, lim, heads, BLOCK_GAP)
            hit = False
            for i in list(self.lay.moved):
                pg = where[i][0]
                if pg < 1 or lim - used[pg - 1] <= self.body_h / 3:
                    continue
                j = i
                while j + 1 < len(paras) and self._keeps(paras[j]) and paras[j + 1].get("pageBreak") != "1" \
                        and paras[j + 1] not in heads:
                    j += 1
                chain = paras[i:j + 1]
                if any(self._lead(p) for p in chain):
                    continue
                # 머리(□·○)와 첫 아랫문단(-·기호 없는 글 — 사이 빈 줄은 건너뜀)까지는 붙여 두고 그 뒤 묶음만 푼다. 머리가 '-'
                # ('- (갑설) …'처럼 같은 수준 문단이 이어지는 묶음)면 머리부터 푼다 — 붙여 두면 긴 두 문단이 함께 넘어가 앞 쪽이 빔
                if marker_level(para_text(paras[i])) in (1, 2):
                    k0 = next((k for k in range(i + 1, j + 1) if para_text(paras[k]).strip()
                               and marker_level(para_text(paras[k])) not in (1, 2)), j)
                else:
                    k0 = i
                if j - k0 < 1:
                    continue
                for p in paras[k0:j]:
                    p.set("paraPrIDRef", self.b.hedit.para_keep_off(p.get("paraPrIDRef")))
                hit = True
                n += 1
            if not hit:
                break
        else:
            where = None  # 여덟 번 다 풀었으면 마지막 어림이 지금 문서와 다름 — 부르는 쪽이 다시 잼
        if n:
            self.notes.append(f"쪽 끝에 다 들어가지 않는 글 묶음 {n}곳은 통째로 넘기면 앞 쪽이 3분의 1 넘게 비어, 넘기지 않고 "
                              "아래 문단 사이에서 나눴습니다(머리 문단과 첫 아랫문단은 함께).")
        return where  # 마지막에 잰 쪽 어림(그 뒤 바꾼 것 없음) — force_breaks가 다시 재지 않게

    @staticmethod
    def _blank(p):
        return is_blank(p)

    def spread_pages(self):
        """다음 쪽으로 이어지는데 아래가 10% 넘게 빈 쪽은 그 쪽에 다 들어간 자료 표의 줄 높이를 같은 만큼씩 늘려 빈 곳을 줄인다(참고 쪽 채우기와
        같은 방법). 줄 간격은 쪽마다 다르게 하지 않는다(v2.18 — 옛 판은 그 쪽 줄 간격을 +20까지 늘렸음). 참고 앞 마지막 본문 쪽은 그대로."""
        paras = self.paras()
        heads = self.heads()
        lim = self.body_h - SAFETY
        base, used = self.lay.paginate(paras, self.body_w, lim, heads, BLOCK_GAP)
        done = []
        for k in range(len(used)):
            nxt = next((i for i, (s, _) in enumerate(base) if s == k + 1), None)
            if nxt is None or self._is_ref_head(paras[nxt]):
                continue
            if k == 0 and cover_end(paras) is not None:
                continue  # 표지는 fit_cover가 맡음
            if any(self._is_ref_head(p) for i, p in enumerate(paras) if base[i][0] <= k):
                continue  # 참고 쪽은 fit_refs가 맡음
            _, u = self.lay.paginate(paras, self.body_w, lim, heads, BLOCK_GAP)
            tbls = [t for i, p in enumerate(paras) if base[i] == (k, k) for t in para_tables(p) if self._is_data_table(t)]
            if lim - u[k] < self.body_h * 0.10 or not tbls:
                continue
            rows0 = {t: self._row_heights(t) for t in tbls}
            add = min((lim - u[k]) / sum(len(h) for h in rows0.values()), ROW_ADD_MAX)
            while add > 0.3 * HWPUNIT_PER_MM:
                for t in tbls:
                    self._set_rows(t, [h + add for h in rows0[t]])
                where, u2 = self.lay.paginate(paras, self.body_w, lim, heads, BLOCK_GAP)
                if where == base and u2[k] <= lim:
                    done.append(f"{k + 1}쪽 표 줄 높이 +{add / HWPUNIT_PER_MM:.1f}mm")
                    break
                add *= 0.8
            else:
                for t in tbls:
                    self._set_rows(t, rows0[t])
        if done:
            self.notes.append("아래가 빈 쪽은 그 쪽 표 줄 높이를 늘려 빈 곳을 줄였습니다(" + ", ".join(done) + ").")

    # ------------------------------------------------------------ 참고 쪽 채우기
    def _is_ref_head(self, p):
        """참고 머리표: 한 줄짜리 여러 칸 표로 첫 칸이 '참고1'·'붙임' 등."""
        tables = para_tables(p)
        if not tables or tables[0].get("rowCnt") != "1" or tables[0].get("colCnt") == "1":
            return False
        grid = table_grid(tables[0])
        return bool(grid) and bool(REF_RE.match(" ".join(para_text(cp) for cp in cell_paras(grid[0][4]))))

    def _set_rows(self, tbl, heights):
        """줄마다 최소 높이(HWPUNIT)를 칸 높이로 적는다(세로로 합친 칸은 덮은 줄 높이의 합). 한글은 글이 더 길면 늘림."""
        grid = table_grid(tbl)
        heights = list(heights)
        for r, c, rs, cs, tc in grid:  # 배경 그림 줄은 높이를 바꾸지 않는다(가로세로 비율 유지)
            if rs == 1 and tc in self.b.image_cells:
                heights[r] = int(tc.find(T("hp:cellSz")).get("height", "0"))
        for r, c, rs, cs, tc in grid:
            tc.find(T("hp:cellSz")).set("height", str(int(round(sum(heights[r:r + rs])))))
        tbl.find(T("hp:sz")).set("height", str(int(round(sum(heights)))))

    def _row_heights(self, tbl):
        hs = self.lay.table_rows(tbl)
        om = tbl.find(T("hp:outMargin"))
        if om is not None:
            hs[-1] -= int(om.get("top", "0")) + int(om.get("bottom", "0"))
        return hs

    def _table_group(self, paras, i, with_head=False):
        """표 문단 i와 한 몸인 문단 번호들: 바로 위 기준·단위·■ 제목 줄(with_head면 그 위 참고 머리표까지) + 바로 아래 ※·* 줄."""
        group = [i]
        k = i - 1
        while k >= 0 and not para_tables(paras[k]) and (UNIT_RE.match(para_text(paras[k]))
                                                        or para_text(paras[k]).lstrip().startswith("■")):
            group.insert(0, k)
            k -= 1
        if with_head and k >= 0 and self._is_ref_head(paras[k]):
            group.insert(0, k)
        k = i + 1
        while k < len(paras) and not para_tables(paras[k]) and para_text(paras[k]).lstrip().startswith(("※", "*")):
            group.append(k)
            k += 1
        return group

    def _page_fonts(self):
        """줄 높이를 글자 높이 + ROW_TIGHT까지 줄여도 한 장보다 긴 자료 표는 표 글자를 1pt씩(TABLE_MIN_PT까지) 줄여 한 장에
        들어가는 가장 큰 크기를 page_shrink에 적는다(사용자 원칙 2026-11-05 '표 안의 글씨는 본문보다 3포인트 작다 … 표를
        한장에 넣기위해 줄이는 경우말고는 유지'). 참고 쪽 표는 참고 머리표와 함께 잰다. 줄여도 안 들어가면 그대로(쪽 경계에서
        줄 사이로 나뉨). 칸 너비는 지금 것으로 재므로(작은 글자에 맞춰 다시 나누면 더 줄어듦) 조심하는 쪽이다. 줄인 표 수."""
        paras = self.paras()
        lim = self.body_h - SAFETY
        self.page_shrink = getattr(self, "page_shrink", {})
        found = []
        for i, p in enumerate(paras):
            tbls = [t for t in para_tables(p) if self._is_data_table(t)]
            if not tbls or self._is_ref_head(p):
                continue
            tbl = tbls[0]
            group = self._table_group(paras, i, with_head=True)
            base = self._row_heights(tbl)
            runs = [(r, r.get("charPrIDRef")) for r in self._table_runs(tbl)]
            size = self._main_size(tbl)

            def tight_height():
                self._set_rows(tbl, [1] * len(base))
                main = self._main_size(tbl)  # 표마다 한 번만(줄마다 재면 줄 수 제곱으로 늚 — 8×300 표 29초 중 19.6초, 평가 2026-11-09)
                floor = [max(n, main * 100 + ROW_TIGHT) for n in self._row_heights(tbl)]
                self._set_rows(tbl, floor)
                return sum(self.lay.para_height(paras[g], self.body_w)[0] for g in group)

            if tight_height() <= lim:
                self._set_rows(tbl, base)
                continue
            pick = 0
            for d in range(1, size - TABLE_MIN_PT + 1):
                for r, cid in runs:
                    r.set("charPrIDRef", self.b.hedit.char_size(cid, -d))
                if tight_height() <= lim:
                    pick = d
                    break
            for r, cid in runs:
                r.set("charPrIDRef", cid)
            self._set_rows(tbl, base)
            if pick:
                self.page_shrink[tbl] = self.page_shrink.get(tbl, 0) + pick
                found.append(f"{size}→{size - pick}pt")
        if found:
            self.notes.append(f"줄 높이를 줄여도 한 장보다 긴 표 {len(found)}개는 한 장에 들어가게 표 글자를 줄였습니다("
                              + ", ".join(sorted(set(found))) + " — ■ 제목·단위 줄·※도 함께, 사용자 원칙 '한 장에 넣을 때만 줄임').")
        return len(found)

    def fit_long_tables(self, again=False):
        """한 쪽을 조금 넘는 본문 표는 줄 높이를 줄여 한 쪽에 넣는다(사용자 원칙 2026-11-04 — '큰 표가 두 장에 걸치면 차라리
        밑으로 내려서 한 장에 딱 들어가게', '세부사업 예산 현황 행의 줄간격을 줄여야'). 표 + 바로 위 기준·단위·■ 제목 줄 +
        바로 아래 ※·* 줄의 높이가 쪽 높이를 넘으면, 줄마다 같은 만큼(글자 높이 + ROW_TIGHT 밑으로는 안 내림) 줄여 들어가는
        가장 작은 만큼만 줄인다. 그래도 안 들어가는 긴 표는 그대로(쪽 경계에서 줄 사이로 나뉨). 그러면 쪽 맞춤이 묶음째 다음 쪽으로
        넘긴다(layout.paginate). 참고 쪽은 fit_refs가 따로 맞춘다. 줄인 표 수.
        줄 높이만으로 안 들어가는 표는 글자를 줄여 본다(_page_fonts — 사용자 2026-11-05 '표를 한장에 넣기위해 줄이는 경우')."""
        if not again and self._page_fonts():
            self.fit_tables(again=True)  # 줄인 글자에 맞춰 칸 너비·■ 제목·단위 줄·※를 다시(되풀이해도 같게 두 번)
            self.fit_tables(again=True)
        paras = self.paras()
        lim = self.body_h - SAFETY
        stop = next((i for i, p in enumerate(paras) if self._is_ref_head(p)), len(paras))
        done = []
        for i, p in enumerate(paras[:stop]):
            tbls = [t for t in para_tables(p) if self._is_data_table(t)]
            if not tbls:
                continue
            tbl = tbls[0]
            group = [i]
            k = i - 1
            while k >= 0 and not para_tables(paras[k]) and (UNIT_RE.match(para_text(paras[k]))
                                                            or para_text(paras[k]).lstrip().startswith("■")):
                group.insert(0, k)
                k -= 1
            k = i + 1
            while k < len(paras) and not para_tables(paras[k]) and para_text(paras[k]).lstrip().startswith(("※", "*")):
                group.append(k)
                k += 1

            def height():
                return sum(self.lay.para_height(paras[g], self.body_w)[0] for g in group)

            if height() <= lim:
                continue
            base = self._row_heights(tbl)
            self._set_rows(tbl, [1] * len(base))  # 칸 높이를 아주 작게 두면 글이 차지하는 높이만 남음
            need = self._row_heights(tbl)
            main = self._main_size(tbl)
            floor = [max(n, main * 100 + ROW_TIGHT) for n in need]
            room = max((b - f for b, f in zip(base, floor)), default=0)

            def rows(d):
                return [max(f, b - d) for b, f in zip(base, floor)]

            self._set_rows(tbl, rows(room))
            if room <= 0 or height() > lim:
                self._set_rows(tbl, base)  # 줄여도 한 쪽보다 긴 표 — 그대로 두고 나눔
                continue
            lo, hi = 0.0, float(room)
            for _ in range(20):
                mid = (lo + hi) / 2
                self._set_rows(tbl, rows(mid))
                if height() <= lim:
                    hi = mid
                else:
                    lo = mid
            self._set_rows(tbl, rows(hi))
            done.append(hi / HWPUNIT_PER_MM)
        if done:
            self.notes.append(f"한 쪽을 조금 넘던 표 {len(done)}개는 줄 높이를 줄여(줄마다 {f'{min(done):.1f}mm' if f'{min(done):.1f}' == f'{max(done):.1f}' else f'{min(done):.1f}~{max(done):.1f}mm'}) 한 쪽에 "
                              "들어가게 했습니다(두 쪽에 나뉘지 않고 제목·단위 줄과 함께 다음 쪽에서 시작).")
        return len(done)

    def _block_height(self, ps, lim):
        """문단 묶음만 따로 쪽을 나눠 본 (쪽 수, 마지막 쪽 높이)."""
        _, used = self.lay.paginate(ps, self.body_w, lim)
        return len(used), used[-1]

    def _stretch_rows(self, tbls, seg, lim):
        """seg(첫 문단이 쪽 맨 위에서 시작하는 문단들)의 마지막 쪽 남는 높이를 tbls 표의 줄마다 똑같이 나눠 더한다
        (줄마다 ROW_ADD_MAX까지). 쪽 수가 바뀌면 조금씩 덜 더하고, 끝내 안 되면 되돌린다. 더했으면 True."""
        if not tbls:
            return False
        base = {t: self._row_heights(t) for t in tbls}
        rows = sum(len(h) for h in base.values())
        npg, used = self._block_height(seg, lim)
        add = min((lim - used) / rows, ROW_ADD_MAX)
        while add > 0.3 * HWPUNIT_PER_MM:
            for t in tbls:
                self._set_rows(t, [h + add for h in base[t]])
            if self._block_height(seg, lim)[0] == npg:
                self._last_add = add
                return True
            add *= 0.8
        for t in tbls:
            self._set_rows(t, base[t])
        return False

    def fit_refs(self):
        """참고 쪽(참고 머리표부터 끝까지)은 가급적 한 장에 꽉 채우고, 작은 표는 두 개를 한 장에(사용자 원칙 2026-11-01).
        1) 참고 표 줄 높이를 글에 맞춰 줄인다(글자 높이 + 2.5mm까지) — 한 장에 들어갈 여지를 만든다.
        2) 참고 머리표·□ 제목에서 시작하는 덩어리(제목 + 표 + ※)를 차례로 쪽에 담는다: 앞 덩어리와 한 쪽에 다 들어가면
           쪽 나눔을 빼고 빈 줄 하나를 두어 이어 붙이고(참고가 달라도), 안 들어가면 새 쪽에서 시작한다.
        3) 덩어리가 다 들어간 쪽은 남는 높이를 그 쪽 표의 줄마다 똑같이 나눠 더해(줄마다 5mm까지) 쪽을 채운다.
        자료 표가 없어도(조문 상자 + 글만인 참고) 2)는 한다 — 1)·3)만 표가 있을 때(사용자 2026-11-10 '참고 2개가 한 페이지에 들어가면
        한 페이지에 두 개 다 넣어도 된다'). 계획의 참고 머리표 page_break보다 앞선다."""
        paras = self.paras()
        start = next((i for i, p in enumerate(paras) if self._is_ref_head(p)), None)
        if start is None:
            return
        region = paras[start:]
        lim = self.body_h - SAFETY - FILL_MARGIN
        heads = [i for i, p in enumerate(region)  # ■ 표 제목은 □와 같은 수준 1이지만 표와 한 몸 — 덩어리 머리가 아님
                 if self._is_ref_head(p) or (not para_tables(p) and marker_level(para_text(p)) == 1 and not is_table_title(p))]
        if not heads or heads[0] != 0:
            heads = [0] + heads
        chunks = []
        for k, h in enumerate(heads):
            ps = region[h:heads[k + 1] if k + 1 < len(heads) else len(region)]
            if chunks and chunks[-1]["open"]:  # 제목만 있는 덩어리(참고 머리표 바로 뒤 □ 등)는 다음 덩어리와 한 몸
                chunks[-1]["ps"] += ps
            else:
                chunks.append({"ps": list(ps)})
            content = [p for p in chunks[-1]["ps"] if not self._blank(p)]
            chunks[-1]["open"] = all(self._is_ref_head(p) or (not para_tables(p) and marker_level(para_text(p)) == 1
                                                              and not is_table_title(p)) for p in content)
        for ch in chunks:
            body = list(ch["ps"])
            tail = []
            while len(body) > 1 and self._blank(body[-1]):
                tail.insert(0, body.pop())
            ch["body"], ch["tail"] = body, tail
        tables = [t for p in region for t in para_tables(p) if self._is_data_table(t)]  # 없어도 2) 쪽에 담기는 함
        heads_set = {ch["body"][0] for ch in chunks}
        for p in region:  # 덩어리 안에 force_breaks가 넣은 쪽 나눔은 다시 정한다
            if p in self.forced and p not in heads_set:
                p.set("pageBreak", "0")
                self.forced.discard(p)
        for t in tables:  # 1) 줄 높이 줄이기
            self._set_rows(t, [self._main_size(t) * 100 + ROW_PAD] * int(t.get("rowCnt", "1")))
        sp = self.b._block_spacer()
        sp_h = self.lay.para_height(self.b.protos[sp], self.body_w)[0] if sp is not None else 0
        sizes = [self._block_height(ch["body"], lim) for ch in chunks]

        def gap_before(k):
            prev_tail = chunks[k - 1]["tail"]
            return sum(self.lay.para_height(b, self.body_w)[0] for b in prev_tail) if prev_tail else sp_h

        def whole_ref_fits(k, y):
            """참고 머리표로 시작하는 덩어리 k: 그 참고 전체(다음 참고 머리표 앞까지)가 지금 쪽에 다 들어가는가 — 참고 하나가
            앞 쪽 끝과 다음 쪽으로 갈라지지 않게(사용자 2026-11-10 '참고 2개가 한 페이지에 들어가면 한 페이지에')."""
            for j in range(k, len(chunks)):
                if j > k and self._is_ref_head(chunks[j]["body"][0]):
                    break
                if sizes[j][0] != 1:
                    return False
                y += gap_before(j) + sizes[j][1]
                if y > lim:
                    return False
            return True

        pages = []  # 2) 쪽에 담기
        for k, ch in enumerate(chunks):
            npg, last = sizes[k]
            if npg == 1 and pages:
                gap = gap_before(k)
                if self._is_ref_head(ch["body"][0]) and (not pages[-1]["ref_top"] or not whole_ref_fits(k, pages[-1]["y"])):
                    # 새 참고는 새 쪽에서 — 모으는 것은 앞 참고가 그 쪽 맨 위에서 시작한 쪽에, 다 들어갈 때만(사용자 2026-11-18:
                    # 고친 판은 두 쪽에 걸친 참고1 끝 쪽 아래에 붙던 참고2를 새 쪽으로, 짧은 참고2·3은 한 쪽에 — 물음 '새 쪽, 짧은 것은 모음')
                    pass
                elif pages[-1]["y"] + gap + last <= lim:
                    pages[-1]["chunks"].append(k)
                    pages[-1]["y"] += gap + last
                    continue
            pages.append({"chunks": [k], "y": last, "split": npg > 1,
                          "ref_top": npg == 1 and self._is_ref_head(ch["body"][0])})
        joined = []
        for pi, pg in enumerate(pages):
            for j, k in enumerate(pg["chunks"]):
                head = chunks[k]["body"][0]
                if j == 0:
                    if pi > 0 or k > 0:
                        head.set("pageBreak", "1")
                        for b in chunks[k - 1]["tail"]:  # 쪽 나눔 바로 앞 빈 줄은 앞 쪽 끝에 남을 뿐이라 뺀다
                            if b.getparent() is not None:
                                b.getparent().remove(b)
                    continue
                moved = head.get("pageBreak") == "1" or head in self.forced  # 쪽 나눔을 빼서 앞 쪽으로 올린 덩어리만 알림
                head.set("pageBreak", "0")
                self.forced.discard(head)
                if not chunks[k - 1]["tail"] and sp is not None:
                    head.addprevious(self.b.clone(sp, "참고 쪽 빈 줄"))
                if not moved:
                    continue
                if self._is_ref_head(head):
                    name = para_text(cell_paras(table_grid(para_tables(head)[0])[0][4])[0]).strip()
                else:
                    name = para_text(head).strip()[:10]
                joined.append(name)
        self.ref_lines()  # 이어지는 참고 쪽 맨 위 줄 — 쪽 채우기(3) 전에 넣어야 그 줄 높이만큼 덜 채움(2026-12-23 시험: 뒤에 넣으니 표 두 줄이 새 쪽으로)
        filled = []
        allp = self.paras()
        for pi, pg in enumerate(pages):  # 3) 남는 높이를 표 줄에 나눠 쪽 채우기
            # 앞 쪽에서 넘어온 긴 표(여러 쪽 덩어리)의 꼬리가 있는 쪽은 이 쪽에 다 들어간 덩어리의 표만 늘린다
            own = pg["chunks"][1:] if pg["split"] else pg["chunks"]
            tbls = [t for k in own for p in chunks[k]["body"] for t in para_tables(p) if self._is_data_table(t)]
            if not tbls:
                continue
            first = chunks[pg["chunks"][0]]["body"][0]
            last_p = chunks[pg["chunks"][-1]]["body"][-1]
            i0 = allp.index(first)
            back = i0
            while back > 0 and (self._is_ref_line(allp[back - 1]) or self._blank(allp[back - 1])):
                back -= 1
            if back < i0 and self._is_ref_line(allp[back]):  # 쪽 맨 위 줄과 그 아래 빈 줄도 이 쪽 높이에
                i0 = back
            seg = allp[i0:allp.index(last_p) + 1]
            if self._stretch_rows(tbls, seg, lim):
                filled.append(f"{pi + 1}번째 참고 쪽 +{self._last_add / HWPUNIT_PER_MM:.1f}mm")
        msg = []
        if joined:
            msg.append(f"참고 덩어리 {len(joined)}개는 앞 덩어리와 한 쪽에 들어가 모았습니다("
                       + ", ".join(f"‘{t}’" for t in joined) + ")")
        if filled:
            msg.append("참고 쪽은 표 줄 높이를 글에 맞춘 뒤 남는 높이를 줄마다 나눠 쪽을 채웠습니다(" + ", ".join(filled) + ")")
        if msg:
            self.notes.append("; ".join(msg) + ".")

    # ------------------------------------------------------------ 이어지는 참고 쪽 맨 위 줄
    @staticmethod
    def _is_ref_line(p):
        """이어지는 참고 쪽 맨 위 줄(ref_lines가 넣은 것): 글 없는 한 줄·한 칸 표 하나만 든 문단 — 검사만·정돈은 이 줄을 글·표로 세지 않음."""
        tables = para_tables(p)
        if len(tables) != 1 or tables[0].get("rowCnt") != "1" or tables[0].get("colCnt") != "1" or para_text(p).strip():
            return False
        grid = table_grid(tables[0])
        return len(grid) == 1 and not "".join(para_text(cp) for cp in cell_paras(grid[0][4])).strip()

    def _ref_line(self, head):
        """참고 머리표 문단을 본떠 아래선만 있는 한 칸 표 문단 — 표 너비·줄 높이·바깥 여백이 같아 선이 첫 쪽 머리표 아래선과 같은 자리에,
        '참고1' 칸 왼쪽 끝부터 오른쪽 끝까지 이어진 한 줄로 그려진다. 칸 글은 비움(사람이 지우거나 옮기기 쉬움)."""
        hdr = self.b.pkg.xml("Contents/header.xml")
        fills = {bf.get("id"): bf for bf in hdr.iter(T("hh:borderFill"))}
        line = copy.deepcopy(head)
        tbl = para_tables(line)[0]
        cells = [tc for *_, tc in table_grid(tbl)]
        side = None
        for tc in reversed(cells):  # 아래선이 있는 칸(제목 칸)의 선을 씀
            bf = fills.get(tc.get("borderFillIDRef"))
            b = bf.find(T("hh:bottomBorder")) if bf is not None else None
            if b is not None and b.get("type") != "NONE":
                side, keep = (b.get("type"), b.get("width"), b.get("color")), tc
                break
        if side is None:
            return None
        none = ("NONE", "0.1 mm", "#000000")
        for tc in cells:
            if tc is not keep:
                tc.getparent().remove(tc)
        keep.set("borderFillIDRef", self.b.hedit.border_sides(keep.get("borderFillIDRef"), {
            "leftBorder": none, "rightBorder": none, "topBorder": none, "bottomBorder": side}))
        keep.find(T("hp:cellAddr")).set("colAddr", "0")
        keep.find(T("hp:cellSpan")).set("colSpan", "1")
        keep.find(T("hp:cellSz")).set("width", tbl.find(T("hp:sz")).get("width"))
        tbl.set("colCnt", "1")
        cps = cell_paras(keep)
        for cp in cps[1:]:
            cp.getparent().remove(cp)
        for r in para_runs(cps[0]):
            for t in r.findall(T("hp:t")):
                r.remove(t)
        line.set("pageBreak", "1")
        return line

    @classmethod
    def _split_tails(cls, ps):
        """ref_lines가 쪽 경계에서 나눈 표의 뒤쪽 표 문단들: 이어지는 참고 쪽 맨 위 줄 바로 아래(사이는 빈 줄만)의 표로, 줄 바로 위 표와
        칸 수·머리 줄 글이 같은 것(→ 앞쪽 표 문단). 앞쪽 표와 한 표로 친다 — ■ 제목을 따로 묻지 않음(한글이 다시 저장해 표시가 사라져도 알아봄)."""
        def head(p):
            tables = para_tables(p)
            if not tables or not head_rows(tables[0]):
                return None
            h = head_rows(tables[0])
            return tables[0].get("colCnt"), tuple("".join(para_text(cp) for cp in cell_paras(tc)).strip()
                                                  for r, c, rs, cs, tc in table_grid(tables[0]) if r < h)

        def before(k):
            k -= 1
            while k >= 0 and not para_tables(ps[k]) and not para_pics(ps[k]) and not para_text(ps[k]).strip():
                k -= 1
            return k

        found = {}  # 뒤쪽 표 문단 → 바로 앞쪽 표 문단
        for k, p in enumerate(ps):
            if not para_tables(p) or cls._is_ref_line(p):
                continue
            j = before(k)
            if j < 0 or not cls._is_ref_line(ps[j]):
                continue
            m = before(j)
            if m >= 0 and head(p) is not None and head(p) == head(ps[m]):
                found[p] = ps[m]
        return found

    def carry_heads(self, last=False):
        """다음 쪽으로 넘어가는 표는 반드시 제목행(머리 줄)을 붙인다(사용자 2026-12-23 '다음페이지로 넘어간 큰 표는 반드시 제목행을 붙여주시오'):
        머리 칸 표시나 '제목 줄 자동 반복'이 꺼진 견본 표가 쪽을 넘으면 켠다. 머리 줄 수는 계획(header_rows) → 머리 칸 표시 → 첫 줄 모양
        (looks_head) 차례로 안다. 알 수 없는 표는 last일 때 알린다."""
        self._carried = getattr(self, "_carried", [])
        for _ in range(5):  # 머리 줄 높이가 더해져 뒤 표가 새로 쪽을 넘을 수 있어 바뀌지 않을 때까지
            paras = self.paras()
            where, _used = self.lay.paginate(paras, self.body_w, self.body_h - SAFETY)
            unknown, changed = [], False
            for k, p in enumerate(paras):
                tables = para_tables(p)
                if where[k][0] == where[k][1] or len(tables) != 1:
                    continue
                tbl = tables[0]
                n = int(tbl.get("rowCnt", "1"))
                if n < 3 or int(tbl.get("colCnt", "1")) < 2 or tbl in self.b.flow_tables or self._caption_content(tbl, table_grid(tbl)) is not None:
                    continue
                marked = head_rows(tbl)
                if marked and tbl.get("repeatHeader") == "1":
                    continue
                h = marked or self.b.plan_heads.get(tbl, 0) or looks_head(tbl, self.st)
                if 0 < h < n - 1:
                    repeat_head(tbl, h)
                    self._carried.append(self._table_name(tbl))
                    changed = True
                else:
                    unknown.append(self._table_name(tbl))
            if not changed:
                break
        self.ditto_tops()
        if not last:
            return
        tops = getattr(self, "_split_dittos", []) + [name for _, name in self._dittos.values()]
        if tops:
            self.left_again()
            self.notes.append(f"새 쪽에서 시작하는 표 줄의 ‘〃’ {len(tops)}칸을 앞쪽의 실제 글로 바꿔 적었습니다("
                              + ", ".join(f"‘{t[:14]}{'…' if len(t) > 14 else ''}’" for t in list(dict.fromkeys(tops))[:4]) + ") — 나머지 ‘〃’는 그대로입니다.")
        if self._carried:
            self.notes.append(f"다음 쪽으로 넘어가는 표 {len(self._carried)}개(" + ", ".join(f"‘{t}…’" for t in self._carried[:3])
                              + ")에 제목행 되풀이를 켰습니다(견본에는 꺼져 있었음).")
        if unknown:
            self.notes.append(f"다음 쪽으로 넘어가는 표 {len(unknown)}개(" + ", ".join(f"‘{t}…’" for t in unknown[:3])
                              + "): 어느 줄이 제목행인지 알 수 없어 되풀이를 켜지 못했습니다 — 계획의 표 블록에 \"header_rows\": 1을 넣으세요.")

    @staticmethod
    def _cell_str(tc):
        return " ".join(" ".join(para_text(cp) for cp in cell_paras(tc)).split())

    def _fill_ditto(self, tbl, r, above=None):
        """줄 r의 '〃'(위와 같음) 칸을 그것이 가리키는 위 칸의 글(모양째)로 바꾼다 — 새 쪽 첫 줄이 '〃'면 그 쪽만 보고는 뜻을 알 수 없음
        (사용자 2026-12-23 '바꿔 적기' — 새 쪽 첫 줄만, 나머지는 그대로). above: 쪽 경계에서 나눈 앞쪽 표(뒤쪽 표 첫 줄의 위 칸은 거기 있음).
        위 칸이 비었거나 그림·표가 들었거나 칸 수가 다르면 그대로 둔다. 돌려주는 것: [(칸, 원래 내용, 바꿔 적은 글)]."""
        def up():
            for t, end in ((tbl, r), (above, None)):
                if t is None:
                    continue
                grid, h = table_grid(t), head_rows(t)
                for x in range((int(t.get("rowCnt", "1")) if end is None else end) - 1, h - 1, -1):
                    yield x, grid

        done = []
        for a, c, rs, cs, tc in table_grid(tbl):
            if a != r or self._cell_str(tc) not in DITTO:
                continue
            src = None
            for x, grid in up():
                cell = next((g for g in grid if g[0] <= x < g[0] + g[2] and g[1] <= c < g[1] + g[3]), None)
                if cell is None or self._cell_str(cell[4]) not in DITTO:
                    src = cell
                    break
            old = tc.find(T("hp:subList"))
            if src is None or src[1] != c or src[3] != cs or old is None or not self._cell_str(src[4]):
                continue
            new = src[4].find(T("hp:subList"))
            if new is None or any(el.tag in (T("hp:tbl"), T("hp:pic"), T("hp:ctrl")) for el in new.iter()):
                continue
            tc.replace(old, copy.deepcopy(new))
            done.append((tc, old, self._cell_str(src[4])))
        return done

    def ditto_reset(self):
        """본문 표의 바꿔 적은 칸을 '〃'로 되돌린다 — 쪽 맞춤으로 새 쪽 첫 줄이 달라졌을 수 있어 다시 잡기 전에."""
        for tc, (old, _) in getattr(self, "_dittos", {}).items():
            tc.replace(tc.find(T("hp:subList")), old)
        self._dittos = {}

    def ditto_tops(self):
        """쪽을 넘는 표마다 새 쪽에서 시작하는 첫 줄의 '〃'를 실제 글로(_fill_ditto). 앞에서부터 한 곳씩 — 글이 길어져 뒤 쪽이 밀리면 다시 어림.
        쪽 끝에 3mm 안으로 걸치는 줄은 한글이 어느 쪽에 둘지 어림만으로 가르지 못하므로 그 줄과 다음 줄을 모두 바꾼다."""
        self.ditto_reset()
        tables = [para_tables(p)[0] for p in self.paras() if len(para_tables(p)) == 1]
        if not any(self._cell_str(tc) in DITTO for t in tables for *_, tc in table_grid(t)):
            return
        for _ in range(200):
            paras, hits = self.paras(), set()
            for room in (self.body_h, self.body_h - SAFETY):
                self.lay.paginate(paras, self.body_w, room)
                for k, at in self.lay.row_pos.items():
                    hits |= {(k, r) for r in range(1, len(at)) if at[r][0] > at[r - 1][0]}
            done = []
            for k, r in sorted(hits):
                tables = para_tables(paras[k])
                if len(tables) == 1 and tables[0] not in self.b.flow_tables and r >= head_rows(tables[0]):
                    done = self._fill_ditto(tables[0], r)
                if done:
                    break
            if not done:
                return
            self._dittos.update({tc: (old, name) for tc, old, name in done})

    @staticmethod
    def _table_name(tbl):
        return next((para_text(cp).strip()[:8] for *_, tc in table_grid(tbl) for cp in cell_paras(tc) if para_text(cp).strip()), "표")

    def _cut_row(self, p, at, pg, lim):
        """쪽 pg로 넘어가는 표 문단 p를 나눌 줄: 새 쪽에서 시작하는(또는 쪽에 걸친) 첫 줄. 나눈 앞 표에는 표 바깥 아래 여백·문단 여분이 새로
        붙으므로 그 몫까지 앞 쪽에 들어가게, 세로로 합친 칸이 걸치지 않게 앞으로 당긴다."""
        tbl = para_tables(p)[0]
        om = tbl.find(T("hp:outMargin"))
        extra = self.lay.para_height(p, self.body_w)[3]
        extra += int(om.get("top", "0")) + int(om.get("bottom", "0")) if om is not None else 0
        spans = [(a, a + rs) for a, c, rs, cs, tc in table_grid(tbl) if rs > 1]
        r = next((r for r, x in enumerate(at) if x[2] >= pg), 0)
        while r > 1 and (at[r - 1][3] + extra > lim or any(a < r < b for a, b in spans)):
            r -= 1
        return r

    def _split_table(self, p, r):
        """표 문단 p를 줄 r 앞에서 두 표로 나눈다 — 앞 표는 줄 r 앞까지(맨 아래 선은 원래 표 끝 줄 것), 뒤 표는 제목행(머리 줄) 복사본 + 줄 r부터.
        사용자 2026-12-23 '표 나눠서 선 넣고 다음페이지로 넘어간 큰 표는 반드시 제목행을 붙여주시오'. 새로 만든 뒤 표 문단(앞 표 바로 뒤에
        넣음)을 돌려주고, 나눌 수 없으면(제목행을 모름, 세로로 합친 칸이 그 자리에 걸림) None."""
        tables = para_tables(p)
        if len(tables) != 1 or para_text(p).strip():
            return None
        tbl = tables[0]
        grid = table_grid(tbl)
        h, n = head_rows(tbl), int(tbl.get("rowCnt", "1"))
        rows = [tr for tr in tbl if tr.tag == T("hp:tr")]
        if not h or not h < r < n or len(rows) != n or any(a < r < a + rs for a, c, rs, cs, tc in grid):
            return None
        heights = self._row_heights(tbl)
        tail = copy.deepcopy(p)
        tail.set("pageBreak", "0")
        for run in para_runs(tail):  # 구역·쪽 번호 같은 조종 조각은 앞 문단에만
            for el in [x for x in run if x.tag in (T("hp:secPr"), T("hp:ctrl"))]:
                run.remove(el)
        t2 = para_tables(tail)[0]
        for a, b in zip(grid, table_grid(t2)):
            if a[4] in self.b.image_cells:
                self.b.image_cells.add(b[4])
        ends = {}  # 원래 표 끝 줄 칸의 아래 선 — 나눈 앞 표도 끝난 표로 보이게
        for a, c, rs, cs, tc in grid:
            if a + rs == n:
                ends.update({x: tc.get("borderFillIDRef") for x in range(c, c + cs)})
        for tr in rows[r:]:
            tbl.remove(tr)
        for a, c, rs, cs, tc in grid:
            if a + rs == r and c in ends:
                tc.set("borderFillIDRef", self.b.hedit.border_sides(tc.get("borderFillIDRef"), {"bottomBorder": ends[c]}))
        for tr in [x for x in t2 if x.tag == T("hp:tr")][h:r]:
            t2.remove(tr)
        for a, c, rs, cs, tc in table_grid(t2):
            if a >= r:
                tc.find(T("hp:cellAddr")).set("rowAddr", str(a - r + h))
        for t, hs in ((tbl, heights[:r]), (t2, heights[:h] + heights[r:])):
            t.set("rowCnt", str(len(hs)))
            t.find(T("hp:sz")).set("height", str(int(round(sum(hs)))))
        self.b.plan_heads[t2] = h
        self._split_dittos = getattr(self, "_split_dittos", []) + [name for _, _, name in self._fill_ditto(t2, h, above=tbl)]
        self.lay.__dict__.pop("_groups_cache", None)
        p.addnext(tail)
        return tail

    def ref_lines(self):
        """두 쪽 넘게 이어지는 참고: 이어지는 쪽 맨 위(머리말이 아니라 본문 첫 줄 — 원래 참고 머리표와 같은 자리)에 머리표의 아래선을
        왼쪽 끝부터 오른쪽 끝까지 이어진 한 줄로 넣는다(사용자 2026-11-29 '참고 상자의 아래줄 정도는 남겨두면 좋겠다. 같은 위치에' →
        '연결된 하나의 선으로', 2026-12-23 조판 기준 1 '머리말에 넣지 말고 … 본문 맨 위에'). 그 쪽 글은 첫 쪽처럼 줄 아래 빈 줄 다음에서
        시작한다 — 줄 문단에 쪽 나눔을 주고, 쪽 가운데서 갈리던 글 문단은 통째로 새 쪽으로. 쪽이 표 한가운데서 넘어가면 그 자리에서 표를 둘로
        나누고(_split_table) 사이에 줄을 넣는다 — 뒤 표 맨 위에는 제목행을 붙인다(사용자 2026-12-23). 어림한 쪽 나눔 자리에 박히므로
        사람이 앞쪽 글을 많이 고치면 줄이 쪽 가운데 남을 수 있다."""
        lim = self.body_h - SAFETY
        self.ditto_reset()  # 줄을 넣고 표를 나누면 쪽 경계가 달라짐 — 나눌 때 다시, 나머지는 carry_heads(last=True)가
        added, skipped, cut = [], set(), 0
        for _ in range(40):
            paras = self.paras()
            heads = [i for i, p in enumerate(paras) if self._is_ref_head(p)]
            if not heads:
                return
            where, _ = self.lay.paginate(paras, self.body_w, lim)
            first = {}
            for k in range(len(paras)):
                for pg in range(where[k][0], where[k][1] + 1):
                    first.setdefault(pg, k)
            hit = None
            for pg in sorted(first):
                k = first[pg]
                if k <= heads[0] or pg <= where[heads[0]][0]:
                    continue
                head = paras[max(h for h in heads if h <= k)]
                p = paras[k]
                if where[k][0] < pg:  # 앞 쪽에서 이어진 문단
                    if para_tables(p):  # 표 한가운데 — 새 쪽에서 시작하는(또는 쪽에 걸친) 첫 줄 앞에서 표를 나눔
                        tail = self._split_table(p, self._cut_row(p, self.lay.row_pos.get(k) or [], pg, lim))
                        if tail is None:
                            skipped.add(p)
                            continue
                        cut += 1
                        paras.insert(k + 1, tail)
                        k += 1
                    elif self.lay.para_height(p, self.body_w)[0] > lim * 0.8:
                        skipped.add(p)
                        continue
                elif self._is_ref_head(p) or self._is_ref_line(p):
                    continue
                before = next((q for q in reversed(paras[:k]) if not self._blank(q)), None)
                if before is not None and self._is_ref_line(before):
                    skipped.add(p)  # 줄만 앞 쪽에 남고 넘어온 문단 — 또 넣으면 줄만 있는 쪽이 끝없이 늘어남
                    continue
                hit = (k, head)
                break
            if hit is None:
                break
            k, head = hit
            line = self._ref_line(head)
            if line is None:
                return
            while k < len(paras) - 1 and self._blank(paras[k]) and paras[k].get("pageBreak") != "1":
                paras[k].getparent().remove(paras[k])  # 쪽 맨 위 빈 줄은 빼고 줄 아래 빈 줄을 첫 쪽과 같게
                k += 1
            p = paras[k]
            p.addprevious(line)
            gap = head.getnext()
            while gap is not None and gap.tag == T("hp:p") and self._blank(gap):
                g = copy.deepcopy(gap)
                g.set("pageBreak", "0")
                p.addprevious(g)
                gap = gap.getnext()
            p.set("pageBreak", "0")
            self.forced.discard(p)
            name = para_text(cell_paras(table_grid(para_tables(head)[0])[0][4])[0]).strip()
            added.append(name)
        if added:
            names = ", ".join(f"‘{n}’" for n in dict.fromkeys(added))
            self.notes.append(f"두 쪽 넘게 이어지는 참고({names}) 쪽 맨 위 {len(added)}곳에 참고 머리표 아래선과 같은 자리의 줄을 넣었습니다"
                              "(본문 첫 줄 — 앞쪽 글을 많이 고치면 한글에서 줄이 쪽 맨 위에 있는지 보세요).")
        if cut:
            self.notes.append(f"쪽을 넘는 참고 표를 쪽 경계 {cut}곳에서 나누고 뒤 표에도 제목행을 붙였습니다 — 줄을 더하거나 빼서 쪽이 달라지면 "
                              "두 표 사이에서 줄을 옮기세요.")
        if skipped:
            self.notes.append(f"참고 {len(skipped)}곳은 이어지는 쪽이 나눌 수 없는 표(세로로 합친 칸이 쪽 경계에 걸림 등)·긴 글 한가운데서 시작해 "
                              "쪽 맨 위 줄을 넣지 않았습니다.")
