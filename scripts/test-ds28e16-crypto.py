#!/usr/bin/env python3
"""Check the real Maxim SHA3/HMAC sources against Python's independent oracle."""
import hashlib
import hmac
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


class BatteryHmacTests(unittest.TestCase):
    def test_stock_domain_and_invalid_lengths(self):
        with tempfile.TemporaryDirectory(prefix='everpal-hmac-') as temporary:
            tree = Path(temporary)
            # Only the kernel string header is replaced. Both cryptographic
            # implementations below are compiled from the actual port files.
            (tree/'linux').mkdir()
            (tree/'linux/string.h').write_text(
                '#include <string.h>\n'
                'static inline void memzero_explicit(void *p, size_t n) {\n'
                'volatile unsigned char *q = p; while(n--) *q++ = 0; }\n')
            (tree/'main.c').write_text(r'''
#include <stdio.h>
#include <string.h>
#include "sha384_software.h"
#include "ucl_sha3.h"
int main(void)
{
    static unsigned char key[137], message[513], mac[32];
    const int keys[] = {0, 1, 16, 32, 135, 136};
    const int lengths[] = {0, 1, 31, 32, 135, 136, 137, 272, 511, 512};
    unsigned int i, j, k;
    for (i=0; i<sizeof(key); i++) key[i] = (i * 17 + 3) & 255;
    for (i=0; i<sizeof(message); i++) message[i] = (i * 29 + 7) & 255;
    for (i=0; i<sizeof(keys)/sizeof(keys[0]); i++) {
        for (j=0; j<sizeof(lengths)/sizeof(lengths[0]); j++) {
            if (sha3_256_hmac(key, keys[i], message, lengths[j], mac) != 1) return 1;
            printf("%d %d ", keys[i], lengths[j]);
            for (k=0; k<sizeof(mac); k++) printf("%02x", mac[k]);
            puts("");
        }
    }
    memset(mac, 0xa5, sizeof(mac));
    if (sha3_256_hmac(key, -1, message, 1, mac) ||
        sha3_256_hmac(key, 137, message, 1, mac) ||
        sha3_256_hmac(key, 1, message, -1, mac) ||
        sha3_256_hmac(key, 1, message, 513, mac) ||
        sha3_256_hmac(NULL, 1, message, 1, mac) ||
        sha3_256_hmac(key, 1, NULL, 1, mac) ||
        sha3_256_hmac(key, 1, message, 1, NULL)) return 2;
    for (k=0; k<sizeof(mac); k++) if (mac[k] != 0xa5) return 3;
    {
        struct { unsigned char digest[64]; unsigned char guard[200]; } out;
        const int bits[] = {224, 256, 384, 512};
        int (*hashes[])(unsigned char *, unsigned char *, unsigned int) = {
            ucl_sha3_224, ucl_sha3_256, ucl_sha3_384, ucl_sha3_512
        };
        for (i=0; i<4; i++) {
            int digest_len = bits[i]/8;
            memset(&out, 0xa5, sizeof(out));
            if (hashes[i](out.digest, message, 137)) return 4;
            for (k=digest_len; k<sizeof(out.digest); k++)
                if (out.digest[k] != 0xa5) return 5;
            for (k=0; k<sizeof(out.guard); k++)
                if (out.guard[k] != 0xa5) return 6;
            printf("sha3 %d ", bits[i]);
            for (k=0; k<(unsigned int)digest_len; k++) printf("%02x", out.digest[k]);
            puts("");
        }
        if (!ucl_sha3_core(NULL, message, 1) ||
            !ucl_sha3_finish(mac, NULL)) return 7;
    }
    return 0;
}
''')
            driver = ROOT/'drivers/ds28e16'
            subprocess.run(['cc', '-std=gnu11', '-O2', '-Wall', '-Wextra',
                            '-Wframe-larger-than=1024', '-Werror',
                            *os.environ.get('EVERPAL_HOST_SANITIZERS', '').split(),
                            '-I'+str(tree), '-I'+str(driver),
                            str(driver/'sha384_software.c'), str(driver/'ucl_sha3.c'),
                            str(tree/'main.c'), '-o', str(tree/'check')], check=True)
            run = subprocess.run([str(tree/'check')], capture_output=True, text=True,
                                 timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)
            key = bytes((i*17+3)&255 for i in range(137))
            message = bytes((i*29+7)&255 for i in range(513))
            rows = run.stdout.splitlines()
            self.assertEqual(len(rows), 64)
            for row in rows:
                key_len, msg_len, digest = row.split()
                if key_len == 'sha3':
                    expected = getattr(hashlib, 'sha3_' + msg_len)(message[:137]).hexdigest()
                else:
                    expected = hmac.new(key[:int(key_len)], message[:int(msg_len)],
                                        hashlib.sha3_256).hexdigest()
                self.assertEqual(digest, expected, row)


if __name__ == '__main__':
    unittest.main(verbosity=2)
