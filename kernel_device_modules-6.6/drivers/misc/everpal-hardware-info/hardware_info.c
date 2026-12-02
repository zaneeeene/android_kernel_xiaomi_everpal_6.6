// SPDX-License-Identifier: GPL-2.0-only
/*
 * Everpal hardware information provider, adapted from the stock implementation
 * by Ming He <heming@wingtech.com>. Original module attribution is retained.
 * Source: Xiaomi-MT6833/kernel_xiaomi_evergo, b11b1d0b968ed95f2495e568b6c098bf92dcb18d
 * drivers/misc/hardware_info.c, Git blob 40c5f19a7d4e737b9b5d1c3d2032fed44cb62682.
 * The userspace command definitions are the unchanged stock header.
 */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/init.h>
#include <linux/miscdevice.h>
#include <linux/fs.h>
#include <linux/uaccess.h>
#include <linux/platform_device.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/compat.h>
#include <linux/string.h>
#include <linux/sysfs.h>
#include "hardware_info.h"

/* Stock built-in writers retain these names; new module clients use the API. */
char main_cam_name[HARDWARE_MAX_ITEM_LONGTH];
char main_cam_moduleid[HARDWARE_MAX_ITEM_LONGTH];
char main_cam_sensorid[HARDWARE_MAX_ITEM_LONGTH];
char main_cam_fuseid[HARDWARE_MAX_ITEM_LONGTH];
char sub_cam_name[HARDWARE_MAX_ITEM_LONGTH];
char sub_cam_moduleid[HARDWARE_MAX_ITEM_LONGTH];
char sub_cam_sensorid[HARDWARE_MAX_ITEM_LONGTH];
char sub_cam_fuseid[HARDWARE_MAX_ITEM_LONGTH];
char wide_cam_name[HARDWARE_MAX_ITEM_LONGTH];
char wide_cam_moduleid[HARDWARE_MAX_ITEM_LONGTH];
char wide_cam_sensorid[HARDWARE_MAX_ITEM_LONGTH];
char wide_cam_fuseid[HARDWARE_MAX_ITEM_LONGTH];
char macro_cam_name[HARDWARE_MAX_ITEM_LONGTH];
char macro_cam_moduleid[HARDWARE_MAX_ITEM_LONGTH];
char macro_cam_sensorid[HARDWARE_MAX_ITEM_LONGTH];
char macro_cam_fuseid[HARDWARE_MAX_ITEM_LONGTH];
char Lcm_name[HARDWARE_MAX_ITEM_LONGTH];
char Tp_name[HARDWARE_MAX_ITEM_LONGTH];
char Sar_name[HARDWARE_MAX_ITEM_LONGTH];
char board_id[HARDWARE_MAX_ITEM_LONGTH];
char smart_pa_name[HARDWARE_MAX_ITEM_LONGTH];
char hardware_id[HARDWARE_MAX_ITEM_LONGTH];
char fuelgauge_name[HARDWARE_MAX_ITEM_LONGTH];

static DEFINE_MUTEX(hardwareinfo_lock);
static char hardwareinfo_name[HARDWARE_MAX_ITEM][HARDWARE_MAX_ITEM_LONGTH];

static char * const hardwareinfo_live[HARDWARE_MAX_ITEM] = {
	[HARDWARE_LCD] = Lcm_name, [HARDWARE_TP] = Tp_name,
	[HARDWARE_FRONT_CAM] = sub_cam_name, [HARDWARE_BACK_CAM] = main_cam_name,
	[HARDWARE_WIDE_ANGLE_CAM] = wide_cam_name, [HARDWARE_MACRO_CAM] = macro_cam_name,
	[HARDWARE_BACK_CAM_MOUDULE_ID] = main_cam_moduleid,
	[HARDWARE_FRONT_CAM_MOUDULE_ID] = sub_cam_moduleid,
	[HARDWARE_WIDE_ANGLE_CAM_MOUDULE_ID] = wide_cam_moduleid,
	[HARDWARE_MACRO_CAM_MOUDULE_ID] = macro_cam_moduleid,
	[HARDWARE_BACK_CAM_SENSORID_ID] = main_cam_sensorid,
	[HARDWARE_FRONT_CAM_SENSORID_ID] = sub_cam_sensorid,
	[HARDWARE_WIDE_ANGLE_CAM_SENSORID_ID] = wide_cam_sensorid,
	[HARDWARE_MACRO_CAM_SENSORID_ID] = macro_cam_sensorid,
	[HARDWARE_BACK_CAM_EFUSEID_ID] = main_cam_fuseid,
	[HARDWARE_FRONT_CAM_EFUSEID_ID] = sub_cam_fuseid,
	[HARDWARE_WIDE_ANGLE_CAM_EFUSEID_ID] = wide_cam_fuseid,
	[HARDWARE_MACRO_CAM_EFUSEID_ID] = macro_cam_fuseid,
	[HARDWARE_BOARD_ID] = board_id, [HARDWARE_HARDWARE_ID] = hardware_id,
	[HARDWARE_SMART_PA_ID] = smart_pa_name,
};

static const char * const hardwareinfo_items[HARDWARE_MAX_ITEM] = {
	[HARDWARE_LCD] = "LCD", [HARDWARE_TP] = "TP", [HARDWARE_FLASH] = "MEMORY",
	[HARDWARE_FRONT_CAM] = "CAM_FRONT", [HARDWARE_BACK_CAM] = "CAM_BACK",
	[HARDWARE_BACK_SUBCAM] = "CAM_BACK_SUB", [HARDWARE_WIDE_ANGLE_CAM] = "CAM_WIDE",
	[HARDWARE_MACRO_CAM] = "CAM_MACRO", [HARDWARE_BT] = "BT", [HARDWARE_WIFI] = "WIFI",
	[HARDWARE_ACCELEROMETER] = "GSENSOR", [HARDWARE_ALSPS] = "PLSENSOR",
	[HARDWARE_GYROSCOPE] = "GYROSENSOR", [HARDWARE_MAGNETOMETER] = "MSENSOR",
	[HARDWARE_SAR] = "SAR", [HARDWARE_GPS] = "GPS", [HARDWARE_FM] = "FM",
	[HARDWARE_NFC] = "NFC", [HARDWARE_BATTERY_ID] = "BATTERY",
	[HARDWARE_CHARGER_IC_INFO] = "CHARGER_IC", [HARDWARE_SUB_CHARGER_IC_INFO] = "SUB_CHARGER_IC",
	[HARDWARE_BACK_CAM_MOUDULE_ID] = "CAM_M_BACK",
	[HARDWARE_BACK_SUBCAM_MODULEID] = "CAM_M_BACK_SUB",
	[HARDWARE_FRONT_CAM_MOUDULE_ID] = "CAM_M_FRONT",
	[HARDWARE_WIDE_ANGLE_CAM_MOUDULE_ID] = "CAM_M_WIDE",
	[HARDWARE_MACRO_CAM_MOUDULE_ID] = "CAM_M_MACRO",
	[HARDWARE_BOARD_ID] = "BOARD_ID", [HARDWARE_HARDWARE_ID] = "HARDWARE_ID",
	[HARDWARE_SMART_PA_ID] = "SMART_PA", [HARDWARE_BMS_GAUGE_ID] = "BMS_GAUGE",
	[HARDWARE_BACK_CAM_SENSORID_ID] = "CAM_SENSOR_BACK",
	[HARDWARE_FRONT_CAM_SENSORID_ID] = "CAM_SENSOR_FRONT",
	[HARDWARE_WIDE_ANGLE_CAM_SENSORID_ID] = "CAM_SENSOR_WIDE",
	[HARDWARE_MACRO_CAM_SENSORID_ID] = "CAM_SENSOR_MACRO",
	[HARDWARE_BACK_CAM_EFUSEID_ID] = "CAM_EFUSE_BACK",
	[HARDWARE_FRONT_CAM_EFUSEID_ID] = "CAM_EFUSE_FRONT",
	[HARDWARE_WIDE_ANGLE_CAM_EFUSEID_ID] = "CAM_EFUSE_WIDE",
	[HARDWARE_MACRO_CAM_EFUSEID_ID] = "CAM_EFUSE_MACRO",
};

int hardwareinfo_set_prop(int cmd, const char *name)
{
	char value[HARDWARE_MAX_ITEM_LONGTH] = {0};
	size_t length;

	if (cmd < 0 || cmd >= HARDWARE_MAX_ITEM || !name)
		return -EINVAL;
	length = strnlen(name, sizeof(value));
	if (length == sizeof(value))
		return -E2BIG;
	memcpy(value, name, length);
	mutex_lock(&hardwareinfo_lock);
	memcpy(hardwareinfo_name[cmd], value, sizeof(value));
	if (hardwareinfo_live[cmd])
		memcpy(hardwareinfo_live[cmd], value, sizeof(value));
	mutex_unlock(&hardwareinfo_lock);
	return 0;
}
EXPORT_SYMBOL_GPL(hardwareinfo_set_prop);

static int hardwareinfo_parse_boot_arg(const char *args, size_t bytes,
				     const char *key, char *value)
{
	size_t offset = 0, size, key_len = strlen(key);

	if (!args || !bytes || strnlen(args, bytes) == bytes)
		return -EINVAL;
	while (offset < bytes && args[offset]) {
		while (offset < bytes && args[offset] == ' ')
			offset++;
		size = 0;
		while (offset + size < bytes && args[offset + size] && args[offset + size] != ' ')
			size++;
		if (size >= key_len && !memcmp(args + offset, key, key_len)) {
			size -= key_len;
			if (size >= HARDWARE_MAX_ITEM_LONGTH)
				return -E2BIG;
			memcpy(value, args + offset + key_len, size);
			value[size] = '\0';
			return 0;
		}
		offset += size;
	}
	return -ENODATA;
}

static int hardwareinfo_boot_arg(const char *key, char *value)
{
#ifdef MODULE
	struct device_node *node;
	const char *args;
	int bytes = 0, ret;

	node = of_find_node_by_path("/chosen");
	if (!node)
		return -ENODATA;
	args = of_get_property(node, "bootargs", &bytes);
	ret = bytes > 0 ? hardwareinfo_parse_boot_arg(args, bytes, key, value) : -ENODATA;
	of_node_put(node);
	return ret;
#else
	return hardwareinfo_parse_boot_arg(saved_command_line,
		strlen(saved_command_line) + 1, key, value);
#endif
}

static int hardwareinfo_command_item(unsigned int cmd)
{
	switch (cmd) {
	case HARDWARE_LCD_GET: return HARDWARE_LCD;
	case HARDWARE_TP_GET: return HARDWARE_TP;
	case HARDWARE_FLASH_GET: return HARDWARE_FLASH;
	case HARDWARE_FRONT_CAM_GET: return HARDWARE_FRONT_CAM;
	case HARDWARE_BACK_CAM_GET: return HARDWARE_BACK_CAM;
	case HARDWARE_BACK_SUBCAM_GET: return HARDWARE_BACK_SUBCAM;
	case HARDWARE_WIDE_ANGLE_CAM_GET: return HARDWARE_WIDE_ANGLE_CAM;
	case HARDWARE_MACRO_CAM_GET: return HARDWARE_MACRO_CAM;
	case HARDWARE_BT_GET: return HARDWARE_BT;
	case HARDWARE_WIFI_GET: return HARDWARE_WIFI;
	case HARDWARE_ACCELEROMETER_GET: return HARDWARE_ACCELEROMETER;
	case HARDWARE_ALSPS_GET: return HARDWARE_ALSPS;
	case HARDWARE_GYROSCOPE_GET: return HARDWARE_GYROSCOPE;
	case HARDWARE_MAGNETOMETER_GET: return HARDWARE_MAGNETOMETER;
	case HARDWARE_NFC_GET: return HARDWARE_NFC;
	case HARDWARE_SAR_GET: return HARDWARE_SAR;
	case HARDWARE_GPS_GET: return HARDWARE_GPS;
	case HARDWARE_FM_GET: return HARDWARE_FM;
	case HARDWARE_BATTERY_ID_GET: return HARDWARE_BATTERY_ID;
	case HARDWARE_CHARGER_IC_INFO_GET: return HARDWARE_CHARGER_IC_INFO;
	case HARDWARE_SUB_CHARGER_IC_INFO_GET: return HARDWARE_SUB_CHARGER_IC_INFO;
	case HARDWARE_BACK_CAM_MOUDULE_ID_GET: return HARDWARE_BACK_CAM_MOUDULE_ID;
	case HARDWARE_BACK_SUBCAM_MODULEID_GET: return HARDWARE_BACK_SUBCAM_MODULEID;
	case HARDWARE_FRONT_CAM_MODULE_ID_GET: return HARDWARE_FRONT_CAM_MOUDULE_ID;
	case HARDWARE_WIDE_ANGLE_CAM_MOUDULE_ID_GET: return HARDWARE_WIDE_ANGLE_CAM_MOUDULE_ID;
	case HARDWARE_MACRO_CAM_MOUDULE_ID_GET: return HARDWARE_MACRO_CAM_MOUDULE_ID;
	case HARDWARE_BACK_CAM_SENSORID_GET: return HARDWARE_BACK_CAM_SENSORID_ID;
	case HARDWARE_FRONT_CAM_SENSORID_GET: return HARDWARE_FRONT_CAM_SENSORID_ID;
	case HARDWARE_WIDE_ANGLE_CAM_SENSORID_GET: return HARDWARE_WIDE_ANGLE_CAM_SENSORID_ID;
	case HARDWARE_MACRO_CAM_SENSORID_GET: return HARDWARE_MACRO_CAM_SENSORID_ID;
	case HARDWARE_BACK_CAM_EFUSEID_GET: return HARDWARE_BACK_CAM_EFUSEID_ID;
	case HARDWARE_FRONT_CAME_EFUSEID_GET: return HARDWARE_FRONT_CAM_EFUSEID_ID;
	case HARDWARE_WIDE_ANGLE_CAM_EFUSEID_GET: return HARDWARE_WIDE_ANGLE_CAM_EFUSEID_ID;
	case HARDWARE_MACRO_CAM_EFUSEID_GET: return HARDWARE_MACRO_CAM_EFUSEID_ID;
	case HARDWARE_SMARTPA_IC_GET: return HARDWARE_SMART_PA_ID;
	case HARDWARE_BOARD_ID_GET: return HARDWARE_BOARD_ID;
	case HARDWARE_HARDWARE_ID_GET: return HARDWARE_HARDWARE_ID;
	case HARDWARE_BMS_GAUGE_GET: return HARDWARE_BMS_GAUGE_ID;
	default: return -EINVAL;
	}
}

static long hardwareinfo_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	char value[HARDWARE_MAX_ITEM_LONGTH] = {0};
	void __user *data = (void __user *)arg;
	int item, ret;
	size_t length;

	if (cmd == HARDWARE_BACK_CAM_MOUDULE_ID_SET || cmd == HARDWARE_FRONT_CAM_MODULE_ID_SET) {
		if (copy_from_user(value, data, sizeof(value)))
			return -EFAULT;
		if (strnlen(value, sizeof(value)) == sizeof(value))
			return -E2BIG;
		item = cmd == HARDWARE_BACK_CAM_MOUDULE_ID_SET ?
			HARDWARE_BACK_CAM_MOUDULE_ID : HARDWARE_FRONT_CAM_MOUDULE_ID;
		return hardwareinfo_set_prop(item, value);
	}
	item = hardwareinfo_command_item(cmd);
	if (item < 0)
		return item;
	if (item == HARDWARE_BOARD_ID || item == HARDWARE_HARDWARE_ID) {
		ret = hardwareinfo_boot_arg(item == HARDWARE_BOARD_ID ? "board_id=" : "hw_id=", value);
		if (ret)
			return ret;
		ret = hardwareinfo_set_prop(item, value);
		if (ret)
			return ret;
	}
	mutex_lock(&hardwareinfo_lock);
	/* Existing built-in writers can still publish their original arrays. */
	if (hardwareinfo_live[item]) {
		length = strnlen(hardwareinfo_live[item], sizeof(value));
		if (length == sizeof(value)) {
			mutex_unlock(&hardwareinfo_lock);
			return -EOVERFLOW;
		}
		memcpy(hardwareinfo_name[item], hardwareinfo_live[item], length + 1);
	}
	memcpy(value, hardwareinfo_name[item], sizeof(value));
	mutex_unlock(&hardwareinfo_lock);
	/* Stock GET returns only the name bytes; retain that successful ABI. */
	length = strnlen(value, sizeof(value));
	return copy_to_user(data, value, length) ? -EFAULT : 0;
}

#ifdef CONFIG_COMPAT
static long hardwareinfo_compat_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	return hardwareinfo_ioctl(file, cmd, (unsigned long)compat_ptr(arg));
}
#endif

static ssize_t show_boardinfo(struct device *dev, struct device_attribute *attr, char *buf)
{
	size_t used = 0;
	int i;

	mutex_lock(&hardwareinfo_lock);
	for (i = 0; i < HARDWARE_MAX_ITEM; i++)
		used += sysfs_emit_at(buf, used, "%s : %.*s\n", hardwareinfo_items[i],
			HARDWARE_MAX_ITEM_LONGTH,
			i == HARDWARE_LCD ? Lcm_name : hardwareinfo_name[i]);
	mutex_unlock(&hardwareinfo_lock);
	return used;
}
static DEVICE_ATTR(boardinfo, 0444, show_boardinfo, NULL);

static int boardinfo_probe(struct platform_device *pdev)
{
	return device_create_file(&pdev->dev, &dev_attr_boardinfo);
}

static int boardinfo_remove(struct platform_device *pdev)
{
	device_remove_file(&pdev->dev, &dev_attr_boardinfo);
	return 0;
}

static const struct file_operations hardwareinfo_fops = {
	.owner = THIS_MODULE,
	.open = simple_open,
	.unlocked_ioctl = hardwareinfo_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = hardwareinfo_compat_ioctl,
#endif
};

static struct miscdevice hardwareinfo_device = {
	.minor = MISC_DYNAMIC_MINOR, .name = "hardwareinfo", .fops = &hardwareinfo_fops,
};

static struct platform_driver boardinfo_driver = {
	.driver = { .name = "boardinfo", .owner = THIS_MODULE },
	.probe = boardinfo_probe, .remove = boardinfo_remove,
};

static int __init hardwareinfo_init_module(void)
{
	int ret, i;

	for (i = 0; i < HARDWARE_MAX_ITEM; i++)
		strscpy(hardwareinfo_name[i], "NULL", HARDWARE_MAX_ITEM_LONGTH);
	/* Do not invent NFC/radio/gauge identities from the reference BSP. */
	ret = misc_register(&hardwareinfo_device);
	if (ret)
		return ret;
	ret = platform_driver_register(&boardinfo_driver);
	if (ret)
		misc_deregister(&hardwareinfo_device);
	return ret;
}

static void __exit hardwareinfo_exit_module(void)
{
	misc_deregister(&hardwareinfo_device);
	platform_driver_unregister(&boardinfo_driver);
}

module_init(hardwareinfo_init_module);
module_exit(hardwareinfo_exit_module);
MODULE_LICENSE("GPL");
MODULE_AUTHOR("Ming He <heming@wingtech.com>");
MODULE_DESCRIPTION("Everpal stock hardware information interface");
