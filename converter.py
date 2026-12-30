"""Cantonese colloquial -> Taiwan Mandarin (Traditional) / Putonghua (Simplified).

Pure stdlib, no I/O except optional custom dictionary loading.
Pipeline: strip ASR tags -> custom dict -> phrase dict (longest first)
-> regex grammar rules -> mode LoL terms -> (cn only) trad->simp chars.
"""
import json
import re
import sys
from pathlib import Path

MODES = ("tw", "cn", "yue")

# All correction data lives in dictionary.json next to this file
# (phrases / lol_tw / lol_cn / s2t_overrides / s2t_keep / t2s), so it
# can be updated without touching code. Edit + save = effective on the
# next conversion (mtime-checked reload), no restart needed.
def _dict_path():
    if getattr(sys, "frozen", False):  # editable copy beside the exe wins
        beside = Path(sys.executable).resolve().parent / "dictionary.json"
        if beside.exists():
            return beside
        return Path(getattr(sys, "_MEIPASS", beside.parent)) / "dictionary.json"
    return Path(__file__).resolve().parent / "dictionary.json"


_DICT_PATH = _dict_path()
_data = {}
_data_mtime = None


def _load_data():
    global _data, _data_mtime
    try:
        mtime = _DICT_PATH.stat().st_mtime
    except OSError:
        mtime = None
    if _data and mtime == _data_mtime:
        return _data
    try:
        raw = json.loads(_DICT_PATH.read_text(encoding="utf-8"))
    except Exception:
        if _data:  # keep last good data if the edit broke the JSON
            return _data
        raise
    data = {k: dict(raw.get(k) or {}) for k in
            ("phrases", "lol_tw", "lol_cn", "s2t_overrides", "t2s")}
    data["s2t_keep"] = str(raw.get("s2t_keep") or "")
    data["s2t"] = _build_s2t(data["t2s"], data["s2t_overrides"],
                             data["s2t_keep"])
    _data, _data_mtime = data, mtime
    return data


def _build_s2t(t2s, overrides, keep):
    # Reverse of T2S where unambiguous, plus curated picks for common
    # collisions (发->發 not 髮, 说->說 not 説).
    rev, ambiguous = {}, set()
    for trad, simp in t2s.items():
        if simp in rev and rev[simp] != trad:
            ambiguous.add(simp)
        else:
            rev[simp] = trad
    for simp in ambiguous:
        rev.pop(simp, None)
    rev.update(overrides)
    for ch in keep:  # valid in both scripts: 里/面/系... never force
        rev.pop(ch, None)
    return rev


def __getattr__(name):  # PHRASES/LOL_TW/LOL_CN/T2S/S2T stay importable
    keys = {"PHRASES": "phrases", "LOL_TW": "lol_tw", "LOL_CN": "lol_cn",
            "T2S": "t2s", "S2T": "s2t", "_S2T_OVERRIDES": "s2t_overrides"}
    if name in keys:
        return _load_data()[keys[name]]
    raise AttributeError(name)

# Regex grammar rules applied after phrases (order matters).
REGEX_RULES = [
    (r"唔好再", "不要再"),
    (r"([^\s])咗", r"\1了"),
    (r"冇([^\s])", r"沒有\1"),
    (r"唔([^\s])", r"不\1"),
    (r"喺度", "在這裡"),
    (r"喺", "在"),
    (r"嘅", "的"),
    (r"啲", "些"),
    (r"咁", "這麼"),
    (r"([打食飲睇聽講做玩走跑追守推控買賣等諗寫讀唱跳瞓企坐吃喝看說站睡想蹲])緊", r"在\1"),  # V緊O -> 在VO (Tommy: 正在->在)
    (r"(他|她|我們|你們|他們|我|你)個", r"\1的"),  # 佢個射手 -> 他的射手
    (r"打(.{1,2})不入", r"打不動\1"),  # 打佢唔入 -> 打不動他
    (r"了了", "了"),
    (r"\s+", " "),
]

_TAG_RE = re.compile(r"<\|[^|]*\|>")


def strip_asr_tags(text):
    """Remove SenseVoice tags like <|yue|><|EMO_UNKNOWN|> and tidy spaces."""
    text = _TAG_RE.sub("", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _apply_dict(text, mapping):
    """Single-pass longest match. Output is never re-scanned, so a
    replacement like 得唔得->行不行 cannot be re-processed by 行->走."""
    if not mapping:
        return text
    by_first = {}
    for src, dst in mapping.items():
        if src:
            by_first.setdefault(src[0], []).append((src, dst))
    for entries in by_first.values():
        entries.sort(key=lambda kv: -len(kv[0]))
    out, i = [], 0
    while i < len(text):
        for src, dst in by_first.get(text[i], ()):
            if text.startswith(src, i):
                out.append(dst)
                i += len(src)
                break
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def to_simplified(text):
    t2s = _load_data()["t2s"]
    return "".join(t2s.get(ch, ch) for ch in text)


def to_traditional(text):
    s2t = _load_data()["s2t"]
    return "".join(s2t.get(ch, ch) for ch in text)


def load_custom_dict(path):
    """Load custom_dict.json: {"common": {...}, "tw": {...}, "cn": {...}}.

    Returns dict with those three keys (missing/invalid file -> empty maps).
    Raises ValueError on malformed JSON so the GUI can warn visibly.
    """
    result = {"common": {}, "tw": {}, "cn": {}}
    p = Path(path)
    if not p.exists():
        return result
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"custom_dict.json invalid: {exc}") from exc
    if isinstance(data, dict):
        for key in result:
            if isinstance(data.get(key), dict):
                result[key] = {str(k): str(v) for k, v in data[key].items()}
        # Flat dict treated as common.
        flat = {k: v for k, v in data.items() if isinstance(v, str)}
        result["common"].update(flat)
    return result


WESTERN_PUNCT = {"，": ",", "。": ".", "？": "?", "！": "!",
                 "、": ",", "；": ";", "：": ":", "「": '"',
                 "」": '"', "『": "'", "』": "'", "（": "(", "）": ")",
                 "…": "...", "—": "-", "～": "~"}


def convert(text, mode="tw", custom=None, western_punct=True):
    """Convert Cantonese colloquial text to mode 'tw' or 'cn'."""
    if mode not in MODES:
        raise ValueError(f"unknown mode: {mode!r} (expected tw or cn)")
    custom = custom or {"common": {}, "tw": {}, "cn": {}}
    out = strip_asr_tags(text)
    if not out:
        return ""
    if mode == "yue":
        # Cantonese direct output: keep the spoken words as-is, only
        # normalize simplified chars to traditional (ASR emits 龙/说).
        out = to_traditional(out)
        if western_punct:
            out = "".join(WESTERN_PUNCT.get(ch, ch) for ch in out)
        out = re.sub(r"\s+([，。？！、；：])", r"\1", out)
        return re.sub(r" {2,}", " ", out).strip()
    # Sentence-final 未 = "yet?": 打完未 -> 打完了嗎 (protect 未來/未必/未夠).
    if not out.endswith(("未來", "未必", "未夠", "未曾")):
        out = re.sub(r"未([？?。]?)$", r"了嗎\1", out)
    phrases = dict(_load_data()["phrases"])
    phrases.update(custom.get("common", {}))  # user overrides win
    out = _apply_dict(out, phrases)
    for pattern, repl in REGEX_RULES:
        out = re.sub(pattern, repl, out)
    if mode == "tw":
        out = to_traditional(out)  # ASR simplified chars -> traditional
        terms = dict(_load_data()["lol_tw"])
        terms.update(custom.get("tw", {}))
        out = _apply_dict(out, terms)
    else:
        out = to_simplified(out)
        terms = dict(_load_data()["lol_cn"])
        terms.update(custom.get("cn", {}))
        out = _apply_dict(out, terms)
    if western_punct:
        out = "".join(WESTERN_PUNCT.get(ch, ch) for ch in out)
    # Punctuation tidy: no space before CJK punctuation, collapse spaces.
    out = re.sub(r"\s+([，。？！、；：])", r"\1", out)
    out = re.sub(r" {2,}", " ", out).strip()
    return out


DEFAULT_DICTIONARY_URL = (
    "https://raw.githubusercontent.com/YOUR_GITHUB_USER/PlzLearnCangjie/"
    "master/dictionary.json")


def update_dictionary(url, path=None):
    """Download dictionary.json from url (GitHub raw), validate, replace.

    Keeps a .bak of the previous file. Raises ValueError on invalid
    content, OSError/URLError on network failure; the existing file is
    left untouched in both cases. Returns phrase count.
    """
    import urllib.request
    target = Path(path) if path else _DICT_PATH
    req = urllib.request.Request(
        url, headers={"User-Agent": "PlzLearnCangjie-dictionary-update"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"downloaded dictionary is not valid JSON: {exc}")
    phrases = data.get("phrases") if isinstance(data, dict) else None
    if not isinstance(phrases, dict) or len(phrases) < 100:
        raise ValueError("downloaded dictionary missing phrases section")
    for key in ("lol_tw", "lol_cn", "s2t_overrides", "t2s"):
        if not isinstance(data.get(key), dict):
            raise ValueError(f"downloaded dictionary missing {key} section")
    if target.exists():
        target.with_suffix(".json.bak").write_bytes(target.read_bytes())
    tmp = target.with_suffix(".json.part")
    tmp.write_bytes(raw)
    tmp.replace(target)  # atomic; converter hot-reloads on mtime change
    return len(phrases)
