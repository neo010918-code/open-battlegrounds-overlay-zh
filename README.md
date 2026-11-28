# Open Battlegrounds Overlay 中文版

一个在 macOS 上运行的《炉石传说》酒馆战棋浮窗。它从本机的 `Power.log` 读取可见局面，在招募阶段给出中文操作和运营建议。

A Simplified Chinese macOS fork of [Open Battlegrounds Overlay](https://github.com/Oliviu-nbx/open-battlegrounds-overlay), with a local recruiting adviser. The upstream Windows/Tk overlay and build scripts are also included.

![macOS 中文浮窗，模拟对局中推荐龙体系的核心牌](docs/screenshots/recruit-advice-zh.png)

*截图来自模拟对局。*

## 功能

- **操作顺序**。结合场上随从、手牌、商店、金币和血甲，在已识别的机制范围内比较购买、打出、出售、升本、刷新、冻结和部分法术或英雄技能。显示首选动作、可行后续和备选。
- **运营方向**。前期看过渡和经济，中期比较核心牌和转型成本，后期看配套和上限。残血时提高即时战力的权重。阵容路线注明适用版本和模式。
- **对手与战斗**。基于日志中最近见过的对手场面给出参考。战斗估算显示模拟覆盖范围。部分机制未覆盖时，面板会提示。站位建议只在双方场面可用且模拟覆盖足够时出现。
- **本地运行**。建议由规则评分和短步搜索生成。无需账号或模型 API 密钥。对局日志与战绩留在本机，卡牌元数据和插图可按需从公开卡牌资料库获取。

`0.2.0` 内置 37.0.3 单排路线。版本不匹配时自动回到通用运营建议。符合条件的本地统计文件可增加阵容占比、前四率和登顶率参考。初始发布包只含攻略，样本统计由本地导入。格式见[阵容数据说明](docs/meta-data.md)。

## 在 macOS 上从源码运行

安装 Apple Command Line Tools。下列命令使用其 Python 3.9+ 和系统 AppKit。

```bash
git clone https://github.com/neo010918-code/open-battlegrounds-overlay-zh.git
cd open-battlegrounds-overlay-zh
OPEN_BATTLEGROUNDS_PYTHON_RUNTIME=system zsh native_macos/build_native_overlay.sh
open dist/OpenBattlegroundsOverlay.app
```

若首次启动后助手仍在等日志，重开炉石并进入酒馆战棋模式。本地缓存、历史和设置存放在 `~/Library/Application Support/OpenBattlegroundsOverlay/`。菜单栏的「战棋」菜单可控制浮窗。

也可以用独立临时目录打开模拟对局，无需运行炉石。

```bash
open -n dist/OpenBattlegroundsOverlay.app --args --demo --data-dir "$(mktemp -d)"
```

在 macOS 上使用已有 Python 运行时生成 DMG，可运行 `zsh native_macos/create_dmg.sh`。本地产物使用自构建的应用，普通下载发布需另行完成签名和公证。Windows 构建见 [Windows README](windows/README.md)，中文版运营面板目前接入的是 macOS AppKit 界面。

## 开发与测试

```bash
python3 -m unittest discover -s tests -v
```

- `parser.py` 与 `native_feed.py` 读取本地日志、构建局面并向 AppKit 界面发送状态。
- `recruit_advisor.py` 与 `meta_strategy.py` 负责招募搜索、运营权重和版本阵容。
- `combat.py` 与 `insights.py` 负责战斗估算、站位比较和覆盖提示。
- `native_macos/` 包含 macOS 浮窗源码和打包脚本。

欢迎提交问题和改进。复现问题时优先提供模拟局面或脱敏的最小日志片段。安全问题的报告方式见 [SECURITY.md](SECURITY.md)。

## 许可证

项目基于 [Oliviu-nbx/open-battlegrounds-overlay](https://github.com/Oliviu-nbx/open-battlegrounds-overlay)，保留上游提交历史、版权声明和 [MIT 许可证](LICENSE)。项目由社区独立开发。《炉石传说》名称和游戏素材归其权利人所有。卡牌元数据来自 [HearthstoneJSON](https://hearthstonejson.com/) 等公开资料库，第三方素材适用各自条款。
