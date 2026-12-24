#!/usr/bin/env python3
"""Static, offline tests for the FXM6000 RAM-only bring-up gate."""
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[1]
dts = (root / "target/linux/zx279133/dts/zx279133-fxm6000-spinand.dts").read_text()
mk = (root / "target/linux/zx279133/image/generic.mk").read_text()
platform = root / "target/linux/zx279133/base-files/lib/upgrade/platform.sh"

expected = [
    ("boot", 0x0000000, 0x00200000),
    ("kernel0", 0x00200000, 0x02000000),
    ("kernel1", 0x02200000, 0x02000000),
    ("others", 0x04200000, 0x00600000),
    ("parameter tags", 0x04800000, 0x00400000),
    ("usercfg", 0x04c00000, 0x00800000),
    ("middleware", 0x05400000, 0x00400000),
    ("wlan", 0x05800000, 0x00400000),
    ("phoneapp0", 0x05c00000, 0x00200000),
    ("phoneapp1", 0x05e00000, 0x00200000),
    ("osgi0", 0x06000000, 0x02d00000),
    ("osgi1", 0x08d00000, 0x02d00000),
    ("plugin_data", 0x0ba00000, 0x03b60000),
    ("GN25L95_datas", 0x0f560000, 0x000a0000),
    ("reserved-tail", 0x0f600000, 0x00a00000),
]
parts = re.findall(r'partition@([a-f0-9]+)\s*\{\s*label\s*=\s*"([^"]+)";\s*reg\s*=\s*<(0x[0-9a-f]+)\s+(0x[0-9a-f]+)>;\s*read-only;\s*\}', dts)
assert len(parts) == len(expected), parts
assert [(n, int(a, 16), int(b, 16)) for _, n, a, b in parts] == expected
assert all(int(unit, 16) == int(a, 16) for unit, _, a, _ in parts)
for (_, a, length), (_, next_a, _) in zip(expected, expected[1:]):
    assert a + length == next_a
assert expected[-1][1] + expected[-1][2] == 0x10000000
assert all(a % 0x20000 == 0 and n % 0x20000 == 0 for _, a, n in expected)
assert 'compatible = "spi-nand"' in dts
assert "linux,ubi" not in dts
assert "&pon {" not in dts
assert '&pcie0 {\n\tstatus = "okay";\n};' in dts
pcie1 = dts.split("&pcie1 {", 1)[1]
assert 'status = "okay";' in pcie1 and "max-link-speed = <1>;" in pcie1
assert "gpios" not in pcie1
eth = dts.split("&eth {", 1)[1]
assert 'memory-region = <&idm_rsv>, <&woe_rsv>;' in eth
assert 'zte,woe-pcie-bar0 = <0x30200000>;' in eth
assert '/delete-property/ dma-coherent;' in eth and 'dma-noncoherent;' in eth
assert 'reg = <0x0 0x9c000000 0x0 0x01000000>;' in dts
assert 'reg = <0x0 0x91000000 0x0 0x02200000>;' in dts
assert not any(x in eth for x in ("phy-reset-gpios", "chip201-reset-gpios", "companion-fttr"))
assert 'phy-handle = <&fxm_yt8821>;' in eth and 'zte,miniolt-tpid = <0x0703>;' in eth
assert eth.count('phy-mode = "2500base-x";') == 1 and eth.count('zte,is-xmac;') == 1
assert re.findall(r'ethernet-phy@([b-d])', eth) == ["b", "c", "d"]
assert re.findall(r'port@([0-3])', eth) == ["0", "1", "2", "3"]
for n in range(1, 4):
    assert f'phy-handle = <&gephy{n}>;' in eth
    assert f'zte,np-port = <{n+1}>;' in eth
    assert f'zte,mac-id = <{n}>;' in eth
assert eth.count('phy-mode = "gmii";') == 3
block = mk.split("define Device/cmcc_fxm6000-spinand", 1)[1].split("endef", 1)[0]
assert re.search(r"^\s*IMAGES :=[ \t]*$", block, re.MULTILINE)
assert "SUPPORTED_DEVICES := cmcc,fxm6000-spinand" in block
assert "TARGET_DEVICES += cmcc_fxm6000-spinand" in mk
assert "-uboot-envtools" in block and "-zx-bootweb-ctl" in block
assert "kmod-mt7915e kmod-mt7916-firmware" in block
assert "iperf3 libiperf3" in block
assert "kmod-nft-bridge kmod-nf-conntrack-bridge kmod-nft-offload kmod-phy-motorcomm" in block
assert 'fxm_yt8821: ethernet-phy@5' in eth and 'ethernet-phy-ieee802.3-c22' in eth
eth_driver = (root / "target/linux/zx279133/files-6.18/drivers/net/ethernet/zte/zx279132_eth.c").read_text()
identity_only = eth_driver.split('/* FXM6000 SPI-NAND: independent verified Ethernet companion;', 1)[1].split('if (eth->ssp0 && eth->xpcs', 1)[0]
assert "!eth->chip201_reset" in identity_only and "fxm6000_external_identity" in identity_only
identity_fn = eth_driver.split("static void fxm6000_external_identity", 1)[1].split("static int zx279133_chip201_init", 1)[0]
assert "bank1 & 0xfc7U" in identity_fn and "bank2 & 0xfU" in identity_fn
assert "fxm6000_ssp0_id_probe" in identity_fn and "fxm6000_mdio1_id_read" in identity_fn
ssp_probe = eth_driver.split("static void fxm6000_ssp0_id_probe", 1)[1].split("struct fxm6000_mux_state", 1)[0]
assert "0xfc7U" in ssp_probe and "initial != 0x541U" in ssp_probe
assert "zx279133_chip201_probe_sig" in ssp_probe and "(readl(mux + 4) & ~mask) | initial" in ssp_probe
assert not any(x in ssp_probe for x in ("chip201_modify", "has_chip201 =", "gpiod_set"))
assert not any(x in identity_fn for x in ("chip201_modify", "has_chip201 =", "gpiod_set", "writel"))
assert "c22a != 0x4f51" in identity_fn and "c45b != 0xea19" in identity_fn
assert "fxm6000_mdio1_register" in identity_fn and "fxm6000_prepare_2p5g" in identity_fn
companion = eth_driver.split("static int fxm6000_prepare_2p5g", 1)[1].split("static bool fxm6000_yt8821_port", 1)[0]
assert "chiptype != 0x201d0000U" in companion and "xpcs2_id != 0xc2U" in companion
assert "zx279133_chip201_trunk_init" in companion and "zx279133_chip201_xmac3_config" in companion
assert "fxm6000_restore_mux" in companion and "fxm6000_disable_companion_macs" in companion
assert not any(x in companion for x in ("gpiod_set", "0x000038", "pon_power", "zx279133_chip201_init"))
assert "!fxm6000_yt8821_port(zp, phydev)" in eth_driver and "yt8821 ? phydev->speed : speed" in eth_driver
assert "addr != 5" in eth_driver and "bus->phy_mask = ~BIT(5)" in eth_driver
assert "bus->read_c45 = fxm6000_mdio1_read_c45" in eth_driver
assert '"mdio1-probe", "pinmux-probe"' in eth and "assigned-clock-rates = <5000000>" in eth
assert not any(x in identity_only for x in ("zx279133_chip201_init", "chip201_modify", "has_chip201 =", "gpiod_set"))
cal = root / "target/linux/zx279133/base-files/etc/init.d/fxm6000-calibration"
subprocess.run(["sh", "-n", str(cal)], check=True)
assert "-o ro" in cal.read_text() and "0x0" in cal.read_text()
radio_patch = (root / "package/kernel/mt76/patches-zte/148-mt7916-fxm6000-oem-eeprom.patch").read_text()
assert "of_machine_is_compatible(\"cmcc,fxm6000-spinand\")" in radio_patch
assert "-EBADMSG" in radio_patch and "MT_EE_DO_PRE_CAL_V2" in radio_patch
wifi_script = (root / "package/network/config/wifi-scripts/files/lib/wifi/mac80211.uc").read_text()
assert '== "cmcc,fxm6000-spinand"' in wifi_script and "fxm6000_probe ? 1 : 0" in wifi_script
subprocess.run(["sh", "-n", str(platform)], check=True)

network = root / "target/linux/zx279133/base-files/etc/board.d/02_network"
subprocess.run(["sh", "-n", str(network)], check=True)
fxm_network = network.read_text().split('cmcc,fxm6000-spinand)', 1)[1].split('zte,g7611v2', 1)[0]
assert 'ucidef_set_interface_lan "lan2 lan3 lan4"' in fxm_network
assert 'zte_paramtag_read_mac' in fxm_network
assert 'pon0' not in fxm_network and 'lan1' not in fxm_network

# Run the real shell entry points with a fake board identity and no flash backend.
# A positive regression invoking nand_do_upgrade would exit 99.
for fn in ("platform_check_image", "platform_do_upgrade"):
    for board, want in (("cmcc,fxm6000-spinand", 1), ("zte,g7611v2", 0), ("zte,g7615av5", 0)):
        script = '. "$1"; probe_board="$2"; board_name() { echo "$probe_board"; }; nand_do_upgrade() { return 0; }; "$3" fake.bin'
        got = subprocess.run(["sh", "-c", script, "probe", str(platform), board, fn]).returncode
        assert got == want, (fn, board, got)
print("PASS: 15 read-only partitions, exact 256 MiB, isolated RAM-only profile, platform checks and upgrade refusal")
