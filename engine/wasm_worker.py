"""Isolated-mode worker for the project-query WebAssembly ABI. Only the parent supplies paths."""

import json
from pathlib import Path
import sys


def run(runtime_path, memory_mib):
    sys.path.insert(0, runtime_path)
    import wasmtime as wasm

    config = wasm.Config()
    config.consume_fuel = True
    config.wasm_threads = False
    config.parallel_compilation = False
    config.memory_reservation = memory_mib * 1024**2
    engine = wasm.Engine(config)
    raw = Path("extension.wasm").read_bytes()
    if not raw.startswith(b"\0asm\x01\0\0\0") or len(raw) > 256 * 1024:
        raise ValueError("Expected standard WebAssembly bytecode.")
    module = wasm.Module(engine, raw)
    if module.imports:
        raise ValueError("Host and WASI imports are forbidden.")
    store = wasm.Store(engine)
    store.set_limits(
        memory_size=memory_mib * 1024**2,
        table_elements=1024,
        instances=1,
        tables=1,
        memories=1,
    )
    store.set_fuel(500000)
    exports = wasm.Instance(store, module, []).exports(store)
    memory, inspect = exports["memory"], exports["inspect"]
    if (
        not isinstance(memory, wasm.Memory)
        or not isinstance(inspect, wasm.Func)
        or list(inspect.type(store).params) != [wasm.ValType.i32(), wasm.ValType.i32()]
        or list(inspect.type(store).results) != [wasm.ValType.i64()]
    ):
        raise ValueError("Expected memory and inspect(i32, i32) -> i64.")
    data = Path("input.json").read_bytes()
    memory.write(store, data, 0)
    result = inspect(store, 0, len(data))
    address, length = result >> 32, result & 0xFFFFFFFF
    if address < 0 or length > 32768 or address + length > memory.data_len(store):
        raise ValueError("Invalid extension output region.")
    output = json.loads(memory.read(store, address, address + length))
    if not isinstance(output, dict):
        raise ValueError("Expected an extension result object.")
    Path("result.json").write_text(
        json.dumps(output, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    try:
        run(sys.argv[1], int(sys.argv[2]))
    except Exception as error:
        print(str(error).splitlines()[0][:300] if str(error) else "Extension rejected.")
        sys.exit(1)
