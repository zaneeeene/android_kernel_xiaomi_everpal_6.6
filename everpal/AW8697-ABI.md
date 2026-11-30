# AW8697 published userspace ABI audit

Source: Xiaomi-MT6833/kernel_xiaomi_evergo at
`b11b1d0b968ed95f2495e568b6c098bf92dcb18d`,
`drivers/misc/aw8697_haptic/aw8697.h` and `aw8697.c`. The imported header is
preserved in tooling commit `d292f96`; current copies are in `drivers/aw8697`.
This audit describes source definitions. Device userspace traces and a working
ioctl implementation have not been obtained.

## Published ioctl numbers

The header uses magic `'h'` and `_IOWR` for all seven commands. Commands 1 and 2
use **pointer types** as `_IOWR`'s third argument, so the encoded size is the
pointer size. Each pointed-to sequence structure actually holds eight bytes.
Commands 3–7 encode a four-byte unsigned integer.

For ARM64 and ARM EABI's generic ioctl encoding:

| Command | Number | ARM64 encoded value | 32-bit ARM encoded value | Defined data |
| --- | --- | --- | --- | --- |
| SET_QUE_SEQ | 1 | `0xc0086801` | `0xc0046801` | Eight unsigned byte indices |
| SET_SEQ_LOOP | 2 | `0xc0086802` | `0xc0046802` | Eight unsigned byte loop values |
| PLAY_QUE_SEQ | 3 | `0xc0046803` | `0xc0046803` | unsigned int |
| SET_BST_VOL | 4 | `0xc0046804` | `0xc0046804` | unsigned int |
| SET_BST_PEAK_CUR | 5 | `0xc0046805` | `0xc0046805` | unsigned int |
| SET_GAIN | 6 | `0xc0046806` | `0xc0046806` | unsigned int |
| PLAY_REPEAT_SEQ | 7 | `0xc0046807` | `0xc0046807` | unsigned int |

These values follow `(3 << 30) | (size << 16) | ('h' << 8) | number`.
They describe the published header; none establishes the actual argument-passing
convention used by a particular vendor HAL. `_IOWR` suggests pointed-to data,
but the source switch has no implemented cases to confirm scalar handling.

Do not replace the pointer types with structures in the old command definitions:
that would change the 32-bit command numbers. A compatibility implementation
must recognize exact existing encodings and translate user pointers explicitly.
The current file_operations has no compat_ioctl callback. Commands with matching
native/compat numbers also need a deliberate compat dispatch path.

Before implementing commands, establish argument handling and hardware operations
from an attributed working implementation or userspace evidence. Check register
limits, waveform/loop ranges, interaction with input FF and RTP, locking and I2C
error propagation. Do not claim success for an unsupported operation.

## Existing raw misc read/write protocol

The source also exposes a separate byte protocol through read/write:

- Write `[0, register]` selects the starting register for later reads.
- Write `[1, register, byte0, ...]` writes consecutive registers.
- Read returns consecutive register bytes from the selected register.

The register and command state currently belong to the device, so independent
open files can change each other's selected command/register. `open` stores a
global device pointer, and its module reference does not keep devm-managed
device state alive after I2C unbind.

Additional source defects to correct with the file-lifetime work:

- A zero-length write still dereferences `pbuff[0]` after a zero-size allocation.
- Failed copy_from_user returns a successful length and leaks the allocation.
- Read allocation/copy errors, malformed commands and I2C errors can be reported
  as successful full transfers.
- Counts use size_t while loops use int. Unbounded lengths can wrap register
  addresses or overflow loop counters; transfers need limits consistent with
  the hardware's eight-bit register addresses.
- Publication happens before the global pointer and ringbuffer are initialized;
  remove does not deregister the misc node or coordinate existing open files.

Fix publication, per-open ownership and unbind lifetime before exercising these
interfaces on hardware. Compile/link checks cannot validate these behaviors.
