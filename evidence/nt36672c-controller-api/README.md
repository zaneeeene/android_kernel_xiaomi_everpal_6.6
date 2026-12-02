# NT36672C controller API prerequisite evidence

`sources.json` pins seven original Git blobs and their byte sizes. All seven
were independently hashed with Git's blob header and matched the API identity.
They are evidence; none is installed as a kernel controller replacement.

The stock SPI client selects MSB-first RX/TX and chip-select setup/hold/idle
values 30/25/5. Stock `mtk_spi_prepare_transfer` writes each nonzero value,
minus one, into its controller-clock-count register field. These values are
not nanosecond durations. Both pinned 6.6 controller implementations instead
use spi_device.cs_setup/cs_hold/cs_inactive through spi_delay_to_ns and the
controller clock. Copying 30/25/5 directly into nanosecond delay fields changes
the programmed timing; the real board clock and resulting registers must be
established before choosing the conversion.

The ACK platform-data header has only sample_sel/tick_delay. The external BSP
header additionally retains the three deprecated timing members, but drops the
separate RX/TX bit-order members. Its controller sets both bit orders through
SPI_LSB_FIRST. The BSP error-dump function spi_dump_config contains BUG_ON for
any nonzero deprecated timing member. Its Kbuild selection is
CONFIG_DEVICE_MODULES_SPI_MT65XX, distinct from the client's old
CONFIG_SPI_MT65XX gate. Check the actual resolved selections and provider's
header precedence when porting this client; do not make the obsolete fields
compile by reinstalling a stock header.

The pinned BSP display header exposes mtk_disp_notifier_register/unregister and
MTK_DISP_* blank events. This is a different API/data layout from the stock
drm_panel_notifier. Event ordering, callback work, deferred probe and teardown
must be mapped against the genuine display implementation and both K16A panel
drivers. These headers alone do not prove that mapping or hardware behavior.
