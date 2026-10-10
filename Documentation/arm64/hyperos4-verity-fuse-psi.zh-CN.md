# polaris 4.19：fs-verity、存储挂载与 PSI 核对

本分支的根 Makefile 和用户 AK3 的 `CONFIG_IKCONFIG` 均表明内核实际为
Linux 4.19.325。**本次不套用 4.9 回移补丁，不修改 ROM 或数据分区。**
用户提供的 AK3 可从 `Image.gz-dtb` 提取出实际编译配置；不能仅凭
Logcat 把三类报错都归因于缺少内核开关，更不能据此保证修复黑屏。

| 项目 | 用户旧 AK3 中的事实 | 本轮 polaris 配置 |
| --- | --- | --- |
| fs-verity | `FS_VERITY=y`、内建签名和 SHA256 均已开启；ext4/F2FS 已接入 ioctl | 显式保留这些依赖，不做重复回移 |
| sdcardfs/FUSE | `SDCARD_FS=y`、`FUSE_FS=y` | 仅 polaris 关闭 sdcardfs，继续内建 FUSE |
| PSI/MEMCG | `PSI=y`、`PSI_DEFAULT_DISABLED=n`、`MEMCG=y`；旧命令行含 `cgroup_disable=pressure` | 显式保留 PSI/MEMCG，并使用此前新增的 polaris 专用 defconfig 移除该参数 |

本树 `fs/ext4/Makefile` 和 `fs/f2fs/Makefile` 都以 `CONFIG_FS_VERITY`
构建各自的 `verity.o`；不存在独立的 `CONFIG_EXT4_FS_VERITY` 或
`CONFIG_F2FS_FS_VERITY`。直接写入这两个不存在的名字不会启用任何实现。
`CONFIG_FS_VERITY` 选择 SHA256，`FS_VERITY_BUILTIN_SIGNATURES` 选择
签名验证依赖；polaris 片段也显式写明它们。

`FS_IOC_ENABLE_VERITY` 返回 `EOPNOTSUPP` 不等于内核没编译 fs-verity：
本树 ext4 ioctl 在 superblock 缺少 verity 特性时会直接返回该错误；
F2FS 的 ioctl 在文件系统缺少该特性时也如此，此外还可能有文件自身
不支持的条件。不能在内核里把该错误改成成功，也不能仅为消除日志
就原地改写、格式化用户数据文件系统。AOSP Android 14 的
`ResilientAtomicFile` 会捕获保护失败、记录错误，并继续其写入流程；
这条报错本身不是系统进程崩溃的证明。

参考 AOSP Android 14 `vold`，它在内核宣告支持 sdcardfs 且
`external_storage.sdcardfs` 属性允许时选择旧路径；禁用该文件系统后
可走非 sdcardfs 路径，但移植 ROM 的私有实现仍需实机验证。
`StorageManagerService` 的“unmounted due to system locked”是向调用方
报告锁定用户的模拟状态，不等于底层卷实际发生无限卸载。应同时观察
`vold` 的真实 mount/unmount、FUSE 服务状态和用户解锁事件。

`/proc/pressure/memory` 由已启用的系统级 PSI 提供。
`cgroup_disable=pressure` 会关闭 cgroup pressure 文件，不能据此认定
系统级 PSI 缺失，更不能直接证明 UMMS 的缓存回收或核心进程死亡由此产生。
`CONFIG_CMDLINE_EXTEND=y` 时引导器仍可能另传同名参数，须核对实机
`/proc/cmdline`。没有连续 kernel/pstore 与 LMKD/UMMS 决策链日志，
不推断“内存耗尽误判”或死锁根因。

## 构建与核对

兼容仓库工作流的设备片段解析器只处理 `CONFIG_X=y/m/n`，故 polaris
片段用 `CONFIG_SDCARD_FS=n`；字符串命令行由专用 defconfig 提供。
工作流的 defconfig 输入应为 `vendor/polaris-perf_defconfig`，config
输入应为 `vendor/xiaomi/polaris.config`。生成最终 `.config` 并执行
`olddefconfig` 之后、编译之前运行：

    bash scripts/hyperos4/check_polaris_config.sh out/.config

可选传入从实机只读保存的 `/proc/cmdline` 文件作为第二参数；脚本将拦截
运行时 `psi=0`、`cgroup_disable=pressure` 等禁用参数。该脚本只检查
最终配置和提供的命令行，不检查已经格式化的 ext4/F2FS superblock、
ROM 存储属性、触摸/显示或实际 PSI 数值。

本轮从 `vendor/polaris-perf_defconfig` 重新生成 4.19 配置后，自检通过；
Clang 12 构建 `Image.gz` 返回成功，脚本的 5 个宿主测试通过。旧 AK3 的
实际配置则因 `SDCARD_FS=y` 和 `cgroup_disable=pressure` 被自检拒绝。
上述编译未叠加 SukiSU/SUSFS/DroidSpace，也不是已刷机的 ROM 验证。

实机验证请只读采集 `/proc/cmdline`、`/proc/filesystems`、
`/proc/pressure/{cpu,memory,io}`、`/proc/mounts`、相关 `vold`/LMKD
与 kernel/pstore 日志。先保留可恢复的原 boot；不要为验证而格式化
`/data`、修改 verity 特性位或吞掉 ioctl 错误。

## 4.9 回移不适用于当前仓库

当前 **4.19** 树已有 `fs/verity/`、UAPI、ext4/F2FS ioctl 和文件系统
回调，故不产生 `fs: verity` 回移提交，也不能把给其他 4.9 源码的
补丁套到本树。未来如针对另一棵真正缺少该功能的 4.9 源码，应先固定
其精确基线，再成组审核
`fs/verity/`、VFS/UAPI、ext4/F2FS 的 ioctl、superblock 特性位与
`Kconfig`/`Makefile`，并验证旧数据镜像兼容性，而非复制目录后宣称可用。
