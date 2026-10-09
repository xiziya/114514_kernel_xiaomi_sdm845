#!/usr/bin/env python3
"""Execute the actual psi_cpu_show body with minimal seq_file test stubs."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / 'kernel/sched/psi.c').read_text()


def function(signature):
    start = SOURCE.index(signature)
    body = SOURCE.index('{', start)
    depth = 1
    end = body + 1
    while depth:
        depth += (SOURCE[end] == '{') - (SOURCE[end] == '}')
        end += 1
    return SOURCE[start:end]


class PsiAbiTest(unittest.TestCase):
    def test_cpu_output_and_error_propagation(self):
        stub = r'''
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
struct seq_file { char output[1024]; };
struct psi_group { int unused; };
enum psi_res { PSI_IO, PSI_MEM, PSI_CPU };
static struct psi_group psi_system;
static int result, calls;
static const char *some =
    "some avg10=1.23 avg60=4.56 avg300=7.89 total=987654321\n";
static void seq_puts(struct seq_file *m, const char *s)
{
    assert(strlen(m->output) + strlen(s) < sizeof(m->output));
    strcat(m->output, s);
}
static int psi_show(struct seq_file *m, struct psi_group *group, enum psi_res res)
{
    assert(group == &psi_system);
    assert(res == PSI_CPU);
    calls++;
    if (!result)
        seq_puts(m, some);
    return result;
}
'''
        main = r'''
int main(void)
{
    struct seq_file m = {{0}};
    const int errors[] = {-EOPNOTSUPP, -EINVAL, -EIO};
    unsigned int i;
    assert(psi_cpu_show(&m, NULL) == 0);
    assert(calls == 1);
    assert(strcmp(m.output,
        "some avg10=1.23 avg60=4.56 avg300=7.89 total=987654321\n"
        "full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n") == 0);
    for (i = 0; i < sizeof(errors) / sizeof(errors[0]); i++) {
        memset(&m, 0, sizeof(m));
        calls = 0;
        result = errors[i];
        assert(psi_cpu_show(&m, NULL) == result);
        assert(calls == 1);
        assert(m.output[0] == 0);
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='psi-abi-') as directory:
            path = Path(directory)
            test = path / 'test.c'
            test.write_text(stub + function('static int psi_cpu_show(') + main)
            compiler = shlex.split(os.environ.get('HOSTCC', 'cc'))
            subprocess.run(compiler + ['-std=c99', '-Wall', '-Wextra', '-Werror',
                '-Wno-unused-parameter', str(test), '-o', str(path / 'test')],
                check=True)
            subprocess.run([str(path / 'test')], check=True)

    def test_old_accounting_and_non_cpu_readers_unchanged(self):
        generic = function('int psi_show(')
        self.assertIn('full < 2 - (res == PSI_CPU)', generic)
        self.assertNotIn('full avg10=0.00', generic)
        for resource in ('io', 'memory'):
            self.assertNotIn('seq_puts', function('static int psi_' + resource + '_show('))


if __name__ == '__main__':
    unittest.main(verbosity=2)
