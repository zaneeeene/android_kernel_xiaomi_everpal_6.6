// SPDX-License-Identifier: GPL-2.0
/*
 * Xiaomi touch feature bridge, adapted from Xiaomi-MT6833/kernel_xiaomi_evergo
 * b11b1d0b968ed95f2495e568b6c098bf92dcb18d.
 * Original source and Git blob identities: evidence/xiaomi-touch-port/.
 * The six-int ioctl payload, command/mode numbers and sysfs names are retained.
 */
#include <linux/compat.h>

#include "xiaomi_touch.h"

/*
 * mutex serializes client callbacks, registration, open and removal.
 * palm_mutex serializes asynchronous palm updates and global publication.
 * Code needing both locks takes mutex first; client callbacks can update palm.
 */
static struct xiaomi_touch_pdata *touch_pdata;
static struct xiaomi_touch xiaomi_touch_dev;

static void xiaomi_touch_data_release(struct kref *refs)
{
	struct xiaomi_touch_pdata *pdata =
		container_of(refs, struct xiaomi_touch_pdata, refs);

	kfree(pdata->touch_data);
	kfree(pdata);
}

static int xiaomi_touch_dev_open(struct inode *inode, struct file *file)
{
	int ret = -ENODEV;

	mutex_lock(&xiaomi_touch_dev.mutex);
	if (touch_pdata && touch_pdata->ready) {
		kref_get(&touch_pdata->refs);
		file->private_data = touch_pdata;
		ret = 0;
	}
	mutex_unlock(&xiaomi_touch_dev.mutex);
	return ret;
}

/* Caller holds xiaomi_touch_dev.mutex until module_put(). */
static int xiaomi_touch_client_get(struct xiaomi_touch_pdata *pdata,
				 struct xiaomi_touch_interface **interface)
{
	if (!pdata || !pdata->ready || !pdata->registered_data)
		return -ENODEV;
	*interface = pdata->touch_data;
	if (!try_module_get((*interface)->owner))
		return -ENODEV;
	return 0;
}

static long xiaomi_touch_dev_ioctl(struct file *file, unsigned int cmd,
				 unsigned long arg)
{
	struct xiaomi_touch_pdata *pdata = file->private_data;
	struct xiaomi_touch_interface *interface;
	void __user *argp = (void __user *)arg;
	int buf[VALUE_TYPE_SIZE];
	int user_cmd = _IOC_NR(cmd);
	int ret;

	if (!pdata)
		return -ENODEV;
	if (copy_from_user(buf, argp, sizeof(buf)))
		return -EFAULT;
	if (buf[0] < 0 || buf[0] >= Touch_Mode_NUM)
		return -EINVAL;

	mutex_lock(&xiaomi_touch_dev.mutex);
	ret = xiaomi_touch_client_get(pdata, &interface);
	if (ret)
		goto unlock;
	ret = -EOPNOTSUPP;
	switch (user_cmd) {
	case SET_CUR_VALUE:
		if (interface->setModeValue) {
			buf[0] = interface->setModeValue(buf[0], buf[1]);
			ret = 0;
		}
		break;
	case GET_CUR_VALUE:
	case GET_DEF_VALUE:
	case GET_MIN_VALUE:
	case GET_MAX_VALUE:
		if (interface->getModeValue) {
			buf[0] = interface->getModeValue(buf[0], user_cmd);
			ret = 0;
		}
		break;
	case RESET_MODE:
		if (interface->resetMode) {
			buf[0] = interface->resetMode(buf[0]);
			ret = 0;
		}
		break;
	case GET_MODE_VALUE:
		if (interface->getModeAll)
			ret = interface->getModeAll(buf[0], buf);
		break;
	default:
		ret = -EINVAL;
		break;
	}
	module_put(interface->owner);
unlock:
	mutex_unlock(&xiaomi_touch_dev.mutex);
	if (ret < 0)
		return ret;
	return copy_to_user(argp, buf, sizeof(buf)) ? -EFAULT : 0;
}

static int xiaomi_touch_dev_release(struct inode *inode, struct file *file)
{
	struct xiaomi_touch_pdata *pdata = file->private_data;

	file->private_data = NULL;
	if (pdata)
		kref_put(&pdata->refs, xiaomi_touch_data_release);
	return 0;
}

static const struct file_operations xiaomitouch_dev_fops = {
	.owner = THIS_MODULE,
	.open = xiaomi_touch_dev_open,
	.unlocked_ioctl = xiaomi_touch_dev_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = compat_ptr_ioctl,
#endif
	.release = xiaomi_touch_dev_release,
	.llseek = no_llseek,
};

static struct xiaomi_touch xiaomi_touch_dev = {
	.misc_dev = {
		.minor = MISC_DYNAMIC_MINOR,
		.name = "xiaomi-touch",
		.fops = &xiaomitouch_dev_fops,
	},
	.mutex = __MUTEX_INITIALIZER(xiaomi_touch_dev.mutex),
	.palm_mutex = __MUTEX_INITIALIZER(xiaomi_touch_dev.palm_mutex),
	.psensor_mutex = __MUTEX_INITIALIZER(xiaomi_touch_dev.psensor_mutex),
	.wait_queue = __WAIT_QUEUE_HEAD_INITIALIZER(xiaomi_touch_dev.wait_queue),
};

struct class *get_xiaomi_touch_class(struct device *consumer)
{
	struct class *class = ERR_PTR(-EPROBE_DEFER);

	if (!consumer)
		return ERR_PTR(-EINVAL);
	mutex_lock(&xiaomi_touch_dev.mutex);
	if (touch_pdata && touch_pdata->ready) {
		if (device_link_add(consumer, touch_pdata->supplier,
				    DL_FLAG_AUTOREMOVE_CONSUMER))
			class = xiaomi_touch_dev.class;
		else
			class = ERR_PTR(-ENOMEM);
	}
	mutex_unlock(&xiaomi_touch_dev.mutex);
	return class;
}
EXPORT_SYMBOL_GPL(get_xiaomi_touch_class);

int xiaomitouch_register_modedata(struct xiaomi_touch_interface *data)
{
	int ret = 0;

	if (!data)
		return -EINVAL;
	mutex_lock(&xiaomi_touch_dev.mutex);
	if (!touch_pdata || !touch_pdata->ready) {
		ret = -EPROBE_DEFER;
	} else if (touch_pdata->registered_data &&
		   touch_pdata->registered_data != data) {
		ret = -EBUSY;
	} else {
		*touch_pdata->touch_data = *data;
		touch_pdata->registered_data = data;
	}
	mutex_unlock(&xiaomi_touch_dev.mutex);
	return ret;
}
EXPORT_SYMBOL_GPL(xiaomitouch_register_modedata);

void xiaomitouch_unregister_modedata(struct xiaomi_touch_interface *data)
{
	mutex_lock(&xiaomi_touch_dev.mutex);
	if (touch_pdata && touch_pdata->registered_data == data) {
		touch_pdata->registered_data = NULL;
		memset(touch_pdata->touch_data, 0, sizeof(*touch_pdata->touch_data));
	}
	mutex_unlock(&xiaomi_touch_dev.mutex);
}
EXPORT_SYMBOL_GPL(xiaomitouch_unregister_modedata);

int update_palm_sensor_value(int value)
{
	int ret = 0;

	mutex_lock(&xiaomi_touch_dev.palm_mutex);
	if (!touch_pdata || !touch_pdata->ready) {
		ret = -ENODEV;
	} else if (value != touch_pdata->palm_value) {
		touch_pdata->palm_value = value;
		touch_pdata->palm_changed = true;
		sysfs_notify(&xiaomi_touch_dev.dev->kobj, NULL, "palm_sensor");
	}
	mutex_unlock(&xiaomi_touch_dev.palm_mutex);
	return ret;
}
EXPORT_SYMBOL_GPL(update_palm_sensor_value);

static ssize_t palm_sensor_show(struct device *dev,
			       struct device_attribute *attr, char *buf)
{
	struct xiaomi_touch_pdata *pdata = dev_get_drvdata(dev);
	int value;

	mutex_lock(&xiaomi_touch_dev.palm_mutex);
	if (!pdata->ready) {
		mutex_unlock(&xiaomi_touch_dev.palm_mutex);
		return -ENODEV;
	}
	value = pdata->palm_value;
	pdata->palm_changed = false;
	mutex_unlock(&xiaomi_touch_dev.palm_mutex);
	return sysfs_emit(buf, "%d\n", value);
}

static ssize_t palm_sensor_store(struct device *dev,
				struct device_attribute *attr,
				const char *buf, size_t count)
{
	struct xiaomi_touch_pdata *pdata = dev_get_drvdata(dev);
	struct xiaomi_touch_interface *interface;
	unsigned int input;
	int ret;

	ret = kstrtouint(buf, 0, &input);
	if (ret)
		return ret;
	mutex_lock(&xiaomi_touch_dev.mutex);
	ret = xiaomi_touch_client_get(pdata, &interface);
	if (ret)
		goto unlock;
	ret = interface->palm_sensor_write ?
		interface->palm_sensor_write(!!input) : -EOPNOTSUPP;
	module_put(interface->owner);
unlock:
	mutex_unlock(&xiaomi_touch_dev.mutex);
	if (ret < 0)
		return ret;
	return count;
}

static DEVICE_ATTR(palm_sensor, 0664, palm_sensor_show, palm_sensor_store);

static struct attribute *touch_attrs[] = {
	&dev_attr_palm_sensor.attr,
	NULL,
};

static const struct attribute_group touch_attr_group = {
	.attrs = touch_attrs,
};

static const struct of_device_id xiaomi_touch_of_match[] = {
	{ .compatible = "xiaomi-touch" },
	{ },
};
MODULE_DEVICE_TABLE(of, xiaomi_touch_of_match);

static int xiaomi_touch_probe(struct platform_device *pdev)
{
	struct xiaomi_touch_pdata *pdata;
	int ret;

	pdata = kzalloc(sizeof(*pdata), GFP_KERNEL);
	if (!pdata)
		return -ENOMEM;
	kref_init(&pdata->refs);
	pdata->touch_data = kzalloc(sizeof(*pdata->touch_data), GFP_KERNEL);
	if (!pdata->touch_data) {
		ret = -ENOMEM;
		goto put_data;
	}
	ret = of_property_read_string(pdev->dev.of_node, "touch,name", &pdata->name);
	if (ret)
		goto put_data;
	pdata->device = &xiaomi_touch_dev;
	pdata->supplier = &pdev->dev;

	mutex_lock(&xiaomi_touch_dev.mutex);
	if (touch_pdata || xiaomi_touch_dev.transitioning) {
		ret = -EBUSY;
		mutex_unlock(&xiaomi_touch_dev.mutex);
		goto put_data;
	}
	xiaomi_touch_dev.transitioning = true;
	mutex_unlock(&xiaomi_touch_dev.mutex);

	/* Published files may enter open/sysfs while resources are constructed. */
	xiaomi_touch_dev.misc_dev.parent = &pdev->dev;
	ret = misc_register(&xiaomi_touch_dev.misc_dev);
	if (ret)
		goto clear_transition;
	xiaomi_touch_dev.class = class_create("touch");
	if (IS_ERR(xiaomi_touch_dev.class)) {
		ret = PTR_ERR(xiaomi_touch_dev.class);
		xiaomi_touch_dev.class = NULL;
		goto deregister;
	}
	xiaomi_touch_dev.dev = device_create(xiaomi_touch_dev.class, &pdev->dev,
					    'T', pdata, "touch_dev");
	if (IS_ERR(xiaomi_touch_dev.dev)) {
		ret = PTR_ERR(xiaomi_touch_dev.dev);
		xiaomi_touch_dev.dev = NULL;
		goto destroy_class;
	}
	ret = sysfs_create_group(&xiaomi_touch_dev.dev->kobj, &touch_attr_group);
	if (ret)
		goto unregister_device;
	mutex_lock(&xiaomi_touch_dev.mutex);
	mutex_lock(&xiaomi_touch_dev.palm_mutex);
	pdata->ready = true;
	touch_pdata = pdata;
	mutex_unlock(&xiaomi_touch_dev.palm_mutex);
	platform_set_drvdata(pdev, pdata);
	xiaomi_touch_dev.transitioning = false;
	mutex_unlock(&xiaomi_touch_dev.mutex);
	return 0;

unregister_device:
	device_unregister(xiaomi_touch_dev.dev);
	xiaomi_touch_dev.dev = NULL;
destroy_class:
	class_destroy(xiaomi_touch_dev.class);
	xiaomi_touch_dev.class = NULL;
deregister:
	misc_deregister(&xiaomi_touch_dev.misc_dev);
clear_transition:
	xiaomi_touch_dev.misc_dev.parent = NULL;
	mutex_lock(&xiaomi_touch_dev.mutex);
	xiaomi_touch_dev.transitioning = false;
	mutex_unlock(&xiaomi_touch_dev.mutex);
put_data:
	kref_put(&pdata->refs, xiaomi_touch_data_release);
	return ret;
}

static int xiaomi_touch_remove(struct platform_device *pdev)
{
	struct xiaomi_touch_pdata *pdata = platform_get_drvdata(pdev);

	mutex_lock(&xiaomi_touch_dev.mutex);
	mutex_lock(&xiaomi_touch_dev.palm_mutex);
	pdata->ready = false;
	touch_pdata = NULL;
	xiaomi_touch_dev.transitioning = true;
	mutex_unlock(&xiaomi_touch_dev.palm_mutex);
	pdata->registered_data = NULL;
	platform_set_drvdata(pdev, NULL);
	mutex_unlock(&xiaomi_touch_dev.mutex);

	/* Active sysfs methods may take mutex: drain them without holding it. */
	sysfs_remove_group(&xiaomi_touch_dev.dev->kobj, &touch_attr_group);
	device_unregister(xiaomi_touch_dev.dev);
	class_destroy(xiaomi_touch_dev.class);
	misc_deregister(&xiaomi_touch_dev.misc_dev);

	mutex_lock(&xiaomi_touch_dev.mutex);
	xiaomi_touch_dev.dev = NULL;
	xiaomi_touch_dev.class = NULL;
	xiaomi_touch_dev.misc_dev.parent = NULL;
	xiaomi_touch_dev.transitioning = false;
	mutex_unlock(&xiaomi_touch_dev.mutex);
	kref_put(&pdata->refs, xiaomi_touch_data_release);
	return 0;
}

static struct platform_driver xiaomi_touch_device_driver = {
	.probe = xiaomi_touch_probe,
	.remove = xiaomi_touch_remove,
	.driver = {
		.name = "xiaomi-touch",
		.of_match_table = xiaomi_touch_of_match,
	},
};

static int __init xiaomi_touch_init(void)
{
	return platform_driver_register(&xiaomi_touch_device_driver);
}

static void __exit xiaomi_touch_exit(void)
{
	platform_driver_unregister(&xiaomi_touch_device_driver);
}

subsys_initcall(xiaomi_touch_init);
module_exit(xiaomi_touch_exit);

MODULE_DESCRIPTION("Xiaomi touch feature and palm sensor bridge");
MODULE_LICENSE("GPL");
