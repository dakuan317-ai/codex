"""Deterministic ASR homophone typo normalizer for Chinese talking-head transcripts.

Used by the AI Full-Transcript Director (as a safety net after the LLM's `corrected_subtitle`) and by the
storyboard compiler so burned-in captions never show raw Whisper homophones even when segments come
straight from ASR. Only high-confidence, domain-specific substitutions live here — never rewrite meaning.
"""

from __future__ import annotations

import re

ASR_TYPO_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("废话漆口", "废话气口"),
    ("漆口", "气口"),
    ("好秒", "毫秒"),
    ("多鬼时间线", "多轨时间线"),
    ("多鬼", "多轨"),
    ("输品", "竖屏"),
    ("书屏", "竖屏"),
    ("横品", "横屏"),
    ("单粘成片", "单帧成片"),
    ("单粘成品", "单帧成品"),
    ("单粘成", "单帧成片"),
    ("啥等", "傻等"),
    ("字坐在人", "字放在人"),
    ("写脚板", "写脚本"),
    ("脚板", "脚本"),
    ("抠相", "抠像"),
    ("报款", "爆款"),
    ("客客工作台", "这套工作台"),
    ("剪级", "剪辑"),
)

_DANZHEN_RE = re.compile(r"(?<!简)单真(?!实)")


def clean_asr_typos(text: str) -> str:
    out = str(text or "")
    for bad, good in ASR_TYPO_REPLACEMENTS:
        if bad in out:
            out = out.replace(bad, good)
    if "单真" in out:
        out = _DANZHEN_RE.sub("单帧", out)
    return out
