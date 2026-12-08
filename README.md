# 马上知 MaShang News · 素材仓库

马上知用的公开素材仓库：Claude 把做好的图卡和 Reels 推到这里，再把文件链接交给 Buffer 发到 Facebook 和 Instagram。仓库必须保持**公开**，Buffer 才抓得到文件。

## 文件夹

| 文件夹 | 放什么 |
|---|---|
| `posts/日期/` | 每一轮做好的图卡、快拍图、Reels。Buffer 抓过之后就可以清掉 |
| `music/warm/` | 温和的纯音乐，例如钢琴、木吉他，一般新闻用 |
| `music/calm/` | 低沉安静的纯音乐，用于水灾、意外等沉重题材 |
| `fetch/`、`photos/日期-批次/` | 新闻照片自动下载（见下方） |
| `tools/` | Claude 用的小工具（见下方） |
| `test/` | 测试文件 |

## 新闻照片自动下载

Claude 的云端工作区连不上新闻网站，但可以推送到这个仓库。所以改由 GitHub Actions 代为下载：

1. Claude 执行 `python3 tools/fetch_photos.py 批次名 名称=图片网址 …`，把下载请求写进 `fetch/批次名.txt` 并推送。
2. 推送会自动触发 `.github/workflows/fetch-photos.yml`：GitHub 的机器下载照片，转成 JPEG（长边最多 2400 px），存到 `photos/批次名/`，每一张成功或失败写在 `result.json`。
3. 工作区每 10 秒拉一次，看到 `result.json` 就拿到照片了，通常 20–40 秒。

这个仓库是公开的，GitHub Actions 不收费。

## 工具

| 工具 | 用途 |
|---|---|
| `tools/fetch_photos.py` | 请 GitHub 代为下载新闻照片（工作区用） |
| `tools/fetch_worker.py` | GitHub Actions 里实际下载照片的程序 |
| `tools/mix_music.py` | 把 `music/` 里的背景音乐混进无声的 Reels |
| `tools/story_image.py` | 把图卡做成 1080×1920 的快拍图（模糊照片当背景） |

测试：`python3 -m pytest -q tools/`

## 背景音乐

- **来源**：用 **Meta Sound Collection**（Meta 官方的免费音乐库）。里面的曲子可以免费用在 Facebook 和 Instagram 的视频里，商业用途也可以，不容易被判版权。
- **不要用**：
  - Instagram 或 Facebook App 里的流行歌；
  - YouTube 音频库：一般只授权在 YouTube 上使用；
  - 来源不明的「免版权音乐」。
- **怎么选**：纯音乐、没有人声歌词，温馨轻柔，不要新闻感的配乐。
- **数量**：`warm` 放 3–5 首、`calm` 放 2–3 首。每首 30 秒以上较好，太短的会自动循环播放。
- **格式和档名**：mp3 或 m4a 都可以。档名用英文和数字，例如 `warm-piano-01.mp3`。
- **上传方法**：在 GitHub 网页打开 `music/warm` 或 `music/calm` 文件夹，按 Add file → Upload files 上传。
