# -*- coding: utf-8 -*-
"""문서 만들기(build.py)의 상수·공통 함수·BuildError. 네 파일(build_fill·build_rules·build)이 함께 쓴다.

쓰는 법:
    python build.py --template 견본.hwpx --plan plan.json --out 결과.hwpx

계획 파일 모양(자세한 것은 references/plan-format.md):
    {"title": "문서 제목(파일 속성)",
     "blocks": [
        {"like": 0, "text": "○○ 추진 계획(안)"},                 # 견본 0번 문단 모양으로 글 넣기
        {"like": 5, "text": "추진 배경"},                        # 머리 기호(□ 등)는 견본 것을 그대로 붙임
        {"like": 6, "text": "**(현황)** 안내판 노후화 심화"},    # **…**는 견본 문단의 굵은 조각 모양
        {"like": 6, "runs": [[" ○ ", 0], ["(현황)", 1], [" 내용", 2]]},  # 조각 모양을 직접 고름
        {"like": 12, "table": [["구분", "현행"], ["대상", "100곳"]]},      # 표: 줄을 늘리거나 줄임
        {"like": 15, "cells": {"0,0": "참고1", "0,2": "세부 현황"}, "page_break": true},
        {"like": 2}                                              # 견본 문단 그대로(빈 줄 등)
     ]}
견본에 없는 서식은 만들지 않는다. 모양은 늘 견본 문단에서 온다.
"""
import argparse
import copy
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from style_profile import P as PROFILE  # noqa: E402 — 기준값(assets/profile.json)
from hwpx_lib import (HWPUNIT_PER_MM, NUM_CHARS, UNIT_RE, T, HeaderEdit, Package, Styles, _base_head, blank_png, clean_chars, insert_marker_gap,  # noqa: E402
                      etree,
                      cell_paras,
                      drop_linesegs, indexed_runs, is_blank, is_struct, label_colon, label_content, marker_level, new_id,
                      page_info, para_pics, para_runs, para_tables, para_text, run_objects, run_text, set_run_text, space_colons,
                      Note, clear_print_method, fake_label, fix_note, fixed_head, head_length, note_is_fix, pct_range, OMIT_MARK_RE, OMIT_DOTS, is_narrative, label_long, quote_indent,
                      split_marker,
                      table_grid, TABLE_TITLE_MARK, is_table_title)
from check import check, print_report  # noqa: E402
from fit import ARROWS, Fitter, cover_end  # noqa: E402
from layout import FW_EM, Layout, Metrics  # noqa: E402

# **굵게**, ^^위 첨자^^ 표시(견본 문단의 굵은 조각·위 첨자 조각 모양을 빌려 씀).
# 위 첨자는 낱말 풀이 *와, 줄임말 바로 뒤에 붙이는 원래 이름(유가보조금^^유류세연동보조금^^)에 쓴다.
MARKUP_RE = re.compile(r"(\*\*.+?\*\*|\^\^.+?\^\^)", re.S)
FW = "⎵"  # 고정폭 빈칸(1/4 글자) — 넣지 않는다(v2.18 사람이 고치기 쉬운 문서: 빈칸은 모두 스페이스로). 견본·옛 문서에 든 것을 알아볼 때만
# 항목 첫머리의 괄호 이름표: (현황), **(문제점)** …
LABEL_RE = re.compile(r"^(?P<b1>\*\*)?\((?P<core>[^()\n]{1,12})\)(?P<b2>\*\*)?(?P<gap>[ ⎵⍽]*)")
# 작대기(-) 줄의 두 글자 항목명 + 쌍점('교체 : …') — 세 글자 폭으로 늘린다
DASH_HEAD_RE = re.compile(r"^(?P<b1>\*\*)?(?P<core>[가-힣]{2})(?P<b2>\*\*)?(?=[ ⎵⍽]*:(?!\d))")
QUOTES = "’”‘“"  # 휴먼명조 등에서 한 글자 폭이라 벌어져 보이는 따옴표
OPEN_QUOTES = "‘“"
# 연도 표시 ’ 바로 앞 글자별로 줄일 자간(%) — 휴먼명조 ’는 한 글자 폭에 점이 왼쪽에서 0.2글자 떨어져 '(’26년'이 '( ’26년'처럼
# 벌어진다(사용자 2026-11-05). 괄호(폭 0.31)는 -50%면 '(2' 사이와 같은 0.07글자, 물결(폭 0.5, 잉크가 오른쪽 끝까지)은 -30%까지(겹치지 않게)
YEAR_MARK_PREV = {"(": -50, "[": -50, "~": -30}
# 낫표·가운데점도 휴먼명조에서는 한 글자 폭이라 벌어져 보인다(한글 2024, 60pt 실측 2026-11-01): 「는 표시가 칸 오른쪽
# (왼쪽이 빔), 」는 왼쪽(오른쪽이 빔), ·ㆍ는 가운데(양쪽이 빔). 표시 자리를 잰 글꼴만 좁힌다.
TIGHT_FONTS = {"휴먼명조"}
NL = "\n"
IMAGE_MAX_PX = 1200       # 표 칸 배경 그림: 긴 변을 이 화소까지 줄임(인쇄 A4 칸에 충분, 용량 줄이기 — 사용자 원칙 2026-11-01)
IMAGE_JPEG_QUALITY = 82


def encode_image(im):
    """Pillow 그림을 흰 바탕에 합쳐 긴 변 IMAGE_MAX_PX로 줄이고 JPEG·PNG 중 작은 쪽으로. (바이트, 확장자, 가로, 세로)."""
    import io
    from PIL import Image
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.getchannel("A"))
        im = flat
    else:
        im = im.convert("RGB")
    if max(im.size) > IMAGE_MAX_PX:
        f = IMAGE_MAX_PX / max(im.size)
        im = im.resize((max(1, round(im.size[0] * f)), max(1, round(im.size[1] * f))), Image.LANCZOS)
    jpg, png = io.BytesIO(), io.BytesIO()
    im.save(jpg, "JPEG", quality=IMAGE_JPEG_QUALITY, optimize=True)
    im.save(png, "PNG", optimize=True)
    data, ext = (png.getvalue(), "png") if png.tell() < jpg.tell() else (jpg.getvalue(), "jpg")
    return data, ext, im.size[0], im.size[1]


def _png_jpeg_size(data):
    """PNG·JPEG 바이트에서 (가로, 세로) 화소. 모르면 (0, 0)."""
    import struct
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            marker, size = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + size
    return 0, 0
BASIS_TITLE_RE = re.compile(r"근\s*거|관계\s*법|관련\s*법")  # 근거법령 장·□ 제목
# 부연설명 검사(basis_notes)는 제목이 근거법령 그 자체일 때만('산출근거'·'추진근거 및 경과'는 아님)
BASIS_LAW_TITLE_RE = re.compile(r"^(근\s*거\s*(법\s*령|법\s*규|규\s*정)?|관\s*[계련]\s*법\s*[령규]|법\s*적\s*근\s*거)\s*$")
BASIS_RE = re.compile(r"근\s*거|법\s*령|법\s*적|관계\s*법|관련\s*법")  # 근거법령 ○의 괄호 이름표
# 출력 두 등급: 계획을 고쳐야 하는 알림(고쳐야 함 — fix_note·warn(level='fix'))과 도구가 한 일의 기록(알림) — 중요한 것이 묻히지 않게(검수 2026-11-01)
SUMMARY_END_RE = re.compile(r"(고자\s*함|보고임)\s*\.?$")  # 요약 상자 끝맺음 ~하고자 함·~줄이고자 함·~에 대한 보고임(사용자 원칙 2026-11-01)
# 날짜·부서 줄: ’26. 10. 30.(금) / 2026. 10. 30. / ’26. ○. ○.(○)로 시작하는 문단
DATE_LINE_RE = re.compile(r"^[ \t⎵]*(?:[’']\s*[\d○]{2}|(?:19|20)\d{2})\.\s*[\d○]{1,2}\.\s*[\d○]{1,2}\.")
MID_DOTS = "·ㆍ"
# 근거법령 없이 시작하는 문서 종류(doc-types.md 표: 회의자료·사업설명서·언론보도 대응 보고·보도자료·의회 답변서·주간업무 보고)
# — 계획의 "doc_type"이 이 꼴이면 근거법령 검사(맨 앞으로 옮기기·'근거법령이 없습니다')를 건너뛴다(사용자 2026-11-07 '충돌이 있는
# 근거법령부분은 특정 보고에서는 빼도록 조정합시다'). 검사만(review)은 만든 문서에 남긴 표시나 제목 상자 글로도 알아본다.
BASIS_EXEMPT_RE = re.compile(r"회의\s*자료|보도\s*자료|보도\s*(관련\s*)?대응|언론|답변서?|주간\s*(업무)?\s*보고|사업\s*설명서")
SKILL_VERSION = "2.19"  # 만든 문서에 남기는 판(meta made=…) — 판을 올릴 때 README '지금 판'과 함께 바꿈
# 계획 "omit": 사용자가 일부러 뺀 요소 — 그 요소의 '고쳐야 함'을 알림으로 낮춘다(평가 2026-11-08 '사용자가 일부러 뺀 것을
# 선언할 길이 없다 — 날짜 줄·요약 상자를 빼라고 해도 끝 번호 3'). 키 → 보이는 이름. 알림이 키를 kind로 든다(fix_note)
OMIT_KEYS = {"date": "날짜·부서 줄", "summary": "요약 상자", "basis": "근거법령", "table_title": "■ 표 제목"}
BASIS_MISSING = ("근거법령이 없습니다({}) — 모든 공문·보고서·계획서에 근거법령이 옵니다: 로마자 장이 있으면 Ⅰ. 근거법령, 없으면 첫 □ 근거법령"
                 "(아래 ○ 「…법」 제○조 하나씩). 근거를 모르면 사용자에게 묻습니다.")  # 만들기·검사만이 같은 문장
SUMMARY_END_MSG = "요약 상자 끝맺음은 ‘~하고자 함’ 또는 ‘~에 대한 보고임’으로 하세요(지금: ‘…{}’)."
DOC_META = "gongyong-hwpx"  # 만든 문서 content.hpf의 opf:meta 이름 — 'doc_type=…;basis=off'(검사만이 읽음)
OPF_NS = "http://www.idpf.org/2007/opf/"


def check_plan(plan):
    """계획을 읽자마자 모양을 본다 — 파이썬 오류 대신 쉬운 말로(평가 2026-11-09). 돌려주는 것: 블록 목록."""
    if isinstance(plan, list):
        blocks, opts = plan, {}
    elif isinstance(plan, dict):
        if "blocks" not in plan:
            raise BuildError("계획에 \"blocks\"(블록 목록)가 없습니다 — {\"blocks\": [{\"like\": 0, \"text\": \"제목\"}, …]} 꼴로 쓰세요.")
        blocks, opts = plan["blocks"], plan
    else:
        raise BuildError("계획은 { … } 또는 [ … ] 꼴의 JSON이어야 합니다.")
    if not isinstance(blocks, list):
        raise BuildError("\"blocks\"는 블록 목록([ … ])이어야 합니다.")
    for n, b in enumerate(blocks, 1):
        if not isinstance(b, dict):
            raise BuildError(f"블록 {n}: 블록은 {{\"like\": 번호, …}} 꼴이어야 합니다(받은 값: {b!r}).")
        like = b.get("like")
        if "like" in b and (not isinstance(like, int) or isinstance(like, bool)):
            raise BuildError(f"블록 {n}: like는 견본 문단 번호(숫자)여야 합니다(받은 값: {like!r}).")
        if "text" in b and not isinstance(b["text"], str):
            raise BuildError(f"블록 {n}: text는 글(문자열)이어야 합니다(받은 값: {b['text']!r}) — 빈 글이면 \"\", 견본 글을 그대로 두려면 text를 빼세요.")
        w = b.get("widths")
        if w is not None and (not isinstance(w, list) or not w or any(isinstance(x, bool) or not isinstance(x, (int, float)) or x <= 0 for x in w)):
            raise BuildError(f"블록 {n}: widths는 칸마다 양수를 적은 목록이어야 합니다(비율, 예: [1, 2, 2], 받은 값: {w!r}).")
    omit = opts.get("omit")
    if omit is not None and not isinstance(omit, (list, str)):
        raise BuildError(f"\"omit\"은 목록이어야 합니다(예: [\"date\", \"summary\"], 받은 값: {omit!r}).")
    small = opts.get("paren_small")
    if small is True or (small not in (None, False) and not isinstance(small, (int, float))):
        raise BuildError(f"\"paren_small\"은 줄일 글자 크기(pt) 숫자여야 합니다 — 끄려면 false(받은 값: {small!r}).")
    narr = opts.get("narrative")
    if narr is not None and not isinstance(narr, bool):
        raise BuildError(f"\"narrative\"(서술식 문서)는 true 또는 false여야 합니다(받은 값: {narr!r}).")
    line = opts.get("line_pct")
    if line is not None and (isinstance(line, bool) or not isinstance(line, (int, float)) or not 100 <= line <= 300):
        raise BuildError(f"\"line_pct\"는 본문 줄 간격(%) 숫자여야 합니다 — 100~300, 예: \"line_pct\": 190(받은 값: {line!r}).")
    return blocks


LAW_RE = re.compile(r"「([^「」\n]{2,40})」")
LAW_NAME_RE = re.compile(r"(법|법률|령|규칙|규정|조례|훈령|예규|고시|지침|요령|기준|세칙|내규)$")
ARTICLE_RE = re.compile(r"제\s*(\d+)\s*조(?:의\s*(\d+))?(?:\s*제\s*(\d+)\s*항)?(?:\s*제\s*(\d+)\s*호)?")
# 법령이 아닌 문서(협약·약관·계약서 등) — 낫표 이름이 이 꼴이거나 조문 바로 앞에 이 말이 오면 법령 확인 목록에서 뺀다
# (받은 요청 2026-11-22 17번: 「○○」 제14조제1항처럼 협약 이름 뒤 조문을 법령으로 잡던 것)
AGREEMENT_RE = re.compile(r"(협약서?|협정서?|약정서?|약관|계약서?|정관|양해각서|MOU|규약)")
SENTENCE_END_RE = re.compile(r"(?<![\d.])[.?!](?=\s|$)")  # 문장 끝(날짜 ’26. 11. 의 점은 아님)


def law_citations(texts):
    """글에 나온 법령 인용을 뽑는다 — 돌려주는 것: (인용 글 목록, 번호를 아직 안 채운 '제○조' 꼴 수). 법령이 있는지·조문이 맞는지는
    여기서 알 수 없어 글을 쓰는 쪽이 법령 검색 도구로 확인한다(도구는 조문을 지어내지 않게 목록만 — 평가 조언 2026-11-09).
    조문은 같은 문장 안의 낫표 법령에만 붙이고, 그 사이에 협약·약관 같은 다른 문서 이름이 오면 그 문서의 조문으로 보아 뺀다
    ('(제8조제2항)'처럼 앞말 없는 괄호 조문이 앞 문장의 다른 법령에 붙던 것 — 받은 요청 2026-11-22 17번). 낫표 이름이 법령 꼴이
    아니면(「○○ 플랫폼」 같은 사업·협약 이름) 조문이 붙어도 목록에 넣지 않는다."""
    found, blanks = [], 0
    for text in texts:
        text = text.replace("⎵", " ").replace("⍽", " ")
        marks = list(LAW_RE.finditer(text))
        for k, m in enumerate(marks):
            stop = marks[k + 1].start() if k + 1 < len(marks) else min(len(text), m.end() + 60)
            end = SENTENCE_END_RE.search(text, m.end(), stop)
            tail = text[m.end():end.start() if end else stop]
            blanks += len(re.findall(r"제\s*[○◯Ｏ]+\s*조", tail))
            name = m.group(1).strip()
            if AGREEMENT_RE.search(name) or not LAW_NAME_RE.search(name):
                # 낫표는 계획·사업·협약 이름에도 쓴다(「2026년도 ○○ 시행계획」·「○○ 플랫폼」) — 법령 꼴 이름만
                continue
            arts, at = [], 0
            for a in ARTICLE_RE.finditer(tail):
                if AGREEMENT_RE.search(tail[at:a.start()]):
                    break  # 이 조문부터는 그 사이에 나온 협약·약관 등의 조문
                arts.append("".join(("제" + a.group(1) + "조", "의" + a.group(2) if a.group(2) else "",
                                     "제" + a.group(3) + "항" if a.group(3) else "", "제" + a.group(4) + "호" if a.group(4) else "")))
                at = a.end()
            if not arts and "○" not in tail[:12]:
                arts = [""]
            found += [f"「{name}」 {a}".rstrip() for a in arts]
    found = list(dict.fromkeys(found))
    with_art = {c.split("」")[0] for c in found if not c.endswith("」")}  # 조문까지 적은 법령은 이름만 줄을 뺌
    return [c for c in found if not (c.endswith("」") and c.split("」")[0] in with_art)], blanks


def print_citations(texts):
    """법령 인용 목록을 찍는다 — 늘 읽는 설명서를 늘리지 않고 도구 출력이 할 일을 알림."""
    found, blanks = law_citations(texts)
    if not found and not blanks:
        return
    if found:
        print(f"## 법령 인용 {len(found)}곳(전하기 전에 법령 검색 도구로 조문이 있는지·뜻이 맞는지 확인 — 도구가 없으면 확인하지 못했다고 전할 것)")
    else:  # 조 번호를 비운 법령만 있을 때 '인용 0곳'이라고 하면 법령이 없는 것으로 읽힘(시험 2026-11-12)
        print("## 법령 인용(조 번호를 비운 것만 있음)")
    for c in found[:40]:
        print(" - " + c)
    if len(found) > 40:
        print(f" - … 그 밖 {len(found) - 40}곳")
    if blanks:
        print(f" - 번호를 아직 안 채운 ‘제○조’ {blanks}곳 — 확인한 조문으로 채우거나, 채울 곳으로 사용자에게 알릴 것")


def basis_exempt(doc_type):
    """문서 종류가 근거법령 없이 시작하는 종류인가(doc-types.md)."""
    return bool(doc_type) and bool(BASIS_EXEMPT_RE.search(str(doc_type)))


# 문서 정보 '설명' 칸(description)에 남기는 표시 줄 — 'gongyong-hwpx made=2.13;base_line=…'. 줄 첫머리에서만 알아본다:
# 줄 가운데 같은 글자가 든 사람 메모('승인 메모: gongyong-hwpx made=2.12 사용 문서')를 표시로 읽거나 지우지 않게(검토 2026-11-12).
# 한글 2024는 이 칸의 줄 바꿈을 그대로 둔다(실측)
DOC_NOTE_RE = re.compile(r"^[ \t]*gongyong-hwpx[ :]+(made=[^\r\n]*)$", re.M)
NO_NOTE = "없음"  # 기준값 doc_note가 이 값이면 문서 정보에는 남기지 않음(숨은 표시만)


def _parse_meta(text):
    return dict(kv.split("=", 1) for kv in text.strip().split(";") if "=" in kv)


def read_doc_meta(pkg):
    """만든 문서에 남긴 표시 {'made': '2.13', 'doc_type': …, 'basis': 'off'} — 없으면 {}. 숨은 표시(opf:meta gongyong-hwpx)가 먼저,
    없으면 문서 정보 '설명' 칸의 표시 줄 — 한글은 저장할 때 숨은 표시를 버리고 문서 정보 칸만 남긴다(한글 2024 확인 2026-11-12:
    만든 문서를 한글에서 저장하면 표시가 사라져 정돈이 만든 표의 줄 높이·칸 여백을 다시 건드렸음)."""
    if "Contents/content.hpf" not in pkg.data:
        return {}
    hpf = pkg.xml("Contents/content.hpf")
    note = None
    for m in hpf.iter("{%s}meta" % OPF_NS):
        if m.get("name") == DOC_META and m.text:
            return _parse_meta(m.text)
        if m.get("name") == "description" and m.text:
            note = DOC_NOTE_RE.search(m.text)
    return _parse_meta(note.group(1)) if note else {}


def write_doc_meta(pkg, info):
    """만든 문서 content.hpf에 표시를 남긴다 — 정돈·검사만·다시 쓰기가 같은 판단을 하게. 두 곳: 숨은 표시(한글 문서 정보 창에 안 보이는
    이름 — 한글이 저장하면 사라짐)와 문서 정보 '설명' 칸의 한 줄(한글이 저장해도 남음, 기준값 doc_note가 '없음'이면 남기지 않음).
    '설명' 칸에 사람이 적은 글은 그대로 두고 표시 줄만 바꾼다."""
    if "Contents/content.hpf" not in pkg.data or not info:
        return
    hpf = pkg.xml("Contents/content.hpf")
    meta = hpf.find(".//{%s}metadata" % OPF_NS)
    if meta is None:
        return
    tag = "{%s}meta" % OPF_NS
    for m in list(meta.iter(tag)):
        if m.get("name") == DOC_META:
            meta.remove(m)
    text = ";".join(f"{k}={v}" for k, v in info.items())
    desc = next((m for m in meta.iter(tag) if m.get("name") == "description"), None)
    keep = [ln for ln in ((desc.text or "") if desc is not None else "").splitlines() if not DOC_NOTE_RE.match(ln)]
    if PROFILE.get("doc_note") != NO_NOTE:
        if desc is None:
            desc = etree.SubElement(meta, tag, name="description", content="text")
        keep.append(f"{DOC_META} {text}")
    if desc is not None:
        desc.text = "\n".join(keep) or None
    el = etree.SubElement(meta, tag, name=DOC_META, content="text")
    el.text = text
NARROW_PT = 8        # 좁은 빈 줄 글자 크기(pt, 줄 간격 100% — 기본 양식 2번과 같음)
NOTE_STAR_PT = PROFILE["note_smaller_pt"]        # * 풀이는 설명하는 글보다 이만큼(pt) 작게(사용자 원칙 2026-11-02)
SQUARE_DOWN = PROFILE["square_smaller_pt"]         # □ 큰 항목 기호만 뒤 글자보다 이만큼(pt) 작게(사용자 2026-11-04 '□도 줄이기')
NOTE_REF_PT = PROFILE["note_smaller_pt"]         # 본문 ※ 참고도 2pt 작게(사용자 원칙 2026-11-02 v1.1 — 표 밑 ※는 표 글자보다 1pt, fit)
FLOW_PT = 11  # 투명 선 도표(flow) 상자 글 크기(pt)
FLOW_ARROW_PT = 16  # 도표 화살표: 굵게, 이 크기(사용자 의견 2026-11-01)
FLOW_TITLE_PT = 12  # 도표 위 제목(예: ○○○ 신청절차): 굵게
# 도표 상자 모양(디자인 검토 권고 2026-11-01 — 정사각형 대신 가로로 긴 상자, 쪽의 가로 띠 리듬에 맞춤)
FLOW_BOX_H_MM = 14  # 상자 높이: 글 1~2줄(제목 상자 높이와 같음), 한 줄 늘 때마다 5mm
FLOW_BOX_MAX_MM = 42  # 상자 너비 상한(2~3칸 도표가 늘어져 보이지 않게, 이때는 가운데)
# 도표 상자가 이보다 좁아질 만큼 단계가 많으면 만들지 않음(40단계에 엉뚱한 칸 수 오류가 나던 것 — 평가 2026-11-09).
# 같은 이름이 아래에서 26(옛 '이보다 좁으면 두 줄로' — 줄 수를 단계 수로 정하면서 안 쓰게 된 값)으로 다시 정해져 15가 죽어 있었고,
# 그래서 본문 폭 160mm 견본에서 5단계 도표(상자 24mm)가 '너무 좁습니다'로 멈췄다(검토 2026-11-12) — 15 하나로.
FLOW_BOX_MIN_MM = 15
FLOW_GAP_MM = 10  # 상자 사이 화살표 칸 폭
FLOW_ROW_GAP_MM = 5  # 두 줄 도표의 줄 사이(둘째 줄도 왼쪽 → 오른쪽, 아래 화살표 없음)
FLOW_PAD_MM = 2  # 상자 안 좌우 여백
FLOW_LINE = 140  # 상자 안 줄 간격(%)
FLOW_ROW_MAX = 5  # 상자가 이보다 많으면 두 줄로(둘 다 왼쪽 → 오른쪽)
FLOW_MIN_STEPS = 4  # 도표(워크플로우 표)는 진행 단계가 이만큼 이상일 때만 — 4·5개는 한 줄, 6·7·8개는 두 줄, 좌우를 꽉 채움
                    # (사용자 2026-11-05 '워크플로우 표는 진행일정이 6개 이상일때만 쓰는걸로(좌우가 꽉차게 2단으로)' → '4, 5 한줄
                    # 6,7,8두줄'). 그보다 적으면 '고쳐야 함'(표·○ 글로)
# '~로'로 끝나도 조사가 아닌 낱말(도로·경로·그대로·서로 …) — '~으로' 끝맺음 검사에서 뺀다
LO_WORDS = ("도로", "경로", "진로", "통로", "회로", "항로", "선로", "철로", "수로", "미로", "기로", "공로", "과로", "활주로",
            "대로", "따로", "별로", "새로", "서로", "날로", "절로", "홀로", "스스로", "실로", "주로", "비로")
# 부연설명이 아닌 괄호: 이름의 일부 (안)·(가칭), 날짜 뒤 요일 (금)
SKIP_PAREN_RE = re.compile(r"\((안|가칭|[월화수목금토일])\)")


ROMAN = "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ"
HANGUL_NUM = "가나다라마바사아자차카타파하"
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
# 번호 갈래(위 갈래가 나오면 아래 갈래 번호는 1부터 다시)
FAMILIES = ["roman", "num.", "han.", "num)", "han)", "(num)", "(han)", "circled"]


def number_family(mark):
    """번호 머리 기호의 갈래: Ⅰ. → roman, 1. → num., 가. → han., 1) → num), (1) → (num), ① → circled."""
    if not mark:
        return None
    if mark[0] in ROMAN:
        return "roman"
    if mark[0] in CIRCLED:
        return "circled"
    m = re.fullmatch(r"(\()?(\d{1,2}|[가-하])([.)])", mark)
    if not m:
        return None
    kind = "num" if m.group(2).isdigit() else "han"
    if m.group(1):
        return f"({kind})"
    return f"{kind}{m.group(3)}"


def number_mark(family, n, sample):
    """갈래의 n번째 번호를 견본 기호 모양대로 만든다."""
    if family == "roman":
        return ROMAN[(n - 1) % len(ROMAN)] + "."
    if family == "circled":
        return CIRCLED[(n - 1) % len(CIRCLED)]
    val = str(n) if family.startswith(("num", "(num")) else HANGUL_NUM[(n - 1) % len(HANGUL_NUM)]
    return re.sub(r"\d{1,2}|[가-하]", val, sample, count=1)


def plain_spaces(text):
    """계획·견본 글 속 고정폭 빈칸(⎵ 1/4글자)·묶음 빈칸(⍽)·U+00A0을 보통 빈칸(스페이스, 1/2글자)으로 — 사람이 고칠 때 보이는 대로
    지우고 칠 수 있게(사용자 2026-12-17 '빈칸은 띄워쓰기로 만들어야 하는데'). 고정폭 빈칸은 둘이 보통 빈칸 한 칸 폭."""
    text = re.sub("⎵+", lambda m: " " * max(1, round(len(m.group(0)) / 2)), text)
    return text.replace("⍽", " ").replace("\u00a0", " ").replace("\u202f", " ")


def spread(core, n):
    """이름표 글자 사이에 보통 빈칸(스페이스) n개를 고르게 더한다(이미 있는 빈칸은 그 자리에 둔다) — 사람이 '(현    황)'으로 치는 그대로.
    현황 + 4 → 현    황, 문제점 + 2 → 문 제 점.
    이어진 영문·숫자(AI·CCTV·3D)는 한 덩어리로 두고 벌리지 않는다(A I 한 계 → AI 한 계)."""
    if n <= 0:
        return core
    letters, gaps_now = [], []
    for ch in core:
        if ch == " " and letters:
            gaps_now[-1] += 1
        elif ch != " ":
            if (letters and gaps_now[-1] == 0 and ch.isascii() and ch.isalnum()
                    and letters[-1][-1].isascii() and letters[-1][-1].isalnum()):
                letters[-1] += ch
                continue
            letters.append(ch)
            gaps_now.append(0)
    if len(letters) == 1:
        return " " * (n // 2) + letters[0] + " " * (n - n // 2)
    gaps = len(letters) - 1
    out = ""
    for k in range(gaps):
        share = n // gaps + (1 if k < n % gaps else 0)
        out += letters[k] + " " * (gaps_now[k] + share)
    return out + letters[-1]


class BuildError(Exception):
    pass
