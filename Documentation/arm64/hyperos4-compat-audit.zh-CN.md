# HyperOS 4 .32 接口兼容核对

## 2026-10：实机原 boot 配置对照

用户提供的 `config` 与此前从洛雪原 boot 提取的配置 SHA-256 均为
`9fc08391e0848b377bcead919584393d1242c294f2dd8b2ee21207c02f21e367`。
配置头中的 5.15.207 是伪装版本；这里的源码实际为 4.19，不能整份照搬。
参考配置不是刷入本分支、再经工作流集成 SukiSU/SUSFS/DroidSpace 后的最终配置。

将 `sdm845-perf_defconfig`、`sdm845-common.config`、`polaris.config`
按顺序合并并运行 `olddefconfig`，与参考配置的 `scripts/diffconfig`
条目数从 151 降至 98。这里既包含工具链版本和本树没有的私有特性，
也包含不应仅凭开关不同就改动的调度、安全及文件系统实现。

随后又直接检查了用户提供的 `polaris-SukiSU-Non-GKI-AK3.zip`，
没有执行其中的脚本。压缩包校验通过，SHA-256 为
`c5efa733187de1fa0302b7f4edc588c27e2c8d504f7cc8d4d821f30c46b06dab`；
从 `Image.gz-dtb`（SHA-256
`b4fe4c80a1da135f5c5a36ae7845ff176bf8a65a66601085e9d2df5dd51a4075`）
提取到 6317 行实际编入的 `CONFIG_IKCONFIG` 配置，SHA-256 为
`a34fa9bb15eac24de37dcec331548eec192f050849e4d291a106fc540bec0184`。
该镜像为 4.19.325、Clang 12.0.1，`KSU=y`、`KSU_SUSFS=y`，
也有本分支的 polaris palm 开关。不能仅凭配置证明 DroidSpace
运行状态或 SELinux/触摸 HAL 在实机上正常。

这份**旧 AK3 的真实配置**与原 boot 相差 137 项；上面 151→98 是
当前源码本地基线/片段的比较，不是该 AK3 已经修好 39 项。
尤其要纠正初步推断：旧 AK3 中下列 IPC/cgroup/namespace/网络项
本来已经开启，本次写入 polaris 片段是让源码配置显式、稳定，不是
宣称它们在用户刷入的包里缺失。旧 AK3 真正仍不一致的是：

| 项目 | 洛雪原 boot | 旧 AK3 | 本分支 polaris 配置 |
| --- | --- | --- | --- |
| `CONFIG_CMDLINE` | `ramoops_memreserve=4M` | `cgroup_disable=pressure` | `ramoops_memreserve=4M` |
| `CONFIG_ZRAM_WRITEBACK` | 开 | 关 | 开 |
| `CONFIG_KFENCE` / `CONFIG_SCHEDSTATS` | 关 / 关 | 开 / 开 | 关 / 关 |
| `CONFIG_INPUT_QTI_HAPTICS` / `CONFIG_LEDS_QPNP_HAPTICS` | 关 / 开 | 开 / 关 | 关 / 开 |

旧 AK3 的触摸开关显示 polaris 片段至少有部分进入最终配置，
但其触觉驱动及命令行仍保留了基础 defconfig 的值。进一步核对当时
兼容仓库 `builtin` 工作流的 `configure-kernel.sh`（提交
`6bdbfde79d14c3f8877ac2e13a4010bdf918fc74`）：设备片段解析器
只接受 `CONFIG_X=y/m/n`，会跳过标准的 `# CONFIG_X is not set`
以及 `CONFIG_CMDLINE="..."` 字符串。原片段里恰好使用了这两种写法，
所以仅修改它而继续选用通用 defconfig 不能完成本次对齐。

现在将关闭项写为工作流可解析的 `CONFIG_X=n`，并新增
`vendor/polaris-perf_defconfig`，从基础 perf defconfig 与 polaris
片段生成，承载无法通过片段传入的 `CONFIG_CMDLINE` 字符串。
工作流保持不变；下一次构建须明确选择：

    defconfig: vendor/polaris-perf_defconfig
    config: vendor/xiaomi/polaris.config

只填写旧的 `vendor/sdm845-perf_defconfig` 则命令行仍可能保留
`cgroup_disable=pressure`。新 defconfig 经 `make vendor/polaris-perf_defconfig`
生成的配置，与“基础 perf defconfig + polaris.config”单独合并的
`olddefconfig` 输出在 `scripts/diffconfig` 下无差异。
同时显式保留 polaris 的内建 QCACLD Wi-Fi；以上值均按预期解析。
这个单独合并配置与原 boot 还有 99 项差异，含工具链和未集成的 KSU，
不能与旧 AK3 的 137 项直接作质量排名；与“基础 + 通用 + polaris”
的本地配置相比只差构建策略 `CC_WERROR`，工作流可另行控制它。

本次仅对 polaris 开启原 boot 已有、当前 4.19 Kconfig 也实际支持的接口：

- `SYSVIPC`、`POSIX_MQUEUE`；
- `CGROUP_PIDS`、`CGROUP_DEVICE`、`CGROUP_NET_PRIO`；
- `IPC_NS`、`PID_NS`、`USER_NS`；
- `DEVTMPFS`、`BRIDGE_NETFILTER`、`NF_TABLES`、`NETFILTER_XT_MATCH_ADDRTYPE`；
- `QCA_CLD_WLAN`，防止只合并 polaris 片段时失去内建 Wi-Fi；旧 AK3
  已经开启该项，因此它不是旧包 Wi-Fi 故障的已证实根因；
- `ZRAM_WRITEBACK`，仅提供原 boot 的可选 sysfs 能力，实际写回仍取决于
  ROM 是否配置有效的 backing device。

原 boot 关闭的 `KFENCE`、`SCHEDSTATS` 在本树的 perf defconfig 中打开，
现仅对 polaris 关闭这两项采样/调度调试功能，保留 pstore/ramoops 崩溃记录。
原 boot 还使用 QPNP LED 触觉驱动，旧 AK3 却选择了 QTI 触觉驱动；
现仅在 polaris 禁用后者并启用前者，不改其他机型。
原 boot 的 `CONFIG_CMDLINE` 仅有 `ramoops_memreserve=4M`；现移除本树为
polaris 追加的 `cgroup_disable=pressure`，避免在配置已启用 `PSI` 时又禁止
cgroup pressure 文件。`CONFIG_CMDLINE_EXTEND=y` 仍在，若引导器自己传入
同名禁用参数，运行时仍需以 `/proc/cmdline` 为准。

`USER_NS` 增加可用的容器能力，也增加攻击面；这是为对齐原 boot 而非
黑屏修复证明。`HZ=300`、`FUSE_BPF`、`KPROBES`、CFI/LTO、
`INIT_ON_ALLOC_DEFAULT_ON` 等差异未盲目调整：它们可能涉及不同的调度时序、
4.19 回移实现、工具链或安全策略。小米私有 MIUI/MIGT 等选项当前源码
缺失，写入配置也不会生成对应接口。作者只说“有些该关、有些该开”，
并未给出这些具体选项的清单。

新提供的 10-10 `日志.txt` 仅有 main/system、没有连续 kernel/pstore。
其中 `task_load_boost` 请求频繁失败，但原 boot 的资源表也将相关 ID
标记为不支持；不能据此伪造节点或映射到名字相似的调度接口。
日志没有确证随机黑屏/关机的内核栈，也没有证明网络验证会扫描内核缺口。
SELinux 的 `luo_daemon` entrypoint 拒绝仍属 ROM 文件标签问题；
TEE/密钥本轮不处理。

验证应以工作流**最终合并后的** `.config` 和刷机后 `/proc/cmdline` 为准。
还须只读核对 `/sys/fs/cgroup` 下 pressure 文件、
`/sys/block/zram0/backing_dev`、`/sys/class/touch/touch_dev/palm_sensor`
及重现时 pstore/kernel 日志；配置对齐本身不能保证这些接口可用，
也不能宣称黑屏已修复。

本地 Clang 12.0.5 完整 `Image.gz` 构建通过：使用基础 perf defconfig、
sdm845-common 和 polaris 片段，不包含工作流后续集成的 SukiSU/SUSFS。
构建中发现 TAS2557 音频驱动旧四字符 ioctl 类型常量使用有符号左移，
在音频子树自身 `-Werror` 下失败；仅把该常量标为 `unsigned`，
让 32 位回绕成为定义良好的运算，不改变 ioctl 编号。
宿主编译断言确认首尾两个命令仍为 `0xf53d3701`、`0xf53d3708`。
旧触摸驱动的 VLA 等警告仍存在，本轮未借此重写驱动。

## 后续更新：官方 4.9 palm 接口移植

在 PSI 修复 e3b2e749e 之后，找到与 ROM 一致的小米官方 dipper-q-oss 实现。
本轮已增加内核侧 palm 文本/阻塞接口、Synaptics F12 事件及 FT5X46 状态读取，
并在 polaris 配置启用。下面的“待修复”章节保留第一轮调查记录，
其中“本分支缺少节点”描述的是移植前状态；ROM 权限配套仍未部署。

官方来源均固定到 dcfb1676925aec83b06ae04fd8ca989ced75067c，根 Makefile
确认版本为 4.9.186：

- https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/dcfb1676925aec83b06ae04fd8ca989ced75067c/drivers/input/touchscreen/xiaomi/xiaomi_touch.c
- https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/dcfb1676925aec83b06ae04fd8ca989ced75067c/drivers/input/touchscreen/synaptics_dsx_force/synaptics_dsx_core.c
- https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/dcfb1676925aec83b06ae04fd8ca989ced75067c/drivers/input/touchscreen/ft5x46/ft5x46_ts.c

只移植 palm 链路，没有导入无实现的 misc ioctl、p_sensor 或整套驱动。
官方实现使用阻塞 sysfs read，正好对应此包 HAL 的 open/read/close 循环。
保留官方寄存器协议及现有 DT 参数，同时修正错误返回、事件同步、重复事件、
deactivate 唤醒、移除时退出等待和 touch 类重复创建等问题。
Synaptics reset/reinit 与两套驱动休眠恢复保持 palm 启用请求；
固件更新/安全触摸时不接受新的 Synaptics palm 配置写入。
普通指触的现有上报链路不替换，FT5X46 palm 读取失败仍允许普通触摸处理。

新开关仅对 MACH_XIAOMI_D5X 且两套驱动内建的配置可用，默认不影响其他机型。
旧温控、显示、电源 DTS、Wi-Fi、SELinux、PSI 与工作流没有改动。
“关闭一些/开启一些”性能项没有具体名称，不能由 OSS/LOS 缩写推导配置清单。

新增发现：参考包 hal_sensors_default 对 vendor_sysfs_palm_sensor 缺少 write，
实际 HAL 却使用 O_RDWR。因此内核编译成功不等于 enforcing 下传感器已可用；
见 [ROM 配套权限](hyperos4-rom/README.zh-CN.md)。未改写参考镜像或手机。

本轮验证：Clang 21 的新增桥接/两套触摸核心对象通过；Clang 12.0.5 的
已启用触摸子树与 PSI 对象编译通过。原有 FT5X46 VLA、固件更新 unused 变量
以及宿主 modpost const 警告未作为本轮修改内容。
宿主测试执行实际桥接 C，覆盖阻塞、真实事件、重复事件、失败透传、
信号中断、deactivate 唤醒、注销和重新注册；不模拟真实固件或 SELinux。
Clang 12 下新开关开启/关闭两种配置均完成触摸子树编译，关闭时 built-in.a
不含 xiaomi_palm.o，重新开启后确认该对象入库；最终输出配置恢复为开启。
checkpatch 新桥接的 0664 权限提示为沿用官方 ABI，保留并说明，
实际服务访问仍应由 ROM ueventd 与 SELinux 精确授权。
没有全量 boot/AK3 编译和实机验证，不能宣称黑屏已修复。

## 范围

目标：114514_kernel_xiaomi_sdm845 的 hyperos4-thermal-compat 分支。
基线：0153709c54678cb11b0a4f8482088152f4421d1d。
日志共 213596 行，10-09 23:08:58.219 至 23:11:48.187，包含 main/system，
不是完整 kernel/crash/pstore。参考包为 .32.XPCCNXM.D01_20261005.0000.00_17.0_cn。
不公开原始日志、ROM 镜像或厂商二进制。

只将证据充分、影响范围可控的 PSI 修复直接集成进内核。
其余问题标记待修复，不把诊断报告或建议冒充已经部署的修改。
错误次数不能单独证明温控关机；不更改温控阈值、电压、显示时序或 Wi-Fi。

## 已修复：系统 CPU PSI 输出格式

日志第 7877 行附近出现 Get cpu psi failed 和数组索引越界
（length=1; index=1）。内核原本仅输出 some；原 boot 与当前配置均有
CONFIG_PSI，重复启用配置不能解决。单行/双行解析不匹配与异常相符，
具体 Java 调用仍待设备验证。

现代 Linux 的系统级 CPU full 压力没有定义，接口返回全零：

    some avg10=... avg60=... avg300=... total=...
    full avg10=0.00 avg60=0.00 avg300=0.00 total=0

只在 psi_cpu_show 成功后追加第二行。不扩大 psi_show 循环：老版本
第二个 CPU 槽位是 PSI_NONIDLE，不是 CPU_FULL。扩大索引会误读统计。
内存/I/O、cgroup、触发器及 PSI 禁用返回值均不变。

依据 Linux v6.1 的文档与源码：

- https://github.com/torvalds/linux/blob/v6.1/Documentation/accounting/psi.rst
- https://github.com/torvalds/linux/blob/v6.1/kernel/sched/psi.c

## 待修复：触摸 HAL 缺失接口与无等待重试

QTI Sensors Touch HAL Module 在 23:10:52.116–23:10:53.573
记录 135317 次 poll 错误，紧邻电源键唤醒和 registerLargeAreaTouchSensor。

参考包 sensors.touch.so 的字符串和 AArch64 反汇编显示：

1. 固定读取 /sys/class/touch/touch_dev/palm_sensor。
2. activate 向节点写入 1/0。
3. 启用后反复 open/read/atoi/close，不使用 poll/epoll 等待 sysfs 通知；
   关闭时通过条件变量等待。
4. open/read 失败返回负数，Multi-HAL 错误路径立即 continue。

本分支缺少该节点；原 boot 可检出 palm_sensor 和节点创建失败提示。
AOSP Multi-HAL 的对应控制流解释了这类报错的密集重试：

- https://github.com/aosp-mirror/platform_hardware_libhardware/blob/main/modules/sensors/multihal.cpp
- 已核对文件 blob：f41d72fbc2e4e4534c9ae7280cb3a9fb5900b62d。

进一步找到 Xiaomi 官方 dipper-p-oss 的 palm 实现：

- https://github.com/MiCode/Xiaomi_Kernel_OpenSource/blob/dipper-p-oss/drivers/input/touchscreen/palm_sensor.c
- blob：01b60951e0694f97f0cb13beee97163bf77de86a。

但它使用 /dev/xiaomi_palm_sensor misc 设备、读取二进制整数，不同于
本 ROM 的 sysfs 文本接口，不能直接复制后宣称兼容。官方 Synaptics/FT5X46
源码提供了真实事件/寄存器参考，但仍需确认 polaris 触摸芯片、固件和原 boot
启停约定，并处理休眠、卸载、错误、并发读取及 SELinux/DAC 权限。

后续修复必须同时满足：

- 真实手掌事件来源，不伪造恒定成功，不盲用未知固件寄存器。
- 匹配 HAL 的阻塞读取/启停语义；只有 sysfs_notify 不足以阻止该 HAL 空转。
- HAL 对设备暂不可用有有界退避和恢复，不忙等、不阻塞其他传感器。
- 验证两种触摸驱动、熄屏唤醒、关闭时读取线程退出、服务重启。

本次没有替换 HAL，也没有植入未经验证的触摸寄存器写入。

## 待 ROM 侧修复：luo_daemon 标签

日志中 loadalgo 对 /system/bin/luo_daemon 有 entrypoint 拒绝，目标标签
为 u:object_r:system_file:s0，SELinux enforcing。参考 system 镜像内该文件
xattr 也确实如此；init.rc 指定 u:r:loadalgo:s0。策略已允许 loadalgo_exec
作为该域入口，不需要放宽所有 system_file。

ROM 构建侧应添加精确 file_contexts 映射，并在重建镜像时实际写入 xattr：

    /system/bin/luo_daemon    u:object_r:loadalgo_exec:s0

仅修改文本而不重打标签不够。还需检查该域现有权限是否符合服务用途、
后续 AVC、init 重试行为，以及镜像签名/AVB。不要强制 remount/chcon 只读分区，
不要在内核里按文件路径绕过 SELinux entrypoint 检查。
静态字符串指向屏幕色彩服务，没有证据把它直接认定为 Rust 温控服务。

## 仍需运行证据的其他问题

- task_load_boost 在此分支不存在。/proc/<pid>/sched_boost 不是同义接口，
  不按名字相似做别名或伪造成功。
- perfd 请求不存在的 soc:qcom,llccbw/cpubw devfreq 路径。参考包 common
  资源配置已有部分不支持标记，仍需检查目标覆盖、opcode、实际加载文件。
- FS_VERITY 已配置；磁盘特性位及挂载条件仍可令 ioctl 返回不支持。
  不自动格式化 data、不强制改磁盘特性、不吞掉错误。
- cgroup freezer 已实现；binder freeze 的 -11 是 EAGAIN，不等于 ioctl 缺失。
- adbd_auth socket、缺失 AIDL/HIDL 服务、Provider、APK 和框架初始化顺序
  属于 init/ROM/框架，不是增加 defconfig 或内核节点可以统一修复。
- HWC 圆角命令不支持，不足以作为修改显示时序、合成器或帧率的依据。

## 验证及限制

使用 sdm845-perf_defconfig、sdm845-common.config 和 polaris.config 合并配置，
编译 kernel/sched/psi.o。测试直接执行当前 C 函数的正常和错误路径。
本轮实际结果：

- Clang 21.1.8 的 AArch64 PSI 对象重新编译成功。
- 两项宿主测试通过，覆盖 some 数据保留、零 full 行、三种失败返回值和旧统计约束。
- checkpatch：0 errors、0 warnings；git diff --check 通过。
- 配置、DTS、温控、触摸、网络和 SELinux 路径与本轮基线完全一致。

没有完整内核/AK3 发布验证，没有刷机，也没有证明黑屏消失。
后续保留原 boot 恢复路径，对照 PSI 输出、传感器错误速率、HAL 启停、
文件标签与 AVC。不能将本报告作为全部错误已清除的验收凭据。
