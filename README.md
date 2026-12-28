# Afeng Cut

**一段口播，先剪一小段看方向。说出哪里要改，下一版保留原声和字幕。**

Afeng Cut 是为 16:9 真人讲解设计的本地剪辑工具。给它一段口播、一份字幕和手头的演示画面，可以得到可修改的分镜、成片和离线审阅页。第一次试用不需要自己的素材。

![22 秒演示里的六个镜头，包含全屏、圆窗、左右分栏和示意动画](docs/showcase.jpg)

## 从这里开始

用 Python 3.9 或更高版本，准备可从命令行运行的 FFmpeg 和 FFprobe。FFmpeg 需要支持 `libx264`、`aac`、`ebur128` 和 `-fps_mode`。使用本机中文字体，建议安装 Noto Sans CJK。可用 `AFENG_FONT` 指定本地字体文件，字体集合的序号由 `AFENG_FONT_INDEX` 指定。

在解压后的源码根目录运行以下命令。示例使用 macOS 或 Linux 的 shell。首次安装会按需获取 Python 依赖，装好后剪辑和审阅可离线完成。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
afeng-cut doctor
afeng-cut demo --out demo-v01 --size 720
```

打开 `demo-v01/review/review.html`。这段 22 秒原创动画有 6 个镜头和 7 条双语字幕，音轨刻意静音。选择第 3 个镜头看分栏。按空格播放或暂停，用方向键逐帧定位，按 N 记下意见。点下载按钮保存意见，关页前记得导出。

想看看同一句话由讲述者全屏说出来的感觉？

```sh
afeng-cut revise demo-v01/project.json --at 245f --layout full --out demo-v02
afeng-cut check demo-v02/review
afeng-cut compare demo-v01/review demo-v02/review --at 245f --out compare.html
```

打开 `compare.html`，按 1 和 2 对照第 6 到第 10 秒。指定的第 245 帧在这一镜内，整镜会变成全屏。声音、字幕时间和原始工程保留。要把视觉变化限定在更短的区间，同时指定 `--at` 和 `--until`。每次用一个新输出目录。

## 换成你的素材

将工作目录切换到你自己的素材文件夹。下面的命令取原片第 12 秒到第 42 秒，收紧长停顿，依次使用授权录屏和图片。

```sh
afeng-cut draft host.mp4 --range 00:12 00:42 --srt source.srt \
  --broll screen.mp4 --broll detail.png --theme ivory \
  --brand "我的频道" --focus 0.42 0.45 --out sample-v01
```

- `--range` 取原片时间，去掉这个参数即可初剪全片。镜头内容按剪完后的时间记录。需要追加片尾时指定 `--outro end.mp4`。
- `--srt` 接收原片时码的 UTF-8 字幕，每条一到两行。中英双语把中文放在第一行、英文放在第二行。需要强调的词包在两对星号之间。导出 SRT 会移除强调标记。
- 没有字幕时，可用 `--model ./model.bin --lang zh` 代替 `--srt`。使用你本地的 `whisper-cli` 和 GGML 模型生成单语初稿，先核对专名、同音字与断句，再翻译。两者都省略时，保留原声并生成无字幕初剪。
- `--keep-pauses` 保留停顿。程序只把相邻且文字相同的重说列为候选。显式传入 `--remove-repeats` 才会尝试删掉前一句，复核时留意刻意重复。
- `--plan-only` 生成工程和取舍记录，适合先校读。确认之后运行 `afeng-cut render sample-v01/project.json --out review-v01 --size 1080`。渲染会重新编码整个输出。请预留空间并保留原片。

## 它怎么跟着你改

| 设计方向 | v0.1 可以做的事 |
| --- | --- |
| C · 私人剪辑导演 | 在支持 Skill 的助手里用自然语言调整镜头。将审阅意见定位到具体帧，确认后把可移植的构图和节奏另存为本机风格。 |
| B · 画面组件库 | 组合全屏真人、圆窗、分栏、内嵌演示、全幅辅助画面。支持暖白、午夜蓝、自定义配色和 Python 面板。 |
| A · 一句话初剪 | 用一次 `draft` 收停顿、对字幕、生成分镜和审阅包。能从同一份工程继续修订。 |

[Skill 入口](skills/afeng-cut/SKILL.md)随源码提供。把完整的 `skills/afeng-cut` 目录作为当前助手的本地技能加载，或将它链接到该助手的技能目录。保留完整源码时，入口脚本会找到同仓库的引擎。单独复制技能时，先在调用脚本的 Python 环境安装引擎。只需要命令行时，安装本地 wheel 即可。

语义判断、译文和镜头选择可由使用 Skill 的助手协助完成。命令行基于明确规则运行，不需要云端密钥。风格文件只在确认后保存，程序不自动训练模型。助手本身如何处理传给它的内容，取决于你选择的宿主和权限。

## 确认后一键复用

```sh
afeng-cut profile demo-v02/project.json
afeng-cut profile demo-v02/project.json --out private/look-v01.json --confirmed
afeng-cut draft host.mp4 --srt source.srt --profile private/look-v01.json --out cut-v01
```

默认只保存内置主题、全屏目标比例、镜头时长中位数、非全屏布局顺序和转场帧数。沿用自己的频道字样需另加 `--keep-brand`。保存的比例是构图参考，没有可用辅助画面时优先保留讲述者。请把原片、声纹、字幕、审阅意见、品牌和本机配置放在源码目录外。

## 深入使用

- [工程、字幕、审阅和故障排查](docs/project.md)
- [扩展配色和镜头组件，运行测试](CONTRIBUTING.md)
- [可运行的新面板示例](examples/extend.py) · [内置示例工程](afeng_cut/showcase/project.json)
- [MIT 许可](LICENSE) · [设计来源和第三方声明](NOTICE.md)

默认 720p，支持 360p、540p、720p 和 1080p，固定 16:9、30 fps、SDR。审阅页只读本地视频。导出会做全长解码和时长检查，并列出疑似黑帧、静帧和音频测量值。最后请逐句复听、看片，确认画面来源与实际含义。
