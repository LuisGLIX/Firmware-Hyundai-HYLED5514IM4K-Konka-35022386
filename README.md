# Patched Master Firmware - Hyundai HYLED5514IM4K (Konka 35022386)

Clean, patched, and validated base firmware (`MacanUpgrade.bin`) for **Hyundai HYLED5514IM4K** TVs with a **Konka 35022386** mainboard and **LSC550FN11** panel (Android 6.0).

### Why This Firmware Exists & How It Was Ported
This firmware **is not an official Hyundai factory dump** for the `HYLED5514IM4K`. It started from a donor `MacanUpgrade.bin` from another TV on the same platform (exact donor model unknown) whose system booted fine, but caused **display alignment/offset issues** on this TV.

Using panel timing parameters referenced from **Hyundai H-LED55U627SS2S** for the **LSC550FN11** panel (`PNL_72002110YTK_LSC550FN11`) as a reference—without assuming the two TV models are identical—the firmware was manually patched to fix the display offset and keep the screen properly aligned across regions and channel tuning:
* **Display offset & panel timings:** Patched `m_bPanelDualPort = 0`, `bTIMode = 0`, HTotal/VTotal timings, and DCLK in `tvconfig` to eliminate display alignment issues.
* **Per-region tuner/channel packages (`imagebackup`):** Patched all 3 regional packages (`MacanUpgrade_isdb.bin`, `MacanUpgrade_dvb.bin`, and `MacanUpgrade_atsc.bin`) with recalculated CRCs so switching regions for TV channels during initial setup does not break display alignment.
* **Removed `MultiTvServer` crash:** Removed `/system/app/MultiScreenTvService` from `system.img` since Miracast/Mcast is not used and the service caused constant force-close popups.
* **Clean & safe base:** Factory-clean `userdata` and `cache` (no personal data), without including or overwriting unique factory partitions (`certificate`, `hdcp`, `mac`).

> **⚠️ IMPORTANT NOTICE / DISCLAIMER:**  
> This project is **100% experimental**. Flashing modified firmware carries real risks (black screen, display issues, or irreversible brick). **Use strictly at your own risk.** I am not responsible for any damage, malfunctions, data loss, or bricked devices resulting from the use of these files. **Do not flash on different mainboards or panels.**

---

## Hardware Compatibility
* **Tested Model:** Hyundai HYLED5514IM4K (55" 4K)
* **Mainboard:** Konka `35022386`
* **Panel:** `PNL_72002110YTK_LSC550FN11` (panel timing reference from Hyundai `H-LED55U627SS2S`; models are not assumed identical)
* **OS:** Android 6.0 (MStar)

## What Changes After Flashing
* **Boot animation:** Completely changes from the stock animation to the one included in this firmware build.
* **App store:** Does **not** include an app store by default. You can sideload an alternative store such as **Aptoide** over **ADB** (`adb install aptoide.apk`) or install APKs directly.
* **Region selection:** Allows selecting **ISDB-T, DVB-T, or ATSC** during initial setup with patched panel parameters already applied.

## USB Installation
1. Download `MacanUpgrade.bin` from the **Releases** section of this repository.
2. Format a USB flash drive (preferably USB 2.0) to **FAT32** and copy `MacanUpgrade.bin` to the root of the drive.
3. Unplug the TV from power, insert the USB drive, and plug the TV back into power.
4. Press the power button once, then immediately press and hold the **Volume Up** button until the automatic update screen appears.
5. **Do not unplug the TV** until the progress bar finishes and it automatically reboots into the initial setup wizard.

## Tools Used
* [mstar-bin-tool](https://github.com/dipcore/mstar-bin-tool) for unpacking and repacking.
* WSL (Ubuntu) for editing `ext4` partitions (`system.img` and `imagebackup.img`) while preserving permissions and structure.
* Custom Python scripts for binary patching and CRC verification.
