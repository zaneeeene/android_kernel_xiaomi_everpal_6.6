# SPDX-License-Identifier: GPL-2.0-or-later
# CI checks the complete controller and links it against matching BSP providers.
ccflags-y += -I$(srctree)/drivers/input/touchscreen
ifdef CONFIG_EVERPAL_NT36672C
obj-$(CONFIG_EVERPAL_NT36672C) += nt36672c-everpal.o
else
obj-m += nt36672c-everpal.o
endif
nt36672c-everpal-y := nt36xxx.o nt36xxx_fw_update.o nt36xxx_ext_proc.o nt36xxx_mp_ctrlram.o
