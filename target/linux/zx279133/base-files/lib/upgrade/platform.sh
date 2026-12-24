RAMFS_COPY_BIN='nandwrite flash_erase'

REQUIRE_IMAGE_METADATA=1

CI_UBIPART="kernel2"
CI_KERNPART="kernel"
CI_ROOTPART="rootfs"
CI_SKIP_KERNEL_MTD=1

platform_check_image() {
	[ "$(board_name)" = "cmcc,fxm6000-spinand" ] && {
		echo "FXM6000 SPI-NAND is RAM-probe only; refusing flash upgrade." >&2
		return 1
	}
	[ "$#" -gt 1 ] && return 1
	return 0
}

platform_do_upgrade() {
	local board=$(board_name)

	case "$board" in
		cmcc,fxm6000-spinand)
			echo "FXM6000 SPI-NAND is RAM-probe only; refusing flash write." >&2
			return 1
			;;
		zte,g7611v2|\
		zte,g7615av5)
			nand_do_upgrade "$1"
			;;
		*)
			nand_do_upgrade "$1"
			;;
	esac
}
