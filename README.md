# vivo X100s / OriginOS 拦截 `vr.ko` 获取 APatch / SukiSU-Nova Root 实战指南

> **核心解决的问题**：vivo / iQOO（天玑 MT6989 及新平台）设备解锁 Bootloader 并刷入 APatch / KernelSU 后，由于原厂 `vendor_boot` 内置了反 Root 内核模块 **`vr.ko`**（检测到 App 派生进程提权至 `uid 0` 或 Capabilities 高位比特置位即静默发送 `SIGKILL (9)` 强杀），导致 `su` 退出码 `137`、APatch 输入密钥闪退或无法安装系统补丁。  
> **治本方案**：利用官方 **`SukiSU-Nova`** 的 `--block-module vr` 修补 **`init_boot.img`**（开机第一阶段向内存 `modules.blocklist` 写入 `blocklist vr` 原生跳过 `vr.ko` 加载），配合 **`APatch`** 修补 **`boot.img`** 获取完整内核级 Root。

---

## ⚡ 0 秒速览：两种场景直接对号入座

1. **场景 A（同机型同版本直接复用现成镜像 —— 3 分钟搞定）**  
   机型为 **vivo X100s (`V2359A` / `PD2309` / `PD2309M`)**，系统为 **Android 14 / OriginOS 4**（实测版本 `PD2309_A_14.0.24.25.W10.V000L1` 或同系 `6.1.xx-android14-11` 内核），已解锁 BL（`orange`）  
   👉 直接从本仓库 **[Releases](https://github.com/zhaoboy9692/vivo-x100s-apatch-root/releases/tag/v1.0.0)** 下载现成镜像，按 **【第二章：同机型同版本直接复用现成镜像】** 刷入即可！

2. **场景 B（全新系统版本 / 其他 vivo 或 iQOO 机型 —— 从 0 自制）**  
   系统升级到了 Android 15 / 16 新版本，或为其他 vivo / iQOO 机型，通用公式仅两步：
   - **第 1 步（拦 `vr.ko`）**：从 https://rom.oppo.help/ 下载同版本原厂包提取 `init_boot.img` 与 `boot.img`，用 **`SukiSU-Nova`** 执行：  
     `ksud boot-patch -b init_boot.img --kmi <对应KMI> --partition init_boot --block-module vr`
   - **第 2 步（拿 Root，二选一）**：
     - **用 `APatch`（天玑 / 骁龙 100% 通杀，推荐）**：直接用 **`APatch`** 修补本机原厂 `boot.img`（不嵌任何 KPM），连同第 1 步的 `init_boot` 在 `fastbootd` 刷入即可（保留原厂定制驱动，无需清数据）；
     - **用 `SukiSU-Nova`**：骁龙机型（未锁私有 vermagic）单刷第 1 步生成的 `init_boot` 即可直接获得 LKM Root；天玑机型（原厂内核开启 `CONFIG_VIVO_MODULE_VERMAGIC=y` 拒载第三方 `.ko`）若提示未安装，将 `boot` 换刷同 KMI 的通用 GKI `boot.img` 即可。  
   👉 完整步骤见 **【第三章：全新系统 / 其他机型从 0 到 1 自制完整流程】**！

---

## 一、文件清单、底层机制与五条防变砖生死红线（必读！）

### 1. 仓库与 Release 归档文件清单（刷前核对 SHA-256）

> 大体积镜像与 APK 均位于本仓库 **[Releases (`v1.0.0`)](https://github.com/zhaoboy9692/vivo-x100s-apatch-root/releases/tag/v1.0.0)**，下载后放入同一工作目录即可使用：

| 文件名 | 目标分区 / 用途 | 关键参数 / 密钥 | SHA-256 |
|---|---|---|---|
| `apatch_11307_qwer1234.img` | `boot` 分区（64 MB） | GKI `6.1.25-android14-11` + **APatch `11307` (`KP 0.14.0` / `0xe00`)**，**SuperKey: `qwer1234`**，**`[extras] num=0`（零嵌入 KPM）** | `6011bace70339f903c49cde80f0f92edc56310ca975fc47d570e5984d4a0fe10` |
| `sukisu_official_init_boot_vr.img` | `init_boot` 分区（8 MB） | 基于 Android 14 `init_boot.img` 由官方 `SukiSU-Nova v3.0.0` 执行 `--kmi android14-6.1 --block-module vr` 生成 | `c5194ab13abf17eca1c85cc63850a4ed28de284a84b24de532e7a8ffad984c8e` |
| `APatch_11307_6ccd02f_HEAD-release-signed.apk` | 手机端 APatch 管理器 | **必须与 `apatch_11307_qwer1234.img` 配套安装**（`KP 0.14.0` 采用 `root_superkey` 哈希校验，旧版 `11142` APK 无法识别） | `ebe74d0c404d438bae4a3195708463ec70e9e4e54450b51a991cc9e735e57be5` |
| `ksud-aarch64-linux-android` | SukiSU-Nova 官方工具 | `v3.0.0` 官方 ARM64 命令行程序，用于给任意新系统的 `init_boot.img` 打 `--block-module vr` | `61e81ce1d1508e2edbf9bcd2ec7bb5535bd4856f009509194f808631ae2e908f` |
| `init_boot.img` | 干净原厂 Android 14 `init_boot` | 未修改的原厂 `init_boot` 底包（8 MB） | `05c2e442590d84d6c4ab9bd30da4397c4708ca106b832c08100a499cc3895222` |
| `./tools_apatch_11307/` | APatch `11307` 离线修补组件 | 随仓库提供（`kpimg`、`libkptools.so`、`libmagiskboot.so`、`libkpatch.so`），支持免装 App 命令行修补新 `boot.img` | — |
| `./scan_vendor_boot.py` | `vendor_boot` 反 Root 模块扫描器 | 随仓库提供，自动扫描新系统 `vendor_boot.img` 中的 `vr.ko` / `vklp.ko` 及依赖关系 | — |

### 2. `vr.ko` 强杀机制与 `SukiSU-Nova` 无损拦截原理
- **`vr.ko` 的检测逻辑**：位于 `vendor_boot.img` 第一阶段 ramdisk（`/lib/modules/` 与 `/lib/modules/<kmi>/`），开机后显示为 `vr ... [permanent]`。其内部校验函数（`_pi_ea`）在 `sys_exit` / `commit_creds` 探针中检查所有 `uid/euid/fsuid == 0` 的任务：若 `cred` 4 组 Capabilities 右移 41 位非 0（APatch/KSU 默认填 `0xffffffffffffffff`）或命中 App 派生任务的 `task_struct` 标记字节，立即发送 `SIGKILL (9)` 静默强杀。
- **`mkp.ko` 的 EL2 只读锁**：MTK / vivo 的 `mkp.ko` 在 EL2 Hypervisor 层将已加载 `.ko` 模块的 `.text` 锁为 Stage-2 只读。**开机后切勿使用 KPM inline hook 修改已加载模块的代码段或执行 `rmmod mkp`，否则会触发 EL2 异常直接重启。**
- **`init_boot` 阶段根源阻断**：`SukiSU-Nova` 的 `ksud boot-patch --block-module vr` 向 `init_boot` 写入官方 `ksuinit` 与 `/ksu_config`（`block_modules=vr bundled=1`）。开机第 1 毫秒（早于 `/init.real` 加载任何模块、也早于 `insmod kernelsu.ko`），`ksuinit` 自动遍历 `/lib/modules` 及其子目录，校验 `modules.dep` 无反向依赖后向 **`modules.blocklist` 写入 `blocklist vr`**，使 Android `libmodprobe` 原生跳过 `vr.ko`（不触发 `-EPERM` 启动报错）。

### 3. 五条防变砖生死红线（每次刷机前必核！）
1. **红线 1：只能在用户态 `fastbootd`（`is-userspace: yes`）下刷入！**  
   vivo 普通白色 Bootloader Fastboot（`is-userspace: no`）受 `lk.img` 售后私钥挑战锁限制，任何 `flash` / `erase` / `set_active` 均报 `FAILED (remote: 'unknown reason')`，且不支持 `fastboot boot`。必须通过 `adb reboot fastboot`（或白色 Fastboot 选 `Enter Recovery` → 点 `Enter fastboot`）进 **`fastbootd`** 刷写！
2. **红线 2：严禁往 `boot` 内核镜像中嵌入（`Embed`）任何未经验证的早期 KPM！**  
   GKI 2.0 机型无独立 `recovery` 分区：**`Recovery` 与 `fastbootd` 共用 `boot` 分区内核，但完全不读 `init_boot` 分区**（已由 `lk.img` `0x56e38` 反汇编实锤）。因此只改 `init_boot` 零变砖风险；而刷入 `boot` 的镜像必须用 `kptools -l` 确认 **`[extras] num=0`**，一旦 `boot` 内核启动早期崩溃将连带丢失 `Recovery` 与 `fastbootd`！
3. **红线 3：严禁切换 A/B 槽位（绝对不要执行 `fastboot set_active`）！**  
   `fastbootd` 上报的 `slot-successful` 可能与底层相反，另一槽位可能为空。先查当前活动槽位（`a` 或 `b`），**当前在哪个槽位就只刷哪个槽位**。
4. **红线 4：检查电脑 `fastboot --version` 版本！**  
   建议使用官方 Android SDK Platform-Tools `36.0.x`（避开 `37.0.3` 刷写时动态探测 `super` 报错及自动 zero-pad 扩充镜像体积的问题）。
5. **红线 5：内核补丁版本与手机安装的 APatch APK 必须 1:1 同版！**  
   刷 `11307` (`KP 0.14.0`) 修补的 `boot` 必须装 `11307` APK，切勿混装旧版 APK。

---

## 二、场景 A：同机型、同内核、同版本直接复用现成镜像

### 1. 连接 ADB 核对适用条件
将下载的文件与本仓库放在同一目录下，`cd` 进入该目录并连接开启了 USB 调试的手机：
```bash
adb devices -l

# 若电脑连接了多台设备，设置目标手机序列号
SERIAL="替换为目标手机序列号"

adb -s "$SERIAL" shell '
  echo "机型代号 : $(getprop ro.vivo.product.model) / $(getprop ro.product.device)"
  echo "系统版本 : $(getprop ro.build.display.id)"
  echo "内核版本 : $(uname -r)"
  echo "当前槽位 : $(getprop ro.boot.slot_suffix)"
  echo "解锁状态 : $(getprop ro.boot.verifiedbootstate)"
'
```
**直接复用条件**（同时满足以下 3 项即可直接刷入现成镜像）：
1. **机型代号**：`V2359A` / `PD2309` / `PD2309M`（vivo X100s）；
2. **系统与内核版本**：Android 14 / OriginOS 4（如 `PD2309_A_14.0.24.25.W10.V000L1` 或同系 `6.1.xx-android14-11`）；
3. **解锁状态**：`orange`。

### 2. 四步刷入、清除数据与开机激活

#### 第 1 步：校验镜像 SHA-256 并切入用户态 `fastbootd`
```bash
# macOS 用 shasum -a 256，Linux 用 sha256sum
shasum -a 256 ./sukisu_official_init_boot_vr.img ./apatch_11307_qwer1234.img

# 从系统进入：adb -s "$SERIAL" reboot fastboot
# 若手机已在普通白色 Fastboot 界面，直接执行下面命令即可自动切入 fastbootd：
fastboot -s "$SERIAL" reboot fastboot

fastboot -s "$SERIAL" getvar is-userspace   # 必须输出 yes！
fastboot -s "$SERIAL" getvar current-slot   # 确认当前槽位（以下以 a 为例；若为 b 则改刷 _b）
```

#### 第 2 步：刷入 `init_boot_a` 与 `boot_a` 并重启（严禁执行 `set_active` 切槽！）
```bash
fastboot -s "$SERIAL" flash init_boot_a ./sukisu_official_init_boot_vr.img
fastboot -s "$SERIAL" flash boot_a ./apatch_11307_qwer1234.img
fastboot -s "$SERIAL" reboot
```

#### 第 3 步：【首次刷入必做！】在 vivo Recovery 执行“清除数据”
> [!IMPORTANT]
> **首次从 vivo 原厂 96MB 内核切换刷入 64MB GKI（`apatch_11307_qwer1234.img`）后，手机重启会自动进入 vivo Recovery 界面，不清除数据将无法开机进系统！**
> 1. 在手机屏幕 Recovery 界面点击：**清除数据 → 清除所有数据**；
> 2. 清除完成后点击 **重启**，等待约 1~2 分钟进入系统初始桌面，完成开机引导并重新打开 **开发者选项 → USB 调试**。
> *(注：仅首次从原厂内核切入 GKI 时需要清除一次数据；后续同在 GKI 内核下重刷或更新 `init_boot` / `boot` 均无需再清数据。)*

#### 第 4 步：开机验证 `vr.ko` 已消失并激活 APatch `11307`
```bash
# 1. 输出中不再包含 "vr " 行即证明拦截成功
adb -s "$SERIAL" shell 'grep -E "^(vr|mkp) " /proc/modules'

# 2. 安装配套 APatch 11307 管理器（屏幕若弹出安装确认框请点继续安装）
adb -s "$SERIAL" install -r ./APatch_11307_6ccd02f_HEAD-release-signed.apk
```
打开手机上的 **APatch (`11307`)** → 点击右上角钥匙图标输入超级密钥 **`qwer1234`** → 看到“内核补丁：工作中 (`0.14.0`)”后，点击下方 **“安装系统补丁 (AndroidPatch)”** → **直接安装** → 完成！

---

## 三、场景 B：全新系统版本 / 其他机型从 0 到 1 自制完整流程

当面对**全新系统版本**（如升级至 Android 15 / 16）或**其他 vivo / iQOO 机型**时，严禁跨大版本混刷旧 `init_boot`，按以下 6 步从零构建：

### Step 1：真机只读摸底
执行第二章第 1 节的 `adb shell` 命令，记录：**硬件代号**（如 `PD2359` / `PD2309` / `PD2324`）、**精确系统版本号**（`ro.build.display.id`）、**内核 KMI**（`uname -r`）以及**当前活动槽位**（`_a` 或 `_b`）。

### Step 2：从固件站获取同版本原厂包并定向提取镜像
1. 浏览器访问 **https://rom.oppo.help/** ，选择品牌 **`vivo`**，输入手机硬件代号（如 `PD2359` / `PD2309` / `PD2324`），下载与手机 **`ro.build.display.id` 一致** 的主固件包（`*.bsp.tar.gz`）。
2. **无需解压整个 11GB 压缩包**，直接定向提取 `boot.img`、`init_boot.img`、`vendor_boot.img`：
   ```bash
   mkdir -p ./new_rom_imgs
   tar -ztvf /path/to/固件包.bsp.tar.gz | grep -E "/(boot|init_boot|vendor_boot)\.img$"
   tar -zxvf /path/to/固件包.bsp.tar.gz -C ./new_rom_imgs \
     "*/boot.img" "*/init_boot.img" "*/vendor_boot.img"
   ```
   *(若下载的是 OTA `.zip` 包：直含 `.img` 用 `unzip` 提取；含 `payload.bin` 用 `payload-dumper-go -o ./new_rom_imgs -p boot,init_boot,vendor_boot 固件包.zip` 提取。)*

### Step 3：扫描新系统 `vendor_boot.img` 确认反 Root 模块名
新系统除 `vr.ko` 外可能新增 `vklp.ko`。运行本仓库自带的 `./scan_vendor_boot.py`（需装有 `python3` 与 `lz4`）：
```bash
python3 ./scan_vendor_boot.py ./new_rom_imgs/替换为实际子目录/vendor_boot.img
```
- 仅命中 `vr.ko` → `--block-module vr`；同时命中 `vr.ko` 与 `vklp.ko` → `--block-module vr,vklp`。
- **注意**：切勿将 `mkp` 加入拦截列表（部分显示/存储模块依赖 `mkp.ko`）。

### Step 4：用官方 `SukiSU-Nova` 修补新系统的原厂 `init_boot.img`
按 Step 1 的 `uname -r` 对应选择 `--kmi`（`android13-5.15` / `android14-5.15` / `android14-6.1` / `android15-6.6` / `android16-6.12`），利用手机 `/data/local/tmp` 免 Root 生成补丁镜像并自检：

```bash
NEW_INIT_BOOT="./new_rom_imgs/替换为实际子目录/init_boot.img"
KMI="android14-6.1"       # <- 改为新系统实际的 KMI！
BLOCK_LIST="vr"           # <- 按 Step 3 扫描结果填写

adb -s "$SERIAL" shell 'rm -rf /data/local/tmp/sukisu_work && mkdir -p /data/local/tmp/sukisu_work'
adb -s "$SERIAL" push \
  ./ksud-aarch64-linux-android \
  ./tools_apatch_11307/libmagiskboot.so \
  "$NEW_INIT_BOOT" \
  /data/local/tmp/sukisu_work/

adb -s "$SERIAL" shell "
  set -e
  cd /data/local/tmp/sukisu_work
  chmod 755 ksud-aarch64-linux-android libmagiskboot.so
  ./ksud-aarch64-linux-android boot-patch \
    -b /data/local/tmp/sukisu_work/init_boot.img \
    --kmi $KMI \
    --partition init_boot \
    --block-module $BLOCK_LIST \
    -o /data/local/tmp/sukisu_work \
    --out-name init_boot_sukisu_novr.img
  mkdir verify && cd verify
  ../libmagiskboot.so unpack ../init_boot_sukisu_novr.img
  ../libmagiskboot.so cpio ramdisk.cpio 'extract ksu_config ksu_config'
  echo -n '核对 ksu_config 内容: ' && cat ksu_config && echo ''
"

adb -s "$SERIAL" pull /data/local/tmp/sukisu_work/init_boot_sukisu_novr.img ./new_rom_imgs/init_boot_sukisu_novr.img
adb -s "$SERIAL" shell 'rm -rf /data/local/tmp/sukisu_work'
```

### Step 5：用 `APatch` 修补新系统的原厂 `boot.img`
首选直接修补 Step 2 提取的**本机新系统原厂 `boot.img`**（保留 100% 原厂定制驱动，免清数据）：
- **密钥参数说明**：
  - `-S <KEY>`（大写 `--root-skey`）：启用 SHA-256 `root_superkey` 哈希校验；
  - `-s <KEY>`（小写 `--skey`）：直接将明文 `superkey` 写入 `boot.img`（方便开机后直接通过命令行 `kpatch` 动态加载 KPM）。

```bash
NEW_STOCK_BOOT="./new_rom_imgs/替换为实际子目录/boot.img"
SUPERKEY="qwer1234"

adb -s "$SERIAL" shell 'rm -rf /data/local/tmp/ap_work && mkdir -p /data/local/tmp/ap_work'
adb -s "$SERIAL" push \
  ./tools_apatch_11307/kpimg \
  ./tools_apatch_11307/libkptools.so \
  ./tools_apatch_11307/libmagiskboot.so \
  "$NEW_STOCK_BOOT" \
  /data/local/tmp/ap_work/

adb -s "$SERIAL" shell "
  set -e
  cd /data/local/tmp/ap_work
  chmod 755 libkptools.so libmagiskboot.so
  ./libmagiskboot.so unpack boot.img
  mv kernel kernel.ori
  ./libkptools.so -p -i kernel.ori -s '$SUPERKEY' -k kpimg -o kernel
  echo '=== 安全闸门：确认 [extras] 下 num=0 ==='
  ./libkptools.so -l -i kernel
  ./libmagiskboot.so repack boot.img boot_apatch_qwer1234.img
"

adb -s "$SERIAL" pull /data/local/tmp/ap_work/boot_apatch_qwer1234.img ./new_rom_imgs/boot_apatch_qwer1234.img
adb -s "$SERIAL" shell 'rm -rf /data/local/tmp/ap_work'
```
*(备选：若个别版本原厂内核符号特殊裁剪导致 `libkptools.so -p` 报错，可下载与 `uname -r` 同 KMI 的官方通用 GKI `boot.img` 用上述同一命令修补；首次从原厂内核切通用 GKI 需在 Recovery 清一次数据。)*

### Step 6：两步隔离零变砖刷入法（新系统首次测试必守！）
1. **第一小步：先只刷 `init_boot`（保持原厂 `boot` 不动，100% 零风险）**
   ```bash
   adb -s "$SERIAL" reboot fastboot
   fastboot -s "$SERIAL" getvar is-userspace   # 必须为 yes！
   fastboot -s "$SERIAL" getvar current-slot   # 确认当前槽位（a 或 b）

   fastboot -s "$SERIAL" flash init_boot_a ./new_rom_imgs/init_boot_sukisu_novr.img
   fastboot -s "$SERIAL" reboot
   ```
   开机后执行 `adb -s "$SERIAL" shell 'grep -E "^(vr|vklp) " /proc/modules'`，确认正常进桌面且输出为空（`vr.ko` 已成功拦截）。
2. **第二小步：再刷入核验过 `[extras] num=0` 的 APatch `boot`**
   ```bash
   adb -s "$SERIAL" reboot fastboot
   fastboot -s "$SERIAL" getvar is-userspace   # 必须为 yes！
   fastboot -s "$SERIAL" flash boot_a ./new_rom_imgs/boot_apatch_qwer1234.img
   fastboot -s "$SERIAL" reboot
   ```
3. **开机安装同版 APatch APK 并激活系统补丁**：
   ```bash
   adb -s "$SERIAL" install -r ./APatch_11307_6ccd02f_HEAD-release-signed.apk
   ```
   打开 APatch → 输入 `qwer1234` → 点击 **“安装系统补丁 (AndroidPatch)”** → **直接安装** → 完成！

---

## 四、在 APatch `11307` (`KP 0.14.0` / `0xe00`) 上加载 KPM 内核模块的正确方式

新版 `KP 0.14.0` (`0xe00`) **完全支持**动态加载 KPM（`SUPERCALL_KPM_LOAD = 0x1020`），若遇到 `kpm load` 返回 `-1`，通常是使用了旧版 `0xd09` 的 `kpatch` 客户端导致高 16 位密钥滚动哈希校验未通过。正确用法如下：

1. **命令行动态加载（必须使用同版 `11307` 的 `kpatch`，切勿混用旧版 `kpatch`）**：
   ```bash
   # 安装完 AndroidPatch 后直接调用内置同版 kpatch（或使用 ./tools_apatch_11307/libkpatch.so）
   /data/adb/ap/bin/kpatch qwer1234 kpm load /data/local/tmp/your_module.kpm
   /data/adb/ap/bin/kpatch qwer1234 kpm list
   ```
2. **App 界面动态加载**：打开 APatch `11307` → 底部 **「KPM」** → 右下角选择 **「加载（Load）」**（**不要选嵌入 Embed**）。
3. **免修改 `boot.img` 的安全开机自启（`0xe00` 新特性）**：  
   在动态 `Load` 测试确认 KPM 稳定不崩溃后，可将其放入 `/data/adb/ap/kpm/<模块名>/<模块名>.kpm`（`chmod 644`）。APatch 会在每次开机 `post-fs-data` 阶段自动加载，且支持**开机安全模式自动跳过加载**（`post-fs-data: safe mode, skip ap KPM loading`），彻底告别因 `Embed` 损坏 `boot` 导致的变砖风险。

---

## 五、应急恢复手册

只要未向 `boot` 嵌入坏 KPM、未执行 `set_active` 切空槽，任何时候进不了桌面均可一秒恢复：
1. 长按 **电源键 + 音量上键**（或强制重启时按住 **音量下键**）进入白色 **vivo Fastboot** 界面；
2. 按音量键选择 **`Enter Recovery`**，按电源键确认；
3. 在 Recovery 界面点击 **`Enter fastboot`** 进入 **`fastbootd`**；
4. 在电脑终端执行：
   ```bash
   fastboot getvar is-userspace   # 确认输出 yes
   fastboot getvar current-slot   # 确认当前槽位（a 或 b）

   fastboot flash init_boot_a ./sukisu_official_init_boot_vr.img
   fastboot flash boot_a ./apatch_11307_qwer1234.img
   fastboot reboot
   ```
