# KARDS 简化版

Python 实现的 KARDS 风格二战卡牌对战游戏（非官方粉丝作品；KARDS © 1939 Games）。

界面采用**混合架构**：主菜单 / 大厅 / 组卡 / 账号用 tkinter，**对战界面用 pygame**
（动画补间更流畅、支持图片卡面、为牌桌特效与音效留了接口）。启动即全屏，
F11 可切换窗口化。

> **📅 更新节奏声明**：本游戏**正常情况下只会在周六 / 周日更新**（北京时间，UTC+8）。

## 特性

- **262 张卡牌**：德/苏/英/美/日/意/波/法/澳新九阵营 + 芬兰，基于原版数据扩充
- **完整机制**：闪击、警卫、伏击、动员、奋战、亡计、收缴、召集、进军、装甲 1-3 级（原版重甲）、前线/支援阵线、行动费，
  以及原版关键词 **隐蔽 / 抑制 / 控制 / 情报X / 流亡 / 特殊词条**（棋盘上隐蔽单位按卡背显示、抑制带专属标记；
  原版关键词已全部实装，关键词说明窗支持实时搜索，对局中按 **F1** 随时可查）
- **智能 AI**：评分式决策——出牌按价值排序、攻击逐对评分选全局最优、能算斩杀并优先打总部、
  会权衡反击与伏击代价；与旧版 AI 的万局对抗胜率约 **67%~70%**（旧版保留为 `legacy` 策略基线）
- **货币系统**：金币 / 钻石两种货币，对局结算按胜负发放（胜 +100🪙+1💎 / 平 +50🪙 / 负 +30🪙），主菜单实时显示
- **组卡规则同原版**：卡组 39 张 + 总部卡，单卡上限按稀有度 —— 普通 4 / 稀有 3 /
  史诗 2 / 传说 1（对应 Standard / Limited / Special / Elite），盟国卡上限 20 张
- **两种对战**：人机练习（可自组卡组）+ 联机（服务器中转，支持匹配 / 邀请码 / 平局判定）
- **本机开服**：大厅里直接「建立服务器」，同一份 `KARDS.exe --server` 兼任服务器，无需命令行
- **账号与战绩**：服务器端账号（SQLite），本地账号首次登录联机时自动迁移并同步战绩
- **邮箱验证**：登录后在账号窗「📧 绑定邮箱」（QQ SMTP 验证码，10 分钟有效，
  错 5 次作废 / 60s 冷却），绑定后登录窗「忘记密码？」可用邮箱验证码重置密码。
  服务器管理员在与数据库同目录放 `kards_email.json`
  （`{"user":"xxx@qq.com","auth_code":"SMTP授权码"}`，或环境变量
  `KARDS_SMTP_USER` / `KARDS_SMTP_AUTH`）即可启用；不配置则邮箱功能提示未配置，
  其余不受影响
- **游客模式**：未登录自动以游客进入，可人机对战；触发联机时提示登录
- **每日签到**：7 天一轮、连续签到奖励递增（60 → 300 金，第 7 天额外 +10 钻），断签从第 1 天重来；
  主菜单「签到」（`N`）一键领取，今天可领时按钮带金色圆点
- **成就与对局记录**：19 个成就分四组（对战 / 联机 / 战役 / 日常），带进度条与金币 / 钻石奖励；
  主菜单「成就」（`B`）还能查看最近 30 场对局（模式、双方国家、总部比分、对手、时间）
- **卡组分享码**：组卡页「分享」一键生成 `KARDS1-…` 压缩码（约 140 字符）并自动复制到剪贴板；
  朋友在「导入卡组」里粘贴即可还原整套卡组（国家不同会自动切到对应国家的组卡页）
- **后台自动更新**：启动后静默检查到新版本即在后台下载、按 **SHA256** 校验完整性
  （校验值取自 Release 的 digest 或 `SHA256SUMS.txt`，对不上就换源重下），
  主菜单右上角显示进度，不弹窗打断；可随时取消，下载就绪后可选择「立即重启」
  或**退出游戏时自动安装**。手动「检查更新」点下载后关掉窗口，后台也会继续。
  **正常情况下只会在周六 / 周日发布新版本**（北京时间，UTC+8），检查更新窗口里也有这句提示
- **多语言界面**：简体中文 / English / 日本語（默认中文）
- **背景音乐**：主菜单 / 对战 / 结算三段场景曲自动切换，`♪` 一键开关、
  设置窗可调音量；**曲库自选**——每个场景从音乐文件夹里任意挑一首（也支持
  随机 / 静音），丢新歌进去立刻能扫到，不用重新打包；缺音频或没有声卡时
  静默降级，不影响对局

## 运行

**发行包（`KARDS.zip` 绿色版 / `KARDS_SimpleVersion-Setup.zip` 安装器）自带 Python 运行时，无需安装 Python**，
支持 **Windows 7 SP1 64 位 及更高版本**。Win7 发行包用 **Python 3.7.9** 构建，**不需要**装 KB2533623 等额外补丁
（Python 3.8 才依赖该补丁的 `LOAD_LIBRARY_SEARCH_*` 标志；若启动报
`ImportError: DLL load failed while importing pyexpat / _socket: 参数错误`，说明用的是旧的 1.8.2.2 包，
升级到 1.8.2.3 即可，或自行安装 KB2533623 / KB3063858）。
若提示缺少 `api-ms-win-crt-*.dll`，再装 UCRT 更新 KB2999226 或 VC++ 2015-2022 运行库。

源码运行需要 Python 3.11+、tkinter 与 **pygame**：

```bash
pip install -r requirements.txt
python KARDS.py
```

常用命令行开关：

```bash
python KARDS.py --server [--port 6000]   # 只跑服务器（大厅「建立服务器」用的就是这个）
python KARDS.py --smoke                  # 自检：引擎 AI 互打一整局（无窗口）
python KARDS.py --board-smoke            # 自检：pygame 棋盘跑若干帧 + 模拟操作
```

对战界面只有 pygame 一种（经典 tkinter 对战视图已移除，主菜单 / 大厅 /
组卡仍是 tkinter）。pygame 缺失或装坏时开局会明确报错提示安装，
不会再悄悄换一种界面。

## 卡面 / 音效 / 音乐资产（可选）

把图片丢进 `assets/` 就会自动使用，不改一行代码；缺失时程序化绘制兜底：

```
assets/cards/<卡牌名>.png     # 卡面（不含文件名后缀，如「虎式坦克.png」）
assets/hq/<国家>.png          # 总部图（如「德国.png」）
assets/sfx/<事件>.wav|ogg     # 音效：deploy / move / attack / win / lose
assets/music/                 # 背景音乐曲库：目录里的 .ogg/.wav/.mp3/.flac 全部可选
```

安装版会优先读 **exe 同级目录**下的 `assets/`，玩家自己的歌推荐放进
`%USERPROFILE%\AppData\Kards-Simple-Version\music\`（设置窗「打开音乐文件夹」
一键直达），**两者都会进曲库，自选目录同名曲子优先**。

背景音乐是**可选音乐包**：游戏本体不带曲库（4.3 GB 太重，也拖累更新），
想要背景音乐时在**设置 → 其它 →「可选音乐包」**里一键下载（分 3 卷、带
SHA256 校验、可取消续传），或自己到 [发布页](https://github.com/hello1-UI/Kards-simple-version/releases/tag/music-pack)
把 `music*.zip` 下载后放进数据目录，重启游戏自动解压。
在**设置 → 背景音乐**里给 菜单 / 对战 / 结算
三个场景各挑一首（或选「随机」/「不放音乐」），每行都有 ▶ 试听，选完即刻生效；
选择器里的**「用到全部场景」**可一键把同一首设给三个场景。
开关在**主菜单 ♪ 按钮 / 设置窗 / 对局暂停菜单**，音量与选曲偏好都存 `settings.json`。
给音乐文件改名也不会丢偏好：曲名会做归一化宽松匹配（大小写 / 后缀 / 括号 / 空格），
命中后自动把偏好改写成新文件名，不必每次重进游戏手动换歌。

⚠ `.m4a / .aac / .wma` 这些格式 pygame 解不了：跑 `py debug/convert_music.py`
（依赖 `imageio-ffmpeg`）可把音乐目录里的 m4a 批量转成 .ogg。

## 模块一览

| 文件 | 职责 |
|---|---|
| `KARDS.py` | 主程序：tkinter 主菜单/大厅/组卡/账号，命令行入口 |
| `kards_engine.py` | 纯规则引擎（卡池、回合、战斗、AI），不依赖任何 GUI |
| `kards_board.py` | pygame 对战棋盘（动画、卡面、音效），可脱离 Tk 单测 |
| `kards_theme.py` | **配色与字体清单的唯一真源**，两套渲染器共用 |
| `kards_i18n.py` | 三语文本与本地偏好（`settings.json`） |
| `kards_music.py` | 背景音乐：曲库扫描、分场景自选、场景切歌、缺资源静默降级 |
| `kards_musicpack.py` / `kards_musicdl.py` | 可选音乐包：本地 zip 自动解压 / 从发布页按需下载 |
| `kards_net.py` / `kards_server.py` | 联机客户端 / 中继服务器 |
| `kards_account.py` | 本地账号与游客会话 |
| `kards_update.py` | 自动更新（查询、下载、SHA256 校验、解压覆盖） |
| `kards_host.py` | 大厅里「一键开服」拉起服务器子进程 |
| `debug/` | 回归测试与打包/发版工具（非运行必需） |

## 宣传片

| 文件 | 内容 |
|---|---|
| `promo/KARDS_promo_3min.mp4` | 3 分钟完整版（1080p，v1.8.2.1 内容） |
| `promo/KARDS_promo.mp4` | 60 秒横屏短片 |
| `promo/KARDS_promo_vertical.mp4` | 60 秒竖屏版（1080×1920，9:16） |
| `promo/KARDS_update_<ver>.mp4` + `_cover.png` | 版本更新短片（18~22 秒）：1713 / 1714 / 1715 / 1716 / 1717 / 1800 / 1810 / 1811 / 1820 / 1821 |

全部视频纯本地渲染（PIL 逐帧 + 原创配乐），脚本：`debug/make_release_videos.py`（版本短片）、
`debug/make_promo_long.py`（3 分钟长片）、`debug/make_promo.py`（60 秒）、`debug/make_promo_vertical.py`（竖屏）。
每支片尾与游戏内更新窗口都带更新节奏声明。

## 测试

```bash
python debug/test_board.py       # pygame 对战界面（SDL dummy 驱动，无需窗口）
python debug/test_original.py    # 原版机制对齐
python debug/test_tactics.py     # 战术规则（射程、拦截、空袭）
python debug/test_server.py      # 联机服务器
python debug/test_update.py      # 自动更新（含 SHA256 校验，离线部分不联网）
python debug/test_i18n.py        # 三语文案完整性
```

其余回归脚本见 `debug/`（另有拖拽、账号迁移、开服、安装器等 20 余个）。
CI 会在 Windows 上跑其中的核心子集，见 `.github/workflows/ci.yml`。

> GUI 相关测试需要带 tkinter 的解释器，请用系统 Python 运行。
> 拿不准用哪个解释器时，`python debug/pyfind.py` 会列出本机候选。

## 许可

原创代码 MIT（见 `LICENSE`）。本项目是非官方粉丝作品，KARDS 的名称、
卡牌数据与美术归 1939 Games 所有 —— 详见 `NOTICE.md`。
