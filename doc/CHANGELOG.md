# 更新日志

中文 | [Français](CHANGELOG.fr.md)

本文件记录 MapChecker 各版本的主要变化，最新的在前。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。版本号即仓库中的 git tag。标有 **不兼容** 的变更需要修改用法、配置或扩展代码。

## [未发布]

### 新增

- **比较两次结果**（`compare_results.py`）：按 `key` 比较两次运行的 GeoJSON，得出新增、已修复和仍存在的问题。窗口与热力图窗口的界面相同：在窗口中从 `log.dir` 最近的运行里（或用 `…` 任意文件）选择之前和之后两份结果；地图上新增的问题为红色、已修复的为绿色、仍存在的为灰色；列表按状态和 code 分组，详情中显示仍存在问题前后的提示文字；两次运行的检查项或参数不同时给出提示。`--text` 输出文字报告，有新增问题时退出码为 1，可以用于 CI。见 [README](README.zh.md#比较两次结果-compare_resultspy)。
- **GeoJSON 输出**（`json.enabled`，默认 false，仓库配置中开启；命令行 `--[no-]json`）：问题同时写入日志旁的 `map_check_YYYYmmdd_HHMMSS.geojson`，供程序处理（比较地图版本、CI 中只拦新问题、统计、与 autoware_lanelet2_map_validator 等工具的结果合并），也可以在 JOSM / QGIS 中作为点图层打开。每个输出的问题一个点（位置与热力图相同，lon/lat 用与 masque 相同的局部拟合），属性有 code、级别、提示文字、按元素类型分的相关 id、局部坐标、p，以及在不同地图版本之间标识同一问题的 `key`（code + 排序后的 id）；FeatureCollection 的 `mapchecker` 成员记录本次运行（地图、`map_version`、检查项、参数、按 code 的统计）。见 [README](README.zh.md#geojson-输出-json)。
- **issue code**：每一类问题都有一个固定的 code `<检查项>.<问题>`，输出为 `[WARNING stopline.polyline] ...`，登记时带有级别、标题和说明。检查 1~3 的登记在新文件 [config/issue_codes.yaml](../config/issue_codes.yaml) 中（配置项 `issue_codes_file`），每个扩展的登记在它自己的 `ext/<名称>/config/issue_codes.yaml` 中（键只写问题名）：
  - `severity` 决定级别：改成 `error` / `warning` 即改变级别，改成 `off` 则不再报告这类问题（Summary 中给出未报告的条数）。
  - Summary 新增 `issues by code`：按 code 统计问题数。
  - `config/ignore.yaml` 可以用 code 作为键，只忽略这些 lanelet 上的这一类问题（如 `stopline.polyline: [52]`）。
  - 测试改为断言 code；新增 `tests/test_issue_codes.py`，逐个文件检查源码中用到的 code 与登记的 code 一一对应。
  - 训练数据（`train_model.py`）不受 `severity` 设置的影响。

  所有 code 及其输出条件见 [checkinglist.md](checkinglist.md)，用法见 [README](README.zh.md#issue-code-issue_codesyaml)。
- **扩展 `stopline`：检查 traffic_sign / road_marking 规则元素对停止线的引用**，要求与 autoware_lanelet2_map_validator 的 `regulatory_element_details_for_traffic_signs`、`road_markings` 一致：
  - traffic_sign：`refers` 为标志牌，`ref_line` 为停止线。停车标志没有 `ref_line` 时报 ERROR（Autoware 的 stop_line 模块在 `ref_line` 前停车，车辆不会在这里停）；停止线被放进 `refers` 时提示改 role。
  - road_marking：恰好一个 `refers`，且为 `type=stop_line`；不是时 Autoware 不把它当作停止线（如路口停止线）。
  - 在现有地图上发现：lanelet2_map 的 traffic_sign 51096 把停止线放进了 `refers`，没有 `ref_line`；lanelet2_map 2 个、buc 4 个 road_marking 引用的停止线是 `type=line_thin`。

  见 [ext/stopline/README.md](../ext/stopline/README.md#引用)。
- **扩展 `centerline`：Autoware 规划路径所用的中心线是否可用**。按 Autoware 的方式得到每条车辆 lanelet 的中心线：有显式中心线时用它，否则逐位复现 `generateFineCenterline`（与 `autoware_lanelet2_extension_python` 在 20 张地图和 5000 条随机 lanelet 上的结果相同，包括 NaN）。检查四类问题：
  - `centerline.fold`（ERROR）：用 planning_validator 的方法计算 relative angle，lanelet 内部或与后继的衔接处超过 `relative_angle`（2.0 rad）时报告。这种轨迹会让 planning_validator 报 `trajectory_validation_relative_angle` ERROR（"relative angle is too large"）。
  - `centerline.custom_end_offset`（WARNING）：显式中心线的首尾离 lanelet 首尾边缘超过 `max_end_offset`。
  - `centerline.invalid`（ERROR）：边界起点有重合点等原因，使 Autoware 生成的中心线含 NaN。
  - `centerline.zero_segment`（WARNING）：边界上重合的相邻点；在边界首尾时 lanelet2 无法把这条边界向左偏移（"Fail to expand lanelet"）。
  - 在现有地图上发现：BUC v28 的 lanelet 29292 被拆成 29292 和 42788，但仍用拆分前 45.9 m 的中心线，路径在 29292 → 42788 处折返 180°，车辆在红绿灯 39828 附近时 planning_validator 持续报 ERROR；lanelet 39430 的右边界起点有两个重合节点（42795、42328），中心线第一个点为 NaN。cern 的 lanelet 12088 也有同样的问题：中心线 55.1 m，lanelet 只有 15 m，在 12088 → 7888 处折返 171°。

  见 [ext/centerline/README.md](../ext/centerline/README.md)。

### 变更

- **热力图窗口的详情改为在最右侧单独一栏弹出**：选中问题、热点或 lanelet 时，详情在侧栏右边单独成一栏，占满窗口高度，长的日志行和多条问题不用再挤在列表下面；地图相应变窄，所选内容保持在视图内。清除选择（Esc、单击空白处）或点 ✕ 时收起，问题列表占满侧栏剩下的高度。比较窗口相同。
- **不兼容**：每个扩展都必须有 `config/issue_codes.yaml`，没有时不能运行。扩展的 `out.warn(text, ...)` / `out.error(text, ...)` 改为 `out.issue(name, text, ids=(), pos=None)`：`name` 为本扩展 `config/issue_codes.yaml` 中的问题名，级别由其 `severity` 决定，未登记时该扩展报 `ext.crashed`；返回输出的整行（没有输出时为 `None`）。新增 `out.total`（WARNING + ERROR）。`Printer.warn()` / `error()` 改为 `Printer.issue(category, code, ...)`，`Printer.is_ignored()` 多了 `code` 参数。见 [ext/README.md](../ext/README.md#oututilsprinterscopedprinter)。
- 输出行的前缀由 `[WARNING]` / `[ERROR]` / `[WARNING p=0.77]` 变为 `[WARNING code]` / `[ERROR code]` / `[WARNING code p=0.77]`。
- `utils.validate_autoware_map.Result` 的 `load` 和 `traffic_light` 中每条问题带上 code：`[(code, 信息)]` / `[(code, 信息, lanelet ids)]`。
- 扩展的 `out.ignored` 改为按问题计数（原来按被忽略的 id 计数，一条问题涉及多个被忽略的 id 时会多计）。
- 每次运行的所有输出文件（日志、热力图、masque、扩展生成的文件如 altitude 趋势图）改为放在 `log.dir` 下新建的目录 `map_check_YYYYmmdd_HHMMSS/` 中，文件名不变（如 `logs/map_check_20261106_141000/map_check_20261106_141000.log`）；同一秒内启动的多次运行加后缀 `_2`、`_3`…，不再互相覆盖。`ctx.output_prefix` 相应地指向该目录中的文件。

### 修复

- 扩展 `stopline`：被 road_marking 以 `refers` 引用的停止线以前被列为 "not referenced by any regulatory element"，问题行中也不显示引用它的 lanelet（lanelet2_map 中 21 条里有 20 条是这种情况）。现在算作被引用。
- 末尾的忽略列表报告中，被忽略的 id 是规则元素、且确实屏蔽了问题时（如 stopline / trafficlight 的规则元素 id），显示为 `reg_elem <id> ... N issue(s) suppressed`，不再误报为 `not found in map`。

## [3.3.0] - 2026-11-04

### 新增

- **减速 masque**（`masque.enabled`，默认 false，命令行 `--[no-]masque`）：热力图开启时，把 Hotspots 中的每个区域写成一块 `detection_area`（包含问题点的最小矩形，四周加宽 `margin`），输出到日志目录的 `<日志名>_masque.osm`，格式与 `masque_lanelet2.osm` 相同（`subtype`、`area=yes`、`height`、`slow_down_speed`，节点带 lat/lon、`local_x` / `local_y`、`ele`）。见 [README](README.zh.md#减速-masque-masque)。
- **`map_min_p`**（默认 0，命令行 `--map-min-p`）：`Using_LR` 时，p 低于它的有分数告警不在热力图上显示（点、着色、区域和弹出窗口），报告和日志中仍然列出；Hotspots 和图的标题中注明隐藏的条数。
- **扩展 `border_sharing`**：检查并排的车辆 lanelet 是否共用中间的边界线。面对面的两条边界位置重合（相距 ≤ `max_distance`，沿较短边界的 ≥ `min_fraction`）但是不同的 way 时报 WARNING，并给出两条车道之间是缝隙还是重叠：同向时路由图不认为相邻、不能换道，对向时应共用一条中心线。对向车道各画一条中心线、互相重叠，正是检查 2 中一部分 "crossing overlap without right_of_way" 的根源（如 cern 5353/9684）。见 [ext/border_sharing/README.md](../ext/border_sharing/README.md)。
- **扩展 `trafficlight`**：按 Autoware 的 traffic_light 模块和相机匹配（`milla_traffic_light_matching`）使用红绿灯的方式，检查 `subtype=traffic_light` 的规则元素：灯画反或在停止线后面，使车道上认不出任何灯（车在绿灯前一直不走）；停止线不穿过车道（红灯不停）；一个灯属于多个规则元素；停止线两端各延长 `stop_line_extend_length` 后穿过别的同向车道（在别的车道上停车）；以及灯高和灯泡的位置。起因是 2026-10-29 velizy 地图上的一次实车问题。见 [ext/trafficlight/README.md](../ext/trafficlight/README.md)。

### 变更

- **热力图窗口改为图形界面**（`isShow`）：窗口改用 Tk 构建，左侧为地图，右侧为侧栏（问题统计、色标、图层开关、按编号跳转到 lanelet、问题列表、选中项的详情）。地图始终保持 1:1 比例并占满区域，改变窗口大小时不再被压到一边，色标和图例也不再脱离或遮挡地图；拖动平移、滚轮缩放，拖动时直接移动已画好的地图，不再每次重画。问题列表（单击或 ↑ / ↓ 逐个跳转）代替了原来的单击图例逐个跳转，详情栏代替了原来在终端输出的日志行。此时扩展检查的 pyplot 窗口（如 altitude 的 `isShow`）使用 TkAgg 后端，与热力图窗口一起显示。界面为浅色卡片式布局（与图表相同的配色）：顶部标题栏，侧栏中有统计卡片、可折叠的图例（单击图层行显示 / 隐藏）、列表和详情（日志行用等宽字体，只有 `[WARNING]` / `[ERROR]` 前缀着色）。保存的 `.png` 不变。见 [README](README.zh.md#问题热力图-heatmap)。
- **打分模型重新训练**（`config/model.yaml`，2026-10-30，12 个地图仓库）：leave-one-map-out AUC 为 turn_direction 0.73、right_of_way 0.65。排除平行车道之后，`log_overlap_length`（重叠长度）的系数停在 0，不再降低 p。见 [README](README.zh.md#告警打分-using_lr)。

## [3.2.0] - 2026-10-23

### 新增

- **热力图窗口中按图例逐个跳转**：单击图例中的一项（某个检查项、`ERROR` 或 `hotspot`），视角移到该类的下一个问题并显示其信息；再单击跳到下一个，循环；工具栏的后退按钮回到上一个视角。 3.3.0 中由热力图窗口的问题列表代替。
- **扩展 `stopline`**：检查停止线（`type=stop_line` 的 way）是否只由两个点组成；多于 2 个点（折线）时报 WARNING，并给出中间节点离两端连线的距离；少于 2 个点或引用了不存在的节点时报 ERROR。见 [ext/stopline/README.md](../ext/stopline/README.md)。

### 变更

- 热力图：所有检查（包括扩展检查）的 ERROR 用红色的点标出，画在 WARNING 点之上，图例中单独列出条数。
- README 默认改为法语（`README.md`），中文版移到 [doc/README.zh.md](README.zh.md)。
- **平行车道不算重叠**（`parallel_min_length` 默认 10 m、`parallel_min_gap` 默认 1.5 m，命令行 `--parallel-min-length` / `--parallel-min-gap`）：两条都是直行、或方向相反（如弯道上的双向车道）的 lanelet，重叠长度 ≥ `parallel_min_length`、且沿重叠段两条中心线始终相距 ≥ `parallel_min_gap` 的，不再算重叠。狭窄或变窄的道路上沿路重叠的车道（如对向车道画得过宽），以前在检查 2 中被报成 "crossing overlap without right_of_way"，而且因为面积大反而 p 较高，在检查 1 中被报成 "intersects other lanes"；现在两项检查都不再报告。中心线会合的汇入 / 交叉，以及同向的弯道并排，不受影响。打分模型已按新规则重新训练。

### 修复

- 末尾的忽略列表报告中，被忽略的 id 不是 lanelet、但确实屏蔽了问题时（如 stopline 的停止线 way id），显示为 `way <id> ... N issue(s) suppressed`，不再误报为 `not found in map`。
- 热力图：没有给出坐标的问题取相关 lanelet 中点的平均位置，相关 lanelet 相距很远时会落在无关的地方，例如 right_of_way 引用了另一个路口的 lanelet 时被画在地图正中。现在相距超过 `heatmap.radius` 时改用第一条 lanelet 的位置；检查 2 的 "do not overlap at all" 画在引用该规则元素的 lanelet 上。

## [3.1.0] - 2026-10-21

### 新增

- **扩展 `altitude`**：检查车道边界上高程 `ele` 的突兀点（跳变、尖峰、横坡过大、没有 `ele`），并在日志目录生成高程趋势图 `<日志名>_altitude.png`，见 [ext/altitude/README.md](../ext/altitude/README.md)。
- **altitude 的交互窗口**：配置中 `isShow: true` 时，报告结束后弹出独立的高程俯视图窗口；单击突兀点或 lanelet 时，在另一个小窗口中显示其纵断面和细节。
- **地图的全部信息**：`ctx.nodes` / `ctx.ways` / `ctx.relations` / `ctx.map` 提供地图文件中的所有节点、way、relation（全部标签、XML 属性和成员）以及 `MetaInfo`，新扩展不需要修改地图读取代码，见 [ext/README.md](../ext/README.md)。
- **扩展的输出文件和窗口**：`ctx.output_prefix` 为日志的路径前缀，扩展生成的文件与日志同名；扩展在 pyplot 中创建的窗口在报告结束后与热力图窗口一起弹出。

### 变更

- 结构不完整的 lanelet（左 / 右边界不正好各一条，或引用了不存在的 way / 节点）以前被悄悄跳过或导致程序崩溃，现在在报告开头列出 `Lanelets not loaded (incomplete, not checked): ...`。
- **不兼容**：`utils.lanelet_map.load_map()` 返回 `LaneletMap`（原来是 `(lanelets, reg_elems, aois)`），`MapContext(lanelet_map, opts, ...)` 的参数随之改变；`utils.heatmap.show_heatmap()` 改名为 `show_windows()`。只通过 `ctx` 使用地图的检查和扩展不受影响。

## [3.0.0] - 2026-10-21

新增扩展检查框架：在 `ext/` 下新建一个目录，就能加入一项新的检查。

### 新增

- **扩展检查 `ext/<名称>/`**：每项扩展有自己的脚本、配置和 README.md。
  - 配置中 `enable: true` 的扩展在检查 1~3 之后运行。
  - 结果写入同一份输出和日志，计入 Summary 和退出码。
  - 忽略列表、AOI 和热力图与检查 1~3 一样处理。
  - 编写方法见 [ext/README.md](../ext/README.md)。
- **扩展 `crosswalk`**：测量 crosswalk 每一端在横向上超出道路多少，超出 `max_extension` 时报 WARNING，见 [ext/crosswalk/README.md](../ext/crosswalk/README.md)。
- **模板 `ext/_template/`**：复制它来新建扩展。它本身也是一个可运行的示例（检查车辆 lanelet 的必需标签），不会自动运行。
- **扩展接口**：扩展只需写一个函数 `check(ctx, cfg, out)`。
  - `ctx`（[utils/context.py](../utils/context.py) 中的 `MapContext`）提供地图，以及 lanelet 重叠、前后继关系、AOI 过滤、空间粗筛等共享的计算结果。这些结果与检查 1、2 共用，只计算一次。
  - `out` 输出的告警自动归入本检查项。
  - 可选的 `DEFAULT_CONFIG` 写参数默认值；定义了它时，配置中的参数名写错会报错。
  - 可选的 `configure(cfg)` 用来检查参数。
  - `script/` 中的辅助模块可以用相对导入。
- **命令行参数**：

  | 参数 | 作用 |
  |---|---|
  | `--ext NAME[,NAME...]` | 运行指定的扩展，不看 `enable` |
  | `--only-ext NAME[,NAME...]` | 只运行指定的扩展，跳过检查 1~3 |
  | `--no-ext` | 不运行扩展 |
  | `--set NAME.KEY=VALUE` | 覆盖扩展配置中的参数，可重复 |
  | `--list-ext` | 列出所有扩展及是否启用 |

- **出错隔离**：扩展抛出异常时，报 `[ERROR] extension <名称> crashed` 并附上 traceback，其他检查照常运行。
- **热力图**：扩展检查的问题用绿色的点标出，每项扩展一种形状。它们不参与着色和区域的判定，在 Hotspots 中单独列出条数。
- **忽略列表**：`config/ignore.yaml` 中可以用扩展名称作键，写只在该扩展中忽略的 lanelet，例如 `crosswalk: [19942]`。
- **测试**：`python3 -m unittest discover -s tests` 会自动加载 `ext/` 下的每个扩展，在一张合成地图上运行一次。

### 变更

- 检查 1~3 的流程从 `check_lanelet_map.py` 移到 [utils/checks.py](../utils/checks.py)。`utils/build_dataset.py` 和 `train_model.py` 不再导入入口脚本。
- 报告末尾的 Ignored lanelets 中，没有运行的检查项的条目标为 `check not run`。

### 修复

- 忽略列表现在接受负数 lanelet id（JOSM 等编辑器新建的元素）。
- 忽略列表写成 `all: 614`（不是列表）时，会给出错误提示并以退出码 2 退出，不再直接崩溃。
- 忽略列表写成映射 `{614: 原因}` 时，不再丢掉原因。

## [2.1.1] - 2026-10-19

### 新增

- **`install.sh`**：一次安装除 ROS / Autoware 外的所有依赖（Ubuntu 22.04）。
  - apt 安装 `python3-pip`、`python3-tk`（热力图窗口用）和 `git`。
  - pip 把 numpy、PyYAML、matplotlib、scipy、scikit-learn 安装到项目中的 `libs/`，不影响系统和用户目录。
  - numpy 限制为 `< 2`，以兼容 ROS 2 Humble。
- `check_lanelet_map.py` 和 `train_model.py` 启动时把 `libs/` 放到 `sys.path` 最前面。

## [2.1.0] - 2026-10-19

### 新增

- **热力图窗口可以交互**：
  - 单击问题点：显示该处问题的 lanelet 编号、检查项和 p，相关 lanelet 用橙色描边，终端同时输出这些问题在日志中的那一行。
  - 单击其他位置：显示该处的 lanelet 编号。
  - 缩放 / 平移模式下也可以单击。
- `train_model.py --skip-build`：不重新生成训练数据，直接用已有的 `data/` 训练。

### 变更

- **不兼容**：`train_model.py` 现在一次完成生成训练数据和训练两步。
  - 原来的 `build_dataset.py` 移到 [utils/build_dataset.py](../utils/build_dataset.py)，不再单独运行。
  - 训练部分移到 [utils/tranning.py](../utils/tranning.py)。
  - `train_model.py` 用 `-c` 指定 `config/dataset.yaml`，`--data` 参数已去掉。
- `config/dataset.yaml` 中暂时去掉了 `sqy_map_planning`。

## [2.0.0] - 2026-10-16

### 新增

- **检查 3：Autoware**（`autoware_checking: true`，需要 source ROS）。
  - 运行 [utils/validate_autoware_map.py](../utils/validate_autoware_map.py)，它是 `autoware_lanelet2_validation` 的 Python 版。
  - 检查地图加载错误、`format_version`、节点高度 `ele` 和红绿灯。
  - 其 `turn_direction` 结果合并到检查 1，同一 lanelet 只报告一次。
  - 命令行：`--[no-]autoware-checking`。
- **告警打分**（`Using_LR: true`）：用 logistic regression 给检查 1、2 中缺少 `turn_direction` / `right_of_way` 的告警打分。
  - 输出 `[WARNING p=…]`，按 p 从大到小排序。Summary 中列出 p < 0.5 的条数。
  - 模型 `config/model.yaml` 由 `train_model.py` 从地图仓库的 git 历史训练，仓库列表和标注规则在 `config/dataset.yaml` 中。
  - 打分只用模型中的数字，不需要 scikit-learn。
  - 命令行：`--[no-]using-lr`、`--model-file`。
- **问题热力图**（`heatmap.enabled: true`）：
  - 报告末尾列出问题频发的区域（Hotspots），并在日志目录生成同名的 `.png`。
  - `Using_LR` 打开时按 p 加权。
  - `isShow: true` 时，报告结束后弹出热力图窗口。
  - 命令行：`--[no-]heatmap`、`--[no-]show-heatmap`。
- README.md。

### 变更

- **不兼容**：`validate_autoware_map.py` 从根目录移到 `utils/`，仍可单独运行：`python3 utils/validate_autoware_map.py lanelet2_map.osm`。
- **不兼容**：`only_check_AOI: true` 而地图中没有 AOI 时，不再做任何检查（之前是检查整张地图）。
- 仓库中 `config/config.yaml` 的默认设置改为：
  - 关闭 `only_check_AOI` 和 `autoware_checking`；
  - 打开 `heatmap`、`Using_LR` 和 `isShow`。

## [1.0.0] - 2026-10-15

首个版本。

### 新增

- **`check_lanelet_map.py`**：读取 Lanelet2 OSM 地图，有 `local_x` / `local_y` 时用局部坐标，否则投影经纬度。只依赖 numpy 和 PyYAML。
- **检查 1：turn_direction**：
  - 检查弯道（`turn_window` 米内航向变化 ≥ `turn_angle`）是否设置了 `turn_direction`。
  - 检查与其他 lane 交叉 / 汇入的直行 lanelet 是否设置了 `turn_direction`。
  - 相关选项：`ignore_isolated_turns`、`straight_as_turn_light`。
- **检查 2：right_of_way**：
  - 交叉 / 汇入（重叠面积 ≥ `min_overlap_area`）的 lanelet 对是否有 `right_of_way` 规则元素，按区域（通常是一个路口）分组输出。
  - 已有的 `right_of_way` 是否被优先 lanelet 引用。
  - 两条 lanelet 是否真的重叠，完全不重叠时报 ERROR。
- **`only_check_AOI`**：只检查完全位于地图 AOI 内的 lanelet。
- **忽略列表 `config/ignore.yaml`**：范围可以是 `all`、`turn_direction` 或 `right_of_way`。报告末尾列出每条忽略屏蔽的问题数。
- **配置和输出**：
  - 配置文件为 `config/config.yaml`，命令行参数优先。
  - 终端彩色输出，同时写入日志 `logs/map_check_YYYYmmdd_HHMMSS.log`。
  - 退出码：`0` 没有问题，`1` 有问题。
- **`validate_autoware_map.py`**：`autoware_lanelet2_validation` 的 Python 版，需要 ROS，可单独运行。

[未发布]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.3.0...HEAD
[3.3.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.2.0...3.3.0
[3.2.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.1.0...3.2.0
[3.1.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/3.0.0...3.1.0
[3.0.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/2.1.1...3.0.0
[2.1.1]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/2.1.0...2.1.1
[2.1.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/2.0.0...2.1.0
[2.0.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/compare/1.0.0...2.0.0
[1.0.0]: https://github.com/Edouard-ZHOU-fr/MapChecker/releases/tag/1.0.0
