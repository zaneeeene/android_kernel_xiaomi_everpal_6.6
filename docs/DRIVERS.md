# Driver coverage

Status on 2026-12-03: source ports and scoped build checks, no everpal 6.6 hardware validation.
Source presence does not imply API compatibility or a working driver.

| Subsystem | Stock evidence | 6.6 work / acceptance |
| --- | --- | --- |
| SoC | MT6833, platform string mt6853 | MT6833 BSP; clocks, IRQ, pinctrl, DVFS, suspend |
| Display | K16A 36/02/0a and 42/02/0b | Both stock sources/APIs pinned; panel ports, 50/60/90 Hz, ESD, brightness and color remain open. |
| Backlight/bias | LM36273 on stock evergo I2C6/0x11 | Real provider port and sanitizer checks pass; ARM64 module-link run pending. Panel/BSP/DT and hardware validation remain open. See LM36273.md. |
| Touch | GT9886, GT9896S, SPI NT36672C | Xiaomi feature bridge passes ARM64 module link; complete controllers/firmware/DT and runtime remain open. BSP NT36672C_I2C is not a stock SPI replacement. See TOUCH-TRANSPORT.md. |
| Cameras | S5KJN1, OV50C40, OV16A1Q, IMX355 supplier variants | Sensor tables, calibration, ISP/CCU/lens and HAL ABI |
| Haptics | AW8697 on i2c9, reset 132, IRQ 6 | Firmware, calibration, effects, suspend |
| Charging | MT6360 plus SC8551 / LN8000 | Charge pump manager, PD, protection, JEITA |
| Battery | DS28E16 and one-wire GPIO53 | Authentication, correct pack profiles, capacity/NTC |
| Audio | MT6359, SIA8109, RT5509, AW87xxx variant | ASoC codec/amp APIs, calls, routing, microphone |
| NFC/eSE | evergo i2c3; evergreen i2c7 and ST54 SPI | Per-variant DT, transport, power and secure element |
| Fingerprint | FPC/Goodix, reset17 / IRQ18 | Variant detection, TEE and userspace ABI |
| Connectivity | MT6833 / connac1x | Rebuilt WMT, WLAN, BT, GPS, FM; firmware and suspend |
| Sensors | SCP / sensorhub | Stock firmware protocols, calibration, events |
| Storage/security | UFS, RPMB, Microtrust | Early module loading, encryption, TEE/ATF ABI |
| Graphics/media | Mali, GED, ION and legacy VCU | Correct memory ownership, ioctl/compat ABI and playback |
| Thermal/power | MT6833 thermal and Xiaomi HAL nodes | Stock limits, protection and real idle residency |

The connected phone reports evergreen, model 21091116AG, Android 13, with a
4.14.357-Aqua kernel. These read-only properties guide the first target; they
do not identify every populated peripheral.
