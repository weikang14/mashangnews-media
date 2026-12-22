# 马上知 MaShang News · 素材仓库

马上知用的公开素材仓库：Claude 把做好的图卡和快拍图推到这里，再由这个仓库的 GitHub 发布任务用自己的 Meta App（MASHANGNEWS）发到 Facebook 和 Instagram（2026-12-11 起取代 Buffer）。仓库必须保持**公开**，Instagram 才抓得到文件。

## 现行发布做法（2026-12-22 起）

1. **不开 AI 标签（FB 和 IG 都不开）**：发布清单写 `"ai": false`，浏览器发帖也不开，不再去 FB 网页补开。
2. **不用 VoiceStudio**：不做克隆声音旁白。
3. **IG 不点赞、不 Repost**：发出后不用浏览器去点赞或转发（之前会触发 IG 真人验证）。
4. **FB 主页图文试行用浏览器发**：在主页「创建帖子」窗口上传图卡、贴全文，发布前在同一个窗口里点「分享到小组」选小组（每篇最多 9 个：规则文档里「可以发」的，加上列表里其他能发的；暂停或不发的小组照旧跳过；暂时不限每个小组的篇数），「分享到快拍」选「始终将帖子分享到快拍」（设一次以后自动分享，每次只确认这一行不是「关」），AI 标签和速推保持关，然后按「发布」。不是发布后再去分享那篇帖子。浏览器发不了才用这里的 API 发 FB 图文和 FB 快拍。每轮照样读出共花多少 token 和美元。
5. **不发 Reels**：FB 和 IG 都不发 Reels。IG 快拍用图卡做的 `story.jpg`（API 发）；FB 快拍在创建帖子窗口里用「分享到快拍」一起发。
6. **选新闻**：本地和国际/邻国新闻都发，优先政治、民生、科技、娱乐这类高流量新闻；不再因为 3R 或涉及未成年人而不选，但文案保持中立、不带风向，涉及未成年人的不写名字、不用能认出孩子的照片。
7. **图卡一律用高清图**：照片短边至少 1080 px，用原图做图卡；图卡存 JPEG 品质 95。照片要能吸引人，**优先用人物**：先找新闻里当事人、发言人、官员、明星的清楚照片；找不到合适的人物照才用**符合新闻场景**的照片（关卡、VEP 新闻用关卡照；空袭、战争新闻用公开的新闻或战争照片，不用当地建筑，免得像旅游帖），再不行用图库示意图，自己画的图最后才用（并写进回报）。不用模糊的背景图。涉及未成年人的不放认得出孩子的照片。

IG 图文和 IG 快拍仍由这里的发布任务发。完整规则在 Claude Docs《马上知 发布规则》和 mashang-news-api 技能里。

## 文件夹

| 文件夹 | 放什么 |
|---|---|
| `posts/日期/` | 每一轮做好的图卡和快拍图（2026-12-22 起不做 Reels）。发出后 3 天就可以清掉 |
| `music/warm/` | 温和的纯音乐，例如钢琴、木吉他，一般新闻用（Reels 暂停期间不用） |
| `music/calm/` | 低沉安静的纯音乐，用于水灾、意外等沉重题材（Reels 暂停期间不用） |
| `fetch/`、`photos/日期-批次/` | 新闻照片自动下载（见下方） |
| `publish/`、`published/` | 直接发到 FB 和 IG（见下方） |
| `tools/` | Claude 用的小工具（见下方） |
| `test/` | 测试文件 |

## 新闻照片自动下载

Claude 的云端工作区连不上新闻网站，但可以推送到这个仓库。所以改由 GitHub Actions 代为下载：

1. Claude 执行 `python3 tools/fetch_photos.py 批次名 名称=图片网址 …`，把下载请求写进 `fetch/批次名.txt` 并推送。
2. 推送会自动触发 `.github/workflows/fetch-photos.yml`：GitHub 的机器下载照片，转成 JPEG（长边最多 2400 px，品质 95），存到 `photos/批次名/`，每一张成功或失败写在 `result.json`。
   - 图卡一律用高清图（2026-12-22 起）：图片网址尽量用原图（去掉网址里的缩图尺寸），下载后短边不到 1080 px 就换来源，不把小图硬放大。
3. 工作区每 10 秒拉一次，看到 `result.json` 就拿到照片了，通常 20–40 秒。

这个仓库是公开的，GitHub Actions 不收费。

## 直接发到 FB 和 IG（自己的 Meta App）

不经过 Buffer，帖子上就不会显示「Buffer」。做法跟照片下载一样：

1. Claude 执行 `python3 tools/publish.py 批次名 job.json`，把要发的贴文写进 `publish/批次名.json` 并推送。
2. 推送会触发 `.github/workflows/publish.yml`：GitHub 的机器用仓库密钥 `META_PAGE_TOKEN` 调用 Meta Graph API 发布，结果写进 `published/批次名.json`。
3. 已经发成功的项目，同一个批次再跑也不会重发。
4. Instagram 发图文时常回错误 2207051「限制特定活动」（Meta 判为可能是垃圾内容），但帖子多半其实已经发出，有时要一两分钟后才出现。发布程序报错后会每 30 秒查一次、最多查 3 分钟（看容器状态和最近帖子的第一行文案），已经发出就记为成功并附注，不会重发；3 分钟后还没出现才记为失败。
5. 同一批里 IG 图文和 IG Reels 一律先发，FB 的同款帖子后发（2026-12-13 起）。以前 IG 图文都排在同款 FB 图文后面几秒，每篇都回 2207051；IG Reels 一直先发，从没出错。

清单格式（每一项一个帖子，`target` 是 `fb` 或 `ig`，`type` 是 `post`、`story` 或 `reel`）。2026-12-22 起的每篇清单（不发 Reels、不开 AI 标签、FB 图文由浏览器发）：

```json
{"ai": false, "items": [
  {"name": "短名-ig-post",  "target": "ig", "type": "post",  "file": "posts/日期/短名/card.jpg",  "text": "全文"},
  {"name": "短名-ig-story", "target": "ig", "type": "story", "file": "posts/日期/短名/story.jpg"}
]}
```

浏览器发不了 FB 图文时，加 `{"name": "短名-fb-post", "target": "fb", "type": "post", "file": "posts/日期/短名/card.jpg", "text": "全文"}` 和 `{"name": "短名-fb-story", "target": "fb", "type": "story", "file": "posts/日期/短名/story.jpg"}` 两项，用同一个批次名重跑；只是「分享到快拍」打不开、或发出后没看到这篇的快拍时，只补 fb-story。发布程序仍支持 `reel`（`{"type": "reel", "file": ".../reel.mp4", "text": "文案", "thumb_offset_ms": 4800}`），用户说恢复 Reels 时再用。

图卡一周对比（2026-12-19 起）：2026-12-21 已停用，每篇都用旧版 v4 图卡，不用再加 `"card"` 字段（发布程序本来就不读它）。

API 快拍的 `file` 2026-12-22 起一律用 `story.jpg`（图卡做的 1080×1920 快拍图）。发布程序也支持 `reel.mp4` 视频快拍（IG 用 `video_url`，FB 走 `video_stories`），Reels 暂停期间不用。

`"ai"` 控制 IG 图文、IG 快拍、IG Reels 和 FB Reels 的 AI 标签：2026-12-22 起写 `false`（不开）。FB 图文的 API 本来就没有这个选项，也不再去网页补开。

**Meta App 设置（已完成，留作记录）**：App「MASHANGNEWS」，两个用例「管理公共主页的所有事务」「管理 Instagram 上的消息和内容」，已切到正式模式（开发模式发的帖只有自己看得到）。Token 要重拿时：Graph API Explorer 选这个 App → 勾 `pages_show_list`、`pages_read_engagement`、`pages_manage_posts`、`instagram_basic`、`instagram_content_publish`、`business_management` → Generate → Access Token 调试工具「Extend Access Token」→ 用延长后的 Token 查 `<主页ID>?fields=name,access_token`，得到永不过期的主页 Token → 存进 `META_PAGE_TOKEN`。

`META_PAGE_TOKEN` 是主页的永久 Page Token，只放在仓库 Settings → Secrets and variables → Actions，不要贴进聊天或任何文件。
测试 Token：`python3 tools/publish.py check-日期 --check`（不发任何东西）。

`PRIVACY.md` 是 Meta App 上线时要填的隐私政策网址。

## 工具

| 工具 | 用途 |
|---|---|
| `tools/fetch_photos.py` | 请 GitHub 代为下载新闻照片（工作区用） |
| `tools/fetch_worker.py` | GitHub Actions 里实际下载照片的程序 |
| `tools/mix_music.py` | 把 `music/` 里的背景音乐混进无声的 Reels（Reels 暂停期间不用） |
| `tools/voiceover.py` | Reels 旁白后期（2026-12-22 起不用 VoiceStudio，不再使用） |
| `tools/publish.py` | 请 GitHub 代为发布到 FB 主页和 IG（工作区用） |
| `tools/publish_worker.py` | GitHub Actions 里实际调用 Meta API 的程序 |
| `tools/story_image.py` | 把图卡做成 1080×1920 的快拍图（模糊照片当背景，JPEG 品质 95）；2026-12-22 起 IG 和 FB 快拍都用它 |
| `tools/card_v5.py` | 数字主导的新版图卡（1080×1350），2026-12-21 起停用，只留作记录 |

测试：`python3 -m pytest -q tools/`

## 背景音乐

2026-12-22 起不发 Reels，下面的音乐暂时用不到；用户说恢复 Reels 时照这里做。

- **来源**：用 **Meta Sound Collection**（Meta 官方的免费音乐库）。里面的曲子可以免费用在 Facebook 和 Instagram 的视频里，商业用途也可以，不容易被判版权。
- **不要用**：
  - Instagram 或 Facebook App 里的流行歌；
  - YouTube 音频库：一般只授权在 YouTube 上使用；
  - 来源不明的「免版权音乐」。
- **怎么选**：纯音乐、没有人声歌词，温馨轻柔，不要新闻感的配乐。
- **数量**：`warm` 放 3–5 首、`calm` 放 2–3 首。每首 30 秒以上较好，太短的会自动循环播放。
- **格式和档名**：mp3、m4a 或 mp4 都可以。档名用英文和数字，例如 `warm-piano-01.mp3`。
- **上传方法**：在 GitHub 网页打开 `music/warm` 或 `music/calm` 文件夹，按 Add file → Upload files 上传。
