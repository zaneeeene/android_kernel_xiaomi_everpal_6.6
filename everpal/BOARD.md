# Evergo and evergreen board evidence

## Missing generated evergreen include

Pinned Xiaomi stock revision `b11b1d0b968ed95f2495e568b6c098bf92dcb18d`
contains both source DWS files under `drivers/misc/mediatek/dws/mt6853/`:
`evergo.dws` and `evergreen.dws`. Both declare chip MT6833. The directory name
alone does not identify the target SoC.

The published generated `arch/arm64/boot/dts/mediatek/evergo/cust.dtsi` identifies
MTK SP DrvGen 3.5.160809 as its generator. The evergreen generated include is
missing at the path referenced by evergreen.dts, but the source configuration
needed to investigate it is available. Exact source copies and a tree audit are
preserved under `evidence/`.

Comparing the XML settings gives 24 changed leaf values. They are limited to
these board differences; all other parsed leaf values and attributes match:

| Setting | Evergo | Evergreen |
| --- | --- | --- |
| GPIO 103/104 mux and names | Mode 1, I2C3 SCL/SDA | Mode 3, sensor I2C SCL/SDA |
| GPIO 111/112 mux | Modes 7/5 | Mode 1, I2C7 SCL/SDA |
| GPIO 111/112 pull selection | Low | High |
| GPIO 23–26 mux and names | Mode 7, JTAG TCK/TMS/TDI/TDO | Mode 1, SPI0 CK/CS/MOSI/MISO |
| GPIO 23–26 pull enable | Enabled | Disabled |
| GPIO 88 pull enable | Enabled | Disabled |
| DWS I2C device10 channel | I2C channel 3 | I2C channel 7 |

The I2C/SPI differences agree with the existing stock NFC and ST54 node evidence.
Do not reuse evergo's generated include unchanged for evergreen. The pinctrl
states must be translated against the 6.6 MT6833 binding and pin functions.

Reproduce the comparison with:

```sh
python3 scripts/compare-dws.py \
  evidence/stock/drivers/misc/mediatek/dws/mt6853/evergo.dws \
  evidence/stock/drivers/misc/mediatek/dws/mt6853/evergreen.dws
```

`evidence/evergo-evergreen-dws-diff.json` includes the exact input SHA-256 hashes
and every changed setting. This is source evidence, not a reconstructed DTSI
or validated 6.6 device tree. Generator provenance, regenerated output comparison,
6.6 DT compilation and hardware pin-state verification remain open.
