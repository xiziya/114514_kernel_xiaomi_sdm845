# HyperOS 4 .32 接口兼容核对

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
