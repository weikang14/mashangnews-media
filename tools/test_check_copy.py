import unittest
from check_copy import check_text

GOOD = """【1月1日起 新加坡护照持有者入境大马须填数码入境卡】

马来西亚边境管制及保安机构今天在脸书发文提醒，从2027年1月1日起，所有新加坡护照持有者经新山关卡或其他指定关卡入境马来西亚前，都必须先填写并提交马来西亚数码入境卡。这项入境卡在2023年推出，新加坡公民过去一直不需要填写，这次是首次被纳入，当局要求旅客提早准备。

入境卡分为旅行资料和健康两项申报，须在抵达前3天内提交，可以用应用程序，或通过移民局网站办理。应用程序只适用于芯片护照，已在各大应用商店上架；护照没有芯片的旅客，可以改用网站提交。新系统今年3月31日起已分阶段在全国推行，各关卡会陆续采用。

不是每个人都要填。外交和公务护照持有者、大马永久居民和大马长期准证持有者，可以免填旅行资料申报；汶莱身份证明书持有者、使用汶马常客通道的旅客，以及泰国边境通行证和印尼跨境通行证持有者，则完全豁免。目前的通告没有提到没填写会有什么后果。

小编：每天进出新山的新加坡旅客很多，新规定刚实施时难免有人忘记填。你身边有经常从新加坡入境新山的亲友吗？你觉得要求出发前3天内上网填卡，会不会影响关卡的通关速度？

图片：ZKang123（CC BY-SA 4.0，苏丹依斯干达大厦资料图）

#MDAC #新山关卡 #新加坡 #马上知"""


class CheckCopyTest(unittest.TestCase):
    def test_good_copy_passes(self):
        self.assertEqual(check_text(GOOD), [])

    def test_bullet_symbols_rejected(self):
        bad = GOOD.replace("不是每个人都要填。", "▪️ 不是每个人都要填。")
        self.assertTrue(any("条列" in e for e in check_text(bad)))
        bad2 = GOOD.replace("不是每个人都要填。", "- 不是每个人都要填。")
        self.assertTrue(any("条列" in e for e in check_text(bad2)))

    def test_hyphen_outside_licence_rejected(self):
        bad = GOOD.replace("新系统今年", "新系统（2026-03-31）今年")
        self.assertTrue(any("「-」" in e for e in check_text(bad)))

    def test_short_body_rejected(self):
        short = "【标题】\n\n很短的正文。\n\n小编：第一句。你觉得怎样？\n\n图片：某某\n\n#马上知"
        self.assertTrue(any("正文太短" in e for e in check_text(short)))
        self.assertEqual([e for e in check_text(short, allow_short=True) if "正文太短" in e], [])

    def test_one_line_xiaobian_rejected(self):
        bad = GOOD.replace("小编：每天进出新山的新加坡旅客很多，新规定刚实施时难免有人忘记填。你身边有经常从新加坡入境新山的亲友吗？你觉得要求出发前3天内上网填卡，会不会影响关卡的通关速度？",
                           "小编：你会填吗？")
        self.assertTrue(any("小编" in e for e in check_text(bad)))

    def test_structure_checks(self):
        self.assertTrue(any("标题" in e for e in check_text(GOOD.replace("【1月1日起", "1月1日起", 1))))
        self.assertTrue(any("#马上知" in e for e in check_text(GOOD.replace(" #马上知", ""))))


if __name__ == "__main__":
    unittest.main()
