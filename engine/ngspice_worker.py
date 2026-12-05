"""One generated circuit per isolated libngspice process."""

import ctypes
import os
from pathlib import Path
import sys


def main():
    library = Path(sys.argv[1])
    dll_directory = (
        os.add_dll_directory(str(library.parent)) if os.name == "nt" else None
    )
    try:
        solver = ctypes.CDLL(str(library))
        message_type = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p
        )
        exit_type = ctypes.CFUNCTYPE(
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_bool,
            ctypes.c_bool,
            ctypes.c_int,
            ctypes.c_void_p,
        )
        exited = []

        @message_type
        def message(value, _identity, _user):
            print(value.decode("utf-8", errors="replace"), flush=True)
            return 0

        @exit_type
        def controlled_exit(status, _immediate, _quit, _identity, _user):
            exited.append(status)
            return 0

        solver.ngSpice_Init.argtypes = [message_type, message_type, exit_type] + [
            ctypes.c_void_p
        ] * 4
        solver.ngSpice_Circ.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
        solver.ngSpice_Command.argtypes = [ctypes.c_char_p]
        solver.ngSpice_CurPlot.argtypes = []
        solver.ngSpice_CurPlot.restype = ctypes.c_char_p
        if solver.ngSpice_Init(
            message, message, controlled_exit, None, None, None, None
        ):
            raise RuntimeError("libngspice initialization failed.")

        def command(value):
            if solver.ngSpice_Command(value) or exited:
                raise RuntimeError(
                    f'libngspice command failed: {value.decode("ascii")}'
                )

        command(b"version")
        lines = Path("circuit.cir").read_bytes().splitlines()
        source = (ctypes.c_char_p * (len(lines) + 1))(*lines, None)
        if solver.ngSpice_Circ(source) or exited:
            raise RuntimeError("libngspice rejected the generated circuit.")
        command(b"run")
        if not (solver.ngSpice_CurPlot() or b"").startswith(
            (b"op", b"dc", b"ac", b"tran")
        ):
            raise RuntimeError("libngspice produced no analysis plot.")
        command(b"set filetype=ascii")
        command(b"write result.raw all")
    finally:
        if dll_directory is not None:
            dll_directory.close()


if __name__ == "__main__":
    main()
