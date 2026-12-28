# 为 Afeng Cut 增加一种画面

希望换颜色、增加新表达或修改初剪策略时，可以分别从三处入手。每次只改一个变量，比较时使用同一份原声和字幕。

## 先试可运行的组件

在安装好依赖的源码根目录执行。开发时可用可编辑安装，使 Python 及时读取源文件改动。

```sh
python -m pip install -e .
python examples/extend.py --out breath-v01 --size 540
afeng-cut check breath-v01
```

打开 `breath-v01/review.html`。圆窗的右上方会出现一段抽象波形，播放指针经过中间的短暂停顿再继续。它仅作节奏示意。对应的三个文件各管一件事。

1. [配色](examples/sea-glass.json)修改纸张、字墙、面板、主文字、次文字、强调色、底纹、完成状态、分隔线和全幅字幕高亮。颜色使用六位十六进制。`angle` 的单位是度，范围 −60 到 60。`speed` 是每秒平移的设计像素数，范围 0 到 100。单独生成字墙时用 `--seconds` 设定循环时长。
2. [分镜](examples/beat.json)声明要用的面板、内容、主题和时序。媒体路径相对这个文件。换一段文字或改镜头时优先调整这里。
3. [动画](examples/extend.py)用 `panels.register` 将名称、参数检查函数和绘制函数注册到当前进程。引擎只调已注册的组件。工程文件没有自动加载脚本的权限。其他进程要使用该示例，需要先执行同一注册步骤。

## 写自己的面板

函数签名为 `paint(data, theme, size, t, duration)`。`data` 是面板对象，`size` 是当前镜头留给面板的宽高。`t` 从这一镜的第 0 秒起算，`duration` 是持续秒数。每次返回与 `size` 完全一致的 Pillow RGB 图像。动画使用相对时间，可保持不同预览尺寸下的节奏一致。不要用系统时间、外部链接或随机数决定关键帧。

只有文字参数时，`panels.fields(("title", "caption"))` 可以检查名称、类型和长度。有数值、数组或其他约束时，定义自己的检查函数。遇到非法输入应尽早抛出清晰的错误。给全幅画面设计时记得为底部双语字幕留空。先验证起止帧，再实际渲染看中间状态。

要把组件作为内置项，请在 `afeng_cut/panels.py` 注册，增加测试，并在 Skill 的[面板示例](skills/afeng-cut/references/editing.md)中写明用法。自定义配色可直接传入 `--theme 文件路径`。风格提取只保存可移植的内置主题名称，独立主题随自己的工程保管。

## 剪辑策略与回归检查

`draft.py` 选择保留段和镜头，`plan.py` 校验输入，`direction.py` 修改分镜并记录风格。`stage.py` 合成画面，`media.py` 读写媒体，`export.py` 组织审阅与检查。每秒固定 30 帧，原声和画面必须从同一份保留段出发。`speech.py` 的本地转写为可选项。

```sh
python -m unittest discover -s tests -v
python -m afeng_cut demo --out regression-v01 --size 360
python -m afeng_cut check regression-v01/review
```

测试需要中文字体与 Pillow。媒体测试会用本地 FFmpeg 创建有声、带静音区间的合成测试信号，结束后清理临时目录。没有 FFmpeg 或 FFprobe 时媒体测试会跳过，提交前请确认没有跳过。运行本机可选的代码检查可使用 `ruff check afeng_cut examples tests skills/afeng-cut/scripts`。

变更需给出复现命令、测试环境、实际检查和待验处。涉及布局时附不含真人隐私的前后帧。涉及声音时比较剪点、原声保留范围、AAC 负载和字音。涉及对外来源时记录版本、出处与许可。请只提交代码、说明和自己有权开源的最小示例。保留 [MIT 声明](LICENSE) 与[来源说明](NOTICE.md)。
