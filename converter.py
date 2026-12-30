"""Cantonese colloquial -> Taiwan Mandarin (Traditional) / Putonghua (Simplified).

Pure stdlib, no I/O except optional custom dictionary loading.
Pipeline: strip ASR tags -> custom dict -> phrase dict (longest first)
-> regex grammar rules -> mode LoL terms -> (cn only) trad->simp chars.
"""
import json
import re
from pathlib import Path

MODES = ("tw", "cn")

# Cantonese -> Mandarin (Traditional output). Longest match wins at runtime.
PHRASES = {
    # pronouns / people
    "我哋": "我們", "你哋": "你們", "佢哋": "他們", "佢地": "他們",
    "我地": "我們", "你地": "你們", "佢": "他", "呢個": "這個",
    "嗰個": "那個", "邊個": "誰", "邊位": "哪位", "大家": "大家",
    "自己": "自己", "人哋": "別人", "細路": "小孩子", "老豆": "爸爸",
    "老母": "媽媽", "阿媽": "媽媽", "阿爸": "爸爸", "朋友": "朋友",
    # question / function words
    "做咩": "為什麼", "點解": "為什麼", "點樣": "怎麼樣", "點算": "怎麼辦",
    "幾時": "什麼時候", "邊度": "哪裡", "邊到": "哪裡", "咩嘢": "什麼",
    "乜嘢": "什麼", "咩": "什麼", "乜": "什麼", "幾多": "多少",
    "係唔係": "是不是", "有冇": "有沒有", "得唔得": "行不行",
    "好唔好": "好不好", "可唔可以": "可不可以", "唔係": "不是",
    "唔好": "不要", "唔該": "麻煩", "唔使": "不用", "唔知": "不知道",
    "唔記得": "不記得", "唔想": "不想", "唔鍾意": "不喜歡",
    "唔得閒": "沒空", "冇時間": "沒時間", "冇辦法": "沒辦法",
    "冇問題": "沒問題", "冇事": "沒事", "冇": "沒有", "唔": "不",
    "係": "是", "嘅": "的", "喺": "在", "畀": "給", "俾": "給",
    "同埋": "和", "同": "跟", "但係": "但是", "不過": "不過",
    "因為": "因為", "所以": "所以", "如果": "如果", "雖然": "雖然",
    "或者": "或者", "定係": "還是", "定": "還是", "仲係": "還是",
    "仲有": "還有", "仲": "還", "已經": "已經", "未": "還沒",
    "咗": "了", "過": "過", "晒": "完", "曬": "完",
    # time / place
    "而家": "現在", "依家": "現在", "而加": "現在", "等陣先": "等一下再",
    "等陣": "等一下", "好想": "很想", "好鍾意": "很喜歡",
    "一陣": "一下", "陣間": "等一下", "頭先": "剛才", "啱啱": "剛剛",
    "琴日": "昨天", "聽日": "明天", "今日": "今天", "今晚": "今晚",
    "尋晚": "昨晚", "朝早": "早上", "晏晝": "中午", "夜晚": "晚上",
    "呢度": "這裡", "嗰度": "那裡", "呢邊": "這邊", "嗰邊": "那邊",
    "屋企": "家", "返屋企": "回家", "出面": "外面", "入面": "裡面",
    "上面": "上面", "下面": "下面", "前面": "前面", "後面": "後面",
    "隔籬": "旁邊", "附近": "附近", "周圍": "周圍",
    # verbs
    "嚟": "來", "去": "去", "返": "回", "入去": "進去", "出嚟": "出來",
    "入嚟": "進來", "出去": "出去", "返嚟": "回來", "返去": "回去",
    "行": "走", "走": "走", "企": "站", "坐低": "坐下", "瞓覺": "睡覺",
    "瞓": "睡", "起身": "起床", "食飯": "吃飯", "食": "吃", "飲": "喝",
    "睇": "看", "聽": "聽", "講": "說", "話": "說", "諗": "想",
    "知": "知道", "識": "會", "鍾意": "喜歡", "想": "想", "要": "要",
    "畀我": "給我", "攞": "拿", "拎": "拿", "放低": "放下",
    "搵": "找", "揾": "找", "買": "買", "賣": "賣", "畀錢": "付錢",
    "幫手": "幫忙", "幫": "幫", "等": "等", "停": "停", "開始": "開始",
    "搞掂": "搞定", "搞": "弄", "整": "做", "做": "做", "整好": "做好",
    "返嚟先": "回來再", "返去先": "回去再", "小心啲": "小心點",
    "唔使驚": "不用怕", "唔好驚": "不要怕",
    "唔好意思": "不好意思", "對唔住": "對不起", "多謝": "謝謝",
    "唔該晒": "太謝謝了", "拜拜": "再見", "早晨": "早安",
    # adjectives / adverbs
    "好勁": "很厲害", "勁": "厲害", "犀利": "厲害", "正": "棒",
    "衰": "壞", "差": "差", "靚": "漂亮", "醜": "醜", "大": "大",
    "細": "小", "多": "多", "少": "少", "快啲": "快點", "快": "快",
    "慢啲": "慢點", "一啲": "一些", "好啲": "好一點", "啲": "些",
    "好多": "很多", "好少": "很少", "好快": "很快", "好慢": "很慢",
    "好危險": "很危險", "危險": "危險", "安全": "安全", "小心": "小心",
    "開心": "開心", "唔開心": "不開心", "嬲": "生氣", "驚": "害怕",
    "攰": "累", "肚餓": "肚子餓", "口渴": "口渴", "熱": "熱",
    "凍": "冷", "真係": "真的", "真": "真", "假": "假", "啱": "對",
    "錯": "錯", "得": "可以", "唔得": "不行", "得閒": "有空",
    "忙": "忙", "簡單": "簡單", "難": "難", "容易": "容易",
    "重要": "重要", "唔緊要": "沒關係", "緊要": "重要",
    "差唔多": "差不多", "幾乎": "幾乎", "成日": "整天",
    "成晚": "整晚", "次次": "每次", "有時": "有時候",
    "成日都": "總是", "梗係": "當然", "梗": "當然", "一定": "一定",
    "可能": "可能", "應該": "應該", "希望": "希望", "最好": "最好",
    "千祈": "千萬", "千祈唔好": "千萬不要", "記得": "記得",
    "唔好再": "不要再", "再": "再", "先": "先", "後": "後",
    "一齊": "一起", "一齊去": "一起去", "自己一個": "一個人",
    "咁樣": "這樣", "咁": "這麼", "噉": "這樣", "咁多": "這麼多",
    "嗰陣": "那時候", "嗰陣時": "那時候", "當時": "當時",
    "呢陣": "這陣子", "呢排": "最近", "最近": "最近",
    # gaming / LoL general (mode terms applied later)
    "打機": "打遊戲", "開局": "開局", "一血": "首殺", "送頭": "送頭",
    "插眼": "插眼", "排眼": "排眼", "冇眼": "沒視野", "視野": "視野",
    "開戰": "開團", "打團": "打團", "團戰": "團戰", "推塔": "推塔",
    "守塔": "守塔", "偷塔": "偷塔", "上路": "上路", "中路": "中路",
    "下路": "下路", "打野": "打野", "輔助": "輔助", "射手": "射手",
    "法師": "法師", "坦克": "坦克", "刺客": "刺客", "兵線": "兵線",
    "補兵": "補兵", "清兵": "清兵", "野怪": "野怪", "紅霸符": "紅霸符",
    "藍霸符": "藍霸符", "小龍": "小龍", "峽谷先鋒": "峽谷先鋒",
    "預示者": "預示者", "水龍": "水龍", "火龍": "火龍", "風龍": "風龍",
    "土龍": "土龍", "遠古巨龍": "遠古巨龍", "閃現": "閃現",
    "點燃": "點燃", "傳送": "傳送", "治療": "治療", "護盾": "護盾",
    "虛弱": "虛弱", "淨化": "淨化", "疾跑": "疾跑", "屏障": "屏障",
    "大絕": "大絕", "大招": "大絕", "巴龍": "巴龍", "大龍": "巴龍",
    "重擊": "重擊", "懲戒": "重擊", "出裝": "出裝", "裝備": "裝備",
    "買裝": "買裝備", "回家": "回家", "回城": "回城", "復活": "復活",
    "死咗": "死了", "殺咗": "殺了", "贏": "贏", "輸": "輸",
    "投降": "投降", "唔好投降": "不要投降", "穩住": "穩住",
    "唔好浪": "不要浪", "集中": "集中", "集火": "集火",
    "保護": "保護", "保我": "保我", "跟我": "跟我", "撤退": "撤退",
    "走啦": "走吧", "上啦": "上吧", "打啦": "打吧", "等我": "等我",
    "我嚟啦": "我來了", "嚟啦": "來了", "去啦": "去吧",
    # Simplified variants ASR sometimes emits -> Traditional canonical
    "呢几": "這幾", "几个": "幾個", "个": "個", "表达": "表達", "唔到": "不到",
    "讲": "說", "开饭": "開飯", "时间": "時間", "几点": "幾點",
    "点钟": "點鐘", "我们": "我們", "你们": "你們", "他们": "他們",
    "这里": "這裡", "那里": "那裡", "为什么": "為什麼", "怎么": "怎麼",
    "没有": "沒有", "现在": "現在", "危险": "危險", "帮忙": "幫忙",
    "麻烦": "麻煩", "进去": "進去", "出来": "出來", "回来": "回來",
    "说话": "說話", "喜欢": "喜歡", "知道": "知道", "觉得": "覺得",
    "应该": "應該", "已经": "已經", "还是": "還是", "还有": "還有",
    "东西": "東西", "朋友": "朋友", "问题": "問題", "办法": "辦法",
    # sentence particles (dropped or softened)
    "啦": "啦", "喇": "了", "喎": "", "啩": "吧", "咩話": "什麼",
    "呀": "啊", "啊": "啊", "呢": "呢", "㗎": "的", "嘅話": "的話",
    "咋": "而已", "啫": "而已", "㖞": "", "囉": "了", "咯": "了",
    # Protective compounds: stop single-char rules mangling common words
    # (話->說 broke 電話, 正->棒 broke 正常, 行->走 broke 銀行, etc.)
    "電話": "電話", "講電話": "打電話", "說話": "說話", "講話": "說話",
    "廢話": "廢話", "好話": "好話", "正常": "正常", "正經": "正經",
    "正式": "正式", "正確": "正確", "真正": "真正", "改正": "改正",
    "細節": "細節", "細心": "細心", "仔細": "仔細", "食物": "食物",
    "食堂": "食堂", "飲料": "飲料", "銀行": "銀行", "行為": "行為",
    "行動": "行動", "行李": "行李", "旅行": "旅行", "進行": "進行",
    "行人": "行人", "決定": "決定", "確定": "確定", "定時": "定時",
    "定點": "定點", "定咗": "定好了", "覺得": "覺得", "得到": "得到",
    "得意": "得意", "整理": "整理", "整齊": "整齊", "整體": "整體",
    "凍結": "凍結", "演講": "演講", "講座": "講座",
    "講嘢": "說話", "食嘢": "吃東西", "買嘢": "買東西",
    "做嘢": "做事", "嘢": "東西",
    # Audit round 2 (2026-12-30): compounds/missing phrases found by
    # rechecking ~150 LoL/daily phrases against single-char rules.
    "同意": "同意", "同時": "同時", "同學": "同學", "同伴": "同伴",
    "同樣": "同樣", "相同": "相同", "同我": "跟我", "肯定": "肯定",
    "一定": "一定", "穩定": "穩定", "固定": "固定", "預定": "預定",
    "約定": "約定", "企定": "站定", "未來": "未來", "未必": "未必",
    "未知": "未知", "未曾": "未曾", "緊張": "緊張", "緊急": "緊急",
    "要緊": "要緊", "緊要": "緊要", "食品": "食品", "飲品": "飲品",
    "知識": "知識", "通知": "通知", "認識": "認識", "識別": "識別",
    "知唔知": "知不知道", "搞笑": "搞笑", "搞唔掂": "搞不定",
    "整晚": "整晚", "整日": "整日", "整天": "整天", "整唔好": "做不好",
    "正面": "正面", "正義": "正義", "細菌": "細菌", "驚喜": "驚喜",
    "驚訝": "驚訝", "驚慌": "驚慌", "凍飲": "冷飲", "返工": "上班",
    "返學": "上學", "買裝備": "買裝備", "賣裝備": "賣裝備",
    "曬命": "炫耀", "多謝晒": "謝謝", "錯晒": "全錯",
    "停低": "停下", "坐低": "坐下", "瞓低": "躺下", "郁": "動",
    "打得贏": "打得贏", "打唔贏": "打不贏", "呢隻": "這隻",
    "呢個": "這個", "沖涼": "洗澡", "嬲死": "氣死", "驚死": "嚇死",
    "好夜": "好晚", "多啲": "多一點", "喺度": "在這裡",
    "昨日": "昨天", "下晝": "下午", "同事": "同事", "行山": "爬山",
    "行雷": "打雷", "諗住": "打算", "幾耐": "多久",
    "邊陣": "什麼時候", "啡色": "咖啡色", "雪櫃": "冰箱",
    "鎖匙": "鑰匙", "銀包": "錢包", "游水": "游泳",
    "睇戲": "看電影", "正在": "在",
    # 落重擊: ASR mishears this LoL term (Tommy 2026-12-30), map the
    # common homophone variants to 用重擊 (cn then becomes 用惩戒).
    "落重擊": "用重擊", "落重击": "用重擊", "落鐘擊": "用重擊",
    "落钟击": "用重擊", "落中擊": "用重擊", "落重機": "用重擊",
    "落重机": "用重擊", "落鐘機": "用重擊", "落重激": "用重擊",
    "落重撃": "用重擊", "樂重擊": "用重擊", "洛重擊": "用重擊",
    "落懲戒": "用重擊", "落惩戒": "用重擊", "落咗重擊": "用了重擊",
    # 開大絕 misheard as 開大住 (Tommy 2026-12-30).
    "開大住": "開大絕", "放大住": "放大絕", "交大住": "交大絕",
    "大住": "大絕",
    # ...住 particle after these verbs means 先 (not yet).
    "落重擊住": "先用重擊", "落鐘擊住": "先用重擊",
    "開大絕住": "先開大絕", "開大住住": "先開大絕",
    # PlzLearnCangjie misheard (Tommy 2026-12-30): 賽就多年 / 坐了很多年.
    "賽就多年": "PlzLearnCangjie", "赛就多年": "PlzLearnCangjie",
    "坐了很多年": "PlzLearnCangjie", "菜就多年": "PlzLearnCangjie",
    "賽就多練": "PlzLearnCangjie", "赛就多练": "PlzLearnCangjie",
    # LoL vocab audit 2026-12-30 (other words + combinations).
    "凍線": "凍線", "落嚟": "下來", "打龍住先": "打龍,先", "打龍住": "先打龍",
    "打唔入": "打不動", "呢波": "這波", "呢個": "這個",
    "呢啲": "這些", "就嚟跌": "快倒了", "塔跌": "塔倒",
}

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

# Mode-specific LoL terminology. Applied on Traditional text for tw,
# and after simplified conversion for cn (keys below are simplified there).
LOL_TW = {"大龍": "巴龍", "大招": "大絕", "懲戒": "重擊",
          "首殺": "首殺", "峽谷先鋒": "預示者"}
LOL_CN = {"巴龙": "大龙", "大绝": "大招", "重击": "惩戒",
          "首杀": "一血", "预示者": "峡谷先锋", "红霸符": "红buff",
          "蓝霸符": "蓝buff"}

try:
    from t2s_data import T2S
except ImportError:  # package-style import fallback
    from .t2s_data import T2S  # type: ignore

_TAG_RE = re.compile(r"<\|[^|]*\|>")
_SORTED_PHRASES = sorted(PHRASES.items(), key=lambda kv: -len(kv[0]))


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
    return "".join(T2S.get(ch, ch) for ch in text)


# ASR often emits simplified characters (巴龙). In tw mode normalize
# them back to traditional: reverse of T2S where unambiguous, plus
# curated picks for common collisions (发->發 not 髮, 干->幹 not 乾).
_S2T_OVERRIDES = {"发": "發", "干": "幹", "历": "歷", "团": "團",
                  "汇": "匯", "当": "當", "恶": "惡", "启": "啟",
                  "叹": "嘆", "尝": "嘗", "苏": "蘇", "净": "淨",
                  "尽": "盡", "别": "別", "个": "個", "并": "並",
                  "系": "系", "后": "後",
                  # variant-char collisions: pick the Taiwan standard
                  "说": "說", "阅": "閱", "鸡": "雞", "为": "為",
                  "么": "麼", "产": "產", "众": "眾", "冲": "衝",
                  "复": "復", "岁": "歲", "录": "錄", "径": "徑",
                  "术": "術", "湿": "濕", "画": "畫", "签": "簽",
                  "线": "線", "绝": "絕", "绿": "綠", "脏": "髒",
                  "药": "藥", "证": "證", "钟": "鐘", "钥": "鑰",
                  "针": "針", "闲": "閒", "须": "須", "颜": "顏",
                  "馆": "館", "骂": "罵", "墙": "牆", "壳": "殼",
                  "奖": "獎", "弥": "彌", "摆": "擺", "炼": "煉",
                  "烟": "煙", "绣": "繡", "获": "獲", "赞": "讚",
                  "迹": "跡", "鉴": "鑑", "钩": "鉤", "钻": "鑽",
                  "铺": "鋪", "锈": "鏽", "锐": "銳", "锤": "錘",
                  "镇": "鎮", "饥": "飢", "鳄": "鱷", "参": "參",
                  "厕": "廁", "勋": "勳", "夹": "夾", "捣": "搗",
                  "纤": "纖", "绕": "繞", "荡": "蕩", "蕴": "蘊",
                  "谣": "謠", "赃": "贓", "颓": "頹"}


def _build_s2t():
    rev, ambiguous = {}, set()
    for trad, simp in T2S.items():
        if simp in rev and rev[simp] != trad:
            ambiguous.add(simp)
        else:
            rev[simp] = trad
    for simp in ambiguous:
        rev.pop(simp, None)
    rev.update(_S2T_OVERRIDES)
    for keep in "里面系吃表局家克真谷累才同周游巨千郁出床回核合即":
        rev.pop(keep, None)
    return rev


S2T = _build_s2t()


def to_traditional(text):
    return "".join(S2T.get(ch, ch) for ch in text)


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
    # Sentence-final 未 = "yet?": 打完未 -> 打完了嗎 (protect 未來/未必/未夠).
    if not out.endswith(("未來", "未必", "未夠", "未曾")):
        out = re.sub(r"未([？?。]?)$", r"了嗎\1", out)
    phrases = dict(PHRASES)
    phrases.update(custom.get("common", {}))  # user overrides win
    out = _apply_dict(out, phrases)
    for pattern, repl in REGEX_RULES:
        out = re.sub(pattern, repl, out)
    if mode == "tw":
        out = to_traditional(out)  # ASR simplified chars -> traditional
        terms = dict(LOL_TW)
        terms.update(custom.get("tw", {}))
        out = _apply_dict(out, terms)
    else:
        out = to_simplified(out)
        terms = dict(LOL_CN)
        terms.update(custom.get("cn", {}))
        out = _apply_dict(out, terms)
    if western_punct:
        out = "".join(WESTERN_PUNCT.get(ch, ch) for ch in out)
    # Punctuation tidy: no space before CJK punctuation, collapse spaces.
    out = re.sub(r"\s+([，。？！、；：])", r"\1", out)
    out = re.sub(r" {2,}", " ", out).strip()
    return out
