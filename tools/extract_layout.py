"""器件官方 PDF 手册 Layout Guidelines 提取器。

职责：
- 定位官方 PDF（或纯文本逐页摘录）中的 Layout Guidelines / Layout Guide / PCB Layout / 布局指南 / 布局建议 章节。
- 兼容中英文 PDF 以及版图框图中的多行短标注（按标点与句首自然合行，不产生跨句重叠噪音）。
- 抽取器件位置、走线形状、层与面三类原文与页码，映射到 §12.8 可测判据表；无布局章时显式标 `blocked`。
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

SECTION_KEYWORDS = (
    "layout guidelines",
    "layout guide",
    "pcb layout",
    "board layout",
    "layout example",
    "布局指南",
    "布局建议",
    "布线建议",
    "布局示例",
    "版图",
)

RULE_PATTERNS: List[Tuple[str, re.Pattern[str], str]] = [
    (
        "位置",
        re.compile(
            r"(as close as possible|close to|adjacent to|directly as short|靠近|紧靠|远离|开尔文连接|kelvin)",
            re.I,
        ),
        "器件焊盘中心到目标引脚 ≤2.0 mm（敏感反馈线远离 SW ≥1.0 mm 或接地屏蔽）；中间不夹过孔或其它器件（§12.8.3 换算）",
    ),
    (
        "形状",
        re.compile(
            r"(short and wide|low resistance|as small as possible|as short as possible|minimize.*loop|switch node|越宽越好|短且宽|尽可能宽|尽可能小|短而宽|回路最小)",
            re.I,
        ),
        "线宽 ≥ 载流计算值×1.5 或整段铺铜；SW 铜面积 ≤100 mm²、路径 ≤8 mm；VFB 节点尽量短小（§3/§7）",
    ),
    (
        "层",
        re.compile(
            r"(back side|bottom layer|internal.*layer|separate layer|ground plane|thermal vias|通孔|过孔|底层|参考平面|内电层|器件下流过|接地屏蔽)",
            re.I,
        ),
        "指定层布线，换层/散热/电源电容端补足过孔（回流地孔 ≤1.0 mm），禁止大电流开关回路从器件下方穿过并保持参考面完整（§5/§10）",
    ),
]


def _read_pdf_pages(pdf_path: Path) -> List[str]:
    """优先使用 pypdf 读取逐页文本；未安装时给出明确安装提示。"""
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise RuntimeError("请先安装 pypdf：pip install pypdf") from exc
    reader = PdfReader(str(pdf_path))
    return [(page.extract_text() or "") for page in reader.pages]


def _group_callout_lines(text: str) -> List[str]:
    """将 PDF 文本按自然句与图注块分组，处理短行折行但不跨句重叠拼接。"""
    raw_lines = [" ".join(line.split()) for line in text.splitlines()]
    raw_lines = [line for line in raw_lines if line]

    grouped: List[str] = []
    buf: List[str] = []

    def flush() -> None:
        if buf:
            grouped.append(" ".join(buf))
            buf.clear()

    for line in raw_lines:
        # 列表项或明显新句开头：先结束上一组
        is_bullet = bool(re.match(r"^[•\-\*]\s*", line))
        is_short_label = len(line) <= 10 and line.isupper()
        starts_new_clause = bool(
            re.match(
                r"^(Keep|Make|Place|Route|Connect|The\s|Cin\s|Cout\s|FB|VIN|SW|GND|Vout|Additional|Vias|SW node)",
                line,
            )
        )
        if is_short_label:
            flush()
            continue
        if is_bullet or (starts_new_clause and buf):
            flush()
        buf.append(re.sub(r"^[•\-\*]\s*", "", line))
        # 句末标点或已足够长时落盘
        if line.endswith((".", "。", "：", ":")) or len(" ".join(buf)) >= 48:
            flush()
    flush()
    return grouped


def extract_layout_from_pages(pages: List[str]) -> List[Dict[str, Any]]:
    """从逐页文本列表中提取布局建议原文及页码。"""
    entries: List[Dict[str, Any]] = []
    seen: set[Tuple[int, str, str]] = set()
    for page_idx, text in enumerate(pages, start=1):
        lower = text.lower()
        if not any(kw in lower for kw in SECTION_KEYWORDS):
            continue
        for line in _group_callout_lines(text):
            if len(line) < 10:
                continue
            for kind, pat, criterion in RULE_PATTERNS:
                if pat.search(line):
                    key = (page_idx, kind, line[:120].lower())
                    if key in seen:
                        break
                    seen.add(key)
                    entries.append(
                        {
                            "page": page_idx,
                            "type": kind,
                            "verbatim": line[:240],
                            "mapped_criterion": criterion,
                        }
                    )
                    break
    return entries


def extract_layout_guidelines(pdf_path: Path) -> List[Dict[str, Any]]:
    """从器件官方 PDF 数据手册中提取布局建议原文及页码。"""
    pages = _read_pdf_pages(Path(pdf_path))
    return extract_layout_from_pages(pages)


def map_to_measurable_criteria(
    entries: List[Dict[str, Any]],
    doc_name: str = "",
    doc_number: str = "",
    doc_version: str = "",
    source_url: str = "",
) -> Dict[str, Any]:
    """将提取的定性布局原文映射为带来源标注的可测判据表；无布局章时显式标 blocked。"""
    meta: Dict[str, Any] = {"document": doc_name}
    if doc_number:
        meta["doc_number"] = doc_number
    if doc_version:
        meta["doc_version"] = doc_version
    if source_url:
        meta["source_url"] = source_url

    if not entries:
        return {
            **meta,
            "status": "blocked",
            "reason": "厂商未提供布局建议（或未匹配到 Layout 章节），禁止自行补编",
            "entries": [],
        }
    return {
        **meta,
        "status": "extracted",
        "entry_count": len(entries),
        "entries": entries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="从器件官方 PDF 手册提取 Layout Guidelines")
    parser.add_argument("--pdf", required=True, type=Path, help="官方 PDF 手册路径")
    parser.add_argument("--output", required=True, type=Path, help="输出提取 JSON 路径")
    parser.add_argument("--doc-number", default="", help="官方手册文档编号（可选）")
    parser.add_argument("--doc-version", default="", help="官方手册版本号（可选）")
    parser.add_argument("--source-url", default="", help="官方手册下载链接（可选）")
    args = parser.parse_args()

    entries = extract_layout_guidelines(args.pdf)
    result = map_to_measurable_criteria(
        entries,
        doc_name=args.pdf.name,
        doc_number=args.doc_number,
        doc_version=args.doc_version,
        source_url=args.source_url,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] 手册提取完成: doc={args.pdf.name} status={result['status']} entries={len(entries)}")


if __name__ == "__main__":
    main()
