#!/usr/bin/env python3
"""Run the actual palm bridge C with host mocks; not a hardware/SELinux test."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
source = (ROOT / 'drivers/input/touchscreen/xiaomi/xiaomi_palm.c').read_text()
source = '\n'.join(line for line in source.splitlines()
                   if not line.startswith('#include'))
stubs = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <unistd.h>
#include <stdatomic.h>
#include <time.h>
#define ERESTARTSYS 512
#define __init
#define THIS_MODULE NULL
#define PAGE_SIZE 4096
#define DEFINE_MUTEX(n) pthread_mutex_t n = PTHREAD_MUTEX_INITIALIZER
#define DEFINE_SPINLOCK(n) DEFINE_MUTEX(n)
#define DECLARE_WAIT_QUEUE_HEAD(n) int n
#define mutex_lock(n) assert(pthread_mutex_lock(n) == 0)
#define mutex_unlock(n) assert(pthread_mutex_unlock(n) == 0)
#define spin_lock_irqsave(n, f) do { (f) = 0; mutex_lock(n); } while (0)
#define spin_unlock_irqrestore(n, f) do { (void)(f); mutex_unlock(n); } while (0)
#define READ_ONCE(v) __atomic_load_n(&(v), __ATOMIC_ACQUIRE)
#define wake_up_interruptible(n) ((void)(n))
static atomic_int interrupted;
#define wait_event_interruptible(q, cond) ({ \
    (void)(q); \
    while (!(cond) && !atomic_load(&interrupted)) usleep(1000); \
    atomic_load(&interrupted) ? -ERESTARTSYS : 0; })
#define scnprintf snprintf
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define subsys_initcall(f)
struct class { int unused; };
struct device { int kobj; };
#define KOBJ_CHANGE 1
static int kobject_uevent(void *k, int action) { return 0; }
struct device_attribute { int unused; };
#define DEVICE_ATTR(n, mode, show, store) struct device_attribute dev_attr_##n
static struct class test_class;
static struct device test_device;
static int create_error;
static struct class *class_create(void *module, const char *name)
{ assert(!strcmp(name, "touch")); return &test_class; }
static void class_destroy(struct class *c) { }
static struct device *device_create(struct class *c, void *p, int num,
                                   void *data, const char *name)
{ assert(!strcmp(name, "touch_dev")); return &test_device; }
static int device_create_file(struct device *d, struct device_attribute *a)
{ return create_error; }
static void device_remove_file(struct device *d, struct device_attribute *a) { }
static int kstrtouint(const char *s, int base, unsigned int *v)
{
    char *end;
    unsigned long n;
    if (*s == '-') return -EINVAL;
    errno = 0;
    n = strtoul(s, &end, base);
    if (end == s || (*end && strcmp(end, "\n"))) return -EINVAL;
    if (errno || n > UINT_MAX) return -ERANGE;
    *v = n;
    return 0;
}
'''
tests = r'''
static int panel, other_panel, hardware_error, writes;
static bool inject_event;
static int hardware_set(void *ctx, bool on)
{
    assert(ctx == &panel);
    writes++;
    if (inject_event) xiaomi_palm_report(ctx, true);
    return hardware_error;
}
static atomic_int done;
static ssize_t read_result;
static char sample[32];
static void *reader(void *unused)
{
    read_result = palm_sensor_show(palm_device, NULL, sample);
    atomic_store(&done, 1);
    return NULL;
}
static pthread_t start_reader(void)
{
    pthread_t t;
    atomic_store(&done, 0);
    memset(sample, 0, sizeof(sample));
    assert(pthread_create(&t, NULL, reader, NULL) == 0);
    usleep(30000);
    assert(!atomic_load(&done));
    return t;
}
static void join(pthread_t t)
{
    struct timespec deadline;
    clock_gettime(CLOCK_REALTIME, &deadline);
    deadline.tv_sec += 2;
    assert(pthread_timedjoin_np(t, NULL, &deadline) == 0);
}
int main(void)
{
    pthread_t t;
    assert(xiaomi_palm_init() == 0);
    assert(xiaomi_palm_class() == &test_class);
    assert(xiaomi_palm_register(NULL, hardware_set) == -EINVAL);
    create_error = -ENOMEM;
    assert(xiaomi_palm_register(&panel, hardware_set) == -ENOMEM);
    assert(provider == NULL && removed);
    create_error = 0;
    assert(xiaomi_palm_register(&panel, hardware_set) == 0);
    assert(xiaomi_palm_register(&other_panel, hardware_set) == -EBUSY);
    assert(palm_sensor_store(NULL, NULL, "x", 1) == -EINVAL);
    assert(palm_sensor_store(NULL, NULL, "2", 1) == -EINVAL);
    assert(writes == 0);
    hardware_error = -EIO;
    assert(palm_sensor_store(NULL, NULL, "1", 1) == -EIO);
    assert(!enabled && !pending);
    hardware_error = 0;
    assert(palm_sensor_store(NULL, NULL, "1\n", 2) == 2);
    t = start_reader();
    xiaomi_palm_report(&other_panel, true);
    assert(!pending);
    xiaomi_palm_report(&panel, true);
    join(t);
    assert(read_result == 2 && !strcmp(sample, "1\n"));
    xiaomi_palm_report(&panel, true);
    assert(!pending); /* identical samples must not spin */
    t = start_reader();
    assert(palm_sensor_store(NULL, NULL, "0", 1) == 1);
    join(t);
    assert(read_result == 2 && !strcmp(sample, "0\n"));
    assert(palm_sensor_store(NULL, NULL, "0", 1) == 1);
    assert(!pending); /* repeated disable must not create an event stream */
    t = start_reader();
    atomic_store(&interrupted, 1);
    join(t);
    assert(read_result == -ERESTARTSYS);
    atomic_store(&interrupted, 0);
    t = start_reader();
    xiaomi_palm_unregister(&other_panel);
    assert(!atomic_load(&done));
    xiaomi_palm_unregister(&panel);
    join(t);
    assert(read_result == -ENODEV);
    assert(palm_sensor_store(NULL, NULL, "1", 1) == -ENODEV);
    assert(xiaomi_palm_register(&panel, hardware_set) == 0);
    inject_event = true;
    assert(palm_sensor_store(NULL, NULL, "1", 1) == 1);
    assert(pending); /* preserve sample during firmware enable */
    xiaomi_palm_unregister(&panel);
    puts("PASS: palm blocking/event/error/deactivate/unregister ABI tests");
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='palm-abi-') as directory:
    path = Path(directory)
    (path / 'test.c').write_text(stubs + source + tests)
    compiler = shlex.split(os.environ.get('HOSTCC', 'cc'))
    subprocess.run(compiler + ['-std=gnu11', '-Wall', '-Wextra', '-Werror',
        '-Wno-unused-parameter', '-Wno-sign-compare', '-pthread', str(path / 'test.c'),
        '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test')], check=True, timeout=15)
