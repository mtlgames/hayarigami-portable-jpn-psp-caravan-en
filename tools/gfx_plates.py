"""Draw the name plates under the Deduction Logic cards and the word chips (tex6*).

    python -X utf8 tools/gfx_plates.py [NAME ..]

The plate is the same sprite in every texture: the bottom of a 192-row card, or the whole of a 48-row chip. The
Japanese comes off by sampling the plate's own paper grain; the name goes on in one line, centred. One size for all
plates (14 px, condensed to 0.85 at most); the narrow plates, whose Japanese was two or three characters, take 12 px.
tex6722 and tex6723 are the card connector lines and hold no text."""
import random
import sys
import zlib

import numpy as np

import gfxkit as kit

# texture: the English on its plate (Japanese beside it)
PLATES = {
    "tex6100": "Miyuki Kawahara",       # 川原ミユキ
    "tex6101": "Miyuki Kawahara",
    "tex6102": "Nao Hayashi",           # 林奈緒
    "tex6103": "Nao Hayashi",
    "tex6104": "Soichiro Kogure",       # 小暮宗一郎
    "tex6105": "Ranko Indou",           # 犬童蘭子
    "tex6106": "Erisa Hattori",         # 服部江利沙
    "tex6107": "Miyuki Kawahara",
    "tex6108": "Erisa Hattori",         # はっとりえりさ
    "tex6117": "Chain Mail",            # チェーンメール
    "tex6300": "Yuka Kamiyama",         # 神山由佳
    "tex6302": "Keiko Yamano",          # 山野恵子
    "tex6303": "Keiko Yamano",
    "tex6304": "Mari Horikawa",         # 堀川麻里
    "tex6306": "Shota Nozawa",          # 野沢翔太
    "tex6307": "Shintaro Nagamine",     # 長峯新太郎
    "tex6308": "Suimei Kirisaki",       # 霧崎水明
    "tex6309": "Hitomi Shikibu",        # 式部人見
    "tex6310": "Noriyuki Sasaki",       # 佐々木規行
    "tex6311": "Soichiro Kogure",
    "tex6312": "Kaori Ito",             # 伊藤香織
    "tex6313": "Narumi Hasebe",         # 長谷部成美
    "tex6314": "Misa Sakita",           # 崎田美佐
    "tex6315": "Culprit",               # 犯人
    "tex6330": "Kokkuri-san",           # コックリさん
    "tex6331": "Blood Ritual",          # 血の儀式
    "tex6332": "Motive",                # 動機
    "tex6334": "Fox Mound",             # 狐塚
    "tex6400": "Yuuka Mamiya",          # 間宮ゆうか
    "tex6401": "Suimei Kirisaki",
    "tex6402": "Akihiko Domyoji",       # 道明寺秋彦
    "tex6403": "Yukari Saito",          # 斉藤由香利
    "tex6405": "Satoko Anzai",          # 安西聡子
    "tex6407": "Kyoko Yukimura",        # 雪村恭子
    "tex6409": "Ryo Kobayashi",         # 小林亮
    "tex6410": "Sachiko Sagami",        # 相模佐知子
    "tex6411": "Head Priest",           # 住職
    "tex6412": "Masayoshi Innami",      # 印南政義
    "tex6413": "Professor Matsuura",    # 松浦教授
    "tex6414": "Soichiro Kogure",
    "tex6415": "Ranko Indou",
    "tex6416": "Hitomi Shikibu",
    "tex6420": "Pomegranate",           # 柘榴の実
    "tex6421": "Eyewitness",            # 目撃
    "tex6429": "Ryo Kobayashi",
    "tex6430": "Yusuke Saito",          # 斉藤祐介
    "tex6431": "Kyoko Yukimura",
    "tex6432": "Sachiko Sagami",
    "tex6436": "Etsuko Konoike",        # 鴻池悦子
    "tex6500": "Yuuka Mamiya",
    "tex6501": "Kaoru Haguro",          # 羽黒薫
    "tex6502": "Miki Shimohashi",       # 下橋ミキ
    "tex6503": "Tomoko Sakura",         # 佐倉智子
    "tex6504": "Old Woman",             # 老婆
    "tex6505": "Mr. Kosugi",            # 小杉先生
    "tex6506": "Kaoru Haguro",
    "tex6509": "Lord Tengu",            # 天狗様
    "tex6510": "Caretaker",             # 管理人
    "tex6511": "Isami Tatara",          # 多々良イサミ
    "tex6512": "Ryoji Haguro",          # 羽黒亮二
    "tex6513": "Science Teacher",       # 科学教師
    "tex6521": "Girl in Formalin Rumor",  # ホルマリン漬けの女生徒の噂
    "tex6600": "Man on the Phone",      # 電話の男
    "tex6601": "Ranko Indou",
    "tex6602": "Suimei Kirisaki",
    "tex6603": "Hitomi Shikibu",
    "tex6604": "Soichiro Kogure",
    "tex6605": "Yuuka Mamiya",
    "tex6606": "Tunnel Corpse",         # トンネルの遺体
    "tex6617": "Nameless Station",      # 名前の無い駅
    "tex6618": "Poltergeist",           # ポルターガイスト
    "tex6619": "F.O.A.F.",              # Ｆ．Ｏ．Ａ．Ｆ．
    "tex6700": "Kenjiro Taino",         # 田井野賢二郎
    "tex6701": "Atsuko Shiina",         # 椎名淳子
    "tex6702": "Miku Harada",           # 原田美久
    "tex6703": "Kyoko Nagasaki",        # 長崎響子
    "tex6704": "Fujio Sakurai",         # 桜井富士雄
    "tex6705": "Domei Kirisaki",        # 霧崎道明
    "tex6706": "Akemi Harada",          # 原田朱美
    "tex6707": "Miku Harada",
    "tex6708": "Satoru-kun",            # さとるくん
    "tex6720": "Imina",                 # 忌み名 (D17: "True Names" is the database's alone)
    "tex6801": "Kozo Takada",           # 高田幸造
    "tex6802": "Kohei Tsutsumi",        # 津積孝平
    "tex6803": "Keizo Ochiai",          # 落合圭三
    "tex6804": "Hisako Mareki",         # 希樹比佐子
    "tex6805": "Atsufumi Fukuoka",      # 福岡篤文
    "tex6808": "Kashima Reiko",         # カシマレイコ
    "tex6809": "Terumitsu Kaburagi",    # 鏑木輝充
    "tex6810": "Terumitsu Kaburagi",
}
INK = (24, 18, 16)
SIZE, SMALL = 14, 12
NARROW = 70  # plates with less paper than this take SMALL


def plate(a):
    """(first row, right end of the paper) of the plate in an RGBA array."""
    top = 117 if a.shape[0] == 192 else 0
    row = a[top + 2]
    light = (row[:, :3].astype(int).sum(1) > 420) & (row[:, 3] > 200)
    return top, int(np.flatnonzero(light).max())


def blank(a, top, right, seed):
    """Replace the whole block of lettering with grain taken row by row from the paper left and right of it."""
    part = a[top + 3:top + 21, 2:right - 1, :3]
    light = part.astype(int).sum(2)
    columns = np.flatnonzero((light < np.median(light) - 90).any(0))
    x0, x1 = max(2, columns.min() - 2), min(part.shape[1] - 2, columns.max() + 3)
    source = part.copy()
    a[top + 3:top + 21, 2 + x0:2 + x1, 3] = 255  # the Japanese has see-through pixels in its strokes
    rng = random.Random(seed)
    for y in range(part.shape[0]):
        rows = source[max(0, y - 2):y + 3]
        pool = np.concatenate([rows[:, :x0], rows[:, x1:]], axis=1).reshape(-1, 3)
        level = pool.astype(int).sum(1)
        pool = pool[np.abs(level - np.median(level)) < 45]
        for x in range(x0, x1):
            part[y, x] = pool[rng.randrange(len(pool))]


def draw(name, english):
    a = np.array(kit.open_art(name))
    top, right = plate(a)
    blank(a, top, right, zlib.crc32(name.encode()))
    picture = kit.Image.fromarray(a)
    narrow = right < NARROW
    kit.text(picture, english, (2, top + 1, right, top + 23), INK, size=SMALL if narrow else SIZE,
             squeeze=0.9 if narrow else 0.85)
    kit.save(picture, "plates", name)


def main():
    for name in sys.argv[1:] or PLATES:
        draw(name, PLATES[name])
    print(f"{len(sys.argv[1:] or PLATES)} plates")


if __name__ == "__main__":
    main()
