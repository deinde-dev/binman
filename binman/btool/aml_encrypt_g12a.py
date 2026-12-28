# SPDX-License-Identifier: GPL-2.0+
# Copyright Contributors to the U-Boot project.
#
"""Bintool implementation for aml_encrypt_g12a

aml_encrypt_g12a is Amlogic's tool for signing and packaging the boot images
of its G12A, G12B and SM1 SoCs. It is only available as an x86-64 binary,
which board vendors ship with their U-Boot trees, e.g. in Hardkernel's U-Boot
for the Odroid-C4 at fip/g12a/aml_encrypt_g12a

LibreELEC collects these binaries, with the firmware blobs which go with them,
at https://github.com/LibreELEC/amlogic-boot-fip

Its help only covers the secure-boot operations (--rsagen, --keysig,
--keybnd, --bootsig, --imgsig and --binsig). The operations which binman uses
to make a normal-boot image, rather than a secure-boot one, --bl30sig, --bl3sig, --bl2sig and
--bootmk, are described in the build scripts of the vendor trees and in
U-Boot's doc/board/amlogic/ pages. The help starts::

    AMLOGIC-G12A-G12B-SIG-module : Ver-0.07 Built on Nov  1 2018 17:12:32
"""

import hashlib
import shutil

from binman import bintool
from u_boot_pylib import tools

# Number of DDR-firmware files which --bootmk takes
DDR_FW_COUNT = 9

# LibreELEC's copy of the tool from Hardkernel's U-Boot for the Odroid-C4,
# pinned to a commit so that the download cannot change, and its SHA-256
FETCH_URL = ('https://raw.githubusercontent.com/LibreELEC/amlogic-boot-fip/'
             'b7e6f0cf01caaafbdba32ff6143eda84919106c0/odroid-c4/'
             'aml_encrypt_g12a')
FETCH_SHA256 = ('82e320b5681dcb2ee55223decfaf907616f69a94bda39d8a8e02e7e63dd'
                '38b68')

class Bintoolaml_encrypt_g12a(bintool.Bintool):
    """Amlogic boot-image signing tool for G12A, G12B and SM1 SoCs

    This bintool supports running `aml_encrypt_g12a` to sign each part of an
    Amlogic boot image and to put the parts together into a single image
    which the boot ROM can load.

    Binman can fetch the tool (with ``binman tool -f aml_encrypt_g12a``)
    from LibreELEC's collection, which has the copy from Hardkernel's U-Boot
    for the Odroid-C4. The download is pinned to a commit and checked
    against a known SHA-256. Otherwise, put it on the path, or use
    ``--toolpath`` to point to it.

    See `LibreELEC's amlogic-boot-fip repository`_ for copies of the tool and
    the blobs which go with it.

    .. _`LibreELEC's amlogic-boot-fip repository`:
        https://github.com/LibreELEC/amlogic-boot-fip
    """
    def __init__(self, name):
        super().__init__(name, 'Amlogic G12A/G12B/SM1 boot-image signing',
                         r'Ver-([0-9.]+)', '--help')

    def bl30sig(self, fname, output_fname, level='v3'):
        """Sign a BL30 (SCP firmware) for the BL2 to load

        Args:
            fname (str): Filename of the BL30 (with the BL301 appended)
            output_fname (str): Filename to write the signed BL30 to
            level (str): Signing level, e.g. 'v3'

        Returns:
            str: Tool output, or None if the tool is missing
        """
        return self.run_cmd('--bl30sig', '--input', fname,
                            '--output', output_fname, '--level', level)

    # pylint: disable=R0913
    def bl3sig(self, fname, output_fname, btype, level='v3', compress=None):
        """Sign and wrap a BL3x image for the boot image

        Args:
            fname (str): Filename of the image to sign
            output_fname (str): Filename to write the result to
            btype (str): Type of image: 'bl30', 'bl31', 'bl32' or 'bl33'
            level (str): Signing level, e.g. 'v3'
            compress (str): Compression to use, e.g. 'lz4', or None for none

        Returns:
            str: Tool output, or None if the tool is missing
        """
        args = ['--bl3sig', '--input', fname, '--output', output_fname,
                '--level', level, '--type', btype]
        if compress:
            args += ['--compress', compress]
        return self.run_cmd(*args)

    def bl2sig(self, fname, output_fname):
        """Sign a BL2 (with the board's ACS appended) for the boot ROM

        Args:
            fname (str): Filename of the BL2
            output_fname (str): Filename to write the signed BL2 to

        Returns:
            str: Tool output, or None if the tool is missing
        """
        return self.run_cmd('--bl2sig', '--input', fname,
                            '--output', output_fname)

    # pylint: disable=R0913
    def bootmk(self, output_fname, bl2, bl30, bl31, bl33, ddr_fw, level='v3'):
        """Put the signed parts together into a boot image

        Besides the output file, the tool writes three more, named after it:
        '.sd.bin' (the image with a 512-byte sector before it, for an SD card
        or eMMC), '.usb.bl2' and '.usb.tpl' (for booting over USB).

        Args:
            output_fname (str): Filename to write the image to
            bl2 (str): Filename of the signed BL2
            bl30 (str): Filename of the signed BL30
            bl31 (str): Filename of the signed BL31
            bl33 (str): Filename of the signed BL33 (U-Boot)
            ddr_fw (list of str): Filenames of the DDR firmware, in order
            level (str): Signing level, e.g. 'v3'

        Returns:
            str: Tool output, or None if the tool is missing

        Raises:
            ValueError: The wrong number of DDR-firmware files is given
        """
        if len(ddr_fw) != DDR_FW_COUNT:
            raise ValueError(f'Expected {DDR_FW_COUNT} DDR-firmware files, '
                             f'got {len(ddr_fw)}')
        args = ['--bootmk', '--output', output_fname, '--bl2', bl2,
                '--bl30', bl30, '--bl31', bl31, '--bl33', bl33]
        for seq, fname in enumerate(ddr_fw, 1):
            args += [f'--ddrfw{seq}', fname]
        args += ['--level', level]
        return self.run_cmd(*args)

    # pylint: disable=W0613
    def fetch(self, method):
        """Fetch handler for aml_encrypt_g12a

        This downloads LibreELEC's copy of the binary and checks its SHA-256

        Args:
            method (FETCH_...): Method to use

        Returns:
            tuple:
                str: Filename of the fetched file
                str: Name of the temporary directory to remove
            or None if a method other than FETCH_BIN was requested

        Raises:
            ValueError: The download does not have the expected SHA-256
        """
        if method != bintool.FETCH_BIN:
            return None
        fname, tmpdir = self.fetch_from_url(FETCH_URL)
        digest = hashlib.sha256(tools.read_file(fname)).hexdigest()
        if digest != FETCH_SHA256:
            if tmpdir:
                shutil.rmtree(tmpdir)
            raise ValueError(f'Downloaded aml_encrypt_g12a has SHA-256 '
                             f'{digest}, expected {FETCH_SHA256}')
        return fname, tmpdir
