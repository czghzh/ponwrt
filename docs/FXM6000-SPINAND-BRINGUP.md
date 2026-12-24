# FXM6000 SPI-NAND variant: bring-up gate

Baseline: czghzh/ponwrt pr/zte-zx27913x commit 891eb0028bc23f1c6fe0e1e4138f499c546a7487, verified Git tree 9d9d1758571bb1caa3a98b41d4922e748c09454d. The 14-commit replay has the same tree; replay commit IDs differ.

## Hardware evidence
- Stock U-Boot 2021.01 (2025-10-29), ZX279133 dual A53 1 GHz, DDR3 512 MiB.
- Stock selected U-Boot FDT: board_info_id 0x01080281 V6.0. SPI NAND a1:d2:a1 PN26G02A, 256 MiB, page 2048, erase 128 KiB, OOB 128. WOE reserved RAM 0x91000000+0x02200000. Original FDT, logs and calibration stay local only.
- Stock mtd list covers 246 MiB; final unallocated 10 MiB is read-only in probe to capture complete address space. No overlapping whole alias.
- ZWRT FXM6000 reference is VID 0x01080481, **parallel NAND**. Its boot layout is similar but controller, PHY and reserved memory differ. Community initramfs image verified SHA256 1e9b0983b9a6e01ad54df7987c77e071f51659c4260771e9ac8eec00694ee2ad; not used as a flash image or uploaded.
- Stock U-Boot 2.5G port link failed during ping; no external PHY identity proven. Internal GE, PCIe reset/power, PON and FTTR require separate evidence. No other board's pinmux or PHY values copied.
- References: https://github.com/czghzh/ponwrt/tree/pr/zte-zx27913x and https://github.com/fxfall/ZWRT/blob/next/docs/flashing/ttl-flash-fxm6000.md.

## First milestone
Independent profile cmcc_fxm6000-spinand. Serial UART, SPI NAND and stock-enabled xHCI only. All 15 partitions read-only, no UBI auto-attach labels, no sysupgrade or factory image, explicit platform upgrade refusal even if invoked manually. No PON/FTTR/Wi-Fi/Ethernet yet. The probe uses conservative SPI frequency; validate JEDEC/ECC/reads before enabling more.

## Acceptance gates
1. Local compile initramfs FIT, verify DTB and config exact; do not advertise persistent support. Verify serial RAM boot, /proc/mtd sizes, all read-only flags, SPI JEDEC and ECC, USB enumeration; back up raw NAND partitions with checksums and bad-block report; no writes.
2. Implement internal wired GE and external PHY only after stock runtime/board evidence; separately validate Wi-Fi caldata and PON/FTTR. Slave is independent device requiring its own model/SoC/flash/FDT.
3. Design zxboot dual-slot/concatenated UBI migration separately; verify exact FIT VID and boot behavior with full recovery backup, reject all existing other-board images. Release only after real persistent boot, reboot and rollback validation.

## Stage 2 (2026-12-24)

Stage 1 booted on the actual SPI-NAND board (Linux 6.18.67, both CPU cores, 256 MiB Fudan SPI-NAND, all 15 partitions kernel-read-only, zero ECC failures reported, 3 bad blocks only in reserved tail, four USB root hubs). No external USB disk is attached. Build retry used Linux-only PATH to fix package/install GNU find -execdir failure. No flash image was produced or written. Next, probe internal GE ports 1..3 only (reference FXM6000 and G7615AV5 agree on PHY 11..13, GMII); reserve isolated IDM DMA and omit WOE phandle, external PHY, GPIO reset, companion/miniOLT, PON and PCIe. Maintain full read-only partition protection until complete backup/readback and recovery evidence. GE driver initialization and wiring are not yet hardware-verified.

## Stage 3: DMA coherency A/B (candidate)

Stage 2 GE-only boot detects LAN2 1 Gb/s full duplex. Linux TX completion counter increments, but a Windows wired-only capture has only outbound ARP requests and no router replies. A standalone ARM64 SIOCETHTOOL reader confirms eight additional IDM completions on controlled ARP retry traffic while SIPC/PPU/RED forwarding counters did not move. This is not yet proof of a cache-coherency defect. The FXM6000 ZWRT reference NPPT node does not declare dma-coherent and has an explicit IDM CCI syscon; the stock selected bootloader FDT does not declare NPPT coherent either. Test the board-specific noncoherent DMA mapping only, leaving all driver, ports, power/reset, WOE, PHY and partitions unchanged. No undocumented CCI writes. Revert if Ethernet fails or regressions appear; further WOE performance requires verified CCI configuration. Six key original partitions verified on host using ECC-corrected, bad-block-padded NAND reads and SHA256; remaining full backup pending.

## Stage 3 result and stage 4 PCIe enumeration

Stage 3 noncoherent-only DT change restored actual LAN2 wire TX/RX: FXM6000-to-PC 4/4 ICMP (0.481–1.169 ms; no errors/drops); PC-to-FXM6000 3/3 after a RAM-only narrow ICMP firewall rule. Direct TCP receiver then transferred all 15 ECC-corrected NAND partitions (256 MiB), raw device and received SHA256 matched individually. Raw+OOB independent dump is in progress. This strongly supports the board-specific DMA coherency mismatch; no shared Ethernet driver change. The WLAN JFFS2 backup contains MT7916_EEPROM.bin, reconstructed from 195 CRC-valid data nodes, all 655360 bytes covered, first little-endian chip word 0x7916. Per-device calibration is strictly local and never committed. Next enumerate both PCIe controllers without radio driver or unverified GPIO; actual endpoints must be confirmed before loading Wi-Fi and WOE. Both hosts are enabled in the exact stock selected FDT as well as the ZWRT FXM6000 reference.

## Stage 4 result / stage 5 PCIe speed candidate

Both PCIe root ports initialized in RAM; PCIe0 has no endpoint. PCIe1 enumerated 14c3:7906 (MT7916) at 0001:01:00.0, BAR0 0x30200000; endpoint advertises 5.0 GT/s x2 capability but current link is Gen1 x1, root port max 2.5 GT/s x1. Shared PonWRT DTS sets PCIe1 max-link-speed=1; exact stock sets target-speed=3 and existing driver supports Gen2. Test board-only max-link-speed=2 with no radio driver, keep fallback stage4. GE stayed working (3/3 ping). Both 256 MiB corrected main-area and 272 MiB raw+OOB backups were independently decompressed and hash-verified; all 30 partition archives local.

## Stage 5 result / stage 6 MT7916 radio candidate

Gen2 target produced root and endpoint Gen2 capability, but the physical link stayed Gen1 x1; a standard PCIe Link Control retrain likewise failed to reach Gen2. Existing GE remained working. Do not invent PHY tuning; fall back to verified Gen1 and continue functional radio work. Actual WLAN JFFS2 readonly mount exposed /MT7916_EEPROM.bin exactly matching the offline reconstructed 655360-byte file SHA256; MT7916 chip ID, valid MAC and precal flag zero verified, 2.4/5 GHz bands confirmed. Board-scoped runtime loader uses the original RO wlan MTD, checks file size and chip ID, copies to RAM and symlinks firmware path, and the driver fails closed on invalid/missing calibration rather than applying generic EEPROM. No EEPROM bytes or device identity are committed. First radio build excludes WOE phandle and PON/FTTR; verify 2 band PHY enumeration, no unrequested persistent config and default disabled radio before WOE follow-up.

Stage 6 first build compiled wireless packages but rootfs APK solver rejected iwinfo because libiwinfo was not selected with WIFI_SCRIPTS_UCODE. Explicitly select libiwinfo and libiwinfo-data in the FXM profile and verify resolved config before retry; no wireless driver or hardware change.

## Stage 6 result / stage 7 WOE candidate

Stage 6b booted actual MT7916 on Gen1 PCIe1: original OEM calibration file hash exactly matched, patched driver explicitly logged loaded OEM calibration, WM/WA firmware initialized and both 2.4 and 5 GHz PHYs registered. The generic wifi-scripts default generated active APs unexpectedly; both were immediately disabled in RAM and no configuration was persisted. Stage 7 gates generated APs disabled on FXM6000 only, keeping all other models unchanged, and provides the original 34 MiB WOE reserve plus actual MT7916 BAR0 (0x30200000). WOE driver uses MEMREMAP_WC on this reserve and bounds-checks carveout; no new unknown physical register writes added. Verify WOE initialization, attachment, both PHYs, LAN2, and no automatic AP before transmission/performance tests.

## Stage 7 result / stage 8 LAN bridge

Stage 7 WOE v2 reserve initialized on the actual board (25,669,632 of 35,651,584 bytes); both WOE engines attach/start with the MT7916 and both bands enumerate, generated radios and interfaces are disabled. No wireless client traffic or throughput has been measured; hardware TX counters remain zero. After reconnecting, LAN2 and the temporary RAM br-lan containing LAN2/3/4 were directly tested (3/3 ICMP, 0.432-0.813 ms), and the original read-only parameter-tag parser returned a valid nonzero MAC. Stage 8 adds board-specific LAN bridge generation with an unicast MAC gate and no WAN/2.5G/PON claims; all original flash partitions remain read-only.

## Stage 8 result / stage 9 companion identity and performance tooling

Stage 8 FIT booted; br-lan automatically contains lan2/3/4, LAN MAC matches parsed board JSON and 3/3 ICMP reached PC (0.401-0.797 ms). All 15 MTD flags remain 0x0, both WOE engines started, radios disabled, OEM calibration loaded. Stock U-Boot help confirms `zxboot mode <safemode>` but no documented inactive slot selector; `mtd read` and `bootm` are available. The ZWRT parallel-NAND persistent scheme is explicitly unverified and destructive to both stock kernel slots; do not adopt it blindly. Stage 9 uses the existing SSP0 signature read only, board-gated and nonfatal; no GPIO, companion power, trunk, or PHY initialization. This can establish companion identity, not PHY identity or physical link. Add iperf3 to allow on-board measurements before enabling Wi-Fi for an authorized client.

## Stage 9 result / stage 10 bridge flowtable dependencies

Stage 9 RAM boot passed (iperf3 3.22.1, two WOE engines started, OEM calibration and disabled radios, 15 readonly MTD flags). SSP0 identity probe returned -ENODEV, reg4c=0 and xpcs2_id=0: companion unconfirmed, not proof of absence; no reset/power actions. Wired PC 192.168.1.100 and device LAN2/1Gbps direct endpoint TCP receiver rates: PC-to-device single 757.56 Mb/s, 4 streams 948.85; device-to-PC single 942.81, 4 streams 949.15. Single receiver CPU 92%; these are CPU endpoint results, not Wi-Fi or forwarding performance. No PC Wi-Fi change. First incoming tests rejected because fw4 generated bridge flowtable expression with EPROTO; temporary narrow RAM TCP test rule was removed and iperf3 stopped. Real `fw4 print` locates error in table bridge fw4, `nf_conntrack_bridge` is absent; disabling HW only still fails, disabling both flow modes makes `fw4 check` succeed and br-lan input correct. Stage 10 adds the same bridge conntrack/nft/offload packages as the existing ZX279133 board profiles; verify actual fw4 check and native bridge flow offload; leave WOE independent.

## Stage 10 result / stage 11 MDIO1 identification

Stage 10 boot and firewall verified: nf_conntrack_bridge loaded, real fw4 check=0, both default IP flow modes =1, bridge fw4 flowtable has lan2/3/4 and offload flag, br-lan inbound rule present, PC ping 2/2 without any temporary rule, router ping 3/3, dual WOE still started, all MTD readonly. No actual bridge/Wi-Fi forwarding load measured. Stage 9 SSP0 clocks were 25 MHz, vs actual OEM FDT SPI max 5 MHz; MDIO1 idle clocks 2.5 MHz but disabled. Original board FDT directly confirms MDIO1 0x14f02000 status okay, p2-0/p2-1 and external PHY hint 5, SSP0 p1-0/2/3/4, pinctrl 0x10e20000 and mux bank ranges. ZWRT a73ee058 patches-7.3/250-mdio-zx279133.patch native C22/C45 controller and 110-pinctrl-zx279133.patch provide exact register and mux interpretation. Stage 11 adds only board-local clock/resource settings and read-only read-ID transactions, skips unmatched pinmux (no pad mux rewrite, no PHY/GPIO/companion write) and lowers SSP0 divider to <= OEM 5MHz; GE, radios, WOE and readonly flash unchanged. A negative signature is not evidence of absent hardware.

## Stage 11 result / stage 12 SSP0 exact pinmux probe

Stage 11 actual native MDIO1 PHY5 C22 and C45 MMD1 both ID 0x4f51ea19, exact PHY_ID_YT8821 in Linux 6.18.67 motorcomm.c (YT8821 2.5Gbps PHY). MDIO1 mux=0 and controller clock 2.5MHz; SSP0 5MHz, actual mux masked 0x541 instead of OEM target 0. This explains why previous SSP0 read had all-zero reply; not evidence that companion exists yet. Stage 12 temporarily selects only the four verified OEM SSP0 pins from the observed 0x541 state (p1-0/2/3/4, mask 0xfc7); verifies readback, reads existing signature, restores original masked fields on all exits, preserves unrelated pins; no reset/power/companion writes. GE 3/3 ping, fw4 check, OEM calibration, dual WOE, default radio disabled and 15 RO MTD passed in stage 11.

## Stage 12 result / stage 13 native Motorcomm PHY binding

Stage 12 RAM result: exact verified SSP0 mux temporarily selected; read ret=0, reg4c=0x201d0000, xpcs2_id=0x000000c2, restored 0x541; confirms responding companion in original ZX279201 path. YT8821 C22/C45 ID still 0x4f51ea19, GE and firewall check, OEM calibration, both WOE and all fifteen MTD read-only flags normal. Stage 13 adds independent MDIO1 C22/C45 bus restricted to address 5, registration gated on exact ID from both protocols, explicit C22 OF PHY@5, native kmod-phy-motorcomm. No lan1 MAC/PHY attachment, reset GPIO or trunk init yet. Native Linux YT8821 driver on 2500BASE-X uses fixed host SerDes and pause rate matching (copper rate separate); avoid RTL8226-specific callbacks in future.

## Stage 14 candidate: 2.5G Ethernet path

ZX201 ID 0x201d verified on actual hardware and ZWRT 433-mfd-zx279201.patch. ZWRT 431-net-zx279133-10gbaser-qmg32b-companion.patch confirms 0x0703 tag and internal 10G conduit; existing Wenzai trunk/XMAC3 routines configure the same Ethernet topology. Only after matching both YT8821 ID protocols and actual companion signature, stage 14 retains verified SSP0 mux, initializes XMAC0/XMAC2 10G trunk, checks both PCS link bits, configures XMAC3 2500BASE-X MAC disabled, registers lan1 only if successful. On failure disables these MACs, restores mux and keeps GE; no companion reset, GPIO, optics or miniOLT initialization. LAN1 is NOT part of default bridge until physical validation. Native YT8821 driver must be bound before open; fixed host 2500/full, shaper follows copper speed and all RTL-specific PHY functions bypassed. No Wi-Fi traffic or persistent flash validation claimed.

## Stage 14 real hardware results (2026-12-24)

- Linux RAM image with full 2.5G Ethernet candidate booted. MDIO1 binds the native Linux YT8821 driver (exact 0x4f51ea19), internal 10GBASE-R reports SoC PCS=1 and companion PCS=1, XMAC3 fixed host 2500BASE-X, physical LAN1 reports 2500 Mbps full duplex. Wired PC independently confirms 2.5Gbps, ICMP 2/2 <1ms. Four parallel TCP streams, direct PC <-> device CPU endpoint, receiver: PC-to-device 1765.27 Mbps, reverse 1700.76 Mbps / zero TCP retransmits (router CPU 194.86% reverse, not a forwarding benchmark). Verified stage 14 firmware hash 94548fb7139e16efb86c0b6e7aaea80499b768642b6d55385abfad7704b0bc10. Default LAN1 still intentionally excluded from bridge; runtime testing added LAN1.
- Stage 13 Wi-Fi: real MT7916 DBDC AP HE80, 2x2 MCS11 1200.9Mbps peer rates; client-to-device four TCP streams 930 Mbps average 41 s; dual WOE initialized and actual WOE1 hw_tx_done advanced to 195519, tokens_freed matched, tkpla_miss=0. HE160 configured in CN on channel 36, client HE RX/TX 160 and MCS0-11 NSS2 confirmed; client-to-device TCP 1.60 Gbps (4 seconds) and 1.52 Gbps (6 seconds), reverse TCP 659 Mbps (50 seconds, zero sender retransmits); AP TX rate samples often 80MHz despite client RX HE160 capability, still under investigation. UDP 1.24 Gbps receiver with 20% loss; not a lossless benchmark. CPU endpoint versus hardware forwarding results explicitly distinct.
- No original flash modification by the probe; all 15 MTD partitions remain readonly, OEM calibration never included with source. Original complete main-area and raw+OOB backups verified locally. No PON or FTTR support claimed, no persistent sysupgrade or factory images. This is a draft RAM-only board bring-up for VID 01080281, not an installable production build.

## Stage 15/16: actual persistent boot (2026-12-24)

This is a local provisioning proof for **SPI-NAND VID 01080281 only**, not a universal
FXM6000 factory image. Stock U-Boot 2021.01 stays intact. Stage 14 first booted
from the exact original kernel0 slot with a board-matched ZXBOOT header and
conf@01080281; stage 15 split this slot into 16 MiB kernel + 16 MiB UBI,
then stage 16 improved the layout to **8 MiB kernel0 + 24 MiB UBI**:

| Range (absolute) | Size | Runtime access |
|---|---:|---|
| 0x00200000..0x00a00000 | 8 MiB | read-only kernel0 prefix |
| 0x00a00000..0x02200000 | 24 MiB | UBI, the only writable MTD |
| All remaining original ranges | unchanged | read-only |

The original ECC-corrected and raw+OOB NAND backups and original kernel0/kernel1
rollback copies were independently hash-verified before changing kernel0.
The stock bootloader selected the OEM VID FIT configuration and loaded the new
kernel directly from flash after reset; no TFTP needed for normal startup.
The original kernel1 CRC was checked before and after; the UBI tail CRC was
checked before and after writing the prefix. No bootloader, calibration,
parameter, usercfg, original secondary kernel, app or reserved partition was
intentionally written. Stock firmware boot-state updates are separate from
this provisioning operation.

Actual stage 16 results:
- 192 good UBI PEBs, zero bad PEBs in that range; rootfs dynamic 8 MiB,
  rootfs_data autoresized, 81 LEBs. Root squashfs SHA256
  fbc7365b7956f95a4bc4d14c97f4721e9e4d438de194a1b9f24cb8f36fa92b35.
- Mounted /rom squashfs RO, /overlay UBIFS RW; df: 7.2 MiB total,
  6.7 MiB free, 40 KiB used. Test marker, LAN1 bridge membership and HE160
  AP config survived reboot. DHCP and nftables checks passed.
- Dual WOE, native YT8821 and 10G internal companion trunk initialized again.
  OEM calibration loaded. 15 read-only partitions, one writable UBI.
- Soft-reset persistence verified; AC cold boot and automatic slot fallback
  not separately tested. General in-system sysupgrade deliberately refused,
  kernel0 is read-only from Linux. No PON or FTTR claim.

### Reproduce local provisioning files

The RAM-only board remains intentionally unchanged. The offline helper
scripts/fxm6000-pack-persistent.py transforms a built RAM FIT plus its matching
normal Linux Image and root.squashfs, using the owner's complete original
32 MiB ECC-corrected kernel0 backup as a local wrapper template.
It checks the board compatible, every original partition bound and read-only
flag, OEM FIT VID, magic, wrapper lengths/header/payload CRC, rootfs size,
output prefix bounds and refuses an existing output directory. It does no
device access. Example (from a matching OpenWrt build):

    python3 scripts/fxm6000-pack-persistent.py       --ram-fit BOARD-initramfs.itb --image BUILD_DIR/Image       --rootfs BUILD_DIR/root.squashfs --stock-kernel0 LOCAL-original-kernel0.bin       --mkimage staging_dir/host/bin/mkimage --ubinize staging_dir/host/bin/ubinize       --out LOCAL-output

Produces separate prep and normal FITs, DTBs, UBI rootfs image, locally wrapped
normal kernel prefix and SHA256.json. The stock wrapper bytes and backups
are private, never distribute them or calibration. The initial prep step
requires explicit validation of live board, flash geometry, full verified
rollback, all RO MTD ranges, and exclusive target tail. Do not apply the
RAM FIT or provisioning files with ordinary sysupgrade. The two-stage
bootloader provisioning path is still a hardware-specific manual process.

Offline replay: both gzip kernel payloads and the normal final DTB identical
to physical stage16, rootfs byte-identical, wrapper CRCs checked; 5 negative
controls rejected corrupt CRC, truncated stock, bad FIT, oversize FIT and
already-split DTB. Generated timestamps/UBI sequence and FIT descriptions
can differ; regenerated output itself was not flashed.

### Wireless downstream > 1 Gbps, measured on persistent firmware

After reboot, PC wired LAN1 negotiated 2.5 Gbps and the 5 GHz HE160
client connected. Phone reverse iperf3 against PC server (rather than the
router's CPU endpoint): user reported **1140 Mbps**. Independently sampled
PPU/WOE hardware port counters gave 1123.3, 1132.7, 1142.8, 1146.7,
1141.2 Mbps over five consecutive approximately 3.7-second windows.
LAN1 RX and WOE1 TX increments were exactly equal for every interval.
4 TCP flows in=5/out=50 were hardware offloaded, all 8 PPU cores active,
6.24 million WOE hardware TX completions, token pairing misses=0; both
client-directed TX and RX reported 2401.9 Mbps HE-MCS11 NSS2 HE160.
This verifies accelerated bridging beyond 1 Gbps, not 1.14 Gbps from a
local CPU endpoint. Some TX retry/failure statistics warrant future
investigation; no unverified wireless patch was applied. PON/FTTR, all
hardware revisions and in-system sysupgrade remain open. Cold power cycle was separately verified below.
### Final pre-PR hardware checks (2026-12-24 09:15-09:20 local)

- PC iperf3 JSON confirms 120.00356 seconds, four reverse TCP streams,
  16,690,970,624 bytes sent, average **1112.70 Mbps**. Upload PC receiver:
  6,113,591,296 bytes, 33.011639 seconds, average **1481.56 Mbps**,
  client ended early; the user's reported average was 1450 Mbps.
  Peer-side lost packets/retransmits were not supplied by the server JSON.
- The owner unplugged and reconnected FXM6000 mains power at 09:15.
  Serial captured stock U-Boot banner, kernel0 at 0x200000, selected
  conf@01080281, 10G companion trunk and dual WOE ready, SquashFS mount,
  UBIFS overlay and OEM WLAN calibration loaded. Persistent test marker,
  bridge ports LAN1-4, 5GHz AP HE160, LAN1 PHY 2500 Mbps, DHCP daemon,
  firewall check and PC ping 2/2 all passed. Overlay remains 6.7MiB free.
  All fifteen protected partitions remain read-only. This is a real
  AC cold boot, not just reset; automatic backup-slot fallback remains
  untested.
- 2.4 GHz AP HE20 channel 1 works: WPA2 handshake completed, authorized
  station TX 229.4 and RX 286.7 Mbps, actual WOE0 hardware offload 69,417
  completions, five flows, LAN1 RX and WOE0 TX 121,535,680 bytes matched;
  token misses zero. Four reverse streams ran 32 seconds until the
  client stopped: partial-window sender mean 125.52 Mbps, peak 156.66.
  No claim of a fully completed 120s 2.4 GHz throughput test.
- LAN3 physical cable insertion negotiated 1000 Mbps, PC and device
  both pinged 3/3, zero loss. LAN2 already verified 949 Mbps bidirectional
  in stage 9; LAN1 2.5G verified before and after cold power cycle.
- Existing static board regression test passes on Linux, including
  15 exact readonly MTD ranges, RAM profile, and denied in-system
  flash upgrade. Whole candidate diff replayed from the exact upstream
  base in a separate Git index and produced the exact candidate tree.

- LAN4 physical cable: 1000 Mbps, bidirectional ping 3/3, no loss.

### LED follow-up

The owner reported the LAN1 2.5G indicator dark, other GE lamps normal.
ZWRT a73ee058 board DTS and patch 742 identify YT8821 LED0 extended
register 0xa00c=0x1e00, with LED0 force field at 0xa00b bits 2:0.
Actual VID 01080281 exact PHY 0x4f51ea19 address5 was first read in a
temporary GPL module built against Linux 6.18.67: general 0xe000,
LED0 0x0630. Applying LED0 0x1e00 with MDIO page locking, preserving
other bits, readback passed and user visually confirmed it lit.
2.5G link and ping2/2 remained normal. This is a reversible RAM test.
The equivalent board-scoped integrated zx279132_eth.o built locally
successfully (one pre-existing phy_mask conversion warning, not LED).
No new full image flashed; a reboot loses temporary test configuration.

Other front-panel LEDs: the original selected OEM DTB on this exact
board and ZWRT independently agree on all nine active-low GPIOs.
Flattened gpiobank offsets: power20, PON63, LOS34, NET28, WLAN65,
WPS16, USB38, phone21, FTTR27. The current firmware has gpio-leds and
netdev triggers enabled. Temporary sysfs power/WLAN two-pulse tests
executed without error and restored original output state; user visual
confirmation pending. The candidate DTS adds only those nine GPIOs,
keeps the three working internal GE lamps and YT8821 LED0 untouched,
power defaults on, WLAN uses actual 5GHz phy1tpt, USB uses board UCI
USB port trigger, unimplemented optical/phone/FTTR/NET/WPS defaults off.
The DTB compiled and all nine GPIO values/default states verified;
all 15 original MTD partitions remain RO in RAM probe. Static board
tests and shell syntax checks pass. This GPIO DTS has not been
hardware-booted. PON/FTTR and phone are deliberately not advertised.