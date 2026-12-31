# Graphics and video text survey

Static sweep of **all 1,114 unique `.TX2` textures** (1,476 total copies across `USRDIR/`, `start.dat`, and 49 `tp*.dat`
packs), XMB/savedata PNGs, `gim0001.pak`, and all 4 `.pmf` movies (`work/gfx_survey/`, `work/gfx_survey/index.tsv`),
2026-12-30. Every decoded contact sheet was inspected visually. Not yet cross-checked against a Phase 5 marker-build tour.

## `.TX2` binary format (**verified** across all 1,476 entries, 0 anomalies)

16-byte header: `u16 width`, `u16 height`, `u16 pal_count` (`256`), `u8 log2_tex_w`, `u8 log2_tex_h`, `u16 color_mode`
(`0x0100` = 8bpp, `0x0010` = 4bpp, `0x0002` = 2-color), `u16 unk10` (`1`), `u16 unk12` (`0`), `u16 flags` (`0x0000` or
`0x0200`). Flag byte 15 bit 1 (`0x0200`): the palette is already in plain order. Without it the game reorders the palette
on load (it sets bit 0 of the byte in RAM once it has converted a picture). Followed by `256 * 4` = 1,024-byte RGBA palette (PS2 0..128 alpha: `255 if a >= 128 else a * 2`) and pixel data:

- **8bpp (`color_mode == 0x0100`, 1,461 entries):** linear 8bpp (`width * height` bytes), palette uses **PS2 CSM1 CLUT
  swizzle** (`(i & ~0x18) | ((i & 0x08) << 1) | ((i & 0x10) >> 1)`) only when flag bit 1 is clear.
- **4bpp (`color_mode == 0x0010`, 14 entries: `tex0078`, `tex5102..5105`, `tex6398..6399`):** linear 4bpp (low nibble first),
  16-color unswizzled `pal[0..15]`, **row stride aligned to 32 pixels (16 bytes)** (`stride_px = ((w + 31) // 32) * 32`),
  stored inside an 8bpp-sized buffer.
- **2-color (`color_mode == 0x0002`, 1 entry: `EMBEDBG.TX2`):** linear 8bpp using `pal[0..1]`.

## UI and menu textures to redraw (D5: all in scope)

| Texture(s) | Source | Size | Japanese / Kind |
|---|---|---|---|
| `bg5569` | `USRDIR/` | 192×800 | Title menu items (2 states: normal/fiery): 初めから, 続きから, シェアリング, 特典, オプション設定, 序章, シナリオ選択, 体験版, 特報ムービー, オーディオドラマ |
| `sys1` | `USRDIR/SYSTEM/` | 256×256 | In-game HUD atlas: 済 stamp (`Now Loading` / `ShortCut BOX` / button icons are Latin) |
| `sys2` | `start.dat` | 256×256 | Title/save/menu sprite atlas: 初めから, 続きから, ゲームシェアリング, 結論, オプション設定, プレイデータのロード, プレイデータのセーブ, システムデータのセーブ |
| `bg5557` | `USRDIR/` | 480×272 | Key config screen: キーコンフィグ設定, 決定, キャンセル, 初期化 |
| `bg5558` | `USRDIR/` | 480×272 | Scenario select screen: 総合既読率, プレイするシナリオを選択して下さい, 最高評価, 既読率, メインメニュー |
| `bg5560` | `USRDIR/` | 480×272 | Options screen: オプション設定, サウンド, BGM/SEボリューム, 高速スキップ, 未読を含む/未読は含まない, キーコンフィグ, 決定, キャンセル, 初期化 |
| `bg5564` | `USRDIR/` | 480×272 | Audio drama menu background: 選択, 再生, 戻る |
| `ofbg0` | `start.dat` | 480×272 | Database screen: F.O.A.F. ファイル データベース, 取得率, 戻る, 詳細 |
| `selecter0..7` | `start.dat` | 320×64 | 8 chapter select plates (第零話 チェーンメール .. 退魔師 犬童蘭子) |
| `selecterc` | `start.dat` | 256×256 | Rank & status sprites: 未読, S/A/B/C/D/ー クラス |
| `trtx` | `USRDIR/` | 272×480 | Audio drama 6 Nights title banners + readings (`『笑顔の男』` .. `『肉』`) |
| `trplay` | `USRDIR/` | 480×110 | Audio drama player overlay: 再生中, × 停止 |
| `oftx0001..0200` | `USRDIR/` | 480×76 | 200 F.O.A.F. Database term banners + kana readings in 【】 (`oftx0000` is blank divider) |
| `tex0007` | `tp*.dat` | 256×256 | Courage meter numeral sprites: 零 一 二 三 四 五 六 七 (`Courage Meter` is Latin) |
| `tex0008` | `tp*.dat` | 256×256 | Result screen: 総合評価, S/A/B/C/D/ー クラス |
| `tex0010..0017` | `tp*.dat` | 320×64 | 8 chapter-end banners (`第零話 チェーンメール 完` .. `退魔師 犬童蘭子 完`) |
| `tex0033..0034` | `tp*.dat` | 128×128 | Logic verdict seals: 可 / 否 |
| `tex0035`, `tex0079` | `tp*.dat` | 64×64, 192×48 | Logic UI: キーワード一覧 button; 推理ロジック (`Inference Logic`) header |
| `tex5100..5802` (case headers) | `tp*.dat` | various | Case-file strips (`警視庁非公認事件記録 ...`, chapter titles, `被験者 ...`); note `tex5100`/`tex5101` have 2 versions (`_v0`/`_v1`) |
| `tex5102..5105` | `tp*.dat` | 304×48 (4bpp) | 4bpp banners (e.g. `tex5102`: `犯人は誰だ！？ 常夏刑事より`; check in Phase 5 whether live or unused) |
| `tex5107..5109`, `5302..5306`, `5402..5410`, `5503..5511`, `5602`, `5703..5710`, `5803..5812` | `tp*.dat` | 304×48 | ~45 logic diagram topic headings (`告発の真偽`, `紙切れの処置`, `犯人像推理`, etc.) |
| `tex5900..5915`, `tex5918..5921` | `tp*.dat` | various | Kuji-in brush kanji (`臨兵闘者皆陳列在前`), `退魔師 犬童蘭子` brush cards, haiku strips (`石の雪や...` / `松尾芭蕉`) |
| `tex6100..6810` (cards & chips) | `tp*.dat` | 144×192, 96×192, 96-240×48 | ~82 logic character cards with Japanese name plates (incl. Unknown silhouettes) + 12 keyword chips (`チェーンメール`, `コックリさん`, `血の儀式`, `動機`, `狐塚`, `柘榴の実`, `目撃`, `ホルマリン漬けの女生徒の噂`, `名前の無い駅`, `ポルターガイスト`, `忌み名`; `tex6619` `F.O.A.F.` is Latin) |

## Scene art with readable Japanese text (in scope under D5)

| Texture(s) | Source | What |
|---|---|---|
| `tex3113`, `tex4109`, `tex4114` | `tp*.dat` | Chain mail body, handwritten chain letter, flip-phone chain-mail CG |
| `tex3313`, `bg1328`, `bg1329` | `tp*.dat`, `USRDIR/` | Kokkuri-san board (kana grid is plot-relevant; follow DS approach in Phase 6) |
| `tex3511`, `tex4439` | `tp*.dat` | Newspaper articles/headlines |
| `tex4121` | `tp*.dat` | Bloody horror text overlay `お前だ!!` |
| `tex4303..4304`, `tex4905` | `tp*.dat` | Charm/ofuda papers (`犬`, `狐神子哀願`) |
| `tex4416`, `tex4422`, `tex4438`, `tex4505`, `tex4612`, `tex4710..4712`, `tex4797..4798` | `tp*.dat` | Clinic sign (`産婦人科 グラナダ マタニティクリニック`), hospital leg cast (`骨折`), handwritten note, school floorplan, stone inscription, case file covers (`警視庁非公認事件記録 被験者 霧崎水明`), sketch note, class emergency contact list (`2年2組` + mothers' names) |
| `tex4801..4802`, `tex4808..4809` | `tp*.dat` | `手術中` lamp (normal & bloody), blood graffiti, `都市伝説` book cover |
| `bg0901`, `bg1005`, `bg1310..1313`, `bg1320`, `bg1343`, `bg1500..1501`, `bg1702`, `bg1712`, `bg4312` | `USRDIR/` | Hospital (`須未乃大学付属病院`), school gate, bus stop, funeral, door signs |
| `bg1304..1305`, `bg1332..1333`, `bg1711`, `bg1806` | `USRDIR/` | Library shelf (`歴史`), university gate (`須未乃大学`), park board (`子どもの森`), corridor (`2病棟`) |
| `bg3410..3415`, `bg3418`, `bg3421..3423` | `USRDIR/` | Brush kanji (`殺ス`, `鬼`, `呪ウ`), photo/card, calligraphy, handwritten letter, form |

## Logos, PS2 leftovers, and no-text assets (leave as-is unless ruled otherwise)

- **Game title logo (keep Japanese under D5 — no official English logo exists):** `bg5567` (320×192 title screen logo),
  `PSP_GAME/ICON0.PNG` (144×80 XMB icon), and 4 of the 5 embedded savedata PNGs in `BOOT.BIN` (`0x6ba40` `SYSTEM`,
  `0x71e30` `PLAY`, `0x9d790` mono logo, `0x9fa90` mono `PLAY`). `PSP_GAME/PIC1.PNG` and `BOOT.BIN` `0x79040` are pure
  artwork with no text.
- **PS2 leftovers (check usage in Phase 5):** `bg0011` (`L1/L2/R1/R2` PS2 HUD), `bg0012` (`コンバート` PS2 menu).
- **Latin-only / no text:** `bg5561` (`GAME OVER`), `bg5568` (`© 2004, 2005 NIPPON ICHI SOFTWARE, INC.`), `tex0005`
  (`Self-question`), `tex0006` (`F.O.A.F. File`), `tex0028..0029` (`Unknown`), `tex5000` (`Friend Of A Friend`), `tex6619`
  (`F. O. A. F.`), `tex6507..6508`, all `tex2xxx` character portraits, all logic board connector lines (`tex6151..6830`),
  `wbg0..2`, `wfm0..2`, `embedbg`, and `gim0001.pak` (7 RGBA32 particle sprites).

## Movies (`USRDIR/*.pmf`, all H.264 480×272 @ 29.97 fps)

All 4 movies contain Japanese text and require Phase 6–7 video redraw/subtitling (per `platform-psp.md` §Video,
in-place H.264 access-unit replacement without re-muxing, copying untouched GOPs):

| File | Duration | Size | Japanese content |
|---|---|---|---|
| `op01.pmf` | 150 s | 21.5 MB | **Boot fiction disclaimer** (`この物語はフィクションです…`, first ~5 s) + Japanese horror captions (`感染する恐怖`, etc.) |
| `hyarigami_ed01.pmf` | 320 s | 46.0 MB | Ending 1 + scrolling Japanese staff credits (`<<流行り神 PORTABLE スタッフ>>`, `<<流行り神 スタッフ>>`; D3: English) |
| `hyarigami_ed02.pmf` | 238 s | 34.2 MB | Ending 2 + scrolling Japanese staff credits (D3: English) |
| `tokuhou.pmf` | 74 s | 10.8 MB | Special trailer (`特報ムービー` under Extras): Japanese title cards (`赤い…`, `爪の跡`, `悪魔のほくろ`, etc.) |
