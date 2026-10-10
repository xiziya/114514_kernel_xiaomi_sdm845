# 小米 MIX 2S HyperOS 4 兼容内核

本分支为 hyperos4-thermal-compat，不是 hyperos4-thermal-compat-pre。
温控基线为 0153709c54678cb11b0a4f8482088152f4421d1d，随后增量修复。
保留既有温控、显示、Wi-Fi、SELinux 检查和工作流集成方式。

## 原 boot 配置对齐（2026-10）

洛雪原 boot 的配置与用户提供的实机 `config` 相同。已在 polaris
专用配置中补开 IPC、cgroup、namespace、网络过滤及 zram writeback
等原 boot 具备的接口；按原 boot 关闭 KFENCE、SCHEDSTATS，
选择 QPNP LED 而非 QTI 触觉驱动，并移除 `cgroup_disable=pressure`，
保留 pstore/ramoops。polaris 片段也显式启用内建 QCACLD，避免缺少
通用片段时漏掉 Wi-Fi。合并配置经 `olddefconfig` 验证后生效。

兼容仓库当前工作流对设备 `.config` 片段只解析 `y/m/n`，不读取
`CONFIG_CMDLINE` 等字符串；故本分支新增 polaris 专用 defconfig。
下次运行工作流时请使用以下两个输入，**不要继续选通用
`vendor/sdm845-perf_defconfig`**，否则命令行的 cgroup pressure 禁用项
可能仍然存在：

    defconfig: vendor/polaris-perf_defconfig
    config: vendor/xiaomi/polaris.config

工作流文件本身未改。关闭项在设备片段中写成 `CONFIG_X=n`，使该
工作流能够正确解析；专用 defconfig 保存其无法解析的字符串配置。

已从用户提供的旧 AK3 中提取实际编入的配置：IPC/cgroup 等大部分选项
**本来已经开启**，真正未对齐的是 zram writeback、上述调试/触觉开关
及内核命令行。本轮改动不应被描述为旧包缺少全部这些接口。
“perf defconfig + 通用 + polaris”本地配置的差异由 151 项降至 98 项；
“perf defconfig + polaris”单独合并时为 99 项，旧 AK3 与原 boot 则有
137 项差异，三者不是同一编译配置。

这不是把伪装为 5.15 的配置整体复制到 4.19。仍有工具链、源码缺失的
小米私有功能及需实机证据才能决定的开关；SukiSU/SUSFS/DroidSpace
由工作流后续集成，还须核对最终产物的 `.config`。现有日志不足以证明
随机黑屏原因或宣称已修复。具体开/关项、剩余差异和运行时核对方法见
[接口核对报告](Documentation/arm64/hyperos4-compat-audit.zh-CN.md)。

## 4.19 fs-verity、FUSE 与 PSI 配置核对

本仓库实际为 Linux 4.19.325，已有 `fs/verity/` 和 ext4/F2FS 接口，
不需要套用 4.9 回移补丁。用户旧 AK3 也已编入 fs-verity、FUSE、PSI 和
MEMCG；本分支仅针对 polaris 固定这些配置、关闭 sdcardfs，并用上述专用
defconfig 去掉 `cgroup_disable=pressure`。这不能单凭日志证明已解决
`EOPNOTSUPP`、存储状态变化、进程死亡或随机黑屏。

在所有配置片段合并且 `olddefconfig` 完成后、编译前核对最终配置：

    bash scripts/hyperos4/check_polaris_config.sh out/.config

可选第二参数为实机保存的 `/proc/cmdline` 文件，用于检查引导器另传的
PSI/cgroup 禁用参数。详见[4.19 存储与压力配置报告](Documentation/arm64/hyperos4-verity-fuse-psi.zh-CN.md)。

## 最新：小米官方 4.9 手掌传感器移植

已参考小米官方 dipper-q-oss 的 SDM845 Android 10 代码，将
/sys/class/touch/touch_dev/palm_sensor 的阻塞文本接口和 Synaptics/FT5X46
事件链路移植到本分支。不是先前找到的 dipper-p-oss misc 二进制接口，
也没有整套替换触摸驱动或添加虚假的 touchfeature ioctl。

开关为 CONFIG_TOUCHSCREEN_XIAOMI_POLARIS_PALM，仅在 polaris 配置开启，
依赖两套内建触摸驱动；其他机型默认关闭。采用官方寄存器协议，保留原 DT
参数，不自行编造掌压阈值。增加错误透传、休眠恢复、移除唤醒及并发保护。

**内核侧移植不等于当前 ROM 已完整可用。** 参考包已有节点标签，但其
hal_sensors_default 策略只允许读取，HAL 的 activate 却会读写打开节点。
enforcing 下还需 ROM 侧的精确写权限及 DAC 属主/模式配套，不能靠内核
绕过 SELinux。配套源码与说明见
[ROM 配套权限](Documentation/arm64/hyperos4-rom/README.zh-CN.md)。
这些配套文件不由内核构建或 AK3 自动安装；未修改你的 ROM 镜像。

已有源代码编译和宿主状态机测试，仍需实机核对固件、权限与熄屏唤醒。
没有宣称黑屏根因已确定或已解决。大佬提到的其他性能开关仍需具体名称，
本轮没有关闭温控/性能服务，也没有盲目复制一套官方 defconfig。

## 2026-10 接口核对

参考包：OS4.0.0.32.XPCCNXM.D01_20261005.0000.00_17.0_cn。
用户确认只替换过内核，没有另外替换 system/vendor 或修改服务权限。

本次实际修复：系统级 /proc/pressure/cpu 增加现代 Linux 定义的零值
full 行，解决旧版单行输出与新用户空间双行解析预期之间的 ABI 差异。
不更改 PSI 计数、调度、cgroup PSI 或触发器语义。
这不是完整 CPU_FULL 统计回移，也不能宣称全部报错或随机黑屏已修复。

第一轮已定位的问题（触摸接口现已增加，ROM 配套仍未部署）：

- 触摸 HAL 要求 /sys/class/touch/touch_dev/palm_sensor，原分支缺少该接口。
  原 boot 有对应字符串；日志约 1.46 秒内记录了 135317 次 poll 错误。
  需要真实触摸固件事件及正确的阻塞读取，不能用恒定返回 0 的假节点代替。
- ROM 的 /system/bin/luo_daemon 标签是 system_file，但 init 指定的
  loadalgo 域已有 loadalgo_exec 入口策略；正确修复归属 ROM 文件标签，
  不是给所有 system_file 开放执行入口，也不是改为 SELinux 宽容。
- perfd 请求不存在的 WALT/devfreq 资源；参考包已有部分不支持标记，
  仍需查清目标资源覆盖和调用链，不能盲目添加无效配置。

详见 [接口核对报告](Documentation/arm64/hyperos4-compat-audit.zh-CN.md)。

## 验证

在 WSL/Linux 仓库根目录运行：

    python3 scripts/hyperos4/test_psi_abi.py
    python3 scripts/hyperos4/test_palm_abi.py
    git diff --check

测试提取当前 psi_cpu_show 的 C 函数体，用宿主 C 编译器执行正常输出、
失败不追加输出和回归约束；不等同于手机上的运行验证。
另对 polaris 合并配置编译 PSI 和触摸对象，详情见报告。
没有发布新 boot/AK3，也没有改写参考 ROM 或手机分区。

自行构建刷入后可只读检查：

    adb shell cat /proc/pressure/cpu

PSI 启用时应为 some 行加 full 全零行；PSI 关闭时保留原有错误行为，
不伪造成功。旧应用读取第一行的方式保持可用。
