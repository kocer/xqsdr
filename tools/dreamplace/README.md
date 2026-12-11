# DREAMPlace bridge

Global placement of the digital and power blocks with DREAMPlace (BSD), then
our own legalization on the real courtyards. RF blocks stay as placed by
`tools/kicad_live/place_*.py` (fixed obstacles).

## Flow

```
P=~/opt/kicad-mcp/venv/bin/python
$P tools/dreamplace/kicad_dp.py export OUT --regions 01,09,10,12 --fixed-re '^U(901|1001)$'
cd ~/opt/dreamplace-install && ~/opt/dreamplace-venv/bin/python -W ignore dreamplace/Placer.py OUT/xqsdr_cpu.json
$P tools/dreamplace/kicad_dp.py import OUT/results/xqsdr/xqsdr.gp.def OUT [--dry-run]
```

- export: movable = small parts of the blocks owning the regions; fixed =
  big parts, locked parts and the parts within 3 mm of the regions; parts
  further away only as 0.2 mm terminals of their signal pins. Fence region
  per block. Supply rails are left out; each decoupling capacitor gets a
  2-pin net (weight 8) to one supply pin of an IC of its block, spread over
  the pins.
- DREAMPlace: global placement only (`legalize_flag 0`, `macro_place_flag 0`).
- import: legalization big parts first, nearest free place to the global
  position inside the region, clearance 0.25 mm; one commit on the live
  board (one undo step).

Result 2026-12-11 (regions 01, 09, 10, 12; 465 movable parts, CPU 22 s):
decoupling distance median 3.6 / 7.8 / 3.9 mm (power / FPGA / USB), was
37.8 / 11.7 / 7.4 mm; no overlaps.

## Build notes (asus, CUDA 13.5, PyTorch 2.14.1+cu130, Python 3.13)

Source: github.com/limbo018/DREAMPlace (commit 4adf954, 2026-11-10), in
`~/opt/src/DREAMPlace`, installed to `~/opt/dreamplace-install`, venv
`~/opt/dreamplace-venv`. Packages: bison, flex, libboost-graph-dev.
Python: torch_optimizer 0.3.0, ncg_optimizer 0.2.2 (`--no-deps`).

```
cmake .. -DCMAKE_CXX_ABI=1 -DCMAKE_CUDA_ARCHITECTURES=8.9 \
  -DCUDA_TOOLKIT_ROOT_DIR=/usr/local/cuda-13.5 \
  -DPython_EXECUTABLE=$HOME/opt/dreamplace-venv/bin/python \
  -DCMAKE_INSTALL_PREFIX=$HOME/opt/dreamplace-install
nice make -j6 && make install        # -j16 ran the 14 GB machine out of memory
```

Local patches:
1. CMakeLists.txt: sm_120 also for CUDA >= 13 (the check was MAJOR >= 12
   AND MINOR >= 8); `CMAKE_CXX_STANDARD 20` and `-std=c++20` for nvcc
   (PyTorch 2.14 needs C++20).
2. Limbo/lemon `bits/array_map.h`: `allocator.construct/destroy` ->
   `std::allocator_traits<Allocator>::construct/destroy` (removed in C++20).
3. `CMAKE_CXX_ABI=1` (PyTorch wheels use the new libstdc++ ABI).
4. PlaceDB.py: `np.string_` -> `np.bytes_` (NumPy 2); return early from
   `calc_num_filler_for_fence_region` when a region has no movable cell.
5. electric_potential.py: `int()` for the impacted-bin counts.
6. NonLinearPlace.py: per-region density weight vector in the 2-stage
   macro flow (not used now: `macro_place_flag 0`).

Open: the GPU run stops with "CUDA error: invalid argument" in the first
density computation (electric_potential.py, after the custom density-map
op); the CPU run works (about 11 ms per iteration here).
