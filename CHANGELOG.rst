Changelog
=========

All notable changes to this project are documented here. The format is
based on `Keep a Changelog <https://keepachangelog.com/en/1.1.0/>`_ and
the project follows `Semantic Versioning <https://semver.org/>`_.

0.6.0 - 2026-12-27
------------------

Added
~~~~~
- The ``amlogic-g12a-image`` entry type makes the boot image for Amlogic
  G12A, G12B and SM1 SoCs, such as the one on the Odroid-C4. It pads and
  signs the BL2, BL30, BL31 and U-Boot with Amlogic's ``aml_encrypt_g12a``
  tool, through a new bintool of that name, and puts them together with the
  DDR firmware, giving the image to write to an SD card or eMMC. Binman can
  fetch the tool from LibreELEC's amlogic-boot-fip collection, pinned to a
  commit and checked against a known SHA-256.

Fixed
~~~~~
- The ``blob-ext-list`` entry type no longer fakes files which are in the
  input directories when ``--fake-ext-blobs`` is given. It looked for each
  file in the current directory, rather than the input directories, so it
  faked any file given with a relative path.

0.5.0 - 2026-12-23
------------------

Added
~~~~~
- The ``fit`` entry type honours the ``compression`` property for the FDT
  nodes it generates, compressing each devicetree with ``gzip``, ``bzip2``,
  ``lz4``, ``lzma`` or ``zstd``. Previously the property was copied to the
  output but the data was left uncompressed.

Fixed
~~~~~
- The ``nxp-imx8mcst`` and ``nxp-imx93cst`` entry types handle
  percent-encoding in PKCS#11 URIs.
- Data compressed with ``gzip`` no longer includes the name and timestamp of
  binman's temporary file, so images which use it are reproducible.

0.4.0 - 2026-11-25
------------------

Added
~~~~~
- The ``nxp-imx93cst`` entry type signs the SPL and U-Boot proper containers
  of an i.MX93 ``flash.bin`` with NXP's Code Signing Tool (CST), using AHAB.
  It shares a new ``nxp-imxcst`` base with ``nxp-imx8mcst``.
- TI's x509 certificates can include the boot and load extensions, which
  TIFS needs in order to boot a core. Each extension is added when its
  properties are given, and leaving out only some of them is an error.
- FIT entries take a ``keydir`` entry argument, e.g. ``-a keydir=keys``, and
  pass it to mkimage's ``-k`` when ``fit,sign`` or ``fit,encrypt`` is used.
  Without it, the key directory is found among the input directories, as
  before.

0.3.0 - 2026-11-15
------------------

Added
~~~~~
- The ``pre-load`` entry type can sign with ECDSA as well as RSA, with an
  ``algo-name`` such as ``sha256,ecdsa256``, ``sha384,ecdsa384`` or
  ``sha512,ecdsa521``.
- The ``nxp-imx8mcst`` entry type can select the key in the SRK table with
  ``nxp,srk-index`` or the ``SRK_INDEX`` environment variable. The default is
  the first key, as before.

Changed
~~~~~~~
- The ``nxp-imx9image`` entry type looks for its external and appended files
  in the input directories given with ``-I``, like other entry types, rather
  than in the output directory.

Fixed
~~~~~
- ``binman entry-docs`` and the bintool documentation no longer lose the
  first four characters of each line on Python 3.13 and later.
- A template can contain nodes which are referenced by phandle. Inserting
  such a template no longer fails with ``Cannot find node for phandle``.
  This needs dtoc 0.1.1 or later.
- ``binman tool -l`` shows the version of lz4 1.10.0 and later, whose banner
  no longer has a comma after the version.
- ``binman tool -l`` shows the version of lzma_alone 25.00 and later, which
  write their banner to stdout rather than stderr.

0.2.1 - 2026-10-24
------------------

Changed
~~~~~~~
- The devicetree library is now a dependency, from the ``dtoc`` package,
  rather than a copy vendored into binman.
- Building images is faster. binman imports its test utilities only when
  running its tests, which saves about 0.1 seconds on every run. Each TI board
  config is compiled only once, taking am62x_evm_r5 from 2.7 to 0.6 seconds.
  ``fit,compatible`` reads just the root compatible string of each devicetree,
  and a FIT is built and positioned without scanning its contents, so a FIT
  holding a 32MB blob takes 1.0 seconds rather than 3.2.

Fixed
~~~~~
- ``binman tool -f missing`` updates the apt package list once, rather than
  once for each tool which it installs with apt.

0.2.0 - 2026-10-21
------------------

Added
~~~~~
- A standalone ``binman_sym.h`` header, installed with binman, lets any
  project use the symbols which binman fills in with the positions of entries,
  without U-Boot's configuration. The documentation describes the interface.
- The ``coreboot-rom`` entry type can add each of its subnodes to the CBFS
  as a file of its own, given by ``cbfs-name``, with ``cbfs-type`` selecting
  a raw file, an ELF payload, a flat binary or a stage. This allows payloads
  other than U-Boot, such as SeaBIOS, and extra files such as configuration.
- The ``--etype-dir`` option adds a directory to search for entry types,
  before binman's own, for developing entry types.
- The ``coreboot-rom`` entry type can create an image from a coreboot flash
  map, with ``fmap-filename``, rather than starting from a coreboot ROM. Its
  files can be of any type which cbfstool knows, such as ``bootblock``, and
  ``cbfs-options`` gives further arguments for cbfstool, such as a position
  or alignment. This allows binman to build a coreboot image from the pieces
  which coreboot's build produces.
- The ``coreboot-rom`` entry type can also create an image from a coreboot
  flash-map descriptor (fmd file), with ``fmd-filename``. Binman works out the
  layout and produces the same FMAP as coreboot's fmaptool. A file can be
  written to a region of the flash map which is not a CBFS, with
  ``fmap-region``.
- The documentation has a 'Getting started' section, sections on using
  binman with coreboot and with other projects, guides to setting up a blob
  store and to developing entry types, and a reference for ``binman blob``.
  The entry types are listed in groups, such as those for any image and those
  for particular projects.

Changed
~~~~~~~
- The devicetree holding the image description is only treated as U-Boot's
  own when building for U-Boot. Binman detects a U-Boot build directory, by
  its ``u-boot.cfg`` file, and the new ``--project`` option overrides this
  choice. Otherwise U-Boot's devicetree entries are read from the input
  directories like other files, SPL, TPL and VPL devicetrees are not picked
  up, bootph properties are not propagated and the output devicetree is
  named after the input, e.g. ``image.dtb.out``. Use ``--project u-boot`` to
  package a U-Boot build from outside its build directory. See 'U-Boot mode'
  in the documentation.
- Binman checks the blob store configuration, reporting unknown keys and
  store types, a blob type which refers to a store which is not set up or
  lacks a pattern, and a version which is not quoted, such as 2.10, rather
  than ignoring or misreading them.

0.1.3 - 2026-10-18
------------------

Changed
~~~~~~~
- The U-Boot Python library is now a dependency, from the ``u-boot-pylib``
  package, rather than a copy vendored into binman.
- The project has moved to the deinde-dev organisation on GitHub, at
  https://github.com/deinde-dev/binman

Fixed
~~~~~
- A compressed section is no longer cut short when updating the devicetree
  with ``-u`` changes its compressed size. This happened with a compressed
  ``u-boot`` entry, whose devicetree is updated, and made the image unusable.

0.1.2 - 2026-10-10
------------------

Added
~~~~~
- ``binman blob`` fetches firmware blobs, such as the BL31 image from ARM
  Trusted Firmware, preferring to build them from source. Fetched blobs are
  cached in ``~/.cache/binman/blobs``, which can be changed with
  ``--blob-dir`` or ``BINMAN_BLOB_DIR``. See 'Fetching firmware blobs' in the
  documentation.
- Blobs are built in ``~/.cache/binman/blob-build``, which is kept so that a
  later build of the same version is faster and a failed build can be
  examined. This can be changed with ``--blob-build-dir`` or
  ``BINMAN_BLOB_BUILD_DIR``. Use ``binman blob --temp-build`` to build in a
  temporary directory instead, or ``binman blob --clean-builds`` to remove the
  builds.
- Building an image fetches any external blobs it needs which are not in the
  input directories, from blob types which provide them for the board. These
  are matched by the compatible strings of the devicetree root node, so a
  board's own blobs take precedence over those shared by its SoC. Blob stores
  and blob types, such as a private server holding a board's blobs, can be set
  up in ``~/.config/binman/blobstores.yaml`` or in files listed in
  ``BINMAN_BLOBSTORES``

0.1.1 - 2026-10-04
------------------

Fixed
~~~~~
- The vendored ``u_boot_pylib`` and ``dtoc`` libraries are installed inside
  the ``binman`` package rather than as top-level packages. These shadowed
  U-Boot's own copies, breaking its dtoc tool when binman was installed in
  the same environment, and clashed with the separate ``u_boot_pylib`` and
  ``dtoc`` packages.

0.1.0 - 2026-10-04
------------------

Changed
~~~~~~~
- Binman is now developed in its own repository at
  https://github.com/deinde-dev/binman, with its history carried over from
  the U-Boot tree.
- Binman is distributed as the self-contained ``binary-manager`` package,
  with ``u_boot_pylib`` and the ``dtoc`` devicetree library vendored in,
  installable from PyPI with ``pip install binary-manager``. Its Python
  dependencies are now declared, so it no longer needs them to be installed
  separately.
- ``binman -V`` shows the version of the installed package.
- Documentation is now published at https://binman.readthedocs.io/.

Fixed
~~~~~
- ``binman tool -f fiptool`` finds the tool where current TF-A builds it,
  in ``build/fvp/release/tools/fiptool/``, instead of reporting that it was
  not produced.

Earlier releases
----------------

Releases 0.0.7 and earlier were published from the U-Boot tree and predate
this changelog.
