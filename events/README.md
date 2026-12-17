# 活动配置 v0.17

在 static-resources 仓库根目录用 Python 3.12 或更新版本构建活动配置页。生成文件包含页面逻辑、社员图鉴、曲库、封面、道具和表格下载，可以单独打开。

```sh
python -B scripts/events/build_editor.py
```

打开 `dist/event-editor.html`。开发时修改本目录的源文件，重新执行构建即可。浏览器按文件路径保存活动草稿，建议在同一路径更新页面。生成的 HTML 和本地资源缓存都放在 Git 忽略的 `dist/` 里。游戏发布包和正式活动排期不受影响。

## 从配置到核对

| 页面 | 行为 |
| --- | --- |
| 活动类型 | 选择 μ's 或 Aqours 及一种玩法。切换团体会更新社员和曲目的默认筛选，保留已选内容。 |
| 配置曲目 | 通过勾选添加、取消曲目，可按团体、属性、名称或编号查找。 |
| 配置奖励 | 在社员管理图鉴里预览并选择焦点卡。默认多人，活动卡筛选可取消。支持模板预览、手动编辑、从道具管理选择和分项 Excel / CSV 导入。 |
| 活动素材 | 填写活动名称。Banner 和首页背景各使用一张 1380 × 640 px PNG，可按指定画布裁切，另有游戏显示及纹理预览。 |
| 活动时间 | 活动开始 → 活动结束 → 活动奖励结算 → 活动页面关闭。 |
| 核对配置 | 预览前面五页并返回修改。通过检查后可以确认模拟部署。 |

可直接切换页签。底部翻页按钮显示前后页名称。右上角随时保存本机草稿，各配置页可单独重置。草稿与已确认的素材使用 IndexedDB，模板使用 localStorage。浏览器不会把草稿或模板写回仓库。通过 HTTP 托管时，可读取同源的 `/api/v1/items`，读取失败则保留本地目录。

### 选曲规则

- Token Collection 全期保留一首歌，由所选曲目派生 Easy、Normal、Hard、Expert、EX 随机和 Master。缺少谱面时在核对页提示。
- Score Match 可以选择第一、第二阶段，或改为统一阶段。日替曲仅进入 **Technical**。日替表的入口编号先对应到曲目，统一阶段不会丢弃原阶段。
- Medley Festival、Companion Match 和 Challenge Festival 共用整曲选择逻辑。Challenge Festival 暂不拆分轮数。
- Adventure Stroll 保留地点与谱面的分配。

## 日服奖励模板

「更改活动模板」先按玩法和焦点卡张数查找，再选对应场景。模板显示原文链接、期次、日期和档数。每个门槛或名次区间内可以有多条奖励。累计 PT 按达到的所有档位试算，PT 排名按包含首尾的名次区间试算。两张表可独立修改和导入。保存模板后，在部署页点「预览并应用」，确认替换的类别和附加卡位后才会改动本期奖励。

按[萌娘百科日服活动列表](https://moegirl.icu/LoveLive%21_%E5%AD%A6%E5%9B%AD%E5%81%B6%E5%83%8F%E7%A5%AD%E6%B4%BB%E5%8A%A8%E5%88%97%E8%A1%A8)选取 33 个代表期次。表内数字为日服期次，空缺组合未提供预设。

| 玩法和源表 | 0 张 | 1 SR | 1 UR | 2 SR | 2 SR ＋ 转校生 SSR | 3 UR | 7 SR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [Token Collection](rewards/marathon.json) | 66 | 33 | 53 | 37 | 47 | 63 | 51 |
| [Score Match](rewards/score_match.json) | — | 24 | 45 | 30 | 36 | 52 | 43 |
| [Medley Festival](rewards/medley_festival.json) | 34 | 6 | 26 | 14 | 19 | 31 | — |
| [Companion Match](rewards/team_duty.json) | 28 | — | 17 | 2 | 10 | 26 | 16 |
| [Challenge Festival](rewards/challenge_festival.json) | — | 1 | 24 | 6 | 15 | 33 | 22 |
| [Adventure Stroll](rewards/adventure_stroll.json) | — | — | — | 2 | 9 | — | — |

- `s1` 至 `s7` 对应焦点卡的选择顺序。相同卡的多次发放只占一个卡位。单张场景两张表都发卡 1。双 SR 的累计和排名分别发卡 1、2。七张 SR 的累计发卡 1 至 5，排名发卡 6、7。三张 UR 两表均可发卡 1 至 3。
- `a1` 为神秘 SSR，`a2`、`a3` 为累计和排名复刻 SR，`a4`、`a5` 为累计和排名转校生 SSR。五种附加卡位都不计入焦点卡张数。
- 四人 SR 只在「＋ 自定义 → 新建四人 SR」中提供示例，累计发卡 1、2，排名发卡 3、4。
- `pt` 每行依次为门槛、奖励、数量。`rank` 每行依次为起始名次、截止名次、奖励、数量。道具用 `general:编号` 和 `recovery:编号` 区分。数字奖品引用 [prizes.json](rewards/prizes.json) 中从零开始的位置，为保持草稿兼容，请只在末尾追加。仅按名称预览的剧情、支援卡等在正式发放前需绑定实际资源。

## 数据与头像

- 构建时读取 `songs/tracks`、`songs/global/rotations.json`、`previews/manifest.json` 和 `items`。曲目需启用、未归档且有启用的入口。道具按种类和编号定位。
- [社员目录](members/catalog-59.4.json) 取自 NPPS4 管理前端的 `src/members/catalog-59.4.json`。更新时同步该版本的目录并重新构建。图鉴与核对页使用同一张卡对应的头像路径。
- 默认按卡片路径从 [LLSIF 查卡器](https://card.ganbaru.by/) 读取头像和立绘。若已有本地头像缓存，可在构建时加 `--icons path/to/card-icons-59.4.json`。该 JSON 的键为目录中的每个 `card.icon`，值为对应图片的 Base64 data URL。可再加 `--art path/to/art.json` 嵌入补充预览图。没有缓存的立绘仍需联网。

## 验证

```sh
python -B -m unittest discover -s tests -p test_event_editor.py
node tests/check_event_editor.cjs dist/event-editor.html
```

第一条会构建一个临时页面。环境有 Node.js 时，还会自动执行第二条所用的匹配、应用、选曲和兼容性检查。
