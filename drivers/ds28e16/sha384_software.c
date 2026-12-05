/*******************************************************************************
* Copyright (C) 2017 Maxim Integrated Products, Inc., All Rights Reserved.
*
* Permission is hereby granted, free of charge, to any person obtaining a
* copy of this software and associated documentation files (the "Software"),
* to deal in the Software without restriction, including without limitation
* the rights to use, copy, modify, merge, publish, distribute, sublicense,
* and/or sell copies of the Software, and to permit persons to whom the
* Software is furnished to do so, subject to the following conditions:
*
* The above copyright notice and this permission notice shall be included
* in all copies or substantial portions of the Software.
*
* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS
* OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
* IN NO EVENT SHALL MAXIM INTEGRATED BE LIABLE FOR ANY CLAIM, DAMAGES
* OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
* ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
* OTHER DEALINGS IN THE SOFTWARE.
*
* Except as contained in this notice, the name of Maxim Integrated
* Products, Inc. shall not be used except as stated in the Maxim Integrated
* Products, Inc. Branding Policy.
*
* The mere transfer of this software does not imply any licenses
* of trade secrets, proprietary technology, copyrights, patents,
* trademarks, maskwork rights, or any other form of intellectual
* property whatsoever. Maxim Integrated Products, Inc. retains all
* ownership rights.
*******************************************************************************
*/
//  SHA3_HMAC - HMAC using SHA3-256
#include "ucl_sha3.h"
#include <linux/string.h>
#define SHA3_256_HMAC
#include "sha384_software.h"

//---------------------------------------------------------------------------
/// Compute HMAC using SHA3-256.
///
/// @param[in] key
/// buffer for key
/// @param[in] ken_len
/// length of key
/// @param[in] message
/// buffer for message
/// @param[in] msg_len
/// length of message
/// @param[out] mac
/// 32 byte output mac
///
/// Restrictions:
///  Key length limited to 32 bytes.
///  Message Length is limited to 512 bytes.
///
/// @return
/// TRUE - command successful @n
/// FALSE - command failed
///
int sha3_256_hmac(unsigned char *key, int key_len, unsigned char *message,
		  int msg_len, unsigned char *mac)
{
	ucl_sha3_ctx_t ctx;
	unsigned char pad[136];
	unsigned char inner[32];
	unsigned char result[32];
	int i, ret = 0;

	/* Preserve the stock supported domain; reject signed lengths before any
	 * conversion to size_t. Never publish a partial digest on failure.
	 */
	if (!key || !message || !mac || key_len < 0 || key_len > 136 ||
	    msg_len < 0 || msg_len > 512)
		return 0;

	memset(pad, 0x36, sizeof(pad));
	for (i = 0; i < key_len; i++)
		pad[i] ^= key[i];

	/* Stream both hashes instead of putting two 1-KiB concatenations and
	 * two oversized digests on the kernel stack.
	 */
	if (ucl_sha3_256_init(&ctx) ||
	    ucl_sha3_core(&ctx, pad, sizeof(pad)) ||
	    ucl_sha3_core(&ctx, message, msg_len) ||
	    ucl_sha3_finish(inner, &ctx))
		goto out;

	for (i = 0; i < 136; i++)
		pad[i] ^= 0x36 ^ 0x5c;
	if (ucl_sha3_256_init(&ctx) ||
	    ucl_sha3_core(&ctx, pad, sizeof(pad)) ||
	    ucl_sha3_core(&ctx, inner, sizeof(inner)) ||
	    ucl_sha3_finish(result, &ctx))
		goto out;

	memcpy(mac, result, sizeof(result));
	ret = 1;
out:
	memzero_explicit(&ctx, sizeof(ctx));
	memzero_explicit(pad, sizeof(pad));
	memzero_explicit(inner, sizeof(inner));
	memzero_explicit(result, sizeof(result));
	return ret;
}
