# Native Digital Logic and FPGA Studio

Open **Digital Logic and FPGA Studio** from the native Workspace launcher. Edit and save the graph before running an operation. The Studio uses the shared Qt SDK, native stdio IPC, PEE, and the same project and event store as the other Studios.

## Model and clock semantics

The optional version-1 `digital` section holds ordered `inputs`, `nodes`, and `outputs`. Each has a stable `id` and `width` in bits. Nodes specify an `op` and an `args` list of ordered signal identities. Output `source` points to an input or node of the same width. Save through the revision-checked `ReplaceDigitalDesign` command. Older projects can omit the section. Legacy saves preserve the digital section in the workspace database.

The graph supports bitwise NOT, AND, OR, XOR, NAND, NOR and XNOR, constants, width-limited unsigned addition, equality and multiplexing. A multiplexer takes the select bit, the true value and the false value. A positive-edge register specifies a one-bit primary `clock` and unsigned `initial` value. Registers sample simultaneously. Primary clocks cannot also drive data operands. Combine a register with add and mux for a counter and synchronous reset. Combine equality, mux and register feedback for encoded state machines. The graph rejects combinational cycles, invalid operand widths and unresolved signal identities. Logic primitives use ideal bit-vector semantics. Physical pin levels, drive limits and propagation delays need a hardware profile.

Truth tables enumerate at most 10 aggregate input bits in combinational designs. An evaluation or HDL simulation takes `duration_ns` and ordered `events` with `at_ns` and partial `values` maps. The first event initializes every input at time zero with clocks low. Set data before a rising edge. The reference model samples settled outputs after the event. The HDL adapter checks the corresponding real waveform samples against those expected values.

## Installed tool workflows

The native process discovers tools on PATH. The `hdlCapabilities` query reports their locations. Verilog and the supported synthesizable SystemVerilog subset run through Icarus and vvp or Verilator. VHDL-2008 runs through GHDL. Verilator additionally requires its host C++ build toolchain. Supported inputs are generated HDL and a generated testbench. Arbitrary HDL imports, analog timing, and electrical measurements are outside these workflows.

The waveform is labeled simulated. The native timing view reads the actual VCD and can open the exported file in an installed GTKWave. PEE keeps the exact generated source, testbench, raw VCD, typed stimulus, commands, executable identities and hashes in the originating project result. The SDK invalidates results on semantic changes. The model-only evaluator reports its own backend separately.

Yosys produces generic logic netlists. Offline FPGA builds use Yosys, nextpnr-ice40 and IceStorm icepack for iCE40UP5K SG48. Supply an integer package pin for every port bit, use unique pins and specify the frequency of every primary register clock. nextpnr validates legal package pins and timing. Results retain the checked constraints, mapped netlist and bitstream with hashes.

After an FPGA build, **Check FPGA deployment** checks the selected result through PEE. The check validates the exact project revision, target and bitstream hash and saves the outcome against that build. The target denotes a device and package. The current outcome is BLOCKED until a physical board has a verified electrical profile, unique programmer and board identity, and explicit on-device flash readback. The check is read-only with respect to hardware. A program request also requires explicit confirmation. Physical acceptance is NOT_VERIFIED.

Place-and-route and constraint syntax are documented in the [nextpnr iCE40 reference](https://github.com/YosysHQ/nextpnr/blob/main/docs/ice40.md). Flash verification behavior is documented in the [IceStorm programmer source](https://github.com/YosysHQ/icestorm/blob/main/iceprog/iceprog.c).
