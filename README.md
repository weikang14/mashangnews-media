# 马上知 MaShang News · 素材仓库

马上知用的公开素材仓库：Claude 把做好的图卡和 Reels 推到这里，再由这个仓库的 GitHub 发布任务用自己的 Meta App（MASHANGNEWS）发到 Facebook 和 Instagram（2026-12-11 起取代 Buffer）。仓库必须保持**公开**，Instagram 才抓得到文件。

## 文件夹

| 文件夹 | 放什么 |
|---|---|
| `posts/日期/` | 每一轮做好的图卡、快拍图、Reels。发出后 3 天就可以清掉 |
| `music/warm/` | 温和的纯音乐，例如钢琴、木吉他，一般新闻用 |
| `music/calm/` | 低沉安静的纯音乐，用于水灾、意外等沉重题材 |
| `fetch/`、`photos/日期-批次/` | 新闻照片自动下载（见下方） |
| `publish/`、`published/` | 直接发到 FB 和 IG（见下方） |
| `tools/` | Claude 用的小工具（见下方） |
| `test/` | 测试文件 |

## 新闻照片自动下载

Claude 的云端工作区连不上新闻网站，但可以推送到这个仓库。所以改由 GitHub Actions 代为下载：

1. Claude 执行 `python3 tools/fetch_photos.py 批次名 名称=图片网址 …`，把下载请求写进 `fetch/批次名.txt` 并推送。
2. 推送会自动触发 `.github/workflows/fetch-photos.yml`：GitHub 的机器下载照片，转成 JPEG（长边最多 2400 px），存到 `photos/批次名/`，每一张成功或失败写在 `result.json`。
3. 工作区每 10 秒拉一次，看到 `result.json` 就拿到照片了，通常 20–40 秒。

这个仓库是公开的，GitHub Actions 不收费。

## 直接发到 FB 和 IG（自己的 Meta App）

不经过 Buffer，帖子上就不会显示「Buffer」。做法跟照片下载一样：

1. Claude 执行 `python3 tools/publish.py 批次名 job.json`，把要发的贴文写进 `publish/批次名.json` 并推送。
2. 推送会触发 `.github/workflows/publish.yml`：GitHub 的机器用仓库密钥 `META_PAGE_TOKEN` 调用 Meta Graph API 发布，结果写进 `published/批次名.json`。
3. 已经发成功的项目，同一个批次再跑也不会重发。
4. Instagram 发图文时常回错误 2207051「限制特定活动」（Meta 判为可能是垃圾内容），但帖子多半其实已经发出，有时要一两分钟后才出现。发布程序报错后会每 30 秒查一次、最多查 3 分钟（看容器状态和最近帖子的第一行文案），已经发出就记为成功并附注，不会重发；3 分钟后还没出现才记为失败。
5. 同一批里 IG 图文和 IG Reels 一律先发，FB 的同款帖子后发（2026-12-13 起）。以前 IG 图文都排在同款 FB 图文后面几秒，每篇都回 2207051；IG Reels 一直先发，从没出错。

清单格式（每一项一个帖子，`target` 是 `fb` 或 `ig`，`type` 是 `post`、`story` 或 `reel`）：

```json
{"ai": true, "items": [
  {"name": "短名-fb-post",  "target": "fb", "type": "post",  "file": "posts/日期/短名/card.jpg",  "text": "全文"},
  {"name": "短名-ig-post",  "target": "ig", "type": "post",  "file": "posts/日期/短名/card.jpg",  "text": "全文"},
  {"name": "短名-ig-story", "target": "ig", "type": "story", "file": "posts/日期/短名/story.jpg"},
  {"name": "短名-ig-reel",  "target": "ig", "type": "reel",  "file": "posts/日期/短名/reel.mp4", "text": "文案", "thumb_offset_ms": 4800},
  {"name": "短名-fb-reel",  "target": "fb", "type": "reel",  "file": "posts/日期/短名/reel.mp4", "text": "文案"},
  {"name": "短名-fb-story", "target": "fb", "type": "story", "file": "posts/日期/短名/story.jpg"}
]}
```

图卡一周对比（2026-12-19 起 7 天）：FB 和 IG 图文项目加一个 `"card": "new"` 或 `"card": "old"`，记下这篇用新版还是旧版图卡，发布程序不读这个字段，只供一周后对比。

快拍的 `file` 可以是 `story.jpg`（照片快拍），也可以直接用 `reel.mp4`（视频快拍，会播放、有声音）：IG 用 `video_url` 发，FB 走主页的 `video_stories` 接口。以前快拍一律当照片发，IG 的 mp4 快拍只剩一张静止图，FB 则回错误 1366046（2026-12-17 起改好）。

`"ai": true` 会给 IG 图文、IG 快拍、IG Reels 和 FB Reels 打开 AI 标签。FB 图文的 API 没有这个选项，要在 FB 网页上编辑帖子补开。

**Meta App 设置（已完成，留作记录）**：App「MASHANGNEWS」，两个用例「管理公共主页的所有事务」「管理 Instagram 上的消息和内容」，已切到正式模式（开发模式发的帖只有自己看得到）。Token 要重拿时：Graph API Explorer 选这个 App → 勾 `pages_show_list`、`pages_read_engagement`、`pages_manage_posts`、`instagram_basic`、`instagram_content_publish`、`business_management` → Generate → Access Token 调试工具「Extend Access Token」→ 用延长后的 Token 查 `<主页ID>?fields=name,access_token`，得到永不过期的主页 Token → 存进 `META_PAGE_TOKEN`。

`META_PAGE_TOKEN` 是主页的永久 Page Token，只放在仓库 Settings → Secrets and variables → Actions，不要贴进聊天或任何文件。
测试 Token：`python3 tools/publish.py check-日期 --check`（不发任何东西）。

`PRIVACY.md` 是 Meta App 上线时要填的隐私政策网址。

## 工具

| 工具 | 用途 |
|---|---|
| `tools/fetch_photos.py` | 请 GitHub 代为下载新闻照片（工作区用） |
| `tools/fetch_worker.py` | GitHub Actions 里实际下载照片的程序 |
| `tools/mix_music.py` | 把 `music/` 里的背景音乐混进无声的 Reels |
| `tools/publish.py` | 请 GitHub 代为发布到 FB 主页和 IG（工作区用） |
| `tools/publish_worker.py` | GitHub Actions 里实际调用 Meta API 的程序 |
| `tools/story_image.py` | 把图卡做成 1080×1920 的快拍图（模糊照片当背景） |
| `tools/card_v5.py` | 数字主导的新版图卡（1080×1350），2026-12-19 起一周对比用；没有现场照片时 `story_image.py` 的照片参数可以直接用这张图卡 |

测试：`python3 -m pytest -q tools/`

## 背景音乐

- **来源**：用 **Meta Sound Collection**（Meta 官方的免费音乐库）。里面的曲子可以免费用在 Facebook 和 Instagram 的视频里，商业用途也可以，不容易被判版权。
- **不要用**：
  - Instagram 或 Facebook App 里的流行歌；
  - YouTube 音频库：一般只授权在 YouTube 上使用；
  - 来源不明的「免版权音乐」。
- **怎么选**：纯音乐、没有人声歌词，温馨轻柔，不要新闻感的配乐。
- **数量**：`warm` 放 3–5 首、`calm` 放 2–3 首。每首 30 秒以上较好，太短的会自动循环播放。
- **格式和档名**：mp3、m4a 或 mp4 都可以。档名用英文和数字，例如 `warm-piano-01.mp3`。
- **上传方法**：在 GitHub 网页打开 `music/warm` 或 `music/calm` 文件夹，按 Add file → Upload files 上传。
