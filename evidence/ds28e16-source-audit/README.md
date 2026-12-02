# DS28E16 and one-wire source contract

The pinned stock evergo source at
`b11b1d0b968ed95f2495e568b6c098bf92dcb18d` contains the Maxim DS28E16 protocol,
Xiaomi one-wire GPIO provider, SHA3/HMAC support, power-supply ABI, and battery
ID update handler. `sources.json` records 17 complete stock files and their Git
blob identities. `bsp-sources.json` records the corresponding target 6.6 power-
supply and MTK battery-manager sources at kernel checkpoint
`d93791710b74490e67fc9eeef000a800e0ad09d6`.

The pinned stock evergo defconfig sets `CONFIG_BATT_VERIFY_BY_DS28E16=y` and
`CONFIG_ONEWIRE_GPIO=y`; both evergo and evergreen DTS variants define the same
one-wire node. The two symbols are separate booleans; the stock DS28E16 Kconfig
does not select the one-wire GPIO provider. The previous K16A
run's seven-entry coverage report checked only the DS28E16 symbol. The required
configuration contract now includes `CONFIG_ONEWIRE_GPIO=y` as a separate entry.

Stock exposes the `batt_verify` power supply with Xiaomi-specific properties
including `MI_BATTERY_ID`, `AUTHEN_RESULT`, `CHIP_OK` and `AUTHENTIC`. Stock MTK
charger policy reads `MI_BATTERY_ID` to gate higher-power charging; the existing
consumer excerpts are retained in `evidence/project-policy-audit/`. After a
successful authentication, the stock driver also requests a battery-profile
refresh through `POWER_SUPPLY_PROP_BATT_ID_UPDATE`.

The 6.6 BSP does not define the stock DS28E16 property/type identifiers or the
battery-ID update property. It does support per-power-supply sysfs attribute
groups through `power_supply_config.attr_grp`, but preserving property calls
from charging code and the battery-ID refresh still requires a matching API
port. The current MTK battery-manager setter handles only dynamic charge voltage.

The one-wire provider reads GPIO53 and seven SoC GPIO register addresses from
legacy DT properties, then maps them directly for bit timing. A 6.6 port must
preserve the stock line timing and pin states while validating its resource
mapping, probe errors, callback lifetime, serialization, delayed-work teardown
and sysfs/power-supply ABI. No driver has been integrated or hardware-tested by
this source audit.
