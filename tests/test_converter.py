import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from converter import convert, load_custom_dict, strip_asr_tags, to_simplified
from app import SELF_TEST_CASES


class TestTenCases(unittest.TestCase):
    def test_update_dictionary_validates(self):
        import json as _json, pathlib as _pl, tempfile as _tf
        import converter as _c
        with _tf.TemporaryDirectory() as td:
            td = _pl.Path(td)
            data = _json.loads((_pl.Path(__file__).parent.parent
                                / "dictionary.json").read_text("utf-8"))
            src, dst = td / "new.json", td / "dictionary.json"
            src.write_text(_json.dumps(data, ensure_ascii=False), "utf-8")
            dst.write_text("{}", "utf-8")
            self.assertGreater(_c.update_dictionary(src.as_uri(), dst), 100)
            self.assertTrue((td / "dictionary.json.bak").exists())
            bad = td / "bad.json"
            bad.write_text('{"phrases": {}}', "utf-8")
            with self.assertRaises(ValueError):
                _c.update_dictionary(bad.as_uri(), dst)

    def test_yue_direct_output_s2t(self):
        # Cantonese kept as spoken; simplified chars -> traditional.
        self.assertEqual(convert("佢哋冇惩戒，快啲嚟幫手打大龙。", "yue"),
                         "佢哋冇懲戒,快啲嚟幫手打大龍.")
        self.assertEqual(convert("我唔知点解佢说咁嘅说话", "yue"),
                         "我唔知點解佢說咁嘅說話")
        self.assertEqual(convert("菜就多练啦", "yue"), "菜就多練啦")

    def test_s2t_variant_collisions(self):
        # 說/説 both simplify to 说; tw must still restore 說 (Tommy).
        self.assertEqual(convert("佢说咩", "tw"), "他說什麼")
        self.assertEqual(convert("为什么", "tw"), "為什麼")
        self.assertEqual(convert("绝招", "tw"), "絕招")
        self.assertEqual(convert("台湾", "tw"), "台灣")  # 台 kept
        self.assertEqual(convert("里面", "tw"), "里面")  # 里 kept
        self.assertEqual(convert("你根本唔识玩", "tw"), "你根本不會玩")
        self.assertEqual(convert("你根本唔识玩", "cn"), "你根本不会玩")
        self.assertEqual(convert("你根本唔識玩", "yue"), "你根本唔識玩")

    def test_cai_jiu_duo_lian_misheard(self):
        for raw in ("賽就多年", "赛就多年", "坐了很多年"):
            self.assertEqual(convert(raw, "tw"), "菜就多練")
            self.assertEqual(convert(raw, "cn"), "菜就多练")

    def test_shi_m_shi_wan_ga(self):
        # Tommy 2026-12-30: ASR emits simplified 识/嘎, dictionary only
        # had traditional 識/㗎, so tw gave 你們識不會玩嘎.
        self.assertEqual(convert("你哋识唔识玩嘎", "tw"), "你們會不會玩")
        self.assertEqual(convert("你哋识唔识玩嘎", "cn"), "你们会不会玩")
        self.assertEqual(convert("你哋識唔識玩㗎", "tw"), "你們會不會玩")
        self.assertEqual(convert("你哋識唔識玩㗎", "cn"), "你们会不会玩")
        # 㗎/嘎 = 的 after 係 must survive; 识 compounds stay intact.
        self.assertEqual(convert("係㗎", "tw"), "是的")
        self.assertEqual(convert("係嘎", "tw"), "是的")
        self.assertEqual(convert("知识同常识", "tw"), "知識跟常識")
        self.assertEqual(convert("知识同常识", "cn"), "知识跟常识")

    def test_lek_and_misheard_ng_pai(self):
        # Tommy 2027-01-01: 咁叻你去五排啦, ASR heard 五 as 誤;
        # 叻 must become 厲害 in Mandarin modes, 誤排 back to 五排.
        for raw in ("咁叻你去五排啦", "咁叻你去誤排啦", "咁叻你去误排啦"):
            self.assertEqual(convert(raw, "tw"), "這麼厲害你去五排啦")
            self.assertEqual(convert(raw, "cn"), "这么厉害你去五排啦")
        self.assertEqual(convert("佢好叻", "tw"), "他好厲害")

    def test_tw(self):
        for src, tw, _cn in SELF_TEST_CASES:
            with self.subTest(src=src):
                self.assertEqual(convert(src, "tw"), tw)

    def test_cn(self):
        for src, _tw, cn in SELF_TEST_CASES:
            with self.subTest(src=src):
                self.assertEqual(convert(src, "cn"), cn)


class TestConverter(unittest.TestCase):
    def test_strip_tags(self):
        self.assertEqual(strip_asr_tags("<|yue|><|NEUTRAL|>我哋去"), "我哋去")

    def test_empty(self):
        self.assertEqual(convert("", "tw"), "")
        self.assertEqual(convert("<|yue|>", "cn"), "")

    def test_bad_mode(self):
        with self.assertRaises(ValueError):
            convert("我哋", "hk")

    def test_lol_terms_tw_from_cn_words(self):
        self.assertEqual(convert("打大龍，佢有大招同懲戒", "tw"),
                         "打巴龍,他有大絕跟重擊")

    def test_lol_terms_cn_from_tw_words(self):
        self.assertEqual(convert("打巴龍，佢有大絕同重擊", "cn"),
                         "打大龙,他有大招跟惩戒")

    def test_simplified_chars(self):
        self.assertEqual(to_simplified("我們這裡"), "我们这里")

    def test_particles(self):
        self.assertEqual(convert("走啦", "tw"), "走吧")

    def test_custom_dict(self):
        custom = {"common": {"巴龍": "男爵"}, "tw": {}, "cn": {}}
        self.assertIn("男爵", convert("打巴龍", "tw", custom))

    def test_load_custom_dict_file(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "custom_dict.json"
            p.write_text(json.dumps({"common": {"x": "y"}}), encoding="utf-8")
            self.assertEqual(load_custom_dict(p)["common"], {"x": "y"})
            self.assertEqual(load_custom_dict(Path(td) / "nope.json")["tw"], {})

    def test_load_custom_dict_invalid(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "custom_dict.json"
            p.write_text("{bad", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_custom_dict(p)


class TestParentCases(unittest.TestCase):
    """Regression: replacements must not be re-scanned (得唔得->行不行,
    not 走不走 via 行->走)."""

    def test_cases(self):
        cases = [
            ("唔好打喇，等我返嚟先開團", "不要打了,等我回來再開團",
             "不要打了,等我回来再开团"),
            ("對面打野喺下路，小心啲唔好送頭", "對面打野在下路,小心點不要送頭",
             "对面打野在下路,小心点不要送头"),
            ("我冇大招，等陣先打得唔得", "我沒有大絕,等一下再打行不行",
             "我没有大招,等一下再打行不行"),
            ("唔使驚，我有閃現", "不用怕,我有閃現", "不用怕,我有闪现"),
            ("你打完未", "你打完了嗎", "你打完了吗"),
            ("佢返嚟未？", "他回來了嗎?", "他回来了吗?"),
        ]
        for src, tw, cn in cases:
            self.assertEqual(convert(src, "tw"), tw, src)
            self.assertEqual(convert(src, "cn"), cn, src)


class TestProtectiveCompounds(unittest.TestCase):
    """Regression: single-char rules must not mangle common compounds
    (話->說 broke 電話, 正->棒 broke 正常, 行->走 broke 銀行)."""

    def test_cases(self):
        cases = [
            ("打電話俾我", "打電話給我", "打电话给我"),
            ("正常打", "正常打", "正常打"),
            ("我覺得唔得", "我覺得不行", "我觉得不行"),
            ("銀行", "銀行", "银行"),
            ("整理裝備", "整理裝備", "整理装备"),
            ("食嘢", "吃東西", "吃东西"),
        ]
        for src, tw, cn in cases:
            self.assertEqual(convert(src, "tw"), tw, src)
            self.assertEqual(convert(src, "cn"), cn, src)


class TestDictionaryAudit(unittest.TestCase):
    """2026-12-30 recheck: ~150 LoL/daily phrases audited by hand."""

    def test_cases(self):
        cases = [
            ("我同意你", "我同意你", "我同意你"),
            ("佢哋同時嚟", "他們同時來", "他们同时来"),
            ("我同學都喺度", "我同學都在這裡", "我同学都在这里"),
            ("肯定唔得", "肯定不行", "肯定不行"),
            ("未來再講", "未來再說", "未来再说"),
            ("唔好緊張", "不要緊張", "不要紧张"),
            ("打緊龍", "在打龍", "在打龙"),
            ("食緊飯", "在吃飯", "在吃饭"),
            ("佢返工喇", "他上班了", "他上班了"),
            ("知識就係力量", "知識就是力量", "知识就是力量"),
            ("唔好搞笑", "不要搞笑", "不要搞笑"),
            ("買裝備", "買裝備", "买装备"),
            ("贏咗喇", "贏了", "赢了"),
            ("快啲啦", "快點啦", "快点啦"),
            ("知唔知點打", "知不知道點打", "知不知道点打"),
            ("昨日下晝同同事去行山", "昨天下午跟同事去爬山",
             "昨天下午跟同事去爬山"),
            ("我諗住去游水", "我打算去游泳", "我打算去游泳"),
        ]
        for src, tw, cn in cases:
            self.assertEqual(convert(src, "tw"), tw, src)
            self.assertEqual(convert(src, "cn"), cn, src)


class TestSimplifiedAsrInput(unittest.TestCase):
    """ASR emits simplified chars; tw mode must normalize to traditional."""

    def test_cases(self):
        cases = [
            ("食巴龙啦", "吃巴龍啦", "吃大龙啦"),
            ("打大龙", "打巴龍", "打大龙"),
            ("佢哋冇惩戒", "他們沒有重擊", "他们没有惩戒"),
            ("呢几个字都表达唔到我想讲嘅意思",
             "這幾個字都表達不到我想說的意思",
             "这几个字都表达不到我想说的意思"),
            ("公里上面", "公里上面", "公里上面"),
        ]
        for src, tw, cn in cases:
            self.assertEqual(convert(src, "tw"), tw, src)
            self.assertEqual(convert(src, "cn"), cn, src)


class TestWesternPunct(unittest.TestCase):
    def test_default_western(self):
        self.assertEqual(convert("快啲嚟，唔好送頭！", "tw"),
                         "快點來,不要送頭!")
        self.assertEqual(convert("你打完未？", "cn"), "你打完了吗?")

    def test_off_keeps_cjk(self):
        self.assertEqual(
            convert("快啲嚟，唔好送頭！", "tw", western_punct=False),
            "快點來，不要送頭！")


class TestSmiteVariants(unittest.TestCase):
    """落重擊 ASR homophone variants -> 用重擊 / 用惩戒."""

    def test_cases(self):
        for src in ("落重擊", "落鐘擊", "落重機", "落懲戒"):
            self.assertEqual(convert(src, "tw"), "用重擊", src)
            self.assertEqual(convert(src, "cn"), "用惩戒", src)
        self.assertEqual(convert("快啲落重擊", "tw"), "快點用重擊")
        # 開大絕 misheard as 開大住
        self.assertEqual(convert("開大住", "tw"), "開大絕")
        self.assertEqual(convert("開大住", "cn"), "开大招")
        self.assertEqual(convert("大住好未", "tw"), "大絕好了嗎")
        self.assertEqual(convert("唔好落重擊住", "tw"), "不要先用重擊")
        self.assertEqual(convert("唔好開大住住", "tw"), "不要先開大絕")
        # LoL vocab audit: other words + combinations
        self.assertEqual(convert("核心裝", "tw"), "核心裝")
        self.assertEqual(convert("凍線", "tw"), "凍線")
        self.assertEqual(convert("集合", "tw"), "集合")
        self.assertEqual(convert("我傳送落嚟", "tw"), "我傳送下來")
        self.assertEqual(convert("佢喺草入面蹲緊", "tw"), "他在草裡面在蹲")
        self.assertEqual(convert("打佢唔入", "tw"), "打不動他")
        self.assertEqual(convert("集火佢個射手", "tw"), "集火他的射手")
        self.assertEqual(convert("快啲開大住，落重擊搶龍！", "tw"),
                         "快點開大絕,用重擊搶龍!")
        self.assertEqual(convert("快啲開大住，落重擊搶龍！", "cn"),
                         "快点开大招,用惩戒抢龙!")


if __name__ == "__main__":
    unittest.main()
