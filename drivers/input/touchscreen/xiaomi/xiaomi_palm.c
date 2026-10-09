// SPDX-License-Identifier: GPL-2.0-only
/*
 * Palm-only port of Xiaomi's dipper-q-oss xiaomi_touch.c sysfs ABI.
 * Original interface: Xiaomi Kernel OpenSource, commit
 * dcfb1676925aec83b06ae04fd8ca989ced75067c.
 * Do not expose unsupported touchfeature ioctls or a dummy proximity sensor.
 */
#include <linux/init.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/spinlock.h>
#include <linux/wait.h>
#include "xiaomi_palm.h"

/* Built-in, one physical panel. The class also owns touch_suspend_notify. */
static struct class *palm_class;
static struct device *palm_device;
static DEFINE_MUTEX(provider_lock);
static DEFINE_MUTEX(ops_lock);
static DEFINE_SPINLOCK(event_lock);
static DECLARE_WAIT_QUEUE_HEAD(palm_wait);
static void *provider;
static int (*set_palm_enabled)(void *, bool);
static bool enabled, value, pending, removed = true;

struct class *xiaomi_palm_class(void)
{
	return palm_class;
}

void xiaomi_palm_report(void *context, bool sample)
{
	unsigned long flags;

	spin_lock_irqsave(&event_lock, flags);
	if (provider == context && !removed && value != sample) {
		value = sample;
		if (enabled) {
			pending = true;
			wake_up_interruptible(&palm_wait);
		}
	}
	spin_unlock_irqrestore(&event_lock, flags);
}

static ssize_t palm_sensor_show(struct device *dev,
		struct device_attribute *attr, char *buf)
{
	unsigned long flags;
	bool sample;
	int ret;

	/* The vendor HAL uses open/read/close, not poll(2). */
	for (;;) {
		ret = wait_event_interruptible(palm_wait,
				READ_ONCE(pending) || READ_ONCE(removed));
		if (ret)
			return ret;
		spin_lock_irqsave(&event_lock, flags);
		if (removed) {
			spin_unlock_irqrestore(&event_lock, flags);
			return -ENODEV;
		}
		if (pending) {
			sample = value;
			pending = false;
			spin_unlock_irqrestore(&event_lock, flags);
			return scnprintf(buf, PAGE_SIZE, "%u\n", sample);
		}
		spin_unlock_irqrestore(&event_lock, flags);
	}
}

static ssize_t palm_sensor_store(struct device *dev,
		struct device_attribute *attr, const char *buf, size_t count)
{
	unsigned long flags;
	unsigned int input;
	int ret;

	ret = kstrtouint(buf, 10, &input);
	if (ret)
		return ret;
	if (input > 1)
		return -EINVAL;

	mutex_lock(&ops_lock);
	if (!set_palm_enabled) {
		ret = -ENODEV;
		goto out;
	}
	/* Serialize provider lifetime; propagate firmware failures to userspace. */
	ret = set_palm_enabled(provider, input);
	if (ret)
		goto out;

	spin_lock_irqsave(&event_lock, flags);
	if (enabled && !input) {
		/* One release wakes an outstanding read on deactivate, not a loop. */
		value = false;
		pending = true;
		wake_up_interruptible(&palm_wait);
	}
	if (!enabled && input && value) {
		/* Preserve a real event arriving during the enable transaction. */
		pending = true;
		wake_up_interruptible(&palm_wait);
	}
	enabled = input;
	spin_unlock_irqrestore(&event_lock, flags);
out:
	mutex_unlock(&ops_lock);
	return ret ? ret : count;
}

static DEVICE_ATTR(palm_sensor, 0664, palm_sensor_show, palm_sensor_store);

int xiaomi_palm_register(void *context, int (*set_enabled)(void *, bool))
{
	unsigned long flags;
	int ret;

	if (!context || !set_enabled)
		return -EINVAL;
	if (IS_ERR_OR_NULL(palm_device))
		return -ENODEV;

	mutex_lock(&provider_lock);
	mutex_lock(&ops_lock);
	if (provider) {
		ret = -EBUSY;
		goto out;
	}
	spin_lock_irqsave(&event_lock, flags);
	provider = context;
	removed = false;
	pending = false;
	value = false;
	enabled = false;
	spin_unlock_irqrestore(&event_lock, flags);
	set_palm_enabled = set_enabled;
	ret = device_create_file(palm_device, &dev_attr_palm_sensor);
	if (ret) {
		set_palm_enabled = NULL;
		spin_lock_irqsave(&event_lock, flags);
		provider = NULL;
		removed = true;
		spin_unlock_irqrestore(&event_lock, flags);
	} else {
		/* Let ueventd apply the ROM's sysfs owner/mode after late probe. */
		kobject_uevent(&palm_device->kobj, KOBJ_CHANGE);
	}
out:
	mutex_unlock(&ops_lock);
	mutex_unlock(&provider_lock);
	return ret;
}

void xiaomi_palm_unregister(void *context)
{
	unsigned long flags;

	mutex_lock(&provider_lock);
	mutex_lock(&ops_lock);
	if (provider != context) {
		mutex_unlock(&ops_lock);
		mutex_unlock(&provider_lock);
		return;
	}
	set_palm_enabled = NULL;
	spin_lock_irqsave(&event_lock, flags);
	provider = NULL;
	removed = true;
	enabled = false;
	wake_up_interruptible(&palm_wait);
	spin_unlock_irqrestore(&event_lock, flags);
	mutex_unlock(&ops_lock);
	/* Never wait for sysfs readers while holding a lock used by store(). */
	device_remove_file(palm_device, &dev_attr_palm_sensor);
	mutex_unlock(&provider_lock);
}

static int __init xiaomi_palm_init(void)
{
	int ret;

	palm_class = class_create(THIS_MODULE, "touch");
	if (IS_ERR(palm_class))
		return PTR_ERR(palm_class);
	palm_device = device_create(palm_class, NULL, 0, NULL, "touch_dev");
	if (IS_ERR(palm_device)) {
		ret = PTR_ERR(palm_device);
		class_destroy(palm_class);
		palm_class = ERR_PTR(ret);
		return ret;
	}
	return 0;
}
subsys_initcall(xiaomi_palm_init);
