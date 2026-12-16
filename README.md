# 相机标定 —— 代码文件与说明文档总结

- 更新日期：2026-12-16
- 目录：`D:\AAAharness\_calib\`
- 状态：**工具链已齐备并验证；尚未得到可用内参**（缺上下倾斜数据，详见 §5）
- 板子状态：2026-12-15 晚已关机；恢复后继续采集

---

## 0. 一句话状态

> 棋盘格生成、板端采集（外接屏 GUI）、标定计算三部分脚本**已写好并验证**（`calibrate.py --self-test` 能把已知内参还原到 fx 误差 +0.10%、RMS 0.086px）；
> 但**三轮实拍数据都不满足标定条件**（缺上下倾斜 / 板子太小 / 正对），自由拟合的内参全部发散，**目前还没有可用的 K 与畸变系数**。
> 下一步：按 §6 补拍 20 张「双轴倾斜 + 覆盖画面」的图，再跑一次标定；标定成功后把结果接进 `live_cam_board.py`。

---

## 1. 目录结构与文件清单

### 1.1 主要脚本（正式产出）

| 文件 | 作用 | 状态 |
|---|---|---|
| `make_checkerboard.py` | 生成可打印棋盘格 PNG（A4/A3，300 DPI，`--fit` 自动取最大方格；可选 `--annotate` 加标题+100mm 校验尺） | ✅ 已用 |
| `board_calib_gui.py` | **板端外接屏采集 GUI**：全屏 cv2 窗口，后台线程检测棋盘格，带倾斜度/尺寸门槛的自动+点击保存 | ✅ 当前使用 |
| `board_capture_calib.py` | 板端**网页版**采集（MJPEG，端口 8096，浏览器看）——第一版，无倾斜/尺寸门槛 | ⚠️ 旧版保留 |
| `calibrate.py` | 用采集图算内参/畸变/RMS/FOV/逐图误差；带 `--self-test` 合成 3D 自测、`--drop-outliers` | ✅ 已验证 |
| `calib_model.py` | 标定结果接入 `CameraModel`（去畸变算角度） | ❌ **尚未编写** |

### 1.2 数据/产物

| 文件/目录 | 内容 |
|---|---|
| `checkerboard_9x6_a4_300dpi_clean.png` | 纯棋盘格（无文字），A4 横向 300 DPI，9×6 内角点（10×7 方格），每格 327px=27.686mm，白边左右 10.1mm/上下 8.0mm |
| `print_measurement.json` | 打印后实测：边距 16mm（上下）/18.5mm（左右）→ 方格 26.0×25.43mm，均值 25.71mm，缩放 0.929，各向异性 2.25% |
| `calib_imgs/` | 第 1 批：20 张（19 检出），正对，~100px/格 |
| `calib_imgs2/` | 第 2 批：11 张（SB 检出 9），5 张左右倾斜 8~28%，~35px/格 |
| `calib_imgs3/` | 第 3 批：20 张（18 检出），正对，~54px/格，**角点精度最好**（单应残差 0.26px） |
| `calib_imgs_all/` | 第 1+2 批合并（31 张） |
| `calib_result.json` | 第 1 批（剔除离群）结果 —— **无效** |
| `calib_result_flat.json` | 第 1 批（不剔除）结果 —— **无效** |
| `calib_result_new11.json` | 第 2 批结果 —— **无效** |
| `calib_result_all28.json` | 第 1+2 批结果 —— **无效** |
| `_probe/` | 屏幕截图与各批拼图（`board_screen.png`、`calib*_montage.jpg`） |

### 1.3 过程/诊断脚本（`_` 开头，临时用）

| 文件 | 用途 |
|---|---|
| `_probe_board.py` | 检查 SSH/相机/v4l2 格式 |
| `_check_display_env.py` | 检查 X11/DISPLAY/XAUTHORITY |
| `_check_focus.py` | 查看相机 V4L2 控件（确认**没有对焦控制**）|
| `_bench_gui.py` | 实测板端耗时：SB 236ms、经典 1481ms、缩放 10.9ms、Laplacian 15.3ms |
| `_deploy_gui.py` / `_restart_gui.py` | 上传 GUI、按 PID 杀旧进程、备份旧图、重启 |
| `_deploy_capture.py` | 部署网页版采集（8096） |
| `_pull_imgs.py` / `_pull_imgs2.py` / `_pull_imgs3.py` | 拉回各批图片并检查检出/倾斜/大小 |
| `_test_constrained.py` / `_test_aspect.py` / `_test_aniso.py` | 约束标定试验（固定光心、fx=fy、各向异性方格）|
| `_test_homog.py` | 逐图单应残差（衡量角点质量/板子平整度）|
| `_check_state.py` / `_check_shutdown*.py` / `_do_shutdown.py` / `_shutdown_board.py` | 关机与状态检查 |
| `_patch_size_gate.py` | 给 GUI 打补丁（增加尺寸门槛） |
| `_test_sudo*.py` | 验证 sudo 用法 |
| `_dump_json.py` | 汇总打印各 calib_result JSON |

---

## 2. 板端环境与部署

### 2.1 板子

```
Orange Pi AIpro 20T（主机名 orangepiaipro-20t）
IP 192.168.137.242  用户 HwHiAiUser  密码：不写入仓库，通过 SSH 交互输入或密钥认证
X11: DISPLAY=:0   XAUTHORITY=/home/HwHiAiUser/.Xauthority   xfce4 会话
外接屏: 1920x1080
Python: /usr/local/miniconda3/bin/python（cv2 4.12，QT5 后端）
sudo: sudo -k <cmd>   （按提示交互输入密码；不要将密码写入脚本或仓库）
```

### 2.2 相机

```
USB ID: 32e4:2234  "Global Shutter Camera"（UVC，Global Shutter）
设备:   /dev/video0
当前采集: 1280x720 MJPG
支持模式: 1920x1200@90fps、1920x1080、1600x1200、1280x1024、1280x720@120fps 等
控件: 亮度/对比度/饱和度/白平衡/伽马/增益/锐度/曝光/电源频率
      → **没有 focus（对焦）控件**（固定焦距 / 手动镜头）
```

> 结论：这颗相机**不是**之前项目描述的 5MP 2592×1944 + 25mm（13°×9.8°）方案，
> 所以原来的 FOV 参数不能直接套，必须靠标定得到 `fx`。另外调对焦会改变内参，**标定必须在实际工作对焦状态下做**，标定后不要再动对焦环。

### 2.3 板端文件（`/home/HwHiAiUser/drone/lg/`）

```
calib_gui.py             ← board_calib_gui.py 上传后的名字
calib_capture.py         ← board_capture_calib.py（网页版）
calib_imgs/              ← 当前轮采集输出（昨天已清空，0 张）
calib_imgs_b3/           ← 第 3 批 20 张备份
calib_imgs_tilt11/       ← 第 2 批 11 张备份
calib_imgs_flat/         ← 第 1 批 20 张备份
calib_gui.log
live_cam.py / run_live.sh / lowaltguard/ / runs/ / traj_record_*.csv   ← 之前部署的实时检测
```

---

## 3. 工作流程（完整步骤）

### 3.1 生成棋盘格

```powershell
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\make_checkerboard.py `
    --pattern 9x6 --paper a4 --dpi 300 --fit --quiet-mm 8
```
- 输出：`checkerboard_9x6_a4_300dpi_clean.png`（纯图案，无文字）
- A4 横向，3508×2480，9×6 内角点（10×7 方格），`--fit` 自动取最大方格 27.686mm（327px）
- 打印选 **实际大小 / 100%**（不要「适应页面」）；打印后用尺子量一个方格，把实测值记到 `print_measurement.json`
- 本次实测：方格约 **25.71mm**（打印机缩放到 92.9%）→ 标定时 `--square 0.02571`

### 3.2 板端启动采集 GUI（外接屏，不用浏览器）

```bash
# SSH 进板子后：
DISPLAY=:0 XAUTHORITY=/home/HwHiAiUser/.Xauthority \
  /usr/local/miniconda3/bin/python -u /home/HwHiAiUser/drone/lg/calib_gui.py \
  --camera 0 --width 1280 --height 720 --pattern 9x6 \
  --outdir calib_imgs --target 20 --min-tilt 0.08 --min-span 360
```

- 全屏窗口显示摄像头画面 + 绿色角点 + 状态文字
- 后台线程每 **640×360** 跑一次 `findChessboardCornersSB`（60~99ms），**画面保持 30fps**
- 自动保存条件全部满足才存：
  1. 检测到棋盘格（fresh < 0.8s）
  2. **倾斜度**：`max(|L/R−1|, |T/B−1|) ≥ 8%`
  3. **尺寸**：8 格方向跨度 `≥ 360px`（每格 ≥45px）
  4. 相对上次保存角点平均移动 > 15px
  5. 距上次保存 ≥ 1.5s
- **点击画面** = 手动保存，但也必须满足 2、3 两条（否则屏幕显示红字 `CLICK REJECTED`）
- 按 `q` / `ESC` 退出
- 保存的是**原始 1280×720 PNG**（无叠加图形），命名 `calib_01.png`…

屏幕显示说明：

| 文字 | 含义 |
|---|---|
| `FOUND corners=54`（绿）| 检测到棋盘格（9×6=54 个角点）|
| `NOT FOUND`（橙）| 没检测到（拉远/换角度/避反光）|
| `TILT L/R=xx% T/B=xx% OK` | 左右/上下倾斜度；≥8% 变绿 OK |
| `SIZE 8sq=xxxpx (~xx px/sq) OK` | 板子 8 格方向跨度；≥360px 绿 |
| `SAVED n/20` | 已保存张数 |
| `sharp=xxx` | 清晰度（拉普拉斯方差，越大越清晰） |
| `fps=xx det=xxms` | 显示帧率与后台检测耗时 |

### 3.3 拉回图片

```powershell
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\_pull_imgs3.py
```
（脚本里写死了 `HOST/USER/PWD` 和远端/本地目录；按批次改名）

### 3.4 运行标定

```powershell
# 用实测方格尺寸（推荐）：25.71 mm → 0.02571 m
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\calibrate.py `
    --images D:\AAAharness\_calib\calib_imgs3 --pattern 9x6 --square 0.02571

# 合成 3D 自测（验证脚本正确性）
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\calibrate.py --self-test
```
输出 `calib_result*.json`（`--out` 可指定路径）。

**验收标准**：
- RMS 重投影误差 **< 0.5 px 优**，< 1.0 px 可接受，> 1.0 需处理
- `fx ≈ fy`（比值应接近 1，长焦镜头上限约 ±3%）
- `cx, cy` 接近画面中心（640, 360），不应为负或出界
- 畸变系数应是小值（长焦小视场通常很小，不应出现 1e4 量级）

### 3.5 接入实时管线（**待做**）

`D:\AAAharness\_track_demo\live_cam_board.py` 的 `CameraModel` 目前仍是：

```python
self.fx = (W/2) / tan(HFOV/2)   # --hfov 60 假设
self.fy = self.fx
self.cx = W/2; self.cy = H/2
grade = "ESTIMATED_NOT_CALIBRATED"
```

标定成功后应改为加载 `calib_result.json` 的 `K`/`dist`，角度换算加 `cv2.undistortPoints`，grade 升为 `CALIBRATED`。
（`calib_model.py` 尚未创建，属于下一步工作。）

---

## 4. 关键参数与接口速查

### `board_calib_gui.py`（板端采集）

| 参数 | 默认 | 说明 |
|---|---|---|
| `--camera` | 0 | 相机索引 |
| `--width/--height` | 1280 / 720 | 采集分辨率（必须与日后使用一致）|
| `--pattern` | 9x6 | 内角点 列×行 |
| `--outdir` | calib_imgs | 输出目录（相对脚本目录）|
| `--target` | 20 | 目标张数 |
| `--min-move` | 15.0 | 角点平均移动阈值(px) |
| `--interval` | 1.5 | 最小保存间隔(s) |
| `--min-tilt` | 0.08 | 最小透视倾斜度（8%）|
| `--min-span` | 360 | 最小 8 格跨度(px) |
| `--det-scale` | 2 | 检测降采样倍数（2 → 640×360）|
| `--disp-w/--disp-h` | 1920/1080 | 全屏显示尺寸 |

### `calibrate.py`（标定计算）

| 参数 | 默认 | 说明 |
|---|---|---|
| `--images` | `calib_imgs` | 图片目录（png/jpg）|
| `--pattern` | 9x6 | 内角点 列×行 |
| `--square` | 0.02571 | 方格边长（米）；用打印实测值 |
| `--drop-outliers` | 关 | 剔除单图误差 > max(2×中位数, 1.0) 的图后重标 |
| `--out` | `calib_result.json` | 输出 JSON |
| `--self-test` | — | 合成 24 张 3D 透视视角，验证能否还原 fx=fy=1100/cx=640/cy=360 |

输出 JSON 字段：`image_size, pattern, square_m, n_images_used, rms_px, k, dist, fx, fy, cx, cy, hfov_deg, vfov_deg, fx_over_fy, per_image_rms`。

---

## 5. 三轮数据的实际情况与标定结论

### 5.1 逐批统计

| 批次 | 张数 | 检出 | 倾斜 | 每格 | 8 格跨度 | 单应残差(角点质量) | 结论 |
|---|---|---|---|---|---|---|---|
| 第 1 批 `calib_imgs` | 20 | 19 | **正对 1.2~4.4%** | ~100~120 px | 772~959 px | **2.53 px**（最大 4.46）| 太大 + 疑似畸变/板弯；不算干净 |
| 第 2 批 `calib_imgs2` | 11 | 9（SB）| 5 张左右倾斜 8~28%，**无上下倾斜** | ~35 px | ≈280 px | 1.30 px（最大 2.51）| 太小 + 缺 T/B 倾斜 |
| 第 3 批 `calib_imgs3` | 20 | 18 | **正对 0~3%** | 40~59 px | 319~468 px | **0.26 px**（最大 0.53）| 画质最好，但全正对、只在右半边（x 519~1171）|

> 说明：`calibrate.py` 的检测是 SB 优先、失败回退经典+subpix，所以第 2 批在标定里用了 10 张（点击保存方式绕过了门槛，见 §7）。

### 5.2 标定结果（全部无效）

| 文件 | 用图 | RMS | fx | fy | cx | cy | HFOV | 结论 |
|---|---|---|---|---|---|---|---|---|
| `calib_result.json` | 第1批(剔离群) 15 | 0.96 | 15085 | 19446 | **−4250** | **3977** | 4.86° | ❌ 光心出界、畸变发散 |
| `calib_result_flat.json` | 第1批 19 | 1.54 | 10023 | 10578 | **−2271** | **1955** | 7.31° | ❌ 同上 |
| `calib_result_new11.json` | 第2批 10 | 1.48 | 6605 | 6156 | 83 | **935** | 11.07° | ❌ cy 超出 720、畸变 94067 |
| `calib_result_all28.json` | 第1+2批 29 | 1.61 | 10186 | 10651 | **−2222** | **1926** | 7.19° | ❌ 同上 |

### 5.3 约束标定试验（验证“缺倾斜”的判断）

固定光心 (640,360) + 零畸变（只解 fx、fy）：

| 数据 | RMS | fx | fy | fx/fy | 备注 |
|---|---|---|---|---|---|
| 第1批 19 | 2.70 | 13106 | 12714 | 1.031 | 正对，fx 全靠 yaw 倾斜 |
| 第1+2批 28 | 2.40 | 13181 | 12827 | 1.028 | 同上 |
| 第2批 9 | 1.52 | 7935 | 12033 | **0.66** | 只有 yaw，无 T/B → fy 不可解 |
| 第1+2批（各向异性 26.0×25.43mm）| 2.40 | 13743 | 13681 | **1.0045** | fx/fy 归一了，但 RMS 仍高 |
| 只固定光心 + fx=fy（各向异性）| 2.40 | 13857 | 13857 | 1.0 | RMS 仍 ≈2.4 |

**结论**：
1. **必须同时有绕竖轴（左右）和绕横轴（上下）的倾斜**；只有左右倾斜时 `fy` 不可解（fx/fy=0.66 就是证据）。
2. 第 1 批的正对图虽然大，但单应残差 2.5px（疑似镜头畸变或纸板弯曲），会推高 RMS；不要单独依赖它。
3. 第 3 批角点质量极好（0.26px），但全是正对、位置只在画面右侧 → 需要它 + 带双轴倾斜、覆盖全画面的新数据。

---

## 6. 下一步（恢复后按顺序做）

### 6.1 补拍 20 张（唯一阻塞项）

- 保持**实际工作对焦**不变；不要对焦环
- 板子 8 格跨度 **≥ 360px**（最好 430~600px，`SIZE` 绿色）
- **倾斜两个轴**，直到屏幕 `TILT` 绿色 OK（≥8%）：
  - 左右倾斜 6 张（L/R ≥ 8%）
  - **上下倾斜 6 张（T/B ≥ 8%）**
  - 斜向组合 4 张
  - 面内旋转 / 不同位置 4 张
- 把板子放在画面 **中心 / 左 / 右 / 上 / 下**（别只在右边）
- **不要点击屏幕**（现在点击也受门槛限制；满足条件会自动保存）
- 存满 `SAVED 20/20` 后拉图

### 6.2 标定与验收

```powershell
# 拉图后
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\_pull_imgs3.py
# 用新一批标定（旧第3批正对图可按需并入）
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\calibrate.py `
    --images D:\AAAharness\_calib\calib_imgs3 --pattern 9x6 --square 0.02571 --drop-outliers
```
验收：RMS < 1.0px；`fx≈fy`；`cx≈640, cy≈360`；畸变系数合理（不出现恶大值）；用 1~2 张不同姿态图复算重投影误差确认。

### 6.3 接入实时管线（待做）

1. 新建 `calib_model.py`（或直接在 `live_cam_board.py` 里改 `CameraModel`）：
   - 读 `calib_result.json` 的 `k`/`dist`
   - `pixel→angle` 用 `cv2.undistortPoints`（归一化坐标→atan）
   - `fx, fy, cx, cy` 用标定值，不再用 `--hfov` 假设
   - `grade` 改为 `CALIBRATED`
2. 在实机上验证角度：对准已知方向 / 棋盘格上不同位置对比理论角度
3. 更新 `run_live.sh` 参数，重测 1280×720 实时性能与坐标显示

### 6.4 可选

- 若想得到设计尺寸 27.69mm，用「实际大小 / 100%」重印
- 复核打印各向异性：直接量棋盘格总宽/总高（÷10、÷7）确认 26.0 vs 25.43 是否真实
- 第 1 批大图可留作畸变约束参考（若 RMS 仍高可试用）

---

## 7. 踩过的坑与经验

| 坑 | 现象 | 解决 |
|---|---|---|
| **正对图无透视** | 标定结果 fx 上万、cx 为负、畸变 1e4 | 必须**离面倾斜**（绕竖轴/横轴 ±25~30°），正对只能约束 f 比例 |
| **只有左右倾斜** | fx/fy=0.66 物理不可能 | 还要 **上下倾斜**（T/B ≥ 8%） |
| **棋盘格太小** | 35px/格时角点精度差 | 8 格跨度 ≥360px（每格≥45px），最好 50~60px/格 |
| **板子太大** | 第1批 100px/格 → 单应残差 2.5px，疑似畸变/弯曲 | 中等大小 + 全图位置覆盖 |
| **SB 检测慢** | 板端全尺寸 `findChessboardCornersSB` 236ms/次，经典 1481ms/次 → v1 <1fps | 后台线程 + 640×360 下检测 + 去掉经典回退 → 30fps |
| **点击保存绕过门槛** | 用户按屏幕点了 20 次，全是正对图 | 点击保存也检查 TILT/SIZE，不满足显示红字拒绝 |
| `pkill -f calib_gui.py` | 会匹配到自己的 shell，旧进程没杀掉，新进程打不开相机 | **按 PID kill**（`ps -eo pid,args | grep`）|
| 对焦变化 | 换对焦后内参失效 | 在**实际工作对焦**下拍；标定后锁环不动 |
| 打印缩放 | 打印成 92.9%，方格 25.71mm 而非 27.69mm | 用实测值 `--square 0.02571`；K 对整体缩放不敏感但需一致 |
| 各向异性 | 横 26.0 / 纵 25.43（差 2.25%）| 可能是量边距误差；建议直接量总宽/总高复核 |
| sudo 慢 | `unable to resolve host` 卡几秒 | 使用 `sudo -k <cmd>` 并交互输入密码，给足超时 |
| 板子重启 | 供电不稳（之前）| 关机验证通过；如再频繁重启先查电源 |

---

## 8. 命令速查

```powershell
# 生成棋盘格（A4 铺满、纯图案）
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\make_checkerboard.py --fit --paper a4 --dpi 300

# 标定计算
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\calibrate.py --images D:\AAAharness\_calib\calib_imgs3 --square 0.02571

# 合成自测
D:\AAAharness\.venv\Scripts\python.exe D:\AAAharness\_calib\calibrate.py --self-test

# 测试板端是否在线
Test-NetConnection 192.168.137.242 -Port 22
```

```bash
# 板端启动 GUI 采集
DISPLAY=:0 XAUTHORITY=/home/HwHiAiUser/.Xauthority \
  /usr/local/miniconda3/bin/python -u /home/HwHiAiUser/drone/lg/calib_gui.py \
  --camera 0 --width 1280 --height 720 --pattern 9x6 \
  --outdir calib_imgs --target 20 --min-tilt 0.08 --min-span 360

# 板端关机（已验证）
sudo -k shutdown -h now
```

---

## 9. 当前状态速览（2026-12-16）

| 项 | 状态 |
|---|---|
| 棋盘格 PNG | ✅ 已生成并打印 |
| 板端 GUI 采集 | ✅ 已验证（30fps、门槛生效）|
| 标定脚本 | ✅ 已验证（自测误差 +0.10%）|
| 实拍倾斜数据 | ❌ 仍缺（3 批都不满足）|
| 可用内参 K/畸变 | ❌ 未获得 |
| 接入 `live_cam_board.py` | ❌ 未做（仍用 `--hfov 60` 估算）|
| 板子 | ⏻ 已关机（2026-12-15 晚）|

