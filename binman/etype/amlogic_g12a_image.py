# SPDX-License-Identifier: GPL-2.0+
# Copyright Contributors to the U-Boot project.
#
# Entry-type module for the boot image of Amlogic G12A, G12B and SM1 SoCs
#

from binman.etype.blob_ext_list import Entry_blob_ext_list
from binman.etype.section import Entry_section
from u_boot_pylib import tools

# Each pair of blobs which the signing tool takes as one file, with the space
# which each blob must fill, as Amlogic's blx_fix.sh pads them
BL30_PARTS = (('bl30', 0xa000), ('bl301', 0x3400))
BL2_PARTS = (('bl2', 0xe000), ('acs', 0x1000))

# Subnodes which the entry needs
SUBNODES = ('bl2', 'acs', 'bl30', 'bl301', 'bl31', 'bl33', 'ddr-fw')

# Signing level used for each step except the BL2's
LEVEL = 'v3'

class Entry_amlogic_g12a_image(Entry_section):
    """Boot image for Amlogic G12A, G12B and SM1 SoCs

    The boot ROM of these SoCs loads a BL2 signed by Amlogic's tool, which
    then loads the rest of the image: the SCP firmware (BL30, with the
    board's BL301), the secure-monitor firmware (BL31) and U-Boot (BL33),
    along with firmware for the DDR controller. This entry signs each part
    with ``aml_encrypt_g12a`` and puts them together, as in U-Boot's
    doc/board/amlogic/odroid-c4.rst

    The entry needs these subnodes, each giving one input:

        - bl2: Amlogic's BL2 (at most 0xe000 bytes)
        - acs: The board's PLL and DDR settings, from its vendor's U-Boot
          (at most 0x1000 bytes)
        - bl30: Amlogic's SCP firmware (at most 0xa000 bytes)
        - bl301: The board's SCP firmware, from its vendor's U-Boot (at most
          0x3400 bytes)
        - bl31: Amlogic's BL31, as an image (bl31.img)
        - bl33: U-Boot
        - ddr-fw: A ``blob-ext-list`` giving the nine DDR-firmware files, in
          the order ddr4_1d, ddr4_2d, ddr3_1d, piei, lpddr4_1d, lpddr4_2d,
          diag_lpddr4, aml_ddr and lpddr3_1d

    Each of bl2, acs, bl30 and bl301 is padded with zeros to its size, as
    Amlogic's blx_fix.sh does, and it is an error for one to be larger.

    The contents of the entry are the image for an SD card or eMMC: a
    512-byte sector, then the image itself. Write the image from the second
    sector of the device, then the first 440 bytes of the first sector, so
    that the partition table in the first sector is kept, e.g.::

        dd if=u-boot-amlogic.bin of=/dev/sdX bs=512 skip=1 seek=1
        dd if=u-boot-amlogic.bin of=/dev/sdX bs=1 count=440

    Missing blobs use the message for this entry type in
    ``missing-blob-help``, unless a subnode gives its own ``missing-msg``.

    The signing tool adds random data, so the image differs on each build.

    Example::

        amlogic-g12a-image {
            filename = "u-boot-amlogic.bin";

            bl2 {
                type = "blob-ext";
                filename = "bl2.bin";
            };
            acs {
                type = "blob-ext";
                filename = "acs.bin";
            };
            bl30 {
                type = "blob-ext";
                filename = "bl30.bin";
            };
            bl301 {
                type = "blob-ext";
                filename = "bl301.bin";
            };
            bl31 {
                type = "blob-ext";
                filename = "bl31.img";
            };
            bl33 {
                type = "u-boot";
            };
            ddr-fw {
                type = "blob-ext-list";
                filenames = "ddr4_1d.fw", "ddr4_2d.fw", "ddr3_1d.fw",
                    "piei.fw", "lpddr4_1d.fw", "lpddr4_2d.fw",
                    "diag_lpddr4.fw", "aml_ddr.fw", "lpddr3_1d.fw";
            };
        };
    """
    def __init__(self, section, etype, node):
        super().__init__(section, etype, node)
        self.aml_encrypt = None

        # Inputs and output of the last signing, since binman may build the
        # contents more than once and the tool adds random data each time
        self._signed = None

    def ReadNode(self):
        super().ReadNode()
        for name in SUBNODES:
            if name not in self._entries:
                self.Raise(f"Missing subnode '{name}'")
        if not isinstance(self._entries['ddr-fw'], Entry_blob_ext_list):
            self.Raise("Subnode 'ddr-fw' must be a blob-ext-list")
        for entry in self._entries.values():
            if not entry.missing_msg:
                entry.missing_msg = self.etype

    def CheckEntries(self):
        # The contents are made by the signing tool, so the subnodes do not
        # need to fit in the entry
        pass

    def _pad_join(self, parts):
        """Join two blobs, padding each with zeros to its size

        Args:
            parts (tuple of (str, int)): Subnode name and size of each blob

        Returns:
            bytes: The blobs joined together
        """
        out = b''
        for name, size in parts:
            data = self._entries[name].GetData()
            if len(data) > size:
                self.Raise(f"Subnode '{name}' is {len(data):#x} bytes, more "
                           f'than the {size:#x} allowed')
            out += data + tools.get_bytes(0, size - len(data))
        return out

    def BuildSectionData(self, required):
        """Build the boot image by running the signing tool

        Args:
            required (bool): True if the data must be present, False if it is
                OK to return None

        Returns:
            bytes: Contents of the entry: the SD-card image, or the inputs
                joined together if the tool is missing, or nothing if a blob
                is missing or faked
        """
        missing_list = []
        self.CheckMissing(missing_list)
        self.missing = bool(missing_list)

        # The tool cannot sign faked blobs, e.g. an empty DDR firmware
        faked_list = []
        self.CheckFakedBlobs(faked_list)
        if self.missing or faked_list:
            return b''

        inputs = {
            'bl30': self._pad_join(BL30_PARTS),
            'bl2': self._pad_join(BL2_PARTS),
            'bl31': self._entries['bl31'].GetData(),
            'bl33': self._entries['bl33'].GetData(),
            'ddr-fw': self._entries['ddr-fw'].GetData(),
        }
        if self._signed and self._signed[0] == inputs:
            return self._signed[1]

        uniq = self.GetUniqueName()
        def fname(suffix):
            return tools.get_output_filename(f'amlogic.{uniq}.{suffix}')

        for name in ('bl30', 'bl2', 'bl31', 'bl33'):
            tools.write_file(fname(name), inputs[name])
        ddr_fw = self._entries['ddr-fw'].get_pathnames()

        aml = self.aml_encrypt
        steps = (
            (aml.bl30sig, (fname('bl30'), fname('bl30.g12a.enc'), LEVEL)),
            (aml.bl3sig, (fname('bl30.g12a.enc'), fname('bl30.enc'), 'bl30',
                          LEVEL)),
            (aml.bl3sig, (fname('bl31'), fname('bl31.enc'), 'bl31', LEVEL)),
            (aml.bl3sig, (fname('bl33'), fname('bl33.enc'), 'bl33', LEVEL,
                          'lz4')),
            (aml.bl2sig, (fname('bl2'), fname('bl2.sig'))),
            (aml.bootmk, (fname('out'), fname('bl2.sig'), fname('bl30.enc'),
                          fname('bl31.enc'), fname('bl33.enc'), ddr_fw,
                          LEVEL)),
        )
        for func, args in steps:
            if func(*args) is None:
                # The tool is missing, so use the inputs as the contents
                self.record_missing_bintool(aml)
                return super().BuildSectionData(required)

        data = tools.read_file(fname('out') + '.sd.bin')
        self._signed = inputs, data
        return data

    def AddBintools(self, btools):
        super().AddBintools(btools)
        self.aml_encrypt = self.AddBintool(btools, 'aml_encrypt_g12a')
