# 手掌传感器 ROM 配套（不由内核自动安装）

## 已证实的权限差异

参考 .32 包：file_contexts 已有
/sys/devices/virtual/touch/touch_dev/palm_sensor → vendor_sysfs_palm_sensor。
对 precompiled_sepolicy 执行 sesearch 的结果为：

    allow hal_sensors_default vendor_sysfs_palm_sensor:file {
        getattr ioctl lock map open read watch watch_reads
    };

但 sensors.touch.so 的 activate 以 O_RDWR 打开节点，再写入 1/0。
因此，若运行时使用该域和标签，当前策略不允许写入。
新增内核节点不能修正这一 ROM 侧缺口。不要改为 permissive 或放宽通用 sysfs。

## 给 ROM 维护者的精确改动

1. 将本目录 hal_sensors_palm.te 的单条规则合并进既有 vendor policy，
   使用 ROM 对应版本工具链重新编译、检查 neverallow/映射并打包。
   已存在的类型和读权限无需重复声明。运行时域若不同，应先核对，不能扩大到 domain。
2. 保留现有精确 file_contexts 条目；验证实际节点标签，不额外改成通用类型。
3. 核对传感器服务的 UID/GID。若是 system:system，在 ROM 实际加载的
   ueventd 配置中按 AOSP sysfs 格式添加/修正以下条目：

       /sys/devices/virtual/touch/touch_dev palm_sensor 0660 system system

   这只是针对 system:system 服务的示例，不应未经确认直接套到其他 UID。
   内核在驱动就绪、创建属性后发送 KOBJ_CHANGE，使 ueventd 可在延迟 probe 时
   应用权限和 restorecon，避免单次 on boot 命令抢在节点创建之前。
4. 正确处理镜像构建、签名/AVB；本仓库没有自动挂载、改写或刷入 ROM 的脚本。

AOSP 实现参考：
https://github.com/aosp-mirror/platform_system_core/blob/main/init/devices.cpp
（HandleUevent 对 add/change/bind/online 调用 FixupSysPermissions）。

## 运行验证

先只读检查进程域、服务身份和节点权限：

    adb shell ps -AZ
    adb shell ls -lZ /sys/class/touch/touch_dev/palm_sensor
    adb shell logcat -b all -d

不要把直接 cat 节点一直等待当成死机：无新事件时阻塞正是该 HAL 的约定。
不要让手工 cat 与 HAL 长期同时读取；事件是单消费流，会抢走 HAL 的事件。
不以 root 读写成功代替传感器服务域的权限测试。

由系统正常启用手掌传感器后，确认不再出现 open/write 拒绝或密集 poll 错误，
并测试覆盖/离开手掌、普通触控、多指、熄屏唤醒、关闭/重新启用、服务重启。
此配套未在设备部署，不能把源文件存在视为 ROM 已修复。
