/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _XIAOMI_PALM_H
#define _XIAOMI_PALM_H

#include <linux/device.h>

#ifdef CONFIG_TOUCHSCREEN_XIAOMI_POLARIS_PALM
struct class *xiaomi_palm_class(void);
int xiaomi_palm_register(void *context, int (*set_enabled)(void *, bool));
void xiaomi_palm_unregister(void *context);
void xiaomi_palm_report(void *context, bool value);
#else
static inline void xiaomi_palm_report(void *context, bool value) { }
static inline void xiaomi_palm_unregister(void *context) { }
#endif

#endif
