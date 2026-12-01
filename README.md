# Patched Master Firmware - Hyundai HYLED5514IM4K (Konka 35022386)

Clean, patched, and validated base firmware (`MacanUpgrade_FULL_FIXED.bin`) for **Hyundai HYLED5514IM4K** TVs with a **Konka 35022386** mainboard and **LSC550FN11** panel (Android 6.0).

### Project Origin
This firmware **is not an official Hyundai factory dump**. It was built from a `MacanUpgrade.bin` file belonging to another TV running the same platform (exact donor model unknown) and manually patched at the panel, region, and system levels to work smoothly on the **HYLED5514IM4K**.

> **⚠️ IMPORTANT NOTICE / DISCLAIMER:**  
> This project is **100% experimental**. Flashing modified firmware carries real risks (black screen, inverted image, or irreversible brick). **Use strictly at your own risk.** I am not responsible for any damage, malfunctions, data loss, or bricked devices resulting from the use of these files. **Do not flash on different mainboards or panels.**

---

## Hardware Compatibility
* **Tested Model:** Hyundai HYLED5514IM4K (55" 4K)
* **Mainboard:** Konka `35022386`
* **Panel:** `PNL_72002110YTK_LSC550FN11`
* **OS:** Android 6.0 (MStar)

## Included Changes & Patches
1. **Panel Patch in `tvconfig` and All 3 Regions (`imagebackup`):**
   * Fixed display parameters for the `PNL_72002110YTK_LSC550FN11` panel (`m_bPanelDualPort = 0`, `bTIMode = 0`, HTotal/VTotal timings, and DCLK) in both the main `tvconfig` and all 3 regional packages (`MacanUpgrade_isdb.bin`, `MacanUpgrade_dvb.bin`, and `MacanUpgrade_atsc.bin`) with recalculated CRCs.
   * Allows selecting **ISDB-T, DVB-T, or ATSC** during initial setup without breaking the display configuration.
2. **Removed `MultiTvServer` Crash (`MultiScreenTvService`):**
   * Removed `/system/app/MultiScreenTvService` from `system.img`.
   * *Note:* Since Miracast/Mcast is never used and this service caused constant force-close popups on screen, it was removed outright instead of attempting to fix it.
3. **Clean & Safe Image for Sharing:**
   * Factory-clean `userdata` and `cache` (no personal accounts or settings).
   * Does not include or overwrite unique factory partitions (`certificate`, `hdcp`, `mac`).

## USB Installation
1. Download `MacanUpgrade_FULL_FIXED.bin` from the **Releases** section of this repository.
2. Format a USB flash drive (preferably USB 2.0) to **FAT32**.
3. Copy the file to the root of the USB drive and rename it to **`MacanUpgrade.bin`**.
4. Plug the USB drive into the TV, trigger the USB firmware update, and **do not unplug the TV** until the progress bar finishes and it automatically reboots into the initial setup wizard.

## Tools Used
* [mstar-bin-tool](https://github.com/dipcore/mstar-bin-tool) for unpacking and repacking.
* WSL (Ubuntu) for clean editing of `ext4` partitions (`system.img` and `imagebackup.img`) while preserving permissions and structure.
* Custom Python scripts for binary patching and CRC verification.
