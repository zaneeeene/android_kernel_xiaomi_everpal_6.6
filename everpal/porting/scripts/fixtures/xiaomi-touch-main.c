/* Appended to the actual bridge source by test-xiaomi-touch.py. */
static struct module client_module;
static struct platform_device board = { .dev = { .of_node = (void *)1 } };
static int callback_count, callback_result, last_mode, last_value;
static bool callback_updates_palm;
static atomic_bool block_callback, callback_entered, release_callback, callback_done;

static int set_mode(int mode, int value)
{
	assert(atomic_load(&client_module.refs) == 1);
	callback_count++;
	last_mode = mode;
	last_value = value;
	if (callback_updates_palm)
		assert(!update_palm_sensor_value(1));
	if (atomic_load(&block_callback)) {
		atomic_store(&callback_entered, true);
		while (!atomic_load(&release_callback))
			sched_yield();
		atomic_store(&callback_done, true);
	}
	return callback_result;
}
static int get_mode(int mode, int command) { return set_mode(mode, command); }
static int reset_mode(int mode) { return set_mode(mode, -1); }
static int all_modes(int mode, int *out)
{
	assert(atomic_load(&client_module.refs) == 1);
	last_mode = mode;
	callback_count++;
	for (int i = 0; i < VALUE_TYPE_SIZE; i++)
		out[i] = i + 20;
	return callback_result;
}
static int palm_mode(int value) { return set_mode(0, value); }
static struct xiaomi_touch_interface client = {
	.setModeValue = set_mode,
	.getModeValue = get_mode,
	.getModeAll = all_modes,
	.resetMode = reset_mode,
	.palm_sensor_write = palm_mode,
	.owner = &client_module,
};

static void setup(struct file *file)
{
	assert(!xiaomi_touch_probe(&board));
	assert(touch_pdata && touch_pdata->ready);
	assert(!xiaomitouch_register_modedata(&client));
	assert(!xiaomi_touch_dev_open(NULL, file));
}
static void teardown(struct file *file)
{
	assert(!xiaomi_touch_dev_release(NULL, file));
	xiaomitouch_unregister_modedata(&client);
	assert(!xiaomi_touch_remove(&board));
	assert(!allocations && !registered_misc && !classes && !devices && !groups);
	assert(!atomic_load(&client_module.refs));
}
static long call(struct file *file, unsigned int command, int *data)
{
	return xiaomi_touch_dev_ioctl(file, _IO('T', command), (unsigned long)data);
}

static void test_commands(void)
{
	struct file file = {0};
	int data[6] = {3, 79, 4, 5, 6, 7};
	setup(&file);
	callback_result = -17;
	assert(!call(&file, SET_CUR_VALUE, data));
	assert(data[0] == -17 && data[1] == 79 && last_mode == 3 && last_value == 79);
	for (int command = GET_CUR_VALUE; command <= GET_MAX_VALUE; command++) {
		data[0] = Touch_Doubletap_Mode;
		assert(!call(&file, command, data));
		assert(data[0] == -17 && last_mode == Touch_Doubletap_Mode && last_value == command);
	}
	data[0] = Touch_Game_Mode;
	assert(!call(&file, RESET_MODE, data));
	assert(data[0] == -17 && last_value == -1);
	callback_result = 0;
	data[0] = 5;
	assert(!call(&file, GET_MODE_VALUE, data));
	for (int i = 0; i < 6; i++)
		assert(data[i] == i + 20);
	assert(last_mode == 5);
	assert(xiaomitouch_dev_fops.compat_ioctl == compat_ptr_ioctl);
	teardown(&file);
}

static void test_copy_fault(void)
{
	struct file file = {0};
	int data[6] = {1};
	setup(&file);
	fail_copy_in = true;
	assert(call(&file, SET_CUR_VALUE, data) == -EFAULT);
	assert(!callback_count && data[0] == 1);
	fail_copy_in = false;
	fail_copy_out = true;
	assert(call(&file, SET_CUR_VALUE, data) == -EFAULT);
	assert(callback_count == 1);
	fail_copy_out = false;
	teardown(&file);
}

static void test_all_modes_callback(void)
{
	struct file file = {0};
	int data[6] = {2};
	setup(&file);
	client.getModeValue = NULL;
	assert(!xiaomitouch_register_modedata(&client));
	assert(!call(&file, GET_MODE_VALUE, data));
	assert(data[0] == 20 && callback_count == 1);
	client.getModeValue = get_mode;
	client.getModeAll = NULL;
	assert(!xiaomitouch_register_modedata(&client));
	data[0] = 2;
	assert(call(&file, GET_MODE_VALUE, data) == -EOPNOTSUPP);
	teardown(&file);
}

static void test_rejections(void)
{
	struct file file = {0};
	int data[6] = {0};
	assert(call(&file, SET_CUR_VALUE, data) == -ENODEV);
	assert(xiaomitouch_register_modedata(NULL) == -EINVAL);
	assert(xiaomitouch_register_modedata(&client) == -EPROBE_DEFER);
	setup(&file);
	struct xiaomi_touch_interface other = client;
	assert(xiaomitouch_register_modedata(&other) == -EBUSY);
	xiaomitouch_unregister_modedata(&other);
	assert(touch_pdata->registered_data == &client);
	assert(call(&file, 255, data) == -EINVAL);
	data[0] = -1;
	assert(call(&file, SET_CUR_VALUE, data) == -EINVAL);
	data[0] = Touch_Mode_NUM;
	assert(call(&file, SET_CUR_VALUE, data) == -EINVAL);
	data[0] = 0;
	client_module.going = true;
	assert(call(&file, SET_CUR_VALUE, data) == -ENODEV);
	client_module.going = false;
	xiaomitouch_unregister_modedata(&client);
	assert(call(&file, SET_CUR_VALUE, data) == -ENODEV);
	assert(!callback_count);
	teardown(&file);
}

static void test_palm(void)
{
	struct file file = {0};
	char out[32];
	assert(update_palm_sensor_value(1) == -ENODEV);
	setup(&file);
	assert(!update_palm_sensor_value(7) && notifications == 1);
	assert(!update_palm_sensor_value(7) && notifications == 1);
	assert(palm_sensor_show(xiaomi_touch_dev.dev, NULL, out) == 2);
	assert(!strcmp(out, "7\n") && !touch_pdata->palm_changed);
	assert(palm_sensor_store(xiaomi_touch_dev.dev, NULL, "1\n", 2) == 2);
	assert(last_value == 1);
	assert(palm_sensor_store(xiaomi_touch_dev.dev, NULL, "0", 1) == 1);
	assert(last_value == 0);
	for (int i = 0; i < 4; i++) {
		const char *bad[] = {"", "invalid", "-1", "12x"};
		assert(palm_sensor_store(xiaomi_touch_dev.dev, NULL, bad[i], strlen(bad[i])) < 0);
	}
	callback_result = -EIO;
	assert(palm_sensor_store(xiaomi_touch_dev.dev, NULL, "1", 1) == -EIO);
	client.palm_sensor_write = NULL;
	assert(!xiaomitouch_register_modedata(&client));
	assert(palm_sensor_store(xiaomi_touch_dev.dev, NULL, "1", 1) == -EOPNOTSUPP);
	callback_updates_palm = true;
	int data[6] = {0};
	assert(!call(&file, SET_CUR_VALUE, data));
	assert(notifications == 2);
	teardown(&file);
}

static void test_open_remove(void)
{
	struct file file = {0};
	struct file next = {0};
	int data[6] = {0};
	setup(&file);
	assert(atomic_load(&touch_pdata->refs.count) == 2);
	assert(!xiaomi_touch_remove(&board));
	assert(!touch_pdata && !board.dev.data && allocations == 2);
	assert(call(&file, SET_CUR_VALUE, data) == -ENODEV);
	assert(xiaomi_touch_dev_open(NULL, &next) == -ENODEV);
	xiaomitouch_unregister_modedata(&client);
	assert(update_palm_sensor_value(1) == -ENODEV);
	assert(!xiaomi_touch_probe(&board));
	assert(!xiaomitouch_register_modedata(&client));
	assert(call(&file, SET_CUR_VALUE, data) == -ENODEV);
	assert(!xiaomi_touch_dev_open(NULL, &next));
	assert(!call(&next, SET_CUR_VALUE, data));
	assert(!xiaomi_touch_dev_release(NULL, &file));
	teardown(&next);
}

static void test_probe_failures(void)
{
	for (int failure = 0; failure < 7; failure++) {
		allocation_call = 0;
		fail_allocation = failure < 2 ? failure + 1 : 0;
		fail_misc = failure == 2;
		fail_class = failure == 3;
		fail_device = failure == 4;
		fail_sysfs = failure == 5;
		board.dev.of_node = failure == 6 ? NULL : (void *)1;
		assert(xiaomi_touch_probe(&board) < 0);
		assert(!touch_pdata && !xiaomi_touch_dev.transitioning);
		assert(!allocations && !registered_misc && !classes && !devices && !groups);
		assert(!xiaomi_touch_dev.class && !xiaomi_touch_dev.dev);
	}
}

static void test_supplier_link(void)
{
	struct file file = {0};
	struct device consumer = {0};
	assert(PTR_ERR(get_xiaomi_touch_class(NULL)) == -EINVAL);
	assert(PTR_ERR(get_xiaomi_touch_class(&consumer)) == -EPROBE_DEFER);
	setup(&file);
	assert(get_xiaomi_touch_class(&consumer) == xiaomi_touch_dev.class);
	assert(observed_link.consumer == &consumer && observed_link.supplier == &board.dev);
	assert(observed_link.flags == DL_FLAG_AUTOREMOVE_CONSUMER);
	fail_link = true;
	assert(PTR_ERR(get_xiaomi_touch_class(&consumer)) == -ENOMEM);
	teardown(&file);
}

static void *ioctl_worker(void *argument)
{
	int data[6] = {0};
	assert(!call(argument, SET_CUR_VALUE, data));
	return NULL;
}
static void *unregister_worker(void *argument)
{
	unregister_thread = true;
	xiaomitouch_unregister_modedata(argument);
	assert(atomic_load(&callback_done));
	return NULL;
}
static void test_callback_unregister(void)
{
	struct file file = {0};
	pthread_t ioctl_thread, detach_thread;
	setup(&file);
	atomic_store(&block_callback, true);
	assert(!pthread_create(&ioctl_thread, NULL, ioctl_worker, &file));
	while (!atomic_load(&callback_entered))
		sched_yield();
	assert(!pthread_create(&detach_thread, NULL, unregister_worker, &client));
	while (!atomic_load(&unregister_lock_entered))
		sched_yield();
	assert(!atomic_load(&callback_done));
	atomic_store(&release_callback, true);
	assert(!pthread_join(ioctl_thread, NULL));
	assert(!pthread_join(detach_thread, NULL));
	int data[6] = {0};
	assert(call(&file, SET_CUR_VALUE, data) == -ENODEV);
	teardown(&file);
}

int main(int argc, char **argv)
{
	_Static_assert(sizeof(int) == 4 && VALUE_TYPE_SIZE == 6, "Stock ioctl is 24 bytes");
	assert(argc == 2);
	if (!strcmp(argv[1], "commands")) test_commands();
	else if (!strcmp(argv[1], "copy-fault")) test_copy_fault();
	else if (!strcmp(argv[1], "all-modes-callback")) test_all_modes_callback();
	else if (!strcmp(argv[1], "rejections")) test_rejections();
	else if (!strcmp(argv[1], "palm")) test_palm();
	else if (!strcmp(argv[1], "open-remove")) test_open_remove();
	else if (!strcmp(argv[1], "probe-failures")) test_probe_failures();
	else if (!strcmp(argv[1], "supplier-link")) test_supplier_link();
	else if (!strcmp(argv[1], "callback-unregister")) test_callback_unregister();
	else abort();
	printf("PASS %s\n", argv[1]);
	return 0;
}
