# Afeng Cut

**Afeng Cut 是一款在本机运行的 16:9 口播剪辑工具。** 一段真人视频就能开始初剪。加上录屏、图片和字幕，观众就能一边听你讲，一边看操作。

> “讲设置时把录屏放大，我在左下角圆窗里。说到结论时切回全屏，原声和字幕别动。”

把这样的意见交给接入 [Afeng Cut Skill](skills/afeng-cut/SKILL.md) 的 Agent，它可以定位镜头、另存修改版，让你在同一帧切换修改前后的画面。

## 核心功能

| 功能 | 你可以怎么用 |
| --- | --- |
| **片段试剪** | 指定原片起止时间，只剪选中的一段。也可以先看分镜和剪点，再导出视频。 |
| **停顿与重录处理** | 缩短长停顿，两端留出气口。根据字幕列出相邻的重复句，默认保留，开启去重后才尝试删前一句。 |
| **真人与 B-roll** | 全屏讲观点，演示时切换到动态圆窗、左右分栏、内嵌或全幅画面。插入录屏、视频或图片时，继续播放口播原声。 |
| **讲解动画** | 用重点引文突出一句话，用步骤动画演示流程，用左右对比解释差异，用时间线展示剪点。 |
| **双语字幕** | 导入单语或中英双语 SRT，按保留片段重排时间，突出关键词。画面内显示字幕，同时导出独立 SRT。 |
| **逐帧批注与修改** | 在离线审阅页逐帧定位，按 **N** 写意见。可改一整镜，也可指定起止帧，只换这段画面，保留原声剪点和字幕时序。 |
| **同帧对照** | 先核对原声剪点、音轨和字幕是否一致，再生成对照页。按 **1**、**2** 切换构图，直接看哪版更合适。 |
| **频道风格复用** | 选择暖白、午夜蓝或自定义配色，加入动态字墙和自己的片尾。确认后可保存常用布局、全屏比例、镜头节奏和转场时长。 |

**自动化能做到哪一步？** 本地引擎按规则找停顿、对齐字幕、合成画面，无需云端密钥。可选的本地语音识别只生成单语初稿。哪次重录更自然、英文怎么译、录屏该配哪句话，可以让 Agent 协助判断，最后结合原声复核。

## 剪完能拿到什么

- **可播放的 MP4**　默认 720p，最高 1080p。画面为 16:9、30 fps、SDR，采用 H.264 视频和 48 kHz 双声道 AAC 音频。
- **离线审阅页**　按镜头跳转，逐帧看口型和字幕，导出带帧号和影片校验值的修改意见。
- **可复剪工程**　`project.json` 保存分镜和素材引用，`edit.csv` 记录原片与成片的时间对应关系。每次修改另存，原片和旧版都保留。
- **检查记录**　导出时完整解码，核对帧数和声画时长。`qa.json` 还列出响度、真峰值和疑似黑场或静帧的位置，配合实片抽帧图复看。

## 先看效果

这段 22 秒的原创静音动画含 7 条双语字幕。下图按播放顺序展示 6 个镜头。第 3 镜中，讲述者和时间线并排出现。试试让讲述者在这一镜占满画面。

![从全屏开场，到圆窗引文、分栏时间线、左右对比、步骤动画，再回到全屏](docs/showcase.jpg)

### 复制给 Agent 试一遍

使用能读写本地文件、运行终端命令的 Agent。内置示例无需提供个人素材。

```text
请使用 https://github.com/aaaaaaa-feng/afeng-cut
按根目录 AGENTS.md 的首次体验步骤，用内置示例剪出初版。
再把第 245 帧所在的分栏镜头改成全屏，保留音轨和字幕，给我同帧对照页。
```

打开 `compare.html`，按 **1** 看分栏，按 **2** 看全屏。两版只有第 6 至第 10 秒的构图不同。

### 换成自己的口播

只提供视频也可以先收紧停顿。需要图解或字幕时，可以把素材和剪辑要求一起交给 Agent。

> 先剪原片第 12 到 42 秒，保留我提问之后的停顿。讲操作时用我给的录屏，最后一句全屏说。用随片的中英字幕，先给我审阅页。

命令行按传入顺序使用本地辅助画面，不会自动搜索或下载素材。语音转写、剪辑和审阅都能在本机完成。选择 Agent 时，请先了解它处理素材的方式和权限。

[Agent 操作说明](AGENTS.md) · [剪辑 Skill](skills/afeng-cut/SKILL.md) · [工程与字幕格式](docs/project.md) · [添加新动画](CONTRIBUTING.md)

## 命令行上手

<details>
<summary><strong>安装、检查环境并生成示例</strong></summary>

需要 Python 3.9 或更高版本、FFmpeg、FFprobe 和中文字体。FFmpeg 需要支持 `libx264`、`aac`、`ebur128` 和 `-fps_mode`。可安装 Noto Sans CJK，或用 `AFENG_FONT` 指定字体文件。字体集合可用 `AFENG_FONT_INDEX` 指定序号。

在源码根目录执行。示例使用 macOS 或 Linux 的 shell，首次安装会按需获取 Python 依赖。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
afeng-cut doctor
mkdir -p "$HOME/AfengCut-demo" && cd "$HOME/AfengCut-demo"
afeng-cut demo --out demo-v01 --size 720
```

用浏览器打开 `demo-v01/review/review.html`。空格播放或暂停，左右方向键逐帧查看。按 **N** 记录意见，关页前导出 JSON。用 `afeng-cut notes demo-v01/review feedback.json` 核对意见与视频版本，把 `feedback.json` 换成下载的文件名。

```sh
afeng-cut revise demo-v01/project.json --at 245f --layout full --out demo-v02
afeng-cut check demo-v02/review
afeng-cut compare demo-v01/review demo-v02/review --at 245f --out compare.html
```

`--at 245f` 会改第 245 帧所在的整镜。只改第 7 秒到第 9 秒，可换成 `--at 00:07 --until 00:09`。每次输出请选择新路径。局部改画面仍会重新编码整段成片。

</details>

<details>
<summary><strong>用自己的素材初剪、加字幕、接片尾</strong></summary>

保持虚拟环境激活，切换到素材所在目录，把下面的示例文件名换成自己的文件名。辅助视频需要足够长，覆盖分配给它的镜头。

```sh
afeng-cut draft host.mp4 --range 00:12 00:42 --srt source.srt \
  --broll screen.mp4 --broll detail.png --theme ivory \
  --brand "我的频道" --focus 0.42 0.45 --out sample-v01
```

| 选项 | 用法 |
| --- | --- |
| `--range` | 按原片时码截取一段，省略即可剪整条。需要片尾时加 `--outro end.mp4`。 |
| `--srt` | 使用原片时码的 UTF-8 字幕，每条最多两行。中文在上、英文在下，每行可用 `**重点**` 强调一处。独立 SRT 会移除强调标记。 |
| `--model` | 没有字幕时，用 `--model ./model.bin --lang zh` 替代 `--srt`。需要本机 `whisper-cli` 和 GGML 模型。两项都省略时生成无字幕初剪。 |
| `--keep-pauses` | 保留所有停顿。要尝试删除相邻且文字相同的重说，加 `--remove-repeats`，再复听剪点。 |
| `--broll` | 可多次传入录屏、视频和图片。`--focus` 调整小窗里人脸的位置。 |
| `--plan-only` | 先生成工程和取舍记录，不编码。确认后用下面两条命令校验并导出。 |

```sh
afeng-cut validate sample-v01/project.json
afeng-cut render sample-v01/project.json --out review-v01 --size 1080
```

`--size` 支持 360、540、720 和 1080。导出后请复核剪点、字幕、口型和声音，特别留意故意重复或留白的句子。

</details>

<details>
<summary><strong>复用已确认的风格，单独导出循环背景</strong></summary>

先预览样片的风格参数。确认后另存，再将这份配置用于全片或下一条口播。

```sh
afeng-cut profile sample-v01/project.json
afeng-cut profile sample-v01/project.json --out private/look-v01.json --confirmed
afeng-cut draft host.mp4 --srt source.srt --profile private/look-v01.json --out cut-v01
afeng-cut wall --theme ivory --brand "我的频道" --seconds 12 --out wall-v01
```

使用内置主题时，可以保存主题名、全屏目标比例、镜头时长中位数、非全屏布局顺序和转场帧数。自定义主题请保留原配色文件。需要保留频道字样时另加 `--keep-brand`。全屏比例是构图参考，素材不足时优先保留讲述者。`wall` 单独生成无音轨的循环字墙。

</details>

## 集成与扩展

- **接入助手**　将源码里的 `skills/afeng-cut` 整个目录加载为本地技能，入口是 [SKILL.md](skills/afeng-cut/SKILL.md)。保留完整源码时，入口脚本能找到同仓库的引擎。单独复制技能时，先在调用脚本的 Python 环境中安装引擎。
- **增加画面**　从[海盐绿配色](examples/sea-glass.json)和[节奏动画示例](examples/extend.py)开始，按[扩展指南](CONTRIBUTING.md)注册自己的面板。可参考[内置示例工程](afeng_cut/showcase/project.json)组合不同镜头。
- **保留隐私**　原片、字幕、审阅意见和私人风格文件保存在源码目录之外。风格配置只在确认后写入，程序不会自动训练模型。

[MIT 许可](LICENSE) · [设计来源与第三方声明](NOTICE.md)
