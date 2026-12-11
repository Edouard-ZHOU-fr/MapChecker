# 中心线检查：Autoware 规划路径所用的中心线是否可用

MapChecker 的扩展检查。Autoware 沿路线上各条 lanelet 的中心线规划路径：

- 有显式中心线（`role=centerline` 的成员）的 lanelet：原样使用这条中心线。
- 其他 lanelet：`lanelet2_map_loader` 加载地图时根据左右边界生成中心线（`lanelet::utils::generateFineCenterline`），沿较长的边界每 `center_line_resolution` 米一个点。

planning_validator 检查最终轨迹：先抽稀成相邻点间距大于 1 m，再看相邻两段的方向变化。超过 `thresholds.relative_angle`（2.0 rad = 115°）时，报 `trajectory_validation_relative_angle` ERROR（"relative angle is too large"），`/autoware/planning` 随之变为 ERROR。

本检查按 Autoware 的算法算出每条车辆 lanelet 实际使用的中心线，检查四类问题：

| 问题 | 级别 | 内容 |
|---|---|---|
| `fold` | ERROR | 沿中心线的路径折返，在 lanelet 内部或前后继的衔接处方向变化超过 `relative_angle` |
| `custom_end_offset` | WARNING | 显式中心线的首尾不在 lanelet 的首尾边缘上 |
| `invalid` | ERROR | Autoware 所用的中心线含 NaN，或无法生成 |
| `zero_segment` | WARNING | 边界上相邻两个点位置重合 |

## 背景

BUC 地图 v28 中有两处问题，这个检查就是因此而写：

- **lanelet 29292**：被拆成 29292 和 42788 两段，但 29292 仍引用拆分前那条 45.9 m 的显式中心线（way 39022）。路径沿这条中心线越过 29292 的末端再走 23 m，然后跳回 42788 的起点，折返 180°。这一点在红绿灯 39828 所在的 lanelet 26942 下游约 228 m 处，中间没有分叉，而 behavior_path_planner 的 `forward_path_length` 为 600 m。所以车辆在这个红绿灯附近时，每条轨迹都带着这个折返，planning_validator 持续报 `trajectory_validation_relative_angle` ERROR。
- **lanelet 39430**：右边界的起点是两个坐标相同的节点（42795、42328），Autoware 生成的中心线第一个点是 NaN。把这条边界向内收缩时，lanelet2 抛出 "Possible Lanelet Inversion"，日志为 "Fail to expand lanelet"。Milla intersection 模块的 `attention_area_margin: -0.2` 就会触发这种收缩。

## 运行

在 [config/config.yaml](config/config.yaml) 中设置 `enable: true` 后（本目录的配置中为 `true`），`check_lanelet_map.py` 会在检查 1~3 之后运行本检查：

- 结果写入它的终端输出和日志。
- Summary 中列出 `centerline warnings` / `centerline errors`，并计入退出码。
- 热力图中 WARNING 用绿色的点标出，ERROR 用红色的点标出，不参与着色和问题频发区域的判定。

单独运行（不看 `enable`，跳过检查 1~3）：

```bash
cd MapChecker
python3 check_lanelet_map.py --only-ext centerline                                 # 地图为 config/config.yaml 中的 input
python3 check_lanelet_map.py path/to/lanelet2_map.osm --only-ext centerline
python3 check_lanelet_map.py --only-ext centerline --set centerline.max_end_offset=0.5   # 命令行优先于配置文件
```

日志、`--no-color`、退出码等与 `check_lanelet_map.py` 相同。不需要 ROS。

## 配置 `config/config.yaml`

| 参数 | 默认值 | 说明 |
|---|---|---|
| `enable` | `false` | `true`：`check_lanelet_map.py` 运行本检查（本目录的配置中为 `true`） |
| `center_line_resolution` | `5.0` | 与 Autoware `lanelet2_map_loader` 的同名参数一致（m） |
| `relative_angle` | `2.0` | 与 planning_validator 的 `thresholds.relative_angle` 一致，单位为**弧度**（2.0 = 115°） |
| `max_end_offset` | `1.0` | 显式中心线的首尾离 lanelet 首尾边缘中点的最大距离（m） |
| `min_segment` | `0.01` | 边界上相邻两个点的距离小于此值时报告（m） |
| `ignore` | `[]` | 本检查忽略的 lanelet id，写法同 `config/ignore.yaml`：`[29292, 39430: 原因]` |

参数名写错或取值不合理（如把 `relative_angle` 写成度数 `115`）时程序报错（退出码 2）。

忽略列表：

- 也可以写在 `config/ignore.yaml` 中以 `centerline` 为键的列表里。
- `config/ignore.yaml` 中 `all` 下的 lanelet 在本检查中也忽略。
- 衔接处的 `fold` 涉及前后两条 lanelet，忽略其中任何一条即可。

地图 `input`、日志和 `only_check_AOI` 沿用 MapChecker 的 `config/config.yaml`。`only_check_AOI: true` 时：

- 只检查完全位于 AOI 内的车辆 lanelet；
- 只检查前后两条都在 AOI 内的衔接处。

## 判定方法

### 中心线

检查对象是车辆 lanelet（`road`、`highway`、`road_shoulder`），每条 lanelet 的中心线按 Autoware 的方式确定：

- **有显式中心线**：用这条 way 的节点，按文件中的顺序。Autoware 不会重新生成它（`overwriteLaneletsCenterline(..., force_overwrite=false)`）。
- **没有显式中心线**：按 `generateFineCenterline` 生成。[script/_autoware.py](script/_autoware.py) 逐行复现了它和 `resamplePoints`、`findNearestIndexPair`，包括出现 NaN 的情况。用到的边界是 MapChecker 按 lanelet2 规则定向后的左右边界，`z` 为 `ele`，没有 `ele` 时为 0。

这个复现与 Autoware 的结果逐位一致。用 `autoware_lanelet2_extension_python` 的 `generateFineCenterline` 对比过：

- 20 张地图的全部 lanelet，坐标差为 0，NaN 的位置相同；
- 5000 条随机 lanelet，边界的起点、中间、末端或两端带重合点，没有一条不一致。

其中一个细节：`lanelet::geometry::length()`（boost）以 long double 累加，而累计长度 `calculateAccumulatedLengths` 以 double 累加，两者约 1/4 的情况差 1 ulp。边界末端有重合点时，NaN 是否出现取决于这个差，复现中也照此计算。

坐标用节点的 `local_x` / `local_y`。projector 为 MGRS 时，Autoware 由经纬度计算坐标。VMB 写出的地图两者一致，例如 42795 和 42328 的经纬度和 `ele` 也完全相同。

### `invalid`：中心线含 NaN 或无法生成

| 情况 | 说明 |
|---|---|
| 生成的中心线含 NaN | 边界的**起点**是两个位置相同的点：生成中心线时插值的第一段长度为 0，0/0 = NaN，所以中心线第一个点一定是 NaN。**末端**有重合点时，大约 1/8 的情况最后一个点为 NaN（见上文）。中间的重合点不会产生 NaN |
| 边界只有一个点 | Autoware 无法生成中心线（`generateFineCenterline` 抛出异常） |
| 显式中心线的 way 不存在、引用了不存在的节点或少于 2 个点 | Autoware 没有可用的中心线 |

输出中给出 NaN 出现在第几个点，以及造成它的重合节点。含 NaN 的 lanelet 不再做 `fold` 检查。

### `custom_end_offset`：显式中心线的首尾不在 lanelet 的首尾

显式中心线的起点到 lanelet 起始边缘中点（左右边界第一个点的中点）的距离，或终点到结束边缘中点的距离，超过 `max_end_offset` 时报告。输出中另外给出：

- 中心线和 lanelet 各自的长度；
- 中心线落在 lanelet 外的长度，以及这部分落在哪些车辆 lanelet 上（每条至少 1 m）；
- 中心线比 lanelet 长 20% 以上、且有一部分落在别的 lanelet 上时，提示 `lanelet split without splitting its centerline?`；
- 中心线的方向与 lanelet 相反时，输出 `runs against the driving direction of the lanelet`。

Autoware 原样沿用显式中心线：中心线超出 lanelet 的部分会进入路径，到下一条 lanelet 时再跳回它的起点。修正方法是在 lanelet 首尾处截断中心线，或者删掉这个 `centerline` 成员，让 Autoware 自己生成。

BUC v28 的 72 条显式中心线中，除 29292（23 m）以外，首尾偏离都在 0.42 m 以内，所以默认值取 1.0 m。

### `fold`：路径折返

按 planning_validator 的方法计算 relative angle：

1. 保留第一个点，之后每个与上一个保留点相距超过 1 m（2D）的点也保留，点不做插值（`resampleTrajectory(min_interval = 1.0)`）。
2. 相邻两段的方位角之差，归一化到 [0°, 180°]（`calcMaxRelativeAngles`）。

在两处计算：

| 位置 | 用到的点 | 报告条件 |
|---|---|---|
| lanelet 内部 | 整条中心线 | 最大的 relative angle > `relative_angle` |
| 衔接处（lanelet → 每条后继） | 前一条中心线的最后 10 m 加上后一条的前 10 m | 三个点不全来自同一条 lanelet 的角中，最大的 > `relative_angle` |

后继关系与 lanelet2 相同：前一条的左右边界终点与后一条的左右边界起点是同一个节点。前后两条中心线首尾相距超过 `max_end_offset` 时，输出中给出这个距离（`the path jumps back`），这通常就是折返的原因。

检查的是 Autoware 规划前的原始中心线。Autoware 之后还会平滑和重采样路径，几十度的小折角可能被平滑掉；折返（接近 180°）则无论如何都会留在轨迹中。换道路径不检查。

### `zero_segment`：边界上相邻两点重合

车辆 lanelet 的左右边界上，相邻两点（2D）距离小于 `min_segment` 时报告。同一条 way 的同一段只报告一次，输出中列出用到它的所有 lanelet。

这样的段在边界的起点或末端时，影响更大，已用 lanelet2 的 `geometry::offset` 验证：

| 重合点的位置 | 向左偏移 0.2 / 1.0 m | 向右偏移 | 生成的中心线 |
|---|---|---|---|
| 起点 | 抛出 `Possible Lanelet Inversion` | 正常 | 第一个点 NaN（`invalid`） |
| 中间 | 正常 | 正常 | 正常 |
| 末端 | 抛出 `Possible Lanelet Inversion` | 正常 | 可能 NaN（`invalid`） |

向左偏移失败时，`autoware_lanelet2_extension` 的 `getExpandedLanelet` 打印 "Fail to expand lanelet. output may be undesired. Lanelet points interval in map data could be too narrow."。左边界向外扩、右边界向内缩都属于向左偏移，例如 Milla intersection 模块的 `attention_area_margin: -0.2` 会把右边界向内收缩 0.2 m。

修正方法：在地图编辑器中把两个节点合并成一个。

## 输出

BUC v28（`lanelet2_map.osm`，map_version 28）：

```
=== Ext centerline: centerlines Autoware plans along (no NaN, custom centerlines end at the lanelet ends, no fold > 115° inside a lanelet or at a junction) ===
[ERROR centerline.invalid] lanelet 39430: the centerline Autoware generates (center_line_resolution 5 m) has NaN at point(s) 0 of 4: its right boundary (way 39429) starts with two points at the same place (nodes 42795, 42328), merge them. The path through this lanelet is invalid | at (35293.3, 2164.3)
[WARNING centerline.custom_end_offset] lanelet 29292: custom centerline way 39022 starts 0.10 m from the start and ends 23.00 m from the end of the lanelet (centerline 45.9 m, lanelet 22.9 m long); 23.0 m of it lie outside the lanelet, in lanelet 42788 (lanelet split without splitting its centerline?). Autoware follows a custom centerline as is: cut it at the lanelet ends, or remove it so that Autoware generates one | at (34882.7, 2155.9)
[ERROR centerline.fold] lanelet 29292 -> 42788: the path turns by 180° at the junction between consecutive 1 m segments (planning_validator thresholds.relative_angle 2 rad = 115°: trajectory_validation_relative_angle ERROR); the centerline of 29292 (custom centerline way 39022) ends 23.00 m away from where the centerline of 42788 (centerline generated by Autoware) starts, the path jumps back | at (34882.7, 2155.9)
[WARNING centerline.zero_segment] way 39429: nodes 42795 and 42328 are 0.000 m apart (lanelet 39430 right boundary); at the start / end of the boundary: shifting it to the left fails in lanelet2 (Autoware log "Fail to expand lanelet"); merge the two nodes | at (35292.8, 2162.9)
451 vehicle lanelets (72 with a custom centerline) and 485 junctions to a successor checked: 2 WARNING, 2 ERROR
```

## 在现有地图上的结果（2026-12-11）

| 地图 | 结果 |
|---|---|
| BUC v28 | 上面 4 条 |
| BUC v29 | 29292 的显式中心线已删除，只剩 39430 的 `invalid` 和 `zero_segment` |
| cern | lanelet 12088 的显式中心线长 55.1 m，lanelet 只有 15 m，终点偏离 65.9 m，落在 3373、12098 上；12088 → 7888 处折返 171°（`custom_end_offset` + `fold`） |
| utac | 3 条显式中心线的首尾偏离 1.1~1.2 m（`custom_end_offset`），没有折返 |
| nly、sqy、utac_autoroute、velizy_base_aero | 边界中间的重合点或 4~8 mm 的短段（`zero_segment`），不产生 NaN |
| antibes、demo_buc、larochelle、le_plessis_trevise、le_plessis_trevise_q2、louvois、saclay、satory、`lanelet2_map_buc.osm` | 没有问题 |

## 文件

```
ext/centerline/
  README.md
  config/config.yaml
  config/issue_codes.yaml
  script/check_centerline.py   检查逻辑
  script/_autoware.py          Autoware 中心线生成和 planning_validator relative angle 的复现
```

脚本只包含检查逻辑：地图、AOI、忽略列表、日志和输出由 MapChecker 处理（见 [ext/README.md](../README.md)），只依赖 numpy。
