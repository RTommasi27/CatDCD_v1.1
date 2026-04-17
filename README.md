# CatDCD GUI

A dark-themed tkinter GUI for concatenating and filtering NAMD/CHARMM DCD trajectory files.

## Features

- **Step 1 – Concatenate** (catdcd): merges multiple DCD files into one with no topology required
- **Step 2 – Filter atoms** (VMD, optional): applies a VMD selection to strip solvent, select residues, or any arbitrary atom subset
  - Writes a matching PSF automatically so the filtered trajectory is immediately loadable
  - Accepts full VMD selection syntax (`protein and resid 92 to 293`, `not water`, etc.)
  - Handles non-standard PSF files (MOE / NAMD3 EXT format) natively via VMD
- Recent-path dropdowns for PSF and output directory (persisted in `~/.catdcd_gui.json`)

## Requirements

| Tool | Purpose |
|------|---------|
| Python 3.10+ with tkinter | GUI |
| [catdcd](https://www.ks.uiuc.edu/Development/MDTools/catdcd/) | DCD concatenation (binary included for Linux x86-64) |
| [VMD](https://www.ks.uiuc.edu/Research/vmd/) | Atom filtering (optional, only needed for Step 2) |

No third-party Python packages required.

## Usage

```bash
python catdcd_gui.py
```

### Concatenation only
1. Set the **catdcd** binary path (auto-detected if on `PATH` or bundled binary is used)
2. Add input DCD files and reorder as needed
3. Set output directory and filename
4. Click **Run**

### Concatenation + atom filtering
1. Complete the steps above
2. In **Step 2**, set the **VMD** binary path and a **PSF** topology file
3. Optionally check **Remove solvent / ions**
4. Enter a VMD selection string (e.g. `protein and resid 92 to 293`)
5. Click **Run** — a filtered DCD and a matching PSF are written to the output directory

## Bundled binary

`catdcd` (Linux x86-64, v5.2) is included from the [VMD plugin distribution](https://www.ks.uiuc.edu/Development/MDTools/catdcd/).
On macOS or Windows, point the **catdcd** field to your own build.

## Output files (Step 2)

| File | Description |
|------|-------------|
| `output.dcd` | Filtered trajectory (selected atoms only) |
| `output.psf` | Matching topology — required to load the filtered DCD |
