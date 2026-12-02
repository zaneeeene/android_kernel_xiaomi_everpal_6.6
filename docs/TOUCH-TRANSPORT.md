# NT36672C transport and Xiaomi feature bridge

## Pinned transport evidence

The source copies in `evidence/touch-transport-audit/` pin Xiaomi stock to
`b11b1d0b968ed95f2495e568b6c098bf92dcb18d` and the BSP staging tree to
`5e3f885c2782977c95641a6e654a52851c0afc97`. `sources.json` records their original
Git blob identities and byte sizes. Original license/copyright headers remain.

The stock include used by both evergo.dts and evergreen.dts enables `spi1` and
declares `novatek@0`, compatible `novatek,NVT-ts-spi`, chip select zero, a
9,600,000 Hz maximum clock, reset GPIO13 and interrupt GPIO14. The stock
`NT36672C/nt36xxx.c` registers a `struct spi_driver` with that exact compatible
and sends transfers through `spi_sync()`.

The BSP `NT36672C_I2C/nt36xxx.c` registers a `struct i2c_driver`, matches
`mediatek,cap_touch` and uses `i2c_transfer()`. Its header accepts
`struct i2c_client *`, not `struct spi_device *`. Neither its folder name nor
its presence in a successful diagnostic module build establishes stock-device
support. Renaming `NT36672C_I2C` to `NT36672C` cannot change those contracts.

Both preserved parent Makefiles traverse the literal directory names from
`CONFIG_TOUCHSCREEN_MTK_TOUCH`; they do not translate SPI and I2C selections.
The required configuration remains `"GT9886 GT9896S NT36672C"`. The actual
configuration checker rejects both an I2C substitution and the broader imported
BSP diagnostic list. No requirement is relaxed to make a build pass.

Reproduce the five source/Kbuild/coverage checks:

```sh
TMPDIR=<temporary-directory> python3 scripts/test-bsp-touch-transport.py
```

These checks verify source evidence and selection rejection, not a working
touchscreen, translated board DT or complete 6.6 driver compilation.

## Xiaomi touch-feature provider

The stock SPI driver also calls `xiaomitouch_register_modedata()`,
`update_palm_sensor_value()` and `get_xiaomi_touch_class()`. Its required Xiaomi
feature bridge is now being ported separately under `drivers/xiaomi-touch/`.
The four original files and blob manifest are preserved under
`evidence/xiaomi-touch-port/` at the same stock revision.

The bridge retains `/dev/xiaomi-touch`, the six-32-bit-integer ioctl payload,
all command/mode numbers, the `touch` class, `touch_dev` and its writable
`palm_sensor` attribute, and the `xiaomi-touch` OF compatible with `touch,name`.
It now uses the 6.6 single-argument `class_create()` API, real error-pointer
handling, the kernel compat-pointer ioctl helper and an OF module alias.
The stock read/write/poll methods had no implementation and returned zero;
those no-op file operations are not carried into the port. Controls use the
implemented ioctl and sysfs operations; absent callbacks return errors.

The port rejects incomplete userspace copies before invoking a callback,
checks the correct `getModeAll` callback, validates mode indices and propagates
copyout/parser/callback errors. SET/GET/RESET callback results remain in payload
element zero, preserving their userspace convention. Unknown commands and
unsupported callbacks fail explicitly.

Open files hold a reference to their own provider instance. Unbinding marks
that instance unavailable, drains sysfs methods without holding their callback
mutex and releases allocations after the last file closes. Old descriptors
cannot control a later provider instance. Callback registration is exclusive;
unregister waits for callbacks already executing. Client modules set
`interface.owner = THIS_MODULE` and must unregister before freeing their state.
Callbacks must not unregister themselves. Palm notifications use their own lock
so a mode callback can update the palm value without recursive locking.

The in-kernel class accessor now takes the consumer device:

```c
class = get_xiaomi_touch_class(&client->dev);
```

It returns an error pointer until the provider is ready, and creates a managed
consumer/supplier device link so the consumer is removed before the provider
destroys its class. The SPI client must check that return value, adopt this API,
set its module owner and unregister callbacks before teardown. Unused raw
device/minor getters are not exported by the port. This is an intentional
in-kernel source API change, not a change to the userspace ioctl layout.

Reproduce the actual-source host fixtures:

```sh
EVERPAL_HOST_SANITIZERS='-fsanitize=address,undefined -fno-omit-frame-pointer -g' \
TMPDIR=<temporary-directory> python3 scripts/test-xiaomi-touch.py
```

Four tests cover preserved source identities, unchanged userspace constants,
nine ABI/error/lifetime/concurrency scenarios and two original-source failure
controls. The fixture compiles the complete ported source and shared header;
only kernel services are mocked. These mocks are never integrated into a
kernel. The source's ioctl is replaced with the pinned original in the two
controls, which reproduce the previously unchecked copy and incorrect callback
guard.

`.github/workflows/xiaomi-touch-module.yml` separately prepares the exact
passing ACK baseline configuration, exported symbols and Android clang
r510928. It builds the real ARM64 bridge through compilation, fatal modpost
and module linking, then retains the unmodified `.ko`, symbols, ELF inspection,
SHA-256 hash and logs. This is a module validation step; it does not integrate
the stock SPI controller or DT into the BSP.

The first run, `46691437141`, passed all phases at orchestration revision
`4170b464b8a79b5727702d7ce5f32991f9a0f32e`. The unmodified ARM64 module is
226,600 bytes with SHA-256
`38852b0385b5169e393f423de782b9b4d2817441cff1b65564f3c1c666be1829`.
Independent local ELF parsing confirms AArch64, the four intended exports and
their exact Module.symvers CRCs. It records 32 undefined kernel imports and no
appended signature trailer. Modpost resolves the imports against the pinned
baseline. BTF generation was skipped because vmlinux was unavailable. Exact
module bytes, run metadata, compiler, logs, export table, inspection and hashes
are retained under `evidence/xiaomi-touch-module-link-1/`. No module was loaded.

The tested staging overlay now installs this exact source under
`drivers/input/touchscreen/xiaomi-everpal/`, adds its native Kconfig/Makefile
entries and selects the real provider in the diagnostic fragment. Four staging
checks preserve existing history/source, prove idempotence and remote-error
rejection, and exercise both Kbuild levels with `y`, `m` and `n`.

Import run `46694658011` passed and published this integration at staging
`90d36c202436b76a981af879832a8bf0f5e51291`, whose sole parent is the previous
`5e3f885c2782977c95641a6e654a52851c0afc97`. Independent GitHub source read-back
matches all four provider files byte for byte against the passed standalone
source. The seven changed paths are those files, the two touchscreen entry
points and the existing unresolved-work metadata. No vendor implementation or
previous source history was replaced. Publication/source receipts are in
`evidence/xiaomi-touch-bsp-staging.json` and the adjacent import/workflow reports.
Provider-enabled full BSP run `46695355098` uses orchestration
`4ce1489957800c462e96138777ff803a8447e438`. Image/core modules and all 664 device
modules passed compilation/linking, including the bridge. The fatal coverage
gate now reports nine mismatches instead of ten. ELF capture checked 785
modules and found no export/CRC table mismatch; the separate ownership audit
still reports 143 multiply owned names, three differing CRCs and 152 ambiguous
imports. No signature trailer or validated load set exists. Compact evidence,
including the resolved config, phase results, logs and source verification,
is retained under `evidence/bsp-diagnostics-27/`.

## Stock SPI transport prerequisite repair

The complete pinned SPI/firmware/manufacturing source and shared headers, plus
the hardware-info provider dependency, are preserved under
`evidence/nt36672c-spi-port/`. The manifest records eleven original source
blobs and their byte sizes. These are source evidence, not an installed driver.

`patches/stock-nt36672c-spi-bounds.patch` is an initial source repair against that
exact SPI driver. Stock allocates a 64,514-byte transmit buffer and a 2,048-byte
receive buffer, but its helper accepts unchecked lengths; reads also add a
dummy byte. Zero length underflows the read-copy count, and oversized reads or
writes can exceed the allocated buffers. The repair rejects null/zero/oversize
requests before masking the caller's command or touching driver buffers,
reserves the dummy byte and rejects a successful SPI status with an incomplete
actual transfer count. It preserves five-attempt error handling and copies
receive payload only after a complete transfer.

Three sanitizer-enabled actual-source checks cover preserved allocations/blob
identities, eight valid/boundary/error/retry/short-transfer scenarios, and four
original-source failure controls. Reproduce with:

```sh
EVERPAL_HOST_SANITIZERS='-fsanitize=address,undefined -fno-omit-frame-pointer -g' \
TMPDIR=<temporary-directory> python3 scripts/test-nt36672c-spi.py
```

These fixtures apply the real patch to the exact stock file, compile its actual
transport functions with the original buffer constants and use guarded mock SPI
services. They do not validate SPI-controller hardware or global `ts` lifetime
against concurrent removal. The patch is not yet integrated into a full 6.6 SPI
driver; procfs, file I/O, display/provider and lifecycle adaptation remain open.

## 6.6 diagnostic API continuation

`drivers/nt36672c/` preserves the complete stock driver and its three shared
headers as the working SPI port. It incorporates the transfer correction above
and converts all fifteen proc callback tables to proc_ops while preserving
every callback, endpoint definition and mode. The shared memory-map and
manufacturing-limit headers remain byte-identical to stock.

The manufacturing CSV writer uses kernel_write and a row-sized allocation.
It retains minimum-width-five decimal fields, comma/space separators, CRLF rows
and the stock key row when configured. Values wider than five characters no
longer overlap adjacent readings. All callers pass advancing loff_t offsets,
so pen/noise tables append after actual bytes instead of assuming seven-byte
fields. Partial writes complete in a loop; zero-progress and negative writes,
allocation/open and close errors fail explicitly. A new file truncates prior
contents, and a failed write may leave a partial diagnostic file.

The optional firmware dump uses the same write loop and checks page selection,
SPI reads, pathname length and the receive-buffer limit including dummy bytes.
The erroneous sizeof(pointer) capacity check is replaced with the real buffer
constant. Its disabled stock default is retained; host tests exercise its body.
Legacy gettimeofday/set_fs calls are removed. CSV filename timestamps retain
wall-clock microseconds through ktime_get_real_ns. Both manufacturing-criteria
snprintf calls now use the actual 32-byte destination size.

Reproduce the four host tests:

```sh
EVERPAL_HOST_SANITIZERS='-fsanitize=address,undefined -fno-omit-frame-pointer -g' \
TMPDIR=<temporary-directory> python3 scripts/test-nt36672c-io.py
```

They compile actual diagnostic functions with host-only service fixtures and
cover 16 CSV scenarios across zero/three touch keys, three dump scenarios and
all preserved proc definitions. Controls confirm ordinary stock CSV output and
reproduce signed-value corruption, large-matrix overflow and partial-write
loss in the original source. These mocks are not kernel implementations.
The Xiaomi bridge workflow additionally compiles all three complete support
translation units with the pinned ACK config/Android clang; run `46784815552`
now passes. Attempt `46708571789` passed host checks but stopped before compilation
on a truncated toolchain download. The workflow now verifies gzip integrity
and retries the same pinned archive.

The follow-up allocates all factory buffers before publishing any factory node,
fails on every missing required endpoint, unwinds partial allocations/entries,
and removes all factory proc entries before freeing shared buffers. Extra-proc
init now unwinds every failure, tracks `tp_data_dump` independently from `nvt_raw`
and removes both. Three ASan/UBSan actual-source registration tests cover all
50 allocation failures across no-pen/pen modes, 31 proc-creation failures,
repeated cleanup/rebind and original-source publication/leak controls. Reproduce
with the same environment and `python3 scripts/test-nt36672c-proc.py`. The fixture
models proc removal/drain ordering; it does not run real kernel callbacks.

The controller consumer now uses the 6.6 `class_create(const char *)` API,
passes its SPI device to `get_xiaomi_touch_class()`, rejects provider/device
errors, records callback ownership, unregisters it before proc/device teardown,
tracks successful IRQ requests and cancels display callback work. This is a
partial teardown repair: main-controller compilation, combined-module
modpost/link, BSP integration, complete global lifetime against non-proc
callbacks, concurrent factory operations and per-open result snapshots remain
open.

## Strict support-object build and switch callback repairs

Run `46714251742` passed the existing sanitizer checks, pinned compiler setup
and ARM64 bridge module link, then failed the NT36672C support-object step.
The retained compiler diagnostics identify missing shared prototypes,
uninitialized proc-writer cleanup pointers, an obsolete empty parameter list
and an unused firmware variable. The next source revision fixes these without
relaxing W=1 or CONFIG_WERROR: shared functions have declarations in nt36xxx.h,
file-private functions are static, the empty parameter list is explicit void,
and the unused variable is removed.

All four switch proc nodes retain their names, modes, callbacks, valid values
and controller commands. Their reads now respect count and each file's offset,
copy only initialized text and propagate page/SPI errors. Writes use a bounded
three-byte stack buffer, retain the two-byte input limit and reject malformed
numeric suffixes. They propagate copy, interrupted-lock and controller errors.
There is no allocation to leak or uninitialized cleanup pointer to free.
Three ASan/UBSan tests execute these actual callbacks and transport helpers,
with eight scenario groups across all four nodes. Five negative controls
reproduce stock read bounds, shared EOF, read-error, interrupted-lock leak and
write-error defects. Run `python3 scripts/test-nt36672c-switch.py` with the
sanitizer environment above to reproduce them.

The interrupted controller edits are retained: the SPI remove callback now has
the 6.6 void return type, the provider-owned class is obtained on every probe,
and the unchanged stock hardware-info header is local to the staged driver.
Main-controller compilation remains separate from the three support-object
checks. In particular, the pinned ACK mtk_chip_config has only sample_sel and
tick_delay, whereas this stock client expects rx/tx bit order and chip-select
timing fields. ACK drm_panel.h has no stock panel-notifier API. The actual BSP
contracts and hardware-info/display providers must be adapted and validated
before claiming a combined module or integrating the client. Support-object
compilation alone does not close those dependencies or the factory concurrency
and global-lifetime blockers above.

Follow-up ARM64 run `46783198378`, at `e2a911876e4efec609c28bb403dd7fa9c2866ba7`,
passed all host suites and the bridge link. The previous strict diagnostics
cleared, leaving one support-object error: the built-in __setup metadata hook
is unused when compiling a loadable module. Its original proc formatter also
checks sizeof(pointer), copies an unbounded string into 32 bytes and retains a
pointer to setup input. The follow-up copies exactly sixteen validated hex
characters into persistent storage. Built-ins keep the real __setup hook;
modules read the same complete token from the real /chosen bootargs property
before proc publication. Missing or malformed values retain the stock
unavailable/wrong-value messages. No hardware value is synthesized. The eight
formatted hex bytes and character case are preserved for valid input. There is
no userspace module parameter, and bootconfig-only input is not yet mapped.
Four sanitizer tests exercise built-in/module paths, malformed OF strings,
token boundaries, duplicate keys, node release and setup-input lifetime, with
four original-source failure controls.

The controller boot-panel parser now bounds the videolfb property and name,
releases /chosen and clears old selections before parsing. Only the two exact
stock names select their original panel and firmware sets. Unknown/truncated
data fails probe; a missing DRM phandle/provider no longer silently succeeds.
Deferred panel probes propagate without leaking node references. Four host
tests pass across twelve scenario groups with six original-source controls;
these controller edits still need ARM64 and hardware validation.

Seven additional controller/display API blobs are pinned and Git-blob-verified
under `evidence/nt36672c-controller-api/`. In particular, the stock chip-select
timings are controller-clock counts, while 6.6 uses explicit duration fields.
The BSP SPI error dump rejects nonzero deprecated timing fields. A unit-correct
conversion and real display-notifier/provider port remain required; no stock
header or guessed timings were substituted to bypass this contract.

## Passed ARM64 support-object checkpoint

Run `46784815552` passed at orchestration/source
`c806223497d3a80690c91ff38ee8849970042fc4`, using the matching config and symbols
from ACK baseline `46508538746` and pinned Android clang r510928. Its seven host
suites pass 27 tests, including the switch, panel and built-in/module metadata
checks. Thirty tests pass locally when the separate three-test SPI transport
suite is included. The bridge again compiles, passes modpost and links. All
three complete NT36672C support objects compile under W=1 without relaxing the
baseline configuration or installing mock providers.

Independent inspection of downloaded artifact `xiaomi-touch-module-link-5`
recomputes and matches all three support-object SHA-256 values and the bridge
module hash. All four are ELF64 little-endian AArch64 relocatable objects. The
firmware object defines Boot_Update_Firmware and nvt_update_firmware; extra proc
defines its publication/teardown and shared controller helpers; manufacturing
defines both MP publication/teardown functions. The bridge's four ELF exports
and CRCs exactly match its Module.symvers. It has no appended signature trailer.
The exact compiler, logs, binaries, receipt and symbol inspection are retained
under `evidence/nt36672c-support-validation-2/`, with the independent results in
`arm64-verification.json`.

No main-controller object or combined NT36672C module is present in this
artifact. Its support-object undefined symbols are recorded, not treated as a
completed modpost/link. The main controller's boot-panel repairs have host
coverage but no ARM64 compilation. Required SPI/DRM/hardware-info adaptation,
combined linking, client BSP integration, factory/global lifetime and actual
DT/module-loading/boot/hardware checks remain open. The full BSP coverage gate
has not been rerun or weakened by this standalone check.

## Remaining work

### Main-controller SPI setup continuation

The stock controller_data overwrite is removed. The real BSP controller
allocates that configuration in mtk_spi_setup when needed and frees it in
mtk_spi_cleanup; placing a pointer into touchscreen state there violates that
ownership. The client now leaves that pointer and its provider/DT tick-delay
values untouched. Both bit orders use SPI_MODE_0/MSB-first, and native
spi_device.cs_setup/cs_hold/cs_inactive carry the converted durations before
the first spi_setup call.

The converter obtains spi-clk from the real controller's parent, copies no
stock clock constant, rounds the required duration up, and verifies that the
pinned 6.6 controller's quantization reproduces each original 30/25/5 source-
clock count. Zero/out-of-range clocks, unrepresentable durations/counts, missing
clock providers and half-duplex controllers fail explicitly. Clock references
are released on success and every acquired-clock failure path. Failed setup
restores the native mode, word size and delay fields. Board clock stability and
actual timing remain unvalidated; the controller caches its own clock rate,
so dynamic parent-clock changes need review before device integration.

Three new sanitizer-enabled tests in scripts/test-nt36672c-setup.py verify the
pinned controller-source identities and execute the actual old/new register
setters with the actual new client setup. Sixteen timing/ownership cases cover
four synthetic clock rates, both register layouts and both 6.6 implementations.
Additional cases cover missing/deferred/invalid clocks, quantization, duplex
capability and setup-error restoration. These fixtures are not kernel code.

The consumer/header now use IS_ENABLED for Xiaomi feature selections, including
the real BSP's module setting. The VDD recovery declaration is corrected to
match its int32_t definition. scripts/check-nt36672c-controller.sh prepares a
genuine pinned BSP with its real Kconfig/headers and attempts the full
controller/composite object. Its prepare-only mode does not generate normal
Image/module/coverage phase results. No required selection is disabled, no
mock provider is installed, and object diagnostics do not claim modpost or
module-link success. First main-controller run `46789485857` failed on the
removed of_get_named_gpio_flags API, an unused pen-battery variable and display
declarations/state incorrectly nested under CONFIG_FB. Its bridge and all three
support objects still passed. Follow-up run `46792126485` passes at source
`5540d33`; its completion watcher has finished.

### Native BSP display and GPIO continuation

The client now includes drm_panel.h whenever panel lookup is compiled and keeps
the stock panel/firmware provider check even when CONFIG_FB is absent. With
CONFIG_DRM_MEDIATEK_V2 enabled, it registers with the genuine BSP
mtk_disp_notifier blocking chain, using the exact pinned header. The provider
source and Git blob identity are retained in nt36672c-controller-api. Early
powerdown calls the existing suspend path synchronously; post-unblank calls the
existing resume path. A per-device mutex serializes transitions, repeated state
notifications are filtered, and unregister drains active callbacks before the
state is freed. Shutdown unregisters before disabling IRQs to prevent an active
resume callback from enabling them afterward. Other notifier paths are retained.

Four ASan/UBSan host tests compile the actual provider and dispatch/ownership
functions with a host blocking-chain fixture. They check the header identity,
event/payload filtering, repeated cycles, injected register/transition errors
and an active callback racing unregister. The fixture substitutes suspend/resume
services; it does not validate the real firmware/IRQ/wake transitions or prove
the panel lock ordering is safe. The inspected pinned mtk_dsi.c blob
9df836e5977549b2d20a23566f16e2a0fb087510 emits the primary early-powerdown event
before mtk_output_dsi_disable and post-unblank after mtk_output_dsi_enable.
OPPO doze-specific events and both Everpal panel/ESD hook adaptations still need
review. The inherited suspend/resume bodies also ignore some transport errors;
host-injected error propagation tests do not certify those bodies.

Required GPIO properties use of_get_named_gpio, retaining the existing raw GPIO
semantics and stock IRQ trigger selection. The removed flag outputs had no
consumer. Negative lookup results now propagate before any requests; invalid
gpio_to_irq results fail probe instead of passing a negative IRQ or succeeding
without one. A sanitizer test executes actual parsing/request/release functions
with hardware reset enabled and disabled, covering GPIO zero, missing/deferred
inputs, required/optional register properties and request-failure ownership.
The pen-battery byte only fed commented diagnostics and has no existing input
report; its unused local bookkeeping is removed, leaving the report TODO open.

Probe class-error cleanup now releases the receive buffer. Normal removal frees
both transport buffers after callback/IRQ/proc draining. These changes do not
close global lifetime, input-event concurrency or factory-operation ownership.
All 38 targeted host tests pass with ASan/UBSan. CI now runs the display/GPIO
suites and asserts the actual BSP built-in display selection before the full
controller/composite-object compile. Combined module modpost/link, genuine
hardware-info provider ownership and all device validation remain open.

The next combined-link blockers already visible in retained evidence are the
stock global Tp_name and g_trigger_disp_esd_recovery imports. Neither name
occurs in the core or device Module.symvers from full BSP run `46695355098`.
Those tables do export the real MTK notifier register/unregister functions and
of_drm_find_panel, but they are evidence from a different diagnostic build and
must not be substituted for matching current build symbols. Stock hardware_info.c
owns the 64-byte Tp_name array and exposes it through HARDWARE_TP_GET; it exports
hardwareinfo_set_prop, not the raw array. Its setter uses unbounded strcpy, its
boot-ID parsers write unbounded tokens, its two camera SET ioctls copy only
sizeof(pointer), and boardinfo indexes an incompletely populated item-name
array. Porting that real provider requires bounded synchronized publication,
matching userspace ABI, boot metadata input, registration unwind and removal
review. A private dummy Tp_name or ESD boolean would conceal the dependencies
without implementing their hardware-info/recovery consumers and is not a fix.

### Passed ARM64 controller/composite-object checkpoint

Run `46792126485` passes at source
5540d33bc149f23b2ad249dbd685828eafa04c7a, with Android clang r510928 and W=1.
The genuine BSP configuration resolves CONFIG_DRM_MEDIATEK_V2=y,
CONFIG_DRM_PANEL=y, CONFIG_DEVICE_MODULES_SPI_MT65XX=m and
CONFIG_TOUCHSCREEN_XIAOMI_TOUCHFEATURE=m. All four controller/support
translation units compile, and Kbuild links nt36672c-everpal.o. No warnings or
errors appear in that controller build log. The independent pinned-ACK support
objects and Xiaomi bridge compile/modpost/module-link phases also pass, as do
35 CI host tests. The separately run three-test transport suite brings local
targeted coverage to 38 tests.

Independent inspection of artifact xiaomi-touch-module-link-7 recomputes all
nine recorded SHA-256 values: five BSP controller/composite objects, three ACK
support objects and the bridge module. All are ELF64 little-endian AArch64
relocatable files. The composite defines the expected controller/firmware/proc
entry points and both exported recovery functions; its internal references are
resolved. The bridge's four export CRCs match its own Module.symvers, with no
appended signature trailer. Comparing composite imports with historical run
46695355098 export tables leaves Tp_name, g_trigger_disp_esd_recovery and the
Kbuild-supplied __this_module. This comparison is not modpost and uses no
historical symbols as build inputs. It does not establish matching provider
CRCs or loadability. Exact artifact, metadata and verification report are
retained in evidence/nt36672c-controller-validation-2/.

The complete source now clears the controller/composite-object compile gate.
Update the bridge consumer lifecycle and
map display suspend/resume and ESD hooks to the real 6.6 providers. Preserve
panel/firmware selection and the Xiaomi userspace ABI. Resolve hardware-info
ownership, board pinctrl, interrupt/wake sequencing, firmware/procfs/open-file
lifetime and module symbol collisions. Add real board DT nodes and establish
actual module loading, gesture, palm, suspend/resume and display-recovery
behavior on both hardware variants. Neither source checks nor a passing bridge
module build establishes an Everpal boot or working touchscreen.
