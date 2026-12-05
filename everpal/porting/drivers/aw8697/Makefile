# SPDX-License-Identifier: GPL-2.0-only
# Keep private ringbuffer symbols in the same module as their callers. The
# same directory is used by the standalone module check and by the integrated
# kernel tree, so honor the kernel configuration when Kbuild enters it from
# drivers/input/misc/.
obj-$(CONFIG_EVERPAL_AW8697_HAPTIC) += aw8697-haptic.o
aw8697-haptic-y := aw8697.o ringbuffer.o
