.. SPDX-License-Identifier: GPL-2.0+
.. Copyright (c) 2016 Google, Inc

Introduction
============

Firmware usually consists of several pieces which must be packaged together
into an image: perhaps a first-stage loader, a main firmware such as U-Boot or
coreboot, ARM Trusted Firmware, OP-TEE, devicetrees, vendor blobs, an
environment area and a flash map. Each piece must go in the right place, with
the right alignment, padding, compression and headers, and the firmware often
needs to find the other pieces when it runs.

Binman does this packaging. Building firmware should be separate from packaging
it: many of the complexities of firmware build systems come from trying to do
both at once. With binman, you build all the pieces that are needed, using
whatever projects and build systems they require, then use binman to stitch
everything together.


What it does
------------

Binman reads a description of the image, written as a devicetree, and works out
what to place where. It then builds the image, running any tools needed along
the way. It can also inspect an existing image, list its contents and extract
or replace any part of it, repacking where needed.

Binman supports:

- positioning, alignment, padding and filling, with sections for images
  within images
- compression and hashing of entries
- many image formats, such as FIT, coreboot's CBFS, flash maps (FMAP), the
  ARM Trusted Firmware FIP, EFI capsules and a range of SoC-specific formats
  for Intel, AMD, NXP, Rockchip, TI and others, with about 100 entry types
  altogether
- letting firmware find the other parts of the image at run time, using
  symbols which binman fills in, or a description of the image stored within
  it (the fdtmap)
- building an image when some blobs are missing, so that a build can be
  checked without them, and fetching blobs, such as TF-A, from source or
  from a blob store
- fetching the external tools which it needs, such as mkimage or cbfstool

Binman started as part of U-Boot and is still used to build U-Boot's images,
but it is not tied to U-Boot. It can build coreboot images, from a coreboot
flash-map descriptor, and can package firmware for TF-A, OP-TEE, Zephyr or any
other project. See `Using binman with U-Boot`_, `Using binman with coreboot`_
and `Using binman with other projects`_.


Motivation
----------

In many cases the binaries which go into an image come from separate projects
and build systems. For example, ARM Trusted Firmware is used on ARMv8 devices
but is not built by the bootloader, and a Linux kernel or ramdisk in the
image is built elsewhere again.

It is of course possible to add further build rules to one of these build
systems to cover the others, shelling out to other Makefiles and build
scripts. But it seems preferable to create a clear divide between building
software and packaging it. Otherwise the instructions for creating an image
which boots tend to end up in a README for each board, to be followed by hand.
Turning these instructions into a standard format means that valid images can
be produced for any board without manual effort.

Benefits:

  - Each binary can have its own build system and toolchain without creating
    any dependencies between them
  - Avoids the need for a single-shot build: individual parts can be updated
    and brought in as needed
  - Provides a standard image description, which is available in the build
    and, if needed, at run time
  - SoC-specific image-signing tools can be accommodated
  - Keeps image-building code out of each project's build system
  - The image description is easily readable (a text file in devicetree
    format) and permits flexible packing of binaries


Terminology
-----------

Binman uses the following terms:

- image - an output file containing a firmware image
- binary - an input binary that goes into the image
- entry - an item in an image, such as a binary, a section holding further
  entries, or something which binman generates, such as a flash map


Installation
------------

You can install binman using::

   pip install binary-manager

The name was chosen since binman conflicts with an existing package.

The ``pylibfdt`` dependency is built from source, so this needs ``swig``, a C
compiler and the Python development headers (on Debian and Ubuntu:
``apt install swig build-essential python3-dev``). Binman also needs the
devicetree compiler, ``dtc``, to compile image descriptions.

Some entry types need external tools, such as ``mkimage`` or ``cbfstool``.
Binman reports any which are missing and can fetch them::

    binman tool -f missing

See `Bintools`_ for more information.


Getting started
===============

This section builds a small image from two files, then looks inside it and
replaces one of them. It needs nothing but binman and ``dtc``.


A first image
-------------

Start with two files to package, standing in for a first-stage loader and the
main firmware::

    $ echo 'first-stage loader' > loader.bin
    $ echo 'main firmware' > firmware.bin

Next, describe the image. It is 4KB, with any unused space filled with 0xff.
The loader goes at the start and the firmware at offset 0x100. The ``fdtmap``
entry stores a description of the image within it, so that binman can look
inside the image later. The ``allow-repack`` property lets binman move entries
around when one is replaced.

Put this in ``image.dts``::

    /dts-v1/;

    / {
        binman {
            filename = "image.bin";
            size = <0x1000>;
            pad-byte = <0xff>;
            allow-repack;

            loader {
                type = "blob";
                filename = "loader.bin";
            };
            firmware {
                type = "blob";
                filename = "firmware.bin";
                offset = <0x100>;
            };
            fdtmap {
            };
        };
    };

Build it. The ``-I`` option gives the directory holding the input files,
``-O`` the directory to put the output in, and ``-u`` adds the position and
size of each entry to the description, so that they are in the fdtmap::

    $ binman build -u -d image.dts -I . -O out


Looking inside an image
-----------------------

List the entries in the image, with their positions and sizes, in hex::

    $ binman ls -i out/image.bin
    Name        Image-pos  Size   Entry-type  Offset  Uncomp-size
    ---------------------------------------------------------------
    image               0   1000  section          0
      loader            0     13  blob             0
      firmware        100      e  blob           100
      fdtmap          10e    266  fdtmap         10e

Extract an entry to a file::

    $ binman extract -i out/image.bin firmware -f firmware.out
    $ cat firmware.out
    main firmware


Replacing an entry
------------------

Replace the firmware with a larger one. Binman repacks the image, moving the
fdtmap along to make room::

    $ echo 'newer main firmware' > firmware2.bin
    $ binman replace -i out/image.bin firmware -f firmware2.bin
    $ binman extract -i out/image.bin firmware -f firmware.out
    $ cat firmware.out
    newer main firmware

From here, see `Image description format`_ for what a description can hold,
`Entry Documentation`_ for the types of entry, and the sections below for
using binman with a particular project.


Using binman
============

Running binman
--------------

To build the images described in a devicetree::

    binman build -d image.dts -I <input-dir> -O <output-dir>

The ``-d`` option gives the description, which may be a devicetree source
(``.dts``) file or a compiled devicetree (``.dtb``). Binman looks for its
instructions in the ``/binman`` node. The ``-I`` option adds a directory to
search for input files and may be given more than once. Without ``-O``,
binman uses a temporary directory, which is removed afterwards.

Other useful options are:

-u
    Add the position and size of each entry to the description, e.g. for the
    fdtmap

-m
    Write a map file for each image (see `Map files`_)

-M
    Allow external blobs and tools to be missing, producing an image which
    builds but does not work, e.g. for build-testing

-a <name>=<value>
    Pass an argument to the entries (see
    `Passing command-line arguments to entries`_)

--project
    Select the project which the images are for (see `U-Boot mode`_)

Binman has many other options which you can see by running ``binman -h`` and
``binman build -h``. See `Binman commands and arguments`_ for all of them, and
``binman -H`` for this manual.


Assembling the image description
--------------------------------

Since binman uses the devicetree for its image description, a project which
describes its hardware with a devicetree can use the same files to describe how
the image is assembled. Typically, the image description is then in a common
file used by all boards with a particular SoC, and a board can override
properties in it, or add an image of its own, just as it would for any other
devicetree property. A project which does not use devicetree for its hardware
simply has a devicetree file which describes the image.

The description can use the C preprocessor, like any devicetree source, so a
build system can use its configuration options in the description. For
example, U-Boot uses its Kconfig options to vary the offset of an entry, or to
include an entry only on boards which need it::

    fit {
        offset = <CONFIG_SPL_PAD_TO>;
        ...
    };

    #ifdef CONFIG_HAVE_MRC
        intel-mrc {
                offset = <CFG_X86_MRC_ADDR>;
        };
    #endif

When given a devicetree source (``.dts``) file, binman runs it through the C
preprocessor before compiling it, with the input directories on the include
path, so the description can use ``#include`` and ``#ifdef``. To use a build
system's configuration options, as above, the build system compiles the
description itself, with its configuration header included, and passes binman
the compiled devicetree. U-Boot's build does this.

Similarly, a build can produce several images, for example for an SPI flash
and an SD card. There is no general harm in producing an image which is not
used: if a board uses MMC but not SPI, but the SoC supports booting from both,
both images can be produced, with only one being used by a particular board.
This can reduce the number of configurations needed, for boards whose only
difference is the boot media, enabling or disabling secure boot, etc.

It is also possible to put each image in a separate file, which a board's
description includes as needed. This is not recommended, since it is likely
to be difficult to maintain and harder to understand the relationship
between the different boards.


Producing images for multiple boards
------------------------------------

Each run of binman builds the images in a single description. To build images
for several boards, run binman once for each board's description, with a
different output directory each time.

Alternatively, a single image can include the devicetrees of several boards,
with the firmware selecting the correct one when it boots. U-Boot's SPL does
this, for example.


.. _binman_syms:

Access to binman entry offsets at run time (symbols)
----------------------------------------------------

Binman works out where each entry is placed in the image. This information
is often useful to the firmware at run time: for example, a first-stage
loader needs to find the next stage, so that it can load and run it.

A program can declare symbols which binman fills in with the position and size
of other entries, as it builds the image. For example:

.. code-block:: c

    binman_sym_declare(ulong, u_boot_any, image_pos);

declares a ulong value which will be assigned to the image-pos of any U-Boot
image (u-boot.bin, u-boot.img, u-boot-nodtb.bin) that is present in the image.
You can access this value with something like:

.. code-block:: c

    ulong u_boot_offset = binman_sym(ulong, u_boot_any, image_pos);

Thus u_boot_offset will be set to the image-pos of U-Boot in memory, assuming
that the whole image has been loaded or is available in flash. You can then
jump to that address to start U-Boot.

As well as image-pos, it is possible to read the size of an entry and its
offset (which is the start position of the entry within its parent).

A small technical note: Binman automatically adds the base address of the
program (e.g. ``__image_copy_start`` for U-Boot) to the value of the image-pos
symbol, so that when the image is loaded to its linked address, the value is
correct and actually points into the image.

For example, say SPL is at the start of the image and linked to start at address
80108000. If U-Boot's image-pos is 0x8000 then binman will write an image-pos
for U-Boot of 80110000 into the SPL binary, since it assumes the image is loaded
to 80108000, with SPL at 80108000 and U-Boot at 80110000. In other words, the
positions are calculated relative to the start address of the image to which
they are being written.

For x86 devices (with the end-at-4gb property) this base address is not added
since it is assumed that images are XIP and the offsets already include the
address.

For non-x86 cases where the symbol is used as a flash offset, the symbols-base
property can be set to that offset (e.g. 0), so that the unadjusted image-pos
is written into the image.

U-Boot's entry types, such as ``u-boot-spl``, fill in the symbols
automatically. For any other program, add it to the image as a blob with
``write-symbols``, as described below. See `testBlobSymbol()` for an example.

Using symbols outside U-Boot
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Any project can use these symbols, not just U-Boot. Binman provides a
standalone version of U-Boot's ``binman_sym.h`` header, which needs no
configuration options, in the ``include/`` directory of the binman package
(``binman/include/binman_sym.h`` in the source). It is dual-licensed under
GPL-2.0+ or BSD-3-Clause, so that projects under either licence can include it.
To find it in an installed copy of binman::

    python3 -c "import binman, os; print(os.path.join(os.path.dirname(binman.__file__), 'include'))"

Use the header as above, with ``DECLARE_BINMAN_MAGIC_SYM`` in one source file,
then add the binary to the image as a blob with ``write-symbols``,
``elf-filename`` and ``elf-base-sym``, where the base symbol is one which the
program's linker script defines at the start of the binary. For example::

    my-firmware {
        type = "blob";
        filename = "my-firmware.bin";
        write-symbols;
        elf-filename = "my-firmware.elf";
        elf-base-sym = "__start";
    };

If the ELF file does not have the base symbol, binman writes no symbols.

The interface between the program and binman is:

- Each symbol is named ``_binman_<entry>_prop_<property>``, where ``<entry>``
  is the name of an entry in the image, with any hyphens changed to
  underscores, and ``<property>`` is ``offset``, ``image_pos`` or ``size``.
  Appending ``_any`` to the entry name matches that entry or one with the same
  name followed by ``-elf``, ``-img`` or ``-nodtb``.
- Symbols must be 4 or 8 bytes in size. Binman writes the value
  little-endian, in place, at the symbol's offset from the base symbol.
- ``offset`` is the entry's offset within its parent section and ``size`` is
  its size. ``image_pos`` is its position in the image, plus the base address
  described above.
- A weak symbol, as declared by ``binman_sym_declare_optional()``, may refer to
  an entry which does not exist, in which case binman writes -1
  (``BINMAN_SYM_MISSING``). Otherwise this is an error.
- Binman writes ``0x4d595342`` ('BSYM' in little-endian) into
  ``_binman_sym_magic``, so the program can check with ``BINMAN_SYMS_OK`` that
  the values were filled in.

.. _binman_fdt:

Access to binman entry offsets at run time (fdt)
------------------------------------------------

Binman can update the devicetree holding the image description with the final
position and size of each entry in the images it processes. The option to
enable this is -u and it causes binman to make sure that the 'offset',
'image-pos' and 'size' properties are set correctly for every entry. Since it
is not necessary to specify these in the image definition, binman calculates
the final values and writes these to the devicetree. When this devicetree is
also the firmware's own, as with U-Boot (see `U-Boot mode`_), the firmware can
use them at run time to find the location of each entry.

Alternatively, an FDT map entry can be used to add a special FDT containing
just the information about the image. This is preceded by a magic string so can
be located anywhere in the image. An image header (typically at the start or end
of the image) can be used to point to the FDT map. See fdtmap and image-header
entries for more information.

Map files
---------

The -m option causes binman to output a .map file for each image that it
generates. This shows the offset and size of each entry. For example::

      Offset      Size  Name
    00000000  00000028  main-section
     00000000  00000010  section@0
      00000000  00000004  u-boot
     00000010  00000010  section@1
      00000000  00000004  u-boot

This shows a hierarchical image with two sections, each with a single entry. The
offsets of the sections are absolute hex byte offsets within the image. The
offsets of the entries are relative to their respective sections. The size of
each entry is also shown, in bytes (hex). The indentation shows the entries
nested inside their sections.


Passing command-line arguments to entries
-----------------------------------------

Sometimes it is useful to pass binman the value of an entry property from the
command line. For example, some entries need access to files, and it is not
always convenient to put these filenames in the image definition (devicetree).

The -a option supports this::

    -a <prop>=<value>

where::

    <prop> is the property to set
    <value> is the value to set it to

Not all properties can be provided this way. Only some entries support it,
typically for filenames.


Using binman with U-Boot
========================

Binman is used by U-Boot's build to produce the images for each board. U-Boot
also has entry types for its own binaries, e.g. ``u-boot``, ``u-boot-spl`` and
``u-boot-dtb``.

Example use of binman in U-Boot
-------------------------------

Binman aims to replace some of the ad-hoc image creation in the U-Boot
build system.

Consider sunxi. It has the following steps:

  #. It uses a custom mksunxiboot tool to build an SPL image called
     sunxi-spl.bin. This should better go into mkimage.

  #. It uses mkimage to package U-Boot into a legacy image file (so that it can
     hold the load and execution address) called u-boot.img.

  #. It builds a final output image called u-boot-sunxi-with-spl.bin which
     consists of sunxi-spl.bin, some padding and u-boot.img.

Binman is intended to replace the last step. The U-Boot build system builds
u-boot.bin and sunxi-spl.bin. Binman can then take over creation of
sunxi-spl.bin by calling mksunxiboot or mkimage. In any case, it would then
create the image from the component parts.

This simplifies the U-Boot Makefile somewhat, since various pieces of logic
can be replaced by a call to binman.


Invoking binman within U-Boot
-----------------------------

Within U-Boot, binman is invoked by the build system, i.e., when you type 'make'
or use buildman to build U-Boot. There is no need to run binman independently
during development. Everything happens automatically and is set up for your
SoC or board so that binman produced the right things.

The general policy is that the Makefile builds all the binaries in INPUTS-y
(the 'inputs' rule), then binman is run to produce the final images (the 'all'
rule).

There should be only one invocation of binman in Makefile, the very last step
that pulls everything together. At present there are some arch-specific
invocations as well, but these should be dropped when those architectures are
converted to use binman properly.

As above, the term 'binary' is used for something in INPUTS-y and 'image' is
used for the things that binman creates. Hence, the binaries are inputs to the
image(s), and it is the image that is actually loaded on the board.

Again, at present, there are a few things created in Makefile which should
be done by binman (when we get around to it), like `u-boot-ivt.img`,
`lpc32xx-spl.img`, `u-boot-with-nand-spl.imx`, `u-boot-spl-padx4.sfp` and
`u-boot-mtk.bin`, just to pick on a few. When completed this will remove about
400 lines from `Makefile`.

Since binman is invoked only once, it must of course create all the images that
are needed, in that one invocation. It does this by working through the image
descriptions one by one, collecting the input binaries, processing them as
needed and producing the final images.

The same binaries may be used for multiple images. For example, binman may be used
to produce an SD-card image and a SPI-flash image. In this case the binaries
going into the process are the same, but binman produces slightly different
images in each case.

For some SoCs, U-Boot is not the only project that produces the necessary
binaries. For example, ARM Trusted Firmware (ATF) is a project that produces
binaries which must be incorporated, such as `bl31.elf` or `bl31.bin`. For this
to work you must have built ATF before you build U-Boot, and you must tell U-Boot
where to find the bl31 image, using the BL31 environment variable.

How do you know how to incorporate ATF? It is handled by the atf-bl31 entry type
(etype). An etype is an implementation of reading a binary into binman, in this
case the `bl31.bin` file. When you build U-Boot but do not set the BL31
environment variable, binman provides a help message, which comes from
`missing-blob-help`::

    See the documentation for your board. You may need to build ARM Trusted
    Firmware and build with BL31=/path/to/bl31.bin

The mechanism by which binman is advised of this is also in the Makefile. See
the `-a atf-bl31-path=${BL31}` piece in `cmd_binman`. This tells binman to
set the EntryArg `atf-bl31-path` to the value of the `BL31` environment
variable. Within binman, this EntryArg is picked up by the `Entry_atf_bl31`
etype. An EntryArg is simply an argument to the entry. The `atf-bl31-path`
name is documented in :ref:`etype_atf_bl31`.

Taking this a little further, when binman is used to create a FIT, it supports
using an ELF file, e.g. `bl31.elf` and splitting it into separate pieces (with
`fit,operation = "split-elf"`), each with its own load address.

To build the images for a board from a U-Boot build directory by hand, use the
``-b`` option with the board name used when configuring U-Boot, e.g.
'sandbox' for sandbox_defconfig. Binman then takes its input files from
``b/<board>``, or from the directory given by ``-B``::

    binman build -b <board>


.. _`U-Boot mode`:

U-Boot mode
-----------

Binman builds images for a project, chosen with the ``--project`` option:

u-boot
    The devicetree holding the image description is U-Boot's own

base
    Nothing project-specific: the devicetree is just a description of the
    images

Binman chooses ``u-boot`` when it runs in a U-Boot build directory, i.e. when
the current directory or one of the input directories has a ``u-boot.cfg``
file, as U-Boot's build always creates. The ``-b`` option also selects
``u-boot``. Otherwise binman chooses ``base``. So U-Boot's build needs no
option, and the ``--project`` option is only needed to override this choice.
Use ``-v2`` to see when binman detects a U-Boot build directory.

In U-Boot mode:

- The devicetree is used as U-Boot's devicetree (``u-boot.dtb``), so the
  ``u-boot-dtb`` entry holds it, updated with the image layout when ``-u`` is
  given, so that U-Boot can find the parts of the image at run time
- The SPL, TPL and VPL devicetrees (``spl/u-boot-spl.dtb``, etc.) are picked
  up from the input directories and updated in the same way
- The ``bootph-all`` and ``bootph-some-ram`` properties are propagated from
  each node to its parents, as the bootph schema requires
- The default toolpath includes ``./tools`` and ``build-sandbox/tools``, to
  find a ``mkimage`` built from the current source

With ``base``, devicetree entries such as ``u-boot-dtb`` are read from the
input directories like any other file, and the output devicetree is named
after the input, e.g. ``image.dtb.out`` for ``image.dts``. Binman warns if the
images hold U-Boot's devicetree when ``-u`` is given, since it is then not
updated with the image layout.


Invoking binman outside U-Boot
------------------------------

While binman is invoked from within the U-Boot build system, it is also possible
to invoke it separately. This is typically used in a production build system,
where signing is completed (with real keys) and any missing binaries are
provided.

For example, for build testing there is no need to provide a real signature,
nor is there any need to provide a real ATF BL31 binary (for example). These can
be added later by invoking binman again, providing all the required inputs
from the first time, plus any that were missing or placeholders.

Then, in practice binman is often used twice:

- Once within the U-Boot build system, for development and testing
- Again, outside U-Boot to assembly and final production images

While the same input binaries are used in each case, you will of course
need to create your own binman command line, like that in `cmd_binman` in
the Makefile. You may find the -I and --toolpath options useful. The
devicetree file is provided to binman in binary form, so there is no need to
have access to the original `.dts` sources. Outside U-Boot's build directory,
use ``--project u-boot`` so that U-Boot's devicetrees are handled in the same
way (see `U-Boot mode`_).


Enabling binman for a board
---------------------------

At present binman is invoked from a rule in the main Makefile. You should be
able to enable CONFIG_BINMAN to enable this rule.

The output file is typically named image.bin and is in the output
directory. If input files are needed to you add these to INPUTS-y either in the
main Makefile or in a config.mk file in your arch subdirectory.

Once binman is executed it will pick up its instructions from a devicetree
file, typically <soc>-u-boot.dtsi, where <soc> is your CONFIG_SYS_SOC value.
You can use other, more specific CONFIG options - see 'Automatic .dtsi
inclusion' below.


Automatic .dtsi inclusion
-------------------------

It is sometimes inconvenient to add a 'binman' node to the .dts file for each
board. This can be done by using #include to bring in a common file. Another
approach supported by the U-Boot build system is to automatically include
a common header. You can then put the binman node (and anything else that is
specific to U-Boot, such as bootph-all properies) in that header file.

Binman will search for the following files in arch/<arch>/dts::

   <dts>-u-boot.dtsi where <dts> is the base name of the .dts file
   <CONFIG_SYS_SOC>-u-boot.dtsi
   <CONFIG_SYS_CPU>-u-boot.dtsi
   <CONFIG_SYS_VENDOR>-u-boot.dtsi
   u-boot.dtsi

U-Boot will only use the first one that it finds. If you need to include a
more general file you can do that from the more specific file using #include.
If you are having trouble figuring out what is going on, you can use
`DEVICE_TREE_DEBUG=1` with your build::

   make DEVICE_TREE_DEBUG=1
   scripts/Makefile.lib:334: Automatic .dtsi inclusion: options:
     arch/arm/dts/juno-r2-u-boot.dtsi arch/arm/dts/-u-boot.dtsi
     arch/arm/dts/armv8-u-boot.dtsi arch/arm/dts/armltd-u-boot.dtsi
     arch/arm/dts/u-boot.dtsi ... found: "arch/arm/dts/juno-r2-u-boot.dtsi"


Example use of binman for x86
-----------------------------

In most cases x86 images have a lot of binary blobs, 'black-box' code
provided by Intel which must be run for the platform to work. Typically
these blobs are not relocatable and must be placed at fixed areas in the
firmware image.

Currently this is handled by ifdtool, which places microcode, FSP, MRC, VGA
BIOS, reference code and Intel ME binaries into a u-boot.rom file.

Binman is intended to replace all of this, with ifdtool left to handle only
the configuration of the Intel-format descriptor.


Relationship to FIT
-------------------

FIT is U-Boot's official image format. It supports multiple binaries with
load / execution addresses, compression. It also supports verification
through hashing and RSA signatures.

FIT was originally designed to support booting a Linux kernel (with an
optional ramdisk) and devicetree chosen from assorted options in the FIT.
Now that U-Boot supports configuration via devicetree, it is possible to
load U-Boot from a FIT, with the devicetree chosen by SPL.

Binman considers FIT to be one of the binaries it can place in the image.

Where possible it is best to put as much as possible in the FIT, with binman
used to deal with cases not covered by FIT. Examples include initial
execution (since FIT itself does not have an executable header) and dealing
with device boundaries, such as the read-only/read-write separation in SPI
flash.

For U-Boot, binman should not be used to create ad-hoc images in place of
FIT.

Note that binman can itself create a FIT. This helps to move mkimage
invocations out of the Makefile and into binman image descriptions. It also
helps by removing the need for ad-hoc tools like `make_fit_atf.py`.


Relationship to mkimage
-----------------------

The mkimage tool provides a means to create a FIT. Traditionally it has
needed an image description file: a devicetree, like binman, but in a
different format. More recently it has started to support a '-f auto' mode
which can generate that automatically.

More relevant to binman, mkimage also permits creation of many SoC-specific
image types. These can be listed by running 'mkimage -T list'. Examples
include 'rksd', the Rockchip SD/MMC boot format. The mkimage tool is often
called from the U-Boot build system for this reason.

Binman considers the output files created by mkimage to be binary blobs
which it can place in an image. Binman does not replace the mkimage tool or
this purpose. It would be possible in some situations to create a new entry
type for the images in mkimage, but this would not add functionality. It
seems better to use the mkimage tool to generate binaries and avoid blurring
the boundaries between building input files (mkimage) and packaging then
into a final image (binman).

Note that binman can itself invoke mkimage. This helps to move mkimage
invocations out of the Makefile and into binman image descriptions.


Using binman with coreboot
==========================

Binman works with coreboot images through the ``coreboot-rom`` entry type,
which uses coreboot's ``cbfstool`` to add each file to the CBFS, so that the
result matches what coreboot's own build produces. Binman can fetch
``cbfstool`` with ``binman tool -f cbfstool``, or use the one built by
coreboot, with ``--toolpath``.

Adding files to a coreboot image
--------------------------------

Starting from an image built by coreboot, binman can add a payload and other
files to its CBFS, replacing any already there. For example, to add SeaBIOS
as the payload, with a file which configures it::

    rom {
        filename = "coreboot-seabios.rom";
        coreboot-rom {
            coreboot-filename = "coreboot.rom";

            seabios {
                type = "blob";
                filename = "bios.bin.elf";
                cbfs-name = "fallback/payload";
                cbfs-type = "payload";
            };
            boot-menu-wait {
                type = "text";
                text = "2000";
                cbfs-name = "etc/boot-menu-wait";
            };
        };
    };

This is a convenient way to try a different payload, or to add
configuration, without rebuilding coreboot. Binman can also build U-Boot as
coreboot's payload, from U-Boot's own entry types: see :ref:`etype_coreboot_rom`.

Building a coreboot image
-------------------------

Binman can also build a coreboot image from the pieces which coreboot's build
produces, laying it out from the board's flash-map descriptor (``.fmd`` file).
Binman reads the descriptor itself, working out the layout and producing the
same flash map (FMAP) as coreboot's ``fmaptool``, then adds each file to the
CBFS region it belongs in, with the arguments which coreboot's build passes to
``cbfstool``, such as ``--xip`` for an execute-in-place stage. Data for a
region which is not a CBFS, such as one for vital product data, is written
straight into the region. For example::

    coreboot-rom {
        fmd-filename = "build/fmap.fmd";

        bootblock {
            type = "blob";
            filename = "build/cbfs/fallback/bootblock.bin";
            cbfs-name = "bootblock";
            cbfs-type = "bootblock";
            cbfs-options = "-b", "-16384";
        };
        romstage {
            type = "blob";
            filename = "build/cbfs/fallback/romstage.elf";
            cbfs-name = "fallback/romstage";
            cbfs-type = "stage";
            cbfs-options = "-r", "COREBOOT", "-S", ".car.data,.data", "--xip";
        };
        vpd {
            type = "blob";
            filename = "vpd.bin";
            fmap-region = "RO_VPD";
            cbfs-options = "-u";
        };
    };

A build system can generate such a description from its list of CBFS files.
Since binman runs ``cbfstool`` for each file, in the same order and with the
same arguments, the image is the same as the one which coreboot's build
produces. See :ref:`etype_coreboot_rom` for all the properties.


Using binman with other projects
================================

Binman can package the firmware for any project, such as Zephyr, TF-A, OP-TEE
or a product which combines several of them. A project's build runs binman as
its last step, or a separate packaging step runs it on the outputs of several
projects. Nothing in binman depends on U-Boot unless binman is building
U-Boot's images (see `U-Boot mode`_).

The image description is a devicetree, which can be a file of its own: it does
not need to be part of the devicetree which describes the project's hardware.
The ``blob`` and ``blob-ext`` entry types place any file in the image, and
``section``, ``fill``, ``text`` and ``files`` cover most other needs. There
are also entry types for the binaries and formats of particular projects, such
as ``atf-bl31`` and ``atf-fip`` for TF-A, ``tee-os`` for OP-TEE, ``opensbi``
for RISC-V and ``fit`` for FIT images. See `Entry Documentation`_ for them
all.

To let a program find the other parts of the image at run time, use the
symbols which binman fills in, with binman's standalone header (see
`Using symbols outside U-Boot`_), or read the fdtmap, which describes the
image and can be found from an image header (see
`Access to binman entry offsets at run time (fdt)`_).

Binaries which come from other projects, such as vendor blobs, can be marked
as external, so that the image can still be built, e.g. by a CI system which
does not have them (see `External blobs`_). Binman can also fetch such blobs,
building them from source where it can, or downloading them from a blob store
(see `Fetching firmware blobs`_).

Where an image needs a format which binman does not support, add an entry type
for it. The ``--etype-dir`` option lets you develop the entry type outside
binman, with an installed copy of binman, before sending it to binman: see
'Developing entry types' in binman's documentation.


Image description format
========================

The binman node is called 'binman'. An example image description is shown
below::

    binman {
        filename = "u-boot-sunxi-with-spl.bin";
        pad-byte = <0xff>;
        blob {
            filename = "spl/sunxi-spl.bin";
        };
        u-boot {
            offset = <CONFIG_SPL_PAD_TO>;
        };
    };


This requests binman to create an image file called u-boot-sunxi-with-spl.bin
consisting of a specially formatted SPL (spl/sunxi-spl.bin, built by the
normal U-Boot Makefile), some 0xff padding, and a U-Boot legacy image. The
padding comes from the fact that the second binary is placed at
CONFIG_SPL_PAD_TO. If that line were omitted, then the U-Boot binary would
immediately follow the SPL binary.

The binman node describes an image. The sub-nodes describe entries in the
image. Each entry represents a region within the overall image. The name of
the entry (blob, u-boot) tells binman what to put there. For 'blob' we must
provide a filename. For 'u-boot', binman knows that this means 'u-boot.bin'.

Entries are normally placed into the image sequentially, one after the other.
The image size is the total size of all entries. As you can see, you can
specify the start offset of an entry using the 'offset' property.

Note that due to a devicetree requirement, all entries must have a unique
name. If you want to put the same binary in the image multiple times, you can
use any unique name, with the 'type' property providing the type.

The attributes supported for entries are described below.

offset:
    This sets the offset of an entry within the image or section containing
    it. The first byte of the image is normally at offset 0. If 'offset' is
    not provided, binman sets it to the end of the previous region, or the
    start of the image's entry area (normally 0) if there is no previous
    region.

align:
    This sets the alignment of the entry. The entry offset is adjusted
    so that the entry starts on an aligned boundary within the containing
    section or image. For example, 'align = <16>' means that the entry will
    start on a 16-byte boundary. This may mean that padding is added before
    the entry. The padding is part of the containing section but is not
    included in the entry, meaning that an empty space may be created before
    the entry starts. Alignment should be a power of 2. If 'align' is not
    provided, no alignment is performed.

size:
    This sets the size of the entry. The contents will be padded out to
    this size. If this is not provided, it will be set to the size of the
    contents.

min-size:
    Sets the minimum size of the entry. This size includes explicit padding
    ('pad-before' and 'pad-after'), but not padding added to meet alignment
    requirements. While this does not affect the contents of the entry within
    binman itself (the padding is performed only when its parent section is
    assembled), the result will be that the entry ends with the padding
    bytes, so may grow. Defaults to 0.

pad-before:
    Padding before the contents of the entry. Normally this is 0, meaning
    that the contents start at the beginning of the entry. This can be used
    to offset the entry contents a little. While this does not affect the
    contents of the entry within binman itself (the padding is performed
    only when its parent section is assembled), the result will be that
    the entry starts with the padding bytes, so it may grow. Defaults to 0.

pad-after:
    Padding after the contents of the entry. Normally this is 0, meaning
    that the entry ends at the last byte of content (unless adjusted by
    other properties). This allows room to be created in the image for
    this entry to expand later. While this does not affect the contents of
    the entry within binman itself (the padding is performed only when its
    parent section is assembled), the result will be that the entry ends
    with the padding bytes, so may grow. Defaults to 0.

align-size:
    This sets the alignment of the entry size. For example, to ensure
    that the size of an entry is a multiple of 64 bytes, set this to 64.
    While this does not affect the contents of the entry within binman
    itself (the padding is performed only when its parent section is
    assembled), the result is that the entry ends with the padding
    bytes, so may grow. If 'align-size' is not provided, no alignment is
    performed.

align-end:
    This sets the alignment of the end of an entry with respect to the
    containing section. Some entries require that they end on an alignment
    boundary, regardless of where they start. This does not move the start
    of the entry, so the contents of the entry will still start at the
    beginning. But there may be padding at the end. While this does not
    affect the contents of the entry within binman itself (the padding is
    performed only when its parent section is assembled), the result
    is that the entry ends with the padding bytes, so may grow.
    If 'align-end' is not provided, no alignment is performed.

filename:
    For 'blob' types this provides the filename containing the binary to
    put into the entry. If binman knows about the entry type (like
    u-boot-bin), then there is no need to specify this.

type:
    Sets the type of an entry. This defaults to the entry name, but it is
    possible to use any name, and then add (for example) 'type = "u-boot"'
    to specify the type.

offset-unset:
    Indicates that the offset of this entry should not be set by placing
    it immediately after the entry before. Instead, is set by another
    entry which knows where this entry should go. When this boolean
    property is present, binman will give an error if another entry does
    not set the offset (with the GetOffsets() method).

image-pos:
    This cannot be set on entry (or at least it is ignored if it is), but
    with the -u option, binman will set it to the absolute image position
    for each entry. This makes it easy to find out exactly where the entry
    ended up in the image, regardless of parent sections, etc.

extend-size:
    Extend the size of this entry to fit available space. This space is only
    limited by the size of the image/section and the position of the next
    entry.

compress:
    Sets the compression algorithm to use (for blobs only). See the entry
    documentation for details.

missing-msg:
    Sets the tag of the message to show if this entry is missing. This is
    used for external blobs. When they are missing it is helpful to show
    information about what needs to be fixed. See missing-blob-help for the
    message for each tag.

assume-size:
    Sets the assumed size of a blob entry if it is missing. This allows for a
    check that the rest of the image fits into the available space, even when
    the contents are not available. If the entry is missing, Binman will use
    this assumed size for the entry size, including creating a fake file of that
    size if requested.

no-expanded:
    By default, binman substitutes entries with expanded versions if available,
    so that a `u-boot` entry type turns into `u-boot-expanded`, for example. The
    `--no-expanded` command-line option disables this globally. The
    `no-expanded` property disables this just for a single entry. Put the
    `no-expanded` boolean property in the node to select this behavior.

optional:
    External blobs are normally required to be present for the image to be
    built (but see `External blobs`_). This properly allows an entry to be
    optional, so that when it cannot be found, this problem is ignored and
    an empty file is used for this blob. This should be used only when the blob
    is entirely optional and is not needed for correct operation of the image.
    Note that missing, optional blobs do not produce a non-zero exit code from
    binman, although it does show a warning about the missing external blob.

insert-template:
    This is not an entry property, since it is processed early
    in Binman before the entries are read. It is a list of phandles of nodes to
    include in the current (target) node. For each node, its subnodes and their
    properties are brought into the target node. See Templates_ below for
    more information.

symbols-base:
    When writing symbols into a binary, the value of that symbol is assumed to
    be relative to the base address of the binary. This allow the binary to be
    loaded in memory at its base address, so that symbols point into the binary
    correctly. In some cases, the binary is in fact not yet in memory, but must
    be read from storage. In this case there is no base address for the symbols.
    This property can be set to 0 to indicate this. Other values for
    symbols-base are allowed, but care must be taken that the code which uses
    the symbol is aware of the base being used. If omitted, the binary's base
    address is used.

The attributes supported for images and sections are described below. Several
of them are like the attributes for entries.

size:
    Sets the image size in bytes, for example 'size = <0x100000>' for a
    1MB image.

offset:
    This is like 'offset' in entries, setting the offset of a section
    within the image or section containing it. The first byte of the section
    is normally at offset 0. If 'offset' is not provided, binman sets it to
    the end of the previous region, or the start of the image's entry area
    (normally 0) if there is no previous region.

align-size:
    This sets the alignment of the image size. For example, to ensure
    that the image ends on a 512-byte boundary, use 'align-size = <512>'.
    If 'align-size' is not provided, no alignment is performed.

pad-before:
    This sets the padding before the image entries. The first entry will
    be positioned after the padding. This defaults to 0.

pad-after:
    This sets the padding after the image entries. The padding will be
    placed after the last entry. This defaults to 0.

pad-byte:
    This specifies the pad byte to use when padding in the image. It
    defaults to 0. To use 0xff, you would add 'pad-byte = <0xff>'.

filename:
    This specifies the image filename. It defaults to 'image.bin'.

sort-by-offset:
    This causes binman to reorder the entries as needed to make sure they
    are in increasing positional order. This can be used when your entry
    order may not match the positional order. A common situation is where
    the 'offset' properties are set by CONFIG options, so their ordering is
    not known a priori.

    This is a boolean property, so it needs no value. To enable it, add a
    line 'sort-by-offset;' to your description.

multiple-images:
    Normally only a single image is generated. To create more than one
    image, put this property in the binman node. For example, this will
    create image1.bin containing u-boot.bin, and image2.bin containing
    both spl/u-boot-spl.bin and u-boot.bin::

        binman {
            multiple-images;
            image1 {
                u-boot {
                };
            };

            image2 {
                spl {
                };
                u-boot {
                };
            };
        };

align-default:
    Specifies the default alignment for entries in this section if they do
    not specify an alignment. Note that this only applies to top-level entries
    in the section (direct subentries), not any subentries of those entries.
    This means that each section must specify its own default alignment, if
    required.

symlink:
    Adds a symlink to the image with string given in the symlink property.

overlap:
    Indicates that this entry overlaps with others in the same section. These
    entries should appear at the end of the section. Overlapping entries are not
    packed with other entries, but their contents are written over other entries
    in the section. Overlapping entries must have an explicit offset and size.

write-symbols:
    Indicates that the blob should be updated with symbol values calculated by
    binman. This is automatic for certain entry types, e.g. `u-boot-spl`. See
    binman_syms_ for more information.

no-write-symbols:
    Disables symbol writing for this entry. This can be used in entry types
    where symbol writing is automatic. For example, if `u-boot-spl` refers to
    the `u_boot_any_image_pos` symbol but U-Boot is not available in the image
    containing SPL, this can be used to disable the writing. Quite likely this
    indicates a bug in your setup.

elf-filename:
    Sets the file name of a blob's associated ELF file. For example, if the
    blob is `zephyr.bin` then the ELF file may be `zephyr.elf`. This allows
    binman to locate symbols and understand the structure of the blob. See
    binman_syms_ for more information.

elf-base-sym:
    Sets the name of the ELF symbol that points to the start of a blob. For
    U-Boot this is `__image_copy_start` and that is the default used by binman
    if this property is missing. For other projects, a difference symbol may be
    needed. Add this symbol to the properties for the blob so that symbols can
    be read correctly. See binman_syms_ for more information.

offset-from-elf:
    Sets the offset of an entry based on a symbol value in another entry.
    The format is <&phandle>, "sym_name", <offset> where phandle is the entry
    containing the blob (with associated ELF file providing symbols), <sym_name>
    is the symbol to lookup (relative to elf-base-sym) and <offset> is an offset
    to add to that value.

preserve:
    Indicates that this entry should be preserved by any firmware updates. This
    flag should be checked by the updater when it is deciding which entries to
    update. This flag is normally attached to sections but can be attached to
    a single entry in a section if the updater supports it. Not that binman
    itself has no control over the updater's behavior, so this is just a
    signal. It is not enforced by binman.

Examples of the above options can be found in the tests. See the
tools/binman/test directory.

It is possible to have the same binary appear multiple times in the image,
either by using a unit number suffix (u-boot@0, u-boot@1) or by using a
different name for each and specifying the type with the 'type' attribute.


Sections and hierarchical images
--------------------------------

Sometimes it is convenient to split an image into several pieces, each of which
contains its own set of binaries. An example is a flash device where part of
the image is read-only, and part is read-write. We can set up sections for each
of these, and place binaries in them independently. The image is still produced
as a single output file.

This feature provides a way of creating hierarchical images. For example, here
is an example image with two copies of U-Boot. One is read-only (ro), intended
to be written only in the factory. Another is read-write (rw), so that it can be
upgraded in the field. The sizes are fixed so that the ro/rw boundary is known
and can be programmed::

    binman {
        section@0 {
            read-only;
            name-prefix = "ro-";
            size = <0x100000>;
            u-boot {
            };
        };
        section@1 {
            name-prefix = "rw-";
            size = <0x100000>;
            u-boot {
            };
        };
    };

This image could be placed into a SPI flash chip, with the protection boundary
set at 1MB.

A few special properties are provided for sections:

read-only:
    Indicates that this section is read-only. This has no impact on binman's
    operation, but his property can be read at run time.

name-prefix:
    This string is prepended to all the names of the binaries in the
    section. In the example above, the 'u-boot' binaries will be
    renamed to 'ro-u-boot' and 'rw-u-boot'. This can be useful to
    distinguish binaries with otherwise identical names.

filename:
    This allows the contents of the section to be written to a file in the
    output directory. This can sometimes be useful to use the data in one
    section in different image, since there is currently no way to share data
    between images other than through files.

end-at-4gb:
    For x86 machines the ROM offsets start just before 4GB and extend
    up so that the image finished at the 4GB boundary. This boolean
    option can be enabled to support this. The image size must be
    provided so that binman knows when the image should start. For an
    8MB ROM, the offset of the first entry would be 0xfff80000 with
    this option, instead of 0 without this option.

skip-at-start:
    This property specifies the entry offset of the first entry in the section.
    It is useful when the Binman image is written to a particular offset in the
    media. It allows the offset of the first entry to be the media offset, even
    though it is at the start of the image. It effectively creates a hole at the
    start of the image, an implied, empty area.

    For example, if the image is written to offset 4K on the media, set
    skip-at-start to 0x1000. At runtime, the Binman image will assume that it
    has be written at offset 4K and all symbols and offsets will take account of
    that. The image-pos values will also be adjusted. The effect is similar to
    adding an empty 4K region at the start, except that Binman does not actually
    output it.

    For PowerPC mpc85xx based CPU, CONFIG_TEXT_BASE is the entry
    offset of the first entry. It can be 0xeff40000 or 0xfff40000 for
    nor flash boot, 0x201000 for sd boot etc.

    'end-at-4gb' property is not applicable where CONFIG_TEXT_BASE +
    Image size != 4gb.

Image Properties
----------------

Image nodes act like sections but also have a few extra properties:

filename:
    Output filename for the image. This defaults to image.bin (or in the
    case of multiple images <nodename>.bin where <nodename> is the name of
    the image node.

allow-repack:
    Create an image that can be repacked. With this option it is possible
    to change anything in the image after it is created, including updating
    the position and size of image components. By default, this is not
    permitted since it is not possible to know whether this might violate a
    constraint in the image description. For example, if a section must
    increase in size to hold a larger binary, that might cause the section
    to exceed its allow-region (e.g. the read-only portion of flash).

    Adding this property causes the original offset and size values in the
    image description to be stored in the FDT and fdtmap.


Image dependencies
------------------

Binman does not currently support images that depend on each other. For example,
if one image creates `fred.bin` and then the next uses this `fred.bin` to
produce a final `image.bin`, then the behavior is undefined. It may work, or it
may produce an error about `fred.bin` being missing, or it may use a version of
`fred.bin` from a previous run.

Often this can be handled by incorporating the dependency into the second
image. For example, instead of::

    binman {
        multiple-images;

        fred {
            u-boot {
            };
            fill {
                size = <0x100>;
            };
        };

        image {
            blob {
                filename = "fred.bin";
            };
            u-boot-spl {
            };
        };

you can do this::

    binman {
        image {
            fred {
                type = "section";
                u-boot {
                };
                fill {
                    size = <0x100>;
                };
            };
            u-boot-spl {
            };
        };



Hashing Entries
---------------

It is possible to ask binman to hash the contents of an entry and write that
value back to the devicetree node. For example::

    binman {
        u-boot {
            hash {
                algo = "sha256";
            };
        };
    };

Here, a new 'value' property will be written to the 'hash' node containing
the hash of the 'u-boot' entry. Only SHA256 is supported at present. Whole
sections can be hashed if desired, by adding the 'hash' node to the section.

The hash value can be checked at runtime by hashing the data read and
comparing this hash to the value in the devicetree.


Expanded entries
----------------

Binman automatically replaces 'u-boot' with an expanded version of that, i.e.
'u-boot-expanded'. This means that when you write::

    u-boot {
    };

you actually get::

    u-boot {
        type = "u-boot-expanded';
    };

which in turn expands to::

    u-boot {
        type = "section";

        u-boot-nodtb {
        };

        u-boot-dtb {
        };
    };

U-Boot's phase binaries comprise two or three pieces. For example, u-boot.bin
has the executable followed by a devicetree.

With binman we want to be able to update that devicetree with full image
information so that it is accessible to the executable. This is tricky
if it is not clear where the devicetree starts.

The above feature ensures that the devicetree is clearly separated from the
U-Boot executable and can be updated separately by binman as needed. It can be
disabled with the --no-expanded flag if required.

The same applies for u-boot-spl and u-boot-tpl. In those cases, the expansion
includes the BSS padding, so for example::

    spl {
        type = "u-boot-spl"
    };

you actually get::

    spl {
        type = "u-boot-expanded';
    };

which in turn expands to::

    spl {
        type = "section";

        u-boot-spl-nodtb {
        };

        u-boot-spl-bss-pad {
        };

        u-boot-spl-dtb {
        };
    };

Of course, we should not expand SPL if it has no devicetree. Also, if the BSS
padding is not needed (because BSS is in RAM as with CONFIG_SPL_SEPARATE_BSS),
the 'u-boot-spl-bss-pad' subnode should not be created. The use of the expanded
entry type is controlled by the UseExpanded() method. In the SPL case it checks
the 'spl-dtb' entry arg, which is 'y' or '1' if SPL has a devicetree.

For the BSS case, a 'spl-bss-pad' entry arg controls whether it is present. All
entry args are provided by the U-Boot Makefile.


Optional entries
----------------

Some entries need to exist only if certain conditions are met. For example, an
entry may want to appear in the image only if a file has a particular format.
Also, the ``optional`` property may be used to mark entries as optional::

    tee-os {
        filename = "tee.bin";
        optional;
    };

Obviously the entry must exist in the image description for it to be processed
at all, so a way needs to be found to have the entry remove itself.

To handle this, when entry.ObtainContents() is called, the entry can call
entry.mark_absent() to mark itself as absent, passing a suitable message as the
reason.

Any absent entries are dropped immediately after ObtainContents() has been
called on all entries.

It is not possible for an entry to mark itself absent at any other point in the
processing. It must happen in the ObtainContents() method.

The effect is as if the entry had never been present at all, since the image
is packed without it and it disappears from the list of entries.


Compression
-----------

Binman support compression for 'blob' entries (those of type 'blob' and
derivatives). To enable this for an entry, add a 'compress' property::

    blob {
        filename = "datafile";
        compress = "lz4";
    };

The entry will then contain the compressed data, using the 'lz4' compression
algorithm. Currently this is the only one that is supported. The uncompressed
size is written to the node in an 'uncomp-size' property, if -u is used.

Compression is also supported for sections. In that case the entire section is
compressed in one block, including all its contents. This means that accessing
an entry from the section requires decompressing the entire section. Also, the
size of a section indicates the space that it consumes in its parent section
(and typically the image). With compression, the section may contain more data,
and the uncomp-size property indicates that, as above. The contents of the
section is compressed first, before any padding is added. This ensures that the
padding itself is not compressed, which would be a waste of time.


Templates
=========

Sometimes multiple images need to be created which all have a common part.
For example, a board may generate SPI and eMMC images which both include
a FIT. Since the FIT includes many entries, it is tedious to repeat them twice
in the image description.

Templates provide a simple way to handle this::

    binman {
        multiple-images;
        common_part: template-1 {
            some-property;
            fit {
                ... lots of entries in here
            };

            text {
                text = "base image";
            };
        };

        spi-image {
            filename = "image-spi.bin";
            insert-template = <&common_part>;

            /* things specific to SPI follow */
            footer {
            };

            text {
                text = "SPI image";
            };
        };

        mmc-image {
            filename = "image-mmc.bin";
            insert-template = <&common_part>;

            /* things specific to MMC follow */
            footer {
            };

            text {
                text = "MMC image";
            };
        };
    };

The template node name must start with 'template', so it is not considered to be
an image itself.

The mechanism is very simple. For each phandle in the 'insert-templates'
property, the source node is looked up. Then the subnodes of that source node
are copied into the target node, i.e. the one containing the `insert-template`
property.

If the target node has a node with the same name as a template, its properties
override corresponding properties in the template. This allows the template to
be uses as a base, with the node providing updates to the properties as needed.
The overriding happens recursively.

Template nodes appear first in each node that they are inserted into and
ordering of template nodes is preserved. Other nodes come afterwards. If a
template node also appears in the target node, then the template node sets the
order. Thus the template can be used to set the ordering, even if the target
node provides all the properties. In the above example, `fit` and `text` appear
first in the `spi-image` and `mmc-image` images, followed by `footer`.

Where there are multiple template nodes, they are inserted in that order. so
the first template node appears first, then the second.

Properties in the template node are inserted into the destination node if they
do not exist there. In the example above, `some-property` is added to each of
`spi-image` and `mmc-image`.

Note that template nodes are removed from the binman description after
processing and before binman builds the image descriptions.

The initial devicetree produced by the templating process is written to the
`u-boot.dtb.tmpl1` file. This can be useful to see what is going on if there is
a failure before the final `u-boot.dtb.out` file is written. A second
`u-boot.dtb.tmpl2` file is written when the templates themselves are removed.

Dealing with phandles
---------------------

Templates can contain phandles and these are copied to the destination node.
However this should be used with care, since if a template is instantiated twice
then the phandle will be copied twice, resulting in a devicetree with duplicate
phandles, i.e. the same phandle used by two different nodes. Binman detects this
situation and produces an error, for example::

  Duplicate phandle 1 in nodes /binman/image/fit/images/atf/atf-bl31 and
  /binman/image-2/fit/images/atf/atf-bl31

In this case an atf-bl31 node containing a phandle has been copied into two
different target nodes, resulting in the same phandle for each. See
testTemplatePhandleDup() for the test case.

The solution is typically to put the phandles in the corresponding target nodes
(one for each) and remove the phandle from the template.

Updating an ELF file
====================

For the EFI app, where U-Boot is loaded from UEFI and runs as an app, there is
no way to update the devicetree after U-Boot is built. Normally this works by
creating a new u-boot.dtb.out with the updated devicetree, which is automatically
built into the output image. With ELF this is not possible since the ELF is
not part of an image, just a stand-alone file. We must create an updated ELF
file with the new devicetree.

This is handled by the --update-fdt-in-elf option. It takes four arguments,
separated by comma:

infile:
    filename of input ELF file, e.g. 'u-boot's

outfile:
    filename of output ELF file, e.g. 'u-boot.out'

begin_sym:
    symbol at the start of the embedded devicetree, e.g. '__dtb_dt_begin'

end_sym:
    symbol at the start of the embedded devicetree, e.g. '__dtb_dt_end'

When this flag is used, U-Boot does all the normal packaging, but as an
additional step, it creates a new ELF file with the new devicetree embedded in
it.

If logging is enabled you will see a message like this::

   Updating file 'u-boot' with data length 0x400a (16394) between symbols
   '__dtb_dt_begin' and '__dtb_dt_end'

There must be enough space for the updated devicetree. If not, an error like
the following is produced::

   ValueError: Not enough space in 'u-boot' for data length 0x400a (16394);
   size is 0x1744 (5956)


Entry Documentation
===================

For details on the various entry types supported by binman and how to use
them, see entries.rst (auto-generated from the source code).

.. toctree::
   :maxdepth: 2

   entries


Managing images
===============

Listing images
--------------

It is possible to list the entries in an existing firmware image created by
binman, provided that there is an 'fdtmap' entry in the image. For example::

    $ binman ls -i image.bin
    Name              Image-pos  Size  Entry-type    Offset  Uncomp-size
    ----------------------------------------------------------------------
    main-section                  c00  section            0
      u-boot                  0     4  u-boot             0
      section                     5fc  section            4
        cbfs                100   400  cbfs               0
          u-boot            138     4  u-boot            38
          u-boot-dtb        180   108  u-boot-dtb        80          3b5
        u-boot-dtb          500   1ff  u-boot-dtb       400          3b5
      fdtmap                6fc   381  fdtmap           6fc
      image-header          bf8     8  image-header     bf8

This shows the hierarchy of the image, the position, size and type of each
entry, the offset of each entry within its parent and the uncompressed size if
the entry is compressed.

It is also possible to list just some files in an image, e.g.::

    $ binman ls -i image.bin section/cbfs
    Name              Image-pos  Size  Entry-type  Offset  Uncomp-size
    --------------------------------------------------------------------
        cbfs                100   400  cbfs             0
          u-boot            138     4  u-boot          38
          u-boot-dtb        180   108  u-boot-dtb      80          3b5

or with wildcards::

    $ binman ls -i image.bin "*cb*" "*head*"
    Name              Image-pos  Size  Entry-type    Offset  Uncomp-size
    ----------------------------------------------------------------------
        cbfs                100   400  cbfs               0
          u-boot            138     4  u-boot            38
          u-boot-dtb        180   108  u-boot-dtb        80          3b5
      image-header          bf8     8  image-header     bf8

If an older version of binman is used to list images created by a newer one, it
is possible that it will contain entry types that are not supported. These still
show with the correct type, but binman just sees them as blobs (plain binary
data). Any special features of that etype are not supported by the old binman.


Extracting files from images
----------------------------

You can extract files from an existing firmware image created by binman,
provided that there is an 'fdtmap' entry in the image. For example::

    $ binman extract -i image.bin section/cbfs/u-boot

which will write the uncompressed contents of that entry to the file 'u-boot' in
the current directory. You can also extract to a particular file, in this case
u-boot.bin::

    $ binman extract -i image.bin section/cbfs/u-boot -f u-boot.bin

It is possible to extract all files into a destination directory, which will
put files in subdirectories matching the entry hierarchy::

    $ binman extract -i image.bin -O outdir

or just a selection::

    $ binman extract -i image.bin "*u-boot*" -O outdir

Some entry types have alternative formats, for example fdtmap which allows
extracting just the devicetree binary without the fdtmap header::

    $ binman extract -i /tmp/b/odroid-c4/image.bin -f out.dtb -F fdt fdtmap
    $ fdtdump out.dtb
    /dts-v1/;
    // magic:               0xd00dfeed
    // totalsize:           0x8ab (2219)
    // off_dt_struct:       0x38
    // off_dt_strings:      0x82c
    // off_mem_rsvmap:      0x28
    // version:             17
    // last_comp_version:   2
    // boot_cpuid_phys:     0x0
    // size_dt_strings:     0x7f
    // size_dt_struct:      0x7f4

    / {
        image-node = "binman";
        image-pos = <0x00000000>;
        size = <0x0011162b>;
        ...

Use `-F list` to see what alternative formats are available::

    $ binman extract -i /tmp/b/odroid-c4/image.bin -F list
    Flag (-F)   Entry type            Description
    fdt         fdtmap                Extract the devicetree blob from the fdtmap


Replacing files in an image
---------------------------

You can replace files in an existing firmware image created by binman, provided
that there is an 'fdtmap' entry in the image. For example::

    $ binman replace -i image.bin section/cbfs/u-boot

which will write the contents of the file 'u-boot' from the current directory
to that entry, compressing if necessary. If the entry size changes, you must
add the 'allow-repack' property to the original image before generating it (see
above), otherwise you will get an error.

You can also use a particular file, in this case u-boot.bin::

    $ binman replace -i image.bin section/cbfs/u-boot -f u-boot.bin

It is possible to replace all files from a source directory which uses the same
hierarchy as the entries::

    $ binman replace -i image.bin -I indir

Files that are missing will generate a warning.

You can also replace just a selection of entries::

    $ binman replace -i image.bin "*u-boot*" -I indir

It is possible to replace whole sections as well, but in that case any
information about entries within the section may become outdated. This is
because Binman cannot know whether things have moved around or resized within
the section, once you have updated its data.

Technical note: With 'allow-repack', Binman writes information about the
original offset and size properties of each entry, if any were specified, in
the 'orig-offset' and 'orig-size' properties. This allows Binman to distinguish
between an entry which ended up being packed at an offset (or assigned a size)
and an entry which had a particular offset / size requested in the Binman
configuration. Where a particular offset / size was requested, this is treated
as set in stone, so Binman will ensure it doesn't change. Without this feature,
repacking an entry might cause it to disobey the original constraints provided
when it was created.


Signing a FIT container with private key in an image
----------------------------------------------------

You can sign a FIT container with private key in your image.
For example::

    $ binman sign -i image.bin -k privatekey -a sha256,rsa4096 fit

binman will extract the FIT container, sign and replace it immediately.

If you want to sign and replace a FIT container in place::

    $ binman sign -i image.bin -k privatekey -a sha256,rsa4096 -f fit.fit fit

which will sign the FIT container with a private key and replace it immediately
inside your image.

.. _`BinmanLogging`:

Logging
-------

Binman normally operates silently unless there is an error, in which case it
just displays the error. The ``-D/--debug`` option can be used to create a full
backtrace when errors occur. You can use BINMAN_DEBUG=1 when building to select
this.

Internally binman logs some output while it is running. This can be displayed
by increasing the ``-v/--verbosity`` from the default of 1:

   - 0: silent
   - 1: warnings only
   - 2: notices (important messages)
   - 3: info about major operations
   - 4: detailed information about each operation
   - 5: debug (all output)

You can use BINMAN_VERBOSE=5 (for example) when building to select this.


Bintools
========

`Bintool` is the name binman gives to a binary tool which it uses to create and
manipulate binaries that binman cannot handle itself. Bintools are often
necessary since Binman only supports a subset of the available file formats
natively.

Many SoC vendors invent ways to load code into their SoC using new file formats,
sometimes changing the format with successive SoC generations. Sometimes the
tool is available as Open Source. Sometimes it is a pre-compiled binary that
must be downloaded from the vendor's website. Sometimes it is available in
source form but difficult or slow to build.

Even for images that use bintools, binman still assembles the image from its
image description. It may handle parts of the image natively and part with
various bintools.

Binman relies on these tools so provides various features to manage them:

- Determining whether the tool is currently installed
- Downloading or building the tool
- Determining the version of the tool that is installed
- Deciding which tools are needed to build an image

The Bintool class is an interface to the tool, a thin level of abstration, using
Python functions to run the tool for each purpose (e.g. creating a new
structure, adding a file to an existing structure) rather than just lists of
string arguments.

As with external blobs, bintools (which are like 'external' tools) can be
missing. When building an image requires a bintool and it is not installed,
binman detects this and reports the problem, but continues to build an image.
This is useful in CI systems which want to check that everything is correct but
don't have access to the bintools.

To make this work, all calls to bintools (e.g. with Bintool.run_cmd()) must cope
with the tool being missing, i.e. when None is returned, by:

- Calling self.record_missing_bintool()
- Setting up some fake contents so binman can continue

Of course the image will not work, but binman reports which bintools are needed
and also provide a way to fetch them.

To see the available bintools, use::

    binman tool --list

To fetch tools which are missing, use::

    binman tool --fetch missing

You can also use ``--fetch all`` to fetch all tools or ``--fetch <tool>`` to fetch
a particular tool. Some tools are built from source code, in which case you will
need to have at least the `build-essential` and `git` packages installed.

Tools are fetched into the `~/.binman-tools` directory. This directory is
automatically added to the toolpath so there is no need to use ``--toolpath`` to
specify it. If you want to use these tools outside binman, you may want to
add this directory to your `PATH`. For example, if you use bash, add this to
the end of `.bashrc`::

   PATH="$HOME/.binman-tools:$PATH"

To select a custom directory, use the ``--tooldir`` option.

Bintool Documentation
=====================

To provide details on the various bintools supported by binman, bintools.rst
is auto-generated from the source code.

.. toctree::
   :maxdepth: 2

   bintools

Fetching firmware blobs
=======================

Images often need firmware which is built by another project, such as the
BL31 image from ARM Trusted Firmware (TF-A). Binman can fetch some of these
blobs, preferring to build them from source over downloading prebuilt binaries.

Each blob type is identified by a compatible string, such as
``arm,trusted-firmware-a``. To see the blob types which binman knows about, and
the stores it can fetch them from, use::

    binman blob --list
    binman blob --list-stores
    binman blob --info arm,trusted-firmware-a

To fetch a blob, give its version along with the architecture and platform it
is for::

    binman blob --fetch arm,trusted-firmware-a --version 2.12 \
        --arch aarch64 --plat rk3399

Binman first tries to build the blob from source, which needs the relevant
toolchain. For TF-A this is an aarch64 cross-compiler, given by
``CROSS_COMPILE`` (default ``aarch64-linux-gnu-``). If that fails, binman tries
the blob's other stores in priority order, lowest number first. Use
``--source-only`` to only build from source, or ``--no-source`` to skip
building. Binman exits with an error if the blob cannot be fetched.

Blobs are built in ``~/.cache/binman/blob-build``, or under ``XDG_CACHE_HOME``
if that is set, with a directory for each git repository. This holds the
repository in ``src``, with a working tree for each version which is built,
e.g.::

    ~/.cache/binman/blob-build/trusted-firmware-a-1a2b3c4d/v2.12

The build is kept, so building the same version again reuses it, which is
faster and does not need to fetch the source again. If a build fails, binman
says where it is, so that you can look at what went wrong. Use the
``--blob-build-dir`` option or the ``BINMAN_BLOB_BUILD_DIR`` environment
variable to choose a different directory. Use ``--temp-build`` to build in a
temporary directory which is removed afterwards, and ``--clean-builds`` to
remove all the builds::

    binman blob --clean-builds

Fetched blobs are cached in ``~/.cache/binman/blobs``, under the compatible
string, version, architecture and platform, e.g.::

    ~/.cache/binman/blobs/arm,trusted-firmware-a/2.12/aarch64/sun50i_a64/bl31.bin

For TF-A, this is the ELF file ``bl31.elf`` on Rockchip platforms, since TF-A
does not produce ``bl31.bin`` for them.

If ``XDG_CACHE_HOME`` is set, the cache is in ``$XDG_CACHE_HOME/binman/blobs``
instead. Use the ``--blob-dir`` option or the ``BINMAN_BLOB_DIR`` environment
variable to choose a different directory, for example one which is shared by
several users or kept between CI runs.

To put a blob which you have obtained some other way into the cache, use::

    binman blob --add arm,trusted-firmware-a --file bl31.bin --version 2.12 \
        --arch aarch64 --plat sun50i_a64

Building an image also uses blobs. When an image needs an external blob which
is not in the input directories (see `External blobs`_), binman looks for a
blob type which provides that file for the board (see `Blobs for a board`_) and
uses the file from the cache, fetching it first if needed. If no blob type
provides the file, or it cannot be fetched, the blob is missing as usual.

Blob stores
-----------

The blob types and stores are described in ``blobstores.yaml`` in the binman
package, followed by the user's own configuration, so that, for example, a
private server can be used without changing binman. Binman reads
``~/.config/binman/blobstores.yaml``, if it exists, then any files listed in the
``BINMAN_BLOBSTORES`` environment variable, separated by ``:``. Each file has
the same format and adds stores and blob types, replacing any with the same
name.

A store has a type, a priority and a description:

build
    Build from source, using the blob type's handler

local
    Copy a local file

url
    Download a file

For the local and url types, each blob type gives a ``pattern``, which is the
file's path or URL. A url store may give a ``repo`` URL, which is put in front
of a pattern which is not a full URL. Patterns may contain ``{version}``,
``{arch}`` and ``{plat}``, which are replaced with the values requested. These
stores must provide the blob file itself, since binman does not unpack
archives. For example, to fetch TF-A from a mirror of prebuilt binaries::

    stores:
      my-mirror:
        type: url
        repo: https://example.com/firmware
        priority: 50
        desc: Prebuilt firmware mirror

    blobs:
      arm,trusted-firmware-a:
        desc: ARM Trusted Firmware-A (BL31)
        handler: atf
        stores:
          - store: source-build
          - store: my-mirror
            pattern: tf-a/{version}/{plat}/bl31.bin

Note that ``handler`` and the ``source-build`` store are repeated here: a blob
type in a later file replaces the earlier one completely, rather than being
merged with it, and the same applies to a store.

See the guide to setting up a blob store, in binman's documentation, for a
worked example.

Configuration reference
~~~~~~~~~~~~~~~~~~~~~~~

Each file has up to two parts, ``stores`` and ``blobs``. Each store has a name,
used by the blob types to refer to it, and these properties:

type
    ``build``, ``local`` or ``url`` (the default)

priority
    An integer: stores with a lower number are tried first. The default is 50

desc
    A description, shown by ``binman blob --list-stores``

repo
    For a ``url`` store, the URL to put in front of a pattern which is not a
    full URL

Each blob type is named after a compatible string and has these properties:

desc
    A description, shown by ``binman blob --list``

handler
    The module in ``blobs/`` which handles it, e.g. for building from source.
    A blob type with no handler is only fetched from its stores

version
    For a blob type which provides files for a board, the version to fetch.
    Quote it, e.g. ``'2.10'``, since an unquoted number such as 2.10 is read as
    2.1. A whole number may be left unquoted

files
    For a blob type which provides files for a board, the list of filenames

stores
    A list of the stores to fetch from, each with ``store``, giving its name,
    and ``pattern``, giving the path or URL of the file, which is needed for
    ``local`` and ``url`` stores

Binman checks each file as it reads it, then checks that every store which a
blob type refers to is set up. Any problem stops binman, with an error which
names the file, e.g. for a misspelt key::

    binman: /home/me/.config/binman/blobstores.yaml: store 'lab-server': unknown key 'rpo' (expected type, priority, desc, repo)

Fetching from the stores
~~~~~~~~~~~~~~~~~~~~~~~~

When fetching a blob, binman first builds it from source if its handler can do
so, unless ``--no-source`` is given. It then tries the stores in order of
priority, lowest first, keeping the order in which the blob type lists them
when priorities are equal. It uses the first which provides the file.

A ``local`` store uses the file at its pattern, which is relative to the
current directory. A leading ``~`` is expanded to the home directory.

A ``url`` store downloads the file with an HTTP GET, waiting up to 60 seconds.
It uses any proxy given by the usual environment variables, such as
``https_proxy``. A ``file://`` URL also works, which is useful for trying a
store out. Binman does not support authentication, so a private server must
be reachable without credentials, for example over a VPN or from an allowed
network.

Binman does not check the contents of the files which it fetches, so only use
stores which you trust. Fetched files are cached as described above and are
not fetched again, even if they change in the store. To fetch them afresh,
change the version, or remove them from the cache.

To check a store, list the stores and the blob types which use them, then
fetch a blob with ``-v5`` to see each path or URL which binman tries::

    binman blob --list-stores
    binman blob --info google,coral
    binman -v5 blob --fetch google,coral

Blobs for a board
-----------------

A board often needs several blobs, such as the FSP, flash descriptor and video
BIOS table on an x86 board, which may only be available privately. A blob type
can list the files it provides, with the version to fetch. The ``{file}``
placeholder in a store's pattern is replaced with the filename. A blob type
with no handler is only fetched from its stores, so no code is needed.

Such a blob type is named after a compatible string, and is used when building
an image for a board whose devicetree root node has that compatible string.
Since the root node lists the board's compatible string first, followed by
more general ones such as the SoC's, a board's own blobs take precedence over
blobs which are shared by all boards with that SoC. If the board's blob type
cannot provide a file, binman falls back to the next one.

For example, Chromebook Coral's devicetree has
``compatible = "google,coral", "intel,apollolake"``, so its blobs could be
provided from a private server, sharing the FSP with other Apollo Lake boards::

    stores:
      lab-server:
        type: url
        repo: https://blobs.example.com
        priority: 50
        desc: Lab blob server

    blobs:
      google,coral:
        desc: Chromebook Coral firmware blobs
        version: '1'
        files: [descriptor.bin, fitimage.bin, vbt.bin]
        stores:
          - store: lab-server
            pattern: coral/{version}/{file}

      intel,apollolake:
        desc: Apollo Lake FSP
        version: '1'
        files: [fsp_m.bin, fsp_s.bin]
        stores:
          - store: lab-server
            pattern: apollolake/{version}/{file}

The server then just serves the files, e.g. at
``https://blobs.example.com/coral/1/vbt.bin``, giving an HTTP error for a file
which does not exist. Change the version when the blobs change, so that they
are fetched afresh rather than taken from the cache.

To fetch all the files of such a blob type in advance, for example to fill the
cache, use::

    binman blob --fetch google,coral

The files are cached under the blob type and version, e.g.
``~/.cache/binman/blobs/google,coral/1/vbt.bin``

Adding a blob type
------------------

Each blob type has a handler in the ``blobs/`` directory of the binman package,
named in ``blobstores.yaml``. The handler is a module defining a class named
``Blob<handler>`` which is a subclass of ``Blob``. To support building from
source, it implements ``build()``, typically using ``build_from_git()``, which
checks out a repository in the build directory, runs ``make`` and returns the
file which was built. See ``blobs/atf.py`` for an example.

Binman commands and arguments
=============================

Usage::

    binman [-h] [-B BUILD_DIR] [-D] [--etype-dir ETYPE_DIR] [-H]
        [--tooldir TOOLDIR]
        [--toolpath TOOLPATH] [--blob-dir BLOB_DIR]
        [--blob-build-dir BLOB_BUILD_DIR] [--project {base,u-boot}]
        [-T THREADS]
        [--test-section-timeout]
        [-v VERBOSITY] [-V]
        {build,bintool-docs,entry-docs,ls,extract,replace,sign,test,tool,blob}
        ...

Binman provides the following commands:

- **build** - build images
- **bintools-docs** - generate documentation about bintools
- **entry-docs** - generate documentation about entry types
- **ls** - list an image
- **extract** - extract files from an image
- **replace** - replace one or more entries in an image
- **sign** - sign entries in an image
- **test** - run tests
- **tool** - manage bintools
- **blob** - fetch firmware blobs (see `Fetching firmware blobs`_)

Options:

-h, --help
    Show help message and exit

-B BUILD_DIR, --build-dir BUILD_DIR
    Directory containing the build output

-D, --debug
    Enabling debugging (provides a full traceback on error)

--tooldir TOOLDIR     Set the directory to store tools

--etype-dir ETYPE_DIR
    Add a directory to search for entry types, before the built-in ones. This
    is intended for developing entry types (see
    `Writing new entries and debugging`_)

-H, --full-help
    Display the README file

--toolpath TOOLPATH
    Add a path to the list of directories containing tools

--blob-dir BLOB_DIR
    Set the directory to cache blobs in (default ``$BINMAN_BLOB_DIR`` or
    ``~/.cache/binman/blobs``). See `Fetching firmware blobs`_.

--blob-build-dir BLOB_BUILD_DIR
    Set the directory to build blobs in (default ``$BINMAN_BLOB_BUILD_DIR`` or
    ``~/.cache/binman/blob-build``). See `Fetching firmware blobs`_.

--project {base,u-boot}
    Project to build images for. With ``u-boot`` the devicetree is treated as
    U-Boot's own. The default is ``u-boot`` in a U-Boot build directory or with
    ``-b``, else ``base``. See `U-Boot mode`_.

-T THREADS, --threads THREADS
    Number of threads to use (0=single-thread). Note that -T0 is useful for
    debugging since everything runs in one thread.

-v VERBOSITY, --verbosity VERBOSITY
    Control verbosity: 0=silent, 1=warnings, 2=notices, 3=info, 4=detail,
    5=debug

-V, --version
    Show the binman version

Test options:

--test-section-timeout
    Use a zero timeout for section multi-threading (for testing)

Commands are described below.

binman build
------------

This builds one or more images using the provided image description.

Usage::

    binman build [-h] [-a ENTRY_ARG] [-b BOARD] [-d DT] [--fake-dtb]
        [--fake-ext-blobs] [--force-missing-bintools FORCE_MISSING_BINTOOLS]
        [-i IMAGE] [-I INDIR] [-m] [-M] [-n] [-O OUTDIR] [-p] [-u]
        [--update-fdt-in-elf UPDATE_FDT_IN_ELF] [-W]

Options:

-h, --help
    Show help message and exit

-a ENTRY_ARG, --entry-arg ENTRY_ARG
    Set argument value `arg=value`. See
    `Passing command-line arguments to entries`_.

-b BOARD, --board BOARD
    Board name to build. This can be used instead of `-d`, in which case the
    file `u-boot.dtb` is used, within the build directory's board subdirectory.

-d DT, --dt DT
    Configuration file (.dtb) to use. This must have a top-level node called
    `binman`. See `Image description format`_.

-i IMAGE, --image IMAGE
    Image filename to build (if not specified, build all)

-I INDIR, --indir INDIR
    Add a path to the list of directories to use for input files. This can be
    specified multiple times to add more than one path.

-m, --map
    Output a map file for each image. See `Map files`_.

-M, --allow-missing
    Allow external blobs and bintools to be missing. See `External blobs`_.

-n, --no-expanded
    Don't use 'expanded' versions of entries where available; normally 'u-boot'
    becomes 'u-boot-expanded', for example. See `Expanded entries`_.

-O OUTDIR, --outdir OUTDIR
    Path to directory to use for intermediate and output files

-p, --preserve
    Preserve temporary output directory even if option -O is not given

-u, --update-fdt
    Update the binman node with offset/size info. See
    `Access to binman entry offsets at run time (fdt)`_.

--update-fdt-in-elf UPDATE_FDT_IN_ELF
    Update an ELF file with the output dtb. The argument is a string consisting
    of four parts, separated by commas. See `Updating an ELF file`_.

-W, --ignore-missing
    Return success even if there are missing blobs/bintools (requires -M)

Options used only for testing:

--fake-dtb
    Use fake devicetree contents

--fake-ext-blobs
    Create fake ext blobs with dummy content

--force-missing-bintools FORCE_MISSING_BINTOOLS
    Comma-separated list of bintools to consider missing

binman bintool-docs
-------------------

Usage::

    binman bintool-docs [-h]

This outputs documentation for the bintools in rST format. See
`Bintool Documentation`_.

binman entry-docs
-----------------

Usage::

    binman entry-docs [-h]

This outputs documentation for the entry types in rST format. See
`Entry Documentation`_.

binman ls
---------

Usage::

    binman ls [-h] -i IMAGE [paths ...]

Positional arguments:

paths
    Paths within file to list (wildcard)

Options:

-h, --help
    show help message and exit

-i IMAGE, --image IMAGE
    Image filename to list

This lists an image, showing its contents. See `Listing images`_.

binman extract
--------------

Usage::

    binman extract [-h] [-F FORMAT] -i IMAGE [-f FILENAME] [-O OUTDIR] [-U]
        [paths ...]

Positional arguments:

Paths
    Paths within file to extract (wildcard)

Options:

-h, --help
    show help message and exit

-F FORMAT, --format FORMAT
    Select an alternative format for extracted data

-i IMAGE, --image IMAGE
    Image filename to extract

-f FILENAME, --filename FILENAME
    Output filename to write to

-O OUTDIR, --outdir OUTDIR
    Path to directory to use for output files

-U, --uncompressed
    Output raw uncompressed data for compressed entries

This extracts the contents of entries from an image. See
`Extracting files from images`_.

binman replace
--------------

Usage::

    binman replace [-h] [-C] -i IMAGE [-f FILENAME] [-F] [-I INDIR] [-m]
        [paths ...]

Positional arguments:

paths
    Paths within file to replace (wildcard)

Options:

-h, --help
    show help message and exit

-C, --compressed
    Input data is already compressed if needed for the entry

-i IMAGE, --image IMAGE
    Image filename to update

-f FILENAME, --filename FILENAME
    Input filename to read from

-F, --fix-size
    Don't allow entries to be resized

-I INDIR, --indir INDIR
    Path to directory to use for input files

-m, --map
    Output a map file for the updated image

-O OUTDIR, --outdir OUTDIR
    Path to directory to use for intermediate and output files

-p, --preserve
    Preserve temporary output directory even if option -O is not given

This replaces one or more entries in an existing image. See
`Replacing files in an image`_.

binman test
-----------

Usage::

    binman test [-h] [-P PROCESSES] [-T] [-X] [tests ...]

Positional arguments:

tests
    Test names to run (omit for all)

Options:

-h, --help
    show help message and exit

-P PROCESSES, --processes PROCESSES
    set number of processes to use for running tests. This defaults to the
    numbering the CPUs on the machine

-T, --test-coverage
    run tests and check for 100% coverage

-X, --test-preserve-dirs
    Preserve and display test-created input directories; also preserve the
    output directory if a single test is run (pass test name at the end of the
    command line

binman sign
-----------

Usage::

    binman sign [-h] -a ALGO [-f FILE] -i IMAGE -k KEY [paths ...]

positional arguments:

paths
    Paths within file to sign (wildcard)

options:

-h, --help
    show this help message and exit

-a ALGO, --algo ALGO
    Hash algorithm e.g. sha256,rsa4096

-f FILE, --file FILE
    Input filename to sign

-i IMAGE, --image IMAGE
    Image filename to update

-k KEY, --key KEY
    Private key file for signing

binman tool
-----------

Usage::

    binman tool [-h] [-l] [-f] [bintools ...]

Positional arguments:

bintools
    Bintools to process

Options:

-h, --help
    show help message and exit

-l, --list
    List all known bintools

-f, --fetch
    Fetch a bintool from a known location. Use `all` to fetch all and `missing`
    to fetch any missing tools.

binman blob
-----------

This fetches firmware blobs and manages the blob cache. See
`Fetching firmware blobs`_.

Usage::

    binman blob [-h] [-l] [--list-stores] [--info COMPATIBLE]
        [-f COMPATIBLE] [--add COMPATIBLE] [--file FILE]
        [--version VERSION] [--arch ARCH] [--plat PLAT]
        [--source-only] [--no-source] [--temp-build]
        [--clean-builds]

Options:

-h, --help
    show help message and exit

-l, --list
    List all known blob types

--list-stores
    List all configured blob stores

--info COMPATIBLE
    Show information about a blob type, such as its stores

-f COMPATIBLE, --fetch COMPATIBLE
    Fetch a blob by compatible string, using the cache if it is there. This
    needs ``--version``, ``--arch`` and ``--plat``, unless the blob type lists
    the files it provides (see `Blobs for a board`_)

--add COMPATIBLE
    Add a blob file to the cache, given by ``--file``, along with
    ``--version``, ``--arch`` and ``--plat``

--file FILE
    Input file path (for ``--add``)

--version VERSION
    Version of the blob, e.g. 2.12

--arch ARCH
    Target architecture, e.g. aarch64

--plat PLAT
    Target platform, e.g. sun50i_a64

--source-only
    Only try building from source

--no-source
    Don't try building from source

--temp-build
    Build in a temporary directory which is removed afterwards, rather than
    in the blob build directory

--clean-builds
    Remove all blob builds


Technical details
=================

Order of image creation
-----------------------

Image creation proceeds in the following order, for each entry in the image.

1. AddMissingProperties() - binman can add calculated values to the device
tree as part of its processing, for example the offset and size of each
entry. This method adds any properties associated with this, expanding the
devicetree as needed. These properties can have placeholder values which are
set later by SetCalculatedProperties(). By that stage, the size of sections
cannot be changed (since it would cause the images to need to be repacked),
but the correct values can be inserted.

2. ProcessFdt() - process the devicetree information as required by the
entry. This may involve adding or deleting properties. If the
processing is complete, this method should return True. If the processing
cannot complete because it needs the ProcessFdt() method of another entry to
run first, this method should return False, in which case it will be called
again later.

3. GetEntryContents() - the contents of each entry are obtained, normally by
reading from a file. This calls the Entry.ObtainContents() to read the
contents. The default version of Entry.ObtainContents() calls
Entry.GetDefaultFilename() and then reads that file. Thus, a common mechanism
to select a file to read is to override that function in the subclass. The
functions must return True when they have read the contents. Binman will
retry calling the functions a few times if False is returned, allowing
dependencies between the contents of different entries.

4. GetEntryOffsets() - calls Entry.GetOffsets() for each entry. This can
return a dict containing entries that need updating. The key should be the
entry name and the value is a tuple (offset, size). This allows an entry to
provide the offset and size for other entries. The default implementation
of GetEntryOffsets() returns {}.

5. PackEntries() - calls Entry.Pack() which figures out the offset and
size of an entry. The 'current' image offset is passed in, and the function
returns the offset immediately after the entry being packed. The default
implementation of Pack() is usually sufficient.

Note: for sections, this also checks that the entries do not overlap, nor extend
outside the section. If the section does not have a defined size, the size is
set large enough to hold all the entries. For entries that are explicitly marked
as overlapping, this check is skipped.

6. SetImagePos() - sets the image position of every entry. This is the absolute
position 'image-pos', as opposed to 'offset' which is relative to the containing
section. This must be done after all offsets are known, which is why it is quite
late in the ordering.

7. SetCalculatedProperties() - update any calculated properties in the device
tree. This sets the correct 'offset' and 'size' vaues, for example.

8. ProcessEntryContents() - this calls Entry.ProcessContents() on each entry.
The default implementatoin does nothing. This can be overriden to adjust the
contents of an entry in some way. For example, it would be possible to create
an entry containing a hash of the contents of some other entries. At this
stage the offset and size of entries should not be adjusted unless absolutely
necessary, since it requires a repack (going back to PackEntries()).

9. ResetForPack() - if the ProcessEntryContents() step failed, in that an entry
has changed its size, then there is no alternative but to go back to step 5 and
try again, repacking the entries with the updated size. ResetForPack() removes
the fixed offset/size values added by binman, so that the packing can start from
scratch.

10. WriteSymbols() - write the value of symbols into the U-Boot SPL binary.
See 'Access to binman entry offsets at run time' below for a description of
what happens in this stage.

11. BuildImage() - builds the image and writes it to a file

12. WriteMap() - writes a text file containing a map of the image. This is the
last step.


.. _`External tools`:

External tools
--------------

Binman can make use of external command-line tools to handle processing of
entry contents or to generate entry contents. These tools are executed using
the 'tools' module's Run() method. The tools must exist on the PATH,
but the --toolpath option can be used to specify additional search paths to
use. This option can be specified multiple times to add more than one path.

For some compile tools binman will use the versions specified by commonly used
environment variables like CC and HOSTCC for the C compiler, based on whether
the tool's output will be used for the target or for the host machine. If those
are not given, it will also try to derive target-specific versions from the
CROSS_COMPILE environment variable during a cross-compilation.

If the tool is not available in the path you can use BINMAN_TOOLPATHS to specify
a space-separated list of paths to search, e.g.::

   BINMAN_TOOLPATHS="/tools/g12a /tools/tegra" binman ...


.. _`External blobs`:

External blobs
--------------

Binary blobs, even if the source code is available, complicate building
firmware. The instructions can involve multiple steps and the binaries may be
hard to build or obtain. Binman at least provides a unified description of how
to build the final image, no matter what steps are needed to get there.

Binman also provides a `blob-ext` entry type that pulls in a binary blob from an
external file. If the file is missing, binman can optionally complete the build
and just report a warning. Use the `-M/--allow-missing` option to enable this.
This is useful in CI systems which want to check that everything is correct but
don't have access to the blobs.

If the blobs are in a different directory, you can specify this with the `-I`
option. Binman can fetch some blobs for you; see `Fetching firmware blobs`_.

For U-Boot, you can set the BINMAN_INDIRS environment variable to provide a
space-separated list of directories to search for binary blobs::

   BINMAN_INDIRS="odroid-c4/fip/g12a \
       odroid-c4/build/board/hardkernel/odroidc4/firmware \
       odroid-c4/build/scp_task" binman ...

Note that binman fails with exit code 103 when there are missing blobs. If you
wish binman to continue anyway, you can pass `-W` to binman.


Code coverage
-------------

Binman is a critical tool and is designed to be very testable. Entry
implementations target 100% test coverage. Run ``binman test -T`` to check this.

To enable Python test coverage on Debian-type distributions (e.g. Ubuntu)::

   $ sudo apt-get install python-coverage python3-coverage python-pytest

You can also check the coverage provided by a single test, e.g.::

   binman test -T testSimple

Exit status
-----------

Binman produces the following exit codes:

0
    Success

1
    Any sort of failure - see output for more details

103
    There are missing external blobs or bintools. This is only returned if
    -M is passed to binman, otherwise missing blobs return an exit status of 1.
    Note, if -W is passed as well as -M, then this is converted into a warning
    and will return an exit status of 0 instead.


U-Boot environment variables for binman
---------------------------------------

The U-Boot Makefile supports various environment variables to control binman.
All of these are set within the Makefile and result in passing various
environment variables (or make flags) to binman:

BINMAN_DEBUG
    Enables backtrace debugging by adding a `-D` argument. See
    :ref:`BinmanLogging`.

BINMAN_INDIRS
    Sets the search path for input files used by binman by adding one or more
    `-I` arguments. See :ref:`External blobs`.

KEYDIR
    Sets the key directory passed to FIT entries by adding a
    `-a keydir=$(KEYDIR)` argument. FIT entries use this directory for
    mkimage's `-k` argument when `fit,sign` or `fit,encrypt` is enabled.

BINMAN_TOOLPATHS
    Sets the search path for external tool used by binman by adding one or more
    `--toolpath` arguments. See :ref:`External tools`.

BINMAN_VERBOSE
    Sets the logging verbosity of binman by adding a `-v` argument. See
    :ref:`BinmanLogging`.


Error messages
--------------

This section provides some guidance for some of the less obvious error messages
produced by binman.


Expected __bss_size symbol
~~~~~~~~~~~~~~~~~~~~~~~~~~

Example::

   binman: Node '/binman/u-boot-spl-ddr/u-boot-spl/u-boot-spl-bss-pad':
      Expected __bss_size symbol in spl/u-boot-spl

This indicates that binman needs the `__bss_size` symbol to be defined in the
SPL binary, where `spl/u-boot-spl` is the ELF file containing the symbols. The
symbol tells binman the size of the BSS region, in bytes. It needs this to be
able to pad the image so that the following entries do not overlap the BSS,
which would cause them to be overwritte by variable access in SPL.

These symbols are normally defined in the linker script, immediately after
_bss_start and __bss_end are defined, like this::

    __bss_size = __bss_end - __bss_start;

You may need to add it to your linker script if you get this error.


Concurrent tests
----------------

Binman tries to run tests concurrently. This means that the tests make use of
all available CPUs to run.

 Enable this::

   $ sudo apt-get install python-subunit python3-subunit

Use '-P 1' to disable this. It is automatically disabled when code coverage is
being used (-T) since they are incompatible.


Writing tests
-------------

See :doc:`binman_tests`.

Debugging tests
---------------

Sometimes when debugging tests, it is useful to keep the input and output
directories so they can be examined later. Use -X or --test-preserve-dirs for
this.


Running tests on non-x86 architectures
--------------------------------------

Binman's tests have been written under the assumption that they'll be run on a
x86-like host and there hasn't been an attempt to make them portable yet.
However, it's possible to run the tests by cross-compiling to x86.

To install an x86 cross-compiler on Debian-type distributions (e.g. Ubuntu)::

  $ sudo apt-get install gcc-x86-64-linux-gnu

Then, you can run the tests under cross-compilation::

  $ CROSS_COMPILE=x86_64-linux-gnu- binman test -T

You can also use gcc-i686-linux-gnu similar to the above.


Writing new entries and debugging
---------------------------------

The behaviour of entries is defined by the Entry class. All other entries are
a subclass of this. An important subclass is Entry_blob which takes binary
data from a file and places it in the entry. In fact most entry types are
subclasses of Entry_blob.

Each entry type is a separate file in the tools/binman/etype directory. Each
file contains a class called Entry_<type> where <type> is the entry type.
New entry types can be supported by adding new files in that directory.
These will automatically be detected by binman when needed.

While developing an entry type, it can be convenient to keep it outside binman,
for example to try it with an installed copy of binman. The ``--etype-dir``
option adds a directory to search for entry types, before binman's own, so a
file there can provide a new entry type or take the place of an existing one::

    binman --etype-dir ~/my-etypes build -d image.dts

Use ``-v2`` to see which entry types binman loads this way. This is intended for
development: once an entry type works, please send it to binman so that others
can use it. See 'Developing entry types' in binman's documentation for how to
write an entry type, try it and add it to binman.

Entry properties are documented in entry.py. The entry subclasses are free
to change the values of properties to support special behaviour. For example,
when Entry_blob loads a file, it sets content_size to the size of the file.
Entry classes can adjust other entries. For example, an entry that knows
where other entries should be positioned can set up those entries' offsets
so they don't need to be set in the binman decription. It can also adjust
entry contents.

Most of the time such essoteric behaviour is not needed, but it can be
essential for complex images.

If you need to specify a particular devicetree compiler to use, you can define
the DTC environment variable. This can be useful when the system dtc is too
old.

To enable a full backtrace and other debugging features in binman, pass
BINMAN_DEBUG=1 to your build::

   make qemu-x86_defconfig
   make BINMAN_DEBUG=1

To enable verbose logging from binman, base BINMAN_VERBOSE to your build, which
adds a -v<level> option to the call to binman::

   make qemu-x86_defconfig
   make BINMAN_VERBOSE=5


Building sections in parallel
-----------------------------

By default binman uses multiprocessing to speed up compilation of large images.
This works at a section level, with one thread for each entry in the section.
This can speed things up if the entries are large and use compression.

This feature can be disabled with the '-T' flag, which defaults to a suitable
value for your machine. This depends on the Python version, e.g on v3.8 it uses
12 threads on an 8-core machine. See ConcurrentFutures_ for more details.

The special value -T0 selects single-threaded mode, useful for debugging during
development, since dealing with exceptions and problems in threads is more
difficult. This avoids any use of ThreadPoolExecutor.


Collecting data for an entry type
---------------------------------

Some entry types deal with data obtained from others. For example,
`Entry_mkimage` calls the `mkimage` tool with data from its subnodes::

    mkimage {
        args = "-n test -T script";

        u-boot-spl {
        };

        u-boot {
        };
    };

This shows mkimage being passed a file consisting of SPL and U-Boot proper. It
is created by calling `Entry.collect_contents_to_file()`. Note that in this
case, the data is passed to mkimage for processing but does not appear
separately in the image. It may not appear at all, depending on what mkimage
does. The contents of the `mkimage` entry are entirely dependent on the
processing done by the entry, with the provided subnodes (`u-boot-spl` and
`u-boot`) simply providing the input data for that processing.

Note that `Entry.collect_contents_to_file()` simply concatenates the data from
the different entries together, with no control over alignment, etc. Another
approach is to subclass `Entry_section` so that those features become available,
such as `size` and `pad-byte`. Then the contents of the entry can be obtained by
calling `super().BuildSectionData()` in the entry's BuildSectionData()
implementation to get the input data, then write it to a file and process it
however is desired.

There are other ways to obtain data also, depending on the situation. If the
entry type is simply signing data which exists elsewhere in the image, then
you can use `Entry_collection`  as a base class. It lets you use a property
called `content` which lists the entries containing data to be processed. This
is used by `Entry_vblock`, for example::

    u_boot: u-boot {
    };

    vblock {
        content = <&u_boot &dtb>;
        keyblock = "firmware.keyblock";
        signprivate = "firmware_data_key.vbprivk";
        version = <1>;
        kernelkey = "kernel_subkey.vbpubk";
        preamble-flags = <1>;
    };

    dtb: u-boot-dtb {
    };

which shows an image containing `u-boot` and `u-boot-dtb`, with the `vblock`
image collecting their contents to produce input for its signing process,
without affecting those entries, which still appear in the final image
untouched.

Another example is where an entry type needs several independent pieces of input
to function. For example, `Entry_fip` allows a number of different binary blobs
to be placed in their own individual places in a custom data structure in the
output image. To make that work you can add subnodes for each of them and call
`Entry.Create()` on each subnode, as `Entry_fip` does. Then the data for each
blob can come from any suitable place, such as an `Entry_u_boot` or an
`Entry_blob` or anything else::

    atf-fip {
        fip-hdr-flags = /bits/ 64 <0x123>;
        soc-fw {
            fip-flags = /bits/ 64 <0x123456789abcdef>;
            filename = "bl31.bin";
        };

        u-boot {
            fip-uuid = [fc 65 13 92 4a 5b 11 ec
                    94 35 ff 2d 1c fc 79 9c];
        };
    };

The `soc-fw` node is a `blob-ext` (i.e. it reads in a named binary file) whereas
`u-boot` is a normal entry type. This works because `Entry_fip` selects the
`blob-ext` entry type if the node name (here `soc-fw`) is recognized as being
a known blob type.

When adding new entry types, you are encouraged to use subnodes to provide the
data for processing, unless the `content` approach is more suitable. Consider
whether the input entries are contained within (or consumed by) the entry, vs
just being 'referenced' by the entry. In the latter case, the `content` approach
makes more sense. Ad-hoc properties and other methods of obtaining data are
discouraged, since it adds to confusion for users.

History / Credits
-----------------

Binman takes a lot of inspiration from a Chrome OS tool called
'cros_bundle_firmware', which I wrote some years ago. That tool was based on
a simple and sound design but has expanded over the
years. In particular, its handling of x86 images is convoluted.

Quite a few lessons have been learned which are hopefully applied here.


Design notes
------------

On the face of it, a tool to create firmware images should be simple:
just find all the input binaries and place them at the right place in the
image. The difficulty comes from the wide variety of input types (simple
flat binaries containing code, packaged data with various headers), packing
requirements (alignment, spacing, device boundaries) and other required
features such as hierarchical images.

The design challenge is to make it easy to create simple images, while
allowing the more complex cases to be supported. For example, for most
images we don't much care exactly where each binary ends up, so we should
not have to specify that unnecessarily.

New entry types should aim to provide simple usage where possible. If new
core features are needed, they can be added in the Entry base class.


To do
-----

Some ideas:

- Use of-platdata to make the information available to code that is unable
  to use devicetree (such as a small SPL image). For now, limited info is
  available via linker symbols
- Allow easy building of images by specifying just the board name
- Support building an image for a board (-b) more completely, with a
  configurable build directory
- Detect invalid properties in nodes
- Sort the fdtmap by offset
- Output temporary files to a different directory
- Rationalise the fdt, fdt_util and pylibfdt modules which currently have some
  overlapping and confusing functionality
- Update the fdt library to use a better format for Prop.value (the current one
  is useful for dtoc but not much else)
- Figure out how to make Fdt support changing the node order, so that
  Node.AddSubnode() can support adding a node before another, existing node.
  Perhaps it should completely regenerate the flat tree?
- Support images which depend on each other

--
Simon Glass <sjg@chromium.org>
7/7/2016

.. _ConcurrentFutures: https://docs.python.org/3/library/concurrent.futures.html#concurrent.futures.ThreadPoolExecutor
