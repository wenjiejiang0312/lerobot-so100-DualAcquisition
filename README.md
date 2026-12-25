# SO-100 双臂遥操作与双视角示教采集

这个项目把两套 SO-100 主从机械臂接入同一个 LeRobot 控制循环。操作者分别移动左右主臂，对应的从臂跟随运动。每个时间步记录双臂目标位置、实际位置，以及 D435i 和 D455 两路 RGB 图像。数据按 LeRobot v2.1 格式保存，可用于 ACT、Diffusion Policy 等模仿学习实验。

**想看双臂扩展改了哪里？** [查看完整代码差异](https://github.com/wenjiejiang0312/lerobot-so100-DualAcquisition/commit/ed50cc776caf55f711915b1897ba9642233bd107) · [硬件配置](lerobot/common/robot_devices/robots/configs.py) · [控制与标定](lerobot/common/robot_devices/robots/manipulator.py) · [离线测试](tests/test_so100_jwj.py)

## 采集结果

本地留存的一批示教数据已逐回合检查。53 份 Parquet 的行数、索引、状态及动作维度与元数据相符。两路共 106 段视频已逐帧解码，每段帧数均与对应轨迹长度一致。

| 项目 | 结果 |
| --- | --- |
| 设备 | 2 条主臂、2 条从臂，4 条独立 Feetech 总线，共 24 个 STS3215 舵机 |
| 双臂轨迹 | 53 条，共 70,999 个时间步，每条 1,328–1,341 步 |
| 视觉 | 2 路 RGB，640 × 480，30 FPS，H.264，合计 141,998 帧图像 |
| 时长 | 按数据集标称 30 Hz 折算约 39.4 分钟，两个视角只计一次 |
| 数据字段 | `observation.state` 和 `action` 各 12 维，均含两个夹爪 |

30 Hz 是录制设置。相机采用异步读取，帧数一致无法证明硬件同步或给出实际控制延迟。以上统计只覆盖这批示教数据，不代表策略训练量或任务成功率。仓库不含原始录像、标定参数、训练权重或私人设备序列号。

## 我做了哪些扩展

基于 [Hugging Face LeRobot 的 8861546 版本](https://github.com/huggingface/lerobot/tree/8861546ad8d4929f6ff7e12420c5722a666eab11)。上游已经有多臂控制循环，我的主要工作是把 SO-100 的四条总线、逐臂标定、双视角输入与数据记录接入这套机制。

| 位置 | 具体改动 |
| --- | --- |
| [robots/configs.py](lerobot/common/robot_devices/robots/configs.py) | 新增 `so100_jwj`。将单组 `main` 扩展为 `left`、`right` 两组主从配对，配置四个串口、两路 RealSense 和独立标定目录。 |
| [robots/manipulator.py](lerobot/common/robot_devices/robots/manipulator.py) | 让新类型进入 Feetech 力矩控制、SO-100 位置控制预设、手动标定三个分支。复用既有的 `teleop_step`、`capture_observation`、`send_action`。 |
| [video_utils.py](lerobot/common/datasets/video_utils.py) | 将本分支默认视频编码器从 `libsvtav1` 改为 `libx264`，对应本地保存的 H.264 视频。此默认值影响其他机器人录制。 |
| [control_configs.py](lerobot/common/robot_devices/control_configs.py) | 原实验关闭了自动上传。公开版将 `push_to_hub` 默认设为 `false`，保留显式启用上传的选项。 |
| [tools](tools) | 提供相机枚举、双路预览和本地数据完整性检查，便于在接入机械臂前单独排查相机。 |

**公开版整理**　为避免原实验中的同名类覆盖单臂配置，将双臂类改名为 `So100BimanualRobotConfig`，保留注册名 `so100_jwj`。补齐 [Python 工厂入口](lerobot/common/robot_devices/robots/utils.py)，恢复普通 `so100` 的上游默认值，移除固定相机编号，增加端口与序列号检查、离线测试。整理后的版本已进行软件测试，尚未在原平台重新联调。

### 从四条臂到十二维动作

```text
左主臂 ACM0 ── left  ──▶ 左从臂 ACM1 ──▶ 通道 0–5
右主臂 ACM2 ── right ──▶ 右从臂 ACM3 ──▶ 通道 6–11
D435i ──▶ observation.images.D435i    D455 ──▶ observation.images.D455
```

每条总线独立使用 ID 1–6，排列为 `shoulder_pan`、`shoulder_lift`、`elbow_flex`、`wrist_flex`、`wrist_roll`、`gripper`。每侧是 5 个关节加 1 个夹爪通道。更换接线时改端口，保持左右顺序和相机键名一致。

1. `teleop_step(record_data=True)` 按同名键匹配主从臂，先读取两侧主臂，再分别向从臂写入目标位置。
2. `action` 保存从臂目标，`observation.state` 保存从臂实际反馈。两者都按先左后右拼接，不把主臂读数当作从臂实测值。
3. 两台 RealSense 分别异步读取彩色帧，`use_depth=False`。策略执行时，`send_action` 按左右臂各 6 个通道拆分命令。

## 运行与检查

以下示例使用 Linux、Python 3.11 和这个仓库的旧版接口。建议使用独立虚拟环境，避免和新版 LeRobot 混装。

```bash
git clone https://github.com/wenjiejiang0312/lerobot-so100-DualAcquisition.git
cd lerobot-so100-DualAcquisition
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[feetech,intelrealsense]' 'draccus==0.10.0' 'datasets>=2.19,<4' 'huggingface-hub>=0.27.1,<1'
python -m unittest tests.test_so100_jwj -v
ffmpeg -hide_banner -encoders | grep libx264
```

离线测试不连接设备，验证命令行注册、单双臂配置隔离、左右配对、观测与动作顺序，以及策略动作拆分。录制还需要系统中可用的 FFmpeg 和 `libx264` 编码器。

### 1. 单独检查相机和串口

```bash
python tools/list_realsense.py
read -rp "D435i serial: " SO100_D435I_SERIAL
read -rp "D455 serial: " SO100_D455_SERIAL
export SO100_D435I_SERIAL SO100_D455_SERIAL
python tools/preview_realsense.py
```

确认两个画面分别对应预期视角，按 `q` 退出预览以释放相机。下面是原平台的串口映射。请先核对本机设备，必要时用稳定的 `/dev/serial/by-id/` 路径替换。

```bash
export SO100_LEFT_LEADER=/dev/ttyACM0
export SO100_LEFT_FOLLOWER=/dev/ttyACM1
export SO100_RIGHT_LEADER=/dev/ttyACM2
export SO100_RIGHT_FOLLOWER=/dev/ttyACM3
```

### 2. 标定、遥操作与录制

先确认四条臂的身份、舵机 ID 和活动空间，再连接真机。首次连接会提示手动标定。每条臂的标定独立保存在 `.cache/calibration/so100_jwj/` 下，对应 `left_leader.json`、`left_follower.json`、`right_leader.json`、`right_follower.json`。显式执行 `--control.type=calibrate` 会删除所选旧标定再重做，已有标定请先备份。

```bash
python -m lerobot.scripts.control_robot --robot.type=so100_jwj \
  --control.type=teleoperate --control.fps=30 --control.teleop_time_s=15
```

先用短回合验证数据格式。把任务描述改成自己的实际任务，使用新的空路径，避免覆盖已有数据。

```bash
python -m lerobot.scripts.control_robot --robot.type=so100_jwj \
  --control.type=record --control.repo_id=local/dual_demo \
  --control.root=outputs/dual_demo --control.single_task="Move the block into the tray" \
  --control.fps=30 --control.num_episodes=1 --control.episode_time_s=15 \
  --control.play_sounds=false --control.push_to_hub=false

python tools/check_so100_dataset.py outputs/dual_demo --decode
```

检查脚本读取本地 v2.1 数据，核对 12 维字段名、数值有效性、帧索引、回合长度、编码及两个视角的帧数。去掉 `--decode` 可仅核对视频容器记录的帧数。它无法判断物体操作是否成功。

### 3. 接入模仿学习

使用 [上游训练入口](lerobot/scripts/train.py) 读取自己的数据。下例仅做小规模训练流程检查，运行前应先采集足够多且足够长的轨迹。示例步数与批量不代表当年的实验配置。

```bash
python -m lerobot.scripts.train --dataset.repo_id=local/dual_demo \
  --dataset.root=outputs/dual_demo --policy.type=act \
  --output_dir=outputs/train/dual_act --batch_size=2 --steps=100 --wandb.enable=false
```

切换 Diffusion Policy 时将 `--policy.type` 改为 `diffusion`，同时更换输出目录。核对图像裁剪区域能否覆盖左右操作空间。部署前检查模型与数据集的动作维度、归一化统计、左右顺序和相机键名是否一致。

## 来源与许可

本仓库为基于旧版 LeRobot 的独立工程快照，保留核心 Python 包、构建配置、测试用模拟设备和 [原许可证](LICENSE)。原版文档、示例及完整测试资源见 [上游 README](https://github.com/huggingface/lerobot/blob/8861546ad8d4929f6ff7e12420c5722a666eab11/README.md)。本项目没有修改 ACT 或 Diffusion Policy 的模型结构。
